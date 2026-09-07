"""Inference backends for the CVAT SAM3 shim."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from yolo.cvat_shim_support import (
    backend_factory_from_environment as _backend_factory_from_environment,
)
from yolo.cvat_shim_support import decode_cvat_image as _decode_image
from yolo.cvat_shim_support import model_output_array as _model_output_array
from yolo.sam3_shim.cvat import normalize_first_box, normalize_points, shape_from_mask


class SegmentationBackend(Protocol):
    """Protocol implemented by one CVAT interactor inference backend."""

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Return a CVAT interactor response."""


class DisabledBackend:
    """Backend that fails clearly when SAM3 is intentionally unavailable."""

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Refuse every request, naming the setting that enables the real backend."""

        raise RuntimeError(
            "SAM3 backend is disabled. Set SAM3_BACKEND=sam3 and provide model dependencies."
        )


class EmptyBackend:
    """No-op backend useful for compatibility tests without model loading."""

    def invoke(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Return no shapes, which lets the deployment answer without a model."""

        return {"shapes": []}


class Sam3TrackerBackend:
    """Lazy SAM3 tracker backend using the mirrored Hugging Face model directory."""

    def __init__(self) -> None:
        """Read the model location and device, deferring the model load itself.

        Loading is deferred so the container becomes ready without waiting for a model
        the first request may never need.
        """

        self.model_dir = os.environ.get("SAM3_MODEL_DIR", "/models/sam3")
        self.device_name = os.environ.get("SAM3_DEVICE", "cpu")
        self._lock = threading.Lock()
        self._loaded = False
        self._model = None
        self._processor = None
        self._torch = None

    def _load(self) -> None:
        """Load the model once, even when several requests arrive together.

        The readiness flag is checked again inside the lock, so a second caller that
        was already waiting does not load the model a second time.
        """

        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return

            import torch  # type: ignore[import-not-found]
            from transformers import Sam3TrackerModel, Sam3TrackerProcessor  # type: ignore[import-not-found]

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


sam3_backend_from_env: Callable[[], SegmentationBackend] = _backend_factory_from_environment(
    "SAM3_BACKEND",
    default="sam3",
    constructors={
        "sam3": Sam3TrackerBackend,
        "empty": EmptyBackend,
        "disabled": DisabledBackend,
    },
    invalid_value=lambda name: RuntimeError(f"Unknown SAM3_BACKEND value: {name}"),
)


def _extract_scores(outputs: object) -> list[float]:
    """Read the mask confidence scores under whichever name the model version uses.

    Two model releases name the same tensor differently, so both are tried and an
    output carrying neither reports no scores rather than failing.
    """

    for name in ("iou_scores", "pred_iou_scores"):
        scores = getattr(outputs, name, None)
        if scores is not None:
            flat = scores.detach().cpu().reshape(-1).tolist()
            return [float(value) for value in flat]
    return []


def _masks_to_response(masks: object, scores: list[float]) -> dict[str, Any]:
    """Convert the predicted masks into the shape list CVAT expects.

    The model returns two, three, or more dimensions depending on how many prompts it
    was given, so the array is reshaped to one mask per row first.

    Args:
        masks: Predicted mask tensor.
        scores: Confidence score per mask, when the model reported any.

    Returns:
        The CVAT shape response.
    """

    array = _model_output_array(masks)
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
