"""Register the first published August 7 B North orthophoto in the live map catalog.

Run in the map-dagster-webserver Pod with the production plan first on stdin:
    cat plan_prefix.py register_new.py | python3 - MODE

plan_prefix.py sets PLAN_JSON to the plan of build_sorted_odm_pipeline_report for
IHV/SORTED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002. MODE is dry or write.

Both modes stop at the first unexpected state:
1. The live catalog has no row and no STAC item for the source set or the derived COG.
2. bind_published_rtk_summary reads the source RTK summary and source manifest from
   derivatives/odm/, as the sorted ODM registration does, and position_review_hold_reason
   returns no hold.
3. review_cog_coverage measures the public COG inside its B North boundary and passes.
4. dry: register_published_sorted_odm_products writes into a temporary local catalog. The
   script prints the records and STAC items that it made.
   write: the same function writes into the live catalog. Then the dataset writer and the
   pgSTAC upsert add boundary_coverage to the derived record and item, as the December 8
   coverage backfill did. The script reads every row back.
"""

import datetime
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

from ingestion.catalog.catalog_backends import catalog_store_from_settings
from ingestion.catalog.dataset_contracts import validate_dataset_record
from ingestion.odm.direct.cog_coverage_review import review_cog_coverage
from ingestion.odm.sorted.registration import register_published_sorted_odm_products
from ingestion.odm.sorted.rtk_summary import (
    bind_published_rtk_summary,
    position_review_hold_reason,
)

try:
    from ingestion.catalog.live_catalog import LiveCatalogStore
    from ingestion.catalog.live_catalog_stac import pgstac_item, upsert_stac_item
except ImportError:
    from ingestion.catalog.live.catalog import LiveCatalogStore
    from ingestion.catalog.live.stac import pgstac_item, upsert_stac_item
try:
    from ingestion.spatial.postgis_reference import load_postgis_boundary_records
except ImportError:
    from ingestion.catalog.live.postgis_reference import load_postgis_boundary_records

MODE = sys.argv[1]
DERIVED = "derived-odm-b north-202608071204-002"
SOURCE = "drone-multispectral-20260807-b north-dji-202608071204-002"
REPORT_URI = (
    "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002/"
    "derivatives/odm/trial-heading-gate.json"
)
EARTH_RADIUS_M = 6_371_008.8
MAP_MINIMUM_M = 50
PLAN = json.loads(PLAN_JSON)  # noqa: F821 - set by plan_prefix.py


