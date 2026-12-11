"""Check large selection programs through native and local transports."""

from __future__ import annotations

from pathlib import Path
import shlex
import subprocess

import pytest

from ingestion.odm.direct_odm_source_selection import (
    native_selection_command,
)
from ingestion.odm.direct_odm_local_job import (
    _local_process_script,
    _persist_local_metadata_script,
)

from tests.support.direct_odm_selection_test_support import selected_entry
from tests.support.k8s_manifest_support import pod_spec_of


def test_large_native_selection_script_runs_below_argument_limits(tmp_path: Path) -> None:
    """Execute the exact encoded transport with a script larger than Linux permits per arg."""
    destination = tmp_path / "result.txt"
    script = "# " + "selected family " * 12000 + "\nprintf verified > " + str(destination)
    command, args = native_selection_command(script)
    assert max(len(arg.encode()) for arg in command + args) < 120000
    result = subprocess.run(command + args, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert destination.read_text() == "verified"


def test_large_local_metadata_retains_dataset_and_selection_program(monkeypatch) -> None:
    """Inspect the script delivered through both real metadata transport wrappers."""
    import base64
    import zlib
    from ingestion.odm.direct_odm_local_job import build_local_odm_metadata_job

    comment = "# selected-family-control " + "complete family " * 12000 + "\n"
    monkeypatch.setattr(
        "ingestion.odm.direct_odm_metadata_job.selection_preflight_script",
        lambda _entry, _workdir: comment,
    )
    entry = selected_entry() | {
        "dataset_id": "large-local-metadata",
        "set_prefix": "IHV/SORTED/MISSIONS/Big-1/2026-09-25/m3m/large-local-metadata",
        "total_size": 30,
        "workspace_mode": "node_local",
    }
    job = build_local_odm_metadata_job(
        entry, batch_id="transport", job_name="metadata-control"
    )
    container = pod_spec_of(job)["containers"][0]
    outer = (
        container["args"][0]
        if container["command"][0] == "/bin/bash"
        else zlib.decompress(base64.b64decode("".join(container["args"]))).decode()
    )
    program = shlex.split(outer.splitlines()[1])
    delivered = (
        program[2]
        if program[0] == "/bin/bash"
        else zlib.decompress(base64.b64decode("".join(program[3:]))).decode()
    )
    assert "--end-with dataset" in delivered
    assert "odm-metadata-source-sha256.json" in delivered
    assert comment in delivered


@pytest.mark.parametrize("wrapper", ["process", "metadata"])
def test_large_native_selection_survives_nested_wrappers(tmp_path: Path, wrapper: str) -> None:
    """Bound the inner execution too and retain normal evidence and exit handling."""
    destination = tmp_path / "result.txt"
    script = "# " + "selected family " * 12000 + "\nprintf verified > " + str(destination)
    if wrapper == "process":
        wrapped = _local_process_script(script, str(tmp_path), "", str(tmp_path / "logs"))
    else:
        for name in (
            "images.json",
            "odm-metadata-source-sha256.json",
            "odm-input-family-review.json",
            "odm-orientation-review.json",
            "odm-source-rtk-summary.json",
        ):
            (tmp_path / name).write_text("verified")
        wrapped = _persist_local_metadata_script(
            script, str(tmp_path), str(tmp_path / "cache")
        )
    assert max(len(arg.encode()) for arg in shlex.split(wrapped)) < 120000
    command, args = native_selection_command(wrapped)
    assert max(len(arg.encode()) for arg in command + args) < 120000
    result = subprocess.run(command + args, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert destination.read_text() == "verified"
    if wrapper == "process":
        assert (tmp_path / "local-process.exit").read_text().strip() == "0"
    else:
        assert (tmp_path / "cache/images.json").read_text() == "verified"
