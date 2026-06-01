"""Regression coverage for the splat job-name refactor helpers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SH = REPO_ROOT / "splat" / "scripts" / "common.sh"
VERIFY_RUN_SH = REPO_ROOT / "splat" / "scripts" / "verify_run.sh"
CLEANUP_SCENE_SH = REPO_ROOT / "splat" / "scripts" / "cleanup_scene.sh"


def compute_job_name(prefix: str, scene_id: str, run_id: str) -> str:
    """Return the canonical bounded job name for one scene/run stage."""
    proc = run_shell(
        f"set -euo pipefail\nsource '{COMMON_SH}'\n"
        f"printf '%s\n' \"$(make_k8s_job_name '{prefix}' '{scene_id}' '{run_id}')\"\n"
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def test_verify_run_checks_only_current_bounded_name(tmp_path: Path) -> None:
    """Probe only the current bounded job name for the requested stage."""
    scene_id = "demo-scene"
    run_id = "run-id-with-extra-characters-1234567890"
    namespace = "demo-ns"
    current_job = compute_job_name("colmap-sfm", scene_id, run_id)
    historical_job = f"colmap-sfm-{scene_id}-{run_id}"

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "Path(os.environ['KUBECTL_LOG']).open('a', encoding='utf-8').write(\n"
        "    ' '.join(args) + '\\n'\n"
        ")\n"
        "if args[:2] == ['-n', 'demo-ns']:\n"
        "    args = args[2:]\n"
        f"current_job = 'job/{current_job}'\n"
        "if (\n"
        "    len(args) >= 2\n"
        "    and args[0] == 'get'\n"
        "    and args[1].startswith('job/')\n"
        "    and '-o' not in args\n"
        "):\n"
        "    raise SystemExit(0 if args[1] == current_job else 1)\n"
        "if (\n"
        "    len(args) >= 4\n"
        "    and args[0] == 'get'\n"
        "    and args[1] == current_job\n"
        "    and args[2] == '-o'\n"
        "):\n"
        "    expr = args[3]\n"
        "    if expr == 'jsonpath={.status.succeeded}':\n"
        "        print('1')\n"
        "    elif expr == 'jsonpath={.status.failed}':\n"
        "        print('0')\n"
        "    elif expr == 'jsonpath={.status.active}':\n"
        "        print('0')\n"
        "    else:\n"
        "        print(f'unhandled jsonpath: {expr}', file=sys.stderr)\n"
        "        raise SystemExit(1)\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "SCENE_CONFIG_LOADED": "1",
            "VERIFY_LOGS": "0",
            "VERIFY_STAGES": "colmap",
        }
    )

    proc = subprocess.run(
        ["bash", str(VERIFY_RUN_SH), scene_id, run_id, namespace],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    log_lines = kubectl_log.read_text(encoding="utf-8").splitlines()
    current_probe = f"-n {namespace} get job/{current_job}"
    historical_probe = f"-n {namespace} get job/{historical_job}"
    assert log_lines.count(current_probe) == 1
    assert historical_probe not in log_lines


def test_cleanup_scene_deletes_only_bounded_job_names(tmp_path: Path) -> None:
    """Delete only the canonical bounded job names for one scene/run pair."""
    scene_id = "demo-scene"
    run_id = "run-id-with-extra-characters-1234567890"
    namespace = "demo-ns"
    prefixes = ("colmap-sfm", "train-3dgs", "upload", "scene-runner")
    current_jobs = [compute_job_name(prefix, scene_id, run_id) for prefix in prefixes]

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "Path(os.environ['KUBECTL_LOG']).open('a', encoding='utf-8').write(\n"
        "    ' '.join(args) + '\\n'\n"
        ")\n"
        "raise SystemExit(0)\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "K8S_NAMESPACE": namespace,
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "SCENE_CONFIG_LOADED": "1",
        }
    )

    proc = subprocess.run(
        ["bash", str(CLEANUP_SCENE_SH), scene_id, run_id],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    log_lines = kubectl_log.read_text(encoding="utf-8").splitlines()
    expected_deletes = [
        f"-n {namespace} delete job {job_name} --ignore-not-found"
        for job_name in current_jobs
    ]
    assert sorted(log_lines) == sorted(expected_deletes)
