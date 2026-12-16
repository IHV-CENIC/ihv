"""Exercise composition through the real pinned Gaussian tool and standard PLY files."""

from __future__ import annotations
import json
import os
import numpy as np
import pytest
from ingestion.workflows.splat_composition import compose_gaussian_tiles


def ply(path, positions, *, opacity=0.0, scales=None):
    names = [
        "x",
        "y",
        "z",
        *["f_dc_" + str(i) for i in range(3)],
        *["f_rest_" + str(i) for i in range(45)],
        "opacity",
        *["scale_" + str(i) for i in range(3)],
        *["rot_" + str(i) for i in range(4)],
    ]
    data = np.zeros(len(positions), dtype=[(k, "<f4") for k in names])
    data["rot_0"] = 1
    data["opacity"] = opacity
    for i, k in enumerate(["x", "y", "z"]):
        data[k] = np.asarray(positions)[:, i]
    if scales is not None:
        for i in range(3):
            data["scale_" + str(i)] = np.asarray(scales)[:, i]
    data["f_rest_0"] = 0.4
    data["f_rest_10"] = -0.3
    data["f_rest_23"] = 0.2
    header = (
        "ply\nformat binary_little_endian 1.0\nelement vertex "
        + str(len(data))
        + "\n"
        + "".join("property float " + k + "\n" for k in names)
        + "end_header\n"
    )
    path.write_bytes(header.encode() + data.tobytes())


def load(path):
    with path.open("rb") as f:
        names = []
        count = 0
        while (line := f.readline().decode().strip()) != "end_header":
            if line.startswith("element vertex"):
                count = int(line.split()[-1])
            if line.startswith("property float "):
                names.append(line.split()[-1])
        return np.frombuffer(f.read(), dtype=[(k, "<f4") for k in names], count=count)


def manifest(tmp_path, rows):
    p = tmp_path / "tiles.json"
    p.write_text(json.dumps({"tiles": rows}))
    return p


def test_half_open_ownership_keeps_one_copy_at_seam_and_preserves_sources(tmp_path):
    """Give each seam point to one half-open tile so it appears once, sources unchanged."""
    left = tmp_path / "left.ply"
    right = tmp_path / "right.ply"
    ply(left, [[-1, 0, 0], [0, 0, 0], [1, 0, 0]])
    ply(right, [[-1, 0, 0], [0, 0, 0], [1, 0, 0]])
    originals = [p.read_bytes() for p in [left, right]]
    tiles = [
        {
            "id": "left",
            "ply": str(left),
            "transform": np.eye(4).tolist(),
            "bounds": [-2, -1, 0, 1],
            "last_x": False,
            "last_y": True,
        },
        {
            "id": "right",
            "ply": str(right),
            "transform": np.eye(4).tolist(),
            "bounds": [0, -1, 2, 1],
            "last_x": True,
            "last_y": True,
        },
    ]
    result = compose_gaussian_tiles(manifest(tmp_path, tiles), tmp_path / "stitched.ply")
    data = load(tmp_path / "stitched.ply")
    assert len(data) == 3
    assert sorted(data["x"]) == [-1, 0, 1]
    assert np.array_equal(data["y"], [0, 0, 0])
    assert np.array_equal(data["z"], [0, 0, 0])
    assert result["gaussians"] == 3
    assert [p.read_bytes() for p in [left, right]] == originals
    assert all(np.isfinite(data[n]).all() for n in data.dtype.names)


def test_similarity_transforms_means_sizes_and_gaussian_orientation(tmp_path):
    """Apply a similarity to each Gaussian mean, log scale, and orientation quaternion."""
    source = tmp_path / "source.ply"
    ply(source, [[1, 0, 0]])
    transform = [[0, -2, 0, 10], [2, 0, 0, 20], [0, 0, 2, 30], [0, 0, 0, 1]]
    p = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": transform,
                "bounds": [0, 0, 100, 100],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    compose_gaussian_tiles(p, tmp_path / "out.ply")
    d = load(tmp_path / "out.ply")
    np.testing.assert_allclose([d[k][0] for k in ["x", "y", "z"]], [10, 22, 30], atol=1e-5)
    np.testing.assert_allclose(
        [d[k][0] for k in ["scale_0", "scale_1", "scale_2"]], np.log(2), atol=1e-5
    )
    q = np.asarray([d[k][0] for k in ["rot_0", "rot_1", "rot_2", "rot_3"]])
    assert abs(np.dot(q, [2**-0.5, 0, 0, 2**-0.5])) == pytest.approx(1, abs=1e-5)


