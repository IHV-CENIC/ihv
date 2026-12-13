"""Regression coverage for sorter block-context taxonomy."""

from __future__ import annotations

from ingestion.sorter.sort_unsorted_media_by_block import load_block_context


def test_load_block_context_reads_only_postgis_vineyard_blocks(monkeypatch) -> None:
    """The fixed typed query cannot promote a UgCS route envelope to a block."""

    monkeypatch.setattr(
        "ingestion.sorter.sort_unsorted_media_by_block.load_postgis_block_polygons",
        lambda: {"Ca": [[(-122.0, 38.0), (-121.0, 38.0), (-121.0, 39.0)]]},
    )

    polygons, bounds, ordering = load_block_context()

    assert set(polygons) == {"Ca"}
    assert set(bounds) == {"Ca"}
    assert ordering == {"Ca": 0}
