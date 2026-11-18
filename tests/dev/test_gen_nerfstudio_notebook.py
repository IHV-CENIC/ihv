"""Regression tests for the split Nerfstudio notebook generator."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType


REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "notebooks/generators"
SPEC_PATH = NOTEBOOKS_DIR / "nerfstudio_notebook_spec.py"


def _load_module(module_name: str, module_path: Path) -> ModuleType:
    """Load one notebooks-side module with sibling imports enabled for the test."""
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"Could not create module spec for {module_path}")

    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(NOTEBOOKS_DIR))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


SPEC_MODULE = _load_module(
    "ihv_nerfstudio_notebook_spec",
    SPEC_PATH,
)

build_notebook = SPEC_MODULE.build_notebook
OUTPUT_NOTEBOOK_PATH = SPEC_MODULE.OUTPUT_NOTEBOOK_PATH


def test_build_notebook_returns_expected_structure() -> None:
    """Build the tracked notebook with the expected cell count and metadata."""
    notebook = build_notebook()

    assert notebook["nbformat"] == 4
    assert notebook["nbformat_minor"] == 5
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert len(notebook["cells"]) == 22
    assert notebook["cells"][0]["cell_type"] == "markdown"
    assert notebook["cells"][0]["source"][0] == (
        "# IHV Nerfstudio Standalone Workflow in JupyterHub\n"
    )
    assert notebook["cells"][-1]["cell_type"] == "code"
    assert "_download_key" in "".join(notebook["cells"][-1]["source"])


def test_build_notebook_is_reproducible_and_matches_tracked_artifact() -> None:
    """Keep stable cell IDs and the generated notebook synchronized byte for byte."""
    first = build_notebook()
    second = build_notebook()
    expected_text = json.dumps(first, indent=1, ensure_ascii=False) + "\n"
    cell_ids = [cell["id"] for cell in first["cells"]]

    assert first == second
    assert len(cell_ids) == len(set(cell_ids)) == 22
    assert all(len(cell_id) == 32 for cell_id in cell_ids)
    assert OUTPUT_NOTEBOOK_PATH.read_text(encoding="utf-8") == expected_text


def test_notebook_spec_composes_direct_cell_owners_without_aggregates() -> None:
    """Keep every phase direct and prevent removed aggregate owners from returning."""
    environment_owner = _load_module(
        "ihv_nerfstudio_notebook_environment_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_environment_cells.py",
    )
    input_owner = _load_module(
        "ihv_nerfstudio_notebook_input_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_input_cells.py",
    )
    submission_owner = _load_module(
        "ihv_nerfstudio_notebook_submission_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_submission_cells.py",
    )
    monitoring_owner = _load_module(
        "ihv_nerfstudio_notebook_monitoring_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_monitoring_cells.py",
    )
    output_owner = _load_module(
        "ihv_nerfstudio_notebook_output_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_output_cells.py",
    )
    source = SPEC_PATH.read_text(encoding="utf-8")

    assert environment_owner.__all__ == ["build_environment_cells"]
    assert input_owner.__all__ == ["build_input_cells"]
    assert submission_owner.__all__ == ["build_submission_cells"]
    assert monitoring_owner.__all__ == ["build_monitoring_cells"]
    assert output_owner.__all__ == ["build_output_cells"]
    assert SPEC_MODULE.__all__ == ["OUTPUT_NOTEBOOK_PATH", "build_notebook"]
    assert "nerfstudio_notebook_environment_cells import" in source
    assert "nerfstudio_notebook_input_cells import" in source
    assert "nerfstudio_notebook_submission_cells import" in source
    assert "nerfstudio_notebook_monitoring_cells import" in source
    assert "nerfstudio_notebook_output_cells import" in source
    assert "build_setup_cells" not in source
    assert "build_run_cells" not in source
    assert not (NOTEBOOKS_DIR / "nerfstudio_notebook_setup_cells.py").exists()
    assert not (NOTEBOOKS_DIR / "nerfstudio_notebook_run_cells.py").exists()
    for builder_name in (
        "build_environment_cells",
        "build_input_cells",
        "build_submission_cells",
        "build_monitoring_cells",
        "build_output_cells",
    ):
        assert builder_name not in SPEC_MODULE.__dict__


def test_execution_phase_owners_preserve_section_order_and_cell_counts() -> None:
    """Keep submission, monitoring, and output sections at their direct boundaries."""
    submission_owner = _load_module(
        "ihv_nerfstudio_submission_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_submission_cells.py",
    )
    monitoring_owner = _load_module(
        "ihv_nerfstudio_monitoring_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_monitoring_cells.py",
    )
    output_owner = _load_module(
        "ihv_nerfstudio_output_cells",
        NOTEBOOKS_DIR / "nerfstudio_notebook_output_cells.py",
    )

    submission = submission_owner.build_submission_cells()
    monitoring = monitoring_owner.build_monitoring_cells()
    output = output_owner.build_output_cells()

    assert len(submission) == 4
    assert len(monitoring) == 2
    assert len(output) == 4
    assert "Submit the Nerfstudio standalone job" in "".join(submission[0]["source"])
    assert "Monitor job status" in "".join(monitoring[0]["source"])
    assert "Inspect the output in S3" in "".join(output[0]["source"])


def test_build_notebook_includes_submit_and_monitor_cells() -> None:
    """Keep the generated notebook aligned with the checked-in submit/monitor workflow."""
    sources = ["".join(cell["source"]) for cell in build_notebook()["cells"]]

    assert any("submit_nerfstudio_job.sh" in source for source in sources)
    assert any("_get_job_status" in source for source in sources)
    assert any(
        "build the environment dict for the submit script" in source.lower()
        for source in sources
    )


def test_output_path_targets_tracked_notebook_file() -> None:
    """Keep the writer target pointed at the tracked standalone workflow notebook."""
    assert (
        OUTPUT_NOTEBOOK_PATH
        == REPO_ROOT / "notebooks/workflows/nerfstudio_standalone_workflow.ipynb"
    )
