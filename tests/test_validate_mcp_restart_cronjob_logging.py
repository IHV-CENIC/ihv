"""Regression coverage for failure-log persistence in the MCP restart validator."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_restart_validator_persists_deployment_failure_logs(tmp_path: Path) -> None:
    """Persist a structured S3 triage bundle when the deployment rollout check fails."""
    validator = REPO_ROOT / "mcp" / "scripts" / "validate_mcp_restart_cronjob.sh"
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
        "if args[:3] == ['get', 'cronjob', 'demo-cron'] and '-o' not in args:\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['get', 'cronjob', 'demo-cron', '-o']:\n"
        "    expr = args[4]\n"
        "    if 'spec.schedule' in expr:\n"
        "        print('0 3 * * *')\n"
        "    elif 'resources.requests.cpu' in expr:\n"
        "        print('100m 128Mi 500m 256Mi')\n"
        "    else:\n"
        "        print(f'unhandled cronjob jsonpath: {expr}', file=sys.stderr)\n"
        "        raise SystemExit(1)\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['create', 'job']:\n"
        "    if args[2].startswith('--from=cronjob/demo-cron'):\n"
        "        raise SystemExit(0)\n"
        "if args and args[0] == 'wait':\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['rollout', 'status', 'deployment/demo-deploy']:\n"
        "    print('deployment rollout failed', file=sys.stderr)\n"
        "    raise SystemExit(1)\n"
        "if args[:2] == ['describe', 'deployment/demo-deploy']:\n"
        "    print('deployment describe output')\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['get', 'deployment/demo-deploy', '-o']:\n"
        "    print('app=demo-deploy,')\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['get', 'rs', '-l', 'app=demo-deploy']:\n"
        "    print('demo-rs 1 1 1')\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['get', 'pods', '-l', 'app=demo-deploy']:\n"
        "    if any(part.startswith('jsonpath=') for part in args):\n"
        "        print('demo-deploy-pod')\n"
        "    else:\n"
        "        print('NAME READY STATUS')\n"
        "        print('demo-deploy-pod 1/1 CrashLoopBackOff')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['describe', 'pod/demo-deploy-pod']:\n"
        "    print('deployment pod describe output')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['logs', 'pod/demo-deploy-pod']:\n"
        "    if '--previous' in args:\n"
        "        print('deployment previous pod logs output')\n"
        "    else:\n"
        "        print('deployment pod logs output')\n"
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
        ["bash", str(validator), "demo-ns", "demo-cron", "demo-deploy"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 1
    persisted_root = (
        fake_s3_root / "ihv-cenic" / "_logs" / "deployment" / "demo-ns" / "demo-deploy"
    )
    bundles = list(persisted_root.iterdir())
    assert len(bundles) == 1
    bundle_dir = bundles[0]
    assert "deployment rollout failed after restart validation" in (
        bundle_dir / "metadata.txt"
    ).read_text(encoding="utf-8")
    assert "deployment describe output" in (
        bundle_dir / "deployment-describe.txt"
    ).read_text(encoding="utf-8")
    assert "demo-deploy-pod 1/1 CrashLoopBackOff" in (bundle_dir / "pods.txt").read_text(
        encoding="utf-8"
    )
    assert "deployment pod logs output" in (bundle_dir / "demo-deploy-pod-logs.txt").read_text(
        encoding="utf-8"
    )
    assert (
        "Persisted failure logs to s3://ihv-cenic/_logs/deployment/demo-ns/demo-deploy/"
        in proc.stderr
    )
