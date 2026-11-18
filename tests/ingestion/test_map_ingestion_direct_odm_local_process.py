"""Protect durable local ODM processor logs, exits and metadata evidence."""

import shlex
import shutil
import subprocess

import pytest

from ingestion.odm.direct_odm_local_job import (
    _local_process_script,
    _persist_local_metadata_script,
)


@pytest.mark.parametrize("processor_exit", [0, 7])
def test_local_metadata_evidence_survives_orientation_rejection(tmp_path, processor_exit):
    """A failed pitch review still leaves its review file for an operator."""

    source = tmp_path / "source"
    source.mkdir()
    evidence = tmp_path / "evidence"
    names = (
        [
            "images.json",
            "odm-metadata-source-sha256.json",
            "odm-input-family-review.json",
            "odm-orientation-review.json",
            "odm-source-rtk-summary.json",
        ]
        if processor_exit == 0
        else ["odm-orientation-review.json"]
    )
    commands = [f"printf proof > {shlex.quote(str(source / name))}" for name in names]
    command = "\n".join([*commands, f"exit {processor_exit}"])
    script = _persist_local_metadata_script(command, str(source), str(evidence))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == processor_exit
    assert sorted(path.name for path in evidence.iterdir()) == sorted(names)


@pytest.mark.parametrize("processor_exit", [0, 7])
def test_local_process_streams_logs_and_retains_processor_exit(tmp_path, processor_exit):
    """The upload reads the true exit while shared logs survive local loss."""
    work = tmp_path / "work"
    work.mkdir()
    diagnostics = tmp_path / "diagnostics"
    command = f"printf 'ODM progress\\n'; exit {processor_exit}"
    script = _local_process_script(command, str(work), "", str(diagnostics))
    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0
    assert "ODM progress" in result.stdout
    assert (work / "local-process.log").read_text() == "ODM progress\n"
    assert (work / "local-process.exit").read_text() == f"{processor_exit}\n"
    shutil.rmtree(work)
    assert (diagnostics / "local-process.log").read_text() == "ODM progress\n"


def test_local_process_detects_log_write_failure(tmp_path):
    """A failed tee cannot turn a successful processor into a verified upload."""
    (tmp_path / "local-process.log").mkdir()
    script = _local_process_script("exit 0", str(tmp_path), "", str(tmp_path / "durable"))
    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0
    assert "Is a directory" in result.stderr
    assert (tmp_path / "local-process.exit").read_text() == "1\n"


def test_local_process_detects_durable_log_write_failure(tmp_path):
    """A shared-log failure prevents a successful processor from appearing successful."""
    diagnostics = tmp_path / "durable"
    diagnostics.mkdir()
    (diagnostics / "local-process.log").mkdir()
    script = _local_process_script("exit 0", str(tmp_path), "", str(diagnostics))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0
    assert "Is a directory" in result.stderr
    assert (tmp_path / "local-process.exit").read_text() == "1\n"


def test_local_process_records_guard_failure(tmp_path):
    """A failed filesystem guard still streams diagnostics and starts the upload."""
    diagnostics = tmp_path / "durable"
    guard = "printf 'filesystem rejected\\n' >&2; exit 23\n"
    script = _local_process_script("exit 0", str(tmp_path), guard, str(diagnostics))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0
    assert (tmp_path / "local-process.exit").read_text() == "23\n"
    assert (tmp_path / "local-process.log").read_text() == "filesystem rejected\n"
    assert (diagnostics / "local-process.log").read_text() == "filesystem rejected\n"


def test_local_process_records_diagnostics_setup_failure(tmp_path):
    """A failed shared directory setup still records a checkpointable exit."""
    diagnostics = tmp_path / "not-a-directory"
    diagnostics.write_text("occupied")
    script = _local_process_script("exit 0", str(tmp_path), "", str(diagnostics))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0
    assert (tmp_path / "local-process.exit").read_text() != "0\n"
    assert "not-a-directory" in (tmp_path / "local-process.log").read_text()
