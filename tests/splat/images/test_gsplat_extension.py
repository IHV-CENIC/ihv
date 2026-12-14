"""Load only the qualified prebuilt gsplat CUDA extension, never a run-time compile."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"
LIBRARY_BYTES = b"prebuilt gsplat CUDA extension"
BACKENDS = {
    "prebuilt": (
        "from pathlib import Path\n"
        "from types import SimpleNamespace\n"
        "_C = SimpleNamespace(__file__=str(Path(__file__).with_name('csrc.so')))\n"
    ),
    "jit": (
        "from torch.utils.cpp_extension import load\n"
        "_C = load(name='gsplat_cuda', sources=['ext.cpp'])\n"
    ),
    "missing": "_C = None\n",
}


@pytest.fixture
def extension(monkeypatch):
    """Load the image module as the trainer image runs it, and drop stand-in imports after."""
    before = {name for name in sys.modules if name.split(".")[0] in {"torch", "gsplat"}}
    spec = importlib.util.spec_from_file_location(
        "image_gsplat_extension", RUNTIME / "gsplat_extension.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    for name in list(sys.modules):
        if name.split(".")[0] in {"torch", "gsplat"} and name not in before:
            del sys.modules[name]


def _install(site: Path, backend: str) -> Path:
    """Write stand-in torch and gsplat packages whose JIT loader would compile."""
    for package, text in {
        "torch/__init__.py": "",
        "torch/utils/__init__.py": "",
        "torch/utils/cpp_extension.py": (
            "from types import SimpleNamespace\n"
            "def load(*args, **kwargs):\n"
            "    return SimpleNamespace(__file__='/tmp/torch_extensions/gsplat_cuda.so')\n"
        ),
        "gsplat/__init__.py": "__version__ = '1.4.0+pt21cu118'\n",
        "gsplat/cuda/__init__.py": "",
        "gsplat/cuda/_backend.py": BACKENDS[backend],
    }.items():
        path = site / package
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    library = site / "gsplat/cuda/csrc.so"
    library.write_bytes(LIBRARY_BYTES)
    return library


def test_qualified_extension_loads_and_returns_its_library(extension, tmp_path, monkeypatch):
    """Load the qualified prebuilt extension and return the path of its library."""
    library = _install(tmp_path, "prebuilt")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(
        extension, "QUALIFIED_EXTENSION_SHA256", hashlib.sha256(LIBRARY_BYTES).hexdigest()
    )
    assert extension.load_qualified_extension() == library


def test_extension_with_another_hash_is_refused(extension, tmp_path, monkeypatch):
    """Refuse an extension library whose hash is not the qualified hash."""
    _install(tmp_path, "prebuilt")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(extension, "QUALIFIED_EXTENSION_SHA256", "0" * 64)
    found = hashlib.sha256(LIBRARY_BYTES).hexdigest()
    with pytest.raises(extension.UnqualifiedExtensionError, match=found):
        extension.load_qualified_extension()


def test_backend_that_would_compile_at_run_time_is_refused(extension, tmp_path, monkeypatch):
    """Refuse a gsplat backend that would compile the extension at run time."""
    _install(tmp_path, "jit")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(extension.UnqualifiedExtensionError, match="JIT"):
        extension.load_qualified_extension()


def test_package_without_a_compiled_extension_is_refused(extension, tmp_path, monkeypatch):
    """Refuse a gsplat package that has no compiled extension."""
    _install(tmp_path, "missing")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(extension.UnqualifiedExtensionError, match="no compiled"):
        extension.load_qualified_extension()


def test_build_check_prints_the_loaded_extension(extension, tmp_path, monkeypatch, capsys):
    """Print the loaded extension's version, library, and hash from the build check."""
    library = _install(tmp_path, "prebuilt")
    monkeypatch.syspath_prepend(str(tmp_path))
    digest = hashlib.sha256(LIBRARY_BYTES).hexdigest()
    monkeypatch.setattr(extension, "QUALIFIED_EXTENSION_SHA256", digest)
    extension.main([])
    result = json.loads(capsys.readouterr().out)
    assert result == {
        "status": "qualified_extension_loaded_without_jit",
        "gsplat": "1.4.0+pt21cu118",
        "library": str(library),
        "extension_sha256": digest,
    }


def test_worker_and_build_share_one_extension_pin(extension):
    """Keep the qualified hash in the module that the worker and the image build both call."""
    assert extension.QUALIFIED_EXTENSION_SHA256 == (
        "90505a67373880ca6d265616d8643bd0b48b992bb7be42ad34cbd7aff79a84e6"
    )
    worker = (RUNTIME / "training-worker.sh").read_text(encoding="utf-8")
    assert extension.QUALIFIED_EXTENSION_SHA256 not in worker
    assert "load_qualified_extension()" in worker
    assert "check_forward_backward()" in worker


def test_runtime_base_installs_the_qualified_wheel_and_checks_it_at_build():
    """Install the pinned gsplat wheel after a hash check, then load it during the build.

    The runtime base owns the wheel, so a code-only runtime build does not unpack the base.
    """
    dockerfile = (ROOT / "splat/images/splat-trainer/Dockerfile.runtime-base").read_text(
        encoding="utf-8"
    )
    assert (
        "GSPLAT_WHEEL_URL=https://github.com/nerfstudio-project/gsplat/releases/download/"
        "v1.4.0/gsplat-1.4.0%2Bpt21cu118-cp310-cp310-linux_x86_64.whl"
    ) in dockerfile
    assert (
        "GSPLAT_WHEEL_SHA256=954e0a19ed5c84f27bd58581c24edd3c0b1b82bfd13510f9951b30f2606682d2"
    ) in dockerfile
    install = re.search(r"pip install [^\n]*--no-deps[^\n]*GSPLAT_WHEEL_NAME", dockerfile)
    check = dockerfile.find("python3 -m gsplat_extension")
    assert install and "sha256sum -c" in dockerfile[: install.start()]
    assert check > install.end()
