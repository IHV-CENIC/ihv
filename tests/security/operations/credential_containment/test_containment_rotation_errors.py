"""Verify rotation failure reporting with local artifacts and synthetic SSH results."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
import stat
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "security/operations/credential_containment/run-archive-rotation.py"


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    "case", ["success", "rotation", "pause", "resume", "count", "timeout"]
)
def test_rotation_preserves_private_error_and_resume_guards(
    tmp_path, monkeypatch, capsys, existing, case
):
    """Save exact stderr only for rotation failure and retain pause/resume assertion order."""
    evidence = tmp_path / "tmp/task-credential-containment"
    evidence.mkdir(parents=True)
    (evidence / "device-token-plan.secret.json").write_text('{"synthetic":true}')
    error_path = evidence / "archive-rotation-error.secret.txt"
    old = "old error " * 100
    if existing:
        error_path.write_text(old)
        error_path.chmod(0o644)
    commands = []
    stderr = "synthetic café error\nsecond line\n"

    def run(command, **kwargs):
        commands.append(command)
        if len(commands) == 1:
            return subprocess.CompletedProcess(command, 7 if case == "pause" else 0)
        if len(commands) == 2:
            assert kwargs["input"] == '{"synthetic":true}'
            assert kwargs["timeout"] == 600
            if case == "timeout":
                raise subprocess.TimeoutExpired(command, 600)
            count = 25 if case == "count" else 26
            kwargs["stdout"].write("\n".join(json.dumps({"device": i}) for i in range(count)))
            return subprocess.CompletedProcess(
                command, 7 if case == "rotation" else 0, stderr=stderr
            )
        assert len(commands) == 3
        return subprocess.CompletedProcess(command, 7 if case == "resume" else 0)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(subprocess, "run", run)
    output = StringIO()
    failure = None
    with redirect_stdout(output):
        try:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        except (SystemExit, AssertionError, subprocess.TimeoutExpired) as exc:
            failure = exc
    expected_calls = 1 if case == "pause" else 3 if case in {"success", "resume"} else 2
    assert len(commands) == expected_calls
    assert "stop chirpstack-local-replay" in commands[0][-1]
    if expected_calls == 3:
        assert "start chirpstack-local-replay" in commands[-1][-1]
    if case == "rotation":
        assert isinstance(failure, SystemExit) and failure.code == 1
        assert error_path.read_text() == stderr
        assert stat.S_IMODE(error_path.stat().st_mode) == 0o600
        assert "Rotation stopped. Replay remains paused." in output.getvalue()
    else:
        assert (error_path.read_text() if error_path.exists() else None) == (
            old if existing else None
        )
        if existing:
            assert stat.S_IMODE(error_path.stat().st_mode) == 0o644
        assert (failure is None) == (case == "success")
    assert ("replay resumed" in output.getvalue()) == (case == "success")
    assert stderr not in output.getvalue()
    assert capsys.readouterr().err == ""


def test_private_error_closes_descriptor_when_permissions_fail(tmp_path, monkeypatch):
    """A permission failure must propagate without leaving an open descriptor."""
    import os

    from security.operations.credential_containment.private_error_file import (
        write_private_error,
    )

    descriptors = []
    failure = PermissionError("synthetic permission failure")

    def fail_permissions(descriptor, mode):
        descriptors.append(descriptor)
        raise failure

    monkeypatch.setattr(os, "fchmod", fail_permissions)
    path = tmp_path / "error.txt"
    with pytest.raises(PermissionError) as captured:
        write_private_error(path, "must not be written")
    assert captured.value is failure
    assert path.read_text() == ""
    with pytest.raises(OSError):
        os.fstat(descriptors[0])
