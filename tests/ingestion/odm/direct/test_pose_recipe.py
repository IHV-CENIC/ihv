"""Tests for the pose recipe steps of ``ingestion/odm/direct/pose_recipe.py``."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct import pose_recipe
from ingestion.odm.direct.batch_process_job import build_direct_odm_job
from tests.support.direct_odm_job_test_support import direct_odm_entry
from tests.support.k8s_manifest_support import pod_spec_of

# A stand-in for python3 in the ODM image. It logs each ODM call with the OpenSfM config of
# its environment, each line end as a semicolon, and writes the sparse files. It answers the
# two scripts of /opt/ihv-odm with the records of the scenario. Other calls go to Python.
FAKE_PYTHON = r"""#!/bin/bash
set -euo pipefail
case "$1" in
  run.py)
    config="${IHV_OPENSFM_CONFIG:-}"
    printf '%s|%s\n' "$*" "${config//$'\n'/;}" >> "$FAKE/odm.log"
    mkdir -p "$WORK/opensfm"
    for f in reconstruction.json reconstruction.topocentric.json; do
      printf '%s\n' "$*" > "$WORK/opensfm/$f"
    done
    ;;
  /opt/ihv-odm/pose_gate.py)
    if [ "$2" = --heading-check ]; then
      cp "$FAKE/check.json" "$4"
    else
      cp "$FAKE/gate.json" "$3"
    fi
    ;;
  /opt/ihv-odm/heading_offset.py)
    if [ -f "$WORK/images.tags.json" ]; then echo "offset applied before" >&2; exit 1; fi
    cp "$2" "$WORK/images.tags.json"
    printf '%s\n' "$3" >> "$FAKE/offset.log"
    ;;
  *)
    exec "$REAL_PYTHON" "$@"
    ;;