@pytest.mark.parametrize(
    "transform", [np.diag([-1, 1, 1, 1]), np.diag([1, 2, 1, 1]), np.diag([0, 0, 0, 1])]
)
def test_invalid_similarity_never_publishes_or_modifies_source(tmp_path, transform):
    """Reject a reflected, anisotropic, or singular transform with no output, source intact."""
    source = tmp_path / "a.ply"
    ply(source, [[1, 0, 0]])
    original = source.read_bytes()
    p = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": transform.tolist(),
                "bounds": [-2, -2, 2, 2],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    with pytest.raises(ValueError):
        compose_gaussian_tiles(p, tmp_path / "out.ply")
    assert not (tmp_path / "out.ply").exists() and source.read_bytes() == original


def test_native_nonunit_quaternions_are_valid_inputs_but_zero_is_rejected(tmp_path):
    """Accept a nonunit orientation quaternion as native input but reject a zero one."""
    from ingestion.workflows.splat_ply import audit_gaussian_ply

    source = tmp_path / "native.ply"
    ply(source, [[1, 0, 0]])
    data = load(source).copy()
    data["rot_0"] = 1.4
    header = source.read_bytes().split(b"end_header\n", 1)[0] + b"end_header\n"
    source.write_bytes(header + data.tobytes())
    original = source.read_bytes()
    proof = audit_gaussian_ply(source)
    assert proof["orientation_unit_length"] is False
    assert source.read_bytes() == original
    data["rot_0"] = 0
    source.write_bytes(header + data.tobytes())
    with pytest.raises(ValueError, match="orientation"):
        audit_gaussian_ply(source)


def sh3_basis(directions):
    """Real SH basis in the source PLY convention, independent of the compositor."""
    x, y, z = directions.T
    return np.asarray(
        [
            x * 0 + 0.28209479177387814,
            -0.4886025119029199 * y,
            0.4886025119029199 * z,
            -0.4886025119029199 * x,
            1.0925484305920792 * x * y,
            -1.0925484305920792 * y * z,
            0.31539156525252005 * (2 * z * z - x * x - y * y),
            -1.0925484305920792 * x * z,
            0.5462742152960396 * (x * x - y * y),
            -0.5900435899266435 * y * (3 * x * x - y * y),
            2.890611442640554 * x * y * z,
            -0.4570457994644658 * y * (4 * z * z - x * x - y * y),
            0.3731763325901154 * z * (2 * z * z - 3 * x * x - 3 * y * y),
            -0.4570457994644658 * x * (4 * z * z - x * x - y * y),
            1.445305721320277 * z * (x * x - y * y),
            -0.5900435899266435 * x * (x * x - 3 * y * y),
        ]
    ).T


