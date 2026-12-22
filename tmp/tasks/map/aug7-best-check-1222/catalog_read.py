"""Read the live catalog rows that a new August 7 B North product would sit beside.

Run in the map-dagster-webserver Pod: python3 - < catalog_read.py
Reads only, and rolls back. Prints, for each dataset ID: the record keys and selected
fields, the pgSTAC collection, and the footprint count. Also lists every record whose ID or
source set mentions B North on 2026-08-07.
"""

import json

try:
    from ingestion.catalog.live_catalog import LiveCatalogStore
except ImportError:
    from ingestion.catalog.live.catalog import LiveCatalogStore

IDS = (
    "derived-odm-b north-202606121104-002",
    "derived-odm-b north-202608071204-002",
    "drone-multispectral-20260807-b north-dji-202608071204-002",
    "drone-multispectral-20260612-b north-dji-202606121104-002",
)
FIELDS = (
    "asset_class",
    "modality",
    "processing_state",
    "source",
    "source_set_id",
    "derived_from",
    "storage_uri",
    "public_asset_uri",
    "boundary_coverage",
    "processed_date",
    "updated_at",
    "created_at",
    "registered_at",
    "block_id",
    "visibility",
    "public",
)

store = LiveCatalogStore.from_env()
out = {}
with store.connection.cursor() as cursor:
    for dataset_id in IDS:
        cursor.execute(
            "select record from gis.map_catalog_datasets where dataset_id = %s", (dataset_id,)
        )
        rows = [row[0] for row in cursor.fetchall()]
        cursor.execute("select collection from pgstac.items where id = %s", (dataset_id,))
        collections = [row[0] for row in cursor.fetchall()]
        cursor.execute(
            "select count(*) from gis.map_catalog_dataset_footprints where dataset_id = %s",
            (dataset_id,),
        )
        footprints = cursor.fetchone()[0]
        record = rows[0] if rows else {}
        if isinstance(record, str):
            record = json.loads(record)
        out[dataset_id] = {
            "rows": len(rows),
            "keys": sorted(record),
            "fields": {k: record.get(k) for k in FIELDS if k in record},
            "processing_metadata_keys": sorted(record.get("processing_metadata") or {}),
            "collections": collections,
            "footprints": footprints,
        }
    cursor.execute(
        "select dataset_id from gis.map_catalog_datasets"
        " where dataset_id ilike %s or record::text ilike %s",
        ("%202608071204%", "%B-North/2026-08-07%"),
    )
    out["matches_2026_08_07"] = sorted(row[0] for row in cursor.fetchall())
store.connection.rollback()
print(json.dumps(out, indent=1, default=str))
