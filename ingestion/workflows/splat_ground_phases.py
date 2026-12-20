"""Run the ground-patch phases that follow COLMAP mapping: guided, triangulate, admit, screen.

Each phase reads the output of the one before it under the patch root and publishes its own
folder there with a ``status.json``. A rerun of a published phase returns that status and
does no work, so a retried Job resumes the chain. The base root holds the COLMAP mapping
output: ``matched.db``, ``raw-models`` and ``model/accepted-models.txt``.

The patch spec is a JSON object with ``guided_directions``, ``holdout_directions``, and the
optional ``guided_policy``, ``admission_policy``, ``audit_policy`` and ``name_pattern``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from ingestion.workflows.splat_fixed_pose import pose_change
from ingestion.workflows.splat_ground_admission import (
    AdmissionHold,
    DEFAULT_POSE_TOLERANCE,
    admit_ground_patch,
)
from ingestion.workflows.splat_guided_matching import add_guided_matches
from ingestion.workflows.splat_holdout_audit import (
    DEFAULT_AUDIT_POLICY,
    DEFAULT_NAME_PATTERN,
    assess_holdout_gate,
    audit_holdouts,
    view_roles_from_names,
)

PHASES = ("guided", "triangulate", "admit", "screen")
TRIANGULATION_TIMEOUT_SECONDS = 3600
# The exit status of a hold. The Dagster owner ends the chain on it without a failure.
HOLD_EXIT_CODE = 3


class PhaseHold(RuntimeError):
    """The patch does not pass a phase. The chain stops without a retry."""


def accepted_model(base: Path) -> Path:
    """Return the raw model of the first component that passed the mapping screen."""
    accepted = (base / "model/accepted-models.txt").read_text().split()
    if not accepted or not accepted[0].isdecimal():
        raise ValueError("the mapping phase accepted no COLMAP component")
    return base / "raw-models" / accepted[0]


def _check_held_out_views(expected: Path, spec: Mapping[str, Any]) -> None:
    """Reject prepared views that hold out no capture in a held-out direction of the spec.

    The admission and the screen read each split and capture from the image name. The i360
    preparation writes them with ``--eval-every`` and ``--eval-offset``.
    """
    names = [row["name"] for row in json.loads(expected.read_text())]
    roles = view_roles_from_names(names, spec.get("name_pattern", DEFAULT_NAME_PATTERN))
    held_out = {role.direction for role in roles.values() if role.split == "eval"}
    missing = sorted(set(spec["holdout_directions"]) - held_out)
    if missing:
        raise ValueError(f"the prepared views hold out no capture in {missing}")


def _guided(
    base: Path, work: Path, expected: Path, spec: Mapping[str, Any], threads: int
) -> dict:
    _check_held_out_views(expected, spec)
    database = work / "guided.db"
    directions = list(spec.get("guided_directions", []))
    if not directions:
        shutil.copyfile(base / "matched.db", database)
        return {"guided_directions": [], "added_pairs": 0}
    report = add_guided_matches(
        base / "matched.db",
        accepted_model(base),
        database,
        directions=directions,
        name_pattern=spec.get("name_pattern", DEFAULT_NAME_PATTERN),
        policy=spec.get("guided_policy"),
        workers=threads,
    )
    keys = ("candidates", "added_pairs", "added_matches")
    return {"guided_directions": directions, **{key: report[key] for key in keys}}


def _triangulate(
    base: Path, root: Path, work: Path, images: Path, threads: int, colmap: str
) -> dict:
    model = accepted_model(base)
    output = work / "model"
    output.mkdir()
    subprocess.run(
        [
            colmap,
            "point_triangulator",
            "--database_path",
            str(root / "guided/guided.db"),
            "--image_path",
            str(images),
            "--input_path",
            str(model),
            "--output_path",
            str(output),
            "--clear_points",
            "1",
            "--refine_intrinsics",
            "0",
            "--Mapper.ba_use_gpu",
            "0",
            "--Mapper.ba_refine_sensor_from_rig",
            "0",
            "--Mapper.num_threads",
            str(threads),
        ],
        check=True,
        timeout=TRIANGULATION_TIMEOUT_SECONDS,
    )
    for name in ("cameras.bin", "rigs.bin"):
        if (model / name).is_file() and (model / name).read_bytes() != (
            output / name
        ).read_bytes():
            raise PhaseHold(f"triangulation changed {name}")
    change = pose_change(model, output)
    if any(change[key] > limit for key, limit in DEFAULT_POSE_TOLERANCE.items()):
        raise PhaseHold(f"triangulation moved a pose: {change}")
    return {"source_model": str(model), "pose_change": change}


def _holdout_audit(
    root: Path, expected: Path, spec: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Audit the held-out views of the triangulated model, and return the roles and audit."""
    names = [row["name"] for row in json.loads(expected.read_text())]
    roles = view_roles_from_names(names, spec.get("name_pattern", DEFAULT_NAME_PATTERN))
    policy = spec.get("audit_policy", {})
    audit = audit_holdouts(
        root / "triangulate/model",
        roles,
        policy={key: policy[key] for key in policy if key in DEFAULT_AUDIT_POLICY},
    )
    return roles, audit


