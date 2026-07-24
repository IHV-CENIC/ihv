"""Inference backends for the CVAT SAM3 shim."""

from __future__ import annotations

import base64
import io
import os
import threading
from collections.abc import Mapping
from typing import Any, Protocol

from yolo.sam3_shim.cvat import normalize_first_box, normalize_points, shape_from_mask


class SegmentationBackend(Protocol):
    """Protocol implemented by one CVAT interactor inference backend."""

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Return a CVAT interactor response."""


class DisabledBackend:
    """Backend that fails clearly when SAM3 is intentionally unavailable."""

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        raise RuntimeError(
            "SAM3 backend is disabled. Set SAM3_BACKEND=sam3 and provide model dependencies."
        )


class EmptyBackend:
    """No-op backend useful for compatibility tests without model loading."""

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return {"shapes": []}


class Sam3TrackerBackend:
    """Lazy SAM3 tracker backend using the mirrored Hugging Face model directory."""

    def __init__(self) -> None:
        self.model_dir = os.environ.get("SAM3_MODEL_DIR", "/models/sam3")
        self.device_name = os.environ.get("SAM3_DEVICE", "cpu")
        self._lock = threading.Lock()
        self._loaded = False
        self._model = None
        self._processor = None
        self._torch = None

    def _load(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return

            import torch
            from transformers import Sam3TrackerModel, Sam3TrackerProcessor

            device = torch.device(self.device_name)
            model = Sam3TrackerModel.from_pretrained(self.model_dir)
            model.to(device)
            model.eval()

            self._torch = torch
            self._model = model
            self._processor = Sam3TrackerProcessor.from_pretrained(self.model_dir)
            self._loaded = True

    def preload(self) -> None:
        """Load model weights during process startup when requested."""
        self._load()

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Segment the payload image from a CVAT point or rectangle prompt."""
        self._load()
        assert self._model is not None
        assert self._processor is not None
        assert self._torch is not None

        image = _decode_image(payload)
        pos_points = normalize_points(payload.get("pos_points"))
        neg_points = normalize_points(payload.get("neg_points"))
        box = normalize_first_box(payload.get("obj_bbox"))

        if payload.get("text_prompts"):
            raise ValueError("text_prompts are not supported by the SAM3 tracker shim yet")
        if not pos_points and not neg_points and not box:
            return {"shapes": []}

        processor_kwargs: dict[str, Any] = {"images": image, "return_tensors": "pt"}
        if pos_points or neg_points:
            points = pos_points + neg_points
            labels = [1] * len(pos_points) + [0] * len(neg_points)
            processor_kwargs["input_points"] = [[points]]
            processor_kwargs["input_labels"] = [[labels]]
        elif box:
            processor_kwargs["input_boxes"] = [[box]]

        inputs = self._processor(**processor_kwargs).to(self._model.device)
        with self._torch.no_grad():
            outputs = self._model(**inputs, multimask_output=False)

        masks = self._processor.post_process_masks(
            outputs.pred_masks.cpu(),
            inputs["original_sizes"],
        )[0]
        scores = _extract_scores(outputs)
        return _masks_to_response(masks, scores)


def backend_from_env() -> SegmentationBackend:
    """Choose the configured inference backend."""
    name = os.environ.get("SAM3_BACKEND", "sam3").strip().lower()
    if name == "sam3":
        return Sam3TrackerBackend()
    if name == "empty":
        return EmptyBackend()
    if name == "disabled":
        return DisabledBackend()
    raise RuntimeError(f"Unknown SAM3_BACKEND value: {name}")


def _decode_image(payload: Mapping[str, Any]):
    from PIL import Image

    encoded = payload.get("image")
    if not isinstance(encoded, str) or not encoded:
        raise ValueError("payload.image must be a non-empty base64 string")
    return Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")


def _extract_scores(outputs: object) -> list[float]:
    for name in ("iou_scores", "pred_iou_scores"):
        scores = getattr(outputs, name, None)
        if scores is not None:
            flat = scores.detach().cpu().reshape(-1).tolist()
            return [float(value) for value in flat]
    return []


def _masks_to_response(masks: object, scores: list[float]) -> dict[str, Any]:
    import numpy as np

    array = masks.detach().cpu().numpy() if hasattr(masks, "detach") else np.asarray(masks)
    if array.ndim == 2:
        array = array.reshape(1, array.shape[0], array.shape[1])
    elif array.ndim > 3:
        array = array.reshape(-1, array.shape[-2], array.shape[-1])

    shapes = []
    for index, mask in enumerate(array):
        binary = (mask > 0).astype("uint8")
        height, width = binary.shape
        confidence = scores[index] if index < len(scores) else None
        shapes.append(
            shape_from_mask(binary.reshape(-1).tolist(), width, height, confidence=confidence)
        )

    return {"shapes": shapes}
