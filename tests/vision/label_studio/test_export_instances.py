"""Check the polygon export of Label Studio instance annotations for YOLO and COCO."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vision.label_studio import export_instances

REPO = Path(__file__).resolve().parents[3]
CONFIG = REPO / "vision/label-studio/config/leaf-cluster-instances.xml"


def _polygon(region: str, label: str, points: list[list[float]]) -> dict:
    """Return one polygon result as Label Studio stores it, in percent of the image."""
    return {
        "id": region,
        "type": "polygonlabels",
        "from_name": "polygon",
        "to_name": "image",
        "original_width": 200,
        "original_height": 100,
        "value": {"points": points, "polygonlabels": [label], "closed": True},
    }


PROMPTS = [
    {
        "id": "kp",
        "type": "keypointlabels",
        "from_name": "click",
        "to_name": "image",
        "value": {"x": 50, "y": 50, "width": 0.5, "keypointlabels": ["leaf"]},
    },
    {
        "id": "bx",
        "type": "rectanglelabels",
        "from_name": "box",
        "to_name": "image",
        "value": {"x": 1, "y": 1, "width": 5, "height": 5, "rectanglelabels": ["leaf"]},
    },
    {"id": "tx", "type": "textarea", "from_name": "prompt", "value": {"text": ["leaf"]}},
]


def _export() -> list[dict]:
    """Return two tasks: one with prompt regions and an older annotation, one cancelled."""
    leaf = _polygon("a", "leaf", [[10, 10], [50, 10], [50, 60]])
    cluster = _polygon("b", "grape_cluster", [[0, 0], [100, 0], [100, 100], [0, 100]])
    return [
        {
            "id": 1,
            "data": {"image": "s3://sorted/flight/DJI_0001_D.JPG"},
            "annotations": [
                {"was_cancelled": False, "updated_at": "2026-12-20T01:00:00Z", "result": []},
                {
                    "was_cancelled": False,
                    "updated_at": "2026-12-20T02:00:00Z",
                    "result": [leaf, cluster, *PROMPTS],
                },
            ],
        },
        {
            "id": 2,
            "data": {"image": "s3://sorted/flight/DJI_0002_D.JPG"},
            "annotations": [{"was_cancelled": True, "updated_at": "z", "result": [leaf]}],
        },
    ]


def test_the_repository_config_names_the_polygon_tag_and_its_class_order() -> None:
    """Project 1's config gives the polygon tag and the classes in their config order."""
    assert export_instances.polygon_classes(CONFIG.read_text()) == (
        "polygon",
        ["leaf", "grape_cluster"],
    )


def test_yolo_labels_keep_polygons_only_in_config_class_order(tmp_path) -> None:
    """Prompt regions stay out, and each polygon becomes one normalized YOLO-seg line."""
    report = export_instances.export(_export(), CONFIG.read_text(), tmp_path)

    assert (tmp_path / "yolo/classes.txt").read_text() == "leaf\ngrape_cluster\n"
    assert (tmp_path / "yolo/labels/DJI_0001_D.txt").read_text().splitlines() == [
        "0 0.1 0.1 0.5 0.1 0.5 0.6",
        "1 0 0 1 0 1 1 0 1",
    ]
    assert not (tmp_path / "yolo/labels/DJI_0002_D.txt").exists()
    assert report == {
        "tasks": 2,
        "exported": 1,
        "no_annotation": 1,
        "polygons": 2,
        "skipped": 0,
    }


def test_coco_uses_pixels_and_one_based_categories_in_config_order(tmp_path) -> None:
    """COCO keeps each class, so Ultralytics convert_coco maps it back to the YOLO index."""
    export_instances.export(_export(), CONFIG.read_text(), tmp_path)
    coco = json.loads((tmp_path / "coco/annotations.json").read_text())

    assert coco["categories"] == [
        {"id": 1, "name": "leaf", "supercategory": "vineyard"},
        {"id": 2, "name": "grape_cluster", "supercategory": "vineyard"},
    ]
    assert coco["images"] == [
        {"id": 1, "file_name": "DJI_0001_D.JPG", "width": 200, "height": 100}
    ]
    leaf, cluster = coco["annotations"]
    assert leaf["category_id"] == 1
    assert leaf["segmentation"] == [[20.0, 10.0, 100.0, 10.0, 100.0, 60.0]]
    assert leaf["bbox"] == [20.0, 10.0, 80.0, 50.0]
    assert leaf["area"] == pytest.approx(2000.0)
    assert cluster["category_id"] == 2
    assert cluster["area"] == pytest.approx(20000.0)
    assert [leaf["id"], cluster["id"]] == [1, 2]


def test_a_polygon_with_fewer_than_three_points_is_counted_and_skipped(tmp_path) -> None:
    """A degenerate polygon cannot train, so the report counts it instead of writing it."""
    tasks = _export()
    tasks[0]["annotations"][1]["result"].append(_polygon("c", "leaf", [[1, 1], [2, 2]]))

    report = export_instances.export(tasks, CONFIG.read_text(), tmp_path)

    assert report["polygons"] == 2 and report["skipped"] == 1


def test_two_tasks_with_one_image_name_stop_the_export(tmp_path) -> None:
    """Label files are named by image, so a repeated name would overwrite another image."""
    tasks = _export()
    tasks[1] = json.loads(json.dumps(tasks[0]))
    tasks[1]["id"] = 2
    tasks[1]["data"]["image"] = "s3://sorted/other-flight/DJI_0001_D.JPG"

    with pytest.raises(ValueError, match="DJI_0001_D.JPG"):
        export_instances.export(tasks, CONFIG.read_text(), tmp_path)


def test_a_label_outside_the_config_stops_the_export(tmp_path) -> None:
    """An unknown class name has no index, so the export fails instead of guessing one."""
    tasks = _export()
    tasks[0]["annotations"][1]["result"].append(
        _polygon("d", "trunk", [[1, 1], [9, 1], [9, 9]])
    )

    with pytest.raises(ValueError, match="trunk"):
        export_instances.export(tasks, CONFIG.read_text(), tmp_path)
