"""Verify retained row windows and mixed-version replication on disposable local servers."""

from decimal import Decimal
import gzip
import hashlib
import io
import json
import multiprocessing
import time
from typing import TYPE_CHECKING
import urllib.parse
import urllib.request

if TYPE_CHECKING or __package__:
    from sensors.influxdb.engine import rehearsal_http as http
    from sensors.influxdb.engine.rehearsal_rows import parse_csv, point_hashes
else:
    import rehearsal_http as http
    from rehearsal_rows import parse_csv, point_hashes


def collect_window(arguments):
    """Save one retained CSV window and require exact native row and identity hashes.

    Args:
        arguments: Window, local host URL, token, organization, and existing output
            directory.

    Returns:
        Matching row counts and hashes, excluded-sentinel count, and raw gzip size and
            hash.

    Raises:
        AssertionError: If a point or identity repeats, or expected counts or hashes
            differ.

    Only the existing DS18B20 327.6 sentinel is excluded. Raw CSV lines remain in the
    saved gzip.
    """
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
            """Save and yield each raw CSV line before row validation."""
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
    """Compare all retained windows with two forked workers and retain progress reports.

    Args:
        host: Base URL of the local restored-copy server.
        token: Token used for bucket and row reads.
        org: Organization name for Flux queries.
        reference: Fixed windows and source report hash from the qualified capture.
        output: New directory for raw window files and the incremental report.

    Returns:
        Verified window, native-row, and excluded-sentinel totals.

    Raises:
        AssertionError: If bucket names differ, a window fails, or the result count is
            incomplete.

    The final report is written on success and failure. Verification remains false
    until all windows pass.
    """
    output.mkdir()
    windows = reference["windows"]
    names = {window["bucket"] for window in windows}
    buckets = http.api(host, "/api/v2/buckets?limit=100", token)["buckets"]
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
    """Require exact native field rows to replicate between two disposable local servers.

    Args:
        sender: Base URL of the source server.
        receiver: Base URL of the destination server.
        token: Shared qualification token for both servers.
        direction: Fixture name suffix and result identity for this version pairing.

    Returns:
        Direction, four matched native rows, and the last reported response code.

    Raises:
        AssertionError: If the write fails, source fields are incomplete, or rows
            differ after 60 seconds.

    This creates fixture buckets, a remote, and a replication stream, then writes one
    typed sample.
    """
    sender_org = http.api(sender, "/api/v2/orgs?limit=100", token)["orgs"][0]["id"]
    receiver_org = http.api(receiver, "/api/v2/orgs?limit=100", token)["orgs"][0]["id"]
    source = http.api(
        sender,
        "/api/v2/buckets",
        token,
        {"name": "rehearsal-send-" + direction, "orgID": sender_org},
    )
    target = http.api(
        receiver,
        "/api/v2/buckets",
        token,
        {"name": "rehearsal-receive-" + direction, "orgID": receiver_org},
    )
    remote = http.api(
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
    stream = http.api(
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
        """Hash every native field row from one local fixture bucket."""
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
    status = http.api(sender, "/api/v2/replications/" + stream["id"], token)
    return {
        "direction": direction,
        "nativeRows": 4,
        "exactRowsMatch": True,
        "latestResponseCode": status.get("latestResponseCode"),
    }
