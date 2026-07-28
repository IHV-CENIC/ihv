"""Regression coverage for CVAT protocol helpers shared by direct model shims."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import pytest
from PIL import Image

from yolo.cvat_shim_support import decode_cvat_image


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


def test_model_backends_import_the_canonical_cvat_image_decoder() -> None:
    """Prevent the duplicate model-local base64 decoders from returning."""

    for source_path in (
        "yolo/sam3_shim/backends.py",
        "yolo/yolo26_shim/backends.py",
    ):
        source = Path(source_path).read_text(encoding="utf-8")
        assert "def _decode_image" not in source
        assert "decode_cvat_image as _decode_image" in source
