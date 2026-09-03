"""Regression tests for defensive PDF page extraction."""

from __future__ import annotations

import logging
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
