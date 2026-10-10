"""Verify retained report selections before a Central resume can write objects."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


@pytest.mark.parametrize(
    "scenario",
    [
        "complete",
        "preflight",
        "missing-list",
        "changed-list",
        "list-count",
        "record-count",
        "record-bytes",
        "script-hash",
        "invalid-run",
        "wrong-region",
        "invalid-mode",
        "copy-failure",
        "check-failure",
        "missing-check",
    ],
)
def test_resume_guards_selection_before_writes_and_retains_full_check(
    tmp_path: Path, scenario: str
) -> None:
    """Wrong retained inputs stop writes; valid resumes still need every byte comparison."""
    root = Path(__file__).resolve().parents[1]
    original = next(
        yaml.safe_load_all((root / "storage/k8s/regional-s3-report-copy.job.yaml").read_text())
    )["data"]["copy.sh"]
    original_path = tmp_path / "original.sh"
    original_path.write_text(original)
    wrapper = (root / "storage/scripts/resume_regional_s3_report_copy.sh").read_text()
    script = tmp_path / "resume.sh"
    script.write_text(wrapper.replace("/original/copy.sh", str(original_path)))
    names = (
        "# retained report.json\n; retained report.json\n leading report.json \n"
        + "".join(f"report-{i}.json\n" for i in range(67054))
    )
    retained = tmp_path / "retained.txt"
    retained.write_text(names)
    fake = tmp_path / "rclone"
    fake.write_text(
        f"#!{sys.executable}\n"
        + """import json,os,sys
from pathlib import Path
args=sys.argv[1:]; scenario=os.environ['SCENARIO']
with Path(os.environ['CALLS']).open('a') as f:f.write(json.dumps(args)+'\\n')
if args[0]=='copyto' and args[1].startswith('dest:'):
 target=Path(args[2])
 if args[1].endswith('source-files.txt'):
  if scenario=='missing-list':sys.exit(41)
  data=Path(os.environ['RETAINED']).read_text()
  if scenario=='changed-list':data+='unexpected.json\\n'
  target.write_text(data)
 elif args[1].endswith('source-size.json'):
  target.write_text(json.dumps({'count':67056 if scenario=='record-count' else 67057,
   'bytes':188305559032 if scenario=='record-bytes' else 188305559033}))
 else:raise AssertionError(args)
elif args[0]=='copy':
 if scenario=='copy-failure':sys.exit(7)
elif args[0]=='check':
 if scenario=='check-failure':
  Path(args[args.index('--combined')+1]).write_text('! retained report.json\\n')
  sys.exit(1)
 assert '--download' in args and '--one-way' in args
 assert '--files-from-raw' in args
 names=Path(args[args.index('--files-from-raw')+1]).read_text().splitlines()
 if scenario=='missing-check':names=names[:-1]
 Path(args[args.index('--combined')+1]).write_text(''.join('= '+n+'\\n' for n in names))
