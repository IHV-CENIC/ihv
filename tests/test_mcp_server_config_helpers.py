"""Focused tests for MCP server config parsing helpers."""

from __future__ import annotations

import asyncio
import ipaddress
import os
import unittest
from unittest.mock import patch

from tests.test_ihv_module_loaders import (
    load_mcp_server_auth_source_module,
    load_mcp_server_config_source_module,
    load_mcp_server_http_source_module,
)
from tests.test_ihv_test_doubles import FakeHTTPRequest


class MCPServerConfigHelperTests(unittest.TestCase):
    def test_parse_http_request_fields_shares_get_and_post_lookup_logic(self) -> None:
        mcp_server_http = load_mcp_server_http_source_module(
            "test_mcp_server_http_field_parser_module"
        )

        get_values = asyncio.run(
            mcp_server_http.parse_http_request_fields(
                FakeHTTPRequest(
                    method="GET",
                    query_params={"query": "alpha", "top_k": "5"},
                ),
                get_fields={"query": ("q", "query"), "top_k": ("top_k",)},
                post_fields={"query": ("q", "query", "text"), "top_k": ("top_k",)},
            )
        )
        post_values = asyncio.run(
            mcp_server_http.parse_http_request_fields(
                FakeHTTPRequest(
                    method="POST",
                    body={"text": "beta", "top_k": 3},
                ),
                get_fields={"query": ("q", "query"), "top_k": ("top_k",)},
                post_fields={"query": ("q", "query", "text"), "top_k": ("top_k",)},
            )
        )

        self.assertEqual(get_values, {"query": "alpha", "top_k": "5"})
        self.assertEqual(post_values, {"query": "beta", "top_k": 3})

    def test_parse_http_search_request_handles_get_post_and_invalid_top_k(self) -> None:
        mcp_server_http = load_mcp_server_http_source_module(
            "test_mcp_server_http_search_module"
        )

        get_query, get_top_k = asyncio.run(
            mcp_server_http.parse_http_search_request(
                FakeHTTPRequest(
                    method="GET",
                    query_params={"query": "alpha", "top_k": "bad"},
                )
            )
        )
        post_query, post_top_k = asyncio.run(
            mcp_server_http.parse_http_search_request(
                FakeHTTPRequest(
                    method="POST",
                    body={"text": "beta", "top_k": 3},
                )
            )
        )
        empty_query, empty_top_k = asyncio.run(
            mcp_server_http.parse_http_search_request(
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
        mcp_server_http = load_mcp_server_http_source_module(
            "test_mcp_server_http_fetch_module"
        )

        get_chunk_id = asyncio.run(
            mcp_server_http.parse_http_fetch_request(
                FakeHTTPRequest(method="GET", query_params={"id": "chunk-1"})
            )
        )
        post_chunk_id = asyncio.run(
            mcp_server_http.parse_http_fetch_request(
                FakeHTTPRequest(method="POST", body={"id": "chunk-2"})
            )
        )
        empty_chunk_id = asyncio.run(
            mcp_server_http.parse_http_fetch_request(
                FakeHTTPRequest(method="POST", json_error=True)
            )
        )

        self.assertEqual(get_chunk_id, "chunk-1")
        self.assertEqual(post_chunk_id, "chunk-2")
        self.assertEqual(empty_chunk_id, "")

    def test_require_http_auth_reuses_authorizer_http_error(self) -> None:
        mcp_server_http = load_mcp_server_http_source_module(
            "test_mcp_server_http_auth_guard_module"
        )

        class RecordingAuthorizer:
            def __init__(self) -> None:
                self.requests: list[FakeHTTPRequest] = []

            def http_auth_error(self, request: FakeHTTPRequest):
                self.requests.append(request)
                return None if request.headers else "blocked"

        authorizer = RecordingAuthorizer()
        blocked_request = FakeHTTPRequest(headers={})
        allowed_request = FakeHTTPRequest(headers={"x-api-key": "secret"})

        blocked = mcp_server_http.require_http_auth(
            blocked_request,
            request_authorizer=authorizer,
        )
        allowed = mcp_server_http.require_http_auth(
            allowed_request,
            request_authorizer=authorizer,
        )

        self.assertEqual(blocked, "blocked")
        self.assertIsNone(allowed)
        self.assertEqual(authorizer.requests, [blocked_request, allowed_request])

    def test_load_server_config_parses_env_values_into_typed_config(self) -> None:
        mcp_server_config = load_mcp_server_config_source_module(
            "test_mcp_server_config_module"
        )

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
            config = mcp_server_config.load_server_config()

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
        self.assertEqual(config.access.api_key, "secret")
        self.assertEqual(config.access.api_key_header, "x-custom-key")
        self.assertEqual(len(config.access.allowed_networks), 2)
        self.assertEqual(config.transport.host, "127.0.0.1")
        self.assertEqual(config.transport.port, 9393)
        self.assertEqual(config.transport.sse_path, "/events/")

    def test_split_config_loaders_keep_access_and_transport_separate(self) -> None:
        mcp_server_config = load_mcp_server_config_source_module(
            "test_mcp_server_split_config_module"
        )

        with patch.dict(
            os.environ,
            {
                "MCP_API_KEY": "secret",
                "MCP_API_KEY_HEADER": "x-custom-key",
                "MCP_ALLOWED_CIDRS": "10.0.0.0/8",
                "MCP_HOST": "127.0.0.1",
                "MCP_PORT": "9393",
                "MCP_SSE_PATH": "/events/",
            },
            clear=False,
        ):
            access = mcp_server_config.load_access_config()
            transport = mcp_server_config.load_transport_config()

        self.assertEqual(access.api_key, "secret")
        self.assertEqual(access.api_key_header, "x-custom-key")
        self.assertEqual(len(access.allowed_networks), 1)
        self.assertEqual(transport.host, "127.0.0.1")
        self.assertEqual(transport.port, 9393)
        self.assertEqual(transport.sse_path, "/events/")

    def test_load_server_config_preserves_default_for_unknown_boolean_values(self) -> None:
        mcp_server_config = load_mcp_server_config_source_module("test_mcp_server_bool_module")

        with patch.dict(
            os.environ,
            {
                "HYBRID_RETRIEVAL": "unexpected",
                "RERANKING": "unexpected",
            },
            clear=False,
        ):
            config = mcp_server_config.load_server_config()

        self.assertTrue(config.retrieval_config.hybrid_enabled)
        self.assertFalse(config.retrieval_config.rerank_enabled)

    def test_request_authorizer_reuses_shared_api_key_and_network_checks(self) -> None:
        mcp_server_config = load_mcp_server_config_source_module(
            "test_mcp_server_authorizer_config_module"
        )
        mcp_server_auth = load_mcp_server_auth_source_module(
            "test_mcp_server_authorizer_module",
            config_module=mcp_server_config,
        )
        authorizer = mcp_server_auth.build_request_authorizer(
            mcp_server_config.MCPAccessConfig(
                api_key="secret",
                api_key_header="x-api-key",
                allowed_networks=(ipaddress.ip_network("10.0.0.0/8"),),
            )
        )

        header_request = FakeHTTPRequest(
            headers={"x-api-key": "secret"},
            client_host="10.1.2.3",
        )
        bearer_request = FakeHTTPRequest(
            headers={"authorization": "Bearer secret"},
            client_host="10.1.2.3",
        )
        query_request = FakeHTTPRequest(
            query_params={"api_key": "secret"},
            client_host="10.1.2.3",
        )
        blocked_network_request = FakeHTTPRequest(
            headers={"x-api-key": "secret"},
            client_host="192.168.1.5",
        )
        blocked_key_request = FakeHTTPRequest(
            headers={"x-api-key": "wrong"},
            client_host="10.1.2.3",
        )

        self.assertTrue(authorizer.has_access_controls())
        self.assertEqual(authorizer.extract_api_key(header_request), "secret")
        self.assertEqual(authorizer.extract_api_key(bearer_request), "secret")
        self.assertEqual(authorizer.extract_api_key(query_request), "secret")
        self.assertTrue(authorizer.is_request_allowed(header_request))
        self.assertTrue(authorizer.is_request_allowed(bearer_request))
        self.assertTrue(authorizer.is_request_allowed(query_request))
        self.assertFalse(authorizer.is_request_allowed(blocked_network_request))
        self.assertFalse(authorizer.is_request_allowed(blocked_key_request))
        self.assertEqual(authorizer.http_auth_error(blocked_key_request).status_code, 401)


if __name__ == "__main__":
    unittest.main()
