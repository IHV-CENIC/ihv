"""Check the explicit GDAL policy applied to a fresh native ODM entrypoint."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.support.direct_odm_job_test_support import direct_odm_entry
from ingestion.odm.direct_odm_batch_process_job import build_direct_odm_job
from tests.support.k8s_manifest_support import pod_spec_of


_NATIVE_ENTRYPOINT = "import sys\nfrom opendm import log\nresult = 'native body'\n"


def _apply_policy(tmp_path: Path, source: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Execute the rendered bootstrap against a disposable entrypoint file."""
    entrypoint = tmp_path / "run.py"
    entrypoint.write_text(source)
    job = build_direct_odm_job(direct_odm_entry(), batch_id="gdal-policy-test")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    match = re.search(r"<<'PY_ODM_GDAL_POLICY'\n(.*?)\nPY_ODM_GDAL_POLICY", script, re.S)
    assert match is not None, "The native ODM entrypoint must select its GDAL policy"
    patch = match.group(1)
    assert patch.count("Path('/code/run.py')") == 1
    patch = patch.replace("Path('/code/run.py')", f"Path({str(entrypoint)!r})")
    result = subprocess.run(
        [sys.executable, "-"], input=patch, text=True, capture_output=True, timeout=5
    )
    return result, entrypoint.read_text()


def test_rendered_policy_runs_before_native_odm_imports(tmp_path: Path) -> None:
    """Select non-raising GDAL behavior before ODM imports can use a dataset."""
    result, source = _apply_policy(tmp_path, _NATIVE_ENTRYPOINT)
    assert result.returncode == 0, result.stderr
    events: list[str] = []
    gdal = SimpleNamespace(DontUseExceptions=lambda: events.append("non-raising"))
    original_import = __import__

    def import_module(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "osgeo":
            return SimpleNamespace(gdal=gdal)
        if name == "opendm":
            assert events == ["non-raising"]
            events.append("native import")
            return SimpleNamespace(log=object())
        return original_import(name, *args, **kwargs)

    namespace: dict[str, Any] = {"__builtins__": {"__import__": import_module}}
    exec(compile(source, str(tmp_path / "run.py"), "exec"), namespace)
    assert events == ["non-raising", "native import"]
    assert namespace["result"] == "native body"


def test_rendered_policy_is_idempotent(tmp_path: Path) -> None:
    """A repeated bootstrap preserves the complete patched entrypoint bytes."""
    first, patched = _apply_policy(tmp_path, _NATIVE_ENTRYPOINT)
    assert first.returncode == 0, first.stderr
    second, repeated = _apply_policy(tmp_path, patched)
    assert second.returncode == 0, second.stderr
    assert repeated == patched


@pytest.mark.parametrize("extra", ["gdal.UseExceptions()\n", "from opendm import log\n"])
def test_patched_entrypoint_drift_fails_without_rewrite(tmp_path: Path, extra: str) -> None:
    """An existing policy does not hide conflicting or duplicated entrypoint state."""
    first, patched = _apply_policy(tmp_path, _NATIVE_ENTRYPOINT)
    assert first.returncode == 0, first.stderr
    drifted = patched + extra
    result, after = _apply_policy(tmp_path, drifted)
    assert result.returncode != 0
    assert "expected ODM GDAL policy anchor not found" in result.stderr
    assert after == drifted


@pytest.mark.parametrize(
    "source",
    [
        "import sys\nresult = 'unrecognized entrypoint'\n",
        _NATIVE_ENTRYPOINT + "from opendm import log\n",
        "from osgeo import gdal\ngdal.UseExceptions()\n" + _NATIVE_ENTRYPOINT,
    ],
)
def test_unexpected_entrypoint_fails_without_rewrite(tmp_path: Path, source: str) -> None:
    """Refuse missing, duplicate or conflicting bootstrap state before processing."""
    result, after = _apply_policy(tmp_path, source)
    assert result.returncode != 0
    assert "expected ODM GDAL policy anchor not found" in result.stderr
    assert after == source
