"""Focused tests for MCP server config parsing helpers."""

from __future__ import annotations

import asyncio
import os
import unittest
from unittest.mock import patch

from tests.ihv_test_support import FakeHTTPRequest, load_mcp_server_source_module


class MCPServerConfigHelperTests(unittest.TestCase):
    def test_parse_http_search_request_handles_get_post_and_invalid_top_k(self) -> None:
        mcp_server = load_mcp_server_source_module("test_mcp_server_http_search_module")

        get_query, get_top_k = asyncio.run(
            mcp_server._parse_http_search_request(
                FakeHTTPRequest(
                    method="GET",
                    query_params={"query": "alpha", "top_k": "bad"},
                )
            )
        )
        post_query, post_top_k = asyncio.run(
            mcp_server._parse_http_search_request(
                FakeHTTPRequest(
                    method="POST",
                    body={"text": "beta", "top_k": 3},
                )
            )
        )
        empty_query, empty_top_k = asyncio.run(
            mcp_server._parse_http_search_request(
                FakeHTTPRequest(method="POST", json_error=True)
            )
        )

        self.assertEqual(get_query, "alpha")
        self.assertEqual(get_top_k, 8)
        self.assertEqual(post_query, "beta")
        self.assertEqual(post_top_k, 3)
        self.assertEqual(empty_query, "")
        self.assertEqual(empty_top_k, 8)

    def test_parse_http_fetch_request_handles_get_post_and_bad_json(self) -> None:
        mcp_server = load_mcp_server_source_module("test_mcp_server_http_fetch_module")

        get_chunk_id = asyncio.run(
            mcp_server._parse_http_fetch_request(
                FakeHTTPRequest(method="GET", query_params={"id": "chunk-1"})
            )
        )
        post_chunk_id = asyncio.run(
            mcp_server._parse_http_fetch_request(
                FakeHTTPRequest(method="POST", body={"id": "chunk-2"})
            )
        )
        empty_chunk_id = asyncio.run(
            mcp_server._parse_http_fetch_request(
                FakeHTTPRequest(method="POST", json_error=True)
            )
        )

        self.assertEqual(get_chunk_id, "chunk-1")
        self.assertEqual(post_chunk_id, "chunk-2")
        self.assertEqual(empty_chunk_id, "")

    def test_load_server_config_parses_env_values_into_typed_config(self) -> None:
        mcp_server = load_mcp_server_source_module("test_mcp_server_config_module")

        with patch.dict(
            os.environ,
            {
                "QDRANT_URL": "http://qdrant",
                "QDRANT_COLLECTION": "docs",
                "QDRANT_TIMEOUT_SECONDS": "30.9",
                "EMBEDDING_MODEL": "test-model",
                "HYBRID_RETRIEVAL": "off",
                "HYBRID_BM25_REFRESH_SECONDS": "120",
                "HYBRID_KEYWORD_WEIGHT": "0.6",
                "RERANKING": "yes",
                "RERANK_TOP_N": "9",
                "RERANK_TEXT_CHARS": "1500",
                "SEARCH_TOP_K": "5",
                "HIERARCHICAL_CONTEXT": "0",
                "HIERARCHICAL_CHILD_FILTER": "false",
                "MCP_API_KEY": "secret",
                "MCP_API_KEY_HEADER": "x-custom-key",
                "MCP_ALLOWED_CIDRS": "10.0.0.0/8,192.168.1.0/24",
                "MCP_ALLOWED_PATH_PREFIXES": "allowed/, public/ ",
                "MCP_HOST": "127.0.0.1",
                "MCP_PORT": "9393",
                "MCP_SSE_PATH": "/events/",
            },
            clear=False,
        ):
            config = mcp_server._load_server_config()

        self.assertEqual(config.qdrant_url, "http://qdrant")
        self.assertEqual(config.qdrant_timeout_seconds, 30)
        self.assertEqual(config.embedding_model, "test-model")
        self.assertEqual(config.retrieval_config.collection, "docs")
        self.assertFalse(config.retrieval_config.hybrid_enabled)
        self.assertEqual(config.retrieval_config.bm25_refresh_seconds, 120)
        self.assertEqual(config.retrieval_config.keyword_weight, 0.6)
        self.assertTrue(config.retrieval_config.rerank_enabled)
        self.assertEqual(config.retrieval_config.rerank_top_n_default, 9)
        self.assertEqual(config.retrieval_config.rerank_text_chars, 1500)
        self.assertFalse(config.retrieval_config.hierarchical_enabled)
        self.assertFalse(config.retrieval_config.hierarchical_use_child_filter)
        self.assertEqual(
            config.retrieval_config.allowed_path_prefixes,
            ("allowed/", "public/"),
        )
        self.assertEqual(config.search_top_k_default, 5)
        self.assertEqual(config.mcp_api_key, "secret")
        self.assertEqual(config.mcp_api_key_header, "x-custom-key")
        self.assertEqual(len(config.allowed_networks), 2)
        self.assertEqual(config.host, "127.0.0.1")
        self.assertEqual(config.port, 9393)
        self.assertEqual(config.sse_path, "/events/")

    def test_env_bool_preserves_default_for_unknown_values(self) -> None:
        mcp_server = load_mcp_server_source_module("test_mcp_server_bool_module")

        with patch.dict(
            os.environ,
            {
                "HYBRID_RETRIEVAL": "unexpected",
                "RERANKING": "unexpected",
            },
            clear=False,
        ):
            self.assertTrue(mcp_server._env_bool("HYBRID_RETRIEVAL", default=True))
            self.assertFalse(mcp_server._env_bool("RERANKING", default=False))


if __name__ == "__main__":
    unittest.main()
