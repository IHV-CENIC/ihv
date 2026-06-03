"""Regression coverage for statefulset triage bundles in the capture helper."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_persist_k8s_failure_logs_captures_statefulset_pod_logs(
    tmp_path: Path,
) -> None:
    """Persist one statefulset bundle with controller revisions and pod logs."""
    persist_logs = REPO_ROOT / "scripts" / "persist_k8s_failure_logs.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_s3_root = tmp_path / "fake-s3"
    fake_s3_root.mkdir()

    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['-n', 'demo-ns']:\n"
        "    args = args[2:]\n"
        "if args[:2] == ['describe', 'statefulset/demo-sts']:\n"
        "    print('statefulset describe output')\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['rollout', 'status', 'statefulset/demo-sts']:\n"
        "    print('statefulset rollout complete')\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['get', 'statefulset/demo-sts', '-o']:\n"
        "    print('app=demo-sts,component=api,')\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['get', 'controllerrevisions', '-l', 'app=demo-sts,component=api']:\n"
        "    print('NAME REVISION')\n"
        "    print('demo-sts-7d95d4c9c7 3')\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['get', 'pods', '-l', 'app=demo-sts,component=api']:\n"
        "    if any(part.startswith('jsonpath=') for part in args):\n"
        "        print('demo-sts-0')\n"
        "    else:\n"
        "        print('NAME STATUS')\n"
        "        print('demo-sts-0 Running')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['describe', 'pod/demo-sts-0']:\n"
        "    print('pod describe output')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['logs', 'pod/demo-sts-0']:\n"
        "    if '--previous' in args:\n"
        "        print('previous pod logs output')\n"
        "    else:\n"
        "        print('pod logs output')\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )
    write_executable(
        fake_bin / "aws",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import shutil\n"
        "import sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "if args[:1] == ['--endpoint-url']:\n"
        "    args = args[2:]\n"
        "if args[:3] != ['s3', 'cp', '--recursive']:\n"
        "    print(f'unhandled aws args: {args}', file=sys.stderr)\n"
        "    raise SystemExit(1)\n"
        "src = Path(args[3])\n"
        "dest = args[4]\n"
        "bucket_and_key = dest[5:].rstrip('/')\n"
        "bucket, key = bucket_and_key.split('/', 1)\n"
        "target = Path(os.environ['FAKE_S3_ROOT']) / bucket / key\n"
        "target.mkdir(parents=True, exist_ok=True)\n"
        "for entry in src.rglob('*'):\n"
        "    rel = entry.relative_to(src)\n"
        "    out = target / rel\n"
        "    if entry.is_dir():\n"
        "        out.mkdir(parents=True, exist_ok=True)\n"
        "    else:\n"
        "        out.parent.mkdir(parents=True, exist_ok=True)\n"
        "        shutil.copy2(entry, out)\n"
        "raise SystemExit(0)\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "FAKE_S3_ROOT": str(fake_s3_root),
            "LOG_S3_BUCKET": "ihv-cenic",
            "LOG_S3_PREFIX": "_logs",
            "LOG_S3_ENDPOINT_URL": "https://s3.example.invalid",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )

    proc = subprocess.run(
        [
            "bash",
            str(persist_logs),
            "statefulset",
            "demo-sts",
            "demo-ns",
            "--reason",
            "rollout failed",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    persisted_root = (
        fake_s3_root / "ihv-cenic" / "_logs" / "statefulset" / "demo-ns" / "demo-sts"
    )
    bundles = list(persisted_root.iterdir())
    assert len(bundles) == 1
    bundle_dir = bundles[0]
    assert "rollout failed" in (bundle_dir / "metadata.txt").read_text(encoding="utf-8")
    assert "statefulset describe output" in (
        bundle_dir / "statefulset-describe.txt"
    ).read_text(encoding="utf-8")
    assert "demo-sts-7d95d4c9c7 3" in (bundle_dir / "controllerrevisions.txt").read_text(
        encoding="utf-8"
    )
    assert "demo-sts-0 Running" in (bundle_dir / "pods.txt").read_text(encoding="utf-8")
    assert "pod describe output" in (bundle_dir / "demo-sts-0-describe.txt").read_text(
        encoding="utf-8"
    )
    assert "pod logs output" in (bundle_dir / "demo-sts-0-logs.txt").read_text(
        encoding="utf-8"
    )
    assert "previous pod logs output" in (
        bundle_dir / "demo-sts-0-previous-logs.txt"
    ).read_text(encoding="utf-8")
    assert (
        "Persisted failure logs to s3://ihv-cenic/_logs/statefulset/demo-ns/demo-sts/"
        in proc.stderr
    )
