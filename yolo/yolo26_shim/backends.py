"""Lazy task-specific Ultralytics inference for the CVAT YOLO26 detector shim."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from common.io.file_hashes import sha256_file as _sha256_file
from yolo.cvat.cvat_shim_support import (
    backend_factory_from_environment as _backend_factory_from_environment,
)
from yolo.cvat.cvat_shim_support import decode_cvat_image as _decode_image
from yolo.cvat.cvat_shim_support import model_output_array as _model_output_array
from yolo.yolo26_shim.cvat import annotation_from_mask, labels_for_kind, model_kind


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
        self.model_file = os.environ.get("YOLO26_MODEL_FILE", "best.pt")
        self.metadata_file = os.environ.get("YOLO26_METADATA_FILE", "model.json")
        self.device = os.environ.get("YOLO26_DEVICE", "cuda")
        self.min_component_area = int(os.environ.get("YOLO26_MIN_COMPONENT_AREA_PX", "256"))
        self._lock = threading.Lock()
        self._loaded = False
        self._model: Any = None
        self._names: dict[int, str] = {}

    def _load(self) -> None:
        """Load the checkpoint once, after reading and checking its provenance.

        The readiness flag is checked again inside the lock, so a second caller that
        was already waiting does not load the checkpoint a second time.
        """

        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            metadata = self._load_metadata()
            model_path = self.model_dir / self.model_file
            if not model_path.is_file():
                raise FileNotFoundError(f"missing YOLO26 checkpoint: {model_path}")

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
            self._validate_metadata(metadata, model_path, names)
            self._model = model
            self._names = names
            self._loaded = True

    def _load_metadata(self) -> dict[str, Any]:
        """Read the staged checkpoint's provenance document.

        A checkpoint with no provenance is refused, because the deployment must be able
        to say which training run produced the weights it is serving.

        Returns:
            The provenance fields.

        Raises:
            FileNotFoundError: If the provenance document is absent.
            ValueError: If it is not a JSON object.
        """

        path = self.model_dir / self.metadata_file
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise FileNotFoundError(f"missing model provenance: {path}") from error
        if not isinstance(payload, dict):
            raise ValueError("model provenance must be a JSON object")
        return payload

    def _validate_metadata(
        self, metadata: Mapping[str, Any], model_path: Path, names: Mapping[int, str]
    ) -> None:
        """Require provenance to match the selected service and staged checkpoint.

        Args:
            metadata: Parsed ``model.json`` provenance.
            model_path: Staged checkpoint whose name and digest must match the provenance.
            names: Class names loaded from the checkpoint.

        Raises:
            OSError: If the checkpoint cannot be read for digest calculation.
            ValueError: If the provenance, labels, or checkpoint digest do not match.
        """

        if metadata.get("model_family") != "YOLO26":
            raise ValueError("model provenance must declare model_family=YOLO26")
        if metadata.get("model_role") != model_kind():
            raise ValueError("model provenance role does not match this detector service")
        if metadata.get("checkpoint") != model_path.name:
            raise ValueError("model provenance checkpoint name does not match the staged file")
        metadata_labels = tuple(metadata.get("labels", ()))
        if metadata_labels != labels_for_kind():
            raise ValueError(
                "model provenance labels do not match the fixed detector contract"
            )
        if not set(metadata_labels).issubset(set(names.values())):
            raise ValueError("checkpoint labels do not match the model provenance")
        digest = metadata.get("checkpoint_sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("model provenance needs a SHA-256 checkpoint digest")
        if _sha256_file(model_path) != digest.lower():
            raise ValueError("staged checkpoint does not match its provenance digest")

    def preload(self) -> None:
        """Load and validate the checkpoint at startup when requested."""
        self._load()

    def invoke(self, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Predict semantic components or instance masks for one encoded CVAT image."""
        self._load()
        image = _decode_image(payload)
        # Ultralytics 8.4.142, 8.4.208, and 8.4.228 changed these defaults to external NMS on
        # the one-to-many head, an IoU of 0.5, 1,000 detections, and full-size masks. Keep the
        # 8.4.121 behavior: the one-to-one head, IoU 0.7, 300 detections, and inference-size
        # masks.
        predict_args: dict[str, Any] = {
            "source": image,
            "device": self.device,
            "verbose": False,
            "nms": False,
            "iou": 0.7,
            "max_det": 300,
            "retina_masks": False,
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
