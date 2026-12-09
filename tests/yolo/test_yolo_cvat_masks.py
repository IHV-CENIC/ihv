"""Protect accepted CVAT mask conversion, overlap and ignored pixels."""

import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image
import pytest

from yolo.scripts.cvat_image_export import (
    TrialFormat,
    convert_trial_export,
    decode_mask,
    load_label_profile,
)
from yolo.scripts.cvat_semantic_export_to_yolo import convert_export, main, semantic_map
from yolo.yolo26_shim.cvat import SEMANTIC_LABELS

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_smaller_cvat_mask_wins_overlap_and_unknown_pixels_stay_ignored():
    """Prefer the smaller accepted mask and preserve ignored pixels."""
    image = ET.fromstring("""<image width="3" height="2">
      <mask label="canopy" left="0" top="0" width="2" height="2" rle="0, 4" />
      <mask label="pipe" left="0" top="0" width="1" height="1" rle="0, 1" />
    </image>""")
    classes, stats = semantic_map(image, SEMANTIC_LABELS)
    assert classes.tolist() == [[7, 0, 255], [0, 0, 255]]
    assert stats == {"regions": 2, "overlap_pixels": 1, "ignored_pixels": 2}


def test_cvat_mask_decoder_rejects_invalid_extent():
    """Reject a mask extent outside its declared image bounds."""
    mask = ET.fromstring('<mask left="1" top="0" width="2" height="1" rle="0, 2" />')
    with pytest.raises(ValueError, match="bounds"):
        decode_mask(mask, (2, 2))


def _write_export(path: Path, labels: tuple[str, ...], mask_label: str) -> None:
    """Write a one-image CVAT 1.1 export with one full-image mask."""
    image = io.BytesIO()
    Image.new("RGB", (2, 1)).save(image, format="PNG")
    label_xml = "".join(f"<label><name>{name}</name></label>" for name in labels)
    annotations = (
        "<annotations><meta><task><id>41</id><size>1</size>"
        f"<labels>{label_xml}</labels></task></meta>"
        '<image id="0" name="frame.png" width="2" height="1">'
        f'<mask label="{mask_label}" left="0" top="0" width="2" height="1" rle="0, 2" />'
        "</image></annotations>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("annotations.xml", annotations)
        archive.writestr("images/frame.png", image.getvalue())


def test_export_uses_the_selected_label_profile(tmp_path: Path) -> None:
    """Convert a four-class seed export when its versioned profile is selected."""
    profile = REPO_ROOT / "yolo/config/vineyard-semantic.cvat-labels.json"
    labels = load_label_profile(profile)
    assert labels == ("canopy", "ground_soil", "sky_road", "trellis_row")
    export = tmp_path / "task41.zip"
    _write_export(export, labels, "sky_road")
    summary = convert_export(export, tmp_path / "dataset", "train", labels)
    assert summary["counts"] == {
        "regions": 1,
        "overlap_pixels": 0,
        "ignored_pixels": 0,
        "images": 1,
    }
    with Image.open(tmp_path / "dataset/masks/train/task41-frame000000.png") as mask:
        assert np.asarray(mask).tolist() == [[2, 2]]


def test_export_rejects_labels_outside_the_selected_profile(tmp_path: Path) -> None:
    """Reject an export whose task labels differ from the selected profile."""
    export = tmp_path / "task41.zip"
    _write_export(export, ("canopy", "sky"), "sky")
    with pytest.raises(ValueError, match="do not match the selected label profile"):
        convert_export(export, tmp_path / "dataset", "train", ("canopy", "ground_soil"))


def test_label_profile_rejects_duplicate_names(tmp_path: Path) -> None:
    """Reject a profile that would give one name two class IDs."""
    profile = tmp_path / "labels.json"
    profile.write_text(json.dumps([{"name": "canopy"}, {"name": "canopy"}]))
    with pytest.raises(ValueError, match="unique"):
        load_label_profile(profile)


def test_semantic_export_rejects_a_profile_too_large_for_8_bit_masks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject 255 or more labels before the dataset directory is made."""
    profile = tmp_path / "labels.json"
    profile.write_text(json.dumps([{"name": f"class{index}"} for index in range(255)]))
    dataset = tmp_path / "dataset"
    monkeypatch.setattr(
        "sys.argv",
        [
            "cvat_semantic_export_to_yolo",
            "--train-export",
            str(tmp_path / "train.zip"),
            "--val-export",
            str(tmp_path / "val.zip"),
            "--dataset",
            str(dataset),
            "--labels",
            str(profile),
        ],
    )
    with pytest.raises(ValueError, match=r"labels\.json has too many labels for 8-bit masks"):
        main()
    assert not dataset.exists()


def test_a_failed_semantic_export_leaves_no_partial_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep no files when the second export fails after the first one converts."""
    labels = ("canopy", "pipe")
    train, val = tmp_path / "train.zip", tmp_path / "val.zip"
    _write_export(train, labels, "canopy")
    _write_export(val, labels, "trunk")
    profile = tmp_path / "labels.json"
    profile.write_text(json.dumps([{"name": name} for name in labels]))
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    monkeypatch.setattr(
        "sys.argv",
        [
            "cvat_semantic_export_to_yolo",
            "--train-export",
            str(train),
            "--val-export",
            str(val),
            "--dataset",
            str(dataset),
            "--labels",
            str(profile),
        ],
    )
    with pytest.raises(ValueError, match="unsupported CVAT semantic shape"):
        main()
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "dataset",
        "labels.json",
        "train.zip",
        "val.zip",
    ]
    assert not any(dataset.iterdir())


def test_maintained_profile_matches_the_semantic_detector_labels() -> None:
    """Keep the default export profile equal to the detector's semantic labels."""
    profile = REPO_ROOT / "yolo/config/vineyard-semantic-v2.cvat-labels.json"
    assert load_label_profile(profile) == SEMANTIC_LABELS


def test_trial_export_writes_nothing_for_an_image_whose_target_fails(tmp_path: Path) -> None:
    """Encode each target before the shared driver writes that image or its target."""
    labels = ("canopy", "pipe")
    export = tmp_path / "task.zip"
    _write_export(export, labels, "canopy")

    def refuse(image: ET.Element, labels: tuple[str, ...]) -> tuple[bytes, dict[str, int]]:
        raise ValueError("target refused")

    trial = TrialFormat(
        kind="probe", target_dir="targets", target_suffix=".bin", encode=refuse
    )
    with pytest.raises(ValueError, match="target refused"):
        convert_trial_export(export, tmp_path / "dataset", "train", labels, trial)
    assert not (tmp_path / "dataset").exists()
