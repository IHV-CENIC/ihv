"""Rehearse an InfluxDB upgrade using only a read-only backup and local copies."""

import argparse
from functools import partial
import gzip
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import multiprocessing
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import threading
import time
from typing import TYPE_CHECKING
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from decimal import Decimal

if TYPE_CHECKING or __package__:
    from .rehearsal_rows import parse_csv, point_hashes
else:
    from rehearsal_rows import parse_csv, point_hashes


def api(host, path, token, data=None):
    request = urllib.request.Request(
        host + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": "Token " + token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
        return json.loads(raw) if raw else None


@contextmanager
def server(binary, database, port, log):
    database.mkdir(parents=True, exist_ok=True)
    host = f"http://127.0.0.1:{port}"
    command = [
        str(binary),
        "--bolt-path",
        str(database / "influxd.bolt"),
        "--sqlite-path",
        str(database / "influxd.sqlite"),
        "--engine-path",
        str(database / "engine"),
        "--http-bind-address",
        f"127.0.0.1:{port}",
        "--no-tasks",
        "--reporting-disabled",
        "--storage-retention-check-interval",
        "8760h",
    ]
    with log.open("wb") as output:
        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 120
            while True:
                assert process.poll() is None, "Native server exited before readiness"
                try:
                    health = api(host, "/health", "")
                    api(host, "/ready", "")
                    assert health["status"] == "pass"
                    break
                except (urllib.error.URLError, AssertionError):
                    assert time.monotonic() < deadline, "Native readiness deadline"
                    time.sleep(1)
            yield host
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
                    raise AssertionError("Native server did not stop cleanly") from None
            assert process.returncode == 0, "Native server shutdown failed"


def setup(host, token):
    api(
        host,
        "/api/v2/setup",
        "",
        {
            "username": "qualification",
            "password": secrets.token_urlsafe(32),
            "org": "qualification",
            "bucket": "qualification",
            "token": token,
        },
    )


def cli(binary, arguments, token, log, timeout=600):
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("INFLUX_")
    }
    environment.update(
        INFLUX_TOKEN=token, INFLUX_CONFIGS_PATH=str(log.parent / "absent-config")
    )
    with log.open("wb") as output:
        try:
            result = subprocess.run(
                [str(binary), *arguments],
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
                check=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("Native CLI deadline exceeded") from None
        assert result.returncode == 0, "Native CLI command failed"


def metadata(host, token):
    result = {"orgs": api(host, "/api/v2/orgs?limit=100", token)["orgs"]}
    assert len(result["orgs"]) < 100, "Organization pagination required"
    for name, key in (
        ("users", "users"),
        ("buckets", "buckets"),
        ("authorizations", "authorizations"),
    ):
        rows = api(host, "/api/v2/" + name + "?limit=100", token)[key]
        assert len(rows) < 100, "Metadata pagination required"
        result[name] = rows
    for name in ("remotes", "replications", "tasks"):
        result[name] = []
        for organization in result["orgs"]:
            path = f"/api/v2/{name}?limit=100&orgID={organization['id']}"
            rows = api(host, path, token)[name]
            assert len(rows) < 100, "Organization metadata pagination required"
            result[name].extend(rows)
    return result


def metadata_identity(value):
    """Keep persisted identities and permissions while excluding secrets and links."""
    ignored = {
        "token",
        "remoteToken",
        "links",
        "updatedAt",
        "latestResponseCode",
        "currentQueueSizeBytes",
        "remainingBytesToBeSynced",
        "currentQueueAge",
        "lastRunSuccess",
        "lastRunError",
        "lastRunStatus",
        "lastRunDuration",
    }

    def clean(item):
        if isinstance(item, dict):
            return {key: clean(child) for key, child in item.items() if key not in ignored}
        if isinstance(item, list):
            return sorted(
                (clean(child) for child in item),
                key=lambda child: json.dumps(child, sort_keys=True),
            )
        return item

    return clean(value)


def check_tokens(host, originals, baseline=None):
    active = [row for row in originals if row["status"] == "active"]
    assert active and all(row.get("token") for row in active)
    responses = {}
    for row in active:
        try:
            assert api(host, "/api/v2/me", row["token"])["id"] == row["userID"]
            responses[row["id"]] = 200
        except urllib.error.HTTPError as error:
            try:
                assert error.code in (401, 403), "Unexpected token response"
                responses[row["id"]] = error.code
            finally:
                error.close()
    assert 200 in responses.values(), "No captured token authenticates"
    result = {
        "activeTokens": len(active),
        "responses": responses,
        "authorizedActiveTokens": sum(code == 200 for code in responses.values()),
        "deniedActiveTokens": sum(code != 200 for code in responses.values()),
    }
    if baseline is not None:
        assert result == baseline, "Token authentication behavior changed"
    return result


def file_hashes(root):
    result = {}
    for file in sorted(root.rglob("*")):
        assert not file.is_symlink(), "Unexpected database symlink"
        if file.is_file():
            digest = hashlib.sha256()
            with file.open("rb") as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            result[str(file.relative_to(root))] = {
                "bytes": file.stat().st_size,
                "sha256": digest.hexdigest(),
            }
    return result


def verify_backup(backup, hashes):
    expected = {}
    for line in hashes.read_text().splitlines():
        digest, name = line.split()
        assert Path(name).name == name and name not in expected
        expected[name] = digest
    actual = file_hashes(backup)
    assert set(actual) == set(expected), "Backup file inventory changed"
    assert all(actual[name]["sha256"] == digest for name, digest in expected.items())
    return {
        "files": len(actual),
        "bytes": sum(item["bytes"] for item in actual.values()),
        "hashesMatch": True,
    }


def collect_window(arguments):
    window, host, token, org, output = arguments
    query = (
        f"from(bucket:{json.dumps(window['bucket'])}) "
        f"|> range(start:{window['start']}, stop:{window['stop']})"
    )
    request = urllib.request.Request(
        host + "/api/v2/query?org=" + urllib.parse.quote(org),
        data=json.dumps(
            {
                "query": query,
                "type": "flux",
                "dialect": {"annotations": ["datatype", "group", "default"]},
            }
        ).encode(),
        headers={
            "Authorization": "Token " + token,
            "Content-Type": "application/json",
            "Accept": "application/csv",
        },
    )
    path = output / (window["bucket"] + "-" + window["start"][:10] + ".csv.gz")
    hashes, identities = set(), set()
    excluded = 0
    with (
        urllib.request.urlopen(request, timeout=240) as response,
        gzip.open(path, "wt", newline="") as saved,
    ):

        def lines():
            for line in io.TextIOWrapper(response, encoding="utf-8", newline=""):
                saved.write(line)
                yield line

        for point in parse_csv(lines()):
            if point["_measurement"] == "device_frmpayload_data_temp_DS18B20" and Decimal(
                point["_value"]
            ) == Decimal("327.6"):
                excluded += 1
                continue
            row, identity = point_hashes(point)
            assert row not in hashes and identity not in identities, "Duplicate point identity"
            hashes.add(row)
            identities.add(identity)
    actual = {
        "validRows": len(hashes),
        "excludedSentinels": excluded,
        "sortedRowSHA256": hashlib.sha256(b"".join(sorted(hashes))).hexdigest(),
    }
    assert all(actual[key] == window["expected"][key] for key in actual), (
        "Retained window differs"
    )
    actual.update(
        bucket=window["bucket"],
        start=window["start"],
        stop=window["stop"],
        matches=True,
        rawCSVGzipSHA256=hashlib.sha256(path.read_bytes()).hexdigest(),
        rawCSVGzipBytes=path.stat().st_size,
    )
    return actual


def parity(host, token, org, reference, output):
    output.mkdir()
    windows = reference["windows"]
    names = {window["bucket"] for window in windows}
    buckets = api(host, "/api/v2/buckets?limit=100", token)["buckets"]
    assert {bucket["name"] for bucket in buckets} == names, "Restored bucket inventory differs"
    report = {
        "verified": False,
        "windows": [],
        "referenceSHA256": reference["sourceReportSHA256"],
    }
    try:
        with multiprocessing.get_context("fork").Pool(2) as pool:
            jobs = ((window, host, token, org, output) for window in windows)
            for result in pool.imap_unordered(collect_window, jobs):
                report["windows"].append(result)
                (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
                print(
                    "WINDOW",
                    output.name,
                    len(report["windows"]),
                    result["bucket"],
                    result["start"],
                    result["validRows"],
                    flush=True,
                )
        assert len(report["windows"]) == len(windows)
        report["verified"] = True
        return {
            "verified": True,
            "windows": len(windows),
            "validRows": sum(row["validRows"] for row in report["windows"]),
            "excludedSentinels": sum(row["excludedSentinels"] for row in report["windows"]),
        }
    finally:
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")


def replication(sender, receiver, token, direction):
    sender_org = api(sender, "/api/v2/orgs?limit=100", token)["orgs"][0]["id"]
    receiver_org = api(receiver, "/api/v2/orgs?limit=100", token)["orgs"][0]["id"]
    source = api(
        sender,
        "/api/v2/buckets",
        token,
        {"name": "rehearsal-send-" + direction, "orgID": sender_org},
    )
    target = api(
        receiver,
        "/api/v2/buckets",
        token,
        {"name": "rehearsal-receive-" + direction, "orgID": receiver_org},
    )
    remote = api(
        sender,
        "/api/v2/remotes",
        token,
        {
            "name": "rehearsal-" + direction,
            "orgID": sender_org,
            "remoteURL": receiver,
            "remoteAPIToken": token,
            "remoteOrgID": receiver_org,
        },
    )
    stream = api(
        sender,
        "/api/v2/replications",
        token,
        {
            "name": "rehearsal-" + direction,
            "orgID": sender_org,
            "remoteID": remote["id"],
            "localBucketID": source["id"],
            "remoteBucketID": target["id"],
            "maxQueueSizeBytes": 32 * 1024**2,
            "maxAgeSeconds": 3600,
        },
    )
    stamp = time.time_ns()
    line = (
        f"rehearsal,identity={direction} "
        f'integer=42i,number=12.25,flag=true,text="preserved" {stamp}\n'
    )
    request = urllib.request.Request(
        sender
        + "/api/v2/write?org="
        + sender_org
        + "&bucket="
        + source["id"]
        + "&precision=ns",
        data=line.encode(),
        headers={"Authorization": "Token " + token, "Content-Type": "text/plain"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        assert response.status == 204

    def rows(host, organization, bucket):
        request = urllib.request.Request(
            host + "/api/v2/query?org=" + organization,
            data=json.dumps(
                {
                    "query": (
                        f"from(bucket:{json.dumps(bucket)}) "
                        "|> range(start:1970-01-01T00:00:00Z)"
                    ),
                    "dialect": {"annotations": ["datatype", "group", "default"]},
                }
            ).encode(),
            headers={
                "Authorization": "Token " + token,
                "Content-Type": "application/json",
                "Accept": "application/csv",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return {point_hashes(point)[0] for point in parse_csv(io.TextIOWrapper(response))}

    expected = rows(sender, sender_org, source["name"])
    assert len(expected) == 4, "Source fixture did not retain all native field types"
    deadline = time.monotonic() + 60
    while rows(receiver, receiver_org, target["name"]) != expected:
        assert time.monotonic() < deadline, "Mixed-version replication deadline"
        time.sleep(1)
    status = api(sender, "/api/v2/replications/" + stream["id"], token)
    return {
        "direction": direction,
        "nativeRows": 4,
        "exactRowsMatch": True,
        "latestResponseCode": status.get("latestResponseCode"),
    }


def handoff(work, tokens):
    """Expose only sanitized results on Pod loopback for verified host publication."""
    results = work / "results"
    results.mkdir()
    names = [
        "result.json",
        "stock.log",
        "stock-reopened.log",
        "candidate.log",
        "roundtrip.log",
        "roundtrip-reopened.log",
        "rollback.log",
        "replica.log",
        "restore-stock.log",
        "backup-candidate.log",
        "restore-candidate.log",
    ]
    for name in names:
        source = work / name
        if source.is_file():
            text = source.read_text()
            for token in tokens:
                if token:
                    text = text.replace(token, "[REDACTED]")
            (results / name).write_text(text)
    for name in ("candidate-parity", "roundtrip-parity"):
        source = work / name
        if source.is_dir():
            shutil.copytree(source, results / name)
    inventory = file_hashes(results)
    (results / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
    handler = partial(SimpleHTTPRequestHandler, directory=str(results))
    with ThreadingHTTPServer(("127.0.0.1", 8123), handler) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        print("VERIFIED_EXPORT_HANDOFF_READY", flush=True)
        try:
            deadline = time.monotonic() + 600
            while not (results / "EXPORTED").exists():
                assert time.monotonic() < deadline, "Verified evidence export deadline"
                time.sleep(1)
        finally:
            http.shutdown()
            thread.join(timeout=5)
    print("VERIFIED_EXPORT_HANDOFF_RELEASED", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "work",
        "backup",
        "backup-hashes",
        "expected",
        "stock-influxd",
        "candidate-influxd",
        "influx-cli",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    token = os.environ["INFLUX_TOKEN"]
    org = os.environ["INFLUX_ORG"]
    os.umask(0o077)
    args.work.mkdir(parents=True, exist_ok=False)
    reference = json.loads(args.expected.read_text())
    report = {"verified": False, "productionWrites": 0}
    private_tokens = {token}
    database, rollback = args.work / "database", args.work / "pre-upgrade"
    try:
        report["sourceBackup"] = verify_backup(args.backup, args.backup_hashes)
        with server(args.stock_influxd, database, 8099, args.work / "stock.log") as host:
            setup(host, token)
            cli(
                args.influx_cli,
                ["restore", "--full", "--host", host, str(args.backup)],
                token,
                args.work / "restore-stock.log",
            )
        # Full restore replaces metadata. Reopen it before inspecting runtime queues.
        with server(
            args.stock_influxd, database, 8099, args.work / "stock-reopened.log"
        ) as host:
            original = metadata(host, token)
            private_tokens.update(row.get("token", "") for row in original["authorizations"])
            report["stockTokens"] = check_tokens(host, original["authorizations"])
        before = file_hashes(database)
        shutil.copytree(database, rollback)
        assert file_hashes(rollback) == before, "Pre-upgrade physical copy differs"
        report["preUpgradePhysicalCopy"] = {
            "files": len(before),
            "bytes": sum(row["bytes"] for row in before.values()),
            "canonicalSHA256": hashlib.sha256(
                json.dumps(before, sort_keys=True).encode()
            ).hexdigest(),
        }
        with server(
            args.candidate_influxd, database, 8099, args.work / "candidate.log"
        ) as host:
            migrated = metadata(host, token)
            assert metadata_identity(migrated) == metadata_identity(original), (
                "Migrated metadata differs"
            )
            report["migratedTokens"] = check_tokens(
                host, original["authorizations"], report["stockTokens"]
            )
            plaintext = {row["token"] for row in original["authorizations"]}
            assert all(
                row.get("token", "") not in plaintext for row in migrated["authorizations"]
            ), "Plaintext authorization remains"
            report["tokenHashing"] = {
                "enabledByDefault": True,
                "originalPlaintextAbsentFromAPI": True,
            }
            report["candidateParity"] = parity(
                host, token, org, reference, args.work / "candidate-parity"
            )
            cli(
                args.influx_cli,
                ["backup", "--host", host, str(args.work / "candidate-backup")],
                token,
                args.work / "backup-candidate.log",
            )
        fresh = args.work / "roundtrip"
        with server(args.candidate_influxd, fresh, 8099, args.work / "roundtrip.log") as host:
            setup(host, token)
            cli(
                args.influx_cli,
                [
                    "restore",
                    "--full",
                    "--operator-token",
                    token,
                    "--host",
                    host,
                    str(args.work / "candidate-backup"),
                ],
                token,
                args.work / "restore-candidate.log",
            )
        with server(
            args.candidate_influxd, fresh, 8099, args.work / "roundtrip-reopened.log"
        ) as host:
            restored = metadata(host, token)
            assert metadata_identity(restored) == metadata_identity(migrated), (
                "Roundtrip metadata differs"
            )
            report["roundtripTokens"] = check_tokens(
                host, original["authorizations"], report["stockTokens"]
            )
            report["roundtripParity"] = parity(
                host, token, org, reference, args.work / "roundtrip-parity"
            )
            with server(
                args.stock_influxd, args.work / "replica", 8100, args.work / "replica.log"
            ) as receiver:
                setup(receiver, token)
                report["mixedVersionReplication"] = [
                    replication(host, receiver, token, "2.9-to-2.7"),
                    replication(receiver, host, token, "2.7-to-2.9"),
                ]
        assert file_hashes(rollback) == before, "Pre-upgrade copy was modified"
        with server(args.stock_influxd, rollback, 8099, args.work / "rollback.log") as host:
            recovered = metadata(host, token)
            assert metadata_identity(recovered) == metadata_identity(original), (
                "Rollback metadata differs"
            )
            report["rollbackTokens"] = check_tokens(
                host, original["authorizations"], report["stockTokens"]
            )
        report["sourceBackupAfter"] = verify_backup(args.backup, args.backup_hashes)
        report["verified"] = True
    except BaseException as error:
        report["errorType"] = type(error).__name__
        # Error text can contain credentials in command arguments. Keep it private to the Pod.
        raise
    finally:
        (args.work / "result.json").write_text(json.dumps(report, indent=2) + "\n")
        print("REHEARSAL_RESULT", json.dumps(report, sort_keys=True), flush=True)
        handoff(args.work, private_tokens)


if __name__ == "__main__":
    main()
