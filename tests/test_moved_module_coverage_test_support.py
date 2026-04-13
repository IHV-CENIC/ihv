"""Shared support helpers for split moved-module coverage tests."""

from __future__ import annotations

import types
from typing import Any

from tests.test_ihv_module_loaders import ihv_source_path, load_module_from_path


IMAGE_EXTRACT_PATH = ihv_source_path("image_extract.py")
IMAGE_INDEXER_PATH = ihv_source_path("image_indexer.py")
INDEXER_PATH = ihv_source_path("indexer.py")
MCP_SERVER_PATH = ihv_source_path("mcp_server.py")
PDF_EXTRACT_PATH = ihv_source_path("pdf_extract.py")
VIDEO_EXTRACT_PATH = ihv_source_path("video_extract.py")
VIDEO_INDEXER_PATH = ihv_source_path("video_indexer.py")

load_module = load_module_from_path


def _recreate_collection_if_requested(
    client: Any,
    *,
    collection: str,
    recreate_collection: bool,
) -> None:
    """Delete the collection in tests when the recreate flag is enabled."""

    if recreate_collection:
        client.delete_collection(collection)


class _StubQdrantUpsertState:
    """Minimal mutable state object used by the Qdrant helper test double."""

    def __init__(
        self,
        *,
        collection_ready: bool = False,
        vector_size: int | None = None,
    ) -> None:
        self.collection_ready = collection_ready
        self.vector_size = vector_size


def build_qdrant_helpers_stub(
    *,
    client_factory,
    ensured: list[tuple[str, int]] | None = None,
    deleted_docs: list[str] | None = None,
):
    """Build a lightweight Qdrant helper stub for moved-module coverage tests."""

    def _build_chunk_payload(
        chunk,
        *,
        doc_type: str,
        path: str | None = None,
        extra_fields: dict[str, object] | None = None,
    ) -> dict[str, object]:
        payload = dict(vars(chunk))
        payload.pop("chunk_id", None)
        payload.setdefault("doc_type", doc_type)
        payload.setdefault("path", path or payload.get("source_path", ""))
        if extra_fields:
            payload.update(extra_fields)
        return payload

    def _build_qdrant_client(*, qdrant_url: str, timeout=None):
        return client_factory(qdrant_url=qdrant_url, timeout=timeout)

    def _build_paper_payload_factory(
        *,
        level: str,
        target_tokens: int,
        parent_target_tokens: int | None = None,
        resolve_parent_chunk_id=None,
    ):
        if level not in {"parent", "child"}:
            raise ValueError("level must be 'parent' or 'child'")

        chunk_target_tokens = (
            int(parent_target_tokens or 0) if level == "parent" else int(target_tokens)
        )

        def _build_payload(chunk):
            payload = _build_chunk_payload(
                chunk,
                doc_type="paper",
                extra_fields={
                    "chunk_level": level,
                    "chunk_target_tokens": chunk_target_tokens,
                },
            )
            payload["parent_chunk_id"] = (
                getattr(chunk, "chunk_id", None)
                if level == "parent"
                else (
                    resolve_parent_chunk_id(chunk)
                    if resolve_parent_chunk_id is not None
                    else None
                )
            )
            return payload

        return _build_payload

    def _build_code_payload_factory():
        def _build_payload(chunk):
            payload = _build_chunk_payload(chunk, doc_type="code")
            symbol_title = getattr(chunk, "title", "") or ""
            if "." in symbol_title:
                module_name, symbol_name = symbol_title.rsplit(".", maxsplit=1)
            else:
                module_name, symbol_name = "", symbol_title
            payload["module"] = module_name
            payload["symbol_name"] = symbol_name
            payload["line_start"] = getattr(chunk, "page_start", None)
            payload["line_end"] = getattr(chunk, "page_end", None)
            return payload

        return _build_payload

    def _build_image_payload_factory(
        *,
        image_url: str,
        width: int,
        height: int,
        image_format: str | None,
    ):
        def _build_payload(chunk):
            return _build_chunk_payload(
                chunk,
                doc_type="image",
                extra_fields={
                    "image_url": image_url,
                    "width": width,
                    "height": height,
                    "format": image_format,
                },
            )

        return _build_payload

    def _build_video_payload_factory(*, video_url: str):
        def _build_payload(chunk):
            return _build_chunk_payload(
                chunk,
                doc_type="video",
                extra_fields={"video_url": video_url},
            )

        return _build_payload

    def _ensure_collection(_client, *, collection: str, vector_size: int) -> None:
        if ensured is not None:
            ensured.append((collection, vector_size))

    def _delete_doc_points(_client, *, collection: str, doc_id: str) -> None:
        del collection
        if deleted_docs is not None:
            deleted_docs.append(doc_id)

    def _upsert_embedded_chunks(
        *,
        client,
        collection: str,
        chunks,
        embedder,
        batch_size: int,
        build_payload,
        doc_id: str | None,
        state=None,
    ):
        if batch_size <= 0:
            raise ValueError("batch_size must be > 0")

        current_state = state or _StubQdrantUpsertState()
        for offset in range(0, len(chunks), batch_size):
            batch_chunks = chunks[offset : offset + batch_size]
            batch_vectors = embedder.embed([chunk.text for chunk in batch_chunks])

            points: list[object] = []
            for chunk, vector_nd in zip(batch_chunks, batch_vectors, strict=True):
                vector = vector_nd.tolist()
                if current_state.vector_size is None:
                    current_state.vector_size = len(vector)

                if not current_state.collection_ready:
                    _ensure_collection(
                        client,
                        collection=collection,
                        vector_size=current_state.vector_size,
                    )
                    if doc_id is not None:
                        _delete_doc_points(
                            client,
                            collection=collection,
                            doc_id=doc_id,
                        )
                    current_state.collection_ready = True

                points.append(
                    types.SimpleNamespace(
                        id=chunk.chunk_id,
                        vector=vector,
                        payload=build_payload(chunk),
                    )
                )

            if points:
                client.upsert(
                    collection_name=collection,
                    points=points,
                )

        return current_state

    return types.SimpleNamespace(
        QdrantUpsertState=_StubQdrantUpsertState,
        build_code_payload_factory=_build_code_payload_factory,
        build_chunk_payload=_build_chunk_payload,
        build_image_payload_factory=_build_image_payload_factory,
        build_paper_payload_factory=_build_paper_payload_factory,
        build_qdrant_client=_build_qdrant_client,
        build_video_payload_factory=_build_video_payload_factory,
        delete_doc_points=_delete_doc_points,
        ensure_collection=_ensure_collection,
        recreate_collection_if_requested=_recreate_collection_if_requested,
        upsert_embedded_chunks=_upsert_embedded_chunks,
    )
