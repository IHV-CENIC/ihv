from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from ihv.chunking import (
    PageRecord,
    chunk_pages,
    iso_utc_from_mtime,
    title_from_source_path,
)
from ihv.pdf_extract import (
    extract_pdf_metadata,
    extract_pdf_pages,
    iter_pdf_files,
)


def _ensure_collection(
    client: QdrantClient,
    *,
    collection: str,
    vector_size: int,
    distance: Distance = Distance.COSINE,
) -> None:
    try:
        client.get_collection(collection)
        return
    except Exception:
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(
                size=vector_size,
                distance=distance,
            ),
        )


def _delete_doc_points(
    client: QdrantClient,
    *,
    collection: str,
    doc_id: str,
) -> None:
    client.delete(
        collection_name=collection,
        points_selector=Filter(
            must=[
                FieldCondition(
                    key="doc_id",
                    match=MatchValue(value=doc_id),
                )
            ]
        ),
    )


def _iso_utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def load_state(state_path: Path) -> dict:
    if not state_path.exists():
        return {
            "version": 1,
            "generated_at": _iso_utc_now(),
            "docs": {},
        }
    with state_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state_path: Path, state: dict) -> None:
    state["generated_at"] = _iso_utc_now()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with state_path.open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")


def index_papers(
    *,
    papers_dir: Path,
    qdrant_url: str,
    collection: str,
    embedding_model: str,
    target_tokens: int,
    overlap_tokens: int,
    state_path: Path,
    max_files: int | None = None,
) -> dict:
    state = load_state(state_path)
    docs: dict = state.setdefault("docs", {})

    embedder = TextEmbedding(model_name=embedding_model)
    qdrant_api_key = os.environ.get("QDRANT_API_KEY")
    client = QdrantClient(url=qdrant_url, api_key=qdrant_api_key)

    processed = 0
    skipped = 0

    for pdf_path in iter_pdf_files(papers_dir):
        if max_files is not None and processed + skipped >= max_files:
            break

        source_path = pdf_path.as_posix()
        mtime = pdf_path.stat().st_mtime
        mtime_iso = iso_utc_from_mtime(mtime)

        prev = docs.get(source_path)
        if prev and prev.get("mtime") == mtime_iso:
            skipped += 1
            continue

        meta = extract_pdf_metadata(pdf_path)

        pages = [
            PageRecord(
                source_path=p.source_path,
                page_number=p.page_number,
                text=p.text,
                title=meta.title,
                authors=meta.authors,
                year=meta.year,
                language=meta.language,
            )
            for p in extract_pdf_pages(pdf_path)
        ]

        chunks = chunk_pages(
            pages,
            target_tokens=target_tokens,
            overlap_tokens=overlap_tokens,
            title=meta.title or title_from_source_path(source_path),
            authors=meta.authors,
            year=meta.year,
            language=meta.language,
            last_modified=mtime_iso,
        )

        if not chunks:
            docs[source_path] = {
                "mtime": mtime_iso,
                "doc_id": None,
                "chunks": 0,
            }
            processed += 1
            continue

        texts = [c.text for c in chunks]
        vectors = [v.tolist() for v in embedder.embed(texts)]
        vector_size = len(vectors[0])
        _ensure_collection(
            client,
            collection=collection,
            vector_size=vector_size,
        )

        _delete_doc_points(
            client,
            collection=collection,
            doc_id=chunks[0].doc_id,
        )

        points = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            payload = asdict(chunk)
            payload.pop("chunk_id", None)
            payload.setdefault("doc_type", "paper")
            payload.setdefault("path", payload.get("source_path", ""))
            points.append(
                PointStruct(
                    id=chunk.chunk_id,
                    vector=vector,
                    payload=payload,
                )
            )

        client.upsert(collection_name=collection, points=points)

        docs[source_path] = {
            "mtime": mtime_iso,
            "doc_id": chunks[0].doc_id,
            "chunks": len(chunks),
        }
        processed += 1

    save_state(state_path, state)

    return {
        "processed": processed,
        "skipped": skipped,
        "state_path": str(state_path),
        "collection": collection,
    }
