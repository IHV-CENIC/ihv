from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


_UUID_NAMESPACE = uuid.UUID("7c8a3a5e-6f1d-4d87-a269-2d2c4c88a7d5")


@dataclass(frozen=True)
class PageRecord:
    source_path: str
    page_number: int  # 1-based
    text: str
    title: str | None = None
    authors: list[str] | None = None
    year: int | None = None
    language: str | None = None


@dataclass(frozen=True)
class CodeSymbolRecord:
    """Record for a code symbol (function/class/method)."""

    source_path: str
    language: str
    module: str
    symbol_name: str
    symbol_type: str  # "function", "class", "method"
    line_start: int
    line_end: int
    text: str
    repo_path: str | None = None


@dataclass(frozen=True)
class ImageTextChunk:
    """Record for text extracted from an image."""

    source_path: str
    text: str  # Combined OCR text and caption
    width: int
    height: int
    format: str
    image_url: str | None = None  # Optional URL/path reference


@dataclass(frozen=True)
class ChunkRecord:
    chunk_id: str
    doc_id: str
    chunk_index: int
    source_path: str
    title: str
    authors: list[str] | None
    year: int | None
    language: str | None
    page_start: int
    page_end: int
    last_modified: str
    text: str


@dataclass(frozen=True)
class _Segment:
    page_number: int
    text: str
    tokens: int


def normalize_source_path(source_path: str) -> str:
    normalized = source_path.replace("\\", "/").strip()
    if normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def doc_id_for_source_path(source_path: str) -> str:
    normalized = normalize_source_path(source_path)
    return str(uuid.uuid5(_UUID_NAMESPACE, f"doc:{normalized}"))


def chunk_id_for_doc(doc_id: str, chunk_index: int) -> str:
    return str(uuid.uuid5(_UUID_NAMESPACE, f"chunk:{doc_id}:{chunk_index}"))


def chunk_id_for_doc_kind(doc_id: str, *, kind: str, chunk_index: int) -> str:
    safe_kind = (kind or "chunk").strip() or "chunk"
    return str(
        uuid.uuid5(
            _UUID_NAMESPACE,
            f"chunk:{safe_kind}:{doc_id}:{chunk_index}",
        )
    )


def estimate_tokens(text: str) -> int:
    return len(text.split())


def split_into_segments(page_text: str, page_number: int) -> list[_Segment]:
    raw_parts = page_text.replace("\r\n", "\n").split("\n\n")
    segments: list[_Segment] = []
    for part in raw_parts:
        cleaned = " ".join(part.split())
        if cleaned:
            segments.append(
                _Segment(
                    page_number=page_number,
                    text=cleaned,
                    tokens=estimate_tokens(cleaned),
                )
            )
    return segments


