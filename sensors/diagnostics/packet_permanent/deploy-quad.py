import subprocess
import json
import re
import shutil
from pathlib import Path
from datetime import datetime, timezone

root = Path("/Users/ihv/chirpstack-docker")
p = root / "docker-compose.yml"
before = p.read_text()
old = "chirpstack/chirpstack:4.19.0"
new = "ihv/chirpstack:4.19.0-devstatus-1"
pattern = r"(?m)^(\s*image:\s*)" + re.escape(old) + r"\s*$"
assert len(re.findall(pattern, before)) == 1
image_id = subprocess.check_output(
    ["docker", "image", "inspect", new, "--format", "{{.Id}}"], text=True
).strip()
assert image_id.startswith("sha256:")
backup = root / "docker-compose.yml.before-devstatus-fix"
assert not backup.exists()
shutil.copy2(p, backup)
after = re.sub(pattern, lambda m: m[1] + new, before)
p.write_text(after)
cmd = [
    "docker",
    "compose",
    "-f",
    "docker-compose.yml",
    "-f",
    "docker-compose.local-archive.yml",
]
try:
    subprocess.run(cmd + ["up", "-d", "--no-deps", "chirpstack"], cwd=root, check=True)
    container = subprocess.check_output(
        cmd + ["ps", "-q", "chirpstack"], cwd=root, text=True
    ).strip()
    actual = subprocess.check_output(
        ["docker", "inspect", container, "--format", "{{.Image}}"], text=True
    ).strip()
    assert actual == image_id
    print(
        json.dumps(
            {
                "applied_at": datetime.now(timezone.utc).isoformat(),
                "before_image": old,
                "after_image": new,
                "image_id": image_id,
                "running_image_matches": True,
                "backup": str(backup),
            }
        )
    )
except Exception:
    p.write_text(before)
    subprocess.run(cmd + ["up", "-d", "--no-deps", "chirpstack"], cwd=root, check=True)
    raise
