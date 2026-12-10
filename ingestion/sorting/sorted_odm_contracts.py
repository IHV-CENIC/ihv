"""Build validated selected-ODM source and public-COG product contracts.

This module owns the stable source and derived dataset identities plus the
prepared-set and COG-publication payloads. Selection and report assembly live
in :mod:`ingestion.sorting.sorted_odm_planning`.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote as _url_quote

from ingestion.media.media_storage_paths import (
    ODM_ORTHOPHOTO_PATH,
    odm_output_key,
    published_cog_key,
    published_set_prefix,
)
from ingestion.spatial.spatial_boundary_labels import canonical_route_boundary_id
from storage.s3.s3_uri import s3_uri
from common.values.text_values import identifier_slug as _identifier_slug
from common.values.text_values import stripped_text as _stripped_text

COG_MEDIA_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
PUBLIC_S3_BASE_URL = "https://s3-west.nrp-nautilus.io"
SUPPORTED_ASSET_CLASSES = frozenset({"drone_multispectral", "drone_rgb_image"})
SOURCE_PROVENANCE_FIELDS = (
    "capture_date",
    "capture_date_source",
    "extractor_outputs_summary",
    "excluded_native_image_names",
    "extensions",
    "media_kind_counts",
    "multispectral_bands",
    "required_tools",
    "set_name",
    "sidecar_count",
    "coverage_evidence",
    "source_inputs",
    "source",
)


def source_dataset_id(set_record: Mapping[str, Any]) -> str:
    """Return the stable source dataset ID for a validated sorted M3M set.

    Args:
        set_record: Validated sorted-set metadata and parsed path fields.

    Returns:
        The deterministic source dataset identifier used in ODM and STAC records.
    """

    path = dict(set_record.get("path_metadata") or {})
    asset_class = _stripped_text(set_record.get("asset_class")).replace("_", "-")
    date = _stripped_text(path.get("capture_date")).replace("-", "")
    block = _stripped_text(path.get("block_id")).lower()
    set_name = _identifier_slug(path.get("set_name"))
    return (
        "-".join(part for part in (asset_class, date, block, set_name) if part)
        or "sorted-odm-source"
    )


def prepare_sorted_odm_set(
    set_record: Mapping[str, Any], *, bucket: str
) -> tuple[dict[str, Any] | None, str]:
    """Normalize one ready M3M imagery set into the derivative-planning contract.

    Args:
        set_record: Selected validated sorted-set record.
        bucket: Object-store bucket containing the selected source set.

    Returns:
        The prepared derivative source set and an empty reason, or ``None`` and
        a stable ineligibility reason.
    """

    status = _stripped_text(set_record.get("status"))
    if status != "ready":
        return None, "selected_set_not_ready"
    asset_class = _stripped_text(set_record.get("asset_class"))
    if asset_class not in SUPPORTED_ASSET_CLASSES:
        return None, "selected_set_not_odm_imagery"
    path_metadata = dict(set_record.get("path_metadata") or {})
    source = _stripped_text(path_metadata.get("source")).lower()
    if source != "m3m":
        return None, "selected_set_not_m3m"
    prefix = _stripped_text(set_record.get("set_prefix"))
    relative_set_path = _stripped_text(set_record.get("relative_set_path"))
    capture_date = _stripped_text(path_metadata.get("capture_date"))
    set_name = _stripped_text(path_metadata.get("set_name"))
    if not all((prefix, relative_set_path, capture_date, set_name)):
        return None, "selected_set_missing_path_metadata"

    extracted = copy.deepcopy(dict(set_record.get("extracted_metadata") or {}))
    source_inputs = set_record.get("source_inputs") or []
    coverage = extracted.get("coverage_evidence") or {}
    if (
        isinstance(source_inputs, list)
        and len(source_inputs) == 1
        and isinstance(source_inputs[0], Mapping)
        and isinstance(coverage, Mapping)
    ):
        claimed_source = _stripped_text(coverage.get("source")).split("/")[-1]
        selected_source = _stripped_text(source_inputs[0].get("source")).split("/")[-1]
        if claimed_source and selected_source and claimed_source != selected_source:
            return None, "selected_set_coverage_source_mismatch"
    extracted.setdefault("capture_date", capture_date)
    extracted.setdefault("set_name", set_name)
    extracted.setdefault("source", source)
    if set_record.get("source_inputs"):
        extracted["source_inputs"] = copy.deepcopy(set_record["source_inputs"])
    block_id = _stripped_text(path_metadata.get("block_id"))
    route_boundary_id = canonical_route_boundary_id(
        _stripped_text(path_metadata.get("route_boundary_id"))
    )
    if not route_boundary_id and not block_id:
        associations = (extracted.get("coverage_evidence") or {}).get("associations", [])
        approved = [
            item
            for item in associations
            if isinstance(item, Mapping) and item.get("association_status") == "approved"
        ]
        routes = {
            canonical_route_boundary_id(_stripped_text(item.get("boundary_id")))
            for item in approved
            if item.get("boundary_type") == "ugcs_route_boundary" and item.get("boundary_id")
        }
        if len(routes) == 1 and all(
            item.get("boundary_type") == "ugcs_route_boundary" for item in approved
        ):
            route_boundary_id = next(iter(routes))
    dataset_id = source_dataset_id(set_record)
    return (
        {
            "asset_class": asset_class,
            "classification": {
                "asset_class": asset_class,
                "confidence": _stripped_text(
                    set_record.get("classification_confidence") or "high"
                ),
                "modality": _stripped_text(set_record.get("modality")),
                "reasons": [],
            },
            "dataset_id": dataset_id,
            "extracted_metadata": extracted,
            "object_count": set_record.get("file_count"),
            "relative_set_path": relative_set_path,
            "set_id": dataset_id,
            "sorting_candidate": {
                "block_id": block_id or None,
                **({"route_boundary_id": route_boundary_id} if route_boundary_id else {}),
                "capture_date": capture_date,
                "destination_prefix": prefix.rstrip("/") + "/",
                "destination_uri": s3_uri(bucket, prefix.rstrip("/") + "/"),
                "set_name": set_name,
                "source": source,
                "status": "ready",
            },
            "total_size": set_record.get("total_size"),
        },
        "",
    )


def build_orthomosaic_product(
    prepared_set: Mapping[str, Any], *, bucket: str, public_s3_base_url: str
) -> dict[str, Any]:
    """Build the public-COG and derived-STAC contract for one prepared ODM set.

    Args:
        prepared_set: Validated source contract from :func:`prepare_sorted_odm_set`.
        bucket: Object-store bucket that receives the published COG.
        public_s3_base_url: Public object-store origin for the published COG URL.

    Returns:
        A derived-raster contract with source provenance and expected COG locations.
    """

    candidate = dict(prepared_set["sorting_candidate"])
    canonical_prefix = _stripped_text(candidate["destination_prefix"])
    output_prefix = published_set_prefix(canonical_prefix)
    published_key = published_cog_key(output_prefix)
    asset_class = _stripped_text(prepared_set["asset_class"])
    modality = (
        "multispectral_orthomosaic"
        if asset_class == "drone_multispectral"
        else "rgb_orthomosaic"
    )
    extracted = dict(prepared_set.get("extracted_metadata") or {})
    geometry = dict(extracted.get("capture_geometry") or {})
    orthophoto_uri = s3_uri(bucket, odm_output_key(output_prefix, ODM_ORTHOPHOTO_PATH))
    return {
        "asset_class": "derived_raster",
        "bbox": geometry.get("bbox"),
        "block_id": candidate.get("block_id"),
        **(
            {"route_boundary_id": candidate["route_boundary_id"]}
            if candidate.get("route_boundary_id")
            else {}
        ),
        "capture_end": _capture_end(extracted, str(candidate["capture_date"])),
        **(
            {"capture_path": copy.deepcopy(geometry["capture_path"])}
            if isinstance(geometry.get("capture_path"), Mapping)
            else {}
        ),
        "capture_start": _capture_start(extracted, str(candidate["capture_date"])),
        "dataset_id": _derived_dataset_id(prepared_set),
        "ihv_storage_prefix": output_prefix + "/",
        "derived_from": [
            str(item["dataset_id"]) for item in extracted.get("source_inputs", [])
        ]
        or [str(prepared_set["dataset_id"])],
        "media_type": COG_MEDIA_TYPE,
        "modality": modality,
        "odm_orthophoto_uri": orthophoto_uri,
        "processing_state": "published",
        "processing_metadata": {
            "absolute_accuracy_status": "unverified",
            "source_orthophoto_uri": orthophoto_uri,
            "tool": "opendronemap",
            **(
                {"survey_area": copy.deepcopy(extracted["survey_area"])}
                if extracted.get("survey_area")
                else {}
            ),
        },
        "public_asset_uri": (
            f"{public_s3_base_url.rstrip('/')}/{bucket}/{_url_quote(published_key, safe='/')}"
        ),
        "source": "derived",
        "source_asset_class": asset_class,
        "source_metadata": {
            key: copy.deepcopy(extracted[key])
            for key in SOURCE_PROVENANCE_FIELDS
            if extracted.get(key) not in (None, "", [], {})
        },
        "source_set_id": prepared_set["set_id"],
        "storage_uri": s3_uri(bucket, published_key),
    }


def _derived_dataset_id(prepared_set: Mapping[str, Any]) -> str:
    """Return the stable derived-raster ID matching existing ODM naming."""

    candidate = dict(prepared_set["sorting_candidate"])
    block = _stripped_text(candidate.get("block_id")).lower()
    date = _stripped_text(candidate.get("capture_date")).replace("-", "")
    set_name = _identifier_slug(candidate.get("set_name"))
    if set_name.startswith("dji-"):
        set_name = set_name.removeprefix("dji-")
    date_part = "" if date and set_name.startswith(date) else date
    return "-".join(part for part in ("derived", "odm", block, date_part, set_name) if part)


def _capture_start(extracted: Mapping[str, Any], capture_date: str) -> str:
    """Return capture-start time or the start of the source capture date."""

    return _stripped_text(extracted.get("capture_start")) or f"{capture_date}T00:00:00Z"


def _capture_end(extracted: Mapping[str, Any], capture_date: str) -> str:
    """Return capture-end time or the end of the source capture date."""

    return _stripped_text(extracted.get("capture_end")) or f"{capture_date}T23:59:59Z"


__all__ = [
    "COG_MEDIA_TYPE",
    "PUBLIC_S3_BASE_URL",
    "SOURCE_PROVENANCE_FIELDS",
    "SUPPORTED_ASSET_CLASSES",
    "build_orthomosaic_product",
    "prepare_sorted_odm_set",
    "source_dataset_id",
]
