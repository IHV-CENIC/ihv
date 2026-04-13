"""Targeted tests for shared embedding runtime helpers."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_ihv_module_loaders import load_embeddings_source_module


class EmbeddingRuntimeHelperTests(unittest.TestCase):
    """Cover the shared embedding runtime configuration helpers."""

    def test_load_embedding_runtime_config_parses_env(self) -> None:
        embeddings = load_embeddings_source_module("test_embeddings_runtime_parse")

        with patch.dict(
            os.environ,
            {
                "EMBEDDING_THREADS": "4",
                "EMBEDDING_CUDA": "true",
                "EMBEDDING_DEVICE_IDS": "0, 2,invalid,7",
                "EMBEDDING_BATCH_SIZE": "16",
            },
            clear=False,
        ):
            config = embeddings.load_embedding_runtime_config()

        self.assertEqual(config.threads, 4)
        self.assertTrue(config.cuda)
        self.assertEqual(config.device_ids, (0, 2, 7))
        self.assertEqual(config.batch_size, 16)

    def test_load_embedding_runtime_config_uses_defaults_for_invalid_values(self) -> None:
        embeddings = load_embeddings_source_module("test_embeddings_runtime_defaults")

        with patch.dict(
            os.environ,
            {
                "EMBEDDING_THREADS": "0",
                "EMBEDDING_CUDA": "nope",
                "EMBEDDING_DEVICE_IDS": "none",
                "EMBEDDING_BATCH_SIZE": "-1",
            },
            clear=False,
        ):
            config = embeddings.load_embedding_runtime_config(default_batch_size=32)

        self.assertIsNone(config.threads)
        self.assertFalse(config.cuda)
        self.assertIsNone(config.device_ids)
        self.assertEqual(config.batch_size, 32)

    def test_create_text_embedder_retries_invalid_protobuf_and_purges_cache(self) -> None:
        embeddings = load_embeddings_source_module("test_embeddings_runtime_retry")
        runtime_config = embeddings.EmbeddingRuntimeConfig(
            threads=2,
            cuda=True,
            device_ids=(0, 3),
            batch_size=8,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            cache_root = Path(temp_dir)
            optimized = cache_root / "nested" / "model_optimized.onnx"
            optimized.parent.mkdir(parents=True)
            optimized.write_text("bad", encoding="utf-8")

            calls: list[dict[str, object]] = []
            sentinel = object()

            def fake_text_embedding(**kwargs):
                calls.append(kwargs)
                if len(calls) == 1:
                    raise RuntimeError("InvalidProtobuf: cached model is corrupt")
                return sentinel

            with (
                patch.dict(
                    os.environ,
                    {"FASTEMBED_CACHE_PATH": temp_dir},
                    clear=False,
                ),
                patch.object(
                    embeddings,
                    "TextEmbedding",
                    side_effect=fake_text_embedding,
                ),
            ):
                embedder = embeddings.create_text_embedder(
                    model_name="test-model",
                    runtime_config=runtime_config,
                    retry_invalid_protobuf=True,
                )

        self.assertIs(embedder, sentinel)
        self.assertFalse(optimized.exists())
        self.assertEqual(
            calls,
            [
                {
                    "model_name": "test-model",
                    "threads": 2,
                    "cuda": True,
                    "device_ids": [0, 3],
                },
                {
                    "model_name": "test-model",
                    "threads": 2,
                    "cuda": True,
                    "device_ids": [0, 3],
                },
            ],
        )

    def test_create_text_embedder_reraises_non_protobuf_errors(self) -> None:
        embeddings = load_embeddings_source_module("test_embeddings_runtime_reraise")
        runtime_config = embeddings.EmbeddingRuntimeConfig(batch_size=8)

        with patch.object(
            embeddings,
            "TextEmbedding",
            side_effect=RuntimeError("boom"),
        ) as patched_text_embedding:
            with self.assertRaisesRegex(RuntimeError, "boom"):
                embeddings.create_text_embedder(
                    model_name="test-model",
                    runtime_config=runtime_config,
                    retry_invalid_protobuf=True,
                )

        self.assertEqual(patched_text_embedding.call_count, 1)


if __name__ == "__main__":
    unittest.main()
