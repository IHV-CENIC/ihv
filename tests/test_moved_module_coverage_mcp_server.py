"""Coverage-focused tests for moved ihv MCP server helpers and routes."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_ihv_module_loaders import (
    load_embeddings_source_module,
    load_mcp_server_source_module,
    load_retrieval_runtime_source_module,
)
from tests.test_ihv_test_doubles import (
    FakeFastMCP,
    FakeHTTPRequest,
    FakeResponseHandlingException,
    FakeToolError,
    build_fake_qdrant_hit,
    build_fake_qdrant_model_namespace,
    make_fake_retrieval_qdrant_client_class,
    make_fake_text_embedding_class,
)


class MovedIhvMcpServerCoverageTests(unittest.TestCase):
    """Cover the split MCP server modules and their shared helpers."""

    def test_mcp_server_build_server_covers_search_fetch_routes_and_auth(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda text, _index: [float(len(text)), 2.0],
            fail_on_init_call=1,
            init_exception_factory=lambda: RuntimeError("INVALID_PROTOBUF bad cache"),
        )

        fake_qdrant_models = build_fake_qdrant_model_namespace()

        def search_scroll_handler(_client, _kwargs: dict[str, object]):
            return (
                [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "text": "alpha beta",
                            "title": "Allowed child",
                            "source_path": "allowed/doc.txt",
                        },
                    )
                ],
                None,
            )

        def search_query_points_handler(client, kwargs: dict[str, object]):
            if kwargs.get("query_filter") is not None and not client.filtered_failed:
                client.filtered_failed = True
                raise FakeResponseHandlingException("timed out")
            return types.SimpleNamespace(
                points=[
                    build_fake_qdrant_hit(
                        id="child-1",
                        score=0.8,
                        payload={
                            "title": "Allowed child",
                            "source_path": "allowed/doc.txt",
                            "text": "alpha beta child",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="child-2",
                        score=0.2,
                        payload={
                            "title": "Blocked child",
                            "source_path": "blocked/doc.txt",
                            "text": "blocked result",
                        },
                    ),
                ]
            )

        def search_retrieve_handler(
            _client,
            ids: list[str],
            _kwargs: dict[str, object],
        ):
            if ids == ["child-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed child",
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
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed parent",
                            "text": "parent payload",
                            "page_start": 1,
                            "page_end": 5,
                        },
                    )
                ]
            return []

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            scroll_handler=search_scroll_handler,
            query_points_handler=search_query_points_handler,
            retrieve_handler=search_retrieve_handler,
        )

        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_module",
            qdrant_models=fake_qdrant_models,
            qdrant_exceptions=types.SimpleNamespace(
                ResponseHandlingException=FakeResponseHandlingException
            ),
        )
        embeddings_module = load_embeddings_source_module(
            "test_mcp_server_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )

        mcp_server = load_mcp_server_source_module(
            "test_mcp_server_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url, timeout=None: FakeQdrantClient(
                    url=qdrant_url,
                    api_key=os.environ.get("QDRANT_API_KEY"),
                    timeout=timeout,
                ),
            ),
            retrieval_runtime_module=retrieval_runtime,
            get_http_request=lambda: FakeHTTPRequest(headers={"x-api-key": "secret"}),
        )

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.dict(
                os.environ,
                {
                    "FASTEMBED_CACHE_PATH": temp_dir,
                    "MCP_API_KEY": "secret",
                    "MCP_ALLOWED_PATH_PREFIXES": "allowed/",
                    "RERANKING": "0",
                },
                clear=False,
            ),
        ):
            cache_root = Path(temp_dir)
            optimized = cache_root / "subdir" / "model_optimized.onnx"
            optimized.parent.mkdir(parents=True)
            optimized.write_text("bad", encoding="utf-8")

            server = mcp_server.build_server()

            search_tool = next(tool for tool in server._tools if tool.__name__ == "search")
            fetch_tool = next(tool for tool in server._tools if tool.__name__ == "fetch")
            health_route = server.routes[("/health", "GET")]
            search_route = server.routes[("/search", "GET")]

            search_payload = json.loads(search_tool("alpha")[0]["text"])
            fetch_payload = json.loads(fetch_tool("child-1")[0]["text"])
            missing_payload = json.loads(fetch_tool("missing")[0]["text"])

            unauthorized = asyncio.run(health_route(FakeHTTPRequest(headers={})))
            authorized = asyncio.run(
                health_route(FakeHTTPRequest(headers={"x-api-key": "secret"}))
            )
            search_response = asyncio.run(
                search_route(
                    FakeHTTPRequest(
                        headers={"x-api-key": "secret"},
                        query_params={"query": "alpha", "top_k": "bad"},
                    )
                )
            )

        self.assertFalse(optimized.exists())
        self.assertEqual(
            search_payload["results"],
            [{"id": "child-1", "title": "Allowed child", "url": "allowed/doc.txt"}],
        )
        self.assertEqual(fetch_payload["id"], "parent-1")
        self.assertTrue(fetch_payload["metadata"]["untrusted"])
        self.assertEqual(fetch_payload["metadata"]["tool"], "fetch")
        self.assertEqual(missing_payload["metadata"]["error"], "not_found")
        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(authorized.content, {"status": "ok"})
        self.assertEqual(search_response.content["results"][0]["id"], "child-1")

    def test_mcp_server_post_routes_middleware_and_main_cover_extra_paths(self) -> None:
        current_request: dict[str, object] = {}

        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=(
                lambda text, _index: (
                    [4.0, 1.0] if text.startswith("allowed") else [float(len(text) or 1), 0.5]
                )
            ),
        )

        fake_qdrant_models = build_fake_qdrant_model_namespace()

        def extra_scroll_handler(client, _kwargs: dict[str, object]):
            if client.scroll_call_count == 1:
                raise RuntimeError("scroll failed")
            return (
                [
                    build_fake_qdrant_hit(
                        id="kw-1",
                        payload={
                            "text": "allowed keyword text",
                            "title": "Allowed keyword",
                            "source_path": "allowed/doc.txt",
                        },
                    )
                ],
                None,
            )

        def extra_query_points_handler(_client, _kwargs: dict[str, object]):
            return types.SimpleNamespace(
                points=[
                    build_fake_qdrant_hit(
                        id="child-1",
                        score=0.8,
                        payload={
                            "title": "Allowed child",
                            "source_path": "allowed/doc.txt",
                            "text": "allowed child body",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="child-2",
                        score=0.7,
                        payload={
                            "title": "Denied child",
                            "source_path": "denied/doc.txt",
                            "text": "denied child body",
                        },
                    ),
                ]
            )

        def extra_retrieve_handler(
            _client,
            ids: list[str],
            _kwargs: dict[str, object],
        ):
            if ids == ["child-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed child",
                            "text": "allowed child body",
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
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed parent",
                            "text": "allowed parent body",
                            "page_start": 1,
                            "page_end": 4,
                        },
                    )
                ]
            if ids == ["blocked"]:
                return [
                    build_fake_qdrant_hit(
                        id="blocked",
                        payload={
                            "source_path": "denied/doc.txt",
                            "title": "Denied",
                            "text": "secret",
                        },
                    )
                ]
            return []

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            scroll_handler=extra_scroll_handler,
            query_points_handler=extra_query_points_handler,
            retrieve_handler=extra_retrieve_handler,
        )

        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_extra_module",
            qdrant_models=fake_qdrant_models,
            qdrant_exceptions=types.SimpleNamespace(ResponseHandlingException=RuntimeError),
        )
        embeddings_module = load_embeddings_source_module(
            "test_mcp_server_extra_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )

        mcp_server = load_mcp_server_source_module(
            "test_mcp_server_extra_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url, timeout=None: FakeQdrantClient(
                    url=qdrant_url,
                    api_key=os.environ.get("QDRANT_API_KEY"),
                    timeout=timeout,
                ),
            ),
            retrieval_runtime_module=retrieval_runtime,
            get_http_request=lambda: current_request["request"],
        )

        async def allow_next(_context: object) -> str:
            return "allowed"

        async def deny_next(_context: object) -> str:
            return "nope"

        with patch.dict(
            os.environ,
            {
                "MCP_API_KEY": "secret",
                "MCP_ALLOWED_CIDRS": "10.0.0.0/8",
                "MCP_ALLOWED_PATH_PREFIXES": "allowed/",
                "HYBRID_RETRIEVAL": "1",
                "RERANKING": "1",
                "RERANK_TOP_N": "2",
                "SEARCH_TOP_K": "3",
                "MCP_PORT": "9393",
                "MCP_SSE_PATH": "/events/",
            },
            clear=False,
        ):
            server = mcp_server.build_server()

            search_tool = next(tool for tool in server._tools if tool.__name__ == "search")
            fetch_tool = next(tool for tool in server._tools if tool.__name__ == "fetch")
            search_post = server.routes[("/search", "POST")]
            fetch_post = server.routes[("/fetch", "POST")]
            health_route = server.routes[("/health", "GET")]
            redirect_route = server.routes[("/sse", "GET")]

            current_request["request"] = FakeHTTPRequest(
                headers={"authorization": "Bearer secret"},
                client_host="10.1.2.3",
            )
            middleware_result = asyncio.run(
                server.middleware[0].on_request(
                    object(),
                    allow_next,
                )
            )
            current_request["request"] = FakeHTTPRequest(
                headers={},
                client_host="192.168.1.5",
            )
            with self.assertRaises(FakeToolError):
                asyncio.run(server.middleware[0].on_request(object(), deny_next))

            search_response = asyncio.run(
                search_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        body={"text": "allowed query", "top_k": 2},
                    )
                )
            )
            empty_response = asyncio.run(
                search_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        json_error=True,
                    )
                )
            )
            fetch_response = asyncio.run(
                fetch_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        body={"id": "child-1"},
                    )
                )
            )
            blocked_fetch = asyncio.run(
                fetch_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        body={"id": "blocked"},
                    )
                )
            )
            denied_health = asyncio.run(
                health_route(FakeHTTPRequest(headers={}, client_host="192.168.1.5"))
            )
            redirect_response = asyncio.run(
                redirect_route(
                    FakeHTTPRequest(
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        query_params={"api_key": "secret"},
                    )
                )
            )
            empty_search_payload = json.loads(search_tool("   ")[0]["text"])
            blocked_fetch_payload = json.loads(fetch_tool("blocked")[0]["text"])

            run_server = FakeFastMCP()
            with patch.object(mcp_server, "build_server", return_value=run_server):
                mcp_server.main()

        self.assertEqual(middleware_result, "allowed")
        self.assertEqual(search_response.content["results"][0]["id"], "child-1")
        self.assertEqual(len(search_response.content["results"]), 1)
        self.assertEqual(empty_response.content, {"results": []})
        self.assertEqual(fetch_response.content["id"], "parent-1")
        self.assertEqual(blocked_fetch.content["error"], "not_found")
        self.assertEqual(denied_health.status_code, 401)
        self.assertEqual(redirect_response.url, "/sse/")
        self.assertEqual(empty_search_payload["results"], [])
        self.assertEqual(blocked_fetch_payload["metadata"]["error"], "not_found")
        self.assertEqual(
            run_server.run_kwargs,
            {"transport": "sse", "host": "0.0.0.0", "port": 9393, "path": "/events/"},
        )


if __name__ == "__main__":
    unittest.main()
