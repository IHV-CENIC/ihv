"""Recover repeated-texture matches inside the fixed-pose epipolar band."""

import hashlib
import json
import sqlite3
from contextlib import closing

import numpy as np
import pytest

from ingestion.workflows.splat_guided_matching import (
    PAIR_BASE,
    candidate_pairs,
    fundamental,
    guided_matches,
    main,
    normalized,
)
from ingestion.workflows.splat_holdout_audit import view_roles_from_names
from tests.support.colmap_model_test_support import write_camera, write_database, write_images

FOCAL, CENTER, SIZE = 400.0, 320.0, 640
K = np.array([[FOCAL, 0, CENTER], [0, FOCAL, CENTER], [0, 0, 1.0]])
FACES = {
    "right": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=float),
    "left": np.array([[-1, 0, 0], [0, 0, -1], [0, -1, 0]], dtype=float),
}
CAPTURES = range(12)
EVAL_CAPTURES = {4, 9}


def name(face, capture):
    split = "eval" if capture in EVAL_CAPTURES else "train"
    return f"{face}/{split}_capture_{capture:06d}.jpg"


def scene(seed=5):
    """Return views and true point IDs; each descriptor sits on five nearby world points."""
    rng = np.random.default_rng(seed)
    count = 1500
    world = np.column_stack(
        [
            rng.uniform(-3, 9, count),
            rng.choice([-1, 1], count) * rng.uniform(2, 5, count),
            rng.uniform(-1.5, 1.5, count),
        ]
    )
    # Sparse positive values, like SIFT: unrelated descriptors sit well beyond the 0.7 limit.
    base = rng.random((count // 5, 128)) ** 4 * 250
    descriptor_of_point = np.empty((count, 128))
    descriptor_of_point[np.lexsort((world[:, 1] > 0, world[:, 0]))] = np.repeat(
        base, 5, axis=0
    )
    views = []
    for capture in CAPTURES:
        center = np.array([0.4 * capture, 0.0, 0.0])
        for face, r in FACES.items():
            local = (world - center) @ r.T
            with np.errstate(divide="ignore", invalid="ignore"):
                pixels = FOCAL * local[:, :2] / local[:, 2:] + CENTER
            keep = np.flatnonzero(
                (local[:, 2] > 0.5) & np.all((pixels >= 0) & (pixels < SIZE), axis=1)
            )
            noisy = descriptor_of_point[keep] + rng.normal(0, 2, (len(keep), 128))
            views.append(
                {
                    "name": name(face, capture),
                    "r": r,
                    "t": -r @ center,
                    "keypoints": pixels[keep] + rng.normal(0, 0.4, (len(keep), 2)),
                    "descriptors": np.clip(noisy, 0, 255),
                    "points": keep,
                }
            )
    return views


def write_inputs(root, views):
    """Write the model and a database that holds true matches for gap-1 training pairs."""
    model = root / "model"
    model.mkdir()
    write_camera(model, (FOCAL, FOCAL, CENTER, CENTER), size=SIZE)
    empty = np.empty((0, 2)), np.empty(0, int)
    write_images(model, [(v["name"], v["r"], v["t"], *empty) for v in views])
    ids = {v["name"]: i for i, v in enumerate(views, 1)}
    verified = {}
    for face in FACES:
        ordered = [v for v in views if v["name"].startswith(face + "/")]
        for a, b in zip(ordered, ordered[1:]):
            if "eval_" in a["name"] + b["name"]:
                continue
            _, i, j = np.intersect1d(a["points"], b["points"], return_indices=True)
            verified[(ids[a["name"]], ids[b["name"]])] = np.column_stack([i, j])
    database = root / "matched.db"
    write_database(
        database,
        [v["name"] for v in views],
        [v["keypoints"] for v in views],
        [v["descriptors"] for v in views],
        verified,
    )
    return model, database, ids


def precision(matches, first, second):
    return float(np.mean(first["points"][matches[:, 0]] == second["points"][matches[:, 1]]))


def test_band_recovers_repeated_texture_that_global_matching_loses():
    """Find most true matches in the band, few without it, and few for unrelated texture."""
    views = {v["name"]: v for v in scene()}
    first, second = views[name("right", 2)], views[name("right", 5)]
    f = fundamental((first["r"], first["t"], K), (second["r"], second["t"], K))
    args = (
        first["keypoints"],
        second["keypoints"],
        normalized(first["descriptors"]),
        normalized(second["descriptors"]),
    )
    common = len(np.intersect1d(first["points"], second["points"]))
    banded = guided_matches(f, *args, band_px=4.0, max_ratio=0.8, max_distance=0.7)
    unbanded = guided_matches(f, *args, band_px=np.inf, max_ratio=0.8, max_distance=0.7)
    assert len(banded) >= 0.5 * common
    assert precision(banded, first, second) >= 0.95
    assert len(unbanded) < 0.2 * common
    # Descriptors of unrelated texture: geometry alone must not create matches.
    unrelated = normalized(np.random.default_rng(1).random(args[3].shape) ** 4 * 250)
    control = guided_matches(
        f, *args[:3], unrelated, band_px=4.0, max_ratio=0.8, max_distance=0.7
    )
    assert len(control) < 15


def test_fundamental_matrix_holds_true_correspondences():
    """Give near-zero epipolar residuals for the true projections of shared points."""
    views = {v["name"]: v for v in scene()}
    a, b = views[name("left", 0)], views[name("left", 3)]
    f = fundamental((a["r"], a["t"], K), (b["r"], b["t"], K))
    _, i, j = np.intersect1d(a["points"], b["points"], return_indices=True)
    x1 = np.column_stack([a["keypoints"][i], np.ones(len(i))])
    x2 = np.column_stack([b["keypoints"][j], np.ones(len(j))])
    lines = x1 @ f.T
    distance = np.abs(np.sum(x2 * lines, axis=1)) / np.hypot(lines[:, 0], lines[:, 1])
    assert len(i) > 50 and np.median(distance) < 1.0


def test_candidates_skip_held_out_calibrated_and_distant_pairs():
    """Count each same-direction pair once and keep only unverified training pairs."""
    names = [name(face, c) for c in CAPTURES for face in FACES]
    roles = view_roles_from_names(names)
    ids = {image: i for i, image in enumerate(names, 1)}
    first, second = sorted((ids[name("right", 0)], ids[name("right", 1)]))
    counts, candidates = candidate_pairs(
        roles, ids, {PAIR_BASE * first + second}, directions=["right"], max_gap=3
    )
    assert list(counts) == ["right"]
    gap1 = counts["right"][1]
    assert gap1["pairs"] == len(CAPTURES) - 1
    assert gap1["held_out"] == 4 and gap1["calibrated"] == 1
    assert gap1["candidates"] == gap1["pairs"] - 5
    assert {direction for direction, *_ in candidates} == {"right"}
    assert max(gap for _, gap, *_ in candidates) == 3
    assert all(a < b for *_, a, b in candidates)
    assert not any(
        "eval_" in names[a - 1] or "eval_" in names[b - 1] for *_, a, b in candidates
    )
    with pytest.raises(ValueError, match="no model views"):
        candidate_pairs(roles, ids, set(), directions=["up"], max_gap=3)


def test_cli_writes_a_new_database_with_calibrated_guided_pairs(tmp_path):
    """Add calibrated pose-guided pairs to a new copy and leave the input untouched."""
    views = scene()
    model, database, ids = write_inputs(tmp_path, views)
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    output, report = tmp_path / "guided.db", tmp_path / "guided.json"
    args = [str(database), str(model), str(output), "--direction", "right"]
    assert main([*args, "--report", str(report)]) == 0
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
    summary = json.loads(report.read_text())
    assert summary["added_pairs"] == summary["candidates"] > 0
    assert summary["directions"]["right"]["1"]["calibrated"] == len(CAPTURES) - 1 - 4
    by_id = {ids[v["name"]]: v for v in views}
    with closing(sqlite3.connect(output)) as db:
        rows = db.execute(
            "SELECT pair_id, rows, data, config, F, qvec, tvec FROM two_view_geometries "
            "WHERE F IS NOT NULL"
        ).fetchall()
    assert len(rows) == summary["added_pairs"]
    for pair_id, count, data, config, f_bytes, qvec, tvec in rows:
        first, second = divmod(pair_id, PAIR_BASE)
        a, b = by_id[first], by_id[second]
        assert config == 2 and count >= 15
        assert a["name"].startswith("right/") and b["name"].startswith("right/")
        assert "eval_" not in a["name"] + b["name"]
        matches = np.frombuffer(data, np.uint32).reshape(count, 2)
        assert precision(matches, a, b) >= 0.95
        f = np.frombuffer(f_bytes, np.float64).reshape(3, 3)
        expected = fundamental((a["r"], a["t"], K), (b["r"], b["t"], K))
        assert np.allclose(f, expected)
        q = np.frombuffer(qvec, np.float64)
        assert np.isclose(np.linalg.norm(q), 1) and np.isclose(
            np.linalg.norm(np.frombuffer(tvec)), 1
        )

    with pytest.raises(FileExistsError):
        main(args)
    parallel = tmp_path / "parallel.db"
    assert (
        main(
            [
                str(database),
                str(model),
                str(parallel),
                "--direction",
                "right",
                "--workers",
                "2",
            ]
        )
        == 0
    )
    query = "SELECT pair_id, data FROM two_view_geometries ORDER BY pair_id"
    with closing(sqlite3.connect(output)) as a, closing(sqlite3.connect(parallel)) as b:
        assert a.execute(query).fetchall() == b.execute(query).fetchall()


def test_reads_a_closed_wal_database_from_a_read_only_folder(tmp_path):
    """Read a closed WAL input from a read-only folder and refuse an unmerged log."""
    source = tmp_path / "source"
    source.mkdir()
    model, database, _ = write_inputs(source, scene())
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    output = tmp_path / "guided.db"
    args = [str(database), str(model), str(output), "--direction", "right"]
    source.chmod(0o555)
    try:
        assert main(args) == 0
    finally:
        source.chmod(0o755)
    with closing(sqlite3.connect(f"file:{output}?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    (source / "matched.db-wal").write_bytes(b"unmerged")
    with pytest.raises(ValueError, match="write-ahead log"):
        main([*args[:2], str(tmp_path / "other.db"), *args[3:]])


def test_policy_controls_the_match_floor(tmp_path):
    """Add no pair above an unreachable match floor, and reject unknown policy keys."""
    model, database, _ = write_inputs(tmp_path, scene())
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"min_matches": 100000}))
    report = tmp_path / "report.json"
    args = [str(database), str(model), str(tmp_path / "out.db"), "--direction", "left"]
    assert main([*args, "--policy", str(policy), "--report", str(report)]) == 0
    assert json.loads(report.read_text())["added_pairs"] == 0
    policy.write_text(json.dumps({"band": 4}))
    with pytest.raises(ValueError, match="unknown guided matching policy"):
        main(
            [
                str(database),
                str(model),
                str(tmp_path / "other.db"),
                "--direction",
                "left",
                "--policy",
                str(policy),
            ]
        )
