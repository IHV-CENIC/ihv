"""Regression tests for the extracted retrieval support helpers."""

from __future__ import annotations

import pytest

from ihv.retrieval_support import (
    RetrievalRerankRequest,
    build_bm25_doc_from_payload,
    build_search_candidate,
    combine_candidate_scores,
    cosine_similarity,
    dedupe_ranked_candidates_by_parent,
    normalize_payload_fields,
    normalized_score_map,
    path_allowed,
    payload_result_url,
    rerank_candidates,
)


class FakeVector(list[float]):
    """Small vector object matching the embedder ``tolist`` contract."""

    def tolist(self) -> list[float]:
        """Return a plain vector list."""
        return list(self)


class TextVectorEmbedder:
    """Embed candidate text into deterministic vectors for rerank assertions."""

    def embed(self, texts: list[str]) -> list[FakeVector]:
        """Return the vector assigned to each candidate text."""
        vectors = {
            "bad": FakeVector([0.0, 1.0]),
            "good": FakeVector([1.0, 0.0]),
            "middle": FakeVector([1.0, 1.0]),
        }
        return [vectors[text] for text in texts]


class FailingEmbedder:
    """Embedder fake that preserves the runtime's rerank fallback behavior."""

    def embed(self, texts: list[str]) -> list[FakeVector]:
        """Raise to simulate a reranking embedder failure."""
        raise RuntimeError("embedding failed")


def test_payload_normalization_and_url_keep_fallback_order() -> None:
    """Normalize payload fields while preserving title and URL fallback order."""
    fields = normalize_payload_fields(
        {
            "source_path": "docs/example.md",
            "text": "indexed text",
            "parent_chunk_id": 42,
        }
    )

    assert fields.source_path == "docs/example.md"
    assert fields.title == "docs/example.md"
    assert fields.text == "indexed text"
    assert fields.parent_id == "42"
    assert payload_result_url({}, source_path=fields.source_path) == "docs/example.md"

    fallback_fields = normalize_payload_fields({"text": "child"}, title_fallback="chunk-7")
    assert fallback_fields.title == "chunk-7"
    assert payload_result_url({}, source_path="", fallback="chunk-7") == "chunk-7"


def test_bm25_doc_and_candidate_builders_keep_normalized_values() -> None:
    """Build BM25 docs and search candidates from the normalized retrieval contract."""
    doc = build_bm25_doc_from_payload(
        point_id=7,
        payload={
            "title": "Example",
            "source_path": "docs/example.md",
            "text": "searchable text",
        },
    )

    assert doc is not None
    assert doc.id == "7"
    assert doc.title == "Example"
    assert doc.url == "docs/example.md"
    assert doc.text == "searchable text"
    assert build_bm25_doc_from_payload(point_id="skip", payload={"title": "No text"}) is None

    candidate = build_search_candidate(
        chunk_id="chunk-1",
        title="Example",
        source_path="docs/example.md",
        text="searchable text",
        vec_score=0.4,
        kw_score=0.9,
        parent_id="parent-1",
    )
    assert candidate == {
        "id": "chunk-1",
        "title": "Example",
        "url": "docs/example.md",
        "text": "searchable text",
        "vec_score": 0.4,
        "kw_score": 0.9,
        "parent_id": "parent-1",
    }


def test_score_helpers_keep_scope_filters_and_similarity_stable() -> None:
    """Keep the extracted scope and score helpers aligned with existing behavior."""
    assert path_allowed("docs/example.md", ()) is True
    assert path_allowed("docs/example.md", ("docs/", "notes/")) is True
    assert path_allowed("notes/example.md", ("docs/",)) is False

    assert normalized_score_map(["a", "b"], [2.0, 4.0]) == {"a": 0.0, "b": 1.0}
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0


def test_candidate_score_fusion_and_parent_dedupe_are_shared() -> None:
    """Rank candidates from vector/keyword scores and keep one child per parent."""
    parent_a = build_search_candidate(
        chunk_id="child-a",
        title="A",
        source_path="docs/a.md",
        text="alpha",
        parent_id="parent-1",
    )
    lower_parent_a = build_search_candidate(
        chunk_id="child-a-lower",
        title="A lower",
        source_path="docs/a.md",
        text="alpha lower",
        parent_id="parent-1",
    )
    standalone = build_search_candidate(
        chunk_id="standalone",
        title="Standalone",
        source_path="docs/b.md",
        text="beta",
    )

    combined = combine_candidate_scores(
        {
            "child-a": parent_a,
            "child-a-lower": lower_parent_a,
            "standalone": standalone,
        },
        vec_ids=["child-a", "standalone", "child-a-lower"],
        vec_scores=[0.8, 0.4, 0.1],
        kw_ids=["standalone", "child-a-lower", "child-a"],
        kw_scores=[0.9, 0.3, 0.2],
        keyword_weight=0.5,
    )

    assert [item["id"] for _, item in combined] == [
        "standalone",
        "child-a",
        "child-a-lower",
    ]

    deduped = dedupe_ranked_candidates_by_parent(combined)

    assert [item["id"] for _, item in deduped] == ["standalone", "child-a"]


def test_rerank_candidates_scores_window_and_preserves_failure_order() -> None:
    """Rerank the configured candidate window and keep original order on failure."""
    combined = [
        (
            0.9,
            build_search_candidate(
                chunk_id="bad",
                title="Bad",
                source_path="docs/bad.md",
                text="bad",
            ),
        ),
        (
            0.8,
            build_search_candidate(
                chunk_id="good",
                title="Good",
                source_path="docs/good.md",
                text="good",
            ),
        ),
        (
            0.7,
            build_search_candidate(
                chunk_id="middle",
                title="Middle",
                source_path="docs/middle.md",
                text="middle",
            ),
        ),
        (
            0.6,
            build_search_candidate(
                chunk_id="outside",
                title="Outside",
                source_path="docs/outside.md",
                text="outside",
            ),
        ),
    ]
    request = RetrievalRerankRequest(
        combined=combined,
        query_vector=[1.0, 0.0],
        embedder=TextVectorEmbedder(),
        limit=1,
        rerank_top_n_default=2,
        rerank_text_chars=100,
    )

    reranked = rerank_candidates(request)

    assert [item["id"] for _, item in reranked] == [
        "good",
        "middle",
        "bad",
        "outside",
    ]

    failed = rerank_candidates(
        RetrievalRerankRequest(
            combined=combined,
            query_vector=[1.0, 0.0],
            embedder=FailingEmbedder(),
            limit=1,
            rerank_top_n_default=2,
            rerank_text_chars=100,
        )
    )

    assert failed == combined