esac
"""
COMMAND = 'python3 run.py --opt "${ODM_SFM[@]}" --project-path /workspace job'


def _run(
    tmp_path: Path,
    mode: str,
    *,
    nadir: bool = True,
    straightforward: bool = True,
    gate_pass: bool = True,
    earlier_offset: bool = False,
) -> tuple[subprocess.CompletedProcess[str], Path, Path]:
    """Run the sparse steps of one scenario with the stand-in python3.

    Returns the finished process, the folder of the stand-in logs, and the workspace.
    """
    fake, work = tmp_path / "fake", tmp_path / "work"
    fake.mkdir()
    work.mkdir()
    (fake / "python3").write_text(FAKE_PYTHON)
    (fake / "python3").chmod(0o755)
    (work / "images.json").write_text("[]")
    if earlier_offset:
        (work / "images.tags.json").write_text("[]")
    check = {"nadir": nadir, "straightforward": straightforward, "offset": -1.53}
    (fake / "check.json").write_text(json.dumps(check))
    (fake / "gate.json").write_text(json.dumps({"gate_pass": gate_pass}))
    script = "set -euo pipefail\n" + pose_recipe.sparse_steps(COMMAND, str(work), mode)
    env = os.environ | {
        "PATH": f"{fake}:{os.environ['PATH']}",
        "FAKE": str(fake),
        "WORK": str(work),
        "REAL_PYTHON": sys.executable,
    }
    done = subprocess.run(["bash", "-c", script], env=env, text=True, capture_output=True)
    return done, fake, work


def _odm_calls(fake: Path) -> list[str]:
    """Return the logged ODM calls of a scenario."""
    path = fake / "odm.log"
    return path.read_text().splitlines() if path.exists() else []


def test_a_straightforward_nadir_set_takes_the_offset_and_the_triangulation_pass(
    tmp_path: Path,
) -> None:
    """The offset applies, then triangulation reruns opensfm with the recipe config."""
    done, fake, work = _run(tmp_path, "auto")
    assert done.returncode == 0, done.stderr
    first, second = _odm_calls(fake)
    assert first.startswith("run.py --opt --project-path /workspace job --end-with opensfm|")
    assert first.endswith("|")
    args, config = second.split("|", 1)
    assert "--sfm-algorithm triangulation" in args
    assert args.endswith("--rerun-from opensfm --end-with opensfm")
    assert config == ";".join(pose_recipe.OPENSFM_CONFIG)
    assert (fake / "offset.log").read_text().split() == ["-1.53"]
    assert (work / "odm_sparse.sha256").exists()


def test_a_set_that_needs_review_stops_before_any_change(tmp_path: Path) -> None:
    """A nadir set outside the limits fails with the review exit and keeps its database."""
    done, fake, work = _run(tmp_path, "auto", straightforward=False)
    assert done.returncode == pose_recipe.REVIEW_EXIT
    assert "heading check needs review" in done.stderr
    assert len(_odm_calls(fake)) == 1
    assert not (fake / "offset.log").exists()
    assert not (work / "images.tags.json").exists()


def test_an_oblique_set_keeps_the_incremental_reconstruction(tmp_path: Path) -> None:
    """In auto mode, an oblique set runs no offset and no triangulation pass."""
    done, fake, work = _run(tmp_path, "auto", nadir=False, straightforward=False)
    assert done.returncode == 0, done.stderr
    assert len(_odm_calls(fake)) == 1
    assert not (fake / "offset.log").exists()
    assert (work / "odm_sparse.sha256").exists()


def test_mode_on_takes_the_recipe_for_an_oblique_set(tmp_path: Path) -> None:
    """An entry with pose_recipe on runs the recipe whatever the nadir test says."""
    done, fake, _ = _run(tmp_path, "on", nadir=False)
    assert done.returncode == 0, done.stderr
    assert len(_odm_calls(fake)) == 2


def test_a_failed_gate_stops_before_the_dense_stages(tmp_path: Path) -> None:
    """A triangulation reconstruction that fails the gate ends the Job with the gate exit."""
    done, _, work = _run(tmp_path, "auto", gate_pass=False)
    assert done.returncode == pose_recipe.GATE_FAILED_EXIT
    assert "pose gate failed" in done.stderr
    assert not (work / "odm_sparse.sha256").exists()


def test_a_retry_restores_the_tag_database_before_the_check(tmp_path: Path) -> None:
    """An offset of an earlier attempt is undone first, so the measured offset applies once."""
    done, fake, work = _run(tmp_path, "auto", earlier_offset=True)
    assert done.returncode == 0, done.stderr
    assert (fake / "offset.log").read_text().split() == ["-1.53"]
    assert (work / "images.tags.json").exists()


def test_the_sparse_check_fails_when_the_dense_stages_rewrite_the_reconstruction(
    tmp_path: Path,
) -> None:
    """A changed sparse file after the checksum ends the Job with the sparse exit."""
    done, _, work = _run(tmp_path, "auto")
    assert done.returncode == 0, done.stderr
    check = ["bash", "-c", "set -euo pipefail\n" + pose_recipe.sparse_unchanged(str(work))]
    assert subprocess.run(check, capture_output=True).returncode == 0
    (work / "opensfm" / "reconstruction.json").write_text("rewritten\n")
    changed = subprocess.run(check, capture_output=True, text=True)
    assert changed.returncode == pose_recipe.SPARSE_CHANGED_EXIT
    assert "ODM rewrote the sparse reconstruction" in changed.stderr


def _script(entry: dict[str, Any], require_metadata: bool = True) -> str:
    """Return the processor script of a direct-ODM Job for one entry."""
    job = build_direct_odm_job(
        entry, batch_id="pose-recipe", require_metadata=require_metadata
    )
    return str(pod_spec_of(job)["containers"][0]["args"][0])


def test_the_processor_of_a_multispectral_set_runs_the_recipe_before_the_dense_stages() -> (
    None
):
    """The heading check, offset, and gate come before the geometry guard and meshing."""
    entry = direct_odm_entry() | {"asset_class": "drone_multispectral"}
    script = _script(entry)
    order = [
        "--end-with opensfm\n",
        "pose_gate.py --heading-check",
        "heading_offset.py",
        "--rerun-from opensfm --end-with opensfm",
        "odm_pose_gate.json",
        "odm_sparse.sha256)",
        "--end-with odm_filterpoints",
        "--rerun-from odm_meshing",
        "sha256sum --check --quiet odm_sparse.sha256",
    ]
    positions = [script.index(step) for step in order]
    assert positions == sorted(positions)
    assert script.count("python3 run.py ") == 4
    assert script.count(pose_recipe.SFM_OPTIONS) == 4
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


@pytest.mark.parametrize(
    ("changes", "require_metadata"),
    [
        ({"asset_class": "drone_rgb_image"}, True),
        ({"asset_class": "drone_multispectral"}, False),
        ({"asset_class": "drone_multispectral", "pose_recipe": "off"}, True),
    ],
)
def test_other_sets_keep_the_incremental_processor(
    changes: dict[str, str], require_metadata: bool
) -> None:
    """RGB sets, sets without prepared metadata, and pose_recipe off run no recipe."""
    script = _script(direct_odm_entry() | changes, require_metadata)
    assert "pose_gate.py" not in script
    assert pose_recipe.SFM_OPTIONS not in script


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"asset_class": "drone_multispectral", "pose_recipe": "yes"}, "must be one of"),
        ({"asset_class": "drone_rgb_image", "pose_recipe": "on"}, "needs a multispectral set"),
    ],
)
def test_an_invalid_pose_recipe_field_stops_the_render(
    changes: dict[str, str], message: str
) -> None:
    """A value outside auto, on, and off, or on for an RGB set, is refused."""
    with pytest.raises(ValueError, match=message):
        _script(direct_odm_entry() | changes)


def test_an_orthophoto_recovery_entry_runs_no_recipe() -> None:
    """A recovery entry reuses its reconstruction: auto skips the recipe, and on is refused."""
    entry = direct_odm_entry() | {
        "asset_class": "drone_multispectral",
        "odm_orthophoto_strategy": "reuse",
    }
    assert pose_recipe.pose_recipe_mode(entry, require_metadata=True) is None
    with pytest.raises(ValueError, match="no orthophoto recovery strategy"):
        pose_recipe.pose_recipe_mode(entry | {"pose_recipe": "on"}, require_metadata=True)
