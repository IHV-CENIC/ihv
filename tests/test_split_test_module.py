"""Protect executable imports in source-preserving test-module splits."""

import json
from pathlib import Path
import runpy

from dev.analysis.split_test_module import split


def test_split_preserves_plain_aliases_and_dotted_bindings(tmp_path: Path) -> None:
    """Execute a split with explicit aliases and default dotted import bindings."""
    original = tmp_path / "original.py"
    original.write_text(
        """import json as wire
import os.path as paths
import os.path as os
import urllib.parse


def values():
    return (
        wire.loads('{"value": 7}')["value"],
        paths.join("left", "right"),
        os.basename("/one/data.csv"),
        urllib.parse.urlsplit("https://example.test/data").path,
    )
"""
    )
    target = tmp_path / "split.py"
    config = tmp_path / "plan.json"
    config.write_text(
        json.dumps(
            {
                "support": {
                    "path": str(tmp_path / "support.py"),
                    "names": [],
                    "statements": [],
                    "docstring": "No shared definitions are needed.",
                },
                "groups": [
                    {
                        "path": str(target),
                        "statements": [7],
                        "docstring": "Exercise the copied function through its imports.",
                    }
                ],
            }
        )
    )
    expected = runpy.run_path(str(original))["values"]()
    split(original, config)
    assert (
        runpy.run_path(str(target))["values"]()
        == expected
        == (
            7,
            "left/right",
            "data.csv",
            "/data",
        )
    )
