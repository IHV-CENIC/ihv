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
import time
from tempfile import NamedTemporaryFile
from typing import Any

from common.json_helpers import load_json_object, write_json_object_atomically
from ingestion.catalog_backends import catalog_store_from_settings
from ingestion.capture_coverage_estimate import measure_footprint_area
from ingestion.direct_odm_batch_entry import (
    DirectOdmBatchEntryContext,
    advance_direct_odm_batch_entry,
)
from ingestion.direct_odm_recovery_publication import published_map_readback
from ingestion.pipeline import register_dataset
from ingestion.postgis_reference import load_postgis_boundary_records
from ingestion.review_action_s3_config import review_action_s3_runtime
from ingestion.survey_area_discovery import discover_survey_area_candidates
from ingestion.survey_area_planning import build_survey_area_plan
from ingestion.sorted_odm_contracts import source_dataset_id
from ingestion.survey_area_sources import source_inventory, advance_survey_source_review
from map.s3_client import build_s3_client

_ROOTS = ("IHV/SORTED/", "IHV_UPLOAD/_unsorted/M3M/")
_CAPTURE = re.compile(r"DJI_\d{12}_\d{3,6}")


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
        if (
            not isinstance(prefix, str)
            or not prefix.startswith(_ROOTS)
            or ".." in prefix.split("/")
            or not _CAPTURE.fullmatch(prefix.rstrip("/").split("/")[-1])
        ):
            raise ValueError("Survey activation policy contains an invalid source prefix")
    return policy


def _runtime(context: DirectOdmBatchEntryContext) -> tuple[Any, Any, list[dict[str, Any]]]:
    """Use bounded source transport and the existing catalog composition root."""
    runtime = replace(
        review_action_s3_runtime(None),
        connect_timeout=5,
        read_timeout=20,
        max_attempts=2,
        retry_mode="standard",
    )
    return (
        build_s3_client(runtime),
        catalog_store_from_settings(
            store_kind=context.store_kind, store_root=context.store_root
        ),
        load_postgis_boundary_records(),
    )


def _crawl(client: Any, policy: Mapping[str, Any], state: dict[str, Any]) -> None:
    """Resume eight delimiter pages per tick without entering capture derivatives."""
    crawl = state.setdefault("crawl", dict(queue=list(_ROOTS), token=None))
    if not crawl["queue"]:
        crawl.update(queue=list(_ROOTS), token=None)
    sources = state.setdefault("sources", {})
    for prefix in policy.get("seed_prefixes", []):
        sources.setdefault(prefix, dict(first_seen=time.time(), status="pending"))
    for _ in range(8):
        if not crawl["queue"]:
            break
        prefix = crawl["queue"][0]
        args = dict(Bucket=policy["bucket"], Prefix=prefix, Delimiter="/", MaxKeys=1000)
        if crawl.get("token"):
            args["ContinuationToken"] = crawl["token"]
        page = client.list_objects_v2(**args)
        for row in page.get("CommonPrefixes", []):
            child = row["Prefix"]
            if not child.startswith(prefix) or ".." in child.split("/"):
                raise ValueError("Survey source listing escaped its prefix")
            leaf = child.rstrip("/").split("/")[-1]
            if _CAPTURE.fullmatch(leaf):
                sources.setdefault(child, dict(first_seen=time.time(), status="pending"))
            elif (
                child.startswith("IHV/SORTED/")
                and len(child.strip("/").split("/")) <= 7
                and leaf not in {"derivatives", "odm", "reports"}
            ):
                crawl["queue"].append(child)
        if page.get("IsTruncated"):
            crawl["token"] = page["NextContinuationToken"]
        else:
            crawl["queue"].pop(0)
            crawl["token"] = None


