"""Serve SAM3 to Label Studio as an interactive ML backend.

Label Studio calls ``/health``, ``/setup``, and ``/predict`` on the backend URL. A predict
request carries one task and the annotator's context: smart keypoints (positive or negative
clicks), a smart rectangle, and an optional text prompt from a ``TextArea``. This adapter reads
the task image from the read-only IHV data mount, sends the same request that CVAT sends to the
shared SAM3 backend, and returns each mask as one ``PolygonLabels`` region. Label Studio's YOLO
export needs polygons. A polygon is the simplified outline of the largest part of its mask, so
holes are filled and smaller parts are dropped.
"""

from __future__ import annotations

import base64
import io
import logging
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
from xml.etree import ElementTree

from fastapi import APIRouter, HTTPException

from vision.sam3_shim.backends import SegmentationBackend

LOGGER = logging.getLogger(__name__)
DEFAULT_ROOTS = "sorted=/data/ihv/IHV/SORTED"
MIN_MASK_PIXELS = 16


class PromptError(ValueError):
    """A Label Studio request that the adapter cannot turn into a SAM3 prompt."""


@dataclass(frozen=True)
class LabelConfig:
    """The tag names that one Label Studio project uses for SAM3 prompts and results."""

    image_name: str
    image_key: str
    polygon_name: str
    polygon_labels: tuple[str, ...]


def bucket_roots(value: str | None = None) -> dict[str, Path]:
    """Parse ``bucket=path`` pairs that map task URI buckets to read-only mounts.

    Args:
        value: Comma-separated pairs. Defaults to ``LABEL_STUDIO_BUCKET_ROOTS`` or the IHV
            ``sorted`` bucket of the read-only S3 gateway.

    Returns:
        Each bucket name with its local root directory.
    """
    text = value if value is not None else os.environ.get("LABEL_STUDIO_BUCKET_ROOTS")
    text = text or DEFAULT_ROOTS
    roots: dict[str, Path] = {}
    for pair in filter(None, (item.strip() for item in text.split(","))):
        bucket, _, path = pair.partition("=")
        if not bucket or not path:
            raise ValueError(f"LABEL_STUDIO_BUCKET_ROOTS entry needs bucket=path: {pair}")
        roots[bucket.strip()] = Path(path.strip())
    return roots


def parse_label_config(xml: str) -> LabelConfig:
    """Find the image tag and the polygon tag that receives SAM3 results.

    Args:
        xml: The project's labeling configuration.

    Returns:
        The image and polygon tag names, the task data key, and the polygon label values.

    Raises:
        PromptError: If the configuration has no image tag or no polygon tag for that image.
    """
    root = ElementTree.fromstring(xml)
    image = next((tag for tag in root.iter("Image")), None)
    if image is None or not image.get("name") or not image.get("value", "").startswith("$"):
        raise PromptError("The labeling configuration needs an Image tag with value=$key")
    polygon = next(
        (tag for tag in root.iter("PolygonLabels") if tag.get("toName") == image.get("name")),
        None,
    )
    if polygon is None or not polygon.get("name"):
        raise PromptError("The labeling configuration needs PolygonLabels for the image")
    labels = tuple(tag.get("value", "") for tag in polygon.iter("Label") if tag.get("value"))
    return LabelConfig(
        image_name=image.get("name", ""),
        image_key=image.get("value", "")[1:],
        polygon_name=polygon.get("name", ""),
        polygon_labels=labels,
    )


def task_image_path(uri: str, roots: Mapping[str, Path]) -> Path:
    """Map an ``s3://bucket/key`` task URI, or its Label Studio proxy URL, to a local file.

    Args:
        uri: Task data value, either ``s3://bucket/key`` or ``…/resolve/?fileuri=<base64>``.
        roots: Local root directory of each readable bucket.

    Returns:
        The file path inside its bucket root.

    Raises:
        PromptError: If the URI scheme or bucket is not readable, or the key leaves the root.
    """
    if "fileuri=" in uri:
        encoded = parse_qs(urlparse(uri).query).get("fileuri", [""])[0]
        uri = base64.b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
    parsed = urlparse(uri)
    if parsed.scheme != "s3" or parsed.netloc not in roots:
        raise PromptError(f"No read-only mount serves {parsed.scheme}://{parsed.netloc}")
    root = roots[parsed.netloc].resolve()
    path = (root / parsed.path.lstrip("/")).resolve()
    if not path.is_relative_to(root) or path == root:
        raise PromptError("The task image key leaves its bucket root")
    return path


