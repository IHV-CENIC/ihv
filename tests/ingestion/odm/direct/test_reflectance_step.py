"""The reflectance step of multispectral direct-ODM processors: order, modes, and stamp."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from ingestion.odm.direct import reflectance_step, reflectance_table
from ingestion.odm.direct.batch_process_job import build_direct_odm_job
from ingestion.odm.direct.local_job import build_local_odm_job
from ingestion.odm.image import ihv_reflectance, panel_factors
from tests.support.k8s_manifest_support import pod_spec_of

BLOCK_P = "IHV/SORTED/BLOCKS/P/2026-07-24/m3m/DJI_202607241228_015"


def _entry(asset_class: str = "drone_multispectral", **extra: object) -> dict[str, object]:
    """Return an approved entry of one small sorted set."""
    return {
        "dataset_id": "drone-multispectral-20260724-p-dji-202607241228-015",
        "asset_class": asset_class,
        "set_prefix": BLOCK_P,
        "file_count": 400,
        "total_size": 4 * 1024**3,
        "workspace_mode": "node_local",
        **extra,
    }


def _script(job: dict) -> str:
    """Return the processor script of a direct or local Job."""
    spec = pod_spec_of(job)
    containers = spec.get("initContainers", []) + spec["containers"]
    return next(c for c in containers if c["name"] == "process")["args"][0]


@pytest.mark.parametrize("local", [False, True])
def test_multispectral_processors_write_and_check_the_factors(local: bool) -> None:
    """The step runs after the home shots and before the first ODM command, in both modes."""
    entry = _entry()
    job = (
        build_local_odm_job(entry, batch_id="b", require_metadata=True)
        if local
        else build_direct_odm_job(entry, batch_id="b", require_metadata=True)
    )
    script = _script(job)
    home = script.index("PY_ODM_HOME_SHOTS\n")
    factors = script.index(reflectance_step.SCRIPT)
    first_odm = script.index("python3 run.py")
    assert home < factors < first_odm
    assert script.index(f"export {ihv_reflectance.FACTORS_ENV}=") < first_odm
    assert script.count(f"exit {reflectance_step.STAMP_EXIT}") == 2
    assert script.rindex(f"exit {reflectance_step.STAMP_EXIT}") > script.rindex(
        "python3 run.py"
    )


@pytest.mark.parametrize(
    ("entry", "require_metadata"),
    [
        (_entry("drone_rgb_image"), True),
        (_entry(), False),
        (_entry(odm_orthophoto_strategy="sequential"), True),
    ],
)
def test_other_processors_keep_stock_values(entry: dict, require_metadata: bool) -> None:
    """RGB sets, sets without the metadata preflight, and recoveries get no factors."""
    assert not reflectance_step.reflectance_applies(entry, require_metadata=require_metadata)


def test_local_upload_puts_the_factor_file_first() -> None:
    """The node-local upload verifies the factor file with the other priority files."""
    job = build_local_odm_job(_entry(), batch_id="b", require_metadata=True)
    upload = pod_spec_of(job)["containers"][0]["args"][0]
    assert panel_factors.FACTORS_NAME in upload


def _run(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", "set -euo pipefail\n" + script],
        capture_output=True,
        text=True,
        timeout=30,
    )


def _workspace(tmp_path: Path) -> tuple[Path, Path]:
    """Return a factor file and the stamp path of a workspace."""
    factors = tmp_path / panel_factors.FACTORS_NAME
    factors.write_text('{"schema": 1}\n')
    return factors, tmp_path / reflectance_step.STAMP_PATH


def test_stamp_checks(tmp_path: Path) -> None:
    """Undistorted images need the stamp of this factor file, before and after ODM."""
    factors, stamp = _workspace(tmp_path)
    script = reflectance_step.factor_script(str(tmp_path))
    before = script[
        script.index("\n", script.index(f"python3 {reflectance_step.SCRIPT}")) + 1 :
    ]
    after = reflectance_step.stamp_check(str(tmp_path))
    assert _run(before).returncode == 0
    assert _run(after).returncode == reflectance_step.STAMP_EXIT
    flag = tmp_path / reflectance_step.UNDISTORTED_FLAGS[0]
    flag.parent.mkdir(parents=True)
    flag.touch()
    assert _run(before).returncode == reflectance_step.STAMP_EXIT
    stamp.write_text("0" * 64 + "\n")
    assert _run(before).returncode == reflectance_step.STAMP_EXIT
    stamp.write_text(hashlib.sha256(factors.read_bytes()).hexdigest() + "\n")
    assert _run(before).returncode == 0
    assert _run(after).returncode == 0


def test_the_step_gives_the_script_the_panel_shots_of_the_survey(tmp_path: Path) -> None:
    """Before the factor script, the processor writes each survey shot to the workspace."""
    script = reflectance_step.factor_script(str(tmp_path))
    head = script[: script.index(f"python3 {reflectance_step.SCRIPT}")]
    subprocess.run(["bash", "-c", head], check=True)
    written = json.loads((tmp_path / panel_factors.DAY_SHOTS_NAME).read_text())
    assert written == reflectance_table.load_survey()["shots"]
