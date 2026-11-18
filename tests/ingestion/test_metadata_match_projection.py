"""Check compact projections of the maintained metadata-report serialization."""

from io import BytesIO
import json

import pytest

from ingestion.media.metadata_match_projection import project_metadata_matches


def _stream(value: object) -> BytesIO:
    """Serialize through the report writer's stable pretty-JSON format."""
    return BytesIO((json.dumps(value, sort_keys=True, indent=2) + "\n").encode())


@pytest.mark.parametrize("sorted_report", [True, False])
def test_projection_preserves_sources_and_geometry_without_image_records(
    sorted_report: bool,
) -> None:
    """Every set remains present even when heavy per-image evidence is omitted."""
    rows = [
        {
            "set_id": "a",
            "files": [{"key": "ignored"}],
            "path_metadata": {"capture_date": "2026-09-25"},
            "extracted_metadata": {
                "capture_geometry": {"point": {"type": "Point", "coordinates": [1, 2]}},
                "coordinate_summary": {"point_count": 12, "evidence_files": ["large"]},
            },
        },
        {"set_id": "b", "files": [], "status": "needs_review"},
    ]
    report = {"schema_version": 1, "source": {"prefix": "source"}, "summary": {"set_count": 2}}
    if sorted_report:
        report.update(files=[{"metadata": "large"}], set_validation={"sets": rows})
    else:
        report["sets"] = rows
    result = project_metadata_matches(
        _stream(report), kind="sorted" if sorted_report else "unsorted"
    )
    assert [row["set_id"] for row in result["records"]] == ["a", "b"]
    first = result["records"][0]
    assert "files" not in first
    assert first["extracted_metadata"]["coordinate_summary"] == {"point_count": 12}
    assert first["extracted_metadata"]["capture_geometry"]["point"]["coordinates"] == [1, 2]
    assert result["source"] == {"prefix": "source"}
    assert result["summary"] == {"set_count": 2}
    assert result["record_count"] == 2


def test_escaped_strings_and_nested_sets_cannot_create_extra_records() -> None:
    """JSON strings and deeper arrays do not change the report record framing."""
    row = {"set_id": 'quoted " sets \n }', "nested": {"sets": [{"value": 1}]}}
    result = project_metadata_matches(_stream({"sets": [row]}), kind="unsorted")
    assert result["records"] == [row]


@pytest.mark.parametrize(
    "payload",
    [b'{"sets": []}', b'{\n  "sets": [\n    {\n      "set_id": "a"\n', b'{\n  "sets": []\n'],
)
def test_unqualified_framing_does_not_return_a_partial_projection(payload: bytes) -> None:
    """Compact or truncated input must fail instead of confirming a partial inventory."""
    with pytest.raises(ValueError):
        project_metadata_matches(BytesIO(payload), kind="unsorted")


def test_empty_inventory_is_distinguished_from_missing_array() -> None:
    """A valid empty array has an explicit successful count of zero."""
    assert (
        project_metadata_matches(_stream({"sets": []}), kind="unsorted")["record_count"] == 0
    )
    with pytest.raises(ValueError):
        project_metadata_matches(_stream({"source": {}}), kind="unsorted")


def test_oversized_spatial_field_cannot_be_silently_dropped() -> None:
    """A spatial value above the bound must stop qualification."""
    with pytest.raises(ValueError, match="value bound"):
        project_metadata_matches(
            _stream({"sets": [{"capture_geometry": {"data": "x" * 200}}]}),
            kind="unsorted",
            max_value_bytes=100,
        )