def encode_image(path: Path) -> tuple[str, int, int]:
    """Return the image as base64 with its displayed width and height.

    The browser shows an image after its EXIF orientation, and Label Studio measures the
    annotator's points on that view, so a rotated image is turned the same way first.

    Args:
        path: Local image file.

    Returns:
        The base64 image bytes, width, and height.
    """
    from PIL import Image, ImageOps

    raw = path.read_bytes()
    with Image.open(io.BytesIO(raw)) as image:
        if image.getexif().get(0x0112, 1) in (None, 1):
            return base64.b64encode(raw).decode(), image.width, image.height
        turned = ImageOps.exif_transpose(image)
        buffer = io.BytesIO()
        turned.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode(), turned.width, turned.height


def sam3_payload(
    context: Mapping[str, Any], width: int, height: int
) -> tuple[dict[str, Any], str | None]:
    """Turn Label Studio context regions into SAM3's request and the prompt's label.

    Args:
        context: The ``params.context`` object of a Label Studio predict request.
        width: Displayed image width in pixels.
        height: Displayed image height in pixels.

    Returns:
        The SAM3 request without its image, and the label chosen on a keypoint or rectangle.

    Raises:
        PromptError: If a region was measured on an image of another size.
    """
    positive: list[list[float]] = []
    negative: list[list[float]] = []
    box: list[list[float]] | None = None
    text: str | None = None
    label: str | None = None
    for region in context.get("result") or []:
        kind, value = region.get("type"), region.get("value") or {}
        size = (region.get("original_width"), region.get("original_height"))
        if kind in ("keypointlabels", "rectanglelabels") and size != (width, height):
            raise PromptError(f"Region size {size} differs from image size {(width, height)}")
        if kind == "keypointlabels":
            point = [value["x"] * width / 100, value["y"] * height / 100]
            (positive if region.get("is_positive", True) else negative).append(point)
            label = label or next(iter(value.get("keypointlabels") or []), None)
        elif kind == "rectanglelabels":
            left, top = value["x"] * width / 100, value["y"] * height / 100
            right = left + value["width"] * width / 100
            bottom = top + value["height"] * height / 100
            box = [[left, top], [right, bottom]]
            label = label or next(iter(value.get("rectanglelabels") or []), None)
        elif kind == "textarea":
            text = next(iter(value.get("text") or []), None) or text
    payload: dict[str, Any] = {"pos_points": positive, "neg_points": negative}
    if box:
        payload["obj_bbox"] = box
    if text and text.strip():
        payload["text_prompts"] = [text.strip()]
    return payload, label


def choose_label(config: LabelConfig, label: str | None, text: str | None) -> str:
    """Return the polygon label for the results.

    The label on the clicked keypoint or rectangle wins. A text prompt that names a polygon
    label (case ignored) is next. A project with one polygon label uses it.

    Raises:
        PromptError: If no rule gives a polygon label of this project.
    """
    if label in config.polygon_labels:
        return str(label)
    if label:
        raise PromptError(f"Label {label} is not a PolygonLabels value of this project")
    named = {value.lower(): value for value in config.polygon_labels}
    if text and text.strip().lower() in named:
        return named[text.strip().lower()]
    if len(config.polygon_labels) == 1:
        return config.polygon_labels[0]
    raise PromptError("Choose a label on the keypoint or rectangle")


def cvat_mask(points: Sequence[int]) -> tuple[Any, int, int]:
    """Decode one CVAT mask shape (run lengths, then left, top, right, bottom).

    Returns:
        The boolean mask of the box and the box's left and top pixel.
    """
    import numpy as np

    counts = np.asarray(points[:-4], dtype=np.int64)
    left, top, right, bottom = (int(value) for value in points[-4:])
    width, height = right - left + 1, bottom - top + 1
    if width <= 0 or height <= 0 or int(counts.sum()) != width * height:
        return np.zeros((0, 0), bool), left, top
    pixels = np.repeat(np.arange(len(counts)) % 2, counts).astype(bool)
    return pixels.reshape(height, width), left, top


def mask_polygon(mask: Any, tolerance: float) -> tuple[list[list[float]], dict[str, int]]:
    """Return the simplified outline of the mask's largest part, in mask pixels.

    Args:
        mask: Boolean mask.
        tolerance: Douglas-Peucker distance in pixels.

    Returns:
        The outline points and the counts of dropped parts and filled holes.
    """
    import cv2
    import numpy as np

    contours, hierarchy = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return [], {"dropped_parts": 0, "filled_holes": 0}
    outer = [c for c, (_, _, _, parent) in zip(contours, hierarchy[0]) if parent < 0]
    largest = max(outer, key=cv2.contourArea)
    simple = cv2.approxPolyDP(largest, tolerance, True).reshape(-1, 2)
    points = [[float(x), float(y)] for x, y in simple]
    return points, {
        "dropped_parts": len(outer) - 1,
        "filled_holes": len(contours) - len(outer),
    }


