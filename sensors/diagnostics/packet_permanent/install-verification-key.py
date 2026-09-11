import subprocess
import json
import shlex
from pathlib import Path

code = """import sys,json,os,shutil
from pathlib import Path
p=Path('/Users/ihv/chirpstack-docker/.env.local-archive')
assert p.stat().st_mode & 0o077 == 0
key=json.load(sys.stdin)['key']
assert all(c not in key for c in '\\n\\r$ ')
s=p.read_text();backup=p.with_name('.env.local-archive.before-storage-verification')
if not backup.exists():shutil.copy2(p,backup)
lines=[line for line in s.splitlines() if not line.startswith('ARCHIVE_THINGSBOARD_API_KEY=')]
p.write_text('\\n'.join(lines+['ARCHIVE_THINGSBOARD_API_KEY='+key])+'\\n');os.chmod(p,0o600)
print('Verification key installed in owner-only runtime environment')
"""
r = subprocess.run(
    [
        "ssh",
        "-i",
        "/Users/josephording/.ssh/id_ed25519_ihv_backup",
        "-o",
        "BatchMode=yes",
        "ihv@ihv-mac-studio",
        "python3 -c " + shlex.quote(code),
    ],
    input=json.dumps(
        {"key": Path("tmp/task-packet-permanent/verification-key.secret").read_text()}
    ),
    text=True,
    capture_output=True,
    check=True,
)
print(r.stdout)
