"""Protect CVAT instance-mask conversion to YOLO segmentation polygons."""

import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image
import pytest
import yaml

from yolo.scripts.cvat_image_export import load_label_profile
from yolo.scripts.cvat_instance_export_to_yolo import convert_export, instance_polygons, main
from yolo.yolo26_shim.cvat import INSTANCE_LABELS

REPO_ROOT = Path(__file__).resolve().parents[2]
LABELS = ("trunk", "grape_cluster")


def _polygon(line: str) -> tuple[int, list[tuple[float, float]]]:
    """Split one YOLO segmentation line into its class ID and points."""
    class_id, *values = line.split()
    numbers = [float(value) for value in values]
    return int(class_id), list(zip(numbers[0::2], numbers[1::2]))


def test_each_cvat_mask_becomes_one_polygon_with_its_profile_class() -> None:
    """Write one line per mask, with the profile class ID and the mask outline."""
    image = ET.fromstring("""<image name="frame.png" width="10" height="4">
      <mask label="grape_cluster" left="1" top="1" width="2" height="2" rle="0, 4" />
      <mask label="trunk" left="6" top="0" width="3" height="4" rle="0, 12" />
    </image>""")
    lines, stats = instance_polygons(image, LABELS)
    assert stats == {"instances": 2, "filled_holes": 0}
    cluster_class, cluster = _polygon(lines[0])
    trunk_class, trunk = _polygon(lines[1])
    assert (cluster_class, trunk_class) == (1, 0)
    assert {point for point in cluster} == {(0.1, 0.25), (0.2, 0.25), (0.2, 0.5), (0.1, 0.5)}
    assert min(x for x, _ in trunk) == 0.6 and max(x for x, _ in trunk) == 0.8
    assert min(y for _, y in trunk) == 0.0 and max(y for _, y in trunk) == 0.75


def test_a_mask_with_separate_parts_fails_and_names_the_image() -> None:
    """Reject a mask that one polygon cannot hold, so a reviewer splits or fixes it."""
    image = ET.fromstring("""<image name="frame.png" width="5" height="1">
      <mask label="trunk" left="0" top="0" width="5" height="1" rle="0, 1, 3, 1" />
    </image>""")
    with pytest.raises(ValueError, match=r"frame\.png.*2 separate parts"):
        instance_polygons(image, LABELS)


def test_a_mask_with_no_pixels_fails_and_names_the_image() -> None:
    """Reject an empty mask with a clear error, not a contour lookup failure."""
    image = ET.fromstring("""<image name="frame.png" width="2" height="2">
      <mask label="trunk" left="0" top="0" width="2" height="2" rle="4" />
    </image>""")
    with pytest.raises(ValueError, match=r"frame\.png has no pixels"):
        instance_polygons(image, LABELS)


def test_a_shape_outside_the_profile_fails() -> None:
    """Reject polygons and unknown labels, because the profile holds masks only."""
    for shape in (
        '<polygon label="trunk" points="0,0;1,0;1,1" />',
        '<mask label="vine" left="0" top="0" width="1" height="1" rle="0, 1" />',
    ):
        image = ET.fromstring(f'<image name="frame.png" width="2" height="2">{shape}</image>')
        with pytest.raises(ValueError, match=r"unsupported CVAT instance shape in frame\.png"):
            instance_polygons(image, LABELS)


def test_a_mask_one_pixel_wide_is_too_small_for_a_polygon() -> None:
    """Fail on a line-shaped mask, because its outline has fewer than three points."""
    image = ET.fromstring("""<image name="frame.png" width="1" height="3">
      <mask label="trunk" left="0" top="0" width="1" height="3" rle="0, 3" />
    </image>""")
    with pytest.raises(ValueError, match=r"frame\.png is too small for a polygon"):
        instance_polygons(image, LABELS)


def test_a_hole_inside_a_mask_is_filled_and_counted() -> None:
    """Keep the outer outline of a mask with a hole and count the filled hole."""
    image = ET.fromstring("""<image name="frame.png" width="3" height="3">
      <mask label="grape_cluster" left="0" top="0" width="3" height="3" rle="0, 4, 1, 4" />
    </image>""")
    lines, stats = instance_polygons(image, LABELS)
    assert len(lines) == 1
    assert stats == {"instances": 1, "filled_holes": 1}


