from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from pypdf import PdfReader  # pyright: ignore[reportMissingImports]


@dataclass(frozen=True)
class PdfPageText:
    source_path: str
    page_number: int  # 1-based
    text: str


@dataclass(frozen=True)
class PdfDocumentMeta:
    source_path: str
    title: str | None
    authors: list[str] | None
    year: int | None
    language: str | None


def extract_pdf_metadata(pdf_path: str | Path) -> PdfDocumentMeta:
    path = Path(pdf_path)
    try:
        reader = PdfReader(str(path), strict=False)
    except TypeError:
        reader = PdfReader(str(path))

    try:
        meta = reader.metadata
    except Exception:
        meta = None

    title = None
    author = None
    creation_date = None

    if meta is not None:
        # Prefer raw dictionary values to avoid pypdf trying to parse
        # malformed dates from metadata.
        title = meta.get("/Title") or getattr(meta, "title", None)
        author = meta.get("/Author") or getattr(meta, "author", None)
        creation_date = meta.get("/CreationDate")

    title_str = str(title).strip() if title else None
    author_str = str(author).strip() if author else None

    authors_list: list[str] | None = None
    if author_str:
        if ";" in author_str:
            parts = [p.strip() for p in author_str.split(";")]
            authors_list = [p for p in parts if p]
        else:
            authors_list = [author_str]

    year = None
    creation_str = str(creation_date) if creation_date else ""
    match = re.search(r"\b(19\d{2}|20\d{2})\b", creation_str)
    if match:
        year = int(match.group(1))
    else:
        filename_match = re.search(r"\b(19\d{2}|20\d{2})\b", path.name)
        if filename_match:
            year = int(filename_match.group(1))

    return PdfDocumentMeta(
        source_path=str(path.as_posix()),
        title=title_str,
        authors=authors_list,
        year=year,
        language=None,
    )


def extract_pdf_pages(pdf_path: str | Path) -> list[PdfPageText]:
    path = Path(pdf_path)
    try:
        reader = PdfReader(str(path), strict=False)
    except TypeError:
        reader = PdfReader(str(path))

    pages: list[PdfPageText] = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append(
            PdfPageText(
                source_path=str(path.as_posix()),
                page_number=i,
                text=text,
            )
        )
    return pages


def iter_pdf_files(root: str | Path) -> Iterable[Path]:
    root_path = Path(root)
    pdfs = list(root_path.rglob("*.pdf")) + list(root_path.rglob("*.PDF"))
    for path in sorted(set(pdfs)):
        if "__MACOSX" in path.parts:
            continue
        if path.name.startswith("._"):
            continue
        yield path