def digest(value):
    """Return a short digest of a JSON value."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[
        :16
    ]


def size_m(bbox):
    """Return the width and height of a WGS84 bbox in metres, as the map computes them."""
    west, south, east, north = bbox
    mid = math.radians((south + north) / 2)
    width = EARTH_RADIUS_M * abs(math.radians(east - west)) * math.cos(mid)
    return round(width, 1), round(EARTH_RADIUS_M * abs(math.radians(north - south)), 1)


def read_live(store, dataset_id):
    """Return the record rows, item collections, the item, and the footprint count."""
    with store.connection.cursor() as cursor:
        cursor.execute(
            "select record from gis.map_catalog_datasets where dataset_id = %s", (dataset_id,)
        )
        rows = [row[0] for row in cursor.fetchall()]
        cursor.execute("select collection from pgstac.items where id = %s", (dataset_id,))
        collections = [row[0] for row in cursor.fetchall()]
        item = (
            pgstac_item(cursor, dataset_id, collections[0]) if len(collections) == 1 else None
        )
        cursor.execute(
            "select count(*) from gis.map_catalog_dataset_footprints where dataset_id = %s",
            (dataset_id,),
        )
        footprints = cursor.fetchone()[0]
    store.connection.rollback()
    return rows, collections, item, footprints


now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
live = LiveCatalogStore.from_env()
line = {"mode": MODE, "at": now}
try:
    for dataset_id in (SOURCE, DERIVED):
        rows, collections, _, footprints = read_live(live, dataset_id)
        if rows or collections or footprints:
            raise SystemExit(f"{dataset_id} already has catalog rows")

    bound = bind_published_rtk_summary(PLAN)
    product = bound["orthomosaic_products"][0]
    hold = position_review_hold_reason({}, product)
    if hold:
        raise SystemExit(f"position hold: {hold}")
    if product["dataset_id"] != DERIVED or product["source_set_id"] != SOURCE:
        raise SystemExit("plan identity differs")
    line["rtk_summary"] = product["processing_metadata"]["source_rtk_summary"]

    names = {
        str(r["boundary_id"]): str(r.get("boundary_name") or "")
        for r in load_postgis_boundary_records()
    }
    review = review_cog_coverage(
        {
            "public_asset_uri": product["public_asset_uri"],
            "ihv_storage_prefix": product["ihv_storage_prefix"].rstrip("/"),
            "route_boundary_id": product.get("route_boundary_id"),
            "block_id": product.get("block_id"),
            "processing_metadata": product.get("processing_metadata") or {},
        }
    )
    measurements = review.get("measurements") or []
    line["coverage_review"] = {k: review.get(k) for k in ("status", "reason", "policy")}
    if review.get("status") != "passed" or not measurements:
        raise SystemExit("coverage review did not pass: %s" % json.dumps(review)[:600])
    coverage = {
        "boundaries": [
            {
                "boundary_id": m["boundary_id"],
                "boundary_name": names[m["boundary_id"]],
                "valid_percent": math.floor(m["valid_fraction"] * 10000) / 100,
            }
            for m in measurements
        ],
        "measured_at": now,
        "method": "cog_boundary_coverage",
    }
    line["coverage"] = coverage

    if MODE == "dry":
        with tempfile.TemporaryDirectory() as root:
            local = catalog_store_from_settings(store_kind="local", store_root=root)
            result = register_published_sorted_odm_products(
                bound, local, report_uri=REPORT_URI
            )
            records = {
                r.dataset_id: r.to_dict() if hasattr(r, "to_dict") else r.__dict__
                for r in local.dataset_queries.list()
            }
            items = {
                p.name: json.loads(p.read_text())
                for p in Path(local.layout.stac_items_dir).rglob("*.json")
            }
        derived = records.get(DERIVED) or {}
        line.update(
            result=result,
            record_ids=sorted(records),
            item_files=sorted(items),
            derived_record=derived,
            source_record=records.get(SOURCE),
            items=items,
            size_m=size_m(derived["bbox"]) if derived.get("bbox") else None,
        )
        if derived.get("bbox"):
            line["hidden_on_map"] = all(v < MAP_MINIMUM_M for v in size_m(derived["bbox"]))
            validate_dataset_record({**derived, "boundary_coverage": coverage})
    elif MODE == "write":
        store = catalog_store_from_settings(store_kind="live", store_root="")
        try:
            result = register_published_sorted_odm_products(
                bound, store, report_uri=REPORT_URI
            )
        finally:
            store.close()
        line["result"] = result
        if DERIVED not in result.get("registered_orthomosaic_dataset_ids", []):
            raise SystemExit("derived COG was not registered: %s" % json.dumps(result)[:600])
        rows, collections, item, footprints = read_live(live, DERIVED)
        if len(rows) != 1 or item is None:
            raise SystemExit(f"after register: rows {len(rows)} collections {collections}")
        record = dict(rows[0])
        new_record = {**record, "boundary_coverage": coverage}
        props = item["properties"]
        new_item = {**item, "properties": {**props, "ihv:boundary_coverage": coverage}}
        validated = validate_dataset_record(new_record)
        live.dataset_writes.update(validated)
        upsert_stac_item(live.connection, live.schema, new_item)
        rows, collections, saved_item, footprints = read_live(live, DERIVED)
        src_rows, src_collections, src_item, src_footprints = read_live(live, SOURCE)
        line.update(
            derived_collection=collections,
            derived_footprints=footprints,
            derived_record=rows[0] if rows else None,
            derived_item=saved_item,
            record_matches=bool(rows) and rows[0] == new_record,
            item_matches=saved_item == new_item,
            source_rows=len(src_rows),
            source_collections=src_collections,
            source_footprints=src_footprints,
            source_record=src_rows[0] if src_rows else None,
            size_m=size_m(rows[0]["bbox"]) if rows and rows[0].get("bbox") else None,
            record_digest=digest(rows[0]) if rows else None,
        )
    else:
        raise SystemExit(f"unknown mode {MODE}")
    print(json.dumps(line, sort_keys=True, default=str), flush=True)
finally:
    live.close()
