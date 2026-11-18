"""Regression tests for the direct Nerfstudio command shell helpers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
COMMAND_HELPERS = (
    REPO_ROOT / "splat" / "images" / "splat-trainer" / "nerfstudio_command_helpers.sh"
)


def run_helper_shell(script: str, path_dir: Path) -> subprocess.CompletedProcess[str]:
    """Run one shell snippet against the Nerfstudio helper library with a controlled PATH."""
    env = os.environ.copy()
    env["PATH"] = str(path_dir)
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


@pytest.mark.parametrize(
    ("func_name", "cli_name", "module_name"),
    [
        ("ns_process_data", "ns-process-data", "nerfstudio.scripts.process_data"),
        ("ns_train", "ns-train", "nerfstudio.scripts.train"),
        ("ns_export", "ns-export", "nerfstudio.scripts.exporter"),
        ("ns_render", "ns-render", "nerfstudio.scripts.render"),
    ],
)
def test_nerfstudio_command_helpers_prefer_console_scripts(
    tmp_path: Path,
    func_name: str,
    cli_name: str,
    module_name: str,
) -> None:
    """Prefer the Nerfstudio console script when it is available on PATH."""
    write_executable(
        tmp_path / cli_name,
        "#!/bin/bash\nprintf 'cli:%s\\n' \"$*\"\n",
    )
    write_executable(
        tmp_path / "python3",
        "#!/bin/bash\nprintf 'python:%s\\n' \"$*\"\n",
    )

    proc = run_helper_shell(
        f"set -euo pipefail\nsource '{COMMAND_HELPERS}'\n{func_name} alpha beta\n",
        tmp_path,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "cli:alpha beta"
    assert module_name not in proc.stdout


@pytest.mark.parametrize(
    ("func_name", "module_name"),
    [
        ("ns_process_data", "nerfstudio.scripts.process_data"),
        ("ns_train", "nerfstudio.scripts.train"),
        ("ns_export", "nerfstudio.scripts.exporter"),
        ("ns_render", "nerfstudio.scripts.render"),
    ],
)
def test_nerfstudio_command_helpers_use_python_modules_without_console_scripts(
    tmp_path: Path,
    func_name: str,
    module_name: str,
) -> None:
    """Use the module entrypoint when the console script is absent."""
    write_executable(
        tmp_path / "python3",
        "#!/bin/bash\nprintf 'python:%s\\n' \"$*\"\n",
    )

    proc = run_helper_shell(
        f"set -euo pipefail\nsource '{COMMAND_HELPERS}'\n{func_name} alpha beta\n",
        tmp_path,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == f"python:-m {module_name} alpha beta"
