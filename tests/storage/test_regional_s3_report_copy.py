"""Reject incomplete report copies before publishing a completion record."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


@pytest.mark.parametrize(
    "scenario", ["complete", "copy-failure", "check-failure", "missing-check"]
)
def test_report_completion_requires_every_selected_byte_comparison(
    tmp_path: Path, scenario: str
) -> None:
    """Exercise the real shell with transfer failures and an omitted comparison."""
    root = Path(__file__).resolve().parents[2]
    document = next(
        yaml.safe_load_all((root / "storage/k8s/regional-s3-report-copy.job.yaml").read_text())
    )
    script = tmp_path / "copy.sh"
    script.write_text(document["data"]["copy.sh"])
    fake = tmp_path / "rclone"
    fake.write_text(
        f"#!{sys.executable}\n"
        + """import json,os,sys
from pathlib import Path
args=sys.argv[1:]; scenario=os.environ['SCENARIO']
with Path(os.environ['CALLS']).open('a') as f:f.write(json.dumps(args)+'\\n')
if args[0]=='lsf':
 print('# retained report.json');print('; retained report.json');print(' leading report.json ')
 for i in range(67054):print(f'report-{i}.json')
elif args[0]=='size':
 print(json.dumps({'count':67057,'bytes':188305559033}))
elif args[0]=='copy':
 if scenario=='copy-failure':sys.exit(7)
elif args[0]=='check':
 if scenario=='check-failure':
  Path(args[args.index('--combined')+1]).write_text('! retained report.json\\n')
  sys.exit(1)
 flag='--files-from-raw' if '--files-from-raw' in args else '--files-from'
 names=Path(args[args.index(flag)+1]).read_text().splitlines()
 if flag=='--files-from':
  names=[s.strip() for s in names if not s.strip().startswith(('#',';'))]
 if scenario=='missing-check':names=names[:-1]
 Path(args[args.index('--combined')+1]).write_text(''.join('= '+n+'\\n' for n in names))
elif args[0]!='copyto':raise AssertionError(args)
"""
    )
    fake.chmod(0o755)
    calls = tmp_path / "calls.jsonl"
    result = subprocess.run(
        ["bash", str(script)],
        env={
            **os.environ,
            "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
            "TMPDIR": str(tmp_path),
            "DEST_REGION": "east",
            "COPY_RUN_ID": "11111111-1111-1111-1111-111111111111",
            "AWS_ACCESS_KEY_ID": "synthetic",
            "AWS_SECRET_ACCESS_KEY": "synthetic",
            "SCENARIO": scenario,
            "CALLS": str(calls),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    commands = [json.loads(line) for line in calls.read_text().splitlines()]
    completed = [c for c in commands if c[0] == "copyto" and c[1].endswith("completion.txt")]
    assert (result.returncode == 0) is (scenario == "complete"), result.stderr
    assert bool(completed) is (scenario == "complete")
    saved_checks = [
        c for c in commands if c[0] == "copyto" and c[1].endswith("check-results.txt")
    ]
    assert bool(saved_checks) is (scenario != "copy-failure")
    assert all(c[0] not in {"delete", "purge", "sync", "move"} for c in commands)
    assert all(
        c[2].startswith("dest:ihv-cenic/") for c in commands if c[0] in {"copy", "copyto"}
    )
