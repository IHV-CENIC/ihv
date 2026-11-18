"""Compare compiled projection with the independent scalar audit and reject corruption."""

import ctypes
import hashlib
from pathlib import Path
import shutil
import random
import struct
import subprocess

import pytest

from ingestion.workflows.splat_geometry import audit


@pytest.fixture(scope="module")
def projection_library(tmp_path_factory):
    """Compile the small CPU helper with the same strict arithmetic policy as the worker."""
    compiler = shutil.which("cc")
    if not compiler:
        pytest.skip("Native projection controls require a C compiler")
    library = tmp_path_factory.mktemp("projection") / "projection.so"
    source = Path(__file__).resolve().parents[2] / "ingestion/workflows/splat_projection.c"
    subprocess.run(
        [
            compiler,
            "-std=c11",
            "-O3",
            "-shared",
            "-fPIC",
            "-ffp-contract=off",
            "-fno-math-errno",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(source),
            "-lm",
            "-o",
            str(library),
        ],
        check=True,
    )
    assert ctypes.CDLL(str(library)).splat_project
    return library


def fixture(root, model=1, z=10, wrong_track=False):
    """Build one independently projected observation for each supported lens model."""
    params = {
        0: [100, 320, 240],
        1: [100, 120, 320, 240],
        2: [100, 320, 240, 0.01],
        4: [100, 120, 320, 240, 0.01, -0.001, 0.002, -0.003],
    }[model]
    (root / "cameras.bin").write_bytes(
        struct.pack("<QiiQQ" + "d" * len(params), 1, 1, model, 640, 480, *params)
    )
    x, y = 1 / z, 2 / z
    if model == 2:
        factor = 1 + 0.01 * (x * x + y * y)
        x, y = x * factor, y * factor
    elif model == 4:
        radius = x * x + y * y
        factor = 1 + 0.01 * radius - 0.001 * radius * radius
        x, y = (
            x * factor + 2 * 0.002 * x * y - 0.003 * (radius + 2 * x * x),
            y * factor + 0.002 * (radius + 2 * y * y) - 2 * 0.003 * x * y,
        )
    u, v = 100 * x + 320 + 0.125, (120 if model in (1, 4) else 100) * y + 240
    (root / "images.bin").write_bytes(
        struct.pack("<QIdddddddI", 1, 7, 1, 0, 0, 0, 0, 0, 0, 1)
        + b"fixture.jpg\0"
        + struct.pack("<QddQddQ", 2, u, v, 5, 0, 0, 2**64 - 1)
    )
    (root / "points3D.bin").write_bytes(
        struct.pack("<QQdddBBBdQII", 1, 5, 1, 2, z, 2, 3, 4, 0, 1, 7, int(wrong_track))
    )


@pytest.mark.parametrize("model", [0, 1, 2, 4])
@pytest.mark.parametrize("z", [10, -10])
def test_compiled_projection_preserves_complete_metrics(
    tmp_path, projection_library, model, z
):
    """Lens distortion and depth accounting must agree with the scalar implementation."""
    fixture(tmp_path, model, z)
    expected = audit(tmp_path)
    actual = audit(tmp_path, projection_library=projection_library)
    expected.pop("seconds")
    actual.pop("seconds")
    assert actual == expected


def test_compiled_path_keeps_track_and_truncation_rejection(tmp_path, projection_library):
    """A fast projection kernel must not bypass the independent association checks."""
    fixture(tmp_path, wrong_track=True)
    with pytest.raises(AssertionError, match="Track"):
        audit(tmp_path, projection_library=projection_library)
    fixture(tmp_path)
    image = tmp_path / "images.bin"
    image.write_bytes(image.read_bytes()[:-1])
    with pytest.raises(AssertionError):
        audit(tmp_path, projection_library=projection_library)


def test_compiled_random_residuals_preserve_summation_and_percentiles(
    tmp_path, projection_library
):
    """Thousands of nonzero residuals must retain the scalar order and summary metrics."""
    fixture(tmp_path, 4)
    rng = random.Random(20261118)
    points = []
    observations = []
    for index in range(3000):
        x, y, z = rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(5, 15)
        points.append(struct.pack("<QdddBBBdQII", index + 1, x, y, z, 2, 3, 4, 0, 1, 7, index))
        observations.append(
            struct.pack("<ddQ", rng.uniform(200, 400), rng.uniform(150, 350), index + 1)
        )
    (tmp_path / "points3D.bin").write_bytes(struct.pack("<Q", len(points)) + b"".join(points))
    (tmp_path / "images.bin").write_bytes(
        struct.pack("<QIdddddddI", 1, 7, 1, 0, 0, 0, 0.03, -0.05, 0.2, 1)
        + b"fixture.jpg\0"
        + struct.pack("<Q", len(points))
        + b"".join(observations)
    )
    scalar = audit(tmp_path)
    compiled = audit(tmp_path, projection_library=projection_library)
    scalar.pop("seconds")
    compiled.pop("seconds")
    assert compiled == scalar


def test_compiled_zero_depth_is_rejected(tmp_path, projection_library):
    """The helper must reject zero depth before division, as the scalar checker does."""
    fixture(tmp_path)
    points = tmp_path / "points3D.bin"
    data = bytearray(points.read_bytes())
    struct.pack_into("<d", data, 32, 0)
    points.write_bytes(data)
    with pytest.raises(ValueError, match="zero depth"):
        audit(tmp_path, projection_library=projection_library)


def test_qualified_digest_is_checked_before_loading(tmp_path, projection_library, monkeypatch):
    """A replacement ABI-compatible binary must not become an unqualified validator."""
    fixture(tmp_path)
    monkeypatch.setenv("SPLAT_PROJECTION_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="qualified binary"):
        audit(tmp_path, projection_library=projection_library)
    monkeypatch.setenv(
        "SPLAT_PROJECTION_SHA256", hashlib.sha256(projection_library.read_bytes()).hexdigest()
    )
    assert audit(tmp_path, projection_library=projection_library)["registered_images"] == 1
