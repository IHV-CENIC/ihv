"""Lazy task-specific Ultralytics inference for the CVAT YOLO26 detector shim."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from common.io.file_hashes import sha256_file as _sha256_file
from vision.cvat.cvat_shim import (
    backend_factory_from_environment as _backend_factory_from_environment,
)
from vision.cvat.cvat_shim import decode_cvat_image as _decode_image
from vision.cvat.cvat_shim import model_output_array as _model_output_array
from vision.cvat.yolo26_model_record import CHECKPOINT_FILE, RECORD_FILE, check_model_record
from vision.cvat.yolo26_shim.cvat import annotation_from_mask, labels_for_kind, model_kind


class DetectorBackend(Protocol):
    """Protocol implemented by the CVAT detector backends."""

    def invoke(self, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Return detector annotations for one CVAT frame payload."""


class DisabledBackend:
    """Fail clearly until a reviewed checkpoint is staged for this detector."""

    def invoke(self, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Refuse every request, naming what must be staged to enable detection."""

        raise RuntimeError(
            "YOLO26 detector is disabled. Stage a reviewed checkpoint and set "
            "YOLO26_BACKEND=ultralytics."
        )


class EmptyBackend:
    """No-op backend used for dashboard and HTTP compatibility tests."""

    def invoke(self, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Return no detections, which lets the deployment answer without a model."""

        return []


class UltralyticsBackend:
    """Load one vetted YOLO26 checkpoint only when CVAT invokes the function."""

    def __init__(self) -> None:
        """Read the model location, device, and area floor, deferring the model load.

        Loading is deferred so the container becomes ready without waiting for a
        checkpoint the first request may never need.
        """

        self.model_dir = Path(os.environ.get("YOLO26_MODEL_DIR", "/models/yolo26"))
        self.model_file = os.environ.get("YOLO26_MODEL_FILE", CHECKPOINT_FILE)
        self.metadata_file = os.environ.get("YOLO26_METADATA_FILE", RECORD_FILE)
        self.device = os.environ.get("YOLO26_DEVICE", "cuda")
        self.min_component_area = int(os.environ.get("YOLO26_MIN_COMPONENT_AREA_PX", "256"))
        self._lock = threading.Lock()
        self._loaded = False
        self._model: Any = None
        self._names: dict[int, str] = {}

    def _load(self) -> None:
        """Load the checkpoint once, after checking its record and digest.

        The record and the checkpoint digest are checked before the weights are loaded.
        The readiness flag is checked again inside the lock, so a second caller that
        was already waiting does not load the checkpoint a second time.
        """

        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            model_path = self.model_dir / self.model_file
            record = check_model_record(
                self._load_metadata(),
                role=model_kind(),
                checkpoint=model_path.name,
                labels=labels_for_kind(),
            )
            if not model_path.is_file():
                raise FileNotFoundError(f"missing YOLO26 checkpoint: {model_path}")
            if _sha256_file(model_path) != record["checkpoint_sha256"].lower():
                raise ValueError("staged checkpoint does not match its provenance digest")

            from ultralytics import YOLO  # type: ignore[import-not-found]

            model = YOLO(str(model_path))
            expected_task = "semantic" if model_kind() == "semantic" else "segment"
            if getattr(model, "task", None) != expected_task:
                actual_task = getattr(model, "task", None)
                raise ValueError(
                    f"checkpoint task must be {expected_task!r}, got {actual_task!r}"
                )
            names = {int(key): str(value) for key, value in dict(model.names).items()}
            expected_labels = set(labels_for_kind())
            if not expected_labels.issubset(set(names.values())):
                raise ValueError(
                    "checkpoint class names do not satisfy the fixed CVAT label contract"
                )
            self._model = model
            self._names = names
            self._loaded = True

    def _load_metadata(self) -> object:
        """Read the staged checkpoint's provenance record.

        A checkpoint with no provenance is refused, because the deployment must be able
        to say which training run produced the weights it is serving.

        Returns:
            The parsed record, which ``check_model_record`` checks.

        Raises:
            FileNotFoundError: If the provenance record is absent.
            ValueError: If the record is not valid JSON.
        """

        path = self.model_dir / self.metadata_file
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise FileNotFoundError(f"missing model provenance: {path}") from error

    def preload(self) -> None:
        """Load and validate the checkpoint at startup when requested."""
        self._load()

    def invoke(self, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Predict semantic components or instance masks for one encoded CVAT image."""
        self._load()
        image = _decode_image(payload)
        # Use the Ultralytics defaults. Their full-size masks give instance polygons in frame
        # coordinates.
        predict_args: dict[str, Any] = {
            "source": image,
            "device": self.device,
            "verbose": False,
        }
        if model_kind() == "instance" and payload.get("threshold") is not None:
            predict_args["conf"] = float(payload["threshold"])
        result = self._model.predict(**predict_args)[0]
        if model_kind() == "semantic":
            return self._semantic_annotations(result)
        return self._instance_annotations(result)

    def _semantic_annotations(self, result: Any) -> list[dict[str, Any]]:
        """Convert one semantic mask into per-class polygon annotations.

        Each class becomes its own connected components, and a component below the
        configured area floor is dropped as annotation noise.
        """

        import cv2
        import numpy as np

        class_map = result.semantic_mask.data
        array = _model_output_array(class_map)
        annotations: list[dict[str, Any]] = []
        for class_id in sorted(int(value) for value in np.unique(array)):
            label = self._names.get(class_id)
            if label not in labels_for_kind("semantic"):
                continue
            binary = (array == class_id).astype("uint8")
            component_count, components, stats, _ = cv2.connectedComponentsWithStats(
                binary, connectivity=8
            )
            for component_id in range(1, component_count):
                if int(stats[component_id, cv2.CC_STAT_AREA]) < self.min_component_area:
                    continue
                component = (components == component_id).astype("uint8")
                height, width = component.shape
                annotations.append(annotation_from_mask(label, component, width, height))
        return annotations

    def _instance_annotations(self, result: Any) -> list[dict[str, Any]]:
        """Convert per-instance masks into polygon annotations.

        A result carrying no masks or no boxes reports nothing, because an instance
        annotation needs both the outline and its class.
        """

        if result.masks is None or result.boxes is None:
            return []
        masks = result.masks.data
        array = _model_output_array(masks)
        classes = result.boxes.cls.detach().cpu().tolist()
        annotations: list[dict[str, Any]] = []
        for mask, class_id in zip(array, classes, strict=True):
            label = self._names.get(int(class_id))
            if label not in labels_for_kind("instance"):
                continue
            binary = (mask > 0).astype("uint8")
            if not binary.any():
                continue
            height, width = binary.shape
            annotations.append(annotation_from_mask(label, binary, width, height))
        return annotations


yolo26_backend_from_env: Callable[[], DetectorBackend] = _backend_factory_from_environment(
    "YOLO26_BACKEND",
    default="disabled",
    constructors={
        "ultralytics": UltralyticsBackend,
        "empty": EmptyBackend,
        "disabled": DisabledBackend,
    },
    invalid_value=lambda name: ValueError(f"unknown YOLO26_BACKEND value: {name}"),
)
