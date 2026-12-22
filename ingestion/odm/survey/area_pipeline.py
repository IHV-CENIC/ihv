"""Discover and advance versioned Big surveys inside the serialized Dagster tick.

The policy is an explicit activation record. A separate durable journal owns source
checkpoints and products; historical direct-ODM approvals and old COGs stay intact.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Any

from common.io.json_helpers import (
    canonical_json_bytes,
    load_json_object,
    write_json_object_atomically,
)
from ingestion.catalog.catalog_backends import catalog_store_from_settings
from ingestion.catalog.source_folders import source_folder_uris
from ingestion.media.capture.coverage_estimate import measure_footprint_area
from ingestion.odm.direct.batch_entry import (
    DirectOdmBatchEntryContext,
    advance_direct_odm_batch_entry,
)
from ingestion.odm.direct.publication_readback import published_map_readback
from ingestion.workflows.pipeline import register_dataset
from ingestion.catalog.live.postgis_reference import load_postgis_boundary_records
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_runtime
from ingestion.odm.survey.area_discovery import discover_survey_area_candidates
from ingestion.odm.survey.review_records import (
    parse_launch_exclusions,
    parse_source_selections,
)
from ingestion.odm.survey.area_planning import build_survey_area_plan
from ingestion.odm.sorted.contracts import source_dataset_id
from ingestion.odm.survey import source_collection
from ingestion.odm.survey.relocations import SourceRelocations
from ingestion.odm.survey.source_inventory import is_physical_source_prefix
from ingestion.odm.direct.prepared_metadata_retry import QUEUED_STATE
from common.s3.client import build_s3_client


def _policy(root: Path) -> dict[str, Any] | None:
    """Require a complete explicit activation record before external operations."""
    path = root / "survey-area-policy.json"
    if not path.exists():
        return None
    policy = load_json_object(path)
    if policy.get("enabled") is not True:
        return None
    if (
        policy.get("schema_version") != 1
        or policy.get("bucket") != "ihv-cenic"
        or not str(policy.get("approved_by") or "").strip()
        or not re.fullmatch(r"v[1-9]\d*", str(policy.get("processing_revision") or ""))
        or not isinstance(policy.get("seed_prefixes", []), list)
        or bool(policy.get("references"))
    ):
        raise ValueError("Survey activation policy is invalid")
    for prefix in policy.get("seed_prefixes", []):
        if not isinstance(prefix, str) or not is_physical_source_prefix(prefix):
            raise ValueError("Survey activation policy contains an invalid source prefix")
    policy["launch_exclusions"] = parse_launch_exclusions(policy.get("launch_exclusions", []))
    policy["source_selections"] = parse_source_selections(policy.get("source_selections", []))
    return policy


def _runtime(context: DirectOdmBatchEntryContext) -> tuple[Any, Any, list[dict[str, Any]]]:
    """Use bounded source transport and the existing catalog composition root."""
    profile = replace(DEFAULT_PROFILE, read_timeout=20, max_attempts=2, retry_mode="standard")
    return (
        build_s3_client(s3_runtime(profile)),
        catalog_store_from_settings(
            store_kind=context.store_kind, store_root=context.store_root
        ),
        load_postgis_boundary_records(),
    )


def _physical_id(source: Mapping[str, Any], bucket: str, existing: list[Any]) -> str:
    """Reuse the exact physical URI, or allocate a deterministic physical-source identity."""
    uri = f"s3://{bucket}/{source['prefix'].rstrip('/')}"
    matches = [
        r
        for r in existing
        if r.asset_class == "drone_multispectral" and uri in source_folder_uris(r.data)
    ]
    if len(matches) > 1:
        raise ValueError("Physical source has multiple catalog identities")
    return (
        matches[0].dataset_id
        if matches
        else source_dataset_id(
            {
                "asset_class": "drone_multispectral",
                "path_metadata": {
                    "capture_date": source["capture_date"],
                    "set_name": source["capture"],
                },
            }
        )
    )


def _register_sources(
    candidate: Mapping[str, Any], sources: list[dict[str, Any]], store: Any, bucket: str
) -> None:
    """Create missing physical source records and preserve every existing record."""
    existing = store.dataset_queries.list()
    by_prefix = {s["prefix"]: s for s in sources if s["status"] == "qualified"}
    ids = {r.dataset_id: r for r in existing}
    for item in candidate["source_inputs"]:
        source = by_prefix[item["set_prefix"]]
        identity = _physical_id(source, bucket, existing)
        if identity != item["dataset_id"]:
            raise ValueError("Physical source identity changed during admission")
        uri = f"s3://{bucket}/{source['prefix'].rstrip('/')}/"
        if identity in ids:
            if uri.rstrip("/") not in source_folder_uris(ids[identity].data):
                raise ValueError("Physical source identity collides with another URI")
            continue
        points = [f["position"] for f in source["families"]]
        register_dataset(
            dict(
                dataset_id=identity,
                asset_class="drone_multispectral",
                modality="multispectral_image",
                source="m3m",
                storage_uri=uri,
                processing_state="registered",
                capture_start=source["families"][0]["captured_at"],
                capture_end=source["families"][-1]["captured_at"],
                set_name=source["capture"],
                bbox=[
                    min(p[0] for p in points),
                    min(p[1] for p in points),
                    max(p[0] for p in points),
                    max(p[1] for p in points),
                ],
                source_object_count=len(source["objects"]),
                source_total_size=sum(o["size"] for o in source["objects"]),
            ),
            store,
        )
        existing = store.dataset_queries.list()
        ids = {r.dataset_id: r for r in existing}


def _discover(
    sources: list[dict[str, Any]],
    boundaries: list[dict[str, Any]],
    store: Any,
    launch_exclusions: Mapping[str, Mapping[str, Any]],
    source_selections: Mapping[tuple[str, str], Mapping[str, Any]],
) -> dict[str, Any]:
    """Measure unions on the same native PostGIS connection as the catalog."""
    with store.connection.cursor() as cursor:
        return discover_survey_area_candidates(
            sources,
            boundaries,
            measure=lambda footprints, targets: measure_footprint_area(
                cursor, footprints, targets
            ),
            launch_exclusions=launch_exclusions,
            source_selections=source_selections,
        )


def _immutable(path: Path, raw: bytes) -> None:
    """Persist immutable admission bytes before creating any Job."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("Immutable survey admission differs")
    else:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            try:
                os.link(temporary, path)
            except FileExistsError:
                if path.read_bytes() != raw:
                    raise ValueError("Immutable survey admission differs") from None
        finally:
            temporary.unlink()


