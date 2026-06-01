"""Regression tests for the splat CLI bootstrap helper."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "splat" / "scripts" / "cli_bootstrap.py")
)

load_cli_utils = BOOTSTRAP_GLOBALS["load_cli_utils"]


def test_load_cli_utils_uses_script_sibling_cli_utils(tmp_path: Path) -> None:
    """Load ``cli_utils.py`` from the calling script directory without repo-level lookup."""
    script_path = tmp_path / "demo.py"
    script_path.write_text("# demo\n", encoding="utf-8")

    sibling_cli_utils = tmp_path / "cli_utils.py"
    sibling_cli_utils.write_text("SENTINEL = 'local'\n", encoding="utf-8")

    loaded = load_cli_utils(script_path)

    assert loaded["SENTINEL"] == "local"


def test_load_cli_utils_loads_checked_in_splat_cli_utils() -> None:
    """Keep the checked-in splat scripts wired to the live shared CLI helpers."""
    loaded = load_cli_utils(REPO_ROOT / "splat" / "scripts" / "submit_scene_config.py")

    assert callable(loaded["run_cli"])


def test_load_cli_utils_also_supports_extract_video_frames() -> None:
    """Keep the second checked-in bootstrap caller aligned with the same shared CLI helpers."""
    loaded = load_cli_utils(REPO_ROOT / "splat" / "scripts" / "extract_video_frames.py")

    assert callable(loaded["prefixed_stderr_logger"])
