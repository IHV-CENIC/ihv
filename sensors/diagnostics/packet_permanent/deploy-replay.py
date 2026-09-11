import subprocess
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

root = Path("/Users/ihv/chirpstack-docker")
p = root / "docker-compose.local-archive.yml"
before = p.read_text()
old = "ihv/chirpstack-local-archive:1"
new = "ihv/chirpstack-local-archive:storage-verified-1"
assert before.count("image: " + old) == 2
image_id = subprocess.check_output(
    ["docker", "image", "inspect", new, "--format", "{{.Id}}"], text=True
).strip()
assert image_id.startswith("sha256:")
backup = root / "docker-compose.local-archive.yml.before-storage-verification"
assert not backup.exists()
shutil.copy2(p, backup)
p.write_text(before.replace("image: " + old, "image: " + new))
cmd = [
    "docker",
    "compose",
    "-f",
    "docker-compose.yml",
    "-f",
    "docker-compose.local-archive.yml",
]
try:
    subprocess.run(
        cmd + ["up", "-d", "--no-deps", "chirpstack-local-replay"], cwd=root, check=True
    )
    container = subprocess.check_output(
        cmd + ["ps", "-q", "chirpstack-local-replay"], cwd=root, text=True
    ).strip()
    actual = subprocess.check_output(
        ["docker", "inspect", container, "--format", "{{.Image}}"], text=True
    ).strip()
    assert actual == image_id
    print(
        json.dumps(
            {
                "applied_at": datetime.now(timezone.utc).isoformat(),
                "image_id": image_id,
                "running_image_matches": True,
                "image": new,
                "backup": str(backup),
            }
        )
    )
except Exception:
    p.write_text(before)
    subprocess.run(
        cmd + ["up", "-d", "--no-deps", "chirpstack-local-replay"], cwd=root, check=True
    )
    raise
