from __future__ import annotations

from collections.abc import Iterable
from typing import Sequence

from fastembed import TextEmbedding


def embed_texts(
    texts: Sequence[str],
    *,
    model_name: str = "BAAI/bge-base-en-v1.5",
) -> list[list[float]]:
    embedder = TextEmbedding(model_name=model_name)
    vectors = []
    for vector in embedder.embed(texts):
        vectors.append(vector.tolist())
    return vectors


def embed_texts_batched(
    texts: Sequence[str],
    *,
    batch_size: int = 32,
    model_name: str = "BAAI/bge-base-en-v1.5",
) -> Iterable[list[list[float]]]:
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        yield embed_texts(batch, model_name=model_name)
