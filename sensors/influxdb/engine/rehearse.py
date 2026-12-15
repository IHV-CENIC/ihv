"""Rehearse an InfluxDB upgrade using only a read-only backup and local copies."""

import argparse
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import threading
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from sensors.influxdb.engine import rehearsal_http as http
    from sensors.influxdb.engine import rehearsal_process as native
    from sensors.influxdb.engine import rehearsal_parity as proof
else:
    import rehearsal_http as http
    import rehearsal_process as native
    import rehearsal_parity as proof


def file_hashes(root):
    """Hash the complete local file inventory without accepting symlinks.

    Args:
        root: Directory whose descendant files are read in sorted path order.

    Returns:
        Relative filenames mapped to complete SHA-256 digests and byte counts.

    Raises:
        AssertionError: If any descendant is a symlink.
    """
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
    """Require the complete backup inventory and bytes to match the fixed hash list.

    Args:
        backup: Read-only source backup directory.
        hashes: Captured SHA-256 list with unique single-component filenames.

    Returns:
        Verified file count, total bytes, and the hash-match flag.

    Raises:
        AssertionError: If names repeat, paths escape the directory, or inventory or
            hashes differ.
    """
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


def handoff(work, tokens):
    """Expose only sanitized results on Pod loopback for verified host publication.

    Args:
        work: Private rehearsal directory with result files, logs, and parity outputs.
        tokens: Captured token strings to redact from text results and logs.

    Raises:
        AssertionError: If the EXPORTED acknowledgment is absent after 600 seconds.

    Copy known artifacts into a new results directory, record their hashes, and serve
    port 8123.
    The caller verifies exported bytes before creating the acknowledgment. The HTTP
    thread stops on exit.
    """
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
    """Run the explicit restored-copy workflow and retain a sanitized result handoff.

    Required command arguments select a new work directory, fixed backup and hashes,
    comparison
    reference, and pinned stock, candidate, and CLI binaries. INFLUX_TOKEN and
    INFLUX_ORG supply
    the existing qualification credentials. No production endpoint is selected by this
    command.

    The workflow restores, reopens, copies, migrates, compares, backs up, restores
    again, tests both
    replication directions, and verifies rollback in that order. It checks the source
    backup again.
    The final result records only exception type on failure. The evidence handoff
    always runs.
    """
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
        with native.server(
            args.stock_influxd, database, 8099, args.work / "stock.log"
        ) as host:
            http.setup(host, token)
            native.cli(
                args.influx_cli,
                ["restore", "--full", "--host", host, str(args.backup)],
                token,
                args.work / "restore-stock.log",
            )
        # Full restore replaces metadata. Reopen it before inspecting runtime queues.
        with native.server(
            args.stock_influxd, database, 8099, args.work / "stock-reopened.log"
        ) as host:
            original = http.metadata(host, token)
            private_tokens.update(row.get("token", "") for row in original["authorizations"])
            report["stockTokens"] = http.check_tokens(host, original["authorizations"])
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
        with native.server(
            args.candidate_influxd, database, 8099, args.work / "candidate.log"
        ) as host:
            migrated = http.metadata(host, token)
            assert http.metadata_identity(migrated) == http.metadata_identity(original), (
                "Migrated metadata differs"
            )
            report["migratedTokens"] = http.check_tokens(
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
            report["candidateParity"] = proof.parity(
                host, token, org, reference, args.work / "candidate-parity"
            )
            native.cli(
                args.influx_cli,
                ["backup", "--host", host, str(args.work / "candidate-backup")],
                token,
                args.work / "backup-candidate.log",
            )
        fresh = args.work / "roundtrip"
        with native.server(
            args.candidate_influxd, fresh, 8099, args.work / "roundtrip.log"
        ) as host:
            http.setup(host, token)
            native.cli(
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
        with native.server(
            args.candidate_influxd, fresh, 8099, args.work / "roundtrip-reopened.log"
        ) as host:
            restored = http.metadata(host, token)
            assert http.metadata_identity(restored) == http.metadata_identity(migrated), (
                "Roundtrip metadata differs"
            )
            report["roundtripTokens"] = http.check_tokens(
                host, original["authorizations"], report["stockTokens"]
            )
            report["roundtripParity"] = proof.parity(
                host, token, org, reference, args.work / "roundtrip-parity"
            )
            with native.server(
                args.stock_influxd, args.work / "replica", 8100, args.work / "replica.log"
            ) as receiver:
                http.setup(receiver, token)
                report["mixedVersionReplication"] = [
                    proof.replication(host, receiver, token, "2.9-to-2.7"),
                    proof.replication(receiver, host, token, "2.7-to-2.9"),
                ]
        assert file_hashes(rollback) == before, "Pre-upgrade copy was modified"
        with native.server(
            args.stock_influxd, rollback, 8099, args.work / "rollback.log"
        ) as host:
            recovered = http.metadata(host, token)
            assert http.metadata_identity(recovered) == http.metadata_identity(original), (
                "Rollback metadata differs"
            )
            report["rollbackTokens"] = http.check_tokens(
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
