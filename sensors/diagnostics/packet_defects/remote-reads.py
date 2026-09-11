import subprocess
from pathlib import Path

remote = (
    "export PATH=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resour"
    "ces/bin:/usr/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose exec -T postgr"
    'es sh -c \'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d chirpstack_integratio'
    "n'"
)
q = (
    "SELECT row_to_json(d) FROM ihv_archive.deliveries d WHERE deduplication_id='a90b5074-"
    "da3a-41a8-9e6f-b3f5bbe9ab4d'; SELECT column_name FROM information_schema.columns WHER"
    "E table_schema='ihv_archive' AND table_name='delivery_attempts'; SELECT payload->'obj"
    "ect' FROM ihv_archive.application_events WHERE deduplication_id='a90b5074-da3a-41a8-9"
    "e6f-b3f5bbe9ab4d';"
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
        remote,
    ],
    input="BEGIN READ ONLY;" + q + "ROLLBACK;",
    text=True,
    capture_output=True,
    timeout=45,
)
if r.returncode:
    raise RuntimeError(r.stderr)
Path("tmp/task-packet-defects/atmos-delivery.txt").write_text(r.stdout)
print(r.stdout)
