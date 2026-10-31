"""Exercise first-owner initialization without an externally exposed empty instance."""

import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "coder/scripts/deploy.sh"


@pytest.mark.parametrize("first_status,create_status", [(404, 201), (200, 201), (404, 500)])
def test_coder_opens_public_access_only_after_private_initialization(
    tmp_path: Path, first_status: int, create_status: int
) -> None:
    """Run the real deploy orchestration against deterministic CLI/HTTP adapters."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "events.jsonl"
    stub = bin_dir / "adapter"
    stub.write_text("""#!/usr/bin/env python3
import base64,json,os,sys,time
from pathlib import Path
name=Path(sys.argv[0]).name;args=sys.argv[1:]
def log(event):
 with open(os.environ['EVENT_LOG'],'a') as f:f.write(json.dumps(event)+'\\n')
log({'tool':name,'args':args})
if name=='kubectl':
 if 'port-forward' in args:
  print('Forwarding from 127.0.0.1:41999 -> 7080',flush=True)
  while True:time.sleep(1)
 if 'can-i' in args:print('yes')
 elif 'get' in args and 'postgresql' in args:print('Running')
 elif 'get' in args and 'secret' in args:
  if 'coder-db-url' in args:sys.exit(1)
  if any('jsonpath' in a for a in args):
   print(base64.b64encode(b'fixture-db-password').decode())
 elif 'create' in args and 'secret' in args:print('{}')
 elif '-f' in args and args[args.index('-f')+1]=='-':sys.stdin.read()
elif name=='helm' and args[0]=='status':sys.exit(1)
elif name=='curl':
 url=args[-1]
 if '/api/v2/users/first' in url:
  if '--data-binary' in args:
   payload=Path(args[args.index('--data-binary')+1].removeprefix('@'))
   record=json.loads(payload.read_text())
   assert record['email']=='owner@example.test'
   assert record['password']=='fixture-owner-password'
   assert payload.stat().st_mode & 0o077==0
   log({'event':'owner-post','url':url})
   status=os.environ['CREATE_STATUS']
  else:status=os.environ['FIRST_STATUS']
  if '-o' in args:Path(args[args.index('-o')+1]).write_text('{}')
  print(status,end='')
""")
    stub.chmod(0o755)
    for name in ("kubectl", "helm", "curl"):
        (bin_dir / name).symlink_to(stub)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "CODER_USER=owner\nCODER_EMAIL=owner@example.test\nCODER_PASS=fixture-owner-password\n"
    )
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CODER_ENV_FILE": str(env_file),
        "EVENT_LOG": str(log),
        "FIRST_STATUS": str(first_status),
        "CREATE_STATUS": str(create_status),
    }
    result = subprocess.run(
        ["bash", str(DEPLOY)], env=env, capture_output=True, text=True, timeout=40
    )
    events = [json.loads(s) for s in log.read_text().splitlines()]
    upgrades = [
        (i, e)
        for i, e in enumerate(events)
        if e.get("tool") == "helm" and e["args"][0] == "upgrade"
    ]
    assert "coder.ingress.enable=false" in upgrades[0][1]["args"]
    assert "fixture-owner-password" not in log.read_text()
    first_calls = [
        (i, e)
        for i, e in enumerate(events)
        if e.get("tool") == "curl" and "/api/v2/users/first" in e["args"][-1]
    ]
    assert first_calls and all(
        e["args"][-1].startswith("http://127.0.0.1:") for _, e in first_calls
    )
    if first_status == 404 and create_status != 201:
        assert result.returncode != 0
        assert len(upgrades) == 1
        assert not any(
            e.get("tool") == "kubectl"
            and "delete" in e["args"]
            and "networkpolicy" in e["args"]
            for e in events
        )
    else:
        assert result.returncode == 0, result.stderr
        assert "coder.ingress.enable=true" in upgrades[-1][1]["args"]
        assert upgrades[-1][0] > first_calls[-1][0]
        assert any(
            e.get("tool") == "kubectl"
            and "delete" in e["args"]
            and "networkpolicy" in e["args"]
            for e in events
        )
