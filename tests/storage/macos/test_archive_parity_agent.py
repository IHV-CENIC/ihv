"""The archive parity wrapper and LaunchAgent run the payload module once a week."""

import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

from tests.support.shell_script_test_support import write_executable


def test_wrapper_passes_the_remote_state_and_each_argument(tmp_path: Path) -> None:
    """The wrapper names the bucket remote without a trailing slash and keeps state at home."""

    root = tmp_path / "payload"
    module = root / "storage/scripts/archive_parity/archive_parity.py"
    module.parent.mkdir(parents=True)
    module.write_text("")
    shutil.copyfile("storage/macos/run-archive-parity.sh", root / "run-archive-parity.sh")
    env_file = tmp_path / ".config/ihv/upload.env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text("S3_BUCKET=ihv-cenic/\nS3_ENDPOINT_URL=https://s3.example\n")
    calls = tmp_path / "calls"
    python = root / "python-fixture"
    write_executable(
        python,
        f"#!{sys.executable}\nimport sys,json,os\n"
        "if sys.argv[1:2] == ['-c']: raise SystemExit(0)\n"
        f"open({str(calls)!r}, 'w').write(json.dumps([sys.argv[1:], "
        "os.environ.get('RCLONE_S3_ENDPOINT'), os.environ.get('PYTHONPATH')]))\n",
    )

    result = subprocess.run(
        ["bash", str(root / "run-archive-parity.sh"), "--dry-run"],
        env={**os.environ, "HOME": str(tmp_path), "IHV_PYTHON": str(python)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    argv, endpoint, pythonpath = json.loads(calls.read_text())
    assert argv == [
        "-m",
        "storage.scripts.archive_parity.archive_parity",
        "--remote",
        ":s3:ihv-cenic",
        "--logs",
        f"{tmp_path}/Library/Logs/ihv/archive-parity",
        "--state-file",
        f"{tmp_path}/Library/Application Support/IHV/archive-parity-state.json",
        "--dry-run",
    ]
    assert endpoint == "https://s3.example"
    assert pythonpath.split(":")[0] == str(root)


def test_parity_has_its_own_weekly_schedule() -> None:
    """Launchd runs parity on Wednesday morning, never at load, apart from the other jobs."""

    with open("storage/macos/com.ihv.archive-parity.plist.tpl", "rb") as handle:
        agent = plistlib.load(handle)
    with open("storage/macos/com.ihv.checksum-audit.plist.tpl", "rb") as handle:
        audit = plistlib.load(handle)

    assert agent["Label"] == "com.ihv.archive-parity"
    assert agent["ProgramArguments"] == ["@@SCRIPTS_DIR@@/run-archive-parity.sh"]
    assert agent["StartCalendarInterval"] == {"Weekday": 3, "Hour": 5, "Minute": 0}
    assert agent["StartCalendarInterval"] != audit["StartCalendarInterval"]
    assert not agent.get("RunAtLoad")
    assert agent["StandardOutPath"].endswith("ihv-archive-parity.log")
