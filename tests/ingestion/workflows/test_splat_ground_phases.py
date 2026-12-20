"""Run the ground-patch phases with stand-ins for COLMAP and the stage functions."""

import json
from pathlib import Path
import shutil

import numpy as np
import pytest

from ingestion.workflows import splat_ground_phases as phases
from tests.support.colmap_model_test_support import write_camera, write_images

SPEC = {"guided_directions": [], "holdout_directions": ["view-00"]}
AUDIT = {
    "directions": {
        "view-00": {"holdouts": {"view-00/eval_capture_000002.jpg": {"passes": True}}}
    }
}


def write_model(root, *, shift=0.0):
    """Write a two-view model; ``shift`` moves the second camera along x."""
    root.mkdir(parents=True)
    rows = [
        ("view-00/train_capture_000001.jpg", np.eye(3), np.zeros(3), np.zeros((0, 2)), []),
        (
            "view-00/eval_capture_000002.jpg",
            np.eye(3),
            np.array([-1.0 - shift, 0, 0]),
            np.zeros((0, 2)),
            [],
        ),
    ]
    write_images(root, rows)
    write_camera(root, (100.0, 100.0, 50.0, 50.0), size=100)
    return root


def write_base(tmp_path):
    """Write the mapping output and the prepared input that the phases read."""
    base = tmp_path / "base"
    write_model(base / "raw-models/0")
    (base / "model").mkdir()
    (base / "model/accepted-models.txt").write_text("0\n")
    (base / "matched.db").write_bytes(b"matched database")
    prepared = tmp_path / "prepared"
    (prepared / "images").mkdir(parents=True)
    rows = [
        {"name": n, "split": s, "physical_capture_id": n, "source_id": "clip"}
        for n, s in (
            ("view-00/train_capture_000001.jpg", "train"),
            ("view-00/eval_capture_000002.jpg", "eval"),
        )
    ]
    (prepared / "expected-images.json").write_text(json.dumps(rows))
    return base, tmp_path / "patch", prepared


def run(phase, base, root, prepared, spec=SPEC):
    """Run one phase with the test spec."""
    return phases.run_phase(phase, base=base, root=root, prepared=prepared, spec=spec)


def test_guided_without_directions_copies_matches_and_reruns_as_published(tmp_path):
    """Publish the mapping database unchanged, and return the published status on a rerun."""
    base, root, prepared = write_base(tmp_path)
    first = run("guided", base, root, prepared)
    assert first == {
        "phase": "guided",
        "status": "passed",
        "guided_directions": [],
        "added_pairs": 0,
    }
    assert (root / "guided/guided.db").read_bytes() == b"matched database"
    (base / "matched.db").unlink()
    assert run("guided", base, root, prepared) == first


def test_guided_rejects_views_without_a_held_out_capture_in_a_held_out_direction(tmp_path):
    """Fail before matching when the prepared names hold out nothing in a spec direction."""
    base, root, prepared = write_base(tmp_path)
    spec = {**SPEC, "holdout_directions": ["view-00", "view-01"]}
    with pytest.raises(ValueError, match=r"hold out no capture in \['view-01'\]"):
        run("guided", base, root, prepared, spec)
    assert not (root / "guided").exists()
    (failed,) = root.glob("guided-failed-*")
    assert "view-01" in json.loads((failed / "status.json").read_text())["reason"]


def test_guided_directions_reach_the_matching_stage(tmp_path, monkeypatch):
    """Pass the directions, policy and threads of the spec to the guided matching stage."""
    base, root, prepared = write_base(tmp_path)
    calls = []

    def guided(database, model, output, **options):
        calls.append((database, model, options))
        output.write_bytes(b"guided")
        return {"candidates": 3, "added_pairs": 2, "added_matches": 40}

    monkeypatch.setattr(phases, "add_guided_matches", guided)
    spec = {**SPEC, "guided_directions": ["view-01"], "guided_policy": {"band_px": 3.0}}
    result = phases.run_phase(
        "guided", base=base, root=root, prepared=prepared, spec=spec, threads=6
    )
    assert result["added_matches"] == 40
    database, model, options = calls[0]
    assert (database, model) == (base / "matched.db", base / "raw-models/0")
    assert options["directions"] == ["view-01"] and options["workers"] == 6
    assert options["policy"] == {"band_px": 3.0}


def fake_triangulator(shift):
    """Copy the input model to the output, moving one camera by ``shift``."""

    def triangulate(command, *, check, timeout):
        assert check and command[1] == "point_triangulator"
        options = dict(zip(command[2::2], command[3::2]))
        assert options["--clear_points"] == "1" and options["--refine_intrinsics"] == "0"
        assert options["--Mapper.ba_refine_sensor_from_rig"] == "0"
        output = options["--output_path"]
        shutil.rmtree(output)
        write_model(Path(output), shift=shift)

    return triangulate


