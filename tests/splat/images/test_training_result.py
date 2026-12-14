"""Check a finished guarded Splat run, with the complete payload audit of its Gaussian PLY."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"
NAMES = [
    "x",
    "y",
    "z",
    "nx",
    "ny",
    "nz",
    *[f"f_dc_{i}" for i in range(3)],
    *[f"f_rest_{i}" for i in range(45)],
    "opacity",
    *[f"scale_{i}" for i in range(3)],
    *[f"rot_{i}" for i in range(4)],
]


def _load_module():
    """Load the image-owned result check as the guarded worker runs it."""
    path = RUNTIME / "verify_training_result.py"
    spec = importlib.util.spec_from_file_location("image_verify_training_result", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_splat(path: Path, count: int = 3) -> None:
    """Write an SH3 Gaussian PLY in the column order of the Nerfstudio export."""
    data = np.zeros(count, dtype=[(name, "<f4") for name in NAMES])
    data["rot_0"] = 1
    data["x"] = np.arange(count)
    header = (
        f"ply\nformat binary_little_endian 1.0\nelement vertex {count}\n"
        + "".join(f"property float {name}\n" for name in NAMES)
        + "end_header\n"
    )
    path.write_bytes(header.encode() + data.tobytes())


@pytest.fixture
def work(tmp_path):
    """Lay out the evaluation and export files of a run that finished 4,000 steps."""
    (tmp_path / "metrics.json").write_text(
        json.dumps({"checkpoint": "outputs/step-000003999.ckpt", "results": {"psnr": 21.5}})
    )
    (tmp_path / "renders/test").mkdir(parents=True)
    (tmp_path / "renders/test/00000.png").write_bytes(b"png")
    (tmp_path / "exports").mkdir()
    _write_splat(tmp_path / "exports/splat.ply")
    (tmp_path / "exports/point_cloud.ply").write_bytes(b"ply\nformat ascii 1.0\n")
    return tmp_path


def test_result_keeps_the_gaussian_audit_beside_each_export(work):
    """Bind the export hashes to an audited SH3 payload before the tile counts as trained."""
    result = _load_module().verify(work, 4000)

    splat = (work / "exports/splat.ply").read_bytes()
    assert result["gaussian_ply"]["gaussians"] == 3
    assert result["gaussian_ply"]["sh_degree"] == 3
    assert result["gaussian_ply"]["orientation_unit_length"] is True
    assert "path" not in result["gaussian_ply"]
    assert result["exports"]["exports/splat.ply"] == {
        "bytes": len(splat),
        "sha256": result["gaussian_ply"]["sha256"],
    }
    cloud = (work / "exports/point_cloud.ply").stat().st_size
    assert result["exports"]["exports/point_cloud.ply"]["bytes"] == cloud
    assert result["actual_checkpoint_step"] == 3999
    assert result["render_images"] == 1
    assert result["status"] == "trained_evaluated_exported_unpublished"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda w: (w / "exports/splat.ply").unlink(), "splat.ply"),
        (
            lambda w: (w / "exports/splat.ply").write_bytes(
                (w / "exports/splat.ply").read_bytes()[:-4]
            ),
            "Truncated",
        ),
        (lambda w: (w / "renders/test/00000.png").unlink(), "render"),
        (
            lambda w: (w / "metrics.json").write_text(
                json.dumps({"checkpoint": "outputs/step-000002999.ckpt"})
            ),
            "2999",
        ),
    ],
    ids=["missing-splat", "truncated-splat", "no-render", "early-checkpoint"],
)
def test_an_incomplete_run_writes_no_result(work, change, message):
    """Fail the worker, and write no result, when a required output is absent or partial."""
    change(work)
    module = _load_module()
    with pytest.raises((ValueError, FileNotFoundError), match=message):
        module.verify(work, 4000)
    assert not (work / "result.json").exists()


def test_main_writes_and_logs_the_result(work, monkeypatch, capsys):
    """Write result.json from the worker environment and log the same JSON."""
    monkeypatch.setenv("WORK_DIR", str(work))
    monkeypatch.setenv("REQUESTED_TRAINING_STEPS", "4000")
    _load_module().main()

    written = json.loads((work / "result.json").read_text())
    assert written == json.loads(capsys.readouterr().out)
    assert written["gaussian_ply"]["gaussians"] == 3


def test_worker_and_image_use_the_shared_audit():
    """Run the shared audit in the worker, and ship it in the runtime image.

    test_runtime_image.py checks that the image holds each module that the audit imports.
    """
    worker = (RUNTIME / "training-worker.sh").read_text(encoding="utf-8")
    assert "python3 -u /opt/splat/runtime/verify_training_result.py" in worker
    assert "st_size>0" not in worker
    dockerfile = (ROOT / "splat/images/splat-trainer/Dockerfile.runtime").read_text(
        encoding="utf-8"
    )
    for source in ["ingestion/workflows/splat_ply.py", "common/io/file_hashes.py"]:
        assert f"COPY {source} /opt/splat/runtime/{source}" in dockerfile
    assert "COPY splat/images/splat-trainer/runtime/ /opt/splat/runtime/" in dockerfile
