"""Keep one owner for the vineyard label sets, equal to the CVAT and dataset profiles."""

from __future__ import annotations

import ast
from pathlib import Path

import yaml
from vision.cvat.scripts.cvat_image_export import load_label_profile
from vision.cvat.vineyard_labels import INSTANCE_LABELS, SEMANTIC_LABELS

REPO_ROOT = Path(__file__).resolve().parents[3]
VISION_CONFIG = REPO_ROOT / "vision" / "config"
CVAT_CONFIG = REPO_ROOT / "vision" / "cvat" / "config"
OWNER = "vision/cvat/vineyard_labels.py"
# TRIALS.md keeps each trial script as it ran, so this trial keeps its own copy.
KEPT_TRIAL_COPIES = {"vision/scripts/train_cvat_semantic_trial.py"}


def test_semantic_labels_match_the_cvat_profile_and_the_dataset() -> None:
    """The CVAT export, the detector, and the trained classes use one class order."""
    assert load_label_profile(CVAT_CONFIG / "vineyard-semantic-v2.cvat-labels.json") == (
        SEMANTIC_LABELS
    )
    dataset = yaml.safe_load((VISION_CONFIG / "vineyard-semantic-v2.dataset.yaml").read_text())
    assert tuple(dataset["names"][index] for index in sorted(dataset["names"])) == (
        SEMANTIC_LABELS
    )


def test_instance_labels_match_the_draft_cvat_profile() -> None:
    """The draft instance profile starts from the detector's instance labels."""
    profile = CVAT_CONFIG / "vineyard-instance-v1-draft.cvat-labels.json"
    assert load_label_profile(profile) == INSTANCE_LABELS


def test_no_other_module_copies_a_label_set() -> None:
    """The launcher and the detectors import the label sets, so a new copy cannot drift."""
    copies = set()
    for path in sorted((REPO_ROOT / "vision").rglob("*.py")):
        relative = str(path.relative_to(REPO_ROOT))
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
        for node in ast.walk(tree):
            if isinstance(node, ast.Tuple) and all(
                isinstance(item, ast.Constant) for item in node.elts
            ):
                values = tuple(item.value for item in node.elts)
                if values in (SEMANTIC_LABELS, INSTANCE_LABELS):
                    copies.add(relative)
    assert copies == {OWNER, *KEPT_TRIAL_COPIES}
