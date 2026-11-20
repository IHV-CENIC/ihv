"""Stage qualified native input scenes at their bound paths on local scratch."""

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

start = time.monotonic()
pairs = [(Path("/persistent-inputs"), Path(os.environ["SCENE_DIR"]))]
if os.environ.get("COMPARISON_SCENE_DIR"):
    pairs.append((Path("/comparison-inputs"), Path(os.environ["COMPARISON_SCENE_DIR"])))
primary = json.loads((pairs[0][0] / "inputs-ready.json").read_text())
count = total = 0
# Populate the accepted scene's local mount before copying its linked source.
if len(pairs) > 1:
    pairs.reverse()
for source, target in pairs:
    proof = json.loads((source / "inputs-ready.json").read_text())
    assert proof["status"] == "shared_pose_direction_geometry_and_sources_qualified"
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
print(
    json.dumps(
        {
            "phase": "local_scratch_staging",
            "elapsed_seconds": time.monotonic() - start,
            "scenes": len(pairs),
            "files": count,
            "bytes": total,
        }
    ),
    flush=True,
)
