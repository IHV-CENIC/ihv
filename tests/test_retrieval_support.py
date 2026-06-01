"""Regression tests for the extracted retrieval support helpers."""

from __future__ import annotations

import pytest

from ihv.retrieval_support import (
    build_bm25_doc_from_payload,
    build_search_candidate,
    cosine_similarity,
    normalize_payload_fields,
    normalized_score_map,
    path_allowed,
    payload_result_url,
)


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
