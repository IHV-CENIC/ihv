"""Keep the read-only audit independent of upload state and writer coordination."""

import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

import pytest
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize("audit_exit", [0, 7])
def test_independent_audit_reports_its_own_result(tmp_path: Path, audit_exit: int):
    """Audit errors cannot overwrite upload status or acquire the S3 writer lock."""
    root = tmp_path / "payload"
    root.mkdir()
    shutil.copyfile("storage/macos/run-checksum-audit.sh", root / "run-checksum-audit.sh")
    uploader = root / "upload_ihv_data.sh"
    write_executable(
        uploader,
        f'#!/bin/bash\necho "$UPLOAD_MODE:$DELETE_REMOVED" > "{tmp_path}/mode"\n'
        f"exit {audit_exit}\n",
    )
    calls = tmp_path / "calls"
    python = root / "python-fixture"
    write_executable(
        python,
        f"#!{sys.executable}\nimport sys,json,os\n"
        f"with open({str(calls)!r}, 'a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')\n"
        "if 'storage.scripts.locks.local_operation_lock' in sys.argv:\n"
        " os.environ['IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD']='1'\n"
        " command=sys.argv[sys.argv.index('--')+1:]\n"
        " os.execvp('bash',['bash',*command])\n",
    )
    result = subprocess.run(
        ["bash", str(root / "run-checksum-audit.sh")],
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "IHV_PYTHON": str(python),
            "IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD": "1",
            "CHECKSUM_AUDIT_LOCK_HELD": "0",
            "CHECKSUM_AUDIT_DISABLE_CAFFEINATE": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == audit_exit, result.stderr
    assert (tmp_path / "mode").read_text().strip() == "audit:0"
    records = [json.loads(line) for line in calls.read_text().splitlines()]
    local_lock = next(r for r in records if "storage.scripts.locks.local_operation_lock" in r)
    assert local_lock[local_lock.index("--lock-file") + 1].endswith("/checksum-audit.lock")
    assert not any("storage.scripts.locks.s3_operation_lock" in r for r in records)
    states = [r for r in records if "--state-file" in r]
    assert all(
        r[r.index("--state-file") + 1].endswith("/checksum-audit-state.json") for r in states
    )
    assert states[-1][states[-1].index("--status") + 1] == (
        "ok" if audit_exit == 0 else "failing"
    )


def test_audit_has_a_separate_weekly_launch_schedule():
    """Launchd owns the audit independently without starting it during installation."""
    with open("storage/macos/com.ihv.checksum-audit.plist.tpl", "rb") as handle:
        audit = plistlib.load(handle)
    assert audit["Label"] == "com.ihv.checksum-audit"
    assert audit["StartCalendarInterval"] == {"Weekday": 0, "Hour": 4, "Minute": 0}
    assert not audit.get("RunAtLoad")
    assert audit["StandardOutPath"].endswith("ihv-checksum-audit.log")


def test_audit_reads_at_low_io_priority():
    """The audit's hours of external-disk reads yield to the landing walk and bisync."""
    with open("storage/macos/com.ihv.checksum-audit.plist.tpl", "rb") as handle:
        audit = plistlib.load(handle)
    assert audit["LowPriorityIO"] is True
    assert "ProcessType" not in audit
