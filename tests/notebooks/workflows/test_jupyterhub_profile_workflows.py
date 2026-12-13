"""Tracked notebook cells, local exports, and reviewed dataset contracts."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

import yaml

from tests.support.jupyterhub_profile_test_support import (
    REPO_ROOT,
)


def test_yolo_notebook_has_training_and_inference_cells() -> None:
    """Keep the tracked YOLO notebook valid and pointed at the mounted data roots."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks/workflows/yolo_training_inference_workflow.ipynb").read_text()
    )
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]

    assert notebook["nbformat"] == 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert any("NOTEBOOK_DATA_ROOT" in source for source in sources)
    assert any("CVAT_DATA_ROOT" in source for source in sources)
    assert any("model.train" in source for source in sources)
    assert any("predict_model.predict" in source for source in sources)
    assert any("torch.cuda.empty_cache" in source for source in sources)


def test_yolo_home_export_selects_absolute_paths_in_the_current_kernel(
    tmp_path: Path,
) -> None:
    """Run the documented export before selection without changing shared inputs."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks/workflows/yolo_training_inference_workflow.ipynb").read_text()
    )
    home = tmp_path / "home"
    home.mkdir()
    shared_yaml = tmp_path / "shared.yaml"
    shared_yaml.write_text("path: /read-only/shared\ntrain: train.txt\n")
    shared_before = shared_yaml.read_bytes()
    with ZipFile(home / "cvat-yolo-export.zip", "w") as archive:
        archive.writestr("data.yaml", "train: train.txt\nval: val.txt\nnames: [vine]\n")
        for split in ("train", "val"):
            archive.writestr(f"{split}.txt", f"images/{split}/vine.jpg\n")
            archive.writestr(f"images/{split}/vine.jpg", b"fixture image")
    instructions = "".join(notebook["cells"][4]["source"])
    preparation = re.findall(r"```python\n(.*?)\n```", instructions, re.DOTALL)
    assert len(preparation) == 1
    kernel: dict[str, Any] = {}
    with (
        patch.object(Path, "home", return_value=home),
        patch.dict(
            os.environ,
            {"YOLO_DATASET_YAML": str(shared_yaml), "YOLO_RUNS_ROOT": str(home / "runs")},
        ),
    ):
        exec("".join(notebook["cells"][1]["source"]), kernel)
        assert kernel["DATASET_YAML"] == shared_yaml
        exec(preparation[0], kernel)
        exec("".join(notebook["cells"][5]["source"]), kernel)
    root = home / "datasets/cvat-yolo-export"
    assert kernel["DATASET_YAML"] == root / "data.yaml"
    assert yaml.safe_load((root / "data.yaml").read_text())["path"] == str(root)
    for split in ("train", "val"):
        listed = Path((root / f"{split}.txt").read_text().strip())
        assert listed.is_absolute() and listed == root / f"images/{split}/vine.jpg"
        assert listed.read_bytes() == b"fixture image"
    assert shared_yaml.read_bytes() == shared_before


def test_yolo_reference_notebooks_are_cluster_local_and_dry_run_safe() -> None:
    """Keep the added YOLO reference notebooks runnable without a required dataset."""
    notebook_paths = [
        REPO_ROOT / "notebooks/workflows/yolov8_custom_object_detection_workflow.ipynb",
        REPO_ROOT / "notebooks/workflows/ultralytics_yolov8_quickstart_workflow.ipynb",
    ]
    for notebook_path in notebook_paths:
        notebook = json.loads(notebook_path.read_text())
        sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]

        assert notebook["nbformat"] == 4
        assert notebook["metadata"]["kernelspec"]["name"] == "python3"
        assert any("from ultralytics import YOLO" in source for source in sources)
        assert any("YOLO_RUNS_ROOT" in source for source in sources)
        assert any(
            "DRY_RUN" in source or "YOLO_RUN_QUICKSTART_PREDICT" in source
            for source in sources
        )


def test_yolo26_vineyard_semantic_notebook_has_a_review_gated_workflow() -> None:
    """Keep semantic pre-annotation separate from later instance-label truth."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks/workflows/yolo26_vineyard_semantic_workflow.ipynb").read_text()
    )
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]
    combined = "\n".join(sources)

    assert notebook["nbformat"] == 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert "yolo26m-sem.pt" in combined
    assert "YOLO_RUN_SEMANTIC_TRAIN" in combined
    assert "YOLO_RUN_SEMANTIC_PREDICT" in combined
    assert "validate_review_manifest" in combined
    assert "block/date" in combined
    assert "not an instance label generator" in combined
    expected_labels = ("canopy", "ground_soil", "sky_road", "trellis_row")
    assert all(label in combined for label in expected_labels)


