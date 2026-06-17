"""Regression coverage for S3-backed failure logging in the shared Kubernetes job waiter."""

from __future__ import annotations

import subprocess
from pathlib import Path

from shell_script_test_support import setup_fake_s3_failure_log_harness, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_wait_job_persists_failure_logs_to_s3(tmp_path: Path) -> None:
    """Persist a structured S3 triage bundle when the shared job wait helper fails."""
    wait_job = REPO_ROOT / "scripts" / "wait_job.sh"
    harness = setup_fake_s3_failure_log_harness(tmp_path)

    write_executable(
        harness.fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['-n', 'demo-ns']:\n"
        "    args = args[2:]\n"
        "if args and args[0] == 'wait':\n"
        "    print('timed out waiting for job', file=sys.stderr)\n"
        "    raise SystemExit(1)\n"
        "if args[:2] == ['describe', 'job/demo-job']:\n"
        "    print('job describe output')\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['get', 'pods', '-l', 'job-name=demo-job']:\n"
        "    if any(part.startswith('jsonpath=') for part in args):\n"
        "        print('demo-pod')\n"
        "    else:\n"
        "        print('NAME STATUS')\n"
        "        print('demo-pod Running')\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['logs', '-l', 'job-name=demo-job']:\n"
        "    print('job logs output')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['describe', 'pod/demo-pod']:\n"
        "    print('pod describe output')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['logs', 'pod/demo-pod']:\n"
        "    if '--previous' in args:\n"
        "        print('previous pod logs output')\n"
        "    else:\n"
        "        print('pod logs output')\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

    proc = subprocess.run(
        ["bash", str(wait_job), "demo-job", "demo-ns"],
        check=False,
        capture_output=True,
        text=True,
        env=harness.env,
    )

    assert proc.returncode == 1
    persisted_root = harness.persisted_log_root("job", "demo-ns", "demo-job")
    bundles = list(persisted_root.iterdir())
    assert len(bundles) == 1
    bundle_dir = bundles[0]
    assert "job wait for completion failed" in (bundle_dir / "metadata.txt").read_text(
        encoding="utf-8"
    )
    assert "job describe output" in (bundle_dir / "job-describe.txt").read_text(
        encoding="utf-8"
    )
    assert "demo-pod Running" in (bundle_dir / "pods.txt").read_text(encoding="utf-8")
    assert "job logs output" in (bundle_dir / "job-logs.txt").read_text(encoding="utf-8")
    assert "pod describe output" in (bundle_dir / "demo-pod-describe.txt").read_text(
        encoding="utf-8"
    )
    assert "pod logs output" in (bundle_dir / "demo-pod-logs.txt").read_text(encoding="utf-8")
    assert "previous pod logs output" in (bundle_dir / "demo-pod-previous-logs.txt").read_text(
        encoding="utf-8"
    )
    assert (
        "Persisted failure logs to s3://ihv-cenic/_logs/job/demo-ns/demo-job/" in proc.stderr
    )
