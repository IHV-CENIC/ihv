"""Exercise model discovery and legacy Torch imports used by the native video trial."""

from __future__ import annotations

from pathlib import Path
import runpy
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
TRAINER = ROOT / "splat/images/splat-trainer"


@pytest.mark.parametrize("layout", ["flat", "numbered"])
def test_model_discovery_reads_legacy_and_colmap4_counts(tmp_path, layout):
    """Select the largest readable model across resume and multi-model layouts."""
    sparse = tmp_path / "sparse"
    sparse.mkdir()
    for name in ["2", "7", "invalid"]:
        (sparse / name).mkdir()
    flat = layout == "flat"
    expected = sparse if flat else sparse / "7"
    script = f"""set -euo pipefail
source '{TRAINER / "pipeline_common.sh"}'
colmap() {{
  case "$3" in
    */invalid) echo unreadable >&2; return 1 ;;
    */2) echo 'Registered images: 5' ;;
    */7) echo 'I20261114 model.cc:446] Registered images: 81' >&2 ;;
    *) {"echo Registered images: 1337 >&2" if flat else "return 1"} ;;
  esac
}}
find_first_colmap_model_dir '{sparse}'
"""
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(expected)


@pytest.mark.parametrize(
    "status,output",
    [(1, "unreadable"), (0, "unknown analyzer output"), (0, "Registered images: 0")],
)
def test_model_discovery_rejects_unreadable_or_unrecognized_models(tmp_path, status, output):
    """An invalid analyzer result must not become an accepted zero-camera model."""
    (tmp_path / "not-a-model").mkdir()
    script = f"""source '{TRAINER / "pipeline_common.sh"}'
colmap() {{ echo '{output}' >&2; return {status}; }}
find_first_colmap_model_dir '{tmp_path}'
"""
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode != 0
    assert result.stdout == ""


@pytest.mark.parametrize("suffix", ["", "  # type: ignore[attr-defined]"])
def test_torch_extension_import_uses_public_packaging_without_pkg_resources(tmp_path, suffix):
    """The repaired import works when the removed Setuptools module is unavailable."""
    target = tmp_path / "cpp_extension.py"
    target.write_text(
        f"from pkg_resources import packaging{suffix}\n"
        'RESULT = str(packaging.version.parse("2.1.2"))\n'
    )
    patch = runpy.run_path(str(TRAINER / "patch_torch_cpp_extension.py"))[
        "patch_torch_cpp_extension"
    ]
    assert patch(target)
    assert not patch(target)
    code = (
        "import importlib.abc, runpy, sys\n"
        "class Removed(importlib.abc.MetaPathFinder):\n"
        " def find_spec(self, fullname, path=None, target=None):\n"
        "  if fullname == 'pkg_resources': raise ModuleNotFoundError(fullname)\n"
        "sys.modules.pop('pkg_resources', None)\n"
        "sys.meta_path.insert(0, Removed())\n"
        "assert runpy.run_path(sys.argv[1])['RESULT'] == '2.1.2'\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(target)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_torch_extension_patch_preserves_newer_compatible_sources(tmp_path):
    """A compatible Torch override needs no rewrite."""
    target = tmp_path / "cpp_extension.py"
    source = "import packaging.version\n"
    target.write_text(source)
    patch = runpy.run_path(str(TRAINER / "patch_torch_cpp_extension.py"))[
        "patch_torch_cpp_extension"
    ]
    assert not patch(target)
    assert target.read_text() == source


@pytest.mark.parametrize(
    "source",
    [
        "from pkg_resources import resource_filename\n",
        "from pkg_resources import packaging as legacy_packaging\n",
        "from pkg_resources import packaging\nfrom pkg_resources import resource_filename\n",
    ],
)
def test_torch_extension_patch_rejects_unknown_legacy_import(tmp_path, source):
    """Do not silently alter an unqualified dependency on the removed module."""
    target = tmp_path / "cpp_extension.py"
    target.write_text(source)
    patch = runpy.run_path(str(TRAINER / "patch_torch_cpp_extension.py"))[
        "patch_torch_cpp_extension"
    ]
    with pytest.raises(ValueError, match="unrecognized"):
        patch(target)
    assert target.read_text() == source