def test_transform_preserves_sh3_radiance_and_nonunit_quaternion_covariance(tmp_path):
    """Rotate SH3 radiance and covariance with the transform, even for nonunit quaternions."""
    from ingestion.workflows.splat_geometry import rotation

    source = tmp_path / "native.ply"
    ply(source, [[1, 2, 3]])
    before = load(source).copy()
    rng = np.random.default_rng(20261118)
    for i in range(45):
        before["f_rest_" + str(i)] = rng.normal()
    q = np.asarray([0.9, 0.3, -0.4, 0.2]) * 1.4
    for i in range(4):
        before["rot_" + str(i)] = q[i]
    for i in range(3):
        before["scale_" + str(i)] = np.log([0.1, 0.3, 0.7][i])
    header = source.read_bytes().split(b"end_header\n", 1)[0] + b"end_header\n"
    source.write_bytes(header + before.tobytes())
    r = np.asarray(rotation([0.8, 0.4, 0.4, 0.2])).reshape(3, 3)
    # Normalize the arbitrary rotation quaternion before constructing a similarity.
    unit = np.asarray([0.8, 0.4, 0.4, 0.2])
    unit /= np.linalg.norm(unit)
    r = np.asarray(rotation(unit)).reshape(3, 3)
    m = np.eye(4)
    m[:3, :3] = r * 2
    m[:3, 3] = [3, 4, 5]
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": m.tolist(),
                "bounds": [-100, -100, 100, 100],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    compose_gaussian_tiles(request, tmp_path / "out.ply")
    after = load(tmp_path / "out.ply")
    directions = rng.normal(size=(100, 3))
    directions /= np.linalg.norm(directions, axis=1)[:, None]
    for channel in range(3):
        old = np.asarray(
            [
                before["f_dc_" + str(channel)][0],
                *[before["f_rest_" + str(channel * 15 + k)][0] for k in range(15)],
            ]
        )
        new = np.asarray(
            [
                after["f_dc_" + str(channel)][0],
                *[after["f_rest_" + str(channel * 15 + k)][0] for k in range(15)],
            ]
        )
        np.testing.assert_allclose(
            sh3_basis(directions) @ old, sh3_basis(directions @ r.T) @ new, atol=2e-6
        )
    old_r = np.asarray(rotation(q / np.linalg.norm(q))).reshape(3, 3)
    new_q = np.asarray([after["rot_" + str(i)][0] for i in range(4)])
    new_r = np.asarray(rotation(new_q / np.linalg.norm(new_q))).reshape(3, 3)
    old_cov = (
        old_r
        @ np.diag(np.exp(2 * np.asarray([before["scale_" + str(i)][0] for i in range(3)])))
        @ old_r.T
    )
    new_cov = (
        new_r
        @ np.diag(np.exp(2 * np.asarray([after["scale_" + str(i)][0] for i in range(3)])))
        @ new_r.T
    )
    np.testing.assert_allclose(new_cov, 4 * r @ old_cov @ r.T, atol=2e-6)


@pytest.mark.parametrize("right_bounds", [[-0.5, -1, 2, 1], [0.5, -1, 2, 1]])
def test_overlap_or_gap_in_output_ownership_is_rejected(tmp_path, right_bounds):
    """Reject tile bounds that overlap or leave a gap, and publish no output."""
    source = tmp_path / "a.ply"
    ply(source, [[0, 0, 0]])
    rows = [
        {
            "id": "a",
            "ply": str(source),
            "transform": np.eye(4).tolist(),
            "bounds": [-2, -1, 0, 1],
            "last_x": False,
            "last_y": True,
        },
        {
            "id": "b",
            "ply": str(source),
            "transform": np.eye(4).tolist(),
            "bounds": right_bounds,
            "last_x": True,
            "last_y": True,
        },
    ]
    with pytest.raises(ValueError, match="ownership"):
        compose_gaussian_tiles(manifest(tmp_path, rows), tmp_path / "out.ply")
    assert not (tmp_path / "out.ply").exists()


def test_late_publication_never_overwrites_another_result(tmp_path, monkeypatch):
    """Fail rather than replace an output that another writer publishes first."""
    import ingestion.workflows.splat_composition as composition

    source = tmp_path / "a.ply"
    ply(source, [[0, 0, 0]])
    out = tmp_path / "out.ply"
    original_run = composition.subprocess.run

    def competing_run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        out.write_bytes(b"other published artifact")
        return result

    monkeypatch.setattr(composition.subprocess, "run", competing_run)
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": np.eye(4).tolist(),
                "bounds": [-1, -1, 1, 1],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    with pytest.raises(FileExistsError):
        composition.compose_gaussian_tiles(request, out)
    assert out.read_bytes() == b"other published artifact"


