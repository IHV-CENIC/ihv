"""Run the retained CASPAR solver options on a nondegenerate synthetic model."""

from hashlib import file_digest
import json
from math import isfinite, sqrt
import os
from pathlib import Path
import random
import resource
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ingestion.workflows.splat_geometry import rotation


SOLVER_SHA256 = "4917eae794f0d16d828801fa0101cb6f501c711de6386e42a6fd1f0da2d654b5"
IMAGE_COUNT = 6
POINT_COUNT = 2500
FOCAL_LENGTH = 720
PRINCIPAL_X = 640
PRINCIPAL_Y = 480
CAMERA_ROW = f"1 PINHOLE 1280 960 {FOCAL_LENGTH} {FOCAL_LENGTH} {PRINCIPAL_X} {PRINCIPAL_Y}"
MODEL_FILES = ("cameras.bin", "images.bin", "points3D.bin", "rigs.bin", "frames.bin")


def invoke(*args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, timeout=90, **kwargs)


def rows(path):
    return [line.split() for line in path.read_text().splitlines() if not line.startswith("#")]


def write_model(path):
    rng = random.Random(4)
    truth = [
        (rng.uniform(-2, 2), rng.uniform(-1.5, 1.5), rng.uniform(5, 11))
        for _ in range(POINT_COUNT)
    ]
    (path / "cameras.txt").write_text(CAMERA_ROW + "\n")
    observations = []
    tracks = []
    for image in range(IMAGE_COUNT):
        tx = (image - IMAGE_COUNT // 2) * 0.42
        ty = (image % 3 - 1) * 0.21
        observations.append(f"{image + 1} 1 0 0 0 {tx} {ty} 0 1 image-{image}.jpg")
        observations.append(
            " ".join(
                f"{FOCAL_LENGTH * (x + tx) / z + PRINCIPAL_X:.10f} "
                f"{FOCAL_LENGTH * (y + ty) / z + PRINCIPAL_Y:.10f} {index}"
                for index, (x, y, z) in enumerate(truth, 1)
            )
        )
    for index, (x, y, z) in enumerate(truth, 1):
        members = " ".join(f"{image} {index - 1}" for image in range(1, IMAGE_COUNT + 1))
        tracks.append(
            f"{index} {x + rng.uniform(-0.025, 0.025):.10f} "
            f"{y + rng.uniform(-0.025, 0.025):.10f} {z + rng.uniform(-0.04, 0.04):.10f} "
            f"128 128 128 0.1 {members}"
        )
    (path / "images.txt").write_text("\n".join(observations) + "\n")
    (path / "points3D.txt").write_text("\n".join(tracks) + "\n")


def reprojection(path):
    camera = [row for row in rows(path / "cameras.txt") if row]
    assert len(camera) == 1
    assert camera[0][:4] == CAMERA_ROW.split()[:4]
    fx, fy, cx, cy = map(float, camera[0][4:8])
    assert (fx, fy, cx, cy) == (FOCAL_LENGTH, FOCAL_LENGTH, PRINCIPAL_X, PRINCIPAL_Y)
    points = {
        int(row[0]): tuple(map(float, row[1:4])) for row in rows(path / "points3D.txt") if row
    }
    image_rows = rows(path / "images.txt")
    assert len(image_rows) == 2 * IMAGE_COUNT and len(points) == POINT_COUNT
    error_squared = 0
    observation_count = 0
    for header, features in zip(image_rows[::2], image_rows[1::2], strict=True):
        matrix = rotation(tuple(map(float, header[1:5])))
        axes = (matrix[:3], matrix[3:6], matrix[6:])
        offset = tuple(map(float, header[5:8]))
        for u, v, key in zip(features[::3], features[1::3], features[2::3], strict=True):
            point = points[int(key)]
            x, y, z = tuple(
                sum(a * b for a, b in zip(axis, point, strict=True)) + translation
                for axis, translation in zip(axes, offset, strict=True)
            )
            assert z > 0
            residual_x = fx * x / z + cx - float(u)
            residual_y = fy * y / z + cy - float(v)
            error_squared += residual_x**2 + residual_y**2
            observation_count += 1
    assert observation_count == IMAGE_COUNT * POINT_COUNT
    return sqrt(error_squared / observation_count)


def convert(source, destination, output_type):
    result = invoke(
        "colmap",
        "model_converter",
        "--input_path",
        str(source),
        "--output_path",
        str(destination),
        "--output_type",
        output_type,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def run_fixture():
    binary = Path(shutil.which("colmap")).resolve(strict=True)
    with binary.open("rb") as stream:
        binary_hash = file_digest(stream, "sha256").hexdigest()
    assert binary_hash == SOLVER_SHA256, binary_hash
    gpu = (
        invoke("nvidia-smi", "--query-gpu=uuid,name", "--format=csv,noheader", check=True)
        .stdout.strip()
        .splitlines()
    )
    assert len(gpu) == 1, gpu
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with TemporaryDirectory(prefix="caspar-native-", dir="/scratch") as workspace:
        source, model, result, output_text, no_gpu = (
            Path(workspace) / name
            for name in ("source", "model", "result", "output-text", "no-gpu")
        )
        for path in (source, model, result, output_text, no_gpu):
            path.mkdir()
        write_model(source)
        before = reprojection(source)
        convert(source, model, "BIN")
        solver_flags = (
            "colmap",
            "bundle_adjuster",
            "--input_path",
            str(model),
            "--BundleAdjustment.backend",
            "CASPAR",
            "--BundleAdjustment.refine_focal_length",
            "0",
            "--BundleAdjustment.refine_principal_point",
            "0",
            "--BundleAdjustment.refine_extra_params",
            "0",
            "--BundleAdjustment.refine_sensor_from_rig",
            "0",
            "--BundleAdjustmentCaspar.solver_iter_max",
            "25",
            "--BundleAdjustmentCaspar.gpu_index",
            "-1",
        )
        control = invoke(
            *solver_flags,
            "--output_path",
            str(no_gpu),
            env={**os.environ, "CUDA_VISIBLE_DEVICES": ""},
        )
        print(
            "CUDA disabled control:",
            control.returncode,
            control.stdout,
            control.stderr,
            flush=True,
        )
        assert control.returncode != 0, "The solver succeeded with every CUDA device hidden."
        assert not (no_gpu / "points3D.bin").exists(), "The failed control wrote a model."
        active = invoke(*solver_flags, "--output_path", str(result))
        print(
            "CUDA enabled solve:", active.returncode, active.stdout, active.stderr, flush=True
        )
        assert active.returncode == 0
        assert all((result / name).stat().st_size > 0 for name in MODEL_FILES)
        convert(result, output_text, "TXT")
        after = reprojection(output_text)
        assert isfinite(after) and 0 <= after < before / 4, (before, after)
        print(
            json.dumps(
                {
                    "stage": "verified",
                    "backend": "CASPAR",
                    "solverSha256": binary_hash,
                    "device": gpu[0],
                    "modelFiles": list(MODEL_FILES),
                    "images": IMAGE_COUNT,
                    "points": POINT_COUNT,
                    "observations": IMAGE_COUNT * POINT_COUNT,
                    "rmsBeforePixels": before,
                    "rmsAfterPixels": after,
                    "cudaDisabledExit": control.returncode,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    run_fixture()
