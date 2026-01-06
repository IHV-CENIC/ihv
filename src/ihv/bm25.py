from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


@dataclass(frozen=True)
class BM25Doc:
    id: str
    title: str
    url: str
    text: str


class BM25Index:
    def __init__(
        self,
        docs: list[BM25Doc],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self._docs = docs
        self._k1 = float(k1)
        self._b = float(b)

        tokenized: list[list[str]] = [tokenize(d.text) for d in docs]
        self._doc_len = [len(toks) for toks in tokenized]
        self._avgdl = (
            (sum(self._doc_len) / len(self._doc_len)) if self._doc_len else 0.0
        )

        # postings[token] -> list of (doc_idx, tf)
        postings: dict[str, list[tuple[int, int]]] = {}
        df: Counter[str] = Counter()

        for doc_idx, toks in enumerate(tokenized):
            counts = Counter(toks)
            df.update(counts.keys())
            for token, tf in counts.items():
                postings.setdefault(token, []).append((doc_idx, tf))

        self._postings = postings
        self._idf = _compute_idf(df, n_docs=len(docs))

    @property
    def docs(self) -> list[BM25Doc]:
        return self._docs

    def search(
        self, query: str, *, limit: int = 20
    ) -> list[tuple[BM25Doc, float]]:
        if not self._docs:
            return []

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        scores = [0.0] * len(self._docs)
        avgdl = self._avgdl or 1.0
        k1 = self._k1
        b = self._b

        for token in query_tokens:
            idf = self._idf.get(token)
            if idf is None:
                continue
            postings = self._postings.get(token)
            if not postings:
                continue
            for doc_idx, tf in postings:
                dl = self._doc_len[doc_idx]
                denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
                scores[doc_idx] += idf * ((tf * (k1 + 1.0)) / (denom or 1.0))

        scored = [
            (self._docs[i], s)
            for i, s in enumerate(scores)
            if s > 0.0
        ]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[: max(1, int(limit))]


def _compute_idf(df: Counter[str], *, n_docs: int) -> dict[str, float]:
    # Okapi BM25 IDF
    # idf = ln(1 + (N - df + 0.5)/(df + 0.5))
    idf: dict[str, float] = {}
    n = max(1, int(n_docs))
    for token, freq in df.items():
        idf[token] = math.log(1.0 + ((n - freq + 0.5) / (freq + 0.5)))
    return idf


def minmax_normalize(values: Iterable[float]) -> list[float]:
    vals = list(values)
    if not vals:
        return []
    lo = min(vals)
    hi = max(vals)
    if hi <= lo:
        return [0.0 for _ in vals]
    return [(v - lo) / (hi - lo) for v in vals]
