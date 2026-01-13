#!/usr/bin/env python3

"""Submit splat pipeline runs from a JSON manifest.

This script parses a scene manifest and translates it into environment
variables passed to `splat/scripts/submit_scene.sh`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def _now_run_id() -> str:
    """Return a UTC timestamp suitable for use as RUN_ID."""
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def main(argv: list[str]) -> int:
    """Submit a scene described by a JSON manifest via submit_scene.sh.

    Parses the manifest, translates it into environment variables, and invokes the bash
    submit script so users can drive runs from a single JSON config.
    """
    if len(argv) != 2:
        print(f"Usage: {argv[0]} <scene-manifest.json>", file=sys.stderr)
        return 2

    manifest_path = Path(argv[1])
    data = json.loads(manifest_path.read_text(encoding="utf-8"))

    def req(path: str) -> str:
        """Fetch a required string value from a dotted-path in the manifest."""
        cur: object = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                raise KeyError(path)
            cur = cur[part]
        if not isinstance(cur, str) or cur == "":
            raise ValueError(path)
        return cur

    def opt_str(path: str, default: str = "") -> str:
        """Fetch an optional string value from a dotted-path in the manifest."""
        cur: object = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur if isinstance(cur, str) else default

    def opt_int(path: str, default: int) -> int:
        """Fetch an optional int value from a dotted-path in the manifest."""
        cur: object = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return int(cur) if isinstance(cur, (int, float, str)) and str(cur) != "" else default

    run_id = opt_str("run_id", "") or _now_run_id()

    colmap_matching = opt_str("colmap.matching", "")
    if colmap_matching not in ("", "sequential", "exhaustive"):
        raise ValueError("colmap.matching")

    colmap_downscale_max_dim = opt_int("colmap.downscale_max_dim", 0)
    colmap_downscale_keep_originals = opt_int("colmap.downscale_keep_originals", 0)
    colmap_downscale_jpeg_quality = opt_int("colmap.downscale_jpeg_quality", 2)

    skip_sfm_if_present = opt_int("colmap.skip_sfm_if_present", 0)
    force_sfm = opt_int("colmap.force_sfm", 0)

    colmap_s3_checkpoint_after_phases = opt_int("colmap.s3_checkpoint_after_phases", 0)
    colmap_s3_checkpoint_every_seconds = opt_int("colmap.s3_checkpoint_every_seconds", 0)
    train_s3_checkpoint_every_seconds = opt_int("train.s3_checkpoint_every_seconds", 0)

    colmap_downscale_max_dim_str = (
        str(colmap_downscale_max_dim) if colmap_downscale_max_dim > 0 else ""
    )

    env = os.environ.copy()
    env.update(
        {
            "K8S_NAMESPACE": req("k8s_namespace"),
            "PVC_NAME": req("pvc_name"),
            "COLMAP_IMAGE": req("colmap_image"),
            "TRAIN_IMAGE": req("train.image"),
            "SCENE_ID": req("scene_id"),
            "RUN_ID": run_id,
            "S3_BUCKET": req("images.s3_bucket"),
            "S3_PREFIX_IN": req("images.s3_prefix_in"),
            "S3_PREFIX_OUT": req("artifacts.s3_prefix_out"),
            "S3_ENDPOINT_URL": opt_str("s3.endpoint_url", ""),
            "S3_SECRET_NAME": opt_str("s3.secret_name", "s3-credentials"),
            "COLMAP_PRESET": opt_str("colmap.preset", "sequential"),
            "COLMAP_MATCHING": colmap_matching,
            "SKIP_SFM_IF_PRESENT": "1" if skip_sfm_if_present else "0",
            "FORCE_SFM": "1" if force_sfm else "0",
            "COLMAP_S3_CHECKPOINT_AFTER_PHASES": "1"
            if colmap_s3_checkpoint_after_phases
            else "0",
            "COLMAP_S3_CHECKPOINT_EVERY_SECONDS": str(colmap_s3_checkpoint_every_seconds),
            "COLMAP_DOWNSCALE_MAX_DIM": colmap_downscale_max_dim_str,
            "COLMAP_DOWNSCALE_KEEP_ORIGINALS": "1" if colmap_downscale_keep_originals else "0",
            "COLMAP_DOWNSCALE_JPEG_QUALITY": str(colmap_downscale_jpeg_quality),
            "TRAIN_S3_CHECKPOINT_EVERY_SECONDS": str(train_s3_checkpoint_every_seconds),
            "TRAIN_GPU_COUNT": str(opt_int("train.gpu_count", 1)),
        }
    )

    scripts_dir = Path(__file__).resolve().parent
    submit = scripts_dir / "submit_scene.sh"

    print(
        f"Submitting scene={env['SCENE_ID']} run={env['RUN_ID']} ns={env['K8S_NAMESPACE']}",
        file=sys.stderr,
    )
    return subprocess.call(["bash", str(submit)], env=env)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