def _admission_without_timestamp(planned: Mapping[str, Any]) -> dict[str, Any]:
    """Compare immutable input contracts independently of the first approval time."""
    value = deepcopy(dict(planned))
    value["entry"]["approval"].pop("approved_at", None)
    return value


def _locate_relocated_images(planned: dict[str, Any], relocations: SourceRelocations) -> None:
    """Name the current key of each relocated image, so the download Job can find it.

    The version and the selection keep the first-seen keys. A source that an unfinished
    product reads does not move, so these locations stay valid until the product ends.
    """
    entry = planned["entry"]
    keys = [o["key"] for o in entry["source_family_selection"]["source_objects"]]
    locations = relocations.current_keys(keys)
    if locations:
        entry["source_locations"] = locations


def _journal_metadata(state: Mapping[str, Any]) -> dict[str, Any]:
    """Select global source and discovery state outside individual products."""
    return {key: value for key, value in state.items() if key != "products"}


def advance_survey_areas(context: DirectOdmBatchEntryContext) -> dict[str, Any] | None:
    """Admit and resume clear Big surveys under one explicit activation policy.

    Existing Kubernetes submission, uploader retries, geometric checks and registration
    remain with the ordinary direct-ODM state machine. Completion also requires map readback.
    """
    if not context.submit:
        return None
    policy = _policy(context.report_directory)
    if policy is None:
        return None
    root = context.report_directory / "survey-areas"
    root.mkdir(parents=True, exist_ok=True)
    path = root / "state.json"
    state: dict[str, Any] = (
        load_json_object(path) if path.exists() else dict(schema_version=1, products={})
    )
    if state.get("schema_version") != 1 or not isinstance(state.get("products"), dict):
        raise ValueError("Survey journal is invalid")
    client, store, boundaries = _runtime(context)
    results = []
    metadata_before = deepcopy(_journal_metadata(state))
    try:
        try:
            relocations = SourceRelocations.load(root / "relocations.json")
            # A delete waits until a tick has used the ledger that names the new folders.
            state["relocations_sha256"] = relocations.digest()
            sources = source_collection.collect_survey_sources(
                client, policy, state, root, relocations
            )
            existing = store.dataset_queries.list()
            for source in sources:
                if source["status"] == "qualified":
                    source["dataset_id"] = _physical_id(source, policy["bucket"], existing)
            discovered = _discover(
                sources,
                boundaries,
                store,
                policy["launch_exclusions"],
                policy["source_selections"],
            )
            state["discovery"] = {k: v for k, v in discovered.items() if k != "candidates"}
            state["admission_errors"] = []
            for candidate in discovered["candidates"]:
                try:
                    planned = build_survey_area_plan(
                        **candidate,
                        boundary_revision=discovered["boundary_revision"],
                        bucket=policy["bucket"],
                        approved_by=policy["approved_by"],
                        header_review_uri=str(root / "reviews"),
                        processing_revision=policy["processing_revision"],
                    )
                    version = planned["version"]
                    if version in state["products"]:
                        continue
                    _locate_relocated_images(planned, relocations)
                    _register_sources(candidate, sources, store, policy["bucket"])
                    frozen = root / "admissions" / (version + ".json")
                    _immutable(
                        Path(planned["header_review_uri"]),
                        planned["header_review_json"].encode(),
                    )
                    if frozen.exists():
                        retained = load_json_object(frozen)
                        if _admission_without_timestamp(
                            retained
                        ) != _admission_without_timestamp(planned):
                            raise ValueError("Immutable survey admission differs")
                        planned = retained
                    else:
                        _immutable(frozen, canonical_json_bytes(planned))
                    state["products"][version] = dict(
                        admission=str(frozen),
                        admission_sha256=sha256(frozen.read_bytes()).hexdigest(),
                        entry=deepcopy(planned["entry"]),
                        state="queued",
                    )
                    write_json_object_atomically(path, state)
                except Exception as exc:
                    state["admission_errors"].append(
                        dict(
                            capture_date=candidate["selection"].get("capture_date"),
                            area_name=candidate["selection"].get("area_name"),
                            error_type=type(exc).__name__,
                            detail=str(exc)[:250],
                        )
                    )
            state.pop("discovery_error", None)
        except Exception as exc:
            state["discovery_error"] = dict(
                error_type=type(exc).__name__, detail=str(exc)[:250]
            )
        metadata_changed = metadata_before != _journal_metadata(state)
        # Source transport errors must not starve already admitted products.
        ordered = sorted(
            state["products"].items(),
            key=lambda row: (row[1]["state"] != QUEUED_STATE, row[0]),
        )
        for version, item in ordered:
            if item["state"] in {"completed", "failed"}:
                continue
            before = deepcopy(item)
            try:
                raw = Path(item["admission"]).read_bytes()
                if sha256(raw).hexdigest() != item.get("admission_sha256"):
                    raise ValueError("Survey admission digest differs")
                planned = json.loads(raw)
                if planned["version"] != version:
                    raise ValueError("Survey version differs from immutable admission")
                entry = item["entry"]
                if {k: v for k, v in entry.items() if k != "execution"} != {
                    k: v for k, v in planned["entry"].items() if k != "execution"
                }:
                    raise ValueError("Survey execution inputs differ from immutable admission")
                ctx = replace(
                    context,
                    metadata=planned["metadata"],
                    report_directory=root / "products" / version,
                    batch_id="survey-" + version[:16],
                )
                advance_direct_odm_batch_entry(entry, context=ctx)
                execution = entry["execution"]
                item["state"] = execution["state"]
                if execution["state"] == "completed":
                    item["state"] = "awaiting_map"
                    product = deepcopy(planned["plan"]["orthomosaic_products"][0])
                    coverage_path = execution.get("report_paths", {}).get(
                        "cog_coverage_review"
                    )
                    if coverage_path:
                        product["map_sample_point"] = load_json_object(
                            Path(coverage_path)
                        ).get("map_sample_point")
                    item["map_readback"] = published_map_readback(product, context.titiler_url)
                    item["state"] = "completed"
                item.pop("error", None)
            except Exception as exc:
                item["error"] = dict(error_type=type(exc).__name__, detail=str(exc)[:250])
            if item != before or metadata_changed:
                write_json_object_atomically(path, state)
                metadata_changed = False
            results.append(dict(version=version, state=item["state"]))
        write_json_object_atomically(path, state)
    finally:
        close = getattr(store, "close", None)
        if close:
            close()
    return {
        "entries": results,
        "source_states": dict(
            Counter(s.get("status", "pending") for s in state.get("sources", {}).values())
        ),
        "product_states": dict(Counter(p["state"] for p in state["products"].values())),
        "held": (state.get("discovery") or {}).get("held", []),
        "admission_errors": state.get("admission_errors", []),
        "discovery_error": state.get("discovery_error"),
        "journal": str(path),
    }


__all__ = ["advance_survey_areas"]
