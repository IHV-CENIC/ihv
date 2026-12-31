"""Tests of the stage Jobs of a staged direct-ODM processor: sizes, manifests, and hand-off."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from ingestion.odm.direct import (
    home_shot_step,
    home_shots,
    pose_recipe,
    processor_stages,
    reflectance_step,
)
from ingestion.odm.direct.batch_process_job import build_direct_odm_stage_job
from ingestion.odm.direct.batch_process_scripts import stage_odm_steps
from ingestion.odm.direct.batch_profiles import (
    direct_odm_stage_memory_cap_gib,
    direct_odm_stage_profile,
)
from ingestion.odm.image import ihv_reflectance, panel_factors
from tests.support.direct_odm_job_test_support import (
    POSE_SCRIPT_STANDINS,
    direct_odm_entry,
    stage_node_affinity,
)
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable

# A stand-in for python3 in the ODM image. It logs each ODM call, with its OpenMVS phase when
# one is set, and each geometry guard. Only an opensfm pass writes the sparse files and
# undistorts, as ODM does when it resumes. With a factor file, it stamps the undistorted images
# as our ODM edit does, unless stock-odm is there. Each ODM call logs the factor file it got.
# It answers the two pose scripts of /opt/ihv-odm with the records of the scenario. Other calls
# go to Python.
FAKE_PYTHON = (
    r"""#!/bin/bash
set -euo pipefail
case "$1" in
  run.py)
    printf '%s\n' "${IHV_OPENMVS_PHASE:+phase=$IHV_OPENMVS_PHASE }$*" >> "$FAKE/odm.log"
    mkdir -p "$WORK/opensfm"
    case "$*" in
      *"--end-with opensfm"*)
        for f in reconstruction.json reconstruction.topocentric.json; do
          printf '%s\n' "$*" > "$WORK/opensfm/$f"
        done
        mkdir -p "$WORK/opensfm/undistorted"
        touch "$WORK/opensfm/undistorted/nominal_done.txt"
        if [ -n "${IHV_REFLECTANCE_FACTORS:-}" ] && [ ! -e "$FAKE/stock-odm" ]; then
          sha256sum < "$IHV_REFLECTANCE_FACTORS" | cut -d ' ' -f 1 > "$IHV_REFLECTANCE_STAMP"
        fi
        ;;
    esac
    printf '%s\n' "${IHV_REFLECTANCE_FACTORS:-none}" >> "$FAKE/factors.log"
    printf 'benchmark\n' > "$WORK/benchmark.txt"
    ;;
"""
    + POSE_SCRIPT_STANDINS
    + r"""
  /opt/ihv-odm/panel_factors.py)
    printf 'panel factors\n' >> "$FAKE/odm.log"
    printf '{"schema": 1}\n' > "$2/odm-reflectance-factors.json"
    ;;
  -)
    if [ "$#" -eq 2 ] && [ -d "$2" ]; then
      cat > /dev/null
      printf 'geometry guard %s\n' "$2" >> "$FAKE/odm.log"
    else
      exec "$REAL_PYTHON" "$@"
    fi
    ;;
  *)
    exec "$REAL_PYTHON" "$@"
    ;;
