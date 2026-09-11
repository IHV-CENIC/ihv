import shlex
import subprocess
from pathlib import Path

remote = (
    "\nimport collections,json,pathlib,re\nrows=[]\nwith pathlib.Path('/Users/ihv/Library/"
    "Logs/ihv/chirpstack-archive-watchdog.log').open() as f:\n    for line in f:\n        "
    "if '2026-09-10' not in line or not line.startswith('{'): continue\n        try: d=jso"
    "n.loads(line)\n        except ValueError: continue\n        if 'observed_at' not in d"
    ": continue\n        rows.append(d)\nfor d in rows:\n    if not d.get('healthy') and '"
    "T15:2' <= d['observed_at'][10:15] <= 'T15:5':\n        print(json.dumps({'time':d['ob"
    "served_at'],'failed':[{'name':c['name'],'summary':re.sub(r'https?://\\S+','<URL>',c['"
    "summary'])} for c in d['checks'] if not c['ok']]}))\nfor d in rows[-3:]:\n    print(j"
    "son.dumps({'time':d['observed_at'],'healthy':d['healthy'],'checks':[{'name':c['name']"
    ",'ok':c['ok'],'summary':re.sub(r'https?://\\S+','<URL>',c['summary'])} for c in d['ch"
    "ecks']]}))\n"
)
result = subprocess.run(
    [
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
        "python3 -c " + shlex.quote(remote),
    ],
    text=True,
    capture_output=True,
    timeout=30,
)
Path("tmp/alerts-20260910/mac-watchdog-evidence.jsonl").write_text(result.stdout)
print(result.stdout)
raise SystemExit(result.returncode)
