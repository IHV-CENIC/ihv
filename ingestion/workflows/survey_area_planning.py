"""Plan immutable Big-area products from qualified same-day image families.

Historical backfills and arrival discovery share this owner. Physical sources remain
lineage records. Each source, boundary or processing change creates a separate product.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import date
from hashlib import sha256
import math
import re
from typing import Any

from common.io.json_helpers import canonical_json_bytes
from ingestion.odm.direct_odm_batch_approval import build_direct_odm_batch_approval_manifest
from ingestion.odm.direct_odm_source_selection import selected_source_inventory
from ingestion.sorting.sorted_odm_planning import build_sorted_odm_pipeline_report
from ingestion.spatial.spatial_boundary_labels import route_directory_name
from ingestion.workflows.survey_review_records import survey_area_routes


def build_survey_area_plan(
    *,
    selection: Mapping[str, Any],
    source_inputs: Sequence[Mapping[str, Any]],
    header_sources: Mapping[str, Any],
    boundary_revision: str,
    bucket: str,
    approved_by: str,
    header_review_uri: str,
    processing_revision: str = "v1",
) -> dict[str, Any]:
    """Bind one Big selection to native approval and a separate output version.

    A reviewed route group gets one folder, such as ``UGCS/Big-3+Big-4``, and an approved
    association for each route. Like the sorted ``UGCS/Big-3+Big-4`` capture sets, its set
    has no single route ID.

    Args:
        selection: Whole-family selection with measured union coverage for physical fields.
        source_inputs: Exact physical inventories and their existing dataset identities.
        header_sources: Complete native-header summaries keyed by physical source name.
        boundary_revision: SHA-256 of the typed boundary snapshot used by the selection.
        bucket: Source and publication bucket.
        approved_by: Operator or configured policy identity authorizing this product.
        header_review_uri: Root URI or path for immutable digest-named review files.
        processing_revision: Explicit processing-policy revision, such as ``v1``.

    Returns:
        Frozen metadata, approved execution entry, ordinary ODM plan, header review and
        full version digest. Persist ``header_review_json`` as exact UTF-8 bytes
        without an added newline before submitting any Job.

    Raises:
        ValueError: If date, area, union coverage, image families or native review fail.
    """
    day = str(selection.get("capture_date") or "")
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("A canonical capture date is required")
    area = str(selection.get("area_name") or "")
    routes = survey_area_routes(area)
    if not routes or not re.fullmatch(r"[0-9a-f]{64}", boundary_revision):
        raise ValueError("A Big route and boundary revision are required")
    if (
        not re.fullmatch(r"v[1-9][0-9]*", processing_revision)
        or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket)
        or not approved_by.strip()
        or not header_review_uri
        or ".." in header_review_uri.split("/")
    ):
        raise ValueError("Processing revision, bucket and review identity must be valid")
    fields = []
    for item in selection.get("eligible_block_estimates") or []:
        union = item.get("union") or {}
        ratio = union.get("ratio")
        if (
            item.get("boundary_type") == "vineyard_block"
            and item.get("boundary_name")
            and isinstance(ratio, (int, float))
            and not isinstance(ratio, bool)
            and math.isfinite(ratio)
            and 0.95 < ratio <= 1
        ):
            fields.append(str(item["boundary_name"]))
    if not fields:
        raise ValueError(
            "At least one field requires strictly above 95 percent union coverage"
        )
    sources = deepcopy(list(source_inputs))
    if not sources or any(not member.get("dataset_id") for member in sources):
        raise ValueError("Every physical source requires its existing dataset identity")
    selected = deepcopy(dict(selection))
    record: dict[str, Any] = {
        "asset_class": "drone_multispectral",
        "modality": "multispectral_image",
        "status": "ready",
        "file_count": selected.get("native_image_count"),
        "processing_file_count": selected.get("spectral_image_count"),
        "total_size": sum(obj["size"] for obj in selected["source_objects"]),
        "workspace_mode": "node_local",
        "source_image_selection": "m3m_four_band",
        "source_image_scope": "root_native_only",
        "source_family_selection": selected,
        "source_inputs": sources,
        "path_metadata": {"capture_date": day, "source": "m3m"},
    }
    inventory = selected_source_inventory(record)
    if inventory is None:
        raise ValueError("A complete native family selection is required")
    review = {
        "schema_version": 1,
        "source_family_selection_sha256": inventory.digest,
        "sources": deepcopy(dict(header_sources)),
    }
    review_raw = canonical_json_bytes(review)
    review_digest = sha256(review_raw).hexdigest()
    version = sha256(
        canonical_json_bytes(
            {
                "bucket": bucket,
                "selection_sha256": inventory.digest,
                "source_inputs": sources,
                "native_review_sha256": review_digest,
                "boundary_revision": boundary_revision,
                "processing_revision": processing_revision,
            }
        )
    ).hexdigest()
    folders = [route_directory_name(route) for route in routes]
    route_slug = "-".join(folders).lower()
    compact_day = day.replace("-", "")
    set_name = f"mission-{route_slug}-{compact_day}-{processing_revision}-{version[:16]}"
    relative = f"UGCS/{'+'.join(folders)}/{day}/m3m/{set_name}"
    review_uri = header_review_uri.rstrip("/") + "/" + review_digest + ".json"
    record.update(
        relative_set_path=relative,
        set_prefix="IHV/SORTED/" + relative,
        native_header_review={"evidence_uri": review_uri, "evidence_sha256": review_digest},
        extracted_metadata={
            "capture_geometry": deepcopy(selected.get("capture_geometry") or {}),
            "coverage_evidence": {
                "associations": [
                    {
                        "boundary_type": "ugcs_route_boundary",
                        "boundary_id": route,
                        "association_status": "approved",
                    }
                    for route in routes
                ],
                "contributing_sources": [member["source"] for member in sources],
                "processing_group_evidence": {
                    "members": [member["source"] for member in sources],
                    "scope": "same-day complete-family survey-area selection",
                },
            },
        },
    )
    record["path_metadata"].update(
        set_name=set_name, block_id=None, route_boundary_id=area if len(routes) == 1 else None
    )
    metadata = {
        "source": {"bucket": bucket, "prefix": "IHV/SORTED/"},
        "set_validation": {"sets": [record]},
    }
    approval = build_direct_odm_batch_approval_manifest(
        metadata,
        approved_by=approved_by,
        native_header_evidence_loader=lambda uri: review_raw if uri == review_uri else b"",
    )
    if len(approval["candidates"]) != 1:
        raise ValueError("Native survey approval failed: " + str(approval["skipped_sets"]))
    plan = build_sorted_odm_pipeline_report(metadata, selected_set_id=relative)
    if len(plan["orthomosaic_products"]) != 1:
        raise ValueError("Exactly one survey-area product is required")
    product = plan["orthomosaic_products"][0]
    product["processing_metadata"]["survey_area"] = {
        "capture_date": day,
        "route_boundary_id": area,
        "version": version,
        "processing_revision": processing_revision,
        "boundary_revision": boundary_revision,
        "selection_sha256": inventory.digest,
        "eligible_fields": sorted(set(fields)),
        "route_estimate": deepcopy(selected.get("route_estimate")),
    }
    record["extracted_metadata"]["survey_area"] = deepcopy(
        product["processing_metadata"]["survey_area"]
    )
    return {
        "metadata": metadata,
        "entry": approval["candidates"][0],
        "plan": plan,
        "header_review": review,
        "header_review_json": review_raw.decode("utf-8"),
        "header_review_uri": review_uri,
        "version": version,
    }


__all__ = ["build_survey_area_plan"]
