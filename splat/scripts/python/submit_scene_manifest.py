#!/usr/bin/env python3

"""Submit splat pipeline runs from a manifest or checked-in scene YAML.

The helper supports the legacy manifest schema as well as the checked-in scene configs under
``configs/scenes/*.yaml``. In both cases it shells out to ``splat/scripts/submit_scene.sh`` so
the Python entrypoint stays aligned with the same bounded job-name logic, secret syncing, and
render/apply flow used by operators.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path

_MISSING = object()
REQUIRED_ENV_FIELDS = {
    "K8S_NAMESPACE": "k8s_namespace",
    "PVC_NAME": "pvc_name",
    "COLMAP_IMAGE": "colmap_image",
    "TRAIN_IMAGE": "train.image",
    "SCENE_ID": "scene_id",
    "S3_BUCKET": "images.s3_bucket",
    "S3_PREFIX_IN": "images.s3_prefix_in",
    "S3_PREFIX_OUT": "artifacts.s3_prefix_out",
}
OPTIONAL_STR_ENV_FIELDS = {
    "S3_ENDPOINT_URL": ("s3.endpoint_url", ""),
    "S3_SECRET_NAME": ("s3.secret_name", "s3-credentials"),
    "COLMAP_PRESET": ("colmap.preset", "sequential"),
}
OPTIONAL_INT_ENV_FIELDS = {
    "COLMAP_S3_CHECKPOINT_EVERY_SECONDS": ("colmap.s3_checkpoint_every_seconds", 0),
    "COLMAP_DOWNSCALE_JPEG_QUALITY": ("colmap.downscale_jpeg_quality", 2),
    "TRAIN_S3_CHECKPOINT_EVERY_SECONDS": ("train.s3_checkpoint_every_seconds", 0),
    "TRAIN_GPU_COUNT": ("train.gpu_count", 1),
}
OPTIONAL_BOOL_ENV_FIELDS = {
    "SKIP_SFM_IF_PRESENT": ("colmap.skip_sfm_if_present", 0),
    "FORCE_SFM": ("colmap.force_sfm", 0),
    "COLMAP_S3_CHECKPOINT_AFTER_PHASES": ("colmap.s3_checkpoint_after_phases", 0),
    "COLMAP_DOWNSCALE_KEEP_ORIGINALS": ("colmap.downscale_keep_originals", 0),
}

_cli_bootstrap = run_path(str(Path(__file__).resolve().parents[1] / "cli_bootstrap.py"))
run_cli = _cli_bootstrap["load_cli_utils"](__file__)["run_cli"]


def _now_run_id() -> str:
    """Return a UTC timestamp suitable for use as ``RUN_ID``.

    Returns:
        A timestamp in ``YYYYMMDD-HHMMSS`` format.
    """
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _load_manifest(path: Path) -> dict:
    """Load a JSON or YAML manifest payload.

    Args:
        path: Manifest path to load.

    Returns:
        Parsed manifest data.
    """
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            yaml_module = importlib.import_module("".join(["ya", "ml"]))
        except Exception as exc:
            raise SystemExit("Missing PyYAML. Install with: pip install pyyaml") from exc
        return yaml_module.safe_load(text) or {}
    return json.loads(text)


def _submit_scene_script() -> Path:
    """Return the shared shell entrypoint used to submit a scene."""
    return Path(__file__).resolve().parents[1] / "submit_scene.sh"


def _manifest_path_value(data: object, path: str) -> object:
    """Resolve one dotted manifest path or return a sentinel when absent.

    Args:
        data: Manifest payload to inspect.
        path: Dotted key path.

    Returns:
        The resolved value, or an internal sentinel when the path is absent.
    """
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


def _required_manifest_str(data: dict, path: str) -> str:
    """Fetch a required string value from the manifest.

    Args:
        data: Manifest payload.
        path: Dotted key path to resolve.

    Returns:
        The resolved non-empty string value.
    """
    value = _manifest_path_value(data, path)
    if value is _MISSING:
        raise KeyError(path)
    if not isinstance(value, str) or value == "":
        raise ValueError(path)
    return value


def _optional_manifest_value(
    data: dict,
    path: str,
    default: object,
    *,
    validate: Callable[[object], bool],
    transform: Callable[[object], object] | None = None,
) -> object:
    """Fetch an optional manifest value using shared path traversal.

    Args:
        data: Manifest payload.
        path: Dotted key path to resolve.
        default: Value to return when absent or invalid.
        validate: Predicate that accepts supported raw values.
        transform: Optional mapper applied to validated values.

    Returns:
        The validated manifest value or ``default``.
    """
    value = _manifest_path_value(data, path)
    if value is _MISSING or not validate(value):
        return default
    if transform is None:
        return value
    return transform(value)


def _optional_manifest_str(data: dict, path: str, default: str = "") -> str:
    """Fetch an optional string value from the manifest."""
    result = _optional_manifest_value(
        data,
        path,
        default,
        validate=lambda value: isinstance(value, str),
    )
    assert isinstance(result, str)
    return result


def _optional_manifest_int(data: dict, path: str, default: int) -> int:
    """Fetch an optional integer value from the manifest."""
    value = _manifest_path_value(data, path)
    if value is _MISSING or not isinstance(value, (int, float, str)) or str(value) == "":
        return default
    if isinstance(value, str):
        return int(value)
    return int(value)


def _call_submit_scene(env: dict[str, str]) -> int:
    """Invoke the shared scene-submission shell entrypoint.

    Args:
        env: Environment passed to the shell helper.

    Returns:
        The shell helper exit code.
    """
    return subprocess.call(["bash", str(_submit_scene_script())], env=env)


def _bool_env(value: int) -> str:
    """Convert a truthy integer manifest flag into ``0`` or ``1`` text."""
    return "1" if value else "0"


def _validated_colmap_matching(data: dict) -> str:
    """Return the validated optional COLMAP matching mode."""
    colmap_matching = _optional_manifest_str(data, "colmap.matching", "")
    if colmap_matching not in ("", "sequential", "exhaustive"):
        raise ValueError("colmap.matching")
    return colmap_matching


def _build_legacy_manifest_env(data: dict, *, run_id: str) -> dict[str, str]:
    """Build the submit-scene environment from a legacy manifest payload."""
    env = {
        env_key: _required_manifest_str(data, manifest_path)
        for env_key, manifest_path in REQUIRED_ENV_FIELDS.items()
    }
    env.update(
        {
            env_key: _optional_manifest_str(data, manifest_path, default)
            for env_key, (manifest_path, default) in OPTIONAL_STR_ENV_FIELDS.items()
        }
    )
    env.update(
        {
            env_key: str(_optional_manifest_int(data, manifest_path, default))
            for env_key, (manifest_path, default) in OPTIONAL_INT_ENV_FIELDS.items()
        }
    )
    env.update(
        {
            env_key: _bool_env(_optional_manifest_int(data, manifest_path, default))
            for env_key, (manifest_path, default) in OPTIONAL_BOOL_ENV_FIELDS.items()
        }
    )
    env.update(
        {
            "RUN_ID": run_id,
            "COLMAP_MATCHING": _validated_colmap_matching(data),
            "COLMAP_DOWNSCALE_MAX_DIM": "",
        }
    )

    colmap_downscale_max_dim = _optional_manifest_int(data, "colmap.downscale_max_dim", 0)
    if colmap_downscale_max_dim > 0:
        env["COLMAP_DOWNSCALE_MAX_DIM"] = str(colmap_downscale_max_dim)

    return env


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for scene-manifest submission."""
    parser = argparse.ArgumentParser(
        description="Submit a splat scene manifest or checked-in scene config.",
        usage="%(prog)s <scene-manifest.json|yaml|scene-config.yaml>",
    )
    parser.add_argument(
        "manifest_path",
        type=Path,
        help="Path to the manifest or checked-in scene config",
    )
    return parser


def run_with_args(args: argparse.Namespace) -> int:
    """Submit a scene described by parsed manifest arguments.

    Args:
        args: Parsed CLI arguments.

    Returns:
        Process exit status code.
    """
    manifest_path = args.manifest_path
    data = _load_manifest(manifest_path)

    if isinstance(data, dict) and "env" in data:
        env = os.environ.copy()
        env["SCENE_CONFIG_PATH"] = str(manifest_path)
        print(
            f"Submitting via SCENE_CONFIG_PATH={manifest_path}",
            file=sys.stderr,
        )
        return _call_submit_scene(env)

    run_id = _optional_manifest_str(data, "run_id", "") or _now_run_id()

    env = os.environ.copy()
    env.update(_build_legacy_manifest_env(data, run_id=run_id))

    print(
        f"Submitting scene={env['SCENE_ID']} run={env['RUN_ID']} ns={env['K8S_NAMESPACE']}",
        file=sys.stderr,
    )
    return _call_submit_scene(env)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI entrypoint for scene-manifest submission."""
    return run_cli(build_parser, run_with_args, argv)


if __name__ == "__main__":
    raise SystemExit(main())