def _write_export(path: Path, masks: str) -> None:
    """Write a one-image CVAT 1.1 export with the given mask elements."""
    image = io.BytesIO()
    Image.new("RGB", (4, 2)).save(image, format="PNG")
    label_xml = "".join(f"<label><name>{name}</name></label>" for name in LABELS)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "annotations.xml",
            "<annotations><meta><task><id>52</id><size>1</size>"
            f"<labels>{label_xml}</labels></task></meta>"
            f'<image id="3" name="frame.png" width="4" height="2">{masks}</image>'
            "</annotations>",
        )
        archive.writestr("images/frame.png", image.getvalue())


def test_export_writes_images_and_label_files(tmp_path: Path) -> None:
    """Write the image and one label file, which is empty when no mask exists."""
    export = tmp_path / "task52.zip"
    _write_export(
        export, '<mask label="trunk" left="0" top="0" width="2" height="2" rle="0, 4" />'
    )
    summary = convert_export(export, tmp_path / "dataset", "train", LABELS)
    assert summary["task_id"] == 52
    assert summary["counts"] == {
        "images": 1,
        "instances": 1,
        "filled_holes": 0,
        "empty_images": 0,
    }
    labels = (tmp_path / "dataset/labels/train/task52-frame000003.txt").read_text()
    assert labels.startswith("0 ")
    assert (tmp_path / "dataset/images/train/task52-frame000003.png").is_file()
    _write_export(export, "")
    summary = convert_export(export, tmp_path / "empty", "val", LABELS)
    assert summary["counts"] == {
        "images": 1,
        "instances": 0,
        "filled_holes": 0,
        "empty_images": 1,
    }
    assert (tmp_path / "empty/labels/val/task52-frame000003.txt").read_text() == ""


def test_main_records_the_label_profile_and_instance_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Write data.yaml and a manifest with the profile digest and the instance rule."""
    export = tmp_path / "task52.zip"
    _write_export(export, "")
    profile = tmp_path / "labels.json"
    profile.write_text(json.dumps([{"name": name} for name in LABELS]))
    dataset = tmp_path / "dataset"
    monkeypatch.setattr(
        "sys.argv",
        [
            "cvat_instance_export_to_yolo",
            "--train-export",
            str(export),
            "--val-export",
            str(export),
            "--dataset",
            str(dataset),
            "--labels",
            str(profile),
        ],
    )
    main()
    configuration = yaml.safe_load((dataset / "data.yaml").read_text())
    assert configuration["path"] == str(dataset.resolve())
    assert configuration["names"] == {0: "trunk", 1: "grape_cluster"}
    assert (configuration["train"], configuration["val"]) == ("images/train", "images/val")
    manifest = json.loads((dataset / "manifest.json").read_text())
    assert manifest["kind"] == "cvat_accepted_instance_trial"
    assert manifest["labels"] == list(LABELS)
    assert manifest["label_profile"] == {
        "path": str(profile),
        "sha256": hashlib.sha256(profile.read_bytes()).hexdigest(),
    }
    assert "separate parts fails" in manifest["instance_rule"]
    assert [summary["split"] for summary in manifest["exports"]] == ["train", "val"]


def test_a_failed_export_leaves_no_partial_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep no files when the second export fails after the first one converts."""
    train, val = tmp_path / "train.zip", tmp_path / "val.zip"
    _write_export(train, "")
    _write_export(
        val, '<mask label="trunk" left="0" top="0" width="4" height="1" rle="0, 1, 2, 1" />'
    )
    profile = tmp_path / "labels.json"
    profile.write_text(json.dumps([{"name": name} for name in LABELS]))
    dataset = tmp_path / "dataset"
    monkeypatch.setattr(
        "sys.argv",
        [
            "cvat_instance_export_to_yolo",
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
    with pytest.raises(ValueError, match="separate parts"):
        main()
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "labels.json",
        "train.zip",
        "val.zip",
    ]


def test_draft_instance_profile_matches_the_instance_detector_labels() -> None:
    """Start the draft instance profile from the detector's instance labels."""
    profile = REPO_ROOT / "yolo/config/vineyard-instance-v1-draft.cvat-labels.json"
    assert load_label_profile(profile) == INSTANCE_LABELS