def chunk_pages(
    pages: Iterable[PageRecord],
    *,
    target_tokens: int,
    overlap_tokens: int,
    title: str,
    authors: list[str] | None = None,
    year: int | None = None,
    language: str | None = None,
    last_modified: str,
    chunk_id_kind: str = "chunk",
) -> list[ChunkRecord]:
    pages_list = list(pages)
    if not pages_list:
        return []

    source_path = normalize_source_path(pages_list[0].source_path)
    doc_id = doc_id_for_source_path(source_path)

    segments: list[_Segment] = []
    for page in pages_list:
        segments.extend(split_into_segments(page.text, page.page_number))

    if not segments:
        return []

    chunks: list[ChunkRecord] = []
    chunk_segments: list[_Segment] = []
    chunk_tokens = 0
    chunk_index = 0

    def flush_chunk() -> list[_Segment]:
        nonlocal chunk_index
        nonlocal chunk_tokens

        if not chunk_segments:
            return []

        chunk_text = "\n\n".join(seg.text for seg in chunk_segments)
        page_start = min(seg.page_number for seg in chunk_segments)
        page_end = max(seg.page_number for seg in chunk_segments)

        chunks.append(
            ChunkRecord(
                chunk_id=chunk_id_for_doc_kind(
                    doc_id,
                    kind=chunk_id_kind,
                    chunk_index=chunk_index,
                ),
                doc_id=doc_id,
                chunk_index=chunk_index,
                source_path=source_path,
                title=title,
                authors=authors,
                year=year,
                language=language,
                page_start=page_start,
                page_end=page_end,
                last_modified=last_modified,
                text=chunk_text,
            )
        )
        chunk_index += 1

        if overlap_tokens <= 0:
            return []

        carried: list[_Segment] = []
        carried_tokens = 0
        for seg in reversed(chunk_segments):
            if carried_tokens + seg.tokens > overlap_tokens and carried:
                break
            carried.append(seg)
            carried_tokens += seg.tokens

        chunk_tokens = sum(seg.tokens for seg in carried)

        return list(reversed(carried))

    for seg in segments:
        if not chunk_segments:
            chunk_segments.append(seg)
            chunk_tokens = seg.tokens
            continue

        if chunk_tokens + seg.tokens > target_tokens:
            chunk_segments = flush_chunk()

        chunk_segments.append(seg)
        chunk_tokens += seg.tokens

    flush_chunk()
    return chunks


def iso_utc_from_mtime(mtime_seconds: float) -> str:
    return datetime.fromtimestamp(mtime_seconds, tz=timezone.utc).isoformat()


def title_from_source_path(source_path: str) -> str:
    return Path(source_path).name


def chunk_code_symbols(
    symbols: Iterable[CodeSymbolRecord],
    *,
    last_modified: str,
    chunk_id_kind: str = "code",
) -> list[ChunkRecord]:
    """
    Convert code symbols to chunk records.

    Each symbol becomes its own chunk with metadata preserved.
    """
    symbols_list = list(symbols)
    if not symbols_list:
        return []

    source_path = normalize_source_path(symbols_list[0].source_path)
    doc_id = doc_id_for_source_path(source_path)

    chunks: list[ChunkRecord] = []
    for chunk_index, symbol in enumerate(symbols_list):
        chunk_id = chunk_id_for_doc_kind(
            doc_id,
            kind=chunk_id_kind,
            chunk_index=chunk_index,
        )

        # For code symbols, page_start/page_end represent line numbers
        symbol_title = (
            f"{symbol.module}.{symbol.symbol_name}"
            if symbol.module
            else symbol.symbol_name
        )
        chunks.append(
            ChunkRecord(
                chunk_id=chunk_id,
                doc_id=doc_id,
                chunk_index=chunk_index,
                source_path=source_path,
                title=symbol_title,
                authors=None,
                year=None,
                language=symbol.language,
                page_start=symbol.line_start,
                page_end=symbol.line_end,
                last_modified=last_modified,
                text=symbol.text,
            )
        )

    return chunks


def chunk_images(
    images: Iterable[ImageTextChunk],
    *,
    last_modified: str,
    chunk_id_kind: str = "image",
) -> list[ChunkRecord]:
    """
    Convert image text records to chunk records.

    Each image becomes its own chunk with the extracted/generated text.
    """
    images_list = list(images)
    if not images_list:
        return []

    source_path = normalize_source_path(images_list[0].source_path)
    doc_id = doc_id_for_source_path(source_path)

    chunks: list[ChunkRecord] = []
    for chunk_index, img in enumerate(images_list):
        chunk_id = chunk_id_for_doc_kind(
            doc_id,
            kind=chunk_id_kind,
            chunk_index=chunk_index,
        )

        title = Path(img.source_path).name

        chunks.append(
            ChunkRecord(
                chunk_id=chunk_id,
                doc_id=doc_id,
                chunk_index=chunk_index,
                source_path=source_path,
                title=title,
                authors=None,
                year=None,
                language=None,
                page_start=1,  # Images don't have pages
                page_end=1,
                last_modified=last_modified,
                text=img.text,
            )
        )

    return chunks
