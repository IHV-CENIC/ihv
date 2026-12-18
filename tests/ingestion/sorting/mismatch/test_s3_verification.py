"""Check the byte read-back of generated lineage markers in sorted-mismatch corrections."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.sorting.mismatch import s3_transport, s3_verification
from ingestion.sorting.mismatch.contracts import SortedMismatchS3Root

ROOT = SortedMismatchS3Root(bucket="media", prefix="SORTED")
RUNTIME = s3_transport.SortedMismatchRuntime(aws="aws", endpoint_url="https://s3.example")
MARKER = "SORTED/B/2026-07-13/set-2/LINEAGE.txt"


def _stored_object(monkeypatch: pytest.MonkeyPatch, body: bytes) -> list[list[str]]:
    """Answer ``s3api get-object`` by writing ``body`` to the requested output file."""

    commands: list[list[str]] = []

    def aws_cli_json(command: list[str]) -> dict[str, int]:
        commands.append(command)
        Path(command[-1]).write_bytes(body)
        return {"ContentLength": len(body)}

    monkeypatch.setattr(s3_transport._s3_cli, "aws_cli_json", aws_cli_json)
    return commands


def test_marker_check_reads_the_object_and_accepts_the_planned_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read the marker through ``get-object`` with the bounded CLI options."""

    commands = _stored_object(monkeypatch, "parent: set-1\n".encode())

    s3_verification.verify_text_object(MARKER, "parent: set-1\n", root=ROOT, runtime=RUNTIME)

    (command,) = commands
    assert command[:3] == ["aws", "--endpoint-url", "https://s3.example"]
    assert "--cli-read-timeout" in command
    assert command[-7:-1] == ["s3api", "get-object", "--bucket", "media", "--key", MARKER]
    assert not Path(command[-1]).exists()


def test_marker_check_rejects_other_bytes_of_the_same_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A size check alone would accept this marker."""

    _stored_object(monkeypatch, "parent: set-9\n".encode())

    with pytest.raises(RuntimeError, match="generated-object verification failed for SORTED/"):
        s3_verification.verify_text_object(
            MARKER, "parent: set-1\n", root=ROOT, runtime=RUNTIME
        )
