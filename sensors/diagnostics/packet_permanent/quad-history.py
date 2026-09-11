import subprocess
import csv
import io
import json
from pathlib import Path
from chirpstack_api import gw

remote = (
    "export PATH=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resour"
    "ces/bin:/usr/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose exec -T postgr"
    'es sh -c \'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d chirpstack_integratio'
    "n'"
)
sql = (
    "COPY (SELECT captured_at,encode(raw_payload,'hex') payload FROM ihv_archive.gateway_f"
    "rames WHERE captured_at BETWEEN '2026-09-06 01:54:28+00' AND '2026-09-06 01:54:31+00'"
    ") TO STDOUT CSV HEADER;"
)
r = subprocess.run(
    [
        "ssh",
        "-i",
        "/Users/josephording/.ssh/id_ed25519_ihv_backup",
        "-o",
        "BatchMode=yes",
        "ihv@ihv-mac-studio",
        remote,
    ],
    input=sql,
    text=True,
    capture_output=True,
    check=True,
)
out = []
for row in csv.DictReader(io.StringIO(r.stdout)):
    f = gw.UplinkFrame()
    f.ParseFromString(bytes.fromhex(row["payload"]))
    b = f.phy_payload
    if len(b) > 10:
        out.append(
            {
                "time": row["captured_at"],
                "dev_addr": b[1:5][::-1].hex(),
                "counter16": int.from_bytes(b[6:8], "little"),
                "fopts": b[8 : 8 + (b[5] & 15)].hex(),
                "phy": b.hex(),
            }
        )
Path("tmp/task-packet-permanent/quad-history.json").write_text(
    json.dumps(out, indent=2) + "\n"
)
print(out)
