"""Inference backends for the CVAT SAM3 shim."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Mapping
from types import SimpleNamespace
from typing import Any, Protocol

from vision.cvat.cvat_shim import (
    backend_factory_from_environment as _backend_factory_from_environment,
)
from vision.cvat.cvat_shim import decode_cvat_image as _decode_image
from vision.cvat.cvat_shim import model_output_array as _model_output_array
from vision.sam3_shim.cvat import normalize_first_box, normalize_points, shape_from_mask

# Concept queries post-processed at once. Each kept mask is upsampled to the full photo, and
# a 5280 by 3956 drone photo with 90 kept masks needed 7 GiB of float32 on a 10.6 GiB GPU.
CONCEPT_CHUNK = 8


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
        self._lock = threading.RLock()
        self._loaded = False
        self._model = None
        self._processor = None
        self._torch = None
        self._concept_model = None
        self._concept_processor = None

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
            # transformers 5.25.0 and later fetch Hub kernels by default. Load only the mirror.
            model = Sam3TrackerModel.from_pretrained(self.model_dir, use_kernels=False)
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
        """Segment one example or find matching instances with a label text prompt."""
        prompt = _text_prompt(payload.get("text_prompts"))
        image = _decode_image(payload)
        pos_points = normalize_points(payload.get("pos_points"))
        neg_points = normalize_points(payload.get("neg_points"))
        box = normalize_first_box(payload.get("obj_bbox"))
        if not prompt and not pos_points and not neg_points and not box:
            return {"shapes": []}

        # Requests share model placement. Hold the lock through inference so one
        # annotator cannot move another annotator's active model off the GPU.
        with self._lock:
            self._load()
            if prompt:
                if pos_points:
                    masks, _ = self._predict_masks(image, pos_points, neg_points, box)
                    box = _example_box(masks)
                    if box is None:
                        return {"shapes": []}
                elif neg_points:
                    raise ValueError(
                        "A text prompt with negative clicks needs a positive example"
                    )
                return self._predict_concepts(image, prompt, box)
            masks, scores = self._predict_masks(image, pos_points, neg_points, box)
            return _masks_to_response(masks, scores)

    def _predict_masks(
        self,
        image: Any,
        pos_points: list[list[float]],
        neg_points: list[list[float]],
        box: list[float] | None,
    ) -> tuple[Any, list[float]]:
        """Run the existing single-object tracker to segment the clicked example."""
        assert self._model is not None
        assert self._processor is not None
        assert self._torch is not None
        if self._concept_model is not None:
            self._concept_model.to("cpu")
        self._model.to(self.device_name)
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
            outputs.pred_masks.cpu(), inputs["original_sizes"]
        )[0]
        return masks, _extract_scores(outputs)

    def _predict_concepts(
        self, image: Any, prompt: str, box: list[float] | None
    ) -> dict[str, Any]:
        """Find separate instances with text and an optional visual example box."""
        assert self._model is not None
        assert self._torch is not None
        # Keep only the active model on the GPU within the existing memory limit.
        self._model.to("cpu")
        if self._concept_model is None:
            from transformers import Sam3Model, Sam3Processor

            model = Sam3Model.from_pretrained(self.model_dir, use_kernels=False)
            processor = Sam3Processor.from_pretrained(self.model_dir)
            model.eval()
            self._concept_model = model
            self._concept_processor = processor
        assert self._concept_processor is not None
        self._concept_model.to(self.device_name)
        kwargs: dict[str, Any] = {"images": image, "text": prompt, "return_tensors": "pt"}
        if box:
            kwargs.update(input_boxes=[[box]], input_boxes_labels=[[1]])
        inputs = self._concept_processor(**kwargs).to(self._concept_model.device)
        with self._torch.no_grad():
            outputs = self._concept_model(**inputs)
        target_sizes = inputs["original_sizes"].tolist()
        shapes: list[dict[str, Any]] = []
        # Post-processing scores, thresholds, and resizes each query on its own, so chunks of
        # the query axis give the same instances as one call with less GPU memory.
        for start in range(0, outputs.pred_logits.shape[1], CONCEPT_CHUNK):
            queries = slice(start, start + CONCEPT_CHUNK)
            chunk = SimpleNamespace(
                pred_logits=outputs.pred_logits[:, queries],
                pred_boxes=outputs.pred_boxes[:, queries],
                pred_masks=outputs.pred_masks[:, queries],
                presence_logits=outputs.presence_logits,
            )
            result = self._concept_processor.post_process_instance_segmentation(
                chunk, threshold=0.05, mask_threshold=0.5, target_sizes=target_sizes
            )[0]
            scores = _model_output_array(result["scores"]).reshape(-1).tolist()
            shapes.extend(_masks_to_response(result["masks"], scores)["shapes"])
        return {"shapes": shapes}


def _text_prompt(value: object) -> str | None:
    """Accept one task label and reject malformed prompts before model loading."""
    if value is None or value == []:
        return None
    if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], str):
        raise ValueError("text_prompts must contain one label name")
    prompt = value[0].strip()
    if not prompt or len(prompt) > 256:
        raise ValueError("The label text prompt must contain 1 to 256 characters")
    return prompt


def _example_box(masks: object) -> list[float] | None:
    """Convert the clicked object's mask into a box for concept inference."""
    import numpy as np

    array = _model_output_array(masks)
    if array.size == 0:
        return None
    array = array.reshape(-1, array.shape[-2], array.shape[-1])
    ys, xs = np.nonzero(np.any(array > 0, axis=0))
    if not len(xs):
        return None
    return [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]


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
    """Read the tracker's mask confidence scores.

    An output without `iou_scores` reports no scores rather than failing.
    """

    scores = getattr(outputs, "iou_scores", None)
    if scores is None:
        return []
    return [float(value) for value in scores.detach().cpu().reshape(-1).tolist()]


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
            shape_from_mask(binary.reshape(-1), width, height, confidence=confidence)
        )

    return {"shapes": shapes}
