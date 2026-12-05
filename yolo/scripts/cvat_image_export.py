"""Read accepted CVAT image exports for the YOLO dataset converters.

The caller verifies the CVAT jobs are accepted before exporting. This module checks the
task identity, the label profile, the image count, safe image paths, and image dimensions.
``staged_dataset`` gives the converters a dataset folder that appears only when they succeed.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import secrets
import shutil
from types import TracebackType
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image


def load_label_profile(path: Path) -> tuple[str, ...]:
    """Return the ordered class names of one CVAT label profile.

    Args:
        path: JSON list of CVAT label objects, each with a ``name``.

    Returns:
        The label names. Each name's position is its class ID.

    Raises:
        ValueError: If the profile has no labels, or a name is missing or repeated.
    """
    names: list[str] = []
    for entry in json.loads(path.read_text()):
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name:
            raise ValueError(f"label profile {path} needs a name for each label")
        names.append(name)
    if not names:
        raise ValueError(f"label profile {path} has no labels")
    if len(set(names)) != len(names):
        raise ValueError(f"label names in {path} must be unique")
    return tuple(names)


def decode_mask(shape: ET.Element, image_size: tuple[int, int]) -> tuple[np.ndarray, int, int]:
    """Decode one CVAT XML mask to its bounded binary array.

    Args:
        shape: CVAT ``mask`` element with its bounds and RLE counts.
        image_size: Width and height of the source image.

    Returns:
        The mask array for the bounding box, and the box's left and top pixel.

    Raises:
        ValueError: If the box is outside the image, or the RLE does not cover the box.
    """
    width, height = image_size
    left, top = int(shape.get("left", "-1")), int(shape.get("top", "-1"))
    mask_width, mask_height = int(shape.get("width", "0")), int(shape.get("height", "0"))
    if (
        left < 0
        or top < 0
        or mask_width <= 0
        or mask_height <= 0
        or left + mask_width > width
        or top + mask_height > height
    ):
        raise ValueError("CVAT mask bounds exceed the source image")
    counts = np.fromstring(shape.get("rle", ""), dtype=np.int64, sep=",")
    if np.any(counts < 0) or int(counts.sum()) != mask_width * mask_height:
        raise ValueError("CVAT mask RLE does not cover its bounding box")
    pixels = np.repeat(np.arange(len(counts)) % 2, counts).astype(bool)
    return pixels.reshape(mask_height, mask_width), left, top


@contextmanager
def staged_dataset(dataset: Path) -> Iterator[Path]:
    """Write a dataset in a staging folder that gets the dataset name only at the end.

    Args:
        dataset: Target dataset folder. It must be missing or empty.

    Yields:
        A new hidden folder next to ``dataset``. If the block fails, the folder is removed,
        so no partial dataset stays on disk.

    Raises:
        SystemExit: If ``dataset`` holds files.
    """
    if dataset.exists() and any(dataset.iterdir()):
        raise SystemExit("dataset directory must be empty")
    dataset.parent.mkdir(parents=True, exist_ok=True)
    staging = dataset.with_name(f".{dataset.name}.staging-{secrets.token_hex(6)}")
    staging.mkdir()
    try:
        yield staging
    except BaseException:
        shutil.rmtree(staging)
        raise
    if dataset.exists():
        dataset.rmdir()
    staging.rename(dataset)


@dataclass(frozen=True)
class ExportImage:
    """One verified image of a CVAT export, with its annotation element and bytes."""

    stem: str
    element: ET.Element
    data: bytes


class CvatImageExport:
    """One CVAT for images 1.1 task export, open for reading.

    Opening the export checks the task identity, the task labels against the selected
    profile, and the image count. ``images()`` checks each image as it reads it.

    Attributes:
        sha256: SHA-256 of the export ZIP.
        task_id: CVAT task ID from the export.
    """

    def __init__(self, path: Path, labels: tuple[str, ...]) -> None:
        """Open one export and check its task metadata.

        Args:
            path: CVAT for images 1.1 export ZIP with ``annotations.xml`` and ``images/``.
            labels: Label profile. The task labels must equal it, in the same order.

        Raises:
            ValueError: If the task ID is missing, the labels differ, or the image count
                differs from the task size.
        """
        self.sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        self._archive = zipfile.ZipFile(path)
        try:
            root = ET.fromstring(self._archive.read("annotations.xml"))
            task = root.find("meta/task")
            task_id_text = task.findtext("id") if task is not None else None
            if task is None or task_id_text is None:
                raise ValueError("CVAT task identity is missing")
            self.task_id = int(task_id_text)
            task_labels = tuple(
                label.findtext("name") for label in task.findall("labels/label")
            )
            if task_labels != labels:
                raise ValueError("CVAT export labels do not match the selected label profile")
            self._images = root.findall("image")
            if len(self._images) != int(task.findtext("size", "-1")):
                raise ValueError("CVAT export image count does not match task size")
        except BaseException:
            self._archive.close()
            raise

    def __enter__(self) -> CvatImageExport:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._archive.close()

    def images(self) -> Iterator[ExportImage]:
        """Yield each image after its path and dimensions pass the checks.

        Yields:
            One checked image with its output stem, annotation element, and bytes.

        Raises:
            ValueError: If an image path is unsafe, or the image size differs from its
                annotation.
        """
        for image in self._images:
            source_name = image.get("name", "")
            if source_name.startswith("/") or ".." in Path(source_name).parts:
                raise ValueError("unsafe CVAT image path")
            raw = self._archive.read("images/" + source_name)
            with Image.open(io.BytesIO(raw)) as check:
                if check.size != (int(image.get("width", "0")), int(image.get("height", "0"))):
                    raise ValueError("CVAT image dimensions differ from annotations")
                check.verify()
            stem = f"task{self.task_id}-frame{int(image.get('id', '-1')):06d}"
            yield ExportImage(stem=stem, element=image, data=raw)
