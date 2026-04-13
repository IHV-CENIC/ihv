"""Focused tests for shared indexer entrypoint helpers."""

from __future__ import annotations

import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import sentinel

from tests.test_ihv_module_loaders import load_ihv_source_module


@dataclass(frozen=True)
class FakeIndexingPathResult:
    """Minimal stand-in for the runtime's indexing path result dataclass."""

    status: str
    doc_id: str | None
    chunks: int
    error: str | None = None
    extra_fields: dict[str, object] | None = None


def load_entrypoint_helpers(
    module_name: str,
    *,
    run_indexer: object | None = None,
    iter_files_by_extensions: object | None = None,
) -> Any:
    """Load the helper module with stubbed runtime and discovery dependencies."""
    if run_indexer is None:
        run_indexer = lambda **_kwargs: {}  # noqa: E731
    if iter_files_by_extensions is None:
        iter_files_by_extensions = lambda *_args, **_kwargs: []  # noqa: E731

    runtime_stub = types.SimpleNamespace(
        IndexingRunContext=object,
        IndexingPathResult=FakeIndexingPathResult,
        run_indexer=run_indexer,
    )

    return load_ihv_source_module(
        module_name,
        "indexer_entrypoint_helpers.py",
        stub_modules={
            "ihv.indexing_runtime": runtime_stub,
            "ihv.file_discovery": types.SimpleNamespace(
                iter_files_by_extensions=iter_files_by_extensions,
            ),
        },
    )


class IndexerEntrypointHelperTests(unittest.TestCase):
    """Exercise the shared discovery-to-runtime indexer entrypoint helpers."""

    def test_resolve_file_extensions_copies_defaults_and_overrides(self) -> None:
        helpers = load_entrypoint_helpers("test_indexer_entrypoint_ext_module")

        defaults = [".pdf"]
        resolved_defaults = helpers.resolve_file_extensions(
            None,
            default_extensions=defaults,
        )
        resolved_defaults.append(".txt")
        override = helpers.resolve_file_extensions(
            [".py", ".sh"],
            default_extensions=defaults,
        )

        self.assertEqual(defaults, [".pdf"])
        self.assertEqual(resolved_defaults, [".pdf", ".txt"])
        self.assertEqual(override, [".py", ".sh"])

    def test_run_discovered_indexer_routes_discovery_into_runtime(self) -> None:
        recorded: dict[str, object] = {}

        def fake_iter_files_by_extensions(root_dir: Path, *, extensions: list[str]):
            recorded["root_dir"] = root_dir
            recorded["extensions"] = list(extensions)
            return [Path("one.pdf"), Path("two.pdf")]

        def fake_run_indexer(**kwargs):
            recorded["run_indexer_kwargs"] = kwargs
            return {"processed": 1, "collection": kwargs["collection"]}

        helpers = load_entrypoint_helpers(
            "test_indexer_entrypoint_runtime_module",
            run_indexer=fake_run_indexer,
            iter_files_by_extensions=fake_iter_files_by_extensions,
        )

        result = helpers.run_discovered_indexer(
            root_dir=Path("papers"),
            extensions=[".pdf"],
            state_path=Path("state.json"),
            current_config={"chunk_schema_version": 2},
            qdrant_url="http://qdrant",
            collection="papers",
            embedding_model="test-model",
            recreate_collection=True,
            force_reindex=False,
            max_files=3,
            process_path=sentinel.process_path,
        )

        self.assertEqual(recorded["root_dir"], Path("papers"))
        self.assertEqual(recorded["extensions"], [".pdf"])
        self.assertEqual(
            recorded["run_indexer_kwargs"],
            {
                "state_path": Path("state.json"),
                "current_config": {"chunk_schema_version": 2},
                "qdrant_url": "http://qdrant",
                "collection": "papers",
                "embedding_model": "test-model",
                "recreate_collection": True,
                "paths": [Path("one.pdf"), Path("two.pdf")],
                "force_reindex": False,
                "max_files": 3,
                "process_path": sentinel.process_path,
            },
        )
        self.assertEqual(result, {"processed": 1, "collection": "papers"})

    def test_run_indexer_entrypoint_builds_config_after_extension_resolution(self) -> None:
        recorded: dict[str, object] = {}

        def fake_iter_files_by_extensions(root_dir: Path, *, extensions: list[str]):
            recorded["root_dir"] = root_dir
            recorded["extensions"] = list(extensions)
            return [Path("demo.py")]

        def fake_run_indexer(**kwargs):
            recorded["run_indexer_kwargs"] = kwargs
            return {"processed": 2, "collection": kwargs["collection"]}

        def fake_build_current_config(file_extensions: list[str]) -> dict[str, object]:
            recorded["build_current_config_extensions"] = list(file_extensions)
            return {
                "chunk_schema_version": 3,
                "extensions": list(file_extensions),
            }

        helpers = load_entrypoint_helpers(
            "test_indexer_entrypoint_wrapper_module",
            run_indexer=fake_run_indexer,
            iter_files_by_extensions=fake_iter_files_by_extensions,
        )

        result = helpers.run_indexer_entrypoint(
            root_dir=Path("repo"),
            extensions=None,
            default_extensions=[".py", ".sh"],
            state_path=Path("state.json"),
            qdrant_url="http://qdrant",
            collection="code",
            embedding_model="test-model",
            recreate_collection=False,
            force_reindex=True,
            max_files=5,
            build_current_config=fake_build_current_config,
            process_path=sentinel.process_path,
        )

        self.assertEqual(recorded["root_dir"], Path("repo"))
        self.assertEqual(recorded["extensions"], [".py", ".sh"])
        self.assertEqual(recorded["build_current_config_extensions"], [".py", ".sh"])
        self.assertEqual(
            recorded["run_indexer_kwargs"],
            {
                "state_path": Path("state.json"),
                "current_config": {
                    "chunk_schema_version": 3,
                    "extensions": [".py", ".sh"],
                },
                "qdrant_url": "http://qdrant",
                "collection": "code",
                "embedding_model": "test-model",
                "recreate_collection": False,
                "paths": [Path("demo.py")],
                "force_reindex": True,
                "max_files": 5,
                "process_path": sentinel.process_path,
            },
        )
        self.assertEqual(result, {"processed": 2, "collection": "code"})


if __name__ == "__main__":
    unittest.main()
