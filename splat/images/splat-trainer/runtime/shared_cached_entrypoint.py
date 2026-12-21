"""Reuse the exact native CPU cache, camera tensors and hashes for unchanged trainer CLI."""

import os
import sys
import json
import hashlib
from pathlib import Path
from common.io.file_hashes import sha256_file
from phase_profile import install as install_phase_profile
from depth_prior import install_for_command as install_depth_prior
from prepared_cache import install_native_cache_loader
from reset_holdoff import install_for_command as install_reset_holdoff
from sky_losses import install_for_command as install_sky_losses
import torch._inductor.config as compiler  # type: ignore[import-not-found]

scene = Path(os.environ["SCENE_DIR"])
model = scene / os.environ["TRAIN_MODEL_RELATIVE"]
manifest = json.loads((scene / "manifest.json").read_text())
source_inventory = [{"image": f["image"], "sha256": f["sha256"]} for f in manifest["frames"]]
inventory_sha = hashlib.sha256(
    json.dumps(source_inventory, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()
cache = json.loads((model.parent / "full-cache-ready.json").read_text())
assert cache["verified_source_inventory_sha256"] == inventory_sha
binding = {
    "verified_source_inventory_sha256": inventory_sha,
    "manifest_sha256": sha256_file(scene / "manifest.json"),
    "evaluation_sha256": sha256_file(scene / "expected-images.json"),
    "model": {p.name: sha256_file(p) for p in sorted(model.glob("*.bin"))},
}
install_native_cache_loader(scene / cache["training_cache_directory"], binding)

compiler.compile_threads = max(1, int(os.environ.get("OMP_NUM_THREADS", "1")))
print("Native compiler thread limit:", compiler.compile_threads, flush=True)
module = sys.argv.pop(1)
install_phase_profile(module)
# Opt-in opacity terms for ns-train, over the cached rows: SPLAT_SKY_LOSS_JSON names the masks.
install_sky_losses(module, scene, os.environ)
# Opt-in depth term for ns-train, over the cached rows: SPLAT_DEPTH_PRIOR_JSON names priors.
install_depth_prior(module, scene, os.environ)
# Opt-in refinement pause after each opacity reset: SPLAT_RESET_HOLDOFF names the steps.
install_reset_holdoff(module, os.environ)
__import__("importlib").import_module(module).entrypoint()
