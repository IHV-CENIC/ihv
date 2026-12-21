"""Convert a Label Studio JSON export of instance polygons to YOLO-seg labels and COCO.

Label Studio's own COCO and YOLO exports treat a project as a keypoint project when its config
has a ``KeyPointLabels`` tag. Our instance config has one for the SAM3 smart click, so COCO
puts every class in one ``default`` category and YOLO writes empty label files. This converter
reads only the ``PolygonLabels`` results, and it keeps the class order of the config.

Usage: python -m vision.label_studio.export_instances EXPORT.json CONFIG.xml OUTPUT_DIR

The output holds ``yolo/labels/<image>.txt``, ``yolo/classes.txt``, and
``coco/annotations.json``. COCO category IDs start at 1, so Ultralytics ``convert_coco`` gives
the same class index as the YOLO labels.
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse


def polygon_classes(config: str) -> tuple[str, list[str]]:
    """Return the name of the config's one ``PolygonLabels`` tag and its labels in order."""
    tags = ET.fromstring(config).findall(".//PolygonLabels")
    if len(tags) != 1:
        raise ValueError(f"The config must have one PolygonLabels tag, not {len(tags)}")
    return tags[0].attrib["name"], [label.attrib["value"] for label in tags[0].iter("Label")]


def _latest_annotation(task: dict[str, Any]) -> dict[str, Any] | None:
    """Return the last updated annotation that was not cancelled, or None."""
    kept = [item for item in task.get("annotations", []) if not item.get("was_cancelled")]
    return max(kept, key=lambda item: item.get("updated_at", ""), default=None)


def _area(xs: list[float], ys: list[float]) -> float:
    """Return the area of a simple polygon by the shoelace formula."""
    count = len(xs)
    twice = sum(
        xs[i] * ys[(i + 1) % count] - xs[(i + 1) % count] * ys[i] for i in range(count)
    )
    return abs(twice) / 2


def export(tasks: list[dict[str, Any]], config: str, output: Path) -> dict[str, int]:
    """Write the YOLO-seg labels and the COCO file of the latest annotation of each task.

    Args:
        tasks: The tasks of a Label Studio JSON export.
        config: The project's label config XML.
        output: Directory for the ``yolo`` and ``coco`` folders.

    Returns:
        Counts of tasks, exported tasks, tasks without an annotation, polygons, and polygons
        skipped because they have fewer than 3 points.

    Raises:
        ValueError: Two tasks share an image name, or a polygon has a label outside the config.
    """
    tag, names = polygon_classes(config)
    classes = {name: index for index, name in enumerate(names)}
    labels = output / "yolo/labels"
    labels.mkdir(parents=True, exist_ok=True)
    (output / "yolo/classes.txt").write_text("".join(f"{name}\n" for name in names))
    coco: dict[str, list[dict[str, Any]]] = {
        "images": [],
        "annotations": [],
        "categories": [
            {"id": index + 1, "name": name, "supercategory": "vineyard"}
            for index, name in enumerate(names)
        ],
    }
    report = {
        "tasks": len(tasks),
        "exported": 0,
        "no_annotation": 0,
        "polygons": 0,
        "skipped": 0,
    }
    seen: dict[str, int] = {}
    for task in tasks:
        annotation = _latest_annotation(task)
        if annotation is None:
            report["no_annotation"] += 1
            continue
        image = PurePosixPath(urlparse(task["data"]["image"]).path).name
        if image in seen:
            raise ValueError(f"Tasks {seen[image]} and {task['id']} both use image {image}")
        seen[image] = task["id"]
        lines = []
        size: tuple[int, int] | None = None
        for result in annotation["result"]:
            if result.get("type") != "polygonlabels" or result.get("from_name") != tag:
                continue
            points = result["value"]["points"]
            if len(points) < 3:
                report["skipped"] += 1
                continue
            label = result["value"]["polygonlabels"][0]
            if label not in classes:
                raise ValueError(f"Task {task['id']} has label {label} outside the config")
            width, height = result["original_width"], result["original_height"]
            size = (width, height)
            lines.append(
                " ".join([str(classes[label])] + [f"{v / 100:.6g}" for p in points for v in p])
            )
            xs = [round(x * width / 100, 2) for x, _y in points]
            ys = [round(y * height / 100, 2) for _x, y in points]
            coco["annotations"].append(
                {
                    "id": len(coco["annotations"]) + 1,
                    "image_id": task["id"],
                    "category_id": classes[label] + 1,
                    "segmentation": [[v for xy in zip(xs, ys, strict=True) for v in xy]],
                    "bbox": [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)],
                    "area": _area(xs, ys),
                    "iscrowd": 0,
                }
            )
            report["polygons"] += 1
        (labels / f"{PurePosixPath(image).stem}.txt").write_text(
            "".join(f"{line}\n" for line in lines)
        )
        if size is not None:
            coco["images"].append(
                {"id": task["id"], "file_name": image, "width": size[0], "height": size[1]}
            )
        report["exported"] += 1
    (output / "coco").mkdir(parents=True, exist_ok=True)
    (output / "coco/annotations.json").write_text(json.dumps(coco, indent=1))
    return report


def main(argv: list[str] | None = None) -> int:
    """Convert one export from the command line and print the counts as JSON."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        print(__doc__.split("\n\n")[2], file=sys.stderr)
        return 2
    tasks = json.loads(Path(args[0]).read_text())
    print(json.dumps(export(tasks, Path(args[1]).read_text(), Path(args[2]))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
