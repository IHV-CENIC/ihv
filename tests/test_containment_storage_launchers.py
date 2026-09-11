"""Verify storage launchers with real local reports and a synthetic SSH process."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import stat
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTICS = ROOT / "security/operations/credential_containment"
LAUNCHERS = {
    "fixed": (
        "run-fixed-verification.py",
        "fixed-frames",
        "fixed-frame-storage.jsonl",
        "storage-error.secret.txt",
    ),
    "rotation": (
        "run-storage-verification.py",
        "latest",
        "post-rotation-storage.jsonl",
        "storage-error.secret.txt",
    ),
    "fresh": (
        "assurance/run-fresh-storage.py",
        "assurance",
        "assurance/fresh-storage.jsonl",
        "assurance/storage-error.secret.txt",
    ),
}


def _run_launcher(tmp_path, monkeypatch, name, status, existing):
    """Capture stdin, report files, error permissions, stdout, and exit without SSH."""
    launcher, source, report, error = LAUNCHERS[name]
    evidence = tmp_path / "tmp/task-credential-containment"
    (evidence / "assurance").mkdir(parents=True, exist_ok=True)
    source_text = (DIAGNOSTICS / "storage_verification_payload.py").read_text()
    error_path = evidence / error
    if existing:
        error_path.write_text("old error")
        error_path.chmod(0o644)
    calls = []

    def run(command, **kwargs):
        calls.append((command, {k: v for k, v in kwargs.items() if k != "stdout"}))
        assert kwargs["stdout"].name == "tmp/task-credential-containment/" + report
        if status == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        kwargs["stdout"].write("synthetic report\n")
        return subprocess.CompletedProcess(command, status, stderr="synthetic private error\n")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(subprocess, "run", run)
    output = StringIO()
    with redirect_stdout(output):
        try:
            runpy.run_path(str(DIAGNOSTICS / launcher), run_name="__main__")
        except SystemExit as exc:
            result = ("exit", exc.code)
        except subprocess.TimeoutExpired as exc:
            result = ("timeout", exc.timeout)
    return {
        "calls": calls,
        "output": output.getvalue(),
        "result": result,
        "report": (evidence / report).read_text(),
        "error": error_path.read_text() if error_path.exists() else None,
        "mode": stat.S_IMODE(error_path.stat().st_mode) if error_path.exists() else None,
        "source": source_text,
    }


@pytest.mark.parametrize("name", LAUNCHERS)
@pytest.mark.parametrize("status", [0, 7, "timeout"])
@pytest.mark.parametrize("existing", [False, True])
def test_storage_launchers_preserve_reports_and_private_errors(
    tmp_path, monkeypatch, name, status, existing
):
    """Preserve report streaming, timeout/exit behavior, and mode tightening on error."""
    result = _run_launcher(tmp_path, monkeypatch, name, status, existing)
    command, kwargs = result["calls"][0]
    assert command[-1].endswith("python - " + LAUNCHERS[name][1])
    assert command[:4] == ["ssh", "-b", "192.168.2.6", "-i"]
    assert kwargs == {
        "input": result["source"],
        "stderr": subprocess.PIPE,
        "text": True,
        "timeout": 600,
    }
    assert result["result"] == (("timeout", 600) if status == "timeout" else ("exit", status))
    assert result["output"] == (
        "" if status == "timeout" else f"Storage verification exit: {status}\n"
    )
    assert result["report"] == ("" if status == "timeout" else "synthetic report\n")
    if status == 7:
        assert result["error"] == "synthetic private error\n"
        assert result["mode"] == 0o600
    else:
        assert result["error"] == ("old error" if existing else None)
        assert result["mode"] == (0o644 if existing else None)