esac
"""
)
RECIPE_COMMAND = 'python3 run.py --opt "${ODM_SFM[@]}" --project-path /workspace job'
PLAIN_COMMAND = "python3 run.py --opt --project-path /workspace job"
OPENMVS_STAGE = "/code/stages/openmvs.py"


def _staged_entry(**changes: object) -> dict[str, object]:
    """Return an approved multispectral entry on the staged claim path."""
    return direct_odm_entry() | {"workspace_mode": "cephfs_staged"} | changes


class _Workspace:
    """One fake ODM workspace that separate shells share, as stage Jobs share the claim."""

    def __init__(self, root: Path, *, nadir: bool = True, phase_edit: bool = True) -> None:
        """Write the stand-in python3, the ODM openmvs stage, and the pose records."""
        self.fake, self.work = root / "fake", root / "work"
        self.fake.mkdir()
        self.work.mkdir()
        edit = 'os.environ.get("IHV_OPENMVS_PHASE", "")\n' if phase_edit else ""
        (self.fake / "openmvs.py").write_text("class ODMOpenMVSStage:\n" + edit)
        write_executable(self.fake / "python3", FAKE_PYTHON)
        (self.work / "images.json").write_text("[]")
        tests = [{"test": "image database heading from the gimbal tags", "passed": True}]
        check = {
            "nadir": nadir,
            "straightforward": nadir,
            "offset": -1.53,
            "flights": [{"flight": 1, "offset": -1.53}],
            "tests": tests,
        }
        (self.fake / "check.json").write_text(json.dumps(check))
        triangulation = {
            "nadir": False,
            "straightforward": True,
            "offset": 4.2,
            "flights": [{"flight": 1, "offset": 4.2}],
        }
        (self.fake / "check-triangulation.json").write_text(json.dumps(triangulation))
        (self.fake / "gate.json").write_text(json.dumps({"gate_pass": True}))

    def run(
        self,
        stage: str,
        recipe: str | None,
        command: str = RECIPE_COMMAND,
        *,
        reflectance: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        """Run the ODM steps of one stage in a new bash process, on the fake openmvs stage."""
        script = "set -euo pipefail\n" + stage_odm_steps(
            stage, command, str(self.work), recipe, reflectance=reflectance
        ).replace(OPENMVS_STAGE, str(self.fake / "openmvs.py"))
        env = os.environ | {
            "PATH": f"{self.fake}:{os.environ['PATH']}",
            "FAKE": str(self.fake),
            "WORK": str(self.work),
            "REAL_PYTHON": sys.executable,
        }
        return subprocess.run(["bash", "-c", script], env=env, text=True, capture_output=True)

    def calls(self) -> list[str]:
        """Return the logged ODM and geometry-guard calls."""
        log = self.fake / "odm.log"
        return log.read_text().splitlines() if log.exists() else []


# Peak RSS in GiB that NRP Prometheus measured for each stage of the December 23 reruns. The
# products points at 1,040 and 8,252 files are from later runs, the 8,252 from the Cd group
# that OOM-killed at 96 GiB on December 30.
MEASURED_PEAKS = {
    "sparse": [
        (288, 6.6),
        (1492, 13.7),
        (1640, 14.9),
        (1892, 14.1),
        (5536, 12.4),
        (6604, 14.5),
    ],
    "depthmaps": [
        (288, 2.5),
        (1208, 4.9),
        (1492, 5.3),
        (1640, 6.3),
        (2012, 7.1),
        (5148, 10.5),
        (7812, 9.4),
    ],
    "dense": [
        (288, 2.5),
        (1524, 27.7),
        (2012, 33.4),
        (3708, 66.3),
        (5148, 96.8),
        (7812, 137.8),
    ],
    "products": [
        (288, 10.9),
        (1040, 21.0),
        (1468, 79.2),
        (1492, 75.1),
        (1880, 53.5),
        (6604, 72.6),
        (8252, 126.0),
    ],
}


@pytest.mark.parametrize(
    ("files", "stage", "cpu", "memory"),
    [
        (288, "sparse", "4", "8Gi"),
        (288, "depthmaps", "8", "8Gi"),
        (288, "dense", "4", "8Gi"),
        (288, "products", "4", "16Gi"),
        (1000, "sparse", "8", "16Gi"),
        (1468, "products", "8", "96Gi"),
        (1524, "depthmaps", "16", "8Gi"),
        (1524, "dense", "8", "36Gi"),
        (2012, "depthmaps", "16", "12Gi"),
        (5148, "depthmaps", "16", "16Gi"),
        (5536, "dense", "8", "128Gi"),
        (5536, "products", "8", "132Gi"),
        (6604, "sparse", "8", "20Gi"),
        (6604, "dense", "8", "152Gi"),
        (7812, "dense", "8", "180Gi"),
        (8252, "products", "8", "152Gi"),
        (20000, "depthmaps", "16", "16Gi"),
        (20000, "dense", "8", "256Gi"),
        (20000, "products", "8", "192Gi"),
    ],
)
def test_each_stage_reserves_its_fitted_memory_for_the_file_count(
    files: int, stage: str, cpu: str, memory: str
) -> None:
    """The fit plus 20%, rounded up to 4 GiB, between the floor and the cap of the stage."""
    profile = direct_odm_stage_profile(_staged_entry(processing_file_count=files), stage)
    assert (profile.name, profile.cpu, profile.memory) == (
        f"{stage}-{memory.removesuffix('Gi')}gi",
        cpu,
        memory,
    )
    small = cpu == "4"
    assert profile.ephemeral_request == ("40Gi" if small else "75Gi")
    assert profile.ephemeral_limit == ("120Gi" if small else "225Gi")
    assert profile.gdal_cache_max_mib == ("4096" if small else "8192")


@pytest.mark.parametrize("stage", sorted(MEASURED_PEAKS))
def test_the_memory_covers_each_measured_peak_and_grows_without_steps(stage: str) -> None:
    """Every measured peak fits with 20% to spare, and one more file adds at most 4 GiB."""
    for files, peak in MEASURED_PEAKS[stage]:
        profile = direct_odm_stage_profile(_staged_entry(processing_file_count=files), stage)
        assert int(profile.memory.removesuffix("Gi")) >= peak * 1.2
    sizes = [
        int(
            direct_odm_stage_profile(
                _staged_entry(processing_file_count=files), stage
            ).memory.removesuffix("Gi")
        )
        for files in range(100, 20001, 7)
    ]
    assert all(0 <= later - earlier <= 4 for earlier, later in zip(sizes, sizes[1:]))
    assert max(sizes) <= direct_odm_stage_memory_cap_gib(stage)


def test_the_processed_count_wins_and_a_missing_count_takes_the_cap() -> None:
    """``processing_file_count`` comes before ``file_count``. No count gives the cap."""
    entry = _staged_entry(file_count=7000, processing_file_count=1524)
    assert direct_odm_stage_profile(entry, "dense").memory == "36Gi"
    assert direct_odm_stage_profile(_staged_entry(file_count=1524), "dense").memory == "36Gi"
    entry = _staged_entry()
    entry.pop("file_count", None)
    entry.pop("processing_file_count", None)
    assert direct_odm_stage_profile(entry, "dense").memory == "256Gi"


def test_a_stage_memory_override_can_only_raise_that_stage() -> None:
    """The larger of the override and the fitted memory sizes that stage only."""
    entry = _staged_entry(file_count=1524, odm_stage_memory_gib={"dense": 80})
    assert direct_odm_stage_profile(entry, "dense").memory == "80Gi"
    assert direct_odm_stage_profile(entry, "products").memory == "96Gi"
    lower = _staged_entry(file_count=1524, odm_stage_memory_gib={"dense": 32})
    assert direct_odm_stage_profile(lower, "dense").memory == "36Gi"
    for bad in (0, "80", 80.0, True):
        with pytest.raises(ValueError, match="positive integer"):
            direct_odm_stage_profile(
                _staged_entry(file_count=1524, odm_stage_memory_gib={"dense": bad}), "dense"
            )


def test_an_override_from_an_older_fit_keeps_the_newer_fit() -> None:
    """An OOM retry stored 144 GiB before the products fit rose to 152 GiB for 8,252 files."""
    entry = _staged_entry(file_count=8252, odm_stage_memory_gib={"products": 144})
    assert direct_odm_stage_profile(entry, "products").memory == "152Gi"


def test_stage_sizes_refuse_other_asset_classes_and_stages() -> None:
    """The sizes come from multispectral runs, and only the four stages have one."""
    with pytest.raises(ValueError, match="multispectral runs only"):
        direct_odm_stage_profile(_staged_entry(asset_class="drone_rgb_image"), "sparse")
    with pytest.raises(ValueError, match="unknown direct ODM processor stage"):
        direct_odm_stage_profile(_staged_entry(), "fusion")


def test_the_stage_order_ends_after_products() -> None:
    """Each stage names the next one, and an unknown stage is refused."""
    assert processor_stages.next_stage("sparse") == "depthmaps"
    assert processor_stages.next_stage("depthmaps") == "dense"
    assert processor_stages.next_stage("dense") == "products"
    assert processor_stages.next_stage("products") is None
    with pytest.raises(ValueError, match="unknown direct ODM processor stage"):
        processor_stages.next_stage("orthophoto")


@pytest.mark.parametrize(
    ("stage", "cpu", "memory", "present", "absent"),
    [
        (
            "sparse",
            "8",
            "20Gi",
            ["--end-with opensfm\n", "pose_gate.py --heading-check", "odm_sparse.sha256)"],
            [
                "--end-with odm_filterpoints",
                "--rerun-from odm_meshing",
                "--check --quiet",
                "IHV_OPENMVS_PHASE",
            ],
        ),
        (
            "depthmaps",
            "16",
            "16Gi",
            [
                f"grep -q IHV_OPENMVS_PHASE {OPENMVS_STAGE} ||",
                "triangulation) ODM_SFM=",
                "IHV_OPENMVS_PHASE=depthmaps python3 run.py ",
                "--end-with openmvs\n",
                "--check --quiet",
            ],
            ["pose_gate.py", "--end-with odm_filterpoints", "PY_ODM_GEOMETRY_GUARD", "fusion"],
        ),
        (
            "dense",
            "8",
            "128Gi",
            [
                f"grep -q IHV_OPENMVS_PHASE {OPENMVS_STAGE} ||",
                "triangulation) ODM_SFM=",
                "IHV_OPENMVS_PHASE=fusion python3 run.py ",
                "--end-with odm_filterpoints\n",
                "PY_ODM_GEOMETRY_GUARD",
            ],
            ["pose_gate.py", "--rerun-from odm_meshing", "--end-with opensfm", "=depthmaps"],
        ),
        (
            "products",
            "8",
            "132Gi",
            ["triangulation) ODM_SFM=", "--rerun-from odm_meshing\n", "--check --quiet"],
            [
                "pose_gate.py",
                "--end-with odm_filterpoints",
                "PY_ODM_GEOMETRY_GUARD",
                "IHV_OPENMVS_PHASE",
            ],
        ),
    ],
)
def test_a_stage_job_runs_its_part_with_its_own_size_on_the_west_claim(
    stage: str, cpu: str, memory: str, present: list[str], absent: list[str]
) -> None:
    """Each stage Job has the processor labels, its size, the claim, and only its ODM steps.

    Like the full script, each stage restores the photo list of an earlier attempt first and
    leaves the home shots out once before ODM.
    """
    entry = _staged_entry(processing_file_count=5536)
    job = build_direct_odm_stage_job(entry, stage=stage, batch_id="stage-test")
    pod = pod_spec_of(job)
    container = pod["containers"][0]
    script = container["args"][0]

    assert job["metadata"]["name"].startswith(f"map-odm-{stage}-")
    assert len(job["metadata"]["name"]) <= 63
    labels = job["metadata"]["labels"]
    assert labels["ihv.cenic/stage"] == "direct-odm"
    assert labels["ihv.cenic/odm-stage"] == stage
    assert labels["ihv.cenic/resource-profile"] == f"{stage}-{memory.removesuffix('Gi')}gi"
    assert job["spec"]["template"]["metadata"]["labels"] == labels
    assert container["resources"]["requests"] == container["resources"]["limits"] | {
        "ephemeral-storage": "75Gi"
    }
    assert container["resources"]["requests"]["cpu"] == cpu
    assert container["resources"]["requests"]["memory"] == memory
    assert f"--max-concurrency {cpu} " in script
    assert pod["volumes"] == [
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": "map-direct-odm-scratch-west-v1"},
        }
    ]
    assert pod["affinity"]["nodeAffinity"] == stage_node_affinity(west_required=True)
    for text in present:
        assert text in script
    for text in absent:
        assert text not in script
    assert script.count("python3 run.py ") == (3 if stage == "sparse" else 1)
    assert script.count("<<'PY_ODM_HOME_SHOTS'") == 1
    assert (
        script.index(home_shots.SAVED_CACHE_NAME)
        < script.index("<<'PY_ODM_HOME_SHOTS'")
        < script.index("python3 run.py ")
    )
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_stage_jobs_refuse_unstaged_entries_unknown_stages_and_recovery() -> None:
    """Stage Jobs need the staged mode, a known stage, and no orthophoto recovery."""
    with pytest.raises(ValueError, match="workspace_mode cephfs_staged"):
        build_direct_odm_stage_job(direct_odm_entry(), stage="sparse", batch_id="b")
    with pytest.raises(ValueError, match="unknown direct ODM processor stage"):
        build_direct_odm_stage_job(_staged_entry(), stage="mesh", batch_id="b")
    with pytest.raises(ValueError, match="orthophoto recovery strategy"):
        build_direct_odm_stage_job(
            _staged_entry(odm_orthophoto_strategy="reuse"), stage="products", batch_id="b"
        )


def test_the_stages_hand_off_the_triangulation_choice_through_the_workspace(
    tmp_path: Path,
) -> None:
    """A nadir set keeps the triangulation options in the shells of the later stages."""
    workspace = _Workspace(tmp_path)
    for stage in processor_stages.PROCESSOR_STAGES:
        done = workspace.run(stage, "auto")
        assert done.returncode == 0, (stage, done.stderr)

    incremental, triangulation, depthmaps, dense, guard, products = workspace.calls()
    assert incremental.endswith("--end-with opensfm")
    assert "--sfm-algorithm triangulation" not in incremental
    assert triangulation.endswith("--rerun-from opensfm --end-with opensfm")
    assert depthmaps.startswith("phase=depthmaps run.py ")
    assert depthmaps.endswith("--end-with openmvs")
    assert dense.startswith("phase=fusion run.py ")
    assert dense.endswith("--end-with odm_filterpoints")
    assert products.startswith("run.py ")
    assert products.endswith("--rerun-from odm_meshing")
    for call in (triangulation, depthmaps, dense, products):
        assert "--sfm-algorithm triangulation" in call
    assert guard == f"geometry guard {workspace.work}"
    assert (workspace.work / pose_recipe.SFM_CHOICE_FILE).read_text() == "triangulation\n"
    assert (workspace.work / "benchmark-before-geometry-guard.txt").exists()


def test_an_oblique_set_runs_three_sparse_passes_and_later_stages_restore_triangulation(
    tmp_path: Path,
) -> None:
    """The sparse stage of an oblique set runs pass A and pass B, and records triangulation.

    The later stages need neither heading check, so they run with both records gone.
    """
    workspace = _Workspace(tmp_path, nadir=False)
    assert workspace.run("sparse", "auto").returncode == 0
    incremental, pass_a, pass_b = workspace.calls()
    assert incremental.endswith("--end-with opensfm")
    assert "--sfm-algorithm" not in incremental
    for call in (pass_a, pass_b):
        assert "--sfm-algorithm triangulation" in call
        assert call.endswith("--rerun-from opensfm --end-with opensfm")
    assert (workspace.fake / "offset.log").read_text().split() == ["4.2"]
    assert (workspace.work / pose_recipe.SFM_CHOICE_FILE).read_text() == "triangulation\n"
    for record in ("odm_heading_check.json", "odm_heading_check_triangulation.json"):
        (workspace.work / record).unlink()

    for stage in processor_stages.PROCESSOR_STAGES[1:]:
        assert "odm_heading_check" not in stage_odm_steps(
            stage, RECIPE_COMMAND, str(workspace.work), "auto"
        )
        done = workspace.run(stage, "auto")
        assert done.returncode == 0, (stage, done.stderr)

    later = [call for call in workspace.calls()[3:] if "run.py" in call]
    assert len(later) == len(processor_stages.PROCESSOR_STAGES) - 1
    assert all("--sfm-algorithm triangulation" in call for call in later)


def test_a_later_stage_without_the_sparse_record_stops_before_odm(tmp_path: Path) -> None:
    """A later stage on a workspace without the SfM choice fails and runs no ODM."""
    workspace = _Workspace(tmp_path)
    for stage in ("depthmaps", "dense", "products"):
        done = workspace.run(stage, "auto")
        assert done.returncode != 0
        assert "no SfM choice of the sparse stage" in done.stderr
    assert workspace.calls() == []


@pytest.mark.parametrize("stage", ["depthmaps", "dense"])
def test_an_odm_image_without_the_phase_edit_stops_the_split_stages(
    tmp_path: Path, stage: str
) -> None:
    """An older ihv-odm image would run the whole openmvs stage, so the stage Job stops."""
    workspace = _Workspace(tmp_path, phase_edit=False)
    assert workspace.run("sparse", "auto").returncode == 0
    done = workspace.run(stage, "auto")
    assert done.returncode == 1
    assert "the ODM image has no IHV_OPENMVS_PHASE edit" in done.stderr
    assert not any("phase=" in call for call in workspace.calls())


def test_the_products_stage_fails_when_the_sparse_reconstruction_changed(
    tmp_path: Path,
) -> None:
    """A sparse file changed after the dense stage ends products with the sparse exit."""
    workspace = _Workspace(tmp_path)
    for stage in ("sparse", "depthmaps", "dense"):
        assert workspace.run(stage, "auto").returncode == 0
    (workspace.work / "opensfm" / "reconstruction.json").write_text("rewritten\n")

    done = workspace.run("products", "auto")

    assert done.returncode == pose_recipe.SPARSE_CHANGED_EXIT
    assert "ODM rewrote the sparse reconstruction" in done.stderr


def test_without_the_recipe_the_stages_run_the_plain_command(tmp_path: Path) -> None:
    """With the recipe off, the stages split the plain command and keep no SfM record."""
    workspace = _Workspace(tmp_path)
    for stage in processor_stages.PROCESSOR_STAGES:
        done = workspace.run(stage, None, PLAIN_COMMAND)
        assert done.returncode == 0, (stage, done.stderr)

    sparse, depthmaps, dense, guard, products = workspace.calls()
    assert sparse == "run.py --opt --project-path /workspace job --end-with opensfm"
    assert (
        depthmaps
        == "phase=depthmaps run.py --opt --project-path /workspace job --end-with openmvs"
    )
    assert dense == (
        "phase=fusion run.py --opt --project-path /workspace job --end-with odm_filterpoints"
    )
    assert guard.startswith("geometry guard ")
    assert products.endswith("--rerun-from odm_meshing")
    assert not (workspace.work / pose_recipe.SFM_CHOICE_FILE).exists()
    assert not (workspace.work / "odm_sparse.sha256").exists()


@pytest.mark.parametrize("stage", processor_stages.PROCESSOR_STAGES)
def test_each_stage_job_takes_its_part_of_the_reflectance_step(stage: str) -> None:
    """The sparse Job measures the panel. Each later Job checks the factors before ODM.

    The opensfm stage of ODM undistorts the photos with the factors, so only the sparse Job
    writes the factor file, after the home shots, and checks the stamp after ODM.
    """
    job = build_direct_odm_stage_job(_staged_entry(), stage=stage, batch_id="b")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    first_odm = script.index("python3 run.py ")
    exports = script.index(f"export {ihv_reflectance.FACTORS_ENV}=")
    stamp_exit = f"exit {reflectance_step.STAMP_EXIT}"
    assert script.index("<<'PY_ODM_HOME_SHOTS'") < exports < first_odm
    if stage == "sparse":
        assert script.index(reflectance_step.SCRIPT) < exports
        assert script.rindex(stamp_exit) > script.rindex("python3 run.py ")
    else:
        assert reflectance_step.SCRIPT not in script
        assert script.index(stamp_exit) < script.rindex(stamp_exit) < first_odm


def test_the_later_stages_reuse_the_factor_file_of_the_sparse_stage(tmp_path: Path) -> None:
    """Only the sparse stage measures the panel, and each ODM call gets the same file."""
    workspace = _Workspace(tmp_path)
    for stage in processor_stages.PROCESSOR_STAGES:
        done = workspace.run(stage, None, PLAIN_COMMAND, reflectance=True)
        assert done.returncode == 0, (stage, done.stderr)

    factors = workspace.work / panel_factors.FACTORS_NAME
    assert workspace.calls()[0] == "panel factors"
    assert workspace.calls().count("panel factors") == 1
    used = (workspace.fake / "factors.log").read_text().splitlines()
    assert used == [str(factors)] * len(processor_stages.PROCESSOR_STAGES)


@pytest.mark.parametrize("damage", ["stamp", "other stamp", "factor file", "both"])
def test_a_later_stage_stops_before_odm_on_unstamped_undistorted_images(
    tmp_path: Path, damage: str
) -> None:
    """A later stage exits 93 and runs no ODM unless the images have the stamp of the file."""
    workspace = _Workspace(tmp_path)
    assert workspace.run("sparse", None, PLAIN_COMMAND, reflectance=True).returncode == 0
    stamp = workspace.work / reflectance_step.STAMP_PATH
    if damage == "other stamp":
        stamp.write_text("0" * 64 + "\n")
    if damage in {"stamp", "both"}:
        stamp.unlink()
    if damage in {"factor file", "both"}:
        (workspace.work / panel_factors.FACTORS_NAME).unlink()
    calls = workspace.calls()

    for stage in processor_stages.PROCESSOR_STAGES[1:]:
        done = workspace.run(stage, None, PLAIN_COMMAND, reflectance=True)
        assert done.returncode == reflectance_step.STAMP_EXIT, (stage, done.stderr)
        assert "rerun from opensfm" in done.stderr
    assert workspace.calls() == calls


def test_a_sparse_stage_without_our_odm_edit_stops_and_its_retry_runs_no_odm(
    tmp_path: Path,
) -> None:
    """Stock ODM writes no stamp, so the sparse stage exits 93 after ODM.

    A retry of the stage then finds undistorted images without the stamp and exits 93
    before ODM.
    """
    workspace = _Workspace(tmp_path)
    (workspace.fake / "stock-odm").touch()
    done = workspace.run("sparse", None, PLAIN_COMMAND, reflectance=True)
    assert done.returncode == reflectance_step.STAMP_EXIT
    assert workspace.calls() == [
        "panel factors",
        "run.py --opt --project-path /workspace job --end-with opensfm",
    ]

    (workspace.fake / "stock-odm").unlink()
    done = workspace.run("sparse", None, PLAIN_COMMAND, reflectance=True)
    assert done.returncode == reflectance_step.STAMP_EXIT
    assert workspace.calls()[2:] == ["panel factors"]


def _photo_list_scenario(work: Path, *, with_home_shots: bool) -> tuple[str, str, str]:
    """Write a workspace as the sparse stage leaves it, and return its three photo lists.

    The lists are the one of the metadata preflight, the one without the home shots, and the
    turned one of ``heading_offset.py``.
    """
    kept = '[{"filename":"a.tif","yaw":10}]'
    turned = '[{"filename":"a.tif","yaw":14.2}]'
    verified = kept
    (work / "images").mkdir(parents=True)
    (work / "images" / "a.tif").write_text("a")
    if with_home_shots:
        verified = '[{"filename":"a.tif","yaw":10},{"filename":"home.tif","yaw":3}]'
        (work / home_shots.HELD_DIR).mkdir()
        (work / home_shots.HELD_DIR / "home.tif").write_text("home")
        (work / home_shots.SAVED_CACHE_NAME).write_text(verified)
    (work / pose_recipe.TAGS_FILE).write_text(kept)
    (work / "images.json").write_text(turned)
    return verified, kept, turned


def _stage_checks(work: Path, verified: str, kept: str, *, with_home_shots: bool) -> str:
    """Return bash that stands in for the source checks and the home-shot step of a Job."""
    images = shlex.quote(f"{work}/images.json")
    check = f'test "$(cat {images})" = {shlex.quote(verified)}\n'
    if not with_home_shots:
        return check
    held = shlex.quote(f"{work}/{home_shots.HELD_DIR}")
    return (
        check
        + f"cp -- {images} {shlex.quote(f'{work}/{home_shots.SAVED_CACHE_NAME}')}\n"
        + f"mkdir -p {held}\n"
        + f"mv -- {shlex.quote(f'{work}/images/home.tif')} {held}/\n"
        + f"printf '%s' {shlex.quote(kept)} > {images}\n"
    )


@pytest.mark.parametrize("with_home_shots", [False, True])
def test_later_stages_check_the_preflight_list_and_give_odm_the_turned_list(
    tmp_path: Path, with_home_shots: bool
) -> None:
    """The source checks of a later stage see the preflight list, and ODM the turned list.

    Without the step, a set with no home shots would fail the metadata check on the turned
    list. A stage Job that stopped after its checks leaves the same state for its retry.
    """
    work = tmp_path / "work"
    verified, kept, turned = _photo_list_scenario(work, with_home_shots=with_home_shots)
    checks = _stage_checks(work, verified, kept, with_home_shots=with_home_shots)
    later = (
        "set -euo pipefail\n"
        + pose_recipe.restore_tag_database(str(work), keep_turned=True)
        + home_shot_step.restore_script(str(work))
        + checks
    )
    turned_back = pose_recipe.restore_turned_headings(str(work))

    stopped = subprocess.run(
        ["bash", "-c", later + "exit 7\n"], capture_output=True, text=True
    )
    assert stopped.returncode == 7, stopped.stderr
    for _ in processor_stages.PROCESSOR_STAGES[1:]:
        done = subprocess.run(
            ["bash", "-c", later + turned_back], capture_output=True, text=True
        )
        assert done.returncode == 0, done.stderr
        assert (work / "images.json").read_text() == turned
        assert (work / pose_recipe.TAGS_FILE).read_text() == kept
        assert not (work / pose_recipe.TURNED_FILE).exists()


@pytest.mark.parametrize("with_home_shots", [False, True])
def test_a_sparse_retry_checks_the_preflight_list(
    tmp_path: Path, with_home_shots: bool
) -> None:
    """A retried sparse stage puts the tag database back before its checks."""
    work = tmp_path / "work"
    verified, kept, _ = _photo_list_scenario(work, with_home_shots=with_home_shots)
    script = (
        "set -euo pipefail\n"
        + pose_recipe.restore_tag_database(str(work), keep_turned=False)
        + home_shot_step.restore_script(str(work))
        + _stage_checks(work, verified, kept, with_home_shots=with_home_shots)
    )
    done = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (work / "images.json").read_text() == kept
    assert not (work / pose_recipe.TAGS_FILE).exists()
    assert not (work / pose_recipe.TURNED_FILE).exists()


@pytest.mark.parametrize("stage", processor_stages.PROCESSOR_STAGES)
def test_each_stage_job_puts_the_tag_database_back_before_its_checks(stage: str) -> None:
    """The tag step comes before the home-shot restore, and a later Job turns the list back."""
    job = build_direct_odm_stage_job(_staged_entry(), stage=stage, batch_id="b")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    tags = script.index(f"/{pose_recipe.TAGS_FILE} ]; then")
    assert tags < script.index(home_shots.SAVED_CACHE_NAME)
    if stage == "sparse":
        assert pose_recipe.TURNED_FILE not in script
        return
    turned_back = script.rindex(pose_recipe.TURNED_FILE)
    assert (
        script.index("<<'PY_ODM_HOME_SHOTS'") < turned_back < script.index("python3 run.py ")
    )


def test_the_sparse_job_passes_the_scatter_waiver_to_each_pose_gate_call() -> None:
    """The staged sparse Job gives the waiver of an entry to both checks and the gate."""
    job = build_direct_odm_stage_job(
        _staged_entry(accept_heading_scatter=True), stage="sparse", batch_id="b"
    )
    script = pod_spec_of(job)["containers"][0]["args"][0]
    assert script.count("/pose_gate.py ") == script.count("--accept-scatter") == 3
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_the_sparse_job_takes_the_entry_heading_offset() -> None:
    """An entry offset replaces the heading checks in the sparse Job, as in the full script."""
    job = build_direct_odm_stage_job(
        _staged_entry(heading_offset=-2.25), stage="sparse", batch_id="b"
    )
    script = pod_spec_of(job)["containers"][0]["args"][0]
    assert "recipe=-2.25\n" in script
    assert "pose_gate.py --heading-check" not in script
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)
