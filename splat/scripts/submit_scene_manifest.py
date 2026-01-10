#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def _now_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"Usage: {argv[0]} <scene-manifest.json>", file=sys.stderr)
        return 2

    manifest_path = Path(argv[1])
    data = json.loads(manifest_path.read_text(encoding="utf-8"))

    def req(path: str) -> str:
        cur: object = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                raise KeyError(path)
            cur = cur[part]
        if not isinstance(cur, str) or cur == "":
            raise ValueError(path)
        return cur

    def opt_str(path: str, default: str = "") -> str:
        cur: object = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur if isinstance(cur, str) else default

    def opt_int(path: str, default: int) -> int:
        cur: object = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return int(cur) if isinstance(cur, (int, float, str)) and str(cur) != "" else default

    run_id = opt_str("run_id", "") or _now_run_id()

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
