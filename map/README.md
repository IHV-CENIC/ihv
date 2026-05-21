# map/

Planning documents for the map-first vineyard operations application.

This area describes the intended product surface, available data sources, initial schema, and
implementation backlog for a vineyard map that combines block geometry, field imagery, sensor
readings, notes, and time-aware exploration.

## Documents

- [MAP.md](MAP.md) - product goals, target users, core workflows, and desired user experience
- [ASSET_SOURCES.md](ASSET_SOURCES.md) - source-of-truth rules for imagery, GIS assets, sorter
  outputs, sensor data, and metadata exports
- [SCHEMA.md](SCHEMA.md) - initial map dataset, spatial asset, sensor, time-query, and
  asset-state schema
- [TODO.md](TODO.md) - map-specific implementation backlog

## Planned Stack

The map plan uses S3 as the durable media store, Dagster as the ingestion orchestrator,
PostGIS/pgSTAC for spatial and catalog metadata, InfluxDB for sensor time-series,
stac-fastapi for catalog search, TiTiler for raster tiles from S3-hosted COGs, and a
MapLibre/deck.gl frontend with Pannellum for 360 inspection and Cesium for later 3D/digital-twin
work.

The current scaffold covers the PostGIS, pgSTAC migration, stac-fastapi foundation, and the
first Dagster-aligned ingestion code. TiTiler and frontend services are planned follow-on
components and should be added only after their data contracts and smoke tests are explicit in
this directory.

## Ingestion Scaffold

The first ingestion slice lives in [ingestion/](ingestion/). It provides:

- Dataset metadata validation against the fields in [SCHEMA.md](SCHEMA.md).
- IHV S3 prefix helpers for `IHV/SORTED/BLOCK/DATE/SOURCE/set/`,
  `IHV/SORTED/BLOCK/DATE/SOURCE/<processed>/`, and `IHV/UNSORTED/set/`.
- Local JSON catalog, asset, product, event-log, and review-queue writes for development.
- Local STAC collection/item JSON and a search command that mirrors the planned
  stac-fastapi query contract.
- CLI-equivalent commands for `register`, `assets`, `process`, and `publish`.
- Optional Dagster definitions in `map.ingestion.dagster_defs`.
- Fixture datasets in [fixtures/datasets/](fixtures/datasets/) for tests and local smoke runs.

Example local smoke flow:

```bash
python -m map.ingestion.cli --store-root tmp/map-ingestion register \
  map/fixtures/datasets/i360_h4_20260107.json
python -m map.ingestion.cli --store-root tmp/map-ingestion process \
  i360-20260107-h4-vid-022 preview
python -m map.ingestion.cli --store-root tmp/map-ingestion publish \
  i360-20260107-h4-vid-022
python -m map.ingestion.cli --store-root tmp/map-ingestion search \
  --block-id H4 --modality i360 --processing-state published
```

Local registration writes STAC-like artifacts under
`tmp/map-ingestion/catalog/stac/collections/` and `tmp/map-ingestion/catalog/stac/items/`.
Search returns a STAC FeatureCollection filtered by the same core fields planned for
stac-fastapi: block, bounding box, time range, modality, source, scale, asset class, and
processing state.

The sorted-media S3 scanner inventories the current sorter output prefix and groups objects by
their parent media-set prefix:

```bash
python -m map.ingestion.cli scan-s3 \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --set-limit 25
```

This first scanner pass reports object totals, total bytes, and discovered parent prefixes. The
sorted-path parser then extracts block, capture date, source, and set name fields from prefixes
such as `IHV_UPLOAD/_sorted_data/CREEK/2025-10-03/m3m/DJI_.../`. Classification remains a
separate step: the classifier maps sampled object names and parsed source fields to I360 row
video, drone RGB image, drone RGB video, drone multispectral, derived 3D, or review-needed
records. The parser accepts the classifier-selected `asset_class` and `modality` when building
a validated dataset record.

To run a bounded batch registration pass against the sorted prefix:

```bash
python -m map.ingestion.cli --store-root tmp/map-ingestion ingest-sorted-s3 \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --max-sets 10
```

