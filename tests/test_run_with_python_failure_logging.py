"""Regression tests for the Python-native failure logging wrapper."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from shell_script_test_support import read_lines, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_python_wrapper_persists_bundle_on_failure(tmp_path: Path) -> None:
    """Invoke the configured helper with the captured bundle after a child failure."""

    wrapper = REPO_ROOT / "scripts" / "run_with_python_failure_logging.py"
    alert_helper = tmp_path / "alert-helper.py"
    alert_log = tmp_path / "alert.log"
    helper = tmp_path / "persist-helper.py"
    helper_log = tmp_path / "helper.log"
    alert_script = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

Path(os.environ["ALERT_LOG"]).write_text("\\n".join(sys.argv[1:]) + "\\n", encoding="utf-8")
"""
    helper_script = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

Path(os.environ["HELPER_LOG"]).write_text("\\n".join(sys.argv[1:]) + "\\n", encoding="utf-8")
"""
    write_executable(alert_helper, alert_script)
    write_executable(
        helper,
        helper_script,
    )

    env = os.environ.copy()
    env.update(
        {
            "ALERT_LOG": str(alert_log),
            "FAILURE_ALERT_HELPER": str(alert_helper),
            "HELPER_LOG": str(helper_log),
            "K8S_NAMESPACE": "demo-ns",
            "PERSIST_PYTHON_K8S_LOGS_HELPER": str(helper),
            "RESOURCE_NAME": "demo-sts",
            "RESOURCE_TYPE": "statefulset",
        }
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(wrapper),
            "--",
            sys.executable,
            "-c",
            (
                "import sys; "
                "print('demo stdout'); "
                "print('demo stderr', file=sys.stderr); "
                "raise SystemExit(7)"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 7
    assert "demo stdout" in proc.stdout
    assert "demo stderr" in proc.stderr
    helper_lines = read_lines(helper_log)
    assert helper_lines[:7] == [
        "statefulset",
        "demo-sts",
        "demo-ns",
        "--reason",
        "wrapped command failed with exit code 7",
        "--tail",
        "2000",
    ]
    assert helper_lines[7] == "--include-dir"
    assert helper_lines[8]
    alert_lines = read_lines(alert_log)
    assert alert_lines[:7] == [
        "statefulset",
        "demo-sts",
        "demo-ns",
        "--reason",
        "wrapped command failed with exit code 7",
        "--exit-code",
        "7",
    ]
    assert alert_lines[7] == "--details-file"
    assert alert_lines[8]


def test_python_wrapper_skips_helper_on_success(tmp_path: Path) -> None:
    """Leave the helper untouched when the wrapped command succeeds."""

    wrapper = REPO_ROOT / "scripts" / "run_with_python_failure_logging.py"
    helper = tmp_path / "persist-helper.py"
    helper_log = tmp_path / "helper.log"
    write_executable(
        helper,
        "#!/usr/bin/env python3\n"
        "import os\n"
        "from pathlib import Path\n"
        'Path(os.environ["HELPER_LOG"]).write_text("unexpected\\n", encoding="utf-8")\n',
    )

    env = os.environ.copy()
    env.update(
        {
            "HELPER_LOG": str(helper_log),
            "PERSIST_PYTHON_K8S_LOGS_HELPER": str(helper),
        }
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(wrapper),
            "--",
            sys.executable,
            "-c",
            "print('ok')",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert proc.stdout.strip() == "ok"
    assert not helper_log.exists()


def test_python_wrapper_ignores_removed_job_name_alias(tmp_path: Path) -> None:
    """Persist metadata using POD_NAME when only the removed JOB_NAME alias exists."""

    wrapper = REPO_ROOT / "scripts" / "run_with_python_failure_logging.py"
    helper = tmp_path / "persist-helper.py"
    helper_log = tmp_path / "helper.log"
    helper_script = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

Path(os.environ["HELPER_LOG"]).write_text("\\n".join(sys.argv[1:]) + "\\n", encoding="utf-8")
"""
    write_executable(helper, helper_script)

    env = os.environ.copy()
    env.update(
        {
            "HELPER_LOG": str(helper_log),
            "JOB_NAME": "removed-alias",
            "PERSIST_PYTHON_K8S_LOGS_HELPER": str(helper),
            "POD_NAME": "demo-pod",
        }
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(wrapper),
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(4)",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 4
    assert read_lines(helper_log)[:3] == [
        "pod",
        "demo-pod",
        "ihv-cenic",
    ]
