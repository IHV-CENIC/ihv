"""Regression coverage for optional MCP image-extraction dependencies."""

from __future__ import annotations

from pathlib import Path

import pytest

from ihv import image_extract


def test_image_operations_keep_their_pillow_dependency_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every public image operation fails through the shared Pillow guard when unavailable."""

    monkeypatch.setattr(image_extract, "Image", None)
    monkeypatch.setattr(image_extract, "pytesseract", object())
    monkeypatch.setattr(image_extract, "BlipProcessor", object())
    monkeypatch.setattr(image_extract, "BlipForConditionalGeneration", object())
    monkeypatch.setattr(image_extract, "torch", object())

    for operation in (
        image_extract.extract_image_metadata,
        image_extract.extract_ocr_text,
        image_extract.generate_caption_local,
        image_extract.image_to_base64,
    ):
        with pytest.raises(ImportError, match=r"PIL \(Pillow\) is required"):
            operation(Path("missing.jpg"))


def test_combined_extractor_skips_unavailable_ocr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The combined indexer record retains metadata when optional OCR cannot load."""

    metadata = image_extract.ImageMetadata(
        source_path="images/row.jpg",
        width=640,
        height=480,
        format="JPEG",
        mode="RGB",
    )

    def raise_missing_ocr(_path: str | Path) -> str:
        """Model the optional OCR dependency not being installed."""

        raise ImportError("pytesseract unavailable")

    monkeypatch.setattr(image_extract, "extract_image_metadata", lambda _path: metadata)
    monkeypatch.setattr(image_extract, "extract_ocr_text", raise_missing_ocr)

    record = image_extract.extract_image_text("images/row.jpg", use_ocr=True)

    assert record == image_extract.ImageTextRecord(
        source_path="images/row.jpg",
        ocr_text=None,
        caption=None,
        width=640,
        height=480,
        format="JPEG",
    )


def test_image_module_keeps_one_pillow_availability_branch() -> None:
    """Prevent per-operation optional-backend checks from returning."""

    source = Path(image_extract.__file__).read_text(encoding="utf-8")

    assert source.count("if Image is None") == 1
    assert source.count("_require_pillow(") == 5
