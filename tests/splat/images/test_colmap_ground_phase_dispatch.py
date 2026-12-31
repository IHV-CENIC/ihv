"""Dispatch the ground-patch phases from the COLMAP phase script to the phase runner."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).parents[3]
RUNNER_ROOT = ROOT / "splat/images/colmap-runner"
SPEC = {"guided_directions": ["view-02"], "holdout_directions": ["view-01"]}

# The stub records its arguments and the spec file, then exits with the requested status.
PYTHON_STUB = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$OUT/arguments"
while (($#)); do
    if [[ "$1" == --spec ]]; then cp "$2" "$OUT/spec.json"; fi
    shift
done
echo "runner output"
exit "${STUB_EXIT:-0}"
"""


def _prepared(path: Path) -> str:
    """Write a prepared input with a valid receipt and return the receipt's SHA-256."""
    (path / "images").mkdir(parents=True)
    controls = {
        "expected-images.json": "[]\n",
        "frames.sha256": "",
        "request-id.txt": "test-capture\n",
    }
    for name, text in controls.items():
        (path / name).write_text(text)
    receipt = "".join(
        f"{hashlib.sha256(text.encode()).hexdigest()}  {name}\n"
        for name, text in controls.items()
    )
    (path / "prepared.sha256").write_text(receipt)
    return hashlib.sha256(receipt.encode()).hexdigest()


def _dispatch(
    tmp_path: Path, phase: str, status: int, *, tamper: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run the phase script for one ground phase with the runner stubbed."""
    runtime = tmp_path / "bin"
    runtime.mkdir()
    for script in RUNNER_ROOT.glob("*.sh"):
        shutil.copy(script, runtime / script.name)
    shutil.copy(ROOT / "splat/images/splat-trainer/pipeline_common.sh", runtime)
    stub = tmp_path / "stub"
    stub.mkdir()
    write_executable(stub / "python3", PYTHON_STUB)
    # The image has GNU sha256sum. On macOS, coreutils installs it as gsha256sum.
    if gnu := shutil.which("gsha256sum"):
        (stub / "sha256sum").symlink_to(gnu)
    prepared = tmp_path / "workspace/prepared"
    mapping = tmp_path / "workspace/colmap-checkpoints/capture"
    prepared_id = _prepared(prepared)
    if tamper:
        (prepared / "expected-images.json").write_text('["view-01/train_capture_000001.jpg"]')
    env = {
        "PATH": f"{stub}:{os.environ['PATH']}",
        "OUT": str(tmp_path),
        "STUB_EXIT": str(status),
        "WORK_DIR": str(tmp_path / "scratch"),
        "COLMAP_INPUT": str(prepared),
        "COLMAP_PREPARED_ID": prepared_id,
        "COLMAP_REQUEST_ID": "test-capture",
        "COLMAP_PHASE_OUTPUT": str(mapping / f"patches/p1/logs/{phase}-1"),
        "COLMAP_EXPECTED_IMAGES": "12",
        "COLMAP_PHASE_THREADS": "4",
        "COLMAP_MAPPING_ROOT": str(mapping),
        "COLMAP_PATCH_ROOT": str(mapping / "patches/p1"),
        "COLMAP_PATCH_SPEC": json.dumps(SPEC),
    }
    return subprocess.run(
        ["bash", str(runtime / "run_colmap_phase.sh"), phase],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize("phase", ["guided", "triangulate", "admit", "screen"])
def test_ground_phase_runs_the_phase_runner_on_the_patch_root(tmp_path: Path, phase: str):
    """Pass the mapping root, the patch root, the prepared input and the spec to the runner."""
    result = _dispatch(tmp_path, phase, 0)
    assert result.returncode == 0, result.stderr
    mapping = tmp_path / "workspace/colmap-checkpoints/capture"
    assert (tmp_path / "arguments").read_text().splitlines() == [
        "-m",
        "ingestion.workflows.splat_ground_phases",
        phase,
        "--base",
        str(mapping),
        "--root",
        str(mapping / "patches/p1"),
        "--prepared",
        str(tmp_path / "workspace/prepared"),
        "--spec",
        str(tmp_path / "scratch/patch-spec.json"),
        "--threads",
        "4",
    ]
    assert json.loads((tmp_path / "spec.json").read_text()) == SPEC
    log = mapping / f"patches/p1/logs/{phase}-1/phase.log"
    assert log.read_text() == "runner output\n"


def test_ground_phase_keeps_the_hold_status_and_its_log(tmp_path: Path):
    """Exit with the runner's status, so the owner can read a hold, and keep the log."""
    result = _dispatch(tmp_path, "admit", 3)
    assert result.returncode == 3
    log = tmp_path / "workspace/colmap-checkpoints/capture/patches/p1/logs/admit-1/phase.log"
    assert log.read_text() == "runner output\n"


def test_ground_phase_rejects_a_changed_prepared_input(tmp_path: Path):
    """Check the prepared receipt before a ground phase runs."""
    result = _dispatch(tmp_path, "guided", 0, tamper=True)
    assert result.returncode != 0
    assert "Prepared COLMAP input receipt does not match" in result.stderr
    assert not (tmp_path / "arguments").exists()
