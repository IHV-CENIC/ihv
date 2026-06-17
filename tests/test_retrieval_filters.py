"""Regression tests for MCP retrieval Qdrant filter builders."""

from __future__ import annotations

from qdrant_client.http.models import FieldCondition, MatchValue

from ihv.retrieval_filters import build_child_chunk_filter


def test_child_chunk_filter_targets_child_level() -> None:
    """Build the child-only Qdrant filter when hierarchical filtering is enabled."""
    child_filter = build_child_chunk_filter(
        hierarchical_enabled=True,
        hierarchical_use_child_filter=True,
    )

    assert child_filter is not None
    assert child_filter.must == [
        FieldCondition(
            key="chunk_level",
            match=MatchValue(value="child"),
        )
    ]


def test_child_chunk_filter_is_disabled_when_hierarchy_or_filtering_is_off() -> None:
    """Skip child-only filtering when either hierarchy option disables it."""
    assert (
        build_child_chunk_filter(
            hierarchical_enabled=False,
            hierarchical_use_child_filter=True,
        )
        is None
    )
    assert (
        build_child_chunk_filter(
            hierarchical_enabled=True,
            hierarchical_use_child_filter=False,
        )
        is None
    )
