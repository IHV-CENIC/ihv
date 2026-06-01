#!/usr/bin/env python3

"""Submit splat pipeline runs from a checked-in scene YAML config.

This helper now accepts only the maintained scene-config shape with a top-level ``env`` mapping
and shells out to ``splat/scripts/submit_scene.sh`` so the Python entrypoint stays aligned with
the same bounded job-name logic, secret syncing, and render/apply flow used by operators.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from runpy import run_path
from typing import Any

import yaml  # type: ignore[import-untyped]

_cli_bootstrap = run_path(str(Path(__file__).resolve().with_name("cli_bootstrap.py")))
run_cli = _cli_bootstrap["load_cli_utils"](__file__)["run_cli"]


def _load_scene_config(path: Path) -> dict[str, Any]:
    """Load one checked-in scene YAML config.

    Args:
        path: Scene-config path to load.

    Returns:
        Parsed scene-config payload.

    Raises:
        SystemExit: The file is not YAML or the payload is not an object.
    """
    if path.suffix.lower() not in (".yaml", ".yml"):
        raise SystemExit(
            "Scene configs must be YAML files with a top-level 'env' mapping. "
            "Lower-case manifest payloads are no longer supported."
        )
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise SystemExit(f"Scene config {path} did not parse to an object payload.")
    return payload


def _submit_scene_script() -> Path:
    """Return the shared shell entrypoint used to submit a scene."""
    return Path(__file__).resolve().with_name("submit_scene.sh")


def _call_submit_scene(env: dict[str, str]) -> int:
    """Invoke the shared scene-submission shell entrypoint.

    Args:
        env: Environment passed to the shell helper.

    Returns:
        The shell helper exit code.
    """
    return subprocess.call(["bash", str(_submit_scene_script())], env=env)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for scene-config submission."""
    parser = argparse.ArgumentParser(
        description="Submit a checked-in splat scene config.",
        usage="%(prog)s <scene-config.yaml>",
    )
    parser.add_argument(
        "scene_config_path",
        type=Path,
        help="Path to the checked-in scene YAML config",
    )
    return parser


def run_with_args(args: argparse.Namespace) -> int:
    """Submit a scene described by parsed scene-config arguments.

    Args:
        args: Parsed CLI arguments.

    Returns:
        Process exit status code.

    Raises:
        SystemExit: The provided file is not a maintained scene YAML config.
    """
    scene_config_path = args.scene_config_path
    data = _load_scene_config(scene_config_path)
    if "env" not in data:
        raise SystemExit(
            "Lower-case manifest payloads are no longer supported. "
            "Pass a scene YAML from splat/configs/scenes/ with a top-level 'env' mapping."
        )

    env = os.environ.copy()
    env["SCENE_CONFIG_PATH"] = str(scene_config_path)
    print(f"Submitting via SCENE_CONFIG_PATH={scene_config_path}", file=sys.stderr)
    return _call_submit_scene(env)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI entrypoint for scene-config submission."""
    return run_cli(build_parser, run_with_args, argv)


if __name__ == "__main__":
    raise SystemExit(main())
