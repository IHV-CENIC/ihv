"""Regression tests for Nerfstudio standalone runner asset loading."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tests.support.shell_script_test_support import copy_executable, write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]
RUNNER_SH = REPO_ROOT / "splat" / "scripts" / "run_nerfstudio_standalone.sh"


def copy_runner_script(target_dir: Path) -> Path:
    """Copy the checked-in runner script into one temporary test directory."""
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = target_dir / "run_nerfstudio_standalone.sh"
    copy_executable(RUNNER_SH, copied)
    return copied


def test_run_nerfstudio_standalone_uses_sibling_helper_assets(tmp_path: Path) -> None:
    """Load helper assets from the runner directory used by the ConfigMap-mounted job."""
    runner_dir = tmp_path / "runner"
    runner_script = copy_runner_script(runner_dir)

    write_executable(
        runner_dir / "pipeline_common.sh",
        "#!/usr/bin/env bash\n"
        'die() { echo "$1" >&2; exit 1; }\n'
        'log() { echo "$*" >&2; }\n'
        "require() {\n"
        '  local name="$1"\n'
        '  [[ -n "${!name:-}" ]] || die "Missing required env var: ${name}"\n'
        "}\n"
        "timing_log() { :; }\n",
    )
    write_executable(
        runner_dir / "nerfstudio_command_helpers.sh",
        "#!/usr/bin/env bash\n"
        "ns_process_data() { echo process-ok; }\n"
        "ns_train() { echo train-ok; }\n",
    )
    write_executable(
        runner_dir / "nerfstudio_output_helpers.sh",
        "#!/usr/bin/env bash\n"
        'write_versions_json() { mkdir -p "$(dirname "$1")"; printf \'{}\\n\' >"$1"; }\n'
        "report_failure_context() { :; }\n",
    )

    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "frame001.jpg").write_text("jpg", encoding="utf-8")

    dataset_dir = tmp_path / "dataset"
    output_dir = tmp_path / "output"
    logs_dir = tmp_path / "logs"
    status_file = tmp_path / "status" / "train.status"

    env = os.environ.copy()
    env.update(
        {
            "RUN_ID": "demo-run",
            "LOCAL_INPUT_DIR": str(input_dir),
            "NS_DATASET_DIR": str(dataset_dir),
            "NS_OUTPUT_DIR": str(output_dir),
            "NS_LOGS_DIR": str(logs_dir),
            "STATUS_FILE": str(status_file),
        }
    )

    proc = subprocess.run(
        ["bash", str(runner_script)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert status_file.read_text(encoding="utf-8").strip() == "success"
    assert (output_dir / ".nerfstudio-job-complete").is_file()
    assert (logs_dir / "versions.json").is_file()
    assert (output_dir / "metadata" / "versions.json").is_file()


def test_run_nerfstudio_standalone_rejects_removed_image_helper_layout(
    tmp_path: Path,
) -> None:
    """Reject the removed image-helper layout when sibling assets are absent."""
    runner_dir = tmp_path / "runner"
    runner_script = copy_runner_script(runner_dir)

    removed_layout_dir = tmp_path / "images" / "splat-trainer"
    removed_layout_dir.mkdir(parents=True)
    write_executable(removed_layout_dir / "pipeline_common.sh", "#!/usr/bin/env bash\n")
    write_executable(
        removed_layout_dir / "nerfstudio_command_helpers.sh", "#!/usr/bin/env bash\n"
    )
    write_executable(
        removed_layout_dir / "nerfstudio_output_helpers.sh", "#!/usr/bin/env bash\n"
    )

    proc = subprocess.run(
        ["bash", str(runner_script)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert proc.returncode != 0
    assert "pipeline_common.sh" in proc.stderr