def polygon_regions(
    shapes: Sequence[Mapping[str, Any]],
    config: LabelConfig,
    label: str,
    width: int,
    height: int,
    tolerance: float,
) -> list[dict[str, Any]]:
    """Convert SAM3's CVAT mask shapes to Label Studio polygon regions in percent.

    Each call draws a new ID prefix. The editor merges results that share an ID into one
    region, so a second prompt on the same task must not reuse the first prompt's IDs.
    """
    regions = []
    prefix = f"sam3-{uuid4().hex[:8]}"
    for index, shape in enumerate(shapes):
        if shape.get("type") != "mask":
            continue
        mask, left, top = cvat_mask(shape.get("points") or [0, 0, 0, 0, 0])
        if mask.sum() < MIN_MASK_PIXELS:
            continue
        points, counts = mask_polygon(mask, tolerance)
        if len(points) < 3:
            continue
        if counts["dropped_parts"] or counts["filled_holes"]:
            LOGGER.info("SAM3 mask %d polygon: %s", index, counts)
        attributes = shape.get("attributes") or []
        score = float(attributes[0]["value"]) if attributes else None
        region: dict[str, Any] = {
            "id": f"{prefix}-{index}",
            "from_name": config.polygon_name,
            "to_name": config.image_name,
            "type": "polygonlabels",
            "original_width": width,
            "original_height": height,
            "image_rotation": 0,
            "value": {
                "points": [
                    [(left + x) * 100 / width, (top + y) * 100 / height] for x, y in points
                ],
                "closed": True,
                "polygonlabels": [label],
            },
        }
        if score is not None:
            region["score"] = score
        regions.append(region)
    return regions


def label_studio_router(
    backend: SegmentationBackend,
    *,
    roots: Mapping[str, Path] | None = None,
    model_version: str | None = None,
    tolerance: float | None = None,
) -> APIRouter:
    """Build the Label Studio ML backend routes around one shared SAM3 backend.

    Args:
        backend: The SAM3 backend that also serves CVAT.
        roots: Local root of each readable task bucket. Defaults to ``bucket_roots()``.
        model_version: Version reported to Label Studio.
        tolerance: Polygon simplification distance in pixels.

    Returns:
        A router with ``/health``, ``/setup``, ``/versions``, and ``/predict``.
    """
    router = APIRouter()
    readable = dict(roots) if roots is not None else bucket_roots()
    version = model_version or "sam3-shim-" + os.environ.get("SAM3_SHIM_VERSION", "dev")
    distance = (
        tolerance
        if tolerance is not None
        else float(os.environ.get("LABEL_STUDIO_POLYGON_TOLERANCE_PX", "1.0"))
    )

    @router.get("/health")
    def health() -> dict[str, str]:
        """Report that the backend answers, without loading the model."""
        return {"status": "UP", "model_class": "SAM3"}

    @router.post("/setup")
    def setup(body: dict[str, Any]) -> dict[str, str]:
        """Accept a project connection and report the model version."""
        return {"model_version": version}

    @router.get("/versions")
    def versions() -> dict[str, list[str]]:
        """List the one model version this backend serves."""
        return {"versions": [version]}

    @router.post("/predict")
    def predict(body: dict[str, Any]) -> dict[str, Any]:
        """Segment the prompted object of one task and return polygon predictions."""
        tasks = body.get("tasks") or []
        context = (body.get("params") or {}).get("context") or {}
        if not tasks or not context.get("result"):
            # Batch pre-annotation needs a prompt, so tasks without context get no result.
            return {"results": []}
        try:
            config = parse_label_config(body.get("label_config") or "")
            uri = (tasks[0].get("data") or {}).get(config.image_key)
            if not isinstance(uri, str):
                raise PromptError(f"Task data has no {config.image_key} value")
            path = task_image_path(uri, readable)
            if not path.is_file():
                raise PromptError(f"The task image is not on the read-only mount: {uri}")
            image, width, height = encode_image(path)
            payload, chosen = sam3_payload(context, width, height)
            text = (payload.get("text_prompts") or [None])[0]
            label = choose_label(config, chosen, text)
            if not (payload["pos_points"] or payload.get("obj_bbox") or text):
                return {"results": []}
            response = backend.invoke({**payload, "image": image})
        except (PromptError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        regions = polygon_regions(
            response.get("shapes") or [], config, label, width, height, distance
        )
        scores = [region["score"] for region in regions if "score" in region]
        prediction: dict[str, Any] = {"result": regions, "model_version": version}
        if scores:
            prediction["score"] = sum(scores) / len(scores)
        return {"results": [prediction]}

    return router


__all__ = [
    "LabelConfig",
    "PromptError",
    "bucket_roots",
    "label_studio_router",
    "parse_label_config",
    "task_image_path",
]
