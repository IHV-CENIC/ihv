"""Tests for the shared JSON file loading, writing, and atomic replacement helpers."""

from __future__ import annotations

import json
from pathlib import Path
from stat import S_IMODE
from threading import Barrier, Thread
from typing import Any

import pytest

from common.io import json_helpers
from common.io.json_helpers import (
    load_json_object,
    load_json_object_if_exists,
    load_json_records,
    write_json,
    write_json_object_atomically,
)


def test_load_json_object_returns_object_payload(tmp_path: Path) -> None:
    """Return parsed dict payloads for object-shaped JSON files."""
    path = tmp_path / "payload.json"
    path.write_text('{"ok": true, "count": 3}\n', encoding="utf-8")

    assert load_json_object(path) == {"ok": True, "count": 3}


def test_load_json_object_rejects_non_object_payload(tmp_path: Path) -> None:
    """Reject non-object JSON payloads instead of silently accepting them."""
    path = tmp_path / "payload.json"
    path.write_text("[1, 2, 3]\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Expected object JSON"):
        load_json_object(path)


def test_load_json_object_if_exists_returns_none_for_missing_file(tmp_path: Path) -> None:
    """Return None instead of raising when the target file is absent."""
    assert load_json_object_if_exists(tmp_path / "missing.json") is None


@pytest.mark.parametrize("text", [None, "{invalid", "[]", "null", "42", '"text"', ""])
def test_load_json_object_or_empty_keeps_missing_or_invalid_files_empty(
    tmp_path: Path, text: str | None
) -> None:
    """Let each caller apply its own missing-state policy after a failed read."""

    path = tmp_path / "state.json"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    assert json_helpers.load_json_object_or_empty(path) == {}
    path.write_text('{"status": "running", "pid": 1234}', encoding="utf-8")
    assert json_helpers.load_json_object_or_empty(path) == {"status": "running", "pid": 1234}


def test_load_json_object_or_empty_handles_unreadable_paths(tmp_path: Path) -> None:
    """Treat a directory in place of a state file as no data."""

    assert json_helpers.load_json_object_or_empty(tmp_path) == {}


def test_load_json_records_reads_json_files_in_stable_order(tmp_path: Path) -> None:
    """Load only JSON records and keep the result ordered by filename."""
    (tmp_path / "b.json").write_text('{"name": "b"}\n', encoding="utf-8")
    (tmp_path / "a.json").write_text('{"name": "a"}\n', encoding="utf-8")
    (tmp_path / "ignored.txt").write_text("skip me\n", encoding="utf-8")

    assert load_json_records(tmp_path) == [{"name": "a"}, {"name": "b"}]


def test_write_json_uses_repo_canonical_formatting(tmp_path: Path) -> None:
    """Write JSON with two-space indentation and one trailing newline."""
    path = tmp_path / "payload.json"

    write_json(path, [{"ok": True, "count": 3}])

    expected = '[\n  {\n    "ok": true,\n    "count": 3\n  }\n]\n'
    assert path.read_text(encoding="utf-8") == expected


def test_write_json_can_create_parents_and_sort_keys(tmp_path: Path) -> None:
    """Create missing parent directories when requested and optionally sort keys."""
    path = tmp_path / "nested" / "payload.json"

    write_json(path, {"z": 1, "a": 2}, create_parents=True, sort_keys=True)

    assert path.read_text(encoding="utf-8") == '{\n  "a": 2,\n  "z": 1\n}\n'


def test_write_json_can_create_compact_json_artifacts(tmp_path: Path) -> None:
    """Preserve insertion order while omitting whitespace in compact artifacts."""
    path = tmp_path / "nested" / "payload.json"

    write_json(
        path,
        {"type": "FeatureCollection", "features": [{"id": "first"}]},
        create_parents=True,
        compact=True,
    )

    assert path.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","features":[{"id":"first"}]}\n'
    )


def test_write_json_can_preserve_non_ascii_characters(tmp_path: Path) -> None:
    """Preserve readable Unicode when a report contract disables ASCII escaping."""
    path = tmp_path / "payload.json"

    write_json(path, {"block": "Cuvée"}, ensure_ascii=False)

    assert path.read_text(encoding="utf-8") == '{\n  "block": "Cuvée"\n}\n'


def test_write_json_object_atomically_uses_unique_temporary_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow concurrent writers to replace an object document without a temporary-file race."""
    path = tmp_path / "direct-odm-batch" / "shared-plan.json"
    write_barrier = Barrier(2)
    original_write_json = json_helpers.write_json

    def synchronized_write_json(*args: Any, **kwargs: Any) -> None:
        """Block both writers after their distinct temporary JSON documents are complete."""
        original_write_json(*args, **kwargs)
        write_barrier.wait(timeout=5)

    monkeypatch.setattr(json_helpers, "write_json", synchronized_write_json)
    errors: list[Exception] = []

    def write_report(payload: dict[str, str]) -> None:
        """Persist one competing object payload while retaining both unexpected failures."""
        try:
            write_json_object_atomically(path, payload)
        except Exception as exc:  # Keep both thread failures visible to the assertion.
            errors.append(exc)

    writers = [
        Thread(target=write_report, args=({"writer": writer},))
        for writer in ("first", "second")
    ]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(timeout=10)

    assert all(not writer.is_alive() for writer in writers)
    assert errors == []
    assert json.loads(path.read_text(encoding="utf-8"))["writer"] in {"first", "second"}
    assert list(path.parent.glob(f".{path.name}.*.tmp")) == []


def test_write_json_object_atomically_applies_explicit_private_modes(tmp_path: Path) -> None:
    """Secure state directories and files before exposing the replacement path."""

    path = tmp_path / "private-state" / "watchdog.json"

    write_json_object_atomically(
        path,
        {"healthy": True},
        parent_mode=0o700,
        file_mode=0o600,
    )

    assert S_IMODE(path.parent.stat().st_mode) == 0o700
    assert S_IMODE(path.stat().st_mode) == 0o600
    assert load_json_object(path) == {"healthy": True}


def test_write_json_object_atomically_sorts_keys_unless_told_to_keep_their_order(
    tmp_path: Path,
) -> None:
    """Sort keys by default, and keep the payload order for hand-edited documents."""

    path = tmp_path / "record.json"
    write_json_object_atomically(path, {"unit": "cm", "description": "x"})
    assert path.read_text() == '{\n  "description": "x",\n  "unit": "cm"\n}\n'
    write_json_object_atomically(path, {"unit": "cm", "description": "x"}, sort_keys=False)
    assert path.read_text() == '{\n  "unit": "cm",\n  "description": "x"\n}\n'