@pytest.mark.parametrize("suffix", ["partial", "request.json"])
def test_source_cannot_collide_with_owned_scratch_paths(tmp_path, suffix):
    """Keep a source unchanged when its name matches a compositor scratch file name."""
    out = tmp_path / "out.ply"
    source = tmp_path / f"out.ply.{os.getpid()}.{suffix}"
    ply(source, [[0, 0, 0]])
    original = source.read_bytes()
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": np.eye(4).tolist(),
                "bounds": [-1, -1, 1, 1],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    compose_gaussian_tiles(request, out)
    assert source.read_bytes() == original


def test_opacity_endpoint_conversion_is_finite_bounded_and_keeps_rows(tmp_path):
    """Keep every row and make extreme opacity logits finite with alpha within 2**-24."""
    source = tmp_path / "a.ply"
    ply(source, [[-0.5, 0, 0], [0, 0, 0], [0.5, 0, 0]])
    before = load(source).copy()
    before["opacity"] = [-100, 0, 100]
    source.write_bytes(
        source.read_bytes().split(b"end_header\n", 1)[0] + b"end_header\n" + before.tobytes()
    )
    original = source.read_bytes()
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": np.eye(4).tolist(),
                "bounds": [-1, -1, 1, 1],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    proof = compose_gaussian_tiles(request, tmp_path / "out.ply")
    after = load(tmp_path / "out.ply")
    assert len(after) == 3 and np.isfinite(after["opacity"]).all()
    assert proof["opacity_endpoint_normalization_observations"] > 0
    np.testing.assert_allclose(
        1 / (1 + np.exp(-after["opacity"].astype("f8"))),
        1 / (1 + np.exp(-before["opacity"].astype("f8"))),
        atol=2**-24,
        rtol=0,
    )
    assert source.read_bytes() == original


def test_empty_owned_tile_leaves_no_output_or_scratch_and_preserves_source(tmp_path):
    """Fail a tile with no Gaussians in its core and leave no output or scratch files."""
    import subprocess

    source = tmp_path / "a.ply"
    ply(source, [[20, 20, 0]])
    original = source.read_bytes()
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": np.eye(4).tolist(),
                "bounds": [-1, -1, 1, 1],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    with pytest.raises(subprocess.CalledProcessError) as error:
        compose_gaussian_tiles(request, tmp_path / "out.ply")
    assert "no Gaussians in its owned core" in error.value.stderr
    assert not (tmp_path / "out.ply").exists() and not list(tmp_path.glob(".splat-compose-*"))
    assert source.read_bytes() == original


def test_native_float32_similarity_roundoff_is_bounded_and_reported(tmp_path):
    """Correct float32 roundoff in a similarity and report the size of the correction."""
    source = tmp_path / "a.ply"
    ply(source, [[1, 2, 3]])
    matrix = np.eye(4)
    matrix[0, 0] = float(np.nextafter(np.float32(1), np.float32(2)))
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": matrix.tolist(),
                "bounds": [-10, -10, 10, 10],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    proof = compose_gaussian_tiles(request, tmp_path / "out.ply")
    assert 0 < proof["similarity_roundoff"][0]["maximum_relative_correction"] < 1e-6
    after = load(tmp_path / "out.ply")
    np.testing.assert_allclose([after[k][0] for k in ["x", "y", "z"]], [1, 2, 3], atol=1e-6)


def test_anisotropy_beyond_float32_roundoff_remains_a_hold(tmp_path):
    """Reject anisotropy larger than float32 roundoff as a nonuniform similarity."""
    source = tmp_path / "a.ply"
    ply(source, [[1, 2, 3]])
    matrix = np.eye(4)
    matrix[0, 0] = 1.0001
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": matrix.tolist(),
                "bounds": [-10, -10, 10, 10],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    with pytest.raises(ValueError, match="uniform similarity"):
        compose_gaussian_tiles(request, tmp_path / "out.ply")


