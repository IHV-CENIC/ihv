"""Gate a patch on held-out views scored against training-only tracks."""

import json
import struct

import numpy as np
import pytest

from ingestion.workflows.splat_holdout_audit import (
    ViewRole,
    assess_holdout_gate,
    audit_holdouts,
    main,
    view_roles_from_names,
)

FOCAL, CENTER, SIZE = 400.0, 320.0, 640
# World-to-camera rotations: "right" looks along +y, "left" along -y; camera y points down.
FACES = {
    "right": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=float),
    "left": np.array([[-1, 0, 0], [0, 0, -1], [0, -1, 0]], dtype=float),
}
CAPTURES = range(30)
EVAL_CAPTURES = {2, 7, 12, 17, 22, 27}


def name(face, capture):
    split = "eval" if capture in EVAL_CAPTURES else "train"
    return f"{face}/{split}_capture_{capture:06d}.jpg"


def quaternion(r):
    """Return (w, x, y, z) for a rotation matrix by the largest-component method."""
    if np.trace(r) > 0:
        s = 2 * np.sqrt(1 + np.trace(r))
        return s / 4, (r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s
    i = int(np.argmax(np.diag(r)))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = 2 * np.sqrt(1 + r[i, i] - r[j, j] - r[k, k])
    q = [0.0] * 4
    q[0] = (r[k, j] - r[j, k]) / s
    q[1 + i], q[1 + j], q[1 + k] = s / 4, (r[i, j] + r[j, i]) / s, (r[i, k] + r[k, i]) / s
    return tuple(q)


def write_model(root, *, shift=None, keep=None, camera_model=1, extra_image=None):
    """Write cameras.bin and images.bin for two side faces along a straight path."""
    rng = np.random.default_rng(7)
    shift, keep = shift or {}, keep or {}
    points = np.concatenate(
        [
            np.column_stack(
                [
                    rng.uniform(-1, 10, 900),
                    side * rng.uniform(2, 4, 900),
                    rng.uniform(-1, 1, 900),
                ]
            )
            for side in (1, -1)
        ]
    )
    views = [(face, capture) for capture in CAPTURES for face in FACES]
    if extra_image:
        views.append(extra_image)
    records = []
    for image_id, (face, capture) in enumerate(views, 1):
        r = FACES[face]
        center = np.array([0.3 * capture, 0.0, 0.0])
        local = (points - center) @ r.T
        with np.errstate(divide="ignore", invalid="ignore"):
            uv = FOCAL * local[:, :2] / local[:, 2:] + CENTER
        visible = np.flatnonzero(
            (local[:, 2] > 0.5) & (uv >= 0).all(axis=1) & (uv < SIZE).all(axis=1)
        )
        label = name(face, capture)
        visible = visible[: keep.get(label, len(visible))]
        observed = uv[visible] + rng.normal(0, 0.3, (len(visible), 2)) + shift.get(label, 0.0)
        t = -r @ center
        header = struct.pack("<IdddddddI", image_id, *quaternion(r), *t, 1)
        body = b"".join(
            struct.pack("<ddQ", u, v, int(point) + 1)
            for (u, v), point in zip(observed, visible)
        )
        records.append(
            header + label.encode() + b"\0" + struct.pack("<Q", len(visible)) + body
        )
    root.mkdir()
    (root / "images.bin").write_bytes(struct.pack("<Q", len(records)) + b"".join(records))
    params = (
        (FOCAL, FOCAL, CENTER, CENTER) if camera_model == 1 else (FOCAL, CENTER, CENTER, 0.01)
    )
    (root / "cameras.bin").write_bytes(
        struct.pack("<QiiQQ4d", 1, 1, camera_model, SIZE, SIZE, *params)
    )
    return root


def roles():
    return view_roles_from_names(name(face, capture) for capture in CAPTURES for face in FACES)


def test_view_roles_follow_the_configured_name_pattern():
    """Read direction, capture and split from names, and reject names the pattern misses."""
    assert view_roles_from_names(["view-01/eval_capture_010378.jpg"]) == {
        "view-01/eval_capture_010378.jpg": ViewRole("view-01", 10378, "eval")
    }
    custom = r"^(?P<direction>cam\d)/(?P<capture>\d+)-(?P<split>train|eval)\.png$"
    assert view_roles_from_names(["cam1/0042-train.png"], custom)["cam1/0042-train.png"] == (
        ViewRole("cam1", 42, "train")
    )
    with pytest.raises(ValueError, match="does not match"):
        view_roles_from_names(["view-01/capture_010378.jpg"])
    with pytest.raises(ValueError, match="direction, capture and split"):
        view_roles_from_names(["a"], r"^(?P<direction>.+)$")
    with pytest.raises(ValueError, match="one view per direction and capture"):
        view_roles_from_names(["a/train_capture_1.jpg", "a/eval_capture_1.jpg"])


def test_clean_holdouts_pass_on_every_direction(tmp_path):
    """Pass every held-out view of a clean model on both faces."""
    audit = audit_holdouts(write_model(tmp_path / "model"), roles())
    assert audit["triangulated_training_tracks"] > 1000
    for face in FACES:
        row = audit["directions"][face]
        assert row["views"] == len(CAPTURES)
        assert row["passing_holdouts"] == len(EVAL_CAPTURES)
        assert all(
            h["registered"] and h["observations"] >= 50 and h["p90_error_px"] < 1.5
            for h in row["holdouts"].values()
        )


def test_shifted_or_sparse_holdouts_fail_their_own_rule(tmp_path):
    """Fail a shifted view on p90 error and a sparse view on observations, keep the rest."""
    shifted, sparse = name("right", 7), name("right", 12)
    audit = audit_holdouts(
        write_model(tmp_path / "model", shift={shifted: 6.0}, keep={sparse: 30}), roles()
    )
    rows = audit["directions"]["right"]["holdouts"]
    assert rows[shifted]["observations"] >= 50 and rows[shifted]["p90_error_px"] > 4
    assert rows[sparse]["observations"] < 50 and rows[sparse]["p90_error_px"] < 1.5
    assert not rows[shifted]["passes"] and not rows[sparse]["passes"]
    assert audit["directions"]["right"]["passing_holdouts"] == len(EVAL_CAPTURES) - 2
    assert audit["directions"]["left"]["passing_holdouts"] == len(EVAL_CAPTURES)


def test_track_rules_come_from_the_policy(tmp_path):
    """Apply the track error and capture rules from the policy, and reject unknown keys."""
    model = write_model(tmp_path / "model", shift={name("right", 10): 25.0})
    base = audit_holdouts(model, roles())
    strict = audit_holdouts(model, roles(), policy={"max_track_rms_px": 0.05})
    assert strict["triangulated_training_tracks"] < base["triangulated_training_tracks"] / 10
    none = audit_holdouts(model, roles(), policy={"min_training_captures": len(CAPTURES) + 1})
    assert none["triangulated_training_tracks"] == 0
    assert none["directions"]["left"]["passing_holdouts"] == 0
    with pytest.raises(ValueError, match="unknown audit policy"):
        audit_holdouts(model, roles(), policy={"max_p90": 4})


def test_unregistered_holdout_is_reported_and_fails(tmp_path):
    """Report a held-out view that the model lacks as unregistered and failing."""
    expected = roles()
    model = write_model(tmp_path / "model")
    expected["right/eval_capture_000032.jpg"] = ViewRole("right", 32, "eval")
    row = audit_holdouts(model, expected)["directions"]["right"]["holdouts"][
        "right/eval_capture_000032.jpg"
    ]
    assert row == {
        "registered": False,
        "observations": 0,
        "p90_error_px": None,
        "passes": False,
    }


def test_model_must_match_roles_and_use_pinhole_cameras(tmp_path):
    """Reject model images without a role and cameras that are not pinhole."""
    with pytest.raises(ValueError, match="no view role"):
        audit_holdouts(write_model(tmp_path / "a", extra_image=("right", 31)), roles())
    with pytest.raises(ValueError, match="pinhole"):
        audit_holdouts(write_model(tmp_path / "b", camera_model=2), roles())


def test_gate_needs_coverage_and_the_holdout_fraction(tmp_path):
    """Hold on missing coverage or too few admitted passing held-out views."""
    view_roles = roles()
    everything = set(view_roles)
    one_bad = audit_holdouts(
        write_model(tmp_path / "a", shift={name("right", 7): 6.0}), view_roles
    )
    gate = assess_holdout_gate(
        one_bad, view_roles, everything, holdout_directions=["right", "left"]
    )
    assert gate["status"] == "passed" and gate["holds"] == []
    assert gate["by_direction"]["right"]["passing_holdouts"] == 5
    assert gate["by_direction"]["right"]["expected_holdouts"] == 6

    dropped = everything - {name("right", 12)}
    gate = assess_holdout_gate(one_bad, view_roles, dropped, holdout_directions=["right"])
    assert gate["holds"] == ["independent_directional_holdouts_incomplete:right"]

    gap = everything - {name("left", c) for c in (3, 4, 5)}
    gate = assess_holdout_gate(one_bad, view_roles, gap, holdout_directions=["right"])
    assert gate["status"] == "blocked" and gate["holds"] == ["directional_coverage_gap:left"]

    loose = assess_holdout_gate(
        one_bad,
        view_roles,
        dropped,
        holdout_directions=["right"],
        policy={"min_holdout_pass_fraction": 0.5},
    )
    assert loose["status"] == "passed"
    assert loose["policy"]["holdout_directions"] == ["right"]
    for bad in (0, 1.5, True, "5/6"):
        with pytest.raises(ValueError, match="invalid gate policy value"):
            assess_holdout_gate(
                one_bad,
                view_roles,
                everything,
                holdout_directions=["right"],
                policy={"min_holdout_pass_fraction": bad},
            )
    with pytest.raises(ValueError, match="holdout direction"):
        assess_holdout_gate(one_bad, view_roles, everything, holdout_directions=["up"])


def test_cli_writes_the_report_and_exits_on_a_hold(tmp_path):
    """Write the report in each case and return 1 only when the gate holds."""
    model = write_model(
        tmp_path / "model", shift={name("right", 7): 6.0, name("right", 12): 6.0}
    )
    report = tmp_path / "report.json"
    args = [str(model), "--output", str(report), "--holdout-direction", "right"]
    assert main(args) == 1
    result = json.loads(report.read_text())
    assert result["gate"]["holds"] == ["independent_directional_holdouts_incomplete:right"]
    assert result["audit"]["directions"]["right"]["passing_holdouts"] == 4

    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"min_holdout_pass_fraction": 0.6}))
    assert main([*args, "--policy", str(policy)]) == 0
    assert json.loads(report.read_text())["gate"]["status"] == "passed"
