"""Regression coverage for package-only splat CLI entrypoints."""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

from splat.scripts import cli_utils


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
    """Bind both command entrypoints directly to the shared package helper."""

    for module_name in SPLAT_CLI_MODULES:
        command = import_module(module_name)
        source = Path(command.__file__).read_text(encoding="utf-8")

        assert command.main.func is cli_utils.run_cli
        assert command.main.args == (command.build_parser, command.run_with_args)
        assert command.main.keywords == {}
        assert "from splat.scripts.cli_utils import" in source
        assert "def main(" not in source
        assert "main = partial(" in source