def test_explicit_coverage_hold_allows_an_irregular_capture_without_invented_data(tmp_path):
    """Let a named coverage hold fill a gap and report it without adding Gaussians."""
    source = tmp_path / "a.ply"
    ply(source, [[-2, 0, 0], [2, 0, 0]])
    rows = [
        {
            "id": "left",
            "ply": str(source),
            "transform": np.eye(4).tolist(),
            "bounds": [-3, -1, -1, 1],
            "last_x": False,
            "last_y": True,
        },
        {
            "id": "right",
            "ply": str(source),
            "transform": np.eye(4).tolist(),
            "bounds": [1, -1, 3, 1],
            "last_x": True,
            "last_y": True,
        },
    ]
    request = manifest(tmp_path, rows)
    payload = json.loads(request.read_text())
    payload.update(
        bounds=[-3, -1, 3, 1],
        coordinate_units="metres",
        uncovered_regions=[
            {
                "id": "missing",
                "bounds": [-1, -1, 1, 1],
                "reason": "insufficient_supported_views",
            }
        ],
    )
    request.write_text(json.dumps(payload))
    proof = compose_gaussian_tiles(request, tmp_path / "out.ply")
    assert len(load(tmp_path / "out.ply")) == 2
    assert proof["coverage"]["covered_xy_area"] == 8
    assert proof["coverage"]["uncovered_xy_area"] == 4
    assert proof["coverage"]["coordinate_units"] == "metres"
    assert proof["coverage"]["uncovered_regions"] == payload["uncovered_regions"]


def test_coverage_holds_cannot_overlap_a_trained_owner(tmp_path):
    """Reject a coverage hold that overlaps a trained tile and publish no output."""
    source = tmp_path / "a.ply"
    ply(source, [[0, 0, 0]])
    request = manifest(
        tmp_path,
        [
            {
                "id": "a",
                "ply": str(source),
                "transform": np.eye(4).tolist(),
                "bounds": [-1, -1, 1, 1],
                "last_x": True,
                "last_y": True,
            }
        ],
    )
    payload = json.loads(request.read_text())
    payload["uncovered_regions"] = [
        {"id": "bad", "bounds": [-0.5, -0.5, 0.5, 0.5], "reason": "claimed_missing"}
    ]
    request.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="ownership"):
        compose_gaussian_tiles(request, tmp_path / "out.ply")
    assert not (tmp_path / "out.ply").exists()


def _capped_request(tmp_path, cap):
    """Write one doubling tile with three Gaussians and the given size cap."""
    source = tmp_path / "source.ply"
    sizes = np.log([[0.1, 0.1, 0.1], [0.05, 0.4, 0.05], [0.05, 0.05, 1.0]])
    ply(source, [[1, 0, 0], [2, 0, 0], [3, 0, 0]], scales=sizes)
    transform = np.diag([2.0, 2.0, 2.0, 1.0]).tolist()
    tile = {
        "id": "a",
        "ply": str(source),
        "transform": transform,
        "bounds": [0, -10, 100, 10],
        "last_x": True,
        "last_y": True,
    }
    request = tmp_path / "tiles.json"
    request.write_text(json.dumps({"maximum_standard_deviation": cap, "tiles": [tile]}))
    return request


def test_size_cap_drops_gaussians_wider_than_the_cap_in_world_metres(tmp_path):
    """Drop each Gaussian whose widest axis exceeds the cap after the tile similarity.

    The tile doubles its source, so standard deviations of 0.1, 0.4 and 1.0 become 0.2, 0.8
    and 2.0 metres. A cap of 1 metre keeps the first two and counts the third as oversized.
    """
    proof = compose_gaussian_tiles(_capped_request(tmp_path, 1.0), tmp_path / "out.ply")
    rows = load(tmp_path / "out.ply")
    assert sorted(rows["x"].tolist()) == [2.0, 4.0]
    assert proof["gaussians"] == 2
    assert proof["maximum_standard_deviation"] == 1.0
    assert proof["tiles"] == [{"id": "a", "source": 3, "retained": 2, "oversized": 1}]


@pytest.mark.parametrize("cap", [0, -1.0, float("nan"), "1", True])
def test_invalid_size_cap_never_publishes(tmp_path, cap):
    """Refuse a size cap that is not a positive finite number, and write no output."""
    with pytest.raises(ValueError, match="size cap"):
        compose_gaussian_tiles(_capped_request(tmp_path, cap), tmp_path / "out.ply")
    assert not (tmp_path / "out.ply").exists()
