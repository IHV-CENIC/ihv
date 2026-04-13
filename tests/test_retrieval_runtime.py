"""Focused tests for the shared retrieval runtime."""

from __future__ import annotations

import types
import unittest

from tests.test_ihv_module_loaders import load_retrieval_runtime_source_module
from tests.test_ihv_test_doubles import (
    FakeResponseHandlingException,
    build_fake_qdrant_hit,
    make_fake_retrieval_qdrant_client_class,
)


class RetrievalRuntimeTests(unittest.TestCase):
    """Exercise the shared retrieval search and fetch runtime helpers."""

    def test_search_results_filters_paths_and_dedupes_by_parent(self) -> None:
        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_search_module"
        )

        class FakeEmbedder:
            def embed(self, texts: list[str]):
                for _text in texts:
                    yield types.SimpleNamespace(tolist=lambda: [1.0, 0.0])

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            query_points_handler=lambda _client, _kwargs: types.SimpleNamespace(
                points=[
                    build_fake_qdrant_hit(
                        id="child-1",
                        score=0.9,
                        payload={
                            "title": "Allowed child one",
                            "source_path": "allowed/doc.txt",
                            "text": "alpha body",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="child-2",
                        score=0.8,
                        payload={
                            "title": "Allowed child two",
                            "source_path": "allowed/doc.txt",
                            "text": "beta body",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="child-3",
                        score=0.7,
                        payload={
                            "title": "Denied child",
                            "source_path": "denied/doc.txt",
                            "text": "gamma body",
                            "parent_chunk_id": "parent-2",
                            "chunk_level": "child",
                        },
                    ),
                ]
            ),
        )

        runtime = retrieval_runtime.RetrievalRuntime(
            qdrant=FakeQdrantClient(),
            embedder=FakeEmbedder(),
            config=retrieval_runtime.RetrievalRuntimeConfig(
                collection="docs",
                hybrid_enabled=True,
                hierarchical_enabled=True,
                hierarchical_use_child_filter=True,
                allowed_path_prefixes=("allowed/",),
            ),
        )

        results = runtime.search_results("alpha", 5)

        self.assertEqual(
            results,
            [{"id": "child-1", "title": "Allowed child one", "url": "allowed/doc.txt"}],
        )
        self.assertEqual(
            runtime.qdrant.query_calls[0]["query_filter"].must[0].match.value,
            "child",
        )
        self.assertEqual(
            runtime.qdrant.scroll_calls[0]["scroll_filter"].must[0].match.value,
            "child",
        )

    def test_search_results_falls_back_after_timeout_and_reranks(self) -> None:
        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_rerank_module"
        )

        class FakeEmbedder:
            def embed(self, texts: list[str]):
                vectors = {
                    "query": [1.0, 0.0],
                    "low-match": [0.1, 0.9],
                    "high-match": [0.9, 0.1],
                }
                for text in texts:
                    values = vectors[text]
                    yield types.SimpleNamespace(tolist=lambda values=values: list(values))

        def query_points_handler(client, _kwargs):
            if len(client.query_calls) == 1:
                raise FakeResponseHandlingException("timed out")
            return types.SimpleNamespace(
                points=[
                    build_fake_qdrant_hit(
                        id="doc-1",
                        score=0.9,
                        payload={
                            "title": "Lower similarity",
                            "source_path": "allowed/one.txt",
                            "text": "low-match",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="doc-2",
                        score=0.8,
                        payload={
                            "title": "Higher similarity",
                            "source_path": "allowed/two.txt",
                            "text": "high-match",
                        },
                    ),
                ]
            )

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            query_points_handler=query_points_handler,
        )

        runtime = retrieval_runtime.RetrievalRuntime(
            qdrant=FakeQdrantClient(),
            embedder=FakeEmbedder(),
            config=retrieval_runtime.RetrievalRuntimeConfig(
                collection="docs",
                hybrid_enabled=False,
                rerank_enabled=True,
                rerank_top_n_default=2,
                hierarchical_enabled=True,
                hierarchical_use_child_filter=True,
            ),
        )

        results = runtime.search_results("query", 2)

        self.assertEqual([result["id"] for result in results], ["doc-2", "doc-1"])
        self.assertIn("query_filter", runtime.qdrant.query_calls[0])
        self.assertNotIn("query_filter", runtime.qdrant.query_calls[1])

    def test_fetch_result_prefers_parent_and_blocks_disallowed_paths(self) -> None:
        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_fetch_module"
        )

        def retrieve_handler(_client, ids: list[str], _kwargs: dict[str, object]):
            if ids == ["child-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "source_path": "allowed/child.txt",
                            "title": "Child",
                            "text": "child payload",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                            "page_start": 1,
                            "page_end": 2,
                        },
                    )
                ]
            if ids == ["parent-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="parent-1",
                        payload={
                            "source_path": "allowed/parent.txt",
                            "title": "Parent",
                            "text": "parent payload",
                            "page_start": 1,
                            "page_end": 5,
                        },
                    )
                ]
            if ids == ["blocked"]:
                return [
                    build_fake_qdrant_hit(
                        id="blocked",
                        payload={
                            "source_path": "denied/secret.txt",
                            "title": "Blocked",
                            "text": "secret",
                        },
                    )
                ]
            return []

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            retrieve_handler=retrieve_handler,
        )

        runtime = retrieval_runtime.RetrievalRuntime(
            qdrant=FakeQdrantClient(),
            embedder=object(),
            config=retrieval_runtime.RetrievalRuntimeConfig(
                collection="docs",
                allowed_path_prefixes=("allowed/",),
            ),
        )

        parent_payload = runtime.fetch_result("child-1")
        blocked_payload = runtime.fetch_result("blocked")

        self.assertEqual(parent_payload["id"], "parent-1")
        self.assertEqual(parent_payload["text"], "parent payload")
        self.assertEqual(parent_payload["metadata"]["page_end"], 5)
        self.assertIsNone(blocked_payload)

    def test_helper_functions_cover_filter_scoping_and_cosine_edges(self) -> None:
        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_helpers_module"
        )
        config = retrieval_runtime.RetrievalRuntimeConfig(
            collection="docs",
            hierarchical_enabled=True,
            hierarchical_use_child_filter=True,
        )

        child_filter = retrieval_runtime.build_child_chunk_filter(
            hierarchical_enabled=True,
            hierarchical_use_child_filter=True,
        )
        config_filter = retrieval_runtime.build_child_chunk_filter(
            hierarchical_enabled=config.hierarchical_enabled,
            hierarchical_use_child_filter=config.hierarchical_use_child_filter,
        )
        fields = retrieval_runtime.normalize_payload_fields(
            {
                "source_path": "allowed/doc.txt",
                "title": "",
                "text": "alpha body",
                "parent_chunk_id": 42,
                "page_start": 1,
                "page_end": 3,
            }
        )
        fallback_fields = retrieval_runtime.normalize_payload_fields(
            {},
            title_fallback="fallback-id",
        )
        bm25_doc = retrieval_runtime.build_bm25_doc_from_payload(
            point_id="chunk-1",
            payload={
                "source_path": "allowed/doc.txt",
                "title": "Allowed",
                "text": "alpha body",
            },
        )
        candidate = retrieval_runtime.build_search_candidate(
            chunk_id="chunk-1",
            title="Allowed",
            source_path="allowed/doc.txt",
            text="alpha body",
            vec_score=0.75,
            kw_score=0.25,
            parent_id="parent-1",
        )

        self.assertEqual(child_filter.must[0].key, "chunk_level")
        self.assertEqual(config_filter.must[0].match.value, "child")
        self.assertIsNone(
            retrieval_runtime.build_child_chunk_filter(
                hierarchical_enabled=False,
                hierarchical_use_child_filter=True,
            )
        )
        self.assertEqual(fields.source_path, "allowed/doc.txt")
        self.assertEqual(fields.title, "allowed/doc.txt")
        self.assertEqual(fields.text, "alpha body")
        self.assertEqual(fields.parent_id, "42")
        self.assertEqual(fields.page_end, 3)
        self.assertEqual(fallback_fields.title, "fallback-id")
        self.assertEqual(
            retrieval_runtime.payload_result_url(
                {"url": "https://example.test/custom"},
                source_path="allowed/doc.txt",
                fallback="fallback-id",
            ),
            "https://example.test/custom",
        )
        self.assertEqual(bm25_doc.id, "chunk-1")
        self.assertEqual(bm25_doc.title, "Allowed")
        self.assertEqual(bm25_doc.url, "allowed/doc.txt")
        self.assertEqual(bm25_doc.text, "alpha body")
        self.assertEqual(
            candidate,
            {
                "id": "chunk-1",
                "title": "Allowed",
                "url": "allowed/doc.txt",
                "text": "alpha body",
                "vec_score": 0.75,
                "kw_score": 0.25,
                "parent_id": "parent-1",
            },
        )
        self.assertIsNone(
            retrieval_runtime.build_bm25_doc_from_payload(
                point_id="chunk-2",
                payload={"source_path": "allowed/empty.txt", "text": ""},
            )
        )
        self.assertTrue(retrieval_runtime.path_allowed("allowed/doc.txt", ("allowed/",)))
        self.assertFalse(retrieval_runtime.path_allowed("denied/doc.txt", ("allowed/",)))
        self.assertEqual(
            retrieval_runtime.normalized_score_map(["a", "b"], [2.0, 4.0]),
            {"a": 0.0, "b": 1.0},
        )
        self.assertEqual(
            retrieval_runtime.cosine_similarity([0.0, 0.0], [1.0, 0.0]),
            0.0,
        )
        self.assertAlmostEqual(
            retrieval_runtime.cosine_similarity([1.0, 0.0], [1.0, 0.0]),
            1.0,
        )


if __name__ == "__main__":
    unittest.main()
