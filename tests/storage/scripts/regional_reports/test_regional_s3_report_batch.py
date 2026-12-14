"""Keep exact batch coverage, raw names, and persisted completion behind byte checks."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize(
    "scenario",
    [
        "complete",
        "last-batch",
        "preflight",
        "changed-list",
        "list-count",
        "record-bytes",
        "versioning-disabled",
        "wrong-region",
        "invalid-index",
        "invalid-run",
        "copy-failure",
        "check-failure",
        "missing-check",
        "duplicate-check",
        "extra-error",
    ],
)
def test_batch_guards_reads_and_requires_exact_downloaded_coverage(
    tmp_path: Path, scenario: str
) -> None:
    """Run the worker with malformed selections and plausible false comparison receipts."""
    root = Path(__file__).resolve().parents[4]
    names = (
        "# retained report.json\n; retained report.json\n leading report.json \n"
        + "".join(f"report-{i}.json\n" for i in range(70218))
    )
    if scenario == "list-count":
        names = names.rsplit("\n", 2)[0] + "\n"
    retained = tmp_path / "retained.txt"
    retained.write_text(names)
    fake = tmp_path / "rclone"
    write_executable(
        fake,
        f"#!{sys.executable}\n"
        + """import json,os,sys
from pathlib import Path
args=sys.argv[1:]; scenario=os.environ['SCENARIO']
with Path(os.environ['CALLS']).open('a') as f:f.write(json.dumps(args)+'\\n')
if args[0]=='backend':
 assert args[1:3]==['versioning','dest:ihv-cenic']
 assert len(args)==11, args
 print(json.dumps('Suspended' if scenario=='versioning-disabled' else 'Enabled'))
elif args[0]=='copyto' and args[1].startswith('dest:'):
 target=Path(args[2])
 if args[1].endswith('source-files.txt'):
  data=Path(os.environ['RETAINED']).read_text()
  target.write_text(data+('unexpected.json\\n' if scenario=='changed-list' else ''))
 elif args[1].endswith('source-size.json'):
  target.write_text(json.dumps({'count':70221,
   'bytes':194249053120 if scenario=='record-bytes' else 194249053121}))
 else:raise AssertionError(args)
elif args[0]=='copy':
 assert '--files-from-raw' in args and args[args.index('--bwlimit')+1]=='16M'
 if scenario=='copy-failure':sys.exit(7)
elif args[0]=='check':
 assert '--download' in args and '--one-way' in args and '--files-from-raw' in args
 names=Path(args[args.index('--files-from-raw')+1]).read_text().splitlines()
 if scenario=='check-failure':
  Path(args[args.index('--combined')+1]).write_text('! '+names[0]+'\\n');sys.exit(1)
 if scenario=='missing-check':names=names[:-1]
 if scenario=='duplicate-check':names[-1]=names[0]
 content=''.join('= '+n+'\\n' for n in names)
 if scenario=='extra-error':content+='! unexpected.json\\n'
 Path(args[args.index('--combined')+1]).write_text(content)
elif args[0]=='copyto':pass
else:raise AssertionError(args)
""",
    )
    calls = tmp_path / "calls.jsonl"
    result = subprocess.run(
        [
            "bash",
            str(root / "storage/scripts/regional_reports/copy_regional_s3_report_batch.sh"),
        ],
        env={
            **os.environ,
            "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
            "TMPDIR": str(tmp_path),
            "AWS_ACCESS_KEY_ID": "synthetic",
            "AWS_SECRET_ACCESS_KEY": "synthetic",
            "DEST_REGION": "central" if scenario == "wrong-region" else "east",
            "COPY_RUN_ID": "11111111-1111-1111-1111-111111111111",
            "RESUME_SOURCE_RUN_ID": (
                "../bad"
                if scenario == "invalid-run"
                else "22222222-2222-2222-2222-222222222222"
            ),
            "EXPECTED_SOURCE_LIST_SHA256": hashlib.sha256(names.encode()).hexdigest(),
            "EXPECTED_SOURCE_COUNT": "70221",
            "EXPECTED_SOURCE_BYTES": "194249053121",
            "JOB_COMPLETION_INDEX": (
                "70"
                if scenario == "last-batch"
                else "00"
                if scenario == "invalid-index"
                else "0"
            ),
            "BATCH_PREFLIGHT_ONLY": "true" if scenario == "preflight" else "false",
            "SCENARIO": scenario,
            "CALLS": str(calls),
            "RETAINED": str(retained),
        },
        capture_output=True,
        text=True,
        timeout=15,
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
    completed = [c for c in writes if c[2].endswith("batch-completion.json")]
    assert (result.returncode == 0) is (scenario in {"complete", "last-batch", "preflight"}), (
        result.stderr
    )
    assert bool(completed) is (scenario in {"complete", "last-batch"})
    if scenario in {"complete", "last-batch"}:
        index = 70 if scenario == "last-batch" else 0
        subset = names.splitlines(keepends=True)[index * 1000 : (index + 1) * 1000]
        assert (tmp_path / "batch-files.txt").read_text() == "".join(subset)
        receipt = json.loads((tmp_path / "batch-completion.json").read_text())
        assert receipt["batchCount"] == len(subset) == (221 if index == 70 else 1000)
        assert (
            receipt["batchListSHA256"] == hashlib.sha256("".join(subset).encode()).hexdigest()
        )
    if scenario in {
        "preflight",
        "changed-list",
        "list-count",
        "record-bytes",
        "versioning-disabled",
        "wrong-region",
        "invalid-index",
        "invalid-run",
    }:
        assert not writes
    assert all(c[0] not in {"delete", "purge", "sync", "move"} for c in commands)
    assert all(c[2].startswith("dest:ihv-cenic/") for c in writes)


def test_indexed_manifest_covers_all_names_with_bounded_workers() -> None:
    """Bind complete index coverage to the actual worker limits and Secret references."""
    root = Path(__file__).resolve().parents[4]
    job = yaml.safe_load(
        (root / "storage/k8s/regional-s3-report-batches.job.yaml").read_text()
    )
    spec = job["spec"]
    pod = spec["template"]["spec"]
    container = pod["containers"][0]
    assert spec["completionMode"] == "Indexed"
    assert spec["completions"] == (70221 + 999) // 1000 == 71
    assert spec["parallelism"] == 2 and spec["backoffLimit"] == 0
    assert spec["activeDeadlineSeconds"] == 43200
    assert pod["activeDeadlineSeconds"] == 10800
    assert pod["automountServiceAccountToken"] is False and pod["restartPolicy"] == "Never"
    assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-east"
    assert "@sha256:" in container["image"]
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert all("persistentVolumeClaim" not in v for v in pod["volumes"])
    env = {e["name"]: e for e in container["env"]}
    assert env["DEST_REGION"]["value"] == "east"
    assert env["EXPECTED_SOURCE_COUNT"]["value"] == "70221"
    assert env["RESUME_SOURCE_RUN_ID"]["value"] == "668b288a-10f9-4ead-bfb8-a42bbb59329c"
    assert (
        env["AWS_SECRET_ACCESS_KEY"]["valueFrom"]["secretKeyRef"]["name"] == "s3-credentials"
    )