def _collect_sources(
    client: Any, policy: Mapping[str, Any], state: dict[str, Any], root: Path
) -> list[dict[str, Any]]:
    """Refresh inventories fairly and resume native qualification within one tick budget."""
    _crawl(client, policy, state)
    records = state["sources"]
    prefixes = sorted(records)
    if not prefixes:
        return []
    start = int(state.get("source_cursor", 0)) % len(prefixes)
    layouts = [
        p
        for p in prefixes
        if records[p].get("status") == "pending_layout"
        and time.time() >= records[p].get("retry_after", 0)
    ]
    priority = None
    if layouts:
        cursor = int(state.get("layout_cursor", 0)) % len(layouts)
        priority = layouts[cursor]
        state["layout_cursor"] = (cursor + 1) % len(layouts)
    indices = [(start + offset) % len(prefixes) for offset in range(min(16, len(prefixes)))]
    if priority is not None:
        index = prefixes.index(priority)
        indices = [index] + [i for i in indices if i != index]
    deadline = time.monotonic() + 120
    for index in indices[:16]:
        if time.monotonic() >= deadline:
            break
        prefix = prefixes[index]
        if prefix != priority:
            state["source_cursor"] = (index + 1) % len(prefixes)
        item = records[prefix]
        if time.time() < item.get("retry_after", 0):
            continue
        try:
            inventory = source_inventory(client, prefix, bucket=policy["bucket"])
            digest = inventory["inventory_sha256"]
            if not any(
                Path(o["key"]).suffix.lower() in {".jpg", ".jpeg", ".tif", ".tiff"}
                for o in inventory["objects"]
            ):
                path = root / "sources" / (sha256(prefix.encode()).hexdigest() + ".json")
                write_json_object_atomically(
                    path, {"status": "absent", "reason": "source_native_images_missing"}
                )
                item.update(inventory_sha256=digest, status="absent", report=str(path))
                continue
            if item.get("inventory_sha256") != digest:
                item.update(
                    inventory_sha256=digest,
                    stable_since=time.time(),
                    status="pending",
                    report=None,
                )
                continue
            # Two hours without inventory changes separates flight uploads from processing.
            if time.time() - item.get("stable_since", time.time()) < 7200:
                continue
            report = advance_survey_source_review(
                client,
                inventory,
                root / "native",
                budget_seconds=max(
                    0.01,
                    min(30 if prefix == priority else 120, deadline - time.monotonic()),
                ),
            )
            binding = sha256(prefix.encode()).hexdigest()
            path = root / "sources" / (binding + ".json")
            write_json_object_atomically(path, report)
            item.update(status=report["status"], report=str(path))
            item.pop("error", None)
            item.pop("retry_after", None)
        except (ValueError, KeyError, TypeError) as exc:
            path = root / "sources" / (sha256(prefix.encode()).hexdigest() + ".json")
            write_json_object_atomically(path, {"status": "held", "reason": str(exc)[:250]})
            item.update(status="held", report=str(path))
        except Exception as exc:
            item.update(error=type(exc).__name__, retry_after=time.time() + 600)
        write_json_object_atomically(root / "state.json", state)
    result = []
    pending_days = set()
    for prefix, item in sorted(records.items()):
        name = prefix.rstrip("/").split("/")[-1]
        day = f"{name[4:8]}-{name[8:10]}-{name[10:12]}"
        if item.get("report") and item.get("status") in {"qualified", "held", "absent"}:
            report = load_json_object(Path(item["report"]))
            result.append(dict(report, capture=name, prefix=prefix, capture_date=day))
        else:
            pending_days.add(day)
            result.append(
                dict(status="pending", capture=name, prefix=prefix, capture_date=day)
            )
    # A pending same-day capture must not silently disappear from a processing unit.
    return [
        dict(s, status="pending") if s["capture_date"] in pending_days else s for s in result
    ]


def _physical_id(source: Mapping[str, Any], bucket: str, existing: list[Any]) -> str:
    """Reuse the exact physical URI, or allocate a deterministic physical-source identity."""
    uri = f"s3://{bucket}/{source['prefix'].rstrip('/')}"
    matches = [
        r
        for r in existing
        if r.asset_class == "drone_multispectral"
        and str(r.data.get("storage_uri") or "").rstrip("/") == uri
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
            if str(ids[identity].data.get("storage_uri") or "").rstrip("/") != uri.rstrip("/"):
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
    sources: list[dict[str, Any]], boundaries: list[dict[str, Any]], store: Any
) -> dict[str, Any]:
    """Measure unions on the same native PostGIS connection as the catalog."""
    with store.connection.cursor() as cursor:
        return discover_survey_area_candidates(
            sources,
            boundaries,
            measure=lambda footprints, targets: measure_footprint_area(
                cursor, footprints, targets
            ),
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


def _json_bytes(value: Any) -> bytes:
    """Serialize immutable finite admission data."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _admission_without_timestamp(planned: Mapping[str, Any]) -> dict[str, Any]:
    """Compare immutable input contracts independently of the first approval time."""
    value = deepcopy(dict(planned))
    value["entry"]["approval"].pop("approved_at", None)
    return value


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
            sources = _collect_sources(client, policy, state, root)
            existing = store.dataset_queries.list()
            for source in sources:
                if source["status"] == "qualified":
                    source["dataset_id"] = _physical_id(source, policy["bucket"], existing)
            discovered = _discover(sources, boundaries, store)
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
                        _immutable(frozen, _json_bytes(planned))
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
        for version, item in sorted(state["products"].items()):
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
