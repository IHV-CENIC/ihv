# map/

Planning documents for the map-first vineyard operations application.

This area describes the intended product surface, available data sources, initial schema, and
implementation backlog for a vineyard map that combines block geometry, field imagery, sensor
readings, notes, and time-aware exploration.

## Quick Access

Install the local access LaunchAgent once on this Mac:

```bash
map/macos/install.sh
```

The agent keeps local loopback port-forwards open to the current map services in the
`ihv-cenic` namespace.

| Service        | Local access                                                                     | Backing cluster service          | Notes                                 |
| -------------- | -------------------------------------------------------------------------------- | -------------------------------- | ------------------------------------- |
| Dagster        | [http://127.0.0.1:13000](http://127.0.0.1:13000)                                 | `svc/map-dagster-webserver:3000` | Ingestion assets and materializations |
| STAC API       | [http://127.0.0.1:8080](http://127.0.0.1:8080)                                   | `svc/map-stac-api:8080`          | stac-fastapi backed by pgSTAC         |
| PostGIS/pgSTAC | [postgresql://127.0.0.1:15432/ihv-cenic](postgresql://127.0.0.1:15432/ihv-cenic) | `svc/map-postgis:5432`           | Use database/user `ihv-cenic`         |

Local access is managed by `com.ihv.map-port-forwards`; edit
`~/.config/ihv/map-port-forwards.env` to change local ports. Restart the agent after changes:

```bash
launchctl stop gui/$(id -u)/com.ihv.map-port-forwards
launchctl start gui/$(id -u)/com.ihv.map-port-forwards
tail -f ~/Library/Logs/ihv/ihv-map-port-forwards.log
```

## Documents

- [MAP.md](MAP.md) - product goals, target users, core workflows, and desired user experience
- [ASSET_SOURCES.md](ASSET_SOURCES.md) - source-of-truth rules for imagery, GIS assets,
  legacy sorter migration, sensor data, and metadata exports
- [SCHEMA.md](SCHEMA.md) - initial map dataset, spatial asset, sensor, time-query, and
  asset-state schema
- [TODO.md](TODO.md) - map-specific implementation backlog

## Manual GIS Import Pod

For ad-hoc GDAL and raster inspection inside the cluster, apply
[k8s/map-gis-import-pod.yaml](k8s/map-gis-import-pod.yaml). It starts a bounded
single-container pod in `ihv-cenic` using the same GDAL image family the map ingestion work
relies on for manual imports and inspection.

```bash
kubectl -n ihv-cenic apply -f map/k8s/map-gis-import-pod.yaml
kubectl -n ihv-cenic exec -it pod/map-gis-import -- bash
kubectl -n ihv-cenic delete pod map-gis-import --ignore-not-found
```

## Planned Stack

The map plan uses S3 as the durable media store, Dagster as the ingestion orchestrator,
PostGIS/pgSTAC for spatial and catalog metadata, InfluxDB for sensor time-series, stac-fastapi
for catalog search, TiTiler for raster tiles from S3-hosted COGs, and a MapLibre/deck.gl
frontend with Pannellum for 360 inspection and Cesium for later 3D/digital-twin work.

The current scaffold covers the PostGIS, pgSTAC migration, stac-fastapi foundation, and the
first Dagster-aligned ingestion code. Map-domain parsing, metadata extraction, sorting
candidates, classification, spatial assignment, and catalog registration should be added as
modular `map.ingestion` components. Shared workflows may import those modules when they need
the same map rules; the standalone sorter should be treated as a migration bridge rather than
the long-term owner of new map logic. TiTiler and frontend services are planned follow-on
components and should be added only after their data contracts and smoke tests are explicit in
this directory.

## Pipeline Overview

A new dataset can now be discovered, inventoried, extraction-planned, path-parsed, coarsely
classified, registered into the local/Dagster catalog store, and represented as local STAC
JSON. It is not yet fully ingested in the production sense: the intake report records which
ExifTool/ffmpeg/GDAL/Rasterio extractors are required and can parse bounded GPS sidecar text,
but it does not yet execute those external extractors across full media files, compute real
footprint/capture-path geometry, solve multi-block intersection, generate derivatives, or write
live pgSTAC/PostGIS records.

For an M3M drone capture with RGB, multispectral, video, and sidecars across multiple blocks,
the intended end-to-end flow is:

1. Raw files land in S3 under `s3://ihv-cenic/IHV_UPLOAD/_unsorted/`.
2. Dagster detects or is triggered for the new prefix.
3. Scanner inventories all objects.
4. Metadata extractor reads S3 object metadata plus ExifTool, ffmpeg, GDAL/Rasterio, and
   sidecars such as `.SRT`, `.MRK`, `.NAV`, and `.OBS`.
5. Sorter/organizer uses the extracted metadata to place files under the canonical sorted
   prefix, currently
   `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/m3m/<DJI_set>/`, and removes
   the unsorted tag.
6. Set assembler groups sorted files into logical datasets such as `drone_rgb_image`,
   `drone_rgb_video`, `drone_multispectral`, derived rasters, thumbnails, and proxies.
7. Spatial classifier derives footprints and capture paths, intersects GIS block boundaries,
   and records one or more block assignments with confidence.
8. Review queue catches missing GPS, ambiguous multi-block assignments, unknown media types,
   and conflicting timestamps.
9. Derivative jobs create COGs, NDVI or other vegetation-index rasters, thumbnails, proxy
   videos, and optional ODM outputs.
10. Registrar writes STAC items to pgSTAC and spatial geometry to PostGIS.
11. stac-fastapi, TiTiler, and the frontend expose datasets by block, time, modality, and
    layer.

What happens today:

- `map_unsorted_media_intake` scans `_unsorted`, groups upload sets, extracts S3 and filename
  metadata, records per-file extractor requirements for ExifTool, ffmpeg/ffprobe, GDAL, and
  Rasterio, optionally parses GPS-bearing sidecar text, coarsely classifies media, writes
  sorting/tagging candidates, and emits structured review-queue records for unresolved edge
  cases.
- `map_sorted_media_metadata_report` scans every sorted object and records bucket/key/URI,
  size, modified time, ETag, parsed path fields, filename hints, media/sidecar role, and
  sidecar links.
- `map_register_sorted_media_scan` scans `_sorted_data`, groups parent prefixes, classifies
  each group, creates dataset metadata, validates it, writes local catalog records, and writes
  local STAC JSON.

Current limitations:

- Complex M3M folders are still coarse parent-prefix groups; they are not yet split into linked
  RGB still, RGB/video, multispectral source, NDVI/derived raster, and spatial-footprint
  records. New splitting rules should live under `map.ingestion`.
- Sidecar GPS points and bounded embedded-media GPS samples can now be intersected with KML
  block polygons for single-block assignments, but capture-path derivation, full default media
  extraction, and multi-block split/approval logic still need to be added before broad
  automated sorting/tagging.
- Review is currently represented as structured JSON queue records and candidate statuses;
  there is not yet a full human review workflow.

## Ingestion Scaffold

The first ingestion slice lives in [ingestion/](ingestion/). It provides:

- Dataset metadata validation against the fields in [SCHEMA.md](SCHEMA.md).
- IHV S3 prefix helpers for `IHV/SORTED/BLOCK/DATE/SOURCE/set/`,
  `IHV/SORTED/BLOCK/DATE/SOURCE/<processed>/`, and `IHV/UNSORTED/set/`.
- Local JSON catalog, asset, product, event-log, and review-queue writes for development.
- Local catalog audit history under `logs/catalog_audit.jsonl` and
  `catalog/history/<record_type>/<record_id>.jsonl`, including previous and new state for each
  record mutation.
- Local STAC collection/item JSON and a search command that mirrors the planned stac-fastapi
  query contract.
- CLI-equivalent commands for `register`, `assets`, `process`, and `publish`.
- Optional Dagster definitions in `map.ingestion.dagster_defs`.
- Fixture datasets in [fixtures/datasets/](fixtures/datasets/) for tests and local smoke runs.

The map ingestion pipeline owns the raw-upload intake step as well as sorted registration. New
field uploads land under `s3://ihv-cenic/IHV_UPLOAD/_unsorted/`; the unsorted intake pass runs
before sorting, extracts the metadata needed for organization, and proposes canonical sorted
destinations under `IHV_UPLOAD/_sorted_data/BLOCKS/...`. These sorting candidates are the
handoff into the copy/tagging step that will place files into the existing sorted structure.

Pipeline details live in [EXTRACTION.md](EXTRACTION.md) and
[CLASSIFICATION.md](CLASSIFICATION.md).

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

The sorted-media S3 scanner runs after the sorter/organizer has placed files into
`_sorted_data/BLOCKS`. It inventories the canonical sorted output prefix and groups objects by
their parent media-set prefix:

```bash
python -m map.ingestion.cli scan-s3 \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --set-limit 25
```

This first scanner pass reports object totals, total bytes, and discovered parent prefixes. The
sorted-path parser then extracts block, capture date, source, and set name fields from prefixes
such as `IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_.../`. Classification remains
a separate step: the classifier maps sampled object names and parsed source fields to I360 row
video, drone RGB image, drone RGB video, drone multispectral, derived 3D, or review-needed
records. The parser accepts the classifier-selected `asset_class` and `modality` when building
a validated dataset record.

To run a bounded batch registration pass against the sorted prefix:

```bash
python -m map.ingestion.cli --store-root tmp/map-ingestion ingest-sorted-s3 \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --max-sets 10
```

The matching Dagster asset is `map_register_sorted_media_scan`; use `max_sets` for dry runs
before registering the full prefix. Do not use `_test/unsorted_media_report.json` as the map
ingestion source of truth; generate a fresh metadata report from the sorted files instead:
The Dagster UI can launch `map_register_sorted_media_scan_job` without pasted YAML. Its
`max_sets` default is `0`, which means all discovered sorted sets; set
`MAP_REGISTER_SORTED_MEDIA_MAX_SETS` or override the run config for bounded dry runs.

Before sorted registration, run unsorted intake against the upload prefix:

```bash
python -m map.ingestion.cli unsorted-intake \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_unsorted/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --max-sets 10 \
  --parse-sidecar-content \
  --block-kml-dir GIS/BLOCKS \
  --parse-embedded-gps \
  --max-embedded-gps-files-per-set 1 \
  --output tmp/unsorted-media-intake-report.json
```

The matching Dagster asset is `map_unsorted_media_intake`. Its cluster output path should live
under `/var/lib/map-ingestion/reports/`, for example
`/var/lib/map-ingestion/reports/unsorted-media-intake-report.json`. Leave
`parse_sidecar_content` disabled for fast full-bucket inventory runs, then enable it for
bounded dry runs or targeted review prefixes when GPS sidecar evidence is needed.
When `--block-kml-dir` / `block_kml_dir` points at the vineyard KML block directory, parsed
sidecar GPS points are intersected with block polygons. Single-block evidence can produce a
`ready` sorting candidate under that block; missing, outside, or multi-block evidence remains
in `_review`.
Use `--parse-embedded-gps` only for bounded validation runs at first. It localizes sampled media
objects, runs ExifTool for embedded GPS, and feeds those points into the same block-assignment
path. Keep `--max-embedded-gps-files-per-set` small until runtime and network costs are clear.
The report includes a top-level `review_queue` array with `missing_timestamp`, `missing_gps`,
`block_assignment_pending`, `ambiguous_block_assignment`, and `unknown_source_type` categories.
Use `--max-sets` locally, or `MAP_UNSORTED_MAX_SETS` / the Dagster run config in cluster, to
limit a dry run before scanning every grouped upload set. A value of `0` in Dagster means all
sets.

The Dagster UI can launch `map_unsorted_media_intake` without pasting a run-config YAML block;
the asset now ships with defaults for every config field. The run page also shows a readable
preview in materialization metadata, so you can inspect the summary and a few sample sets
without opening the JSON file.

### Running The Validation Reports In Dagster

Use `map_validation_reports_job` for the current operator-facing validation path. It is safe to
launch from the Dagster UI because it only scans S3, writes JSON reports to the Dagster PVC, and
writes sorted validation records to a report-local catalog. It does not copy, tag, move, or
delete S3 media.

1. Open Dagster from [Quick Access](#quick-access):
   [http://127.0.0.1:13000](http://127.0.0.1:13000).
2. In the left navigation, open **Jobs**.
3. Select `map_validation_reports_job`.
4. Click **Launchpad**.
5. Leave the generated config unchanged for the full validation run, or edit only these fields
   for a bounded run:
   - `ops.map_unsorted_media_intake.config.max_sets`
   - `ops.map_register_sorted_media_scan.config.max_sets`
   - `ops.map_unsorted_media_intake.config.parse_sidecar_content`
6. Click **Launch Run**.
7. Open the run, then inspect the materialization metadata:
   - `map_validation_reports_summary` has the combined report summary.
   - `map_unsorted_media_intake` has the unsorted dry-run `output_path`, JSON summary, and
     readable preview.
   - `map_sorted_media_metadata_report` has the sorted metadata `output_path`, JSON summary,
     and readable preview.
   - `map_register_sorted_media_scan` has the report-local catalog root and sorted registration
     counts.

Default output locations for `map_validation_reports_job` are:

- `/var/lib/map-ingestion/reports/sorted-media-metadata-report-full.json`
- `/var/lib/map-ingestion/reports/unsorted-media-intake-full.json`
- `/var/lib/map-ingestion/reports/sorted-validation-catalog/`

Use the narrower jobs only when you want one piece of the validation flow:

- `map_unsorted_media_intake_job`: refresh only the unsorted dry-run report.
- `map_sorted_media_metadata_report_job`: refresh only the sorted file-level metadata report.
- `map_register_sorted_media_scan_job`: refresh only the sorted report-local registration
  catalog.

`map_ingestion_pipeline_job` materializes the same three core assets plus a summary using the
general cluster defaults. `map_validation_reports_job` is the clearer choice while we are still
validating extraction/classification behavior because its output paths are explicitly report
scoped.

```bash
python -m map.ingestion.cli metadata-report \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output tmp/sorted-media-metadata-report.json
```

The metadata report scans every sorted object and records S3 object metadata, parsed path
fields, filename-derived hints, media/sidecar roles, sidecar links, and bounded textual sidecar
content metadata when sidecar files are available. Use `--no-sidecar-content` for a faster
inventory-only run.

The June 10, 2026 full sorted validation run wrote the file-level report to
`/var/lib/map-ingestion/reports/sorted-media-metadata-report-full-20260610.json` and the
classification validation catalog to
`/var/lib/map-ingestion/reports/sorted-validation-catalog-20260610/`.

The June 10, 2026 full unsorted dry run wrote
`/var/lib/map-ingestion/reports/unsorted-media-intake-full-20260610.json`. It is still a
review-only report until GPS/GIS block assignment is wired in.

The current cluster report is
`/var/lib/map-ingestion/reports/sorted-media-metadata-report.json`. It includes sidecar files
as first-class records and links media to available sidecars. Keep `parse_sidecar_content`
false for a complete inventory-only run; set it true only when sidecar body parsing is needed.

The Dagster UI can launch `map_sorted_media_metadata_report` without pasting a run-config YAML
block; the asset now ships with defaults for every config field, and the run page shows a
readable preview in materialization metadata.

For a single cluster-side materialization of the implemented ingestion path, launch
`map_ingestion_pipeline_job` in Dagster. It materializes unsorted intake, the sorted metadata
report, sorted-media registration, and a final `map_ingestion_pipeline_summary` asset with the
key counts. This job is safe to launch without pasted YAML because every asset has cluster
defaults rooted at `/var/lib/map-ingestion`.

The in-cluster Dagster webserver and daemon scaffold is [k8s/dagster.yaml](k8s/dagster.yaml).
Refresh the mounted ingestion code and fixtures, then apply the service:

```bash
kubectl -n ihv-cenic create configmap map-dagster-ingestion-code \
  --from-file=map/ingestion --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap map-dagster-scripts \
  --from-file=scripts/__init__.py --from-file=scripts/json_helpers.py \
  --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n ihv-cenic create configmap map-dagster-fixtures \
  --from-file=map/fixtures/datasets --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap map-dagster-gis-blocks \
  --from-file=GIS/BLOCKS --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic apply -f map/k8s/dagster.yaml
kubectl -n ihv-cenic rollout status deploy/map-dagster-webserver
kubectl -n ihv-cenic rollout status deploy/map-dagster-daemon
```

The daemon runs the scheduled Dagster materializations defined in `map.ingestion.dagster_defs`:
the full sorted metadata report refreshes nightly at `03:00 UTC`, and the full unsorted intake
report refreshes nightly at `04:00 UTC`. Scheduled asset runs currently execute inside the
singleton daemon process, so [k8s/dagster.yaml](k8s/dagster.yaml) gives the daemon generous
vertical headroom. Do not scale the daemon above one replica; use Kubernetes-launched Dagster run
pods if this needs true horizontal scale-out under heavier loads.

The Dagster pods also mount the minimal `scripts` package because the ingestion store reuses
`scripts/json_helpers.py` for local JSON persistence.

The webserver and daemon store Dagster run/event/schedule metadata in `map-postgis` through
`dagster-postgres`. Runtime dependencies are installed into pod-local `emptyDir` storage at
`/dagster-venv/venv`, avoiding slow or stuck package writes on network filesystems. The webserver
does not mount the report PVC, so the UI can come up independently of report-storage mount
latency. Persistent map ingestion reports are written by the daemon to the
`map-dagster-data-v5` ReadWriteMany `rook-cephfs-pacific` PVC at `/var/lib/map-ingestion`.

Earlier RWO block-backed claims could leave the daemon or webserver stranded behind stale RBD
attachments after node or restart failures, and SQLite on shared storage could leave Dagster in
disk sleep before binding port 3000. [k8s/dagster-restart.yaml](k8s/dagster-restart.yaml) still
uses a safe restart sequence: scale both deployments down, wait for their pods to disappear,
wait through a detach grace period for older retained claims, then start the webserver before
the daemon. Do not use a blind `kubectl rollout restart` across both deployments for routine
maintenance.

If you need to inspect Dagster definitions from inside a pod, use
`/dagster-venv/venv/bin/python` rather than system `python`.

The original `map-dagster-data`, intermediate `map-dagster-data-v2`, and stale
`map-dagster-data-v3` claims are intentionally retained in the live namespace after June 10,
2026 stale-use incidents. Keep bound older claims available for storage-admin recovery or
one-time data copy-back once the Ceph attachment state is cleared; new Dagster pods should use
`map-dagster-data-v5`.

Use the [Quick Access](#quick-access) LaunchAgent for local Dagster access instead of a manual
long-running `kubectl port-forward`.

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
```

Use the [Quick Access](#quick-access) LaunchAgent for local STAC API and PostGIS access instead
of manual long-running `kubectl port-forward` processes.

## Source Boundaries

Map planning should reuse existing project assets instead of defining parallel sources:

- GIS block boundaries from `GIS/`
- legacy sorted and unsorted media behavior from `scripts/ihv_sorter/`, used as migration
  input until equivalent map-owned modules exist
- field data availability from the `storage/` local -> S3 -> CephFS flow
- notebooks and experiments from `notebooks/`
- retrieval/indexing concepts from `mcp/` where map search needs overlap

Keep this README as the map planning entrypoint. Put detailed product behavior in `MAP.md`,
asset provenance in `ASSET_SOURCES.md`, schema decisions in `SCHEMA.md`, and implementation
tasks in `TODO.md`.
