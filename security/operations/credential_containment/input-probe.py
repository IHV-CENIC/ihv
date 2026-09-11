import json
import subprocess
import shlex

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
code = (
    "import sys,json;print('started',file=sys.stderr,flush=True);x=json.load(sys.stdin);pr"
    "int(len(x['tokens']))"
)
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin; cd /Us"
    "ers/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f docker-compose"
    ".local-archive.yml exec -T chirpstack-local-replay python -c "
) + shlex.quote(code)
try:
    r = subprocess.run(
        ssh + [command],
        input=json.dumps({"tokens": {str(i): "x" * 64 for i in range(29)}}),
        text=True,
        capture_output=True,
        timeout=10,
    )
    print(r.returncode, r.stdout, r.stderr)
except subprocess.TimeoutExpired as e:
    print("timeout", e.stdout, e.stderr)
