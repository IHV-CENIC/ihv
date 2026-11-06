"""Regression tests for defensive PDF page extraction."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.errors import PdfReadError
import subprocess
from types import SimpleNamespace

from ihv import pdf_extract


class _Page:
    """Provide a small page double with configurable extraction behavior."""

    def __init__(self, result: str | Exception) -> None:
        self._result = result

    def extract_text(self) -> str:
        """Return configured text or raise the configured extraction error."""
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def test_extract_pdf_pages_keeps_usable_pages_after_one_malformed_page(
    monkeypatch,
    caplog,
) -> None:
    """Keep later page text when one malformed font dictionary breaks extraction."""
    reader = SimpleNamespace(
        pages=[
            _Page(KeyError("/DescendantFonts")),
            _Page("usable text"),
        ],
    )
    monkeypatch.setattr(pdf_extract, "PdfReader", lambda *_args, **_kwargs: reader)

    with caplog.at_level(logging.WARNING, logger=pdf_extract.__name__):
        pages = pdf_extract.extract_pdf_pages("malformed-font.pdf")

    assert [page.text for page in pages] == ["", "usable text"]
    assert [page.page_number for page in pages] == [1, 2]
    assert "KeyError: '/DescendantFonts'" in caplog.text
    assert "page 1" in caplog.text


def test_extract_pdf_pages_replaces_invalid_unicode_surrogates(monkeypatch) -> None:
    """Keep tokenizer-safe page text when a malformed character map emits surrogates."""
    reader = SimpleNamespace(pages=[_Page("before\udd52middle\ud800after")])
    monkeypatch.setattr(pdf_extract, "PdfReader", lambda *_args, **_kwargs: reader)

    pages = pdf_extract.extract_pdf_pages("malformed-character-map.pdf")

    assert [page.text for page in pages] == ["before\ufffdmiddle\ufffdafter"]


def test_extract_pdf_pages_uses_poppler_only_for_failed_page(monkeypatch) -> None:
    """Recover the failed page without changing healthy parser output."""
    reader = SimpleNamespace(
        pages=[_Page(KeyError("/DescendantFonts")), _Page("  original page two\n")]
    )
    monkeypatch.setattr(pdf_extract, "PdfReader", lambda *_args, **_kwargs: reader)
    commands = []

    def run(command, **kwargs):
        commands.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, b"Recovered page one\n\f", b"")

    monkeypatch.setattr(subprocess, "run", run)
    pages = pdf_extract.extract_pdf_pages("malformed-font.pdf")

    assert [page.text for page in pages] == ["Recovered page one", "  original page two\n"]
    assert [page.page_number for page in pages] == [1, 2]
    assert all(page.source_path == "malformed-font.pdf" for page in pages)
    assert len(commands) == 1
    command, options = commands[0]
    assert command[:6] == ["pdftotext", "-f", "1", "-l", "1", "-layout"]
    assert command[-1] == "-"
    assert options == {"capture_output": True, "check": True, "timeout": 20}


def test_extract_pdf_pages_bounds_failed_fallback_and_keeps_later_page(
    monkeypatch, caplog
) -> None:
    """Keep later pages when the bounded parser fallback times out."""
    reader = SimpleNamespace(pages=[_Page(KeyError("/DescendantFonts")), _Page("later page")])
    monkeypatch.setattr(pdf_extract, "PdfReader", lambda *_args, **_kwargs: reader)

    def run(command, **_kwargs):
        raise subprocess.TimeoutExpired(command, 20)

    monkeypatch.setattr(subprocess, "run", run)
    with caplog.at_level(logging.WARNING, logger=pdf_extract.__name__):
        pages = pdf_extract.extract_pdf_pages("malformed-font.pdf")

    assert [page.text for page in pages] == ["", "later page"]
    assert "TimeoutExpired" in caplog.text
    assert "KeyError: '/DescendantFonts'" in caplog.text


def test_extract_pdf_pages_leaves_image_only_pages_empty(monkeypatch) -> None:
    """Keep empty image-only pages out of automatic OCR and preserve healthy text."""
    reader = SimpleNamespace(pages=[_Page(""), _Page("healthy text")])
    monkeypatch.setattr(pdf_extract, "PdfReader", lambda *_args, **_kwargs: reader)

    def run(*_args, **_kwargs):
        raise AssertionError("Image-only pages must not start a parser fallback")

    monkeypatch.setattr(subprocess, "run", run)
    assert [p.text for p in pdf_extract.extract_pdf_pages("scan.pdf")] == [
        "",
        "healthy text",
    ]


def test_real_pdf_keeps_metadata_and_blank_page(tmp_path: Path) -> None:
    """Read metadata and page numbering through the supported parser library."""

    path = tmp_path / "reviewed.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=144, height=144)
    writer.add_metadata(
        {"/Title": "Reviewed source", "/Author": "A; B", "/CreationDate": "D:2017"}
    )
    writer.write(path)
    metadata = pdf_extract.extract_pdf_metadata(path)
    assert metadata.title == "Reviewed source"
    assert metadata.authors == ["A", "B"]
    assert metadata.year == 2017
    assert metadata.language is None
    assert metadata.source_path == path.as_posix()
    assert pdf_extract.extract_pdf_pages(path) == [
        pdf_extract.PdfPageText(path.as_posix(), 1, "")
    ]


@pytest.mark.parametrize(
    "extract", [pdf_extract.extract_pdf_metadata, pdf_extract.extract_pdf_pages]
)
def test_rejected_pdf_constructor_errors_propagate(extract, tmp_path: Path) -> None:
    """Reject an empty source before metadata defaults or per-page recovery."""

    path = tmp_path / "empty.pdf"
    path.write_bytes(b"")
    with pytest.raises(PdfReadError, match="Cannot read an empty file"):
        extract(path)