def _admit(
    root: Path, work: Path, expected: Path, spec: Mapping[str, Any], colmap: str
) -> dict:
    """Reject the held-out views that fail the audit, then admit the rest of the model.

    A failing held-out view has too few or too poor training observations to judge the
    splat from. The December 14 native run deleted these views before admission.
    """
    _, audit = _holdout_audit(root, expected, spec)
    rejected = sorted(
        name
        for direction in spec["holdout_directions"]
        for name, row in audit["directions"][direction]["holdouts"].items()
        if not row["passes"]
    )
    policy = spec.get("admission_policy", {})
    try:
        summary = admit_ground_patch(
            root / "triangulate/model",
            json.loads(expected.read_text()),
            work / "admitted",
            screen_policy=policy.get("screen"),
            subset_policy=policy.get("subset"),
            pose_tolerance=policy.get("pose"),
            rejected_views=rejected,
            colmap=colmap,
        )
    except AdmissionHold as hold:
        raise PhaseHold(str(hold)) from hold
    return {**summary, "failed_holdouts": rejected}


def _screen(root: Path, expected: Path, spec: Mapping[str, Any]) -> dict:
    admitted = json.loads((root / "admit/admitted/pilot/expected-images.json").read_text())
    roles, audit = _holdout_audit(root, expected, spec)
    policy = spec.get("audit_policy", {})
    gate = assess_holdout_gate(
        audit,
        roles,
        [row["name"] for row in admitted],
        holdout_directions=spec["holdout_directions"],
        policy={key: policy[key] for key in policy if key not in DEFAULT_AUDIT_POLICY},
    )
    result = {"audit": audit, "gate": gate}
    if gate["status"] != "passed":
        raise PhaseHold(f"the held-out gate holds: {gate['holds']}")
    return result


def run_phase(
    phase: str,
    *,
    base: Path,
    root: Path,
    prepared: Path,
    spec: Mapping[str, Any],
    threads: int = 1,
    colmap: str = "colmap",
) -> dict[str, Any]:
    """Run one phase unless it is already published, and return its status.

    ``prepared`` is the prepared COLMAP input with ``images`` and ``expected-images.json``.
    A hold or a failure keeps its work in ``<phase>-held-<UTC time>`` or
    ``<phase>-failed-<UTC time>`` with its reason, and publishes no phase folder, so a later
    run with changed inputs can try the phase again.
    """
    if phase not in PHASES:
        raise ValueError(f"unknown ground-patch phase: {phase}")
    published = root / phase
    if (published / "status.json").is_file():
        return json.loads((published / "status.json").read_text())
    for previous in PHASES[: PHASES.index(phase)]:
        if not (root / previous / "status.json").is_file():
            raise ValueError(f"phase {phase} needs the published {previous} phase")
    root.mkdir(parents=True, exist_ok=True)
    expected = prepared / "expected-images.json"
    work = Path(tempfile.mkdtemp(prefix=f".{phase}-", dir=root))
    steps: dict[str, Callable[[], dict]] = {
        "guided": lambda: _guided(base, work, expected, spec, threads),
        "triangulate": lambda: _triangulate(
            base, root, work, prepared / "images", threads, colmap
        ),
        "admit": lambda: _admit(root, work, expected, spec, colmap),
        "screen": lambda: _screen(root, expected, spec),
    }
    try:
        result = {"phase": phase, "status": "passed", **steps[phase]()}
    except Exception as error:
        # Keep the work of a hold or a failure, with its reason, for the next diagnosis.
        status = "held" if isinstance(error, PhaseHold) else "failed"
        record = {
            "phase": phase,
            "status": status,
            "reason": f"{type(error).__name__}: {error}",
        }
        (work / "status.json").write_text(json.dumps(record, indent=2) + "\n")
        os.replace(work, root / f"{phase}-{status}-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}")
        raise
    (work / "status.json").write_text(json.dumps(result, indent=2) + "\n")
    os.replace(work, published)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run one phase. Exit ``HOLD_EXIT_CODE`` on a hold, so the Job fails without a retry."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("phase", choices=PHASES)
    parser.add_argument("--base", type=Path, required=True, help="COLMAP mapping root")
    parser.add_argument("--root", type=Path, required=True, help="patch output root")
    parser.add_argument("--prepared", type=Path, required=True, help="prepared COLMAP input")
    parser.add_argument("--spec", type=Path, required=True, help="patch spec JSON")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--colmap", default="colmap")
    args = parser.parse_args(argv)
    try:
        result = run_phase(
            args.phase,
            base=args.base,
            root=args.root,
            prepared=args.prepared,
            spec=json.loads(args.spec.read_text()),
            threads=args.threads,
            colmap=args.colmap,
        )
    except PhaseHold as hold:
        print("GROUND_PHASE_HELD", json.dumps({"phase": args.phase, "reason": str(hold)}))
        return HOLD_EXIT_CODE
    print("GROUND_PHASE", json.dumps({"phase": args.phase, "status": result["status"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
