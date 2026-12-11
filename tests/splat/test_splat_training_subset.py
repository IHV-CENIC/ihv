"""Exercise native model scoping, independent-view support and image loss masks."""

import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image
import pytest

from ingestion.workflows.splat_geometry import audit
from ingestion.workflows.splat_training_subset import (
    InsufficientImageSupport,
    prepare_training_subset,
)


def make_model(root, *, repeated_capture=False):
    root.mkdir()
    names = {i: f"drone/{'eval' if i == 4 else 'train'}_{i}.jpg" for i in range(1, 5)}
    centers = {1: 0, 2: 2, 3: 4, 4: 1}
    # Four well-supported points span an image polygon. Other points reproduce the gaps.
    points = {
        1: ((0, 0, 10), [1, 2, 3, 4]),
        2: ((100, 0, 10), [1, 2, 3, 4]),
        3: ((0.2, 0, 10), [1, 1, 2, 3, 4]),
        4: ((0.5, 0, 1000), [1, 2, 3, 4]),
        5: ((1, 0, 10), [1, 2, 4]),
        6: ((-1, -1, 10), [1, 2, 3, 4]),
        7: ((1, -1, 10), [1, 2, 3, 4]),
        8: ((0, 1, 10), [1, 2, 3, 4]),
    }
    if repeated_capture:
        names[5] = "side/train_1.jpg"
        centers[5] = centers[1]
        for ident in (1, 5, 6, 7, 8):
            points[ident][1].append(5)
    obs = {i: [] for i in names}
    records = []
    for ident, (xyz, views) in points.items():
        track = []
        for view in views:
            index = len(obs[view])
            x, y, z = xyz
            obs[view].append((120 + 100 * (x - centers[view]) / z, 100 + 100 * y / z, ident))
            track.append((view, index))
        records.append(
            struct.pack("<QdddBBBdQ", ident, *xyz, 70, 80, 90, 0, len(track))
            + b"".join(struct.pack("<II", *r) for r in track)
        )
    (root / "points3D.bin").write_bytes(struct.pack("<Q", len(points)) + b"".join(records))
    (root / "cameras.bin").write_bytes(
        struct.pack("<QiiQQdddd", 1, 1, 1, 240, 200, 100, 100, 120, 100)
    )
    images = []
    for ident, name in names.items():
        images.append(
            struct.pack("<IdddddddI", ident, 1, 0, 0, 0, -centers[ident], 0, 0, 1)
            + name.encode()
            + b"\0"
            + struct.pack("<Q", len(obs[ident]))
            + b"".join(struct.pack("<ddQ", *v) for v in obs[ident])
        )
    (root / "images.bin").write_bytes(struct.pack("<Q", len(images)) + b"".join(images))
    return {name: "eval" if i == 4 else "train" for i, name in names.items()}


def test_native_subset_excludes_wrong_scope_and_underconstrained_seeds(tmp_path):
    """Drop out-of-context and weak points, keep the source, and write a mask per image."""
    source = tmp_path / "source"
    splits = make_model(source)
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    target = tmp_path / "qualified"
    report = prepare_training_subset(
        source,
        target,
        image_splits=splits,
        source_to_world=np.eye(4).tolist(),
        context_bounds=[-2, -2, 2, 2],
        minimum_training_views=3,
        minimum_triangulation_degrees=2,
        minimum_image_points=3,
        mask_margin=2,
    )
    assert report["input_points"] == 8
    assert report["retained_points"] == 4
    assert report["rejected_points"] == {
        "outside_context": 1,
        "duplicate_image_observations": 1,
        "insufficient_training_views": 1,
        "insufficient_triangulation_angle": 1,
    }
    assert report["height_filter"] is False
    assert report["minimum_retained_training_views"] == 3
    assert report["minimum_retained_triangulation_degrees"] > 10
    assert {p.name: p.read_bytes() for p in source.iterdir()} == before
    result = audit(target)
    assert result["points"] == 4 and result["registered_images"] == 4
    assert result["negative_depth_observations"] == 0
    assert result["radial_pixel_rms"] < 1e-10
    for name, mask in report["masks"].items():
        image = np.asarray(Image.open(target / mask["file"]))
        assert image.shape == (200, 240)
        assert set(np.unique(image)) == {0, 255}
        assert (
            image[
                100, 120 - 10 * {1: 0, 2: 2, 3: 4, 4: 1}[int(Path(name).stem.split("_")[-1])]
            ]
            == 255
        )
        assert image[0, 0] == 0
        assert mask["source_feature_points"] == 4


