"""Shared fake classes and builder helpers for focused repository tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import types
from typing import Any


class FakeMatchValue:
    """Shared fake for Qdrant match values in focused tests."""

    def __init__(self, *, value: object) -> None:
        self.value = value


class FakeFieldCondition:
    """Shared fake for Qdrant field conditions in focused tests."""

    def __init__(self, *, key: str, match: FakeMatchValue) -> None:
        self.key = key
        self.match = match


class FakeFilter:
    """Shared fake for Qdrant filter containers in focused tests."""

    def __init__(self, *, must: list[FakeFieldCondition]) -> None:
        self.must = must


class FakeVectorParams:
    """Shared fake for Qdrant vector configuration in focused tests."""

    def __init__(self, *, size: int, distance: object) -> None:
        self.size = size
        self.distance = distance


class FakePointStruct:
    """Shared fake for Qdrant point upserts in focused tests."""

    def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
        self.id = id
        self.vector = vector
        self.payload = payload


def build_fake_qdrant_model_namespace(
    *,
    cosine_value: object = "cosine",
) -> types.SimpleNamespace:
    """Build a shared fake `qdrant_client.http.models` namespace."""
    return types.SimpleNamespace(
        Distance=types.SimpleNamespace(COSINE=cosine_value),
        FieldCondition=FakeFieldCondition,
        Filter=FakeFilter,
        MatchValue=FakeMatchValue,
        PointStruct=FakePointStruct,
        VectorParams=FakeVectorParams,
    )


def make_fake_text_embedding_class(
    *,
    vector_builder: Callable[[str, int], list[float]],
    fail_on_init_call: int | None = None,
    init_exception_factory: Callable[[], Exception] | None = None,
):
    """Build a fake `fastembed.TextEmbedding` class with configurable vectors."""

    class FakeTextEmbedding:
        instances: list["FakeTextEmbedding"] = []
        init_calls = 0

        def __init__(self, **kwargs) -> None:
            type(self).init_calls += 1
            self.kwargs = kwargs
            type(self).instances.append(self)
            if fail_on_init_call is not None and type(self).init_calls == fail_on_init_call:
                if init_exception_factory is None:
                    raise RuntimeError("fake embedder init failure")
                raise init_exception_factory()

        def embed(self, texts: list[str]):
            for index, text in enumerate(texts, start=1):
                values = list(vector_builder(text, index))
                yield types.SimpleNamespace(tolist=lambda values=values: list(values))

    return FakeTextEmbedding


def make_recording_qdrant_client_class(
    *,
    missing_on_get: bool = False,
    delete_collection_error_factory: Callable[[], Exception] | None = None,
    deleted_collection_attr: str = "deleted_collections",
    deleted_selector_attr: str = "deleted_selectors",
    delete_log_attr: str | None = None,
):
    """Build a fake Qdrant client class that records collection and upsert activity."""

    class FakeClient:
        instances: list["FakeClient"] = []

        def __init__(self, **kwargs) -> None:
            self.kwargs = kwargs
            self.created: list[tuple[str, FakeVectorParams]] = []
            setattr(self, deleted_collection_attr, [])
            setattr(self, deleted_selector_attr, [])
            if delete_log_attr is not None:
                setattr(self, delete_log_attr, [])
            self.upserts: list[tuple[str, list[object]]] = []
            self.raise_on_get = False
            type(self).instances.append(self)

        def get_collection(self, _collection_name: str) -> None:
            if missing_on_get or self.raise_on_get:
                raise RuntimeError("missing")

        def create_collection(
            self,
            collection_name: str,
            vectors_config: FakeVectorParams,
        ) -> None:
            self.created.append((collection_name, vectors_config))

        def delete_collection(self, collection_name: str) -> None:
            getattr(self, deleted_collection_attr).append(collection_name)
            if delete_log_attr is not None:
                getattr(self, delete_log_attr).append(collection_name)
            if delete_collection_error_factory is not None:
                raise delete_collection_error_factory()

        def delete(self, collection_name: str, points_selector: FakeFilter) -> None:
            getattr(self, deleted_selector_attr).append(points_selector)
            if delete_log_attr is not None:
                getattr(self, delete_log_attr).append((collection_name, points_selector))

        def upsert(self, collection_name: str, points: list[object]) -> None:
            self.upserts.append((collection_name, points))

    return FakeClient


class FakeToolError(RuntimeError):
    """Shared fake `fastmcp` tool error for server-oriented tests."""


class FakeResponseHandlingException(RuntimeError):
    """Shared fake Qdrant response-handling exception for retrieval tests."""


@dataclass(frozen=True)
class FakeRetrievalRuntimeConfig:
    """Shared fake retrieval-runtime config used by focused MCP server tests."""

    collection: str
    hybrid_enabled: bool
    bm25_refresh_seconds: int
    keyword_weight: float
    rerank_enabled: bool
    rerank_top_n_default: int
    rerank_text_chars: int
    hierarchical_enabled: bool
    hierarchical_use_child_filter: bool
    allowed_path_prefixes: tuple[str, ...]


class FakeHTTPResponse:
    """Shared fake HTTP response base for MCP server tests."""

    def __init__(self, content: object = None, status_code: int = 200) -> None:
        self.content = content
        self.status_code = status_code


class FakeJSONResponse(FakeHTTPResponse):
    """Shared fake JSON response for MCP server tests."""


class FakeRedirectResponse(FakeHTTPResponse):
    """Shared fake redirect response for MCP server tests."""

    def __init__(self, *, url: str, status_code: int) -> None:
        super().__init__(content=None, status_code=status_code)
        self.url = url


class FakeHTTPRequest:
    """Shared fake HTTP request for MCP server config and route tests."""

    def __init__(
        self,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        query_params: dict[str, object] | None = None,
        body: dict[str, object] | None = None,
        client_host: str = "127.0.0.1",
        json_error: bool = False,
    ) -> None:
        self.method = method
        self.headers = headers or {}
        self.query_params = query_params or {}
        self._body = body or {}
        self._json_error = json_error
        self.client = types.SimpleNamespace(host=client_host)

    async def json(self) -> dict[str, object]:
        if self._json_error:
            raise ValueError("bad json")
        return self._body


class FakeFastMCP:
    """Shared fake `fastmcp.FastMCP` for route registration tests."""

    def __init__(
        self,
        *_args,
        middleware: list[object] | None = None,
        **_kwargs,
    ) -> None:
        self.middleware = middleware or []
        self.routes: dict[tuple[str, str], object] = {}
        self._tools: list[object] = []
        self.run_kwargs: dict[str, object] | None = None

    def custom_route(self, path: str, *, methods: list[str], include_in_schema: bool):
        del include_in_schema

        def decorator(func):
            for method in methods:
                self.routes[(path, method)] = func
            return func

        return decorator

    def tool(self):
        def decorator(func):
            func.name = func.__name__
            self._tools.append(func)
            return func

        return decorator

    def run(self, **kwargs) -> None:
        self.run_kwargs = kwargs


def build_fake_qdrant_hit(
    *,
    id: str,
    payload: dict[str, object],
    score: float | None = None,
) -> types.SimpleNamespace:
    """Build a minimal fake Qdrant point or retrieval hit."""
    attrs: dict[str, object] = {
        "id": id,
        "payload": payload,
    }
    if score is not None:
        attrs["score"] = score
    return types.SimpleNamespace(**attrs)


def make_fake_retrieval_qdrant_client_class(
    *,
    scroll_handler: Callable[[Any, dict[str, object]], tuple[list[object], object | None]]
    | None = None,
    query_points_handler: Callable[[Any, dict[str, object]], object] | None = None,
    retrieve_handler: Callable[[Any, list[str], dict[str, object]], list[object]]
    | None = None,
):
    """Build a fake Qdrant client for retrieval-oriented tests."""

    class FakeQdrantClient:
        instances: list["FakeQdrantClient"] = []

        def __init__(self, **kwargs) -> None:
            self.kwargs = kwargs
            self.query_calls: list[dict[str, object]] = []
            self.scroll_calls: list[dict[str, object]] = []
            self.retrieve_calls: list[dict[str, object]] = []
            self.scroll_call_count = 0
            self.filtered_failed = False
            type(self).instances.append(self)

        def scroll(self, **kwargs):
            self.scroll_calls.append(kwargs)
            self.scroll_call_count += 1
            if scroll_handler is None:
                return ([], None)
            return scroll_handler(self, kwargs)

        def query_points(self, **kwargs):
            self.query_calls.append(kwargs)
            if query_points_handler is None:
                return types.SimpleNamespace(points=[])
            return query_points_handler(self, kwargs)

        def retrieve(self, *, ids: list[str], **kwargs):
            self.retrieve_calls.append({"ids": list(ids), **kwargs})
            if retrieve_handler is None:
                return []
            return retrieve_handler(self, list(ids), kwargs)

    return FakeQdrantClient
