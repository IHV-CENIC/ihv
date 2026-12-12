"""Tests for time-adjacent combination and mixed split annotations."""

from __future__ import annotations

from ingestion.spatial import spatial_set_relations
from ingestion.spatial.spatial_set_relations import annotate_spatial_set_relations


def test_spatial_set_relations_only_exports_annotation_policy() -> None:
    """Keep sorted review finding construction out of spatial discovery."""

    assert spatial_set_relations.__all__ == ["annotate_spatial_set_relations"]
    assert not hasattr(spatial_set_relations, "relation_findings")


def test_adjacent_partial_sets_can_be_combination_and_split_candidates() -> None:
    """A later set may complete one block while separately containing another."""

    first = _partial_record(
        "m3m-first",
        "M3M/DJI_202601071200_001",
        time_token="120000",
        covered_indexes=[0, 1, 2, 3],
        contained_blocks=[],
    )
    second = _partial_record(
        "m3m-second",
        "M3M/DJI_202601071210_002",
        time_token="121000",
        covered_indexes=[4, 5, 6, 7],
        contained_blocks=["Block 2"],
    )

    annotated = annotate_spatial_set_relations([second, first])
    by_id = {item["set_id"]: item for item in annotated}

    first_combinations = by_id["m3m-first"]["extracted_metadata"]["combination_candidates"]
    second_metadata = by_id["m3m-second"]["extracted_metadata"]
    assert first_combinations[0]["block_id"] == "Block 1"
    assert first_combinations[0]["member_set_ids"] == ["m3m-first", "m3m-second"]
    marker_plans = first_combinations[0]["lineage_marker_plans"]
    assert len(marker_plans) == 2
    assert all(plan["relation_type"] == "combination" for plan in marker_plans)
    assert all("_COMBINED SET - continues " in plan["file_name"] for plan in marker_plans)
    assert second_metadata["combination_candidates"][0] == first_combinations[0]
    assert second_metadata["mixed_combination_split_candidates"] == [
        {
            "action": "combine_and_split",
            "candidate": True,
            "combination_block_id": "Block 1",
            "split_block_ids": ["Block 2"],
            "message": (
                "part of this set combines with the adjacent Block 1 set; "
                "remaining coverage is a split candidate for Block 2"
            ),
        }
    ]
    assert second_metadata["split_candidate"]["blocks"] == ["Block 1", "Block 2"]
    assert by_id["m3m-second"]["sorting_candidate"]["status"] == "needs_review"
    assert "mixed_combination_split_candidates" not in by_id["m3m-first"]["extracted_metadata"]


def _partial_record(
    set_id: str,
    path: str,
    *,
    time_token: str,
    covered_indexes: list[int],
    contained_blocks: list[str],
) -> dict[str, object]:
    """Return one minimal drone set with serialized footprint evidence."""

    return {
        "set_id": set_id,
        "relative_set_path": path,
        "files": [
            {
                "filename_metadata": {
                    "date_token": "20260107",
                    "time_token": time_token,
                }
            }
        ],
        "extracted_metadata": {
            "source": "m3m",
            "capture_date": "2026-01-07",
            "spatial_assignment": {
                "assignment_method": "partial_boundary_coverage",
                "boundary_fit": {
                    "field_blocks": [
                        {
                            "block_id": "Block 1",
                            "boundary_type": "vineyard_block",
                            "contained": False,
                            "sample_count": 8,
                            "covered_sample_count": len(covered_indexes),
                            "covered_sample_indexes": covered_indexes,
                            "coverage_percent": len(covered_indexes) / 8 * 100,
                        }
                    ],
                    "contained_field_blocks": contained_blocks,
                },
            },
        },
        "sorting_candidate": {
            "capture_date": "2026-01-07",
            "source": "m3m",
            "status": "needs_review",
        },
    }
