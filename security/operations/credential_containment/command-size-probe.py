import shlex
import subprocess

ssh = [
    "ssh",
    "-b",
    "192.168.2.6",
    "-i",
    "/Users/josephording/.ssh/id_ed25519_ihv_backup",
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=5",
    "ihv@ihv-mac-studio",
]
for size in (100, 2500):
    code = "print('passed')\n#" + "x" * size
    try:
        r = subprocess.run(
            ssh + ["python3 -c " + shlex.quote(code)],
            capture_output=True,
            text=True,
            timeout=8,
        )
        print(size, r.returncode, r.stdout.strip(), flush=True)
    except subprocess.TimeoutExpired:
        print(size, "timeout", flush=True)
