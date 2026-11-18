"""Protect shared physical-source policy and bounded delimiter inventories."""

from types import SimpleNamespace

import pytest

from ingestion.workflows.survey_source_inventory import (
    is_physical_source_prefix,
    native_objects,
    source_inventory,
)


@pytest.mark.parametrize(
    "prefix,accepted",
    [
        ("IHV/SORTED/UGCS/Big-1/DJI_202607151110_001/", True),
        ("IHV_UPLOAD/_unsorted/M3M/DJI_202607151110_123456", True),
        ("IHV/SORTED/../DJI_202607151110_001/", False),
        ("IHV_UPLOAD/_unsorted/I360/DJI_202607151110_001/", False),
        ("IHV/SORTED/DJI_202607151110_01/", False),
        ("IHV/SORTED/DJI_202607151110_001/derivatives/", False),
        ("IHV/SORTED/DJI_202607151110_001_extra/", False),
        ("DJI_202607151110_001", False),
    ],
)
def test_physical_source_policy_is_shared_with_inventory(prefix, accepted):
    """Reject invalid source folders before asking storage for any object listing."""
    assert is_physical_source_prefix(prefix) is accepted
    if not accepted:
        with pytest.raises(ValueError, match="physical DJI capture prefix"):
            source_inventory(object(), prefix, bucket="example")


def test_inventory_retains_sorted_nonempty_root_objects_and_continuation():
    """Keep physical object identity while bounding each listing to one capture level."""
    prefix = "IHV/SORTED/DJI_202607151110_001/"
    calls = []
    pages = iter(
        [
            {
                "Contents": [
                    {"Key": prefix + "b.TIF", "Size": 8, "ETag": '"b"'},
                    {"Key": prefix + "empty", "Size": 0, "ETag": '"empty"'},
                ],
                "IsTruncated": True,
                "NextContinuationToken": "second",
            },
            {"Contents": [{"Key": prefix + "a.MRK", "Size": 4, "ETag": '"a"'}]},
        ]
    )

    def listing(**request):
        """Return two explicit physical listing pages and retain their requests."""
        calls.append(request)
        return next(pages)

    result = source_inventory(
        SimpleNamespace(list_objects_v2=listing), prefix, bucket="example"
    )
    assert result["capture"] == "DJI_202607151110_001"
    assert result["bucket"] == "example"
    assert result["objects"] == [
        {"key": prefix + "a.MRK", "size": 4, "etag": '"a"'},
        {"key": prefix + "b.TIF", "size": 8, "etag": '"b"'},
    ]
    assert calls == [
        {"Bucket": "example", "Prefix": prefix, "Delimiter": "/", "MaxKeys": 1000},
        {
            "Bucket": "example",
            "Prefix": prefix,
            "Delimiter": "/",
            "MaxKeys": 1000,
            "ContinuationToken": "second",
        },
    ]
    images = native_objects(result)
    assert images == [{"key": prefix + "b.TIF", "size": 8, "etag": '"b"'}]
    images[0]["size"] = 99
    assert result["objects"][1]["size"] == 8


def test_inventory_stops_after_thirty_truncated_pages():
    """An unbounded listing cannot qualify a partial physical inventory."""
    calls = []

    def listing(**request):
        """Keep listing truncated to exercise the existing hard page bound."""
        calls.append(request)
        return {"IsTruncated": True, "NextContinuationToken": "next"}

    with pytest.raises(ValueError, match="exceeds the page bound"):
        source_inventory(
            SimpleNamespace(list_objects_v2=listing),
            "IHV/SORTED/DJI_202607151110_001/",
            bucket="example",
        )
    assert len(calls) == 30
