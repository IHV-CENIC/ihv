"""Regression coverage for package-only splat CLI entrypoints."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path


SPLAT_CLI_MODULES = (
    "splat.scripts.extract_video_frames",
    "splat.scripts.submit_scene_config",
)


def test_splat_commands_do_not_restore_dynamic_cli_bootstrap() -> None:
    """Keep splat commands on direct imports without path-mutating dynamic loading."""

    assert find_spec("splat.scripts.cli_bootstrap") is None

    for module_name in SPLAT_CLI_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "cli_bootstrap" not in source
        assert "run_path" not in source
        assert "sys.path" not in source


def test_splat_commands_use_the_direct_cli_utils_owner() -> None:
    """Keep both command entrypoints bound to the shared package helper module."""

    for module_name in SPLAT_CLI_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None
        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "from splat.scripts.cli_utils import" in source
