"""Build and register the ordered ODM orthomosaic flow for sorted M3M sets.

The flow is deliberately report-first.  A selected ready set produces an ODM
submission request and an explicit COG-publication contract.  The catalog step
only writes a derived raster after the expected public COG can be reached.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from map.ingestion.derivative_planning import plan_derivatives_for_report
from map.ingestion.pipeline import register_dataset
from map.ingestion.s3_paths import s3_uri
from map.ingestion.stac_registrar import register_report_stac_items
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import stripped_text

COG_MEDIA_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
PUBLIC_S3_BASE_URL = "https://s3-west.nrp-nautilus.io"
SUPPORTED_ASSET_CLASSES = frozenset({"drone_multispectral", "drone_rgb_image"})
SOURCE_PROVENANCE_FIELDS = (
    "capture_date",
    "capture_date_source",
    "extractor_outputs_summary",
    "extensions",
    "media_kind_counts",
    "multispectral_bands",
    "required_tools",
    "set_name",
    "sidecar_count",
    "source",
)

PublicAssetProbe = Callable[[str], bool]
PublicSpatialMetadataResolver = Callable[[str], Mapping[str, Any] | None]


def build_sorted_odm_pipeline_report(
    metadata_report: Mapping[str, Any],
    *,
    selected_set_id: str,
    public_s3_base_url: str = PUBLIC_S3_BASE_URL,
) -> dict[str, Any]:
    """Build an ODM and STAC-ready report for one selected sorted M3M set.

    Args:
        metadata_report: Standard sorted-media metadata report with validated sets.
        selected_set_id: Stable source dataset ID or relative sorted-set path to run.
        public_s3_base_url: Public HTTPS object-store origin used for published COG URLs.

    Returns:
        A prepared source-set report, planned derivative jobs, and expected COG products.
    """

    source = dict(metadata_report.get("source") or {})
    bucket = stripped_text(source.get("bucket"))
    selected = stripped_text(selected_set_id)
    if not selected:
        return _empty_plan(source, "selected_set_id_required")
    if not bucket:
        return _empty_plan(source, "missing_source_bucket", selected_set_id=selected)

    set_record = _selected_set(metadata_report, selected)
    if set_record is None:
        return _empty_plan(source, "selected_set_not_found", selected_set_id=selected)

    prepared_set, reason = _prepared_set(set_record, bucket=bucket)
    if prepared_set is None:
        return _empty_plan(
            source,
            reason,
            selected_set_id=selected,
            skipped_set=set_record,
        )

    prepared_report = {
        "schema_version": 1,
        "source": source,
        "summary": {"set_count": 1},
        "sets": [prepared_set],
    }
    planned = plan_derivatives_for_report(prepared_report)
    product = _orthomosaic_product(
        prepared_set,
        bucket=bucket,
        public_s3_base_url=public_s3_base_url,
    )
    summary = dict(planned.get("summary") or {})
    summary["sorted_odm_pipeline"] = {
        "eligible_set_count": 1,
        "expected_cog_count": 1,
        "planned_odm_job_count": sum(
            job.get("product_name") == "odm" for job in planned.get("derivative_jobs", [])
        ),
        "selected_set_count": 1,
        "skipped_set_count": 0,
    }
    planned["summary"] = summary
    planned["orthomosaic_products"] = [product]
    return planned


def build_sorted_odm_pipeline_report_from_path(
    report_path: str | Path,
    *,
    selected_set_id: str,
    public_s3_base_url: str = PUBLIC_S3_BASE_URL,
) -> dict[str, Any]:
    """Load a sorted metadata report and build its selected ODM pipeline plan."""

    report_file = Path(report_path)
    metadata_report = json.loads(report_file.read_text(encoding="utf-8"))
    result = build_sorted_odm_pipeline_report(
        metadata_report,
        selected_set_id=selected_set_id,
        public_s3_base_url=public_s3_base_url,
    )
    result["source_report"] = str(report_file)
    return result


def register_published_sorted_odm_products(
    report: Mapping[str, Any],
    store: Any,
    *,
    report_uri: str | None = None,
    public_asset_probe: PublicAssetProbe | None = None,
    public_spatial_metadata_resolver: PublicSpatialMetadataResolver | None = None,
) -> dict[str, Any]:
    """Register the source set and any publicly reachable ODM COG products.

    Source-set registration follows the normal report-to-STAC path.  Derived product
    registration is guarded by a public URL probe, keeping incomplete ODM/COG work out of the
    map catalog.
    """

    probe = public_asset_probe or public_asset_is_available
    spatial_resolver = public_spatial_metadata_resolver or public_cog_spatial_metadata
    prepared_report = copy.deepcopy(dict(report))
    _hydrate_missing_spatial_metadata(prepared_report, probe, spatial_resolver)
    source_result = register_report_stac_items(prepared_report, store, report_uri=report_uri)
    registered: list[str] = []
    skipped: list[dict[str, str]] = []
    for product in prepared_report.get("orthomosaic_products", []):
        if not isinstance(product, Mapping):
            continue
        public_uri = stripped_text(product.get("public_asset_uri"))
        dataset_id = stripped_text(product.get("dataset_id"))
        if not public_uri or not dataset_id:
            skipped.append({"dataset_id": dataset_id, "reason": "invalid_product_contract"})
            continue
        if not probe(public_uri):
            skipped.append({"dataset_id": dataset_id, "reason": "published_cog_not_found"})
            continue
        record = register_dataset(_derived_dataset_metadata(product, report_uri), store)
        registered.append(record.dataset_id)

    return {
        "schema_version": 1,
        "source_registration": source_result,
        "registered_orthomosaic_dataset_ids": registered,
        "skipped_orthomosaics": skipped,
        "summary": {
            "registered_orthomosaic_count": len(registered),
            "skipped_orthomosaic_count": len(skipped),
            "by_skip_reason": sorted_string_counts(item["reason"] for item in skipped),
        },
    }


def register_published_sorted_odm_products_from_path(
    report_path: str | Path,
    store: Any,
    *,
    public_asset_probe: PublicAssetProbe | None = None,
    public_spatial_metadata_resolver: PublicSpatialMetadataResolver | None = None,
) -> dict[str, Any]:
    """Load a pipeline report and register its verified source and COG records."""

    report_file = Path(report_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    return register_published_sorted_odm_products(
        report,
        store,
        report_uri=str(report_file),
        public_asset_probe=public_asset_probe,
        public_spatial_metadata_resolver=public_spatial_metadata_resolver,
    )


def public_asset_is_available(uri: str) -> bool:
    """Return whether an expected public COG URL responds successfully to ``HEAD``."""

    request = Request(uri, method="HEAD")
    try:
        with urlopen(request, timeout=30) as response:
            return 200 <= response.status < 300
    except OSError:
        return False


def public_cog_spatial_metadata(uri: str) -> dict[str, Any] | None:
    """Return WGS84 geometry and bbox read from a public COG with GDAL."""

    try:
        result = subprocess.run(
            ["gdalinfo", "-json", f"/vsicurl/{uri}"],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        info = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    extent = info.get("wgs84Extent")
    if not isinstance(extent, Mapping) or extent.get("type") != "Polygon":
        return None
    geometry = copy.deepcopy(dict(extent))
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or not coordinates or not coordinates[0]:
        return None
    points = coordinates[0]
    try:
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
    except (IndexError, TypeError, ValueError):
        return None
    return {"bbox": [min(xs), min(ys), max(xs), max(ys)], "footprint": geometry}


def _hydrate_missing_spatial_metadata(
    report: dict[str, Any],
    probe: PublicAssetProbe,
    resolver: PublicSpatialMetadataResolver,
) -> None:
    """Fill missing source/product footprints from their verified published COG."""

    sets_by_id = {
        stripped_text(item.get("set_id")): item
        for item in report.get("sets", [])
        if isinstance(item, dict)
    }
    for product in report.get("orthomosaic_products", []):
        if not isinstance(product, dict):
            continue
        uri = stripped_text(product.get("public_asset_uri"))
        if not uri or not probe(uri):
            continue
        spatial = resolver(uri)
        if not spatial:
            continue
        if not product.get("bbox"):
            product["bbox"] = copy.deepcopy(spatial.get("bbox"))
        if not product.get("geometry"):
            product["geometry"] = copy.deepcopy(spatial.get("footprint"))
        source_set = sets_by_id.get(stripped_text(product.get("source_set_id")))
        if source_set is None:
            continue
        extracted = source_set.setdefault("extracted_metadata", {})
        if not isinstance(extracted, dict):
            continue
        geometry = extracted.setdefault("capture_geometry", {})
        if not isinstance(geometry, dict):
            continue
        geometry.setdefault("bbox", copy.deepcopy(spatial.get("bbox")))
        geometry.setdefault("footprint", copy.deepcopy(spatial.get("footprint")))


def _selected_set(metadata_report: Mapping[str, Any], selected: str) -> dict[str, Any] | None:
    """Return the selected set by relative path or its deterministic source dataset ID."""

    validation = dict(metadata_report.get("set_validation") or {})
    for value in validation.get("sets", []):
        if not isinstance(value, Mapping):
            continue
        item = dict(value)
        if selected in {
            stripped_text(item.get("relative_set_path")),
            stripped_text(item.get("set_prefix")),
            _source_dataset_id(item),
        }:
            return item
    return None


def _prepared_set(
    set_record: Mapping[str, Any],
    *,
    bucket: str,
) -> tuple[dict[str, Any] | None, str]:
    """Normalize one validated sorted set into the derivative/STAC report contract."""

    status = stripped_text(set_record.get("status"))
    if status != "ready":
        return None, "selected_set_not_ready"
    asset_class = stripped_text(set_record.get("asset_class"))
    if asset_class not in SUPPORTED_ASSET_CLASSES:
        return None, "selected_set_not_odm_imagery"
    path_metadata = dict(set_record.get("path_metadata") or {})
    source = stripped_text(path_metadata.get("source")).lower()
    if source != "m3m":
        return None, "selected_set_not_m3m"
    prefix = stripped_text(set_record.get("set_prefix"))
    relative_set_path = stripped_text(set_record.get("relative_set_path"))
    capture_date = stripped_text(path_metadata.get("capture_date"))
    set_name = stripped_text(path_metadata.get("set_name"))
    if not all((prefix, relative_set_path, capture_date, set_name)):
        return None, "selected_set_missing_path_metadata"

    extracted = copy.deepcopy(dict(set_record.get("extracted_metadata") or {}))
    extracted.setdefault("capture_date", capture_date)
    extracted.setdefault("set_name", set_name)
    extracted.setdefault("source", source)
    block_id = stripped_text(path_metadata.get("block_id"))
    return (
        {
            "asset_class": asset_class,
            "classification": {
                "asset_class": asset_class,
                "confidence": stripped_text(
                    set_record.get("classification_confidence") or "high"
                ),
                "modality": stripped_text(set_record.get("modality")),
                "reasons": [],
            },
            "dataset_id": _source_dataset_id(set_record),
            "extracted_metadata": extracted,
            "object_count": set_record.get("file_count"),
            "relative_set_path": relative_set_path,
            "set_id": _source_dataset_id(set_record),
            "sorting_candidate": {
                "block_id": block_id or None,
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


def _orthomosaic_product(
    prepared_set: Mapping[str, Any],
    *,
    bucket: str,
    public_s3_base_url: str,
) -> dict[str, Any]:
    """Build the COG publication and derived-STAC contract for one ODM source set."""

    candidate = dict(prepared_set["sorting_candidate"])
    source_uri = stripped_text(candidate["destination_uri"])
    relative_set_path = stripped_text(prepared_set["relative_set_path"])
    published_key = "/".join(
        (
            "IHV/PUBLISHED/COG/BLOCKS",
            relative_set_path.strip("/"),
            "odm_orthophoto.cog.tif",
        )
    )
    asset_class = stripped_text(prepared_set["asset_class"])
    modality = (
        "multispectral_orthomosaic"
        if asset_class == "drone_multispectral"
        else "rgb_orthomosaic"
    )
    extracted = dict(prepared_set.get("extracted_metadata") or {})
    geometry = dict(extracted.get("capture_geometry") or {})
    return {
        "asset_class": "derived_raster",
        "bbox": geometry.get("bbox"),
        "block_id": candidate.get("block_id"),
        "capture_end": _capture_end(extracted, str(candidate["capture_date"])),
        "capture_start": _capture_start(extracted, str(candidate["capture_date"])),
        "dataset_id": _derived_dataset_id(prepared_set),
        "derived_from": [str(prepared_set["dataset_id"])],
        "media_type": COG_MEDIA_TYPE,
        "modality": modality,
        "odm_orthophoto_uri": f"{source_uri}derivatives/odm/odm_orthophoto/odm_orthophoto.tif",
        "processing_state": "published",
        "processing_metadata": {
            "source_orthophoto_uri": (
                f"{source_uri}derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
            ),
            "tool": "opendronemap",
        },
        "public_asset_uri": f"{public_s3_base_url.rstrip('/')}/{bucket}/{published_key}",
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


def _derived_dataset_metadata(
    product: Mapping[str, Any], report_uri: str | None
) -> dict[str, Any]:
    """Return the validated catalog fields for a discovered public orthomosaic COG."""

    metadata = {
        key: copy.deepcopy(product.get(key))
        for key in (
            "asset_class",
            "bbox",
            "block_id",
            "capture_end",
            "capture_start",
            "dataset_id",
            "derived_from",
            "geometry",
            "media_type",
            "modality",
            "processing_state",
            "processing_metadata",
            "public_asset_uri",
            "source",
            "source_asset_class",
            "source_metadata",
            "source_set_id",
            "storage_uri",
        )
    }
    if report_uri:
        metadata["source_report"] = report_uri
    return metadata


def _source_dataset_id(set_record: Mapping[str, Any]) -> str:
    """Return the stable source dataset ID used by sorted ODM and STAC stages."""

    path = dict(set_record.get("path_metadata") or {})
    asset_class = stripped_text(set_record.get("asset_class")).replace("_", "-")
    date = stripped_text(path.get("capture_date")).replace("-", "")
    block = stripped_text(path.get("block_id")).lower()
    set_name = _slug(path.get("set_name"))
    return (
        "-".join(part for part in (asset_class, date, block, set_name) if part)
        or "sorted-odm-source"
    )


def _derived_dataset_id(prepared_set: Mapping[str, Any]) -> str:
    """Return a stable derived-raster ID matching the existing ODM naming convention."""

    candidate = dict(prepared_set["sorting_candidate"])
    block = stripped_text(candidate.get("block_id")).lower()
    date = stripped_text(candidate.get("capture_date")).replace("-", "")
    set_name = _slug(candidate.get("set_name"))
    if set_name.startswith("dji-"):
        set_name = set_name.removeprefix("dji-")
    date_part = "" if date and set_name.startswith(date) else date
    return "-".join(part for part in ("derived", "odm", block, date_part, set_name) if part)


def _capture_start(extracted: Mapping[str, Any], capture_date: str) -> str:
    """Return capture-start time or the beginning of the source capture date."""

    return stripped_text(extracted.get("capture_start")) or f"{capture_date}T00:00:00Z"


def _capture_end(extracted: Mapping[str, Any], capture_date: str) -> str:
    """Return capture-end time or the end of the source capture date."""

    return stripped_text(extracted.get("capture_end")) or f"{capture_date}T23:59:59Z"


def _slug(value: Any) -> str:
    """Return one lowercase identifier segment suitable for dataset IDs."""

    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


def _empty_plan(
    source: Mapping[str, Any],
    reason: str,
    *,
    selected_set_id: str = "",
    skipped_set: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a valid no-op pipeline report with explicit selection/eligibility evidence."""

    skipped = []
    if skipped_set is not None:
        skipped.append(
            {
                "reason": reason,
                "relative_set_path": stripped_text(skipped_set.get("relative_set_path")),
                "set_id": _source_dataset_id(skipped_set),
            }
        )
    return {
        "schema_version": 1,
        "source": dict(source),
        "selected_set_id": selected_set_id,
        "sets": [],
        "derivative_jobs": [],
        "orthomosaic_products": [],
        "skipped_sets": skipped,
        "summary": {
            "derivative_generation": {
                "planned_product_count": 0,
                "planned_set_count": 0,
                "set_count": 0,
                "skipped_set_count": len(skipped),
            },
            "sorted_odm_pipeline": {
                "eligible_set_count": 0,
                "expected_cog_count": 0,
                "planned_odm_job_count": 0,
                "selected_set_count": 0,
                "skipped_set_count": len(skipped),
                "reason": reason,
            },
        },
    }


__all__ = [
    "COG_MEDIA_TYPE",
    "PUBLIC_S3_BASE_URL",
    "SOURCE_PROVENANCE_FIELDS",
    "SUPPORTED_ASSET_CLASSES",
    "build_sorted_odm_pipeline_report",
    "build_sorted_odm_pipeline_report_from_path",
    "public_asset_is_available",
    "public_cog_spatial_metadata",
    "register_published_sorted_odm_products",
    "register_published_sorted_odm_products_from_path",
]