def test_vineyard_semantic_dataset_contract_rejects_block_date_leakage(tmp_path: Path) -> None:
    """Validate the checked-in semantic template before spending GPU time on training."""
    validator = REPO_ROOT / "notebooks/generators/vineyard_semantic_dataset.py"
    dataset_yaml = REPO_ROOT / "vision/config/vineyard-semantic.dataset.yaml"
    manifest = REPO_ROOT / "vision/config/vineyard-semantic.sample-manifest.example.jsonl"

    valid = subprocess.run(
        [
            sys.executable,
            str(validator),
            str(dataset_yaml),
            str(manifest),
            "--skip-file-check",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert valid.returncode == 0, valid.stderr
    assert "2 samples in 2 block/date groups across train, val" in valid.stdout

    leaking_records = manifest.read_text().splitlines()
    leaking = json.loads(leaking_records[1])
    leaking["block_id"] = "block-a"
    leaking["capture_date"] = "2026-06-15"
    leaking_path = tmp_path / "leaking-review-manifest.jsonl"
    leaking_path.write_text(leaking_records[0] + "\n" + json.dumps(leaking) + "\n")
    leaked = subprocess.run(
        [
            sys.executable,
            str(validator),
            str(dataset_yaml),
            str(leaking_path),
            "--skip-file-check",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert leaked.returncode != 0
    assert "leaks across" in leaked.stderr


def test_sam3_notebook_has_training_and_inference_cells() -> None:
    """Keep the tracked SAM3 notebook valid and pointed at the mounted data roots."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks/workflows/sam3_training_inference_workflow.ipynb").read_text()
    )
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]

    assert notebook["nbformat"] == 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert any("SAM3_MODEL_DIR" in source for source in sources)
    assert any("HF_TOKEN_FILE" in source for source in sources)
    assert any("AutoModel" in source for source in sources)
    assert any("post_process_masks" in source for source in sources)
    assert any("train_loader" in source for source in sources)


def test_nerfstudio_notebook_drives_the_checked_in_standalone_job() -> None:
    """Keep the Nerfstudio notebook sections in order and its code cells valid Python."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks/workflows/nerfstudio_standalone_workflow.ipynb").read_text()
    )
    cells = notebook["cells"]
    sources = ["".join(cell["source"]) for cell in cells]
    headings = [
        source.splitlines()[0]
        for cell, source in zip(cells, sources, strict=True)
        if cell["cell_type"] == "markdown"
    ]
    cell_ids = [cell["id"] for cell in cells]

    assert (notebook["nbformat"], notebook["nbformat_minor"]) == (4, 5)
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert headings == [
        "# IHV Nerfstudio Standalone Workflow in JupyterHub",
        "## Environment setup",
        "## Locate the IHV repository",
        "## Configure run parameters",
        "## Load S3 credentials",
        "## Browse the S3 input prefix",
        "## Submit the Nerfstudio standalone job",
        "## Parse the submitted job name",
        "## Monitor job status",
        "## Inspect the output in S3",
        "## Download a sample output",
    ]
    assert len(cell_ids) == len(set(cell_ids)) == len(cells)
    assert any("submit_nerfstudio_job.sh" in source for source in sources)
    assert any("_get_job_status" in source for source in sources)
    assert "_download_key" in sources[-1]
    for cell, source in zip(cells, sources, strict=True):
        if cell["cell_type"] == "code":
            python = "\n".join(
                line for line in source.splitlines() if not line.lstrip().startswith("%")
            )
            compile(python, f"cell {cell['id']}", "exec")
