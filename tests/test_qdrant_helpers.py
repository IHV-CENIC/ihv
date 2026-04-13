"""Focused tests for shared Qdrant helper utilities."""

from __future__ import annotations

from dataclasses import dataclass
import os
import types
import unittest
from unittest.mock import patch

from tests.test_ihv_module_loaders import load_qdrant_helpers_with_recording_client


class QdrantHelperTests(unittest.TestCase):
    """Exercise the shared Qdrant client and payload helpers."""

    def test_build_qdrant_client_uses_env_api_key_and_integer_timeout(self) -> None:
        qdrant_helpers, fake_client_type = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_build",
            delete_log_attr="deleted",
        )

        with patch.dict(os.environ, {"QDRANT_API_KEY": "secret"}, clear=False):
            client = qdrant_helpers.build_qdrant_client(
                qdrant_url="http://qdrant",
                timeout=30.9,
            )

        self.assertIsInstance(client, fake_client_type)
        self.assertEqual(client.kwargs["url"], "http://qdrant")
        self.assertEqual(client.kwargs["api_key"], "secret")
        self.assertEqual(client.kwargs["timeout"], 30)

    def test_ensure_collection_creates_missing_and_skips_existing(self) -> None:
        qdrant_helpers, fake_client_type = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_ensure",
            delete_log_attr="deleted",
        )
        missing_client = fake_client_type(url="http://qdrant", api_key=None)
        missing_client.raise_on_get = True

        qdrant_helpers.ensure_collection(
            missing_client,
            collection="docs",
            vector_size=384,
        )

        self.assertEqual(missing_client.created[0][0], "docs")
        self.assertEqual(missing_client.created[0][1].size, 384)
        self.assertEqual(missing_client.created[0][1].distance, "cosine")

        existing_client = fake_client_type(url="http://qdrant", api_key=None)
        qdrant_helpers.ensure_collection(
            existing_client,
            collection="docs",
            vector_size=384,
        )
        self.assertEqual(existing_client.created, [])

    def test_delete_doc_points_and_recreate_collection_helpers(self) -> None:
        qdrant_helpers, fake_client_type = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_delete",
            delete_log_attr="deleted",
        )
        client = fake_client_type(url="http://qdrant", api_key=None)

        qdrant_helpers.delete_doc_points(
            client,
            collection="docs",
            doc_id="doc-123",
        )
        qdrant_helpers.recreate_collection_if_requested(
            client,
            collection="docs",
            recreate_collection=True,
        )
        qdrant_helpers.recreate_collection_if_requested(
            client,
            collection="skip",
            recreate_collection=False,
        )

        deleted_collection, selector = client.deleted[0]
        self.assertEqual(deleted_collection, "docs")
        self.assertEqual(selector.must[0].key, "doc_id")
        self.assertEqual(selector.must[0].match.value, "doc-123")
        self.assertEqual(client.deleted[1:], ["docs"])

    def test_build_chunk_payload_keeps_shared_fields_and_applies_overrides(self) -> None:
        qdrant_helpers, _ = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_payload",
            delete_log_attr="deleted",
        )

        @dataclass(frozen=True)
        class FakeChunk:
            chunk_id: str
            source_path: str
            text: str

        payload = qdrant_helpers.build_chunk_payload(
            FakeChunk(
                chunk_id="chunk-1",
                source_path="images/frame.jpg",
                text="caption text",
            ),
            doc_type="image",
            path="override/frame.jpg",
            extra_fields={"image_url": "images/frame.jpg", "width": 320},
        )

        self.assertNotIn("chunk_id", payload)
        self.assertEqual(payload["doc_type"], "image")
        self.assertEqual(payload["path"], "override/frame.jpg")
        self.assertEqual(payload["source_path"], "images/frame.jpg")
        self.assertEqual(payload["image_url"], "images/frame.jpg")
        self.assertEqual(payload["width"], 320)

    def test_payload_factories_specialize_paper_and_code_payloads(self) -> None:
        qdrant_helpers, _ = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_payload_factories",
            delete_log_attr="deleted",
        )

        @dataclass(frozen=True)
        class FakeChunk:
            chunk_id: str
            source_path: str
            title: str
            page_start: int
            page_end: int
            text: str

        parent_chunk = FakeChunk(
            chunk_id="parent-1",
            source_path="papers/demo.pdf",
            title="Demo",
            page_start=1,
            page_end=3,
            text="parent text",
        )
        child_chunk = FakeChunk(
            chunk_id="child-1",
            source_path="papers/demo.pdf",
            title="pkg.module.demo",
            page_start=2,
            page_end=2,
            text="child text",
        )

        parent_payload = qdrant_helpers.build_paper_payload_factory(
            level="parent",
            target_tokens=200,
            parent_target_tokens=400,
        )(parent_chunk)
        child_payload = qdrant_helpers.build_paper_payload_factory(
            level="child",
            target_tokens=200,
            parent_target_tokens=400,
            resolve_parent_chunk_id=lambda _chunk: "parent-1",
        )(child_chunk)
        code_payload = qdrant_helpers.build_code_payload_factory()(child_chunk)

        self.assertEqual(parent_payload["chunk_level"], "parent")
        self.assertEqual(parent_payload["chunk_target_tokens"], 400)
        self.assertEqual(parent_payload["parent_chunk_id"], "parent-1")
        self.assertEqual(child_payload["chunk_level"], "child")
        self.assertEqual(child_payload["chunk_target_tokens"], 200)
        self.assertEqual(child_payload["parent_chunk_id"], "parent-1")
        self.assertEqual(code_payload["module"], "pkg.module")
        self.assertEqual(code_payload["symbol_name"], "demo")
        self.assertEqual(code_payload["line_start"], 2)
        self.assertEqual(code_payload["line_end"], 2)

    def test_payload_factories_specialize_image_and_video_payloads(self) -> None:
        qdrant_helpers, _ = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_media_payloads",
            delete_log_attr="deleted",
        )

        @dataclass(frozen=True)
        class FakeChunk:
            chunk_id: str
            source_path: str
            text: str

        chunk = FakeChunk(
            chunk_id="chunk-1",
            source_path="media/frame.jpg",
            text="payload text",
        )

        image_payload = qdrant_helpers.build_image_payload_factory(
            image_url="media/frame.jpg",
            width=320,
            height=160,
            image_format="JPEG",
        )(chunk)
        video_payload = qdrant_helpers.build_video_payload_factory(
            video_url="media/demo.mp4",
        )(chunk)

        self.assertEqual(image_payload["doc_type"], "image")
        self.assertEqual(image_payload["image_url"], "media/frame.jpg")
        self.assertEqual(image_payload["width"], 320)
        self.assertEqual(image_payload["height"], 160)
        self.assertEqual(image_payload["format"], "JPEG")
        self.assertEqual(video_payload["doc_type"], "video")
        self.assertEqual(video_payload["video_url"], "media/demo.mp4")

    def test_build_paper_payload_factory_rejects_invalid_levels(self) -> None:
        qdrant_helpers, _ = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_payload_levels",
            delete_log_attr="deleted",
        )

        with self.assertRaises(ValueError):
            qdrant_helpers.build_paper_payload_factory(
                level="section",
                target_tokens=200,
                parent_target_tokens=400,
            )

    def test_upsert_embedded_chunks_batches_once_per_doc_state(self) -> None:
        qdrant_helpers, fake_client_type = load_qdrant_helpers_with_recording_client(
            "test_qdrant_helpers_upsert",
            delete_log_attr="deleted",
        )
        client = fake_client_type(url="http://qdrant", api_key=None)
        client.raise_on_get = True

        class FakeEmbedder:
            def embed(self, texts: list[str]):
                for text in texts:
                    yield types.SimpleNamespace(
                        tolist=lambda text=text: [float(len(text)), 1.0]
                    )

        chunks = [
            types.SimpleNamespace(chunk_id="chunk-1", text="alpha"),
            types.SimpleNamespace(chunk_id="chunk-2", text="beta"),
        ]
        extra_chunk = [types.SimpleNamespace(chunk_id="chunk-3", text="gamma")]

        state = qdrant_helpers.upsert_embedded_chunks(
            client=client,
            collection="docs",
            chunks=chunks,
            embedder=FakeEmbedder(),
            batch_size=2,
            build_payload=lambda chunk: {"text": chunk.text},
            doc_id="doc-123",
        )
        state = qdrant_helpers.upsert_embedded_chunks(
            client=client,
            collection="docs",
            chunks=extra_chunk,
            embedder=FakeEmbedder(),
            batch_size=2,
            build_payload=lambda chunk: {"text": chunk.text},
            doc_id="doc-123",
            state=state,
        )

        self.assertTrue(state.collection_ready)
        self.assertEqual(state.vector_size, 2)
        self.assertEqual(len(client.created), 1)
        self.assertEqual(len(client.deleted), 1)
        self.assertEqual(client.deleted[0][1].must[0].match.value, "doc-123")
        self.assertEqual(len(client.upserts), 2)
        self.assertEqual(client.upserts[0][0], "docs")
        self.assertEqual([point.id for point in client.upserts[0][1]], ["chunk-1", "chunk-2"])
        self.assertEqual(client.upserts[1][1][0].payload["text"], "gamma")


if __name__ == "__main__":
    unittest.main()