elif args[0]=='copyto':pass
else:raise AssertionError(args)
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
            "DEST_REGION": "east" if scenario == "wrong-region" else "central",
            "COPY_RUN_ID": "11111111-1111-1111-1111-111111111111",
            "RESUME_SOURCE_RUN_ID": "../bad" if scenario == "invalid-run" else "2222-3333",
            "EXPECTED_SOURCE_LIST_SHA256": hashlib.sha256(names.encode()).hexdigest(),
            "EXPECTED_SOURCE_COUNT": "67058" if scenario == "list-count" else "67057",
            "EXPECTED_SOURCE_BYTES": "188305559033",
            "EXPECTED_ORIGINAL_SCRIPT_SHA256": (
                "0" * 64
                if scenario == "script-hash"
                else hashlib.sha256(original.encode()).hexdigest()
            ),
            "RESUME_PREFLIGHT_ONLY": (
                "true"
                if scenario == "preflight"
                else "maybe"
                if scenario == "invalid-mode"
                else "false"
            ),
            "AWS_ACCESS_KEY_ID": "synthetic",
            "AWS_SECRET_ACCESS_KEY": "synthetic",
            "SCENARIO": scenario,
            "CALLS": str(calls),
            "RETAINED": str(retained),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    commands = (
        [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
    )
    writes = [
        c
        for c in commands
        if c[0] == "copy" or (c[0] == "copyto" and c[2].startswith("dest:"))
    ]
    completed = [c for c in writes if c[0] == "copyto" and c[1].endswith("completion.txt")]
    assert (result.returncode == 0) is (scenario in {"complete", "preflight"}), result.stderr
    assert bool(completed) is (scenario == "complete")
    input_failure = scenario not in {
        "complete",
        "copy-failure",
        "check-failure",
        "missing-check",
    }
    if input_failure:
        assert not writes
    if scenario in {"complete", "preflight"}:
        assert (tmp_path / "source-files.txt").read_text() == names
    if scenario == "preflight":
        assert "Resume inputs verified. No copy started." in result.stdout
        assert len(commands) == 2
    if scenario == "complete":
        copied = next(c for c in commands if c[0] == "copy")
        checked = next(c for c in commands if c[0] == "check")
        assert copied[copied.index("--files-from-raw") + 1] == str(
            tmp_path / "source-files.txt"
        )
        assert checked[checked.index("--files-from-raw") + 1] == str(
            tmp_path / "source-files.txt"
        )
        assert "--download" in checked and "--one-way" in checked
        assert "--bwlimit" in copied and copied[copied.index("--bwlimit") + 1] == "32M"
    saved_checks = [
        c for c in writes if c[0] == "copyto" and c[1].endswith("check-results.txt")
    ]
    assert bool(saved_checks) is (scenario in {"complete", "check-failure", "missing-check"})
    assert all(
        c[0] not in {"lsf", "size", "delete", "purge", "sync", "move"} for c in commands
    )
    assert all(c[2].startswith("dest:ihv-cenic/") for c in writes)
    assert all(
        c[1].startswith("dest:ihv-cenic/_backups/dagster-report-copy/v1/2222-3333/central/")
        for c in commands
        if c[0] == "copyto" and c[1].startswith("dest:")
    )


def test_resume_manifest_pins_prior_selection_and_original_workflow() -> None:
    """The Central resume retains image, resources, original code and selection guards."""
    root = Path(__file__).resolve().parents[1]
    base = list(
        yaml.safe_load_all((root / "storage/k8s/regional-s3-report-copy.job.yaml").read_text())
    )
    resume = yaml.safe_load(
        (root / "storage/k8s/regional-s3-report-resume.job.yaml").read_text()
    )
    original = base[1]
    pod = resume["spec"]["template"]["spec"]
    container = pod["containers"][0]
    expected = {x["name"]: x.get("value") for x in container["env"]}
    assert expected["DEST_REGION"] == "central"
    assert expected["RESUME_SOURCE_RUN_ID"] == "87750788-316d-421b-9086-0a01f541537e"
    assert (
        expected["EXPECTED_SOURCE_LIST_SHA256"]
        == "2f0470850f6b36a1ff16f6319b1a9b6e65488cd45eeda9daeb3eb4e96996b166"
    )
    assert expected["EXPECTED_SOURCE_COUNT"] == "70221"
    assert expected["EXPECTED_SOURCE_BYTES"] == "194249053121"
    assert (
        expected["EXPECTED_ORIGINAL_SCRIPT_SHA256"]
        == hashlib.sha256(base[0]["data"]["copy.sh"].encode()).hexdigest()
    )
    assert "RESUME_PREFLIGHT_ONLY" not in expected
    assert container["image"] == original["spec"]["template"]["spec"]["containers"][0]["image"]
    assert (
        container["resources"]
        == original["spec"]["template"]["spec"]["containers"][0]["resources"]
    )
    assert resume["spec"]["backoffLimit"] == 0
    assert resume["spec"]["activeDeadlineSeconds"] == 43200
    assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-central"
    assert pod["automountServiceAccountToken"] is False
    assert all("persistentVolumeClaim" not in v for v in pod["volumes"])
    assert (
        next(v for v in pod["volumes"] if v["name"] == "code")["configMap"]["name"]
        == base[0]["metadata"]["name"]
    )
