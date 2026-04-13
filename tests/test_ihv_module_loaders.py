"""Shared path and source-module loaders for focused repository tests."""

from __future__ import annotations

import importlib.util
import sys
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

from tests.test_ihv_test_doubles import (
    FakeFastMCP,
    FakeHTTPRequest,
    FakeHTTPResponse,
    FakeJSONResponse,
    FakeRedirectResponse,
    FakeResponseHandlingException,
    FakeRetrievalRuntimeConfig,
    FakeToolError,
    build_fake_qdrant_model_namespace,
    make_recording_qdrant_client_class,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_module_from_path(
    module_name: str,
    module_path: Path,
    *,
    stub_modules: dict[str, object] | None = None,
) -> Any:
    """Load a module from a file path with optional temporary import stubs."""
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    package_parts = module_name.split(".")[:-1]
    package_modules: dict[str, types.ModuleType] = {}
    package_path = module_path.parent
    for package_name in reversed(package_parts):
        package_module = types.ModuleType(package_name)
        package_module.__path__ = [str(package_path)]
        package_modules[package_name] = package_module
        package_path = package_path.parent

    with patch.dict(sys.modules, {**package_modules, **(stub_modules or {})}, clear=False):
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        parent_name = module_name.rpartition(".")[0]
        if parent_name:
            parent_module = sys.modules[parent_name]
            setattr(parent_module, module_name.rpartition(".")[2], module)
    return module


def repo_path(*parts: str | Path) -> Path:
    """Return an absolute path inside the workspace repository."""
    return REPO_ROOT.joinpath(*parts) if parts else REPO_ROOT


def ihv_source_path(module_filename: str) -> Path:
    """Return the path to a module under `mcp/src/ihv`."""
    return repo_path("mcp", "src", "ihv", module_filename)


def load_repo_module(
    module_name: str,
    *path_parts: str | Path,
    stub_modules: dict[str, object] | None = None,
) -> Any:
    """Load a module from a repository-relative path with optional import stubs."""
    return load_module_from_path(
        module_name,
        repo_path(*path_parts),
        stub_modules=stub_modules,
    )


def load_ihv_source_module(
    module_name: str,
    module_filename: str,
    *,
    stub_modules: dict[str, object] | None = None,
) -> Any:
    """Load a module from `mcp/src/ihv` with optional import stubs."""
    return load_module_from_path(
        module_name,
        ihv_source_path(module_filename),
        stub_modules=stub_modules,
    )


def load_embeddings_source_module(
    module_name: str,
    *,
    text_embedding: object | None = None,
) -> Any:
    """Load `embeddings.py` with a stubbed fastembed dependency."""
    if text_embedding is None:

        class _DummyTextEmbedding:
            def __init__(self, **_kwargs) -> None:
                return None

        text_embedding = _DummyTextEmbedding

    return load_ihv_source_module(
        module_name,
        "embeddings.py",
        stub_modules={
            "fastembed": types.SimpleNamespace(TextEmbedding=text_embedding),
        },
    )


def load_qdrant_helpers_source_module(
    module_name: str,
    *,
    qdrant_client: object,
    qdrant_models: object,
) -> Any:
    """Load `qdrant_helpers.py` with stubbed qdrant client dependencies."""
    return load_ihv_source_module(
        module_name,
        "qdrant_helpers.py",
        stub_modules={
            "qdrant_client": qdrant_client,
            "qdrant_client.http.models": qdrant_models,
        },
    )


def load_qdrant_helpers_with_recording_client(
    module_name: str,
    *,
    missing_on_get: bool = False,
    delete_collection_error_factory: Callable[[], Exception] | None = None,
    deleted_collection_attr: str = "deleted_collections",
    deleted_selector_attr: str = "deleted_selectors",
    delete_log_attr: str | None = None,
) -> tuple[Any, type[Any]]:
    """Load `qdrant_helpers.py` with a recording fake client and shared model stubs."""
    if delete_collection_error_factory is None:
        fake_qdrant_client = make_recording_qdrant_client_class(
            missing_on_get=missing_on_get,
            deleted_collection_attr=deleted_collection_attr,
            deleted_selector_attr=deleted_selector_attr,
            delete_log_attr=delete_log_attr,
        )
    else:
        fake_qdrant_client = make_recording_qdrant_client_class(
            missing_on_get=missing_on_get,
            delete_collection_error_factory=delete_collection_error_factory,
            deleted_collection_attr=deleted_collection_attr,
            deleted_selector_attr=deleted_selector_attr,
            delete_log_attr=delete_log_attr,
        )
    module = load_qdrant_helpers_source_module(
        module_name,
        qdrant_client=types.SimpleNamespace(QdrantClient=fake_qdrant_client),
        qdrant_models=build_fake_qdrant_model_namespace(),
    )
    return module, fake_qdrant_client


def load_indexing_runtime_source_module(
    module_name: str,
    *,
    embeddings_module: object,
    qdrant_helpers_module: object,
) -> Any:
    """Load `indexing_runtime.py` with stubbed helper module dependencies."""
    return load_ihv_source_module(
        module_name,
        "indexing_runtime.py",
        stub_modules={
            "ihv.embeddings": embeddings_module,
            "ihv.qdrant_helpers": qdrant_helpers_module,
        },
    )


def load_retrieval_runtime_source_module(
    module_name: str,
    *,
    qdrant_models: object | None = None,
    qdrant_exceptions: object | None = None,
) -> Any:
    """Load `retrieval_runtime.py` with stubbed qdrant response types."""
    if qdrant_models is None:
        qdrant_models = build_fake_qdrant_model_namespace()
    if qdrant_exceptions is None:
        qdrant_exceptions = types.SimpleNamespace(
            ResponseHandlingException=FakeResponseHandlingException,
        )

    return load_ihv_source_module(
        module_name,
        "retrieval_runtime.py",
        stub_modules={
            "qdrant_client.http.models": qdrant_models,
            "qdrant_client.http.exceptions": qdrant_exceptions,
        },
    )


def load_mcp_server_config_source_module(
    module_name: str,
    *,
    retrieval_runtime_module: object | None = None,
) -> Any:
    """Load `mcp_server_config.py` with a stubbed retrieval config dependency."""
    if retrieval_runtime_module is None:
        retrieval_runtime_module = types.SimpleNamespace(
            RetrievalRuntimeConfig=FakeRetrievalRuntimeConfig,
        )

    return load_ihv_source_module(
        module_name,
        "mcp_server_config.py",
        stub_modules={
            "ihv.retrieval_runtime": retrieval_runtime_module,
        },
    )


def load_mcp_server_auth_source_module(
    module_name: str,
    *,
    config_module: object | None = None,
    get_http_request: object | None = None,
    tool_error_type: type[Exception] = FakeToolError,
    request_type: object = FakeHTTPRequest,
    json_response_type: object = FakeJSONResponse,
    response_type: object = FakeHTTPResponse,
) -> Any:
    """Load `mcp_server_auth.py` with shared FastMCP and Starlette stubs."""
    if config_module is None:
        config_module = load_mcp_server_config_source_module(
            f"{module_name}_config",
        )

    if get_http_request is None:

        def _get_http_request() -> None:
            return None

        get_http_request = _get_http_request

    return load_ihv_source_module(
        module_name,
        "mcp_server_auth.py",
        stub_modules={
            "fastmcp.exceptions": types.SimpleNamespace(ToolError=tool_error_type),
            "fastmcp.server.dependencies": types.SimpleNamespace(
                get_http_request=get_http_request,
            ),
            "fastmcp.server.middleware": types.SimpleNamespace(
                Middleware=object,
                MiddlewareContext=object,
            ),
            "ihv.mcp_server_config": config_module,
            "starlette.requests": types.SimpleNamespace(Request=request_type),
            "starlette.responses": types.SimpleNamespace(
                JSONResponse=json_response_type,
                Response=response_type,
            ),
        },
    )


def load_mcp_server_http_source_module(
    module_name: str,
    *,
    auth_module: object | None = None,
    fastmcp_class: object = FakeFastMCP,
    request_type: object = FakeHTTPRequest,
    json_response_type: object = FakeJSONResponse,
    redirect_response_type: object = FakeRedirectResponse,
    response_type: object = FakeHTTPResponse,
) -> Any:
    """Load `mcp_server_http.py` with shared auth and Starlette stubs."""
    if auth_module is None:
        auth_module = load_mcp_server_auth_source_module(
            f"{module_name}_auth",
            request_type=request_type,
            json_response_type=json_response_type,
            response_type=response_type,
        )

    return load_ihv_source_module(
        module_name,
        "mcp_server_http.py",
        stub_modules={
            "fastmcp": types.SimpleNamespace(FastMCP=fastmcp_class),
            "ihv.mcp_server_auth": auth_module,
            "starlette.requests": types.SimpleNamespace(Request=request_type),
            "starlette.responses": types.SimpleNamespace(
                JSONResponse=json_response_type,
                RedirectResponse=redirect_response_type,
                Response=response_type,
            ),
        },
    )


def load_mcp_server_source_module(
    module_name: str,
    *,
    embeddings_module: object | None = None,
    qdrant_helpers_module: object | None = None,
    retrieval_runtime_module: object | None = None,
    fastmcp_class: object = FakeFastMCP,
    tool_error_type: type[Exception] = FakeToolError,
    get_http_request: object | None = None,
    request_type: object = FakeHTTPRequest,
    json_response_type: object = FakeJSONResponse,
    redirect_response_type: object = FakeRedirectResponse,
    response_type: object = FakeHTTPResponse,
) -> Any:
    """Load `mcp_server.py` with shared MCP, Starlette, and retrieval stubs."""
    if embeddings_module is None:
        embeddings_module = types.SimpleNamespace(
            create_text_embedder=lambda **_kwargs: object(),
            load_embedding_runtime_config=lambda: object(),
        )
    if qdrant_helpers_module is None:
        qdrant_helpers_module = types.SimpleNamespace(
            build_qdrant_client=lambda **_kwargs: object()
        )
    if retrieval_runtime_module is None:
        retrieval_runtime_module = types.SimpleNamespace(
            RetrievalRuntime=object,
            RetrievalRuntimeConfig=FakeRetrievalRuntimeConfig,
        )
    if get_http_request is None:

        def _get_http_request() -> None:
            return None

        get_http_request = _get_http_request

    return load_ihv_source_module(
        module_name,
        "mcp_server.py",
        stub_modules={
            "fastmcp": types.SimpleNamespace(FastMCP=fastmcp_class),
            "fastmcp.exceptions": types.SimpleNamespace(ToolError=tool_error_type),
            "fastmcp.server.dependencies": types.SimpleNamespace(
                get_http_request=get_http_request,
            ),
            "fastmcp.server.middleware": types.SimpleNamespace(
                Middleware=object,
                MiddlewareContext=object,
            ),
            "ihv.embeddings": embeddings_module,
            "ihv.qdrant_helpers": qdrant_helpers_module,
            "ihv.retrieval_runtime": retrieval_runtime_module,
            "starlette.requests": types.SimpleNamespace(Request=request_type),
            "starlette.responses": types.SimpleNamespace(
                JSONResponse=json_response_type,
                RedirectResponse=redirect_response_type,
                Response=response_type,
            ),
        },
    )