def test_triangulation_keeps_every_pose_and_camera(tmp_path, monkeypatch):
    """Publish the rebuilt model when its poses and cameras match the mapping model."""
    base, root, prepared = write_base(tmp_path)
    run("guided", base, root, prepared)
    monkeypatch.setattr(phases.subprocess, "run", fake_triangulator(0.0))
    result = run("triangulate", base, root, prepared)
    assert result["pose_change"]["max_center_shift"] == 0.0
    assert (root / "triangulate/model/images.bin").is_file()


def test_a_moved_pose_holds_and_keeps_its_work(tmp_path, monkeypatch):
    """Hold on a moved pose, publish nothing, and keep the work with its reason."""
    base, root, prepared = write_base(tmp_path)
    run("guided", base, root, prepared)
    monkeypatch.setattr(phases.subprocess, "run", fake_triangulator(0.01))
    with pytest.raises(phases.PhaseHold, match="moved a pose"):
        run("triangulate", base, root, prepared)
    assert not (root / "triangulate").exists()
    (held,) = root.glob("triangulate-held-*")
    status = json.loads((held / "status.json").read_text())
    assert status["status"] == "held" and "moved a pose" in status["reason"]
    assert (held / "model/images.bin").is_file()


def test_phases_run_in_order(tmp_path):
    """Refuse a phase before the phases it reads are published."""
    base, root, prepared = write_base(tmp_path)
    with pytest.raises(ValueError, match="needs the published guided"):
        run("admit", base, root, prepared)


def test_admission_drops_the_held_out_views_that_fail_the_audit(tmp_path, monkeypatch):
    """Audit the triangulated model first, and reject each failing held-out view."""
    base, root, prepared = write_base(tmp_path)
    for phase in ("guided", "triangulate"):
        (root / phase).mkdir(parents=True)
        (root / phase / "status.json").write_text("{}")
    failing = {"view-00/eval_capture_000002.jpg": {"passes": False}}
    audits = []

    def audit(model, roles, policy):
        audits.append((model, sorted(roles)))
        return {"directions": {"view-00": {"holdouts": failing}}}

    seen = {}

    def admit(candidate, rows, destination, **options):
        seen.update(options)
        return {"status": "ground_geometry_admitted"}

    monkeypatch.setattr(phases, "audit_holdouts", audit)
    monkeypatch.setattr(phases, "admit_ground_patch", admit)
    status = run("admit", base, root, prepared)

    assert seen["rejected_views"] == ["view-00/eval_capture_000002.jpg"]
    assert audits == [
        (
            root / "triangulate/model",
            ["view-00/eval_capture_000002.jpg", "view-00/train_capture_000001.jpg"],
        )
    ]
    assert status["failed_holdouts"] == ["view-00/eval_capture_000002.jpg"]


def test_admission_hold_and_screen_gate_reach_the_cli(tmp_path, monkeypatch):
    """Exit 1 on an admission hold, then pass the screen with the admitted views."""
    base, root, prepared = write_base(tmp_path)
    for phase in ("guided", "triangulate"):
        (root / phase).mkdir(parents=True)
        (root / phase / "status.json").write_text("{}")

    def hold(*args, **kwargs):
        raise phases.AdmissionHold("too few captures")

    monkeypatch.setattr(phases, "admit_ground_patch", hold)
    monkeypatch.setattr(phases, "audit_holdouts", lambda model, roles, policy: AUDIT)
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC))
    arguments = ["--base", str(base), "--root", str(root), "--prepared", str(prepared)]
    assert phases.main(["admit", *arguments, "--spec", str(spec)]) == phases.HOLD_EXIT_CODE
    (held,) = root.glob("admit-held-*")
    assert "too few captures" in json.loads((held / "status.json").read_text())["reason"]

    pilot = root / "admit/admitted/pilot"
    pilot.mkdir(parents=True)
    (root / "admit/status.json").write_text("{}")
    (pilot / "expected-images.json").write_text(
        json.dumps([{"name": "view-00/eval_capture_000002.jpg"}])
    )
    seen = {}

    def gate(audit, roles, supported, *, holdout_directions, policy):
        seen.update(supported=supported, directions=holdout_directions)
        return {"status": "passed", "holds": []}

    monkeypatch.setattr(phases, "assess_holdout_gate", gate)
    assert phases.main(["screen", *arguments, "--spec", str(spec)]) == 0
    assert seen == {
        "supported": ["view-00/eval_capture_000002.jpg"],
        "directions": ["view-00"],
    }
    assert json.loads((root / "screen/status.json").read_text())["gate"]["status"] == "passed"
