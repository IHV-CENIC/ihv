"""Tests for shared JSON-loading helpers used by repo scripts."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.json_helpers import (
    load_json_object,
    load_json_object_if_exists,
    load_json_records,
    write_json,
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