The matching Dagster asset is `map_register_sorted_media_scan`; use `max_sets` for dry runs
before registering the full prefix. Do not use `_test/unsorted_media_report.json` as the map
ingestion source of truth; generate a fresh metadata report from the sorted files instead:

```bash
python -m map.ingestion.cli metadata-report \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output tmp/sorted-media-metadata-report.json
```

The metadata report scans every sorted object and records S3 object metadata, parsed path
fields, filename-derived hints, media/sidecar roles, sidecar links, and bounded textual sidecar
content metadata when sidecar files are available. Use `--no-sidecar-content` for a faster
inventory-only run.

For the full bucket report, run the matching Dagster asset inside the cluster-backed webserver
pod so the output lands on the Dagster PVC:

```bash
kubectl -n ihv-cenic exec deploy/map-dagster-webserver -- sh -lc 'cd /workspace && python - <<'"'"'PY'"'"'
import os
from dagster import materialize
from map.ingestion.dagster_defs import map_sorted_media_metadata_report

materialize(
    [map_sorted_media_metadata_report],
    run_config={
        "ops": {
            "map_sorted_media_metadata_report": {
                "config": {
                    "s3_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/",
                    "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
                    "output_path": "/var/lib/map-ingestion/reports/sorted-media-metadata-report.json",
                    "max_sidecar_bytes": 64000,
                    "parse_sidecar_content": False,
                }
            }
        }
    },
)
PY'
```

The current cluster report is
`/var/lib/map-ingestion/reports/sorted-media-metadata-report.json`. It includes sidecar files as
first-class records and links media to available sidecars. Keep `parse_sidecar_content` false
for a complete inventory-only run; set it true only when sidecar body parsing is needed.

The in-cluster Dagster webserver scaffold is [k8s/dagster.yaml](k8s/dagster.yaml). Refresh the
mounted ingestion code and fixtures, then apply the service:

```bash
kubectl -n ihv-cenic create configmap map-dagster-ingestion-code \
  --from-file=map/ingestion --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap map-dagster-fixtures \
  --from-file=map/fixtures/datasets --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic apply -f map/k8s/dagster.yaml
kubectl -n ihv-cenic rollout status deploy/map-dagster-webserver
kubectl -n ihv-cenic port-forward svc/map-dagster-webserver 3000:3000
```

## PostGIS and pgSTAC

The local scaffold in [docker-compose.yml](docker-compose.yml) runs:

- `postgis/postgis:18-3.6-alpine` with database and user `ihv-cenic`
- `python:3.13-slim` as a one-shot migration service that installs `pypgstac[psycopg]==0.9.11`
- `ghcr.io/stac-utils/stac-fastapi-pgstac:6.2.2` on <http://localhost:8080>

```bash
cd map
docker compose up -d postgis
docker compose run --rm pgstac-migrate
docker compose up -d stac-api
```

The Kubernetes scaffold is [k8s/postgis-pgstac.yaml](k8s/postgis-pgstac.yaml). It creates the
same database/user in the `ihv-cenic` namespace, stores PostGIS data on a `rook-ceph-block`
PVC, runs the pgSTAC migration as a Job, and exposes the STAC API through a ClusterIP Service.

```bash
kubectl -n ihv-cenic apply -f map/k8s/postgis-pgstac.yaml
kubectl -n ihv-cenic logs job/map-pgstac-migrate
kubectl -n ihv-cenic port-forward svc/map-stac-api 8080:8080
```

## Source Boundaries

Map planning should reuse existing project assets instead of defining parallel sources:

- GIS block boundaries from `GIS/`
- sorted and unsorted media context from `scripts/ihv_sorter/`
- field data availability from the `storage/` local -> S3 -> CephFS flow
- notebooks and experiments from `notebooks/`
- retrieval/indexing concepts from `mcp/` where map search needs overlap

Keep this README as the map planning entrypoint. Put detailed product behavior in `MAP.md`,
asset provenance in `ASSET_SOURCES.md`, schema decisions in `SCHEMA.md`, and implementation
tasks in `TODO.md`.
