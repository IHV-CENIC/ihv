"""Stage qualified native input scenes at their bound paths on local scratch.

The record also gives the free bytes of each target file system before and after the copy, so
a run shows the headroom that staging leaves on the local scratch.
"""

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

QUALIFIED = "shared_pose_direction_geometry_and_sources_qualified"


def free_bytes(path: Path) -> int:
    """Return the free bytes of the file system that holds path or its nearest parent."""
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free


def stage(pairs: list[tuple[Path, Path]]) -> dict:
    """Copy each source scene to its target, verify every frame, and return the record.

    Args:
        pairs: Source and target folders. The first pair is the accepted scene, and a second
            pair is a comparison scene that links to the same model files.

    Returns:
        The ``local_scratch_staging`` record with the time, file count, bytes and headroom.
    """
    start = time.monotonic()
    primary = json.loads((pairs[0][0] / "inputs-ready.json").read_text())
    before = {target: free_bytes(target) for _, target in pairs}
    count = total = 0
    # Populate the accepted scene's local mount before copying its linked source.
    for source, target in reversed(pairs) if len(pairs) > 1 else pairs:
        proof = json.loads((source / "inputs-ready.json").read_text())
        assert proof["status"] == QUALIFIED
        assert (
            proof["model_files"] == primary["model_files"]
            and proof["manifest_sha256"] == primary["manifest_sha256"]
        )
        assert not (target / "manifest.json").exists()
        for dirname in ["sfm", "training-cache-v3", "input"]:
            shutil.copytree(source / dirname, target / dirname, dirs_exist_ok=True)
        for filename in ["manifest.json", "expected-images.json", "inputs-ready.json"]:
            shutil.copy2(source / filename, target / filename)
        manifest = json.loads((target / "manifest.json").read_text())
        for frame in manifest["frames"]:
            path = target / "input/images" / frame["image"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == frame["sha256"]
        for path in target.rglob("*"):
            if path.is_file():
                count += 1
                total += path.stat().st_size
    return {
        "phase": "local_scratch_staging",
        "elapsed_seconds": time.monotonic() - start,
        "scenes": len(pairs),
        "files": count,
        "bytes": total,
        "scratch": [
            {
                "path": str(target),
                "free_bytes_before": before[target],
                "free_bytes_after": free_bytes(target),
            }
            for _, target in pairs
        ],
    }


def main() -> None:
    """Stage the scenes that the worker environment names and print the record."""
    pairs = [(Path("/persistent-inputs"), Path(os.environ["SCENE_DIR"]))]
    if os.environ.get("COMPARISON_SCENE_DIR"):
        pairs.append((Path("/comparison-inputs"), Path(os.environ["COMPARISON_SCENE_DIR"])))
    print(json.dumps(stage(pairs)), flush=True)


if __name__ == "__main__":
    main()
