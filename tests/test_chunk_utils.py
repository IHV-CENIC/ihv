"""Focused tests for shared chunk utility helpers."""

from __future__ import annotations

from dataclasses import dataclass
import unittest

from ihv.chunk_utils import (
    build_chunk_record,
    chunk_id_for_doc_kind,
    prepare_chunk_document,
    sliding_window_chunks_with_overlap,
)


@dataclass(frozen=True)
class _Segment:
    """Minimal segment record used to exercise token-overlap grouping."""

    label: str
    tokens: int


class ChunkUtilsTests(unittest.TestCase):
    """Exercise the shared chunk utility helpers."""

    def test_prepare_chunk_document_and_build_chunk_record_share_ids(self) -> None:
        document = prepare_chunk_document("./docs\\demo.pdf")
        chunk = build_chunk_record(
            context=document,
            chunk_index=2,
            title="Demo",
            last_modified="2026-03-13T00:00:00+00:00",
            text="body",
            chunk_id_kind="parent",
            authors=["A. Author"],
            year=2026,
            language="en",
            page_start=3,
            page_end=4,
            t_start=1.0,
            t_end=2.0,
        )

        self.assertEqual(document.source_path, "docs/demo.pdf")
        self.assertEqual(chunk.doc_id, document.doc_id)
        self.assertEqual(
            chunk.chunk_id,
            chunk_id_for_doc_kind(document.doc_id, kind="parent", chunk_index=2),
        )
        self.assertEqual(chunk.page_start, 3)
        self.assertEqual(chunk.page_end, 4)
        self.assertEqual(chunk.t_start, 1.0)
        self.assertEqual(chunk.t_end, 2.0)

    def test_sliding_window_chunks_with_overlap_carries_tail_segments(self) -> None:
        grouped = sliding_window_chunks_with_overlap(
            [
                _Segment("a", 2),
                _Segment("b", 2),
                _Segment("c", 3),
            ],
            target_tokens=4,
            overlap_tokens=2,
            get_tokens=lambda segment: segment.tokens,
        )

        self.assertEqual(
            [[segment.label for segment in group] for group in grouped],
            [["a", "b"], ["b", "c"]],
        )

    def test_sliding_window_chunks_with_overlap_handles_empty_and_no_overlap(self) -> None:
        self.assertEqual(
            sliding_window_chunks_with_overlap(
                [],
                target_tokens=5,
                overlap_tokens=1,
                get_tokens=lambda segment: segment.tokens,
            ),
            [],
        )

        grouped = sliding_window_chunks_with_overlap(
            [
                _Segment("a", 2),
                _Segment("b", 2),
                _Segment("c", 1),
            ],
            target_tokens=4,
            overlap_tokens=0,
            get_tokens=lambda segment: segment.tokens,
        )

        self.assertEqual(
            [[segment.label for segment in group] for group in grouped],
            [["a", "b"], ["c"]],
        )


if __name__ == "__main__":
    unittest.main()
