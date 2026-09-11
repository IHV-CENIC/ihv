"""Protect shared sample windows and standalone remote verification."""

import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from storage.recovery import byte_samples
from storage.recovery.verify_studio_candidate_content import REMOTE_PROGRAM, read_source_hashes


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (-1, [(0, 0)]),
        (0, [(0, 0)]),
        (1, [(0, 0)]),
        (65536, [(0, 65535)]),
        (65537, [(0, 65535), (1, 65536)]),
        (100000, [(0, 65535), (17232, 82767), (34464, 99999)]),
    ],
)
def test_sample_ranges_preserve_windows(size: int, expected: list[tuple[int, int]]) -> None:
    """Retain inclusive endpoints, duplicate-start removal, overlaps, and the sentinel."""

    assert byte_samples.sampled_ranges(size) == expected


@pytest.mark.parametrize("size", [0, 1, 65536, 65537, 100000])
def test_remote_program_runs_without_repository_imports(tmp_path: Path, size: int) -> None:
    """Execute the complete remote CSV program with only stdlib and local fixture files."""

    content = (bytes(range(256)) * (size // 256 + 1))[:size]
    path = tmp_path / "candidate.bin"
    path.write_bytes(content)
    source = io.StringIO()
    writer = csv.DictWriter(
        source,
        fieldnames=[
            "key",
            "size",
            "etag",
            "prior_version_id",
            "source_kind",
            "local_paths_json",
        ],
    )
    writer.writeheader()
    writer.writerow(
        {
            "key": "key",
            "size": size,
            "etag": "multipart-3",
            "prior_version_id": "version",
            "source_kind": "exact",
            "local_paths_json": json.dumps([str(path)]),
        }
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", REMOTE_PROGRAM],
        input=source.getvalue(),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    rows = list(csv.DictReader(io.StringIO(result.stdout)))
    assert len(rows) == 1
    row = rows[0]
    assert row["key"] == "key"
    assert row["size"] == str(size)
    assert row["prior_version_id"] == "version"
    if size == 0:
        assert row["local_status"] == "local_read_failed"
        assert row["local_checks_json"] == "[]"
        assert row["error"] == str(path) + ": short sample read at 0-0"
    else:
        assert row["local_status"] == "samples_ready"
        checks = json.loads(row["local_checks_json"])
        assert checks == [
            {
                "path": str(path),
                "mtime_ns": path.stat().st_mtime_ns,
                "samples": [
                    {
                        "start": start,
                        "end": end,
                        "sha256": hashlib.sha256(content[start : end + 1]).hexdigest(),
                    }
                    for start, end in byte_samples.sampled_ranges(size)
                ],
            }
        ]
        assert row["error"] == ""


def test_source_hashes_use_shared_ranges_and_close_bodies() -> None:
    """Read exact immutable source ranges and hash each response before closing it."""

    content = b"x" * 100000
    bodies = []
    requests = []

    class Client:
        """Serve local byte slices for recorded S3 requests."""

        def get_object(self, **request: Any) -> dict[str, io.BytesIO]:
            """Return a tracked body for the requested inclusive range."""

            requests.append(request)
            start, end = map(int, request["Range"].removeprefix("bytes=").split("-"))
            body = io.BytesIO(content[start : end + 1])
            bodies.append(body)
            return {"Body": body}

    ranges = [(0, 65535), (17232, 82767), (34464, 99999)]
    result = read_source_hashes(
        Client(), "bucket", {"size": "100000", "key": "key", "prior_version_id": "version"}
    )
    assert requests == [
        {
            "Bucket": "bucket",
            "Key": "key",
            "VersionId": "version",
            "Range": f"bytes={start}-{end}",
        }
        for start, end in ranges
    ]
    assert result == [
        {
            "start": start,
            "end": end,
            "sha256": hashlib.sha256(content[start : end + 1]).hexdigest(),
        }
        for start, end in ranges
    ]
    assert all(body.closed for body in bodies)