def test_no_partial_publication_when_a_view_has_no_usable_support(tmp_path):
    """Publish no subset when any view keeps too few supported points, and name each view."""
    source = tmp_path / "source"
    splits = make_model(source)
    target = tmp_path / "qualified"
    with pytest.raises(InsufficientImageSupport, match="image support") as exc:
        prepare_training_subset(
            source,
            target,
            image_splits=splits,
            source_to_world=np.eye(4).tolist(),
            context_bounds=[-2, -2, 2, 2],
            minimum_training_views=3,
            minimum_triangulation_degrees=2,
            minimum_image_points=10,
        )
    assert exc.value.insufficient_views == dict.fromkeys(splits, 4)
    assert not target.exists()


def test_native_subset_requires_three_physical_training_captures(tmp_path):
    """Count support by physical capture and reject a capture shared across splits."""
    source = tmp_path / "source"
    splits = make_model(source, repeated_capture=True)
    captures = {name: Path(name).stem.rsplit("_", 1)[1] for name in splits}
    args = dict(
        image_splits=splits,
        source_to_world=np.eye(4).tolist(),
        context_bounds=[-2, -2, 2, 2],
        minimum_image_points=3,
    )
    views_only = prepare_training_subset(source, tmp_path / "views-only", **args)
    assert views_only["retained_points"] == 5

    grouped = prepare_training_subset(
        source, tmp_path / "grouped", image_capture_ids=captures, **args
    )
    assert grouped["retained_points"] == 4
    assert grouped["minimum_retained_training_captures"] == 3
    assert grouped["rejected_points"]["insufficient_training_captures"] == 1

    captures["drone/eval_4.jpg"] = captures["side/train_1.jpg"]
    with pytest.raises(ValueError, match="split"):
        prepare_training_subset(
            source, tmp_path / "leaked", image_capture_ids=captures, **args
        )
    assert not (tmp_path / "leaked").exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"minimum_training_views": 1},
        {"minimum_triangulation_degrees": 0},
        {"context_bounds": [0, 0, 0, 1]},
        {"source_to_world": [[math.nan] * 4] * 4},
    ],
)
def test_invalid_geometry_policy_is_rejected_before_writing(tmp_path, changes):
    """Reject a weak, empty, or nonfinite geometry policy before writing any output."""
    source = tmp_path / "source"
    splits = make_model(source)
    target = tmp_path / "qualified"
    args = dict(
        image_splits=splits,
        source_to_world=np.eye(4).tolist(),
        context_bounds=[-2, -2, 2, 2],
        minimum_training_views=3,
        minimum_triangulation_degrees=2,
        minimum_image_points=3,
    )
    args.update(changes)
    with pytest.raises(ValueError):
        prepare_training_subset(source, target, **args)
    assert not target.exists()


@pytest.mark.parametrize(
    "linear",
    [
        [[-1, 0, 0], [0, 1, 0], [0, 0, 1]],
        [[2, 0, 0], [0, 1, 0], [0, 0, 1]],
        [[0, 0, 0], [0, 0, 0], [0, 0, 0]],
    ],
)
def test_context_frame_requires_positive_uniform_similarity(tmp_path, linear):
    """Reject a context frame that reflects, stretches, or collapses the model."""
    source = tmp_path / "source"
    splits = make_model(source)
    matrix = np.eye(4)
    matrix[:3, :3] = linear
    with pytest.raises(ValueError, match="similarity"):
        prepare_training_subset(
            source,
            tmp_path / "target",
            image_splits=splits,
            source_to_world=matrix.tolist(),
            context_bounds=[-2, -2, 2, 2],
            minimum_image_points=3,
        )
