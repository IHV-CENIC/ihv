"""Regression coverage for CVAT protocol helpers shared by direct model shims."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import pytest
from PIL import Image

from vision.cvat.cvat_shim_support import decode_cvat_image, model_output_array


def test_decode_cvat_image_normalizes_a_base64_payload_to_rgb() -> None:
    """Decode CVAT request images once for both model-specific inference backends."""

    payload_bytes = io.BytesIO()
    Image.new("L", (2, 1), color=127).save(payload_bytes, format="PNG")

    image = decode_cvat_image(
        {"image": base64.b64encode(payload_bytes.getvalue()).decode("ascii")}
    )

    assert image.mode == "RGB"
    assert image.size == (2, 1)


def test_decode_cvat_image_rejects_missing_or_empty_payload_images() -> None:
    """Preserve the model backends' established request-validation message."""

    for payload in ({}, {"image": ""}, {"image": 7}):
        with pytest.raises(
            ValueError,
            match="payload.image must be a non-empty base64 string",
        ):
            decode_cvat_image(payload)


def test_model_output_array_normalizes_tensors_and_array_like_values() -> None:
    """Detach tensor outputs in order while retaining the array-like fallback."""

    converted = object()
    calls: list[str] = []

    class TensorOutput:
        """Record the conversion chain exposed by Torch-style tensor outputs."""

        def detach(self) -> "TensorOutput":
            calls.append("detach")
            return self

        def cpu(self) -> "TensorOutput":
            calls.append("cpu")
            return self

        def numpy(self) -> object:
            calls.append("numpy")
            return converted

    assert model_output_array(TensorOutput()) is converted
    assert calls == ["detach", "cpu", "numpy"]

    array = model_output_array([[1, 2], [3, 4]])
    assert array.shape == (2, 2)
    assert array.tolist() == [[1, 2], [3, 4]]


def test_model_backends_import_canonical_request_and_output_normalizers() -> None:
    """Prevent duplicate image decoders and tensor conversions from returning."""

    for source_path in (
        "vision/sam3_shim/backends.py",
        "vision/yolo26_shim/backends.py",
    ):
        source = Path(source_path).read_text(encoding="utf-8")
        assert "def _decode_image" not in source
        assert "decode_cvat_image as _decode_image" in source
        assert "model_output_array as _model_output_array" in source
        assert "detach().cpu().numpy()" not in source
