from __future__ import annotations

import json
import os
import math
import time
from typing import Any

from fastembed import TextEmbedding
from fastmcp import FastMCP
from qdrant_client import QdrantClient
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from ihv.bm25 import BM25Doc, BM25Index, minmax_normalize


def build_server() -> FastMCP:
    qdrant_url = os.environ.get("QDRANT_URL", "http://localhost:6333")
    qdrant_api_key = os.environ.get("QDRANT_API_KEY")
    collection = os.environ.get("QDRANT_COLLECTION", "ihv_chunks")
    embedding_model = os.environ.get(
        "EMBEDDING_MODEL",
        "BAAI/bge-base-en-v1.5",
    )

    hybrid_enabled = (
        os.environ.get("HYBRID_RETRIEVAL", "1").strip().lower()
        not in {
            "0",
            "false",
            "no",
            "off",
        }
    )
    bm25_refresh_seconds = int(
        os.environ.get("HYBRID_BM25_REFRESH_SECONDS", "300")
    )
    keyword_weight = float(os.environ.get("HYBRID_KEYWORD_WEIGHT", "0.35"))

    rerank_enabled = (
        os.environ.get("RERANKING", "0").strip().lower()
        in {"1", "true", "yes", "on"}
    )
    rerank_top_n_default = int(os.environ.get("RERANK_TOP_N", "24"))
    rerank_text_chars = int(os.environ.get("RERANK_TEXT_CHARS", "2000"))

    embedder = TextEmbedding(model_name=embedding_model)
    qdrant = QdrantClient(url=qdrant_url, api_key=qdrant_api_key)

    bm25_index: BM25Index | None = None
    bm25_built_at: float = 0.0

    def _maybe_build_bm25_index() -> BM25Index | None:
        nonlocal bm25_index, bm25_built_at
        if not hybrid_enabled:
            return None

        now = time.time()
        if bm25_index is not None and (now - bm25_built_at) < max(
            5, bm25_refresh_seconds
        ):
            return bm25_index

        docs: list[BM25Doc] = []
        try:
            offset: Any = None
            while True:
                points, next_offset = qdrant.scroll(
                    collection_name=collection,
                    limit=256,
                    with_payload=["text", "title", "source_path"],
                    with_vectors=False,
                    offset=offset,
                )
                for p in points:
                    payload = p.payload or {}
                    text = payload.get("text") or ""
                    if not text:
                        continue
                    title = (
                        payload.get("title")
                        or payload.get("source_path")
                        or ""
                    )
                    url = payload.get("source_path") or ""
                    docs.append(
                        BM25Doc(
                            id=str(p.id),
                            title=str(title),
                            url=str(url),
                            text=str(text),
                        )
                    )

                if next_offset is None:
                    break
                offset = next_offset
        except Exception:
            return bm25_index

        bm25_index = BM25Index(docs)
        bm25_built_at = now
        return bm25_index

    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = 0.0
        na = 0.0
        nb = 0.0
        for x, y in zip(a, b, strict=False):
            dot += x * y
            na += x * x
            nb += y * y
        denom = math.sqrt(na) * math.sqrt(nb)
        if denom <= 0.0:
            return 0.0
        return dot / denom

    mcp = FastMCP(
        "ihv-rag",
        instructions=(
            "Tools: search(query) -> JSON {results:[{id,title,url}]}; "
            "fetch(id) -> underlying chunk text with source context."
        ),
    )

    @mcp.custom_route("/health", methods=["GET"], include_in_schema=False)
    async def health(_: Request) -> Response:
        return JSONResponse({"status": "ok"})

    @mcp.tool()
    def search(query: str, top_k: int = 8):
        query_text = (query or "").strip()
        if not query_text:
            return [{"type": "text", "text": json.dumps({"results": []})}]

        limit = max(1, min(int(top_k), 50))

        query_vector = next(iter(embedder.embed([query_text]))).tolist()
        vec_response = qdrant.query_points(
            collection_name=collection,
            query=query_vector,
            limit=limit,
            with_payload=True,
        )

        candidates: dict[str, dict[str, Any]] = {}
        vec_scores: list[float] = []
        vec_ids: list[str] = []
        for hit in vec_response.points:
            payload = hit.payload or {}
            title = payload.get("title") or payload.get("source_path") or ""
            url = payload.get("source_path") or ""
            text = payload.get("text") or ""
            chunk_id = str(hit.id)
            score = float(getattr(hit, "score", 0.0) or 0.0)
            candidates[chunk_id] = {
                "id": chunk_id,
                "title": str(title),
                "url": str(url),
                "text": str(text),
                "vec_score": score,
                "kw_score": 0.0,
            }
            vec_ids.append(chunk_id)
            vec_scores.append(score)

        kw_index = _maybe_build_bm25_index()
        kw_scores: list[float] = []
        kw_ids: list[str] = []
        if kw_index is not None:
            for doc, score in kw_index.search(query_text, limit=limit * 3):
                chunk_id = doc.id
                existing = candidates.get(chunk_id)
                if existing is None:
                    candidates[chunk_id] = {
                        "id": chunk_id,
                        "title": doc.title,
                        "url": doc.url,
                        "text": doc.text,
                        "vec_score": 0.0,
                        "kw_score": float(score),
                    }
                else:
                    existing["kw_score"] = float(score)
                kw_ids.append(chunk_id)
                kw_scores.append(float(score))

        # Merge scores by normalizing within each retrieval method.
        vec_norm_by_id = dict(
            zip(vec_ids, minmax_normalize(vec_scores), strict=False)
        )
        kw_norm_by_id = dict(
            zip(kw_ids, minmax_normalize(kw_scores), strict=False)
        )

        combined = []
        for chunk_id, item in candidates.items():
            vec_n = float(vec_norm_by_id.get(chunk_id, 0.0))
            kw_n = float(kw_norm_by_id.get(chunk_id, 0.0))
            combined_score = (
                (1.0 - keyword_weight) * vec_n + keyword_weight * kw_n
            )
            combined.append((combined_score, item))

        combined.sort(key=lambda x: x[0], reverse=True)

        if rerank_enabled and combined:
            rerank_n = max(limit, limit * 3, rerank_top_n_default)
            top = combined[:rerank_n]

            texts: list[str] = []
            for _, item in top:
                t = str(item.get("text") or "")
                texts.append(t[: max(0, rerank_text_chars)])

            try:
                doc_vecs = [v.tolist() for v in embedder.embed(texts)]
                sims = [
                    _cosine_similarity(query_vector, dv)
                    for dv in doc_vecs
                ]
                sim_norm = minmax_normalize(sims)
                reranked = list(zip(sim_norm, top, strict=True))
                reranked.sort(key=lambda x: x[0], reverse=True)
                combined = [x[1] for x in reranked] + combined[rerank_n:]
            except Exception:
                pass

        results = [
            {"id": c[1]["id"], "title": c[1]["title"], "url": c[1]["url"]}
            for c in combined[:limit]
        ]

        return [{"type": "text", "text": json.dumps({"results": results})}]

    @mcp.tool()
    def fetch(id: str):
        chunk_id = (id or "").strip()
        if not chunk_id:
            return [{"type": "text", "text": ""}]

        points = qdrant.retrieve(
            collection_name=collection,
            ids=[chunk_id],
            with_payload=True,
        )

        if not points:
            return [{"type": "text", "text": f"Not found: {chunk_id}"}]

        payload = points[0].payload or {}
        source_path = payload.get("source_path", "")
        page_start = payload.get("page_start", "")
        page_end = payload.get("page_end", "")
        text = payload.get("text", "")

        header = {
            "id": chunk_id,
            "source_path": source_path,
            "page_start": page_start,
            "page_end": page_end,
        }

        body = json.dumps(header, ensure_ascii=False) + "\n\n" + str(text)
        return [{"type": "text", "text": body}]

    return mcp


def main() -> None:
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "9291"))
    sse_path = os.environ.get("MCP_SSE_PATH", "/sse")

    mcp = build_server()
    mcp.run(transport="sse", host=host, port=port, path=sse_path)


if __name__ == "__main__":
    main()
