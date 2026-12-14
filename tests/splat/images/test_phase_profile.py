"""Time the checkpoint, render, metric, PNG and export phases of a Nerfstudio command."""

import importlib.util
import json
from pathlib import Path
import types

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _load_module():
    """Load the image-owned profile module as the trainer image runs it."""
    path = ROOT / "splat/images/splat-trainer/runtime/phase_profile.py"
    spec = importlib.util.spec_from_file_location("image_phase_profile", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Exporter:
    calls = []

    @staticmethod
    def write_ply(filename, count, tensors):
        _Exporter.calls.append(filename)


class _Model:
    def get_outputs_for_camera(self, camera):
        return {"rgb": camera}

    def get_image_metrics_and_images(self, outputs, batch):
        return {"psnr": 1.0}, {"img": outputs["rgb"]}


@pytest.fixture
def modules(tmp_path):
    """Stand in for torch, Nerfstudio and torchvision with the attributes that are timed."""
    synced = []
    saved = []

    def save(obj, path):
        Path(path).write_bytes(b"x" * 10)
        saved.append(Path(path).name)

    torch = types.SimpleNamespace(
        load=lambda path, map_location=None: {"path": str(path)},
        save=save,
        cuda=types.SimpleNamespace(
            is_available=lambda: True,
            is_initialized=lambda: True,
            synchronize=lambda: synced.append(1),
            current_device=lambda: 0,
            get_device_name=lambda device: "Tesla V100-SXM2-32GB",
            get_device_properties=lambda device: types.SimpleNamespace(
                total_memory=34 * 10**9
            ),
            max_memory_allocated=lambda device: 5 * 10**9,
            max_memory_reserved=lambda device: 6 * 10**9,
        ),
    )
    eval_utils = types.SimpleNamespace(
        eval_load_checkpoint=lambda config, pipeline: (torch.load("step-9.ckpt"), 9)
    )
    table = {
        "torch": torch,
        "nerfstudio.utils.eval_utils": eval_utils,
        "nerfstudio.models.splatfacto": types.SimpleNamespace(SplatfactoModel=_Model),
        "torchvision.utils": types.SimpleNamespace(save_image=lambda image, path: None),
        "nerfstudio.scripts.exporter": types.SimpleNamespace(ExportGaussianSplat=_Exporter),
    }

    def import_module(name):
        if name not in table:
            raise ImportError(name)
        return table[name]

    return table, import_module, synced, saved


def test_profile_times_each_phase_and_skips_other_tensor_files(modules, tmp_path):
    """Only checkpoint files count as checkpoint I/O, and each phase keeps its own time."""
    table, import_module, synced, saved = modules
    profile = _load_module().install(
        "nerfstudio.scripts.exporter",
        import_module=import_module,
        emit=None,
        register=lambda handler: None,
    )
    torch = table["torch"]
    torch.load(tmp_path / "train-000000.pt", map_location="cpu")
    table["nerfstudio.utils.eval_utils"].eval_load_checkpoint(None, None)
    torch.save({}, tmp_path / "step-000000010.ckpt")
    torch.save({}, tmp_path / "cache.pt")
    model = table["nerfstudio.models.splatfacto"].SplatfactoModel()
    outputs = model.get_outputs_for_camera("camera")
    model.get_image_metrics_and_images(outputs, {})
    table["torchvision.utils"].save_image("image", tmp_path / "a.png")
    table["torchvision.utils"].save_image("image", tmp_path / "b.png")
    table["nerfstudio.scripts.exporter"].ExportGaussianSplat.write_ply("out.ply", 1, {})
    _Exporter().write_ply("instance.ply", 1, {})
    record = profile.record()
    phases = record["phases"]
    assert record["command"] == "nerfstudio.scripts.exporter"
    assert {name: phases[name]["calls"] for name in phases} == {
        "checkpoint_read": 1,
        "checkpoint_restore": 1,
        "checkpoint_write": 1,
        "render": 1,
        "metrics": 1,
        "png_encode": 2,
        "ply_write": 2,
    }
    assert phases["checkpoint_write"]["bytes"] == 10
    assert all(phase["seconds"] >= 0 for phase in phases.values())
    assert len(synced) == 2
    assert saved == ["step-000000010.ckpt", "cache.pt"]
    assert _Exporter.calls[-2:] == ["out.ply", "instance.ply"]
    assert record["unavailable"] == []


def test_profile_records_the_peak_gpu_memory_of_the_command(modules):
    """Each command logs its allocator peaks, and nothing before CUDA starts."""
    table, import_module, _, _ = modules
    profile = _load_module().install(
        "nerfstudio.scripts.train",
        import_module=import_module,
        emit=None,
        register=lambda handler: None,
    )
    assert profile.record()["gpu_memory"] == {
        "device": "Tesla V100-SXM2-32GB",
        "total_bytes": 34 * 10**9,
        "peak_allocated_bytes": 5 * 10**9,
        "peak_reserved_bytes": 6 * 10**9,
    }
    table["torch"].cuda.is_initialized = lambda: False
    assert profile.record()["gpu_memory"] is None

    def lost_device(device):
        raise RuntimeError("CUDA error: device lost")

    table["torch"].cuda.is_initialized = lambda: True
    table["torch"].cuda.max_memory_allocated = lost_device
    assert profile.record()["gpu_memory"] == {"error": "CUDA error: device lost"}


def test_missing_owner_is_reported_and_the_rest_is_still_timed(modules, capsys):
    """A Nerfstudio change that removes one owner must not stop the command."""
    table, import_module, _, _ = modules
    del table["nerfstudio.scripts.exporter"]
    printed = []
    handlers = []
    profile = _load_module().install(
        "nerfstudio.scripts.exporter",
        import_module=import_module,
        emit=printed.append,
        register=handlers.append,
    )
    table["torchvision.utils"].save_image("image", "a.png")
    assert profile.record()["unavailable"] == [
        "nerfstudio.scripts.exporter.ExportGaussianSplat"
    ]
    [handler] = handlers
    handler()
    assert json.loads(printed[0])["phase_profile"]["phases"]["png_encode"]["calls"] == 1


def test_training_does_not_import_the_export_command(modules):
    """Only the running command module is imported, so training keeps its import cost."""
    _, import_module, _, _ = modules
    imported = []

    def tracking(name):
        imported.append(name)
        return import_module(name)

    profile = _load_module().install(
        "nerfstudio.scripts.train",
        import_module=tracking,
        emit=None,
        register=lambda handler: None,
    )
    assert "nerfstudio.scripts.exporter" not in imported
    assert profile.record()["unavailable"] == []


def test_entrypoint_installs_the_profile_before_the_command_starts():
    """The cached entrypoint must patch the owners before the command imports them."""
    source = (
        ROOT / "splat/images/splat-trainer/runtime/shared_cached_entrypoint.py"
    ).read_text()
    install = source.index("install_phase_profile(module)")
    start = source.index("import_module(module).entrypoint()")
    assert source.index("module = sys.argv.pop(1)") < install < start
