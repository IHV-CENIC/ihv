"""Regression tests for the field-capture planning helper."""

from __future__ import annotations

import json
import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "GIS" / "field_capture" / "analyze_drone_schedule_inputs.py")
)
parse_i360_duration_dumps = SCRIPT_GLOBALS["parse_i360_duration_dumps"]


def test_parse_i360_duration_dumps_uses_filename_only(tmp_path: Path) -> None:
    """Load clip durations by basename even when the dump uses repo-relative paths."""

    dump_dir = tmp_path / "metadata_dumps"
    dump_dir.mkdir()
    (dump_dir / "sample.ffprobe.json").write_text(
        json.dumps(
            {
                "format": {
                    "filename": (
                        "splat/s3-mount/ihv-cenic/IHV_UPLOAD/_unsorted/"
                        "I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
                    ),
                    "duration": "1060.25",
                }
            }
        ),
        encoding="utf-8",
    )

    parse_i360_duration_dumps.__globals__["I360_METADATA_DUMPS"] = dump_dir

    assert parse_i360_duration_dumps() == {"VID_20260107_120100_00_022.insv": 1060.25}
