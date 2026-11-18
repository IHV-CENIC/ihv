"""Check exact family contracts and their approved native review."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from ingestion.odm.direct_odm_source_selection import (
    selected_source_inventory,
)
from ingestion.odm.direct_odm_batch_approval import build_direct_odm_batch_approval_manifest

from tests.support.direct_odm_selection_test_support import selected_entry


def test_exact_selection_keeps_spectral_families_and_binds_all_reviewed_images() -> None:
    """RGB evidence remains bound while only the four spectral bands enter ODM."""
    entry = selected_entry()
    selection = selected_source_inventory(entry)
    assert selection is not None
    assert len(selection.images) == 8
    assert {r["band"] for r in selection.images} == {"Green", "Red", "RedEdge", "NIR"}
    changed = copy.deepcopy(entry)
    changed["source_family_selection"]["source_objects"][0]["header_sha256"] = "b" * 64
    changed_selection = selected_source_inventory(changed)
    assert changed_selection is not None
    assert changed_selection.digest != selection.digest
    assert selected_source_inventory({}) is None


@pytest.mark.parametrize(
    "change",
    ["band_gap", "uuid", "date", "inventory", "key", "duplicate", "count", "exclusion"],
)
def test_unqualified_family_selection_is_rejected(change: str) -> None:
    """Incomplete or changed source identity cannot become a processing selection."""
    entry = selected_entry()
    selection = entry["source_family_selection"]
    if change == "band_gap":
        selection["source_objects"][1]["band"] = "Red"
    elif change == "uuid":
        selection["source_objects"][1]["capture_uuid"] = "c" * 32
    elif change == "date":
        entry["source_inputs"][1]["capture_date"] = "2026-09-26"
    elif change == "inventory":
        entry["source_inputs"][0]["source_manifest_sha256"] = "f" * 64
    elif change == "key":
        selection["source_objects"][1]["key"] += "/../bad.TIF"
    elif change == "duplicate":
        selection["source_objects"].append(selection["source_objects"][0])
    elif change == "count":
        entry["processing_file_count"] = 7
    else:
        entry["excluded_native_image_names"] = ["unreviewed.TIF"]
    with pytest.raises(ValueError):
        selected_source_inventory(entry)


@pytest.mark.parametrize(
    "change", [None, "missing_digest", "changed_selection", "partial_source", "mixed_source"]
)
def test_approval_binds_exact_families_to_loaded_header_review(change: str | None) -> None:
    """Native aggregate counts alone cannot approve a different exact selection."""
    entry = selected_entry()
    entry.update(
        status="ready",
        modality="multispectral",
        relative_set_path="MISSIONS/Big-1/2026-09-25/m3m/mission-big-1",
        set_prefix="IHV/SORTED/MISSIONS/Big-1/2026-09-25/m3m/mission-big-1",
        total_size=30,
    )
    entry["path_metadata"].update(source="m3m", set_name="mission-big-1")
    selection = selected_source_inventory(entry)
    assert selection is not None
    evidence = {
        "source_family_selection_sha256": selection.digest,
        "sources": {
            member["source"]: {
                "source_manifest_sha256": member["source_manifest_sha256"],
                "native_headers_checked": 5,
                "rgb_headers": 1,
                "missing_pitch": 0,
                "incomplete_families": 0,
                "non_nadir": [],
                "models": ["M3M"],
                "dimensions": [[5280, 3956]],
                "all_photo_clocks_match_names": True,
                "capture_uuid_present": True,
                "capture_uuids_unique": True,
                "mrk_registration_samples": 1,
                "mrk_match_method": "capture_id_timestamp",
                "mrk_max_delta_m": 0.01,
            }
            for member in entry["source_inputs"]
        },
    }
    if change in {"partial_source", "mixed_source"}:
        entry["source_inputs"][0]["source_native_image_count"] = 10
        if change == "mixed_source":
            source_reviews = evidence["sources"]
            assert isinstance(source_reviews, dict)
            quality = source_reviews[entry["source_inputs"][0]["source"]]
            assert isinstance(quality, dict)
            quality.update(
                native_headers_checked=10,
                rgb_headers=2,
                mrk_registration_samples=2,
                non_nadir=[["unselected-oblique.JPG", -23]],
            )
    if change == "missing_digest":
        del evidence["source_family_selection_sha256"]
    raw = json.dumps(evidence).encode()
    entry["native_header_review"] = {
        "evidence_uri": "review.json",
        "evidence_sha256": hashlib.sha256(raw).hexdigest(),
    }
    if change == "changed_selection":
        entry["source_family_selection"]["source_objects"][0]["header_sha256"] = "b" * 64
    result = build_direct_odm_batch_approval_manifest(
        {"set_validation": {"sets": [entry]}},
        approved_by="operator",
        native_header_evidence_loader=lambda _: raw,
    )
    assert len(result["candidates"]) == (1 if change is None else 0)
    if change is None:
        approved = result["candidates"][0]
        assert approved["source_family_selection"] == entry["source_family_selection"]
        assert approved["processing_file_count"] == 8
        entry["source_family_selection"]["families"].clear()
        assert len(approved["source_family_selection"]["families"]) == 2
    else:
        reason = {
            "partial_source": "joint_native_header_count_mismatch",
            "mixed_source": "joint_native_header_quality_failed",
        }.get(change, "joint_source_family_selection_evidence_mismatch")
        assert result["skipped_sets"][0]["reason"] == reason
