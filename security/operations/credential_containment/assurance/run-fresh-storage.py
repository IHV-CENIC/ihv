import subprocess
import os
from pathlib import Path

root = Path("tmp/task-credential-containment")
ssh = [
    "ssh",
    "-b",
    "192.168.2.6",
    "-i",
    "/Users/josephording/.ssh/id_ed25519_ihv_backup",
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=10",
    "ihv@ihv-mac-studio",
]
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bi"
    "n:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f dock"
    "er-compose.local-archive.yml exec -T chirpstack-local-replay python -"
)
with (root / "assurance/fresh-storage.jsonl").open("w") as output:
    r = subprocess.run(
        ssh + [command],
        input=(root / "assurance/fresh-storage.py").read_text(),
        stdout=output,
        stderr=subprocess.PIPE,
        text=True,
        timeout=600,
    )
print("Storage verification exit:", r.returncode)
if r.returncode:
    fd = os.open(
        root / "assurance/storage-error.secret.txt",
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as error_file:
        error_file.write(r.stderr)
raise SystemExit(r.returncode)
