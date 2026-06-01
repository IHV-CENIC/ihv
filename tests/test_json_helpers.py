"""Tests for shared JSON-loading helpers used by repo scripts."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.json_helpers import load_json_object, write_json


def test_load_json_object_returns_object_payload(tmp_path: Path) -> None:
    """Return parsed dict payloads for object-shaped JSON files."""
    path = tmp_path / "payload.json"
    path.write_text('{"ok": true, "count": 3}\n', encoding="utf-8")

    assert load_json_object(path) == {"ok": True, "count": 3}


def test_load_json_object_rejects_non_object_payload(tmp_path: Path) -> None:
    """Reject non-object JSON payloads instead of silently accepting them."""
    path = tmp_path / "payload.json"
    path.write_text('[1, 2, 3]\n', encoding="utf-8")

    with pytest.raises(ValueError, match="Expected object JSON"):
        load_json_object(path)


def test_write_json_uses_repo_canonical_formatting(tmp_path: Path) -> None:
    """Write JSON with two-space indentation and one trailing newline."""
    path = tmp_path / "payload.json"

    write_json(path, [{"ok": True, "count": 3}])

    expected = '[\n  {\n    "ok": true,\n    "count": 3\n  }\n]\n'
    assert path.read_text(encoding="utf-8") == expected
