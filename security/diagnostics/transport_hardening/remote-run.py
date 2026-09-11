import subprocess
import sys
from pathlib import Path

command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bi"
    "n:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f dock"
    "er-compose.local-archive.yml exec -T chirpstack-local-replay python -"
)
r = subprocess.run(
    [
        "ssh",
        "-i",
        "/Users/josephording/.ssh/id_ed25519_ihv_backup",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "ihv@ihv-mac-studio",
        command,
    ],
    input=Path(sys.argv[1]).read_text(),
    text=True,
    capture_output=True,
    timeout=180,
)
print(r.stdout)
if r.returncode:
    print("remote_failed", r.returncode, "stderr suppressed to protect credentials")
sys.exit(r.returncode)
