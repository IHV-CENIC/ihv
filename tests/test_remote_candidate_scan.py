"""Protect candidate scan transfer, failure residue, and direct CLI imports."""

import argparse
from pathlib import Path
import shlex
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from storage.recovery import remote_candidate_scan as scan


@pytest.fixture
def args(tmp_path: Path) -> argparse.Namespace:
    """Provide local candidate input and a previous completed report."""

    source = tmp_path / "candidates.csv"
    source.write_bytes(b"candidate input\n")
    output = tmp_path / "report.csv"
    output.write_bytes(b"old report\n")
    return argparse.Namespace(
        candidates=source, output=output, host="host", identity=Path("key file")
    )


@pytest.mark.parametrize("capture", [False, True])
@pytest.mark.parametrize("returncode", [0, 23])
def test_transfer_preserves_ssh_options_and_completion_policy(
    args: argparse.Namespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    capture: bool,
    returncode: int,
) -> None:
    """Replace only on success and preserve the selected stderr policy and SSH quoting."""

    program = "print('quote \\\" and newline\\n')\n"
    calls = []

    def run(command: list[str], **kwargs: Any) -> SimpleNamespace:
        """Inspect the transport boundary and emit a local substitute report."""

        assert command[:-1] == [
            "ssh",
            "-i",
            "key file",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=8",
            "host",
        ]
        assert shlex.split(command[-1]) == ["python3", "-c", program]
        assert kwargs["stdin"].read() == b"candidate input\n"
        assert kwargs["stderr"] == (subprocess.PIPE if capture else None)
        assert kwargs["check"] is False
        assert args.output.read_bytes() == b"old report\n"
        kwargs["stdout"].write(b"new report\n")
        calls.append(command)
        return SimpleNamespace(
            returncode=returncode, stderr=b"diagnostic\n" if capture else None
        )

    monkeypatch.setattr(scan.subprocess, "run", run)
    assert (
        scan.transfer_candidate_report(args, program=program, capture_stderr=capture)
        == returncode
    )
    assert len(calls) == 1
    assert args.output.read_bytes() == (b"old report\n" if returncode else b"new report\n")
    assert not args.output.with_suffix(".csv.tmp").exists()
    assert capsys.readouterr().err == ("diagnostic\n" if capture and returncode else "")


def test_launch_failure_retains_temporary_report(
    args: argparse.Namespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A launch exception propagates and preserves the original output and temporary file."""

    def run(*values: Any, **kwargs: Any) -> None:
        """Fail at the process boundary after files are opened."""

        raise OSError("launch failed")

    monkeypatch.setattr(scan.subprocess, "run", run)
    with pytest.raises(OSError, match="launch failed"):
        scan.transfer_candidate_report(args, program="pass", capture_stderr=True)
    assert args.output.read_bytes() == b"old report\n"
    assert args.output.with_suffix(".csv.tmp").read_bytes() == b""


@pytest.mark.parametrize("missing", ["input", "directory"])
def test_file_failure_precedes_process_launch(
    args: argparse.Namespace, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """Missing input or output directories fail before any process call."""

    if missing == "input":
        args.candidates.unlink()
    else:
        args.output = args.output.parent / "missing" / "report.csv"
    calls = []
    monkeypatch.setattr(scan.subprocess, "run", lambda *a, **kw: calls.append(a))
    with pytest.raises(FileNotFoundError):
        scan.transfer_candidate_report(args, program="pass", capture_stderr=False)
    assert calls == []
    assert not args.output.with_suffix(".csv.tmp").exists()


def test_cli_parses_current_paths_and_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shared parser retains required options and path conversion."""

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "scan",
            "--candidates",
            "input.csv",
            "--output",
            "output.csv",
            "--summary",
            "summary.json",
            "--host",
            "host",
            "--identity",
            "key",
        ],
    )
    assert vars(scan.parse_candidate_scan_args("description")) == {
        "candidates": Path("input.csv"),
        "output": Path("output.csv"),
        "summary": Path("summary.json"),
        "host": "host",
        "identity": Path("key"),
    }


@pytest.mark.parametrize(
    "name", ["compare_studio_candidate_paths", "search_studio_candidate_alternates"]
)
def test_commands_import_from_an_unrelated_directory(tmp_path: Path, name: str) -> None:
    """Both command help paths find the shared owner without PYTHONPATH or SSH."""

    import os

    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    command = Path(__file__).resolve().parents[1] / "storage" / "recovery" / (name + ".py")
    result = subprocess.run(
        [sys.executable, str(command), "--help"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "--candidates" in result.stdout
    assert "--identity" in result.stdout
    assert result.stderr == ""
