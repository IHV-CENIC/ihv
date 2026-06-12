# map/

Planning documents for the map-first vineyard operations application.

This area describes the intended product surface, available data sources, initial schema, and
implementation backlog for a vineyard map that combines block geometry, field imagery, sensor
readings, notes, and time-aware exploration.

## Quick Access

Install the local access LaunchAgent plist once on this Mac:

```bash
map/macos/install.sh
```

The installer leaves the agent unloaded so local PostGIS/STAC/Dagster access only runs when
started manually.

| Service        | Local access                                                                     | Backing cluster service          | Notes                                 |
| -------------- | -------------------------------------------------------------------------------- | -------------------------------- | ------------------------------------- |
| Dagster        | [http://127.0.0.1:13000](http://127.0.0.1:13000)                                 | `svc/map-dagster-webserver:3000` | Ingestion assets and materializations |
| STAC API       | [http://127.0.0.1:8080](http://127.0.0.1:8080)                                   | `svc/map-stac-api:8080`          | stac-fastapi backed by pgSTAC         |
| PostGIS/pgSTAC | [postgresql://127.0.0.1:15432/ihv-cenic](postgresql://127.0.0.1:15432/ihv-cenic) | `svc/map-postgis:5432`           | Use database/user `ihv-cenic`         |
| Reports PVC    | `~/mnt/map-dagster-reports`                                                      | `svc/ihv-dagster-webdav:8080`    | Dagster report files via rclone       |

Local access is managed by `com.ihv.map-port-forwards`; edit
`~/.config/ihv/map-port-forwards.env` to change local ports,
`MAP_PORT_FORWARD_RESTART_SECONDS`, or the report mount path. The same agent mounts
`map-dagster-pvc:map-ingestion/reports` with rclone. Start the agent only when you need map
service tunnels or report access. Once started, each `kubectl port-forward` is supervised
independently so a Dagster pod restart should reconnect the Dagster tunnel without dropping
STAC, PostGIS, or the reports mount:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ihv.map-port-forwards.plist
launchctl kickstart -k gui/$(id -u)/com.ihv.map-port-forwards
tail -f ~/Library/Logs/ihv/ihv-map-port-forwards.log
```

Stop the local tunnels when finished:

```bash
launchctl bootout gui/$(id -u)/com.ihv.map-port-forwards
```

The reports mount expects
[k8s/dagster-pvc-webdav.yaml](k8s/dagster-pvc-webdav.yaml) to expose the Dagster PVC at
`https://ihv-dagster-webdav.nrp-nautilus.io`, and a local rclone remote named
`map-dagster-pvc` to point at that endpoint. If the public WebDAV path is unavailable, set
`MAP_DAGSTER_PVC_WEBDAV_FORWARD_ENABLED=1` to use the local port-forward fallback. The editable
review sheet is `~/mnt/map-dagster-reports/unsorted-media-review-table-decisions.csv`.

## Documents

- [MAP.md](MAP.md) - product goals, target users, core workflows, and desired user experience
- [ASSET_SOURCES.md](ASSET_SOURCES.md) - source-of-truth rules for imagery, GIS assets,
  standalone-sorter boundaries, sensor data, and metadata exports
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
candidates, classification, spatial assignment, and catalog registration live in modular
`map.ingestion` components as they are implemented. Shared workflows may import those modules
when they need the same map rules; the standalone sorter is an operational comparison path, not
the long-term owner of new map logic. TiTiler and frontend services are planned follow-on
components and should be added only after their data contracts and smoke tests are explicit in
this directory.

## Pipeline Overview

A new dataset can now be discovered, inventoried, extraction-planned, path-parsed, coarsely
classified, registered into the local/Dagster catalog store, and represented as local STAC
JSON. It is not yet fully ingested in the production sense: the intake report records which
ExifTool/ffmpeg/GDAL/Rasterio extractors are required and can parse bounded GPS sidecar text,
but it does not yet execute those external extractors across full media files by default, solve
multi-block intersection, generate derivatives, or write live pgSTAC/PostGIS records.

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
  block polygons for single-block assignments. Those samples also derive report-local GeoJSON
  `capture_path`, `footprint`, and `spatial_record_candidates` payloads for the future PostGIS
  writer. Full default media extraction and multi-block split/approval logic still need to be
  added before broad automated sorting/tagging.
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
- An opt-in live catalog backend, `map.ingestion.live_catalog.LiveCatalogStore`, that writes
  dataset rows and spatial geometry columns into PostGIS, upserts STAC collections/items through
  pgSTAC, and writes the same append-only audit payloads into `gis.map_catalog_audit`.
- CLI-equivalent commands for `register`, `assets`, `process`, and `publish`.
- Optional Dagster assets, jobs, and schedules in `map.ingestion.dagster_defs`, with
  zero-config defaults in `map.ingestion.dagster_config` and materialization preview renderers
  in `map.ingestion.dagster_previews`.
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

For a live catalog smoke run inside the cluster or through the local PostGIS port-forward, use
the live backend. It reads the standard `POSTGRES_*`/`PG*` environment variables, initializes
the `gis.map_catalog_*` tables, writes spatial geometry fields when present, and uses pgSTAC
for collection/item upserts:

```bash
python -m map.ingestion.cli --store-kind live register \
  map/fixtures/datasets/i360_h4_20260107.json
```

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

The matching Dagster asset is `map_register_sorted_media_scan`, which is materialized by
`map_validation_reports_job` as part of the report-local validation catalog. Do not use
`_test/unsorted_media_report.json` as the map ingestion source of truth; generate fresh reports
from the sorted and unsorted S3 prefixes instead.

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

The full unsorted validation report enables sidecar parsing and GIS block assignment by
default. Embedded media GPS extraction remains disabled by default because it downloads and
parses sampled media objects; enable it only for bounded validation runs until runtime costs
are known.

### Sorting Approval And Rollback Manifests

Use the unsorted validation report as the source of truth for any future copy/tagging run. The
approval workflow is intentionally separate from the scanner:

1. Regenerate `/var/lib/map-ingestion/reports/unsorted-media-intake-full.json` with
   `map_validation_reports_job`.
2. Review `summary`, `review_queue`, `extracted_metadata.spatial_assignment`, and
   `extracted_metadata.capture_geometry` for every proposed ready set.
3. Generate an approval manifest and rollback manifest:

   ```bash
   python -m map.ingestion.cli sorting-approval-plan \
     --report /var/lib/map-ingestion/reports/unsorted-media-intake-full.json \
     --output /var/lib/map-ingestion/reports/sorting-approval-manifest.json \
     --rollback-output /var/lib/map-ingestion/reports/sorting-rollback-manifest.json
   ```

4. Leave candidates as `pending` until an operator explicitly approves the set ID. Narrow
   approvals can be generated with repeated `--approve-set-id <set_id>` flags and
   `--approved-by <operator>`.
5. A future copy/tagging command must reject any candidate whose `approval.status` is not
   `approved`, verify the recorded source key and ETag, and keep the original unsorted object.
6. If a copied destination needs rollback, use the generated rollback manifest to delete only
   the approved destination copies. The rollback plan never deletes source objects.

### Review Table Artifacts

`map_unsorted_media_review_table` turns the full unsorted intake report into compact
operator-facing artifacts plus an editable decision sheet:

- Markdown: `/var/lib/map-ingestion/reports/unsorted-media-review-table.md`
- CSV: `/var/lib/map-ingestion/reports/unsorted-media-review-table.csv`
- Decisions CSV: `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv`
- JSON: `/var/lib/map-ingestion/reports/unsorted-media-review-table.json`

The Markdown table is surfaced directly in the Dagster materialization metadata as the
`preview` and `review_table` fields. The materialization also exposes `review_csv_path` for
the editable sheet. The table includes priority, set path, asset class, sorting status,
review categories, block evidence, GPS point count, geometry source, proposed destination, and
review reasons.

Use `map_unsorted_media_review_table_job` when you want to refresh only the unsorted intake
report and its review table from the Dagster UI. `map_validation_reports_job` also writes the
same review-table artifacts as part of the broader validation flow.

Review-table and validation runs parse GPS sidecars with a 4 MB default cap
(`MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES`) so Mini `.SRT` telemetry is included. I360
captures usually have no text sidecar in `_unsorted`, so these jobs also enable embedded media
GPS extraction by default with `MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET=1`.
The extraction reuses `scripts/ihv_sorter` ExifTool behavior, only runs for sets that still
have zero parsed sidecar GPS points, and is capped to 12 sets by
`MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS` for interactive review refreshes. Set that cap
to `0` for a deliberate full embedded-GPS pass.

Review decisions should usually be entered by editing
`/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv`, which contains all
review rows plus editable columns:

- `review_action`: `approve`, `reject`, `set_block`, or `split`.
- `reviewed_block_id`: operator-selected block ID such as `H4`; for `split`, use a comma or
  newline separated block list such as `H4,H5`.
- `reviewed_by`: operator name or email.
- `review_notes`: optional review notes.

Refreshing the review-table job preserves existing decision values by `set_id`, so edits are
not discarded when the read-only report columns are regenerated.

`map_unsorted_media_review_actions_job` imports the editable sheet by default, then writes
approval, rollback, and copy reports to the report PVC. The Dagster Launchpad still provides
override fields for small manual adjustments:

- `approve_set_ids`: newline or comma separated set IDs to approve.
- `reject_set_ids`: newline or comma separated set IDs to reject.
- `block_overrides_json`: a JSON object mapping set IDs to operator-selected block IDs, for
  example `{"m3m-2026-03-25-dji-001": "H4"}`.
- `trigger_copy_tagging`: build a copy/tagging operation report from approved candidates.
- `execute_copy_tagging`: actually run the guarded S3 copy/tagging operations. Leave this
  disabled for review-only dry runs.
- `trigger_rollback`: build a rollback execution report from the generated rollback manifest.
- `execute_rollback`: delete approved destination copies from the rollback manifest after
  source-object preflight checks. Leave this disabled unless intentionally rolling back a prior
  copy/tagging execution.

Copy/tagging keeps source objects, verifies source ETags, refuses existing destinations, and
only executes when both `trigger_copy_tagging` and `execute_copy_tagging` are enabled.
Rollback verifies the original source object and ETag, verifies the destination copy exists,
and only deletes destination copies when both `trigger_rollback` and `execute_rollback` are
enabled.
Mixed-block sets can either be kept together with `set_block` or split with `split`. Split
decisions create one approved destination candidate per reviewed block and duplicate the same
source files, including shared sidecars, into each block-specific destination.

The Dagster UI intentionally exposes a small operator surface:

- `map_unsorted_media_review_table_job`: refresh the unsorted dry-run report and Markdown/CSV
  /JSON review-table artifacts.
- `map_unsorted_media_review_actions_job`: approve, reject, override block assignments, and
  optionally trigger guarded copy/tagging from the review artifacts.
- `map_validation_reports_job`: refresh the full sorted and unsorted validation reports,
  report-local sorted catalog, review-table artifacts, and combined summary.
- `map_sorted_media_metadata_report_job`: refresh only the sorted file-level metadata report.

In the asset catalog, the same surfaces are split into explicit groups so `default` does not
look like a safe all-purpose launch point:

- `unsorted_review`: unsorted intake plus the review-table artifact.
- `review_actions`: approval/rejection/block-override forms and guarded copy/tagging trigger.
- `sorted_metadata`: sorted file-level metadata report.
- `sorted_registration`: sorted-media catalog registration.
- `validation_reports`: combined validation summary.

```bash
python -m map.ingestion.cli metadata-report \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output tmp/sorted-media-metadata-report.json
```

The metadata report scans every sorted object and records S3 object metadata, parsed path
fields, filename-derived hints, media/sidecar roles, sidecar links, and bounded textual sidecar
content metadata when sidecar files are available. It also writes `set_validation` records that
group sorted objects by set prefix, classify each group, and flag sorted groups that need
review because their path metadata or classification confidence does not confirm a clean
sorted assignment. Use `--no-sidecar-content` for a faster inventory-only run.

The June 10, 2026 full sorted validation run wrote the file-level report to
`/var/lib/map-ingestion/reports/sorted-media-metadata-report-full-20260610.json` and the
classification validation catalog to
`/var/lib/map-ingestion/reports/sorted-validation-catalog-20260610/`.

The June 10, 2026 full unsorted dry run wrote
`/var/lib/map-ingestion/reports/unsorted-media-intake-full-20260610.json`. It is still a
review-only report until GPS/GIS block assignment is wired in.

The June 11, 2026 full unsorted validation run wrote
`/var/lib/map-ingestion/reports/unsorted-media-intake-full-20260611.json` with sidecar parsing
and GIS block assignment enabled. It scanned 115,676 objects into 185 sets, parsed 8,939
sidecar GPS points, emitted capture geometry and spatial-record candidates for 42 sets, and
kept all 185 sets in `needs_review`. The matching inert approval and rollback manifests are:

- `/var/lib/map-ingestion/reports/sorting-approval-manifest-20260611.json`
- `/var/lib/map-ingestion/reports/sorting-rollback-manifest-20260611.json`

The current cluster report is
`/var/lib/map-ingestion/reports/sorted-media-metadata-report.json`. It includes sidecar files
as first-class records and links media to available sidecars. Keep `parse_sidecar_content`
false for a complete inventory-only run; set it true only when sidecar body parsing is needed.

The Dagster UI can launch `map_sorted_media_metadata_report` without pasting a run-config YAML
block; the asset now ships with defaults for every config field, and the run page shows a
readable preview in materialization metadata.

The in-cluster Dagster webserver and daemon scaffold is [k8s/dagster.yaml](k8s/dagster.yaml).
Build the packaged Dagster runtime image whenever extractor dependencies change:

```bash
TAG=20260611-extractors bash map/scripts/build_dagster_image_in_k8s.sh
```

The image is built from [k8s/Dockerfile.dagster](k8s/Dockerfile.dagster) and carries
ExifTool, ffmpeg/ffprobe, GDAL, Rasterio, Dagster, dagster-postgres, dagster-webserver, and
awscli. The build helper uploads the small Docker context directly to S3 from the local shell
when `aws` and the Kubernetes S3 Secret are available; set `BUILD_CONTEXT_UPLOAD_MODE=k8s` to
force the older in-cluster upload Job. Refresh the mounted ingestion code and fixtures, then
apply the service:

```bash
kubectl -n ihv-cenic create configmap map-dagster-ingestion-code \
  --from-file=map/ingestion --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap map-dagster-scripts \
  --from-file=scripts/__init__.py --from-file=scripts/json_helpers.py \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap map-dagster-ihv-sorter \
  --from-file=scripts/ihv_sorter --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap map-dagster-fixtures \
  --from-file=map/fixtures/datasets --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic apply -f map/k8s/dagster.yaml
kubectl -n ihv-cenic rollout status deploy/map-dagster-webserver
kubectl -n ihv-cenic rollout status deploy/map-dagster-daemon
kubectl -n ihv-cenic exec deploy/map-dagster-webserver -- mkdir -p /var/lib/map-ingestion/gis
kubectl -n ihv-cenic cp "GIS/IHV 2026-05-26.kmz" \
  deploy/map-dagster-webserver:/var/lib/map-ingestion/gis/IHV-current.kmz
```

The daemon evaluates the schedules defined in `map.ingestion.dagster_defs`: the full sorted
metadata report refreshes nightly at `03:00 UTC`, and the full unsorted intake report refreshes
nightly at `04:00 UTC`. Dagster uses `dagster_k8s.launcher.K8sRunLauncher`, so scheduled and
UI-launched runs execute as separate Kubernetes Jobs labeled `app=map-dagster-run`. Keep the
daemon at one replica; horizontal run isolation comes from the per-run Jobs, not daemon
replicas.

The June 11, 2026 launcher smoke run
`10ac2092-ddad-4b04-89e8-13d0151107de` completed as
`job/dagster-run-10ac2092-ddad-4b04-89e8-13d0151107de` and wrote
`/var/lib/map-ingestion/reports/k8s-run-launcher-smoke.json`.

The Dagster pods also mount the minimal `scripts` package because the ingestion store reuses
`scripts/json_helpers.py` for local JSON persistence.

The webserver, daemon, and run pods store Dagster run/event/schedule metadata in `map-postgis`
through `dagster-postgres`. Runtime dependencies now come from the packaged image and its
`/opt/map-dagster-venv` virtual environment instead of being installed during pod startup. The
webserver does not mount the report PVC, so the UI can come up independently of report-storage
mount latency. Persistent map ingestion reports are written by run pods to the
`map-dagster-data-v5` ReadWriteMany `rook-cephfs-pacific` PVC at `/var/lib/map-ingestion`.

Earlier RWO block-backed claims could leave the daemon or webserver stranded behind stale RBD
attachments after node or restart failures, and SQLite on shared storage could leave Dagster in
disk sleep before binding port 3000. [k8s/dagster-restart.yaml](k8s/dagster-restart.yaml) still
uses a safe restart sequence: scale both deployments down, wait for their pods to disappear,
wait through a detach grace period for older retained claims, then start the webserver before
the daemon. Do not use a blind `kubectl rollout restart` across both deployments for routine
maintenance.

If you need to inspect Dagster definitions from inside a pod, use
`/opt/map-dagster-venv/bin/python` rather than system `python`.

The original `map-dagster-data`, intermediate `map-dagster-data-v2`, and stale
`map-dagster-data-v3` claims are intentionally retained in the live namespace after June 10,
2026 stale-use incidents. Keep bound older claims available for storage-admin recovery or
one-time data copy-back once the Ceph attachment state is cleared; new Dagster pods should use
`map-dagster-data-v5`.

Use the [Quick Access](#quick-access) LaunchAgent for local Dagster access instead of a manual
long-running `kubectl port-forward`.

## PostGIS and pgSTAC

The local scaffold in [docker-compose.yml](docker-compose.yml) is manual-only and runs:

- `postgis/postgis:18-3.6-alpine` with database and user `ihv-cenic`
- `python:3.13-slim` as a one-shot migration service that installs `pypgstac[psycopg]==0.9.11`
- `ghcr.io/stac-utils/stac-fastapi-pgstac:6.2.2` on <http://localhost:8080>

```bash
cd map
docker compose up -d postgis
docker compose run --rm pgstac-migrate
docker compose up -d stac-api
```

Stop local containers when finished:

```bash
docker compose down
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

Dagster sorted-media registration remains report-local by default. To deliberately write live
catalog records, set the asset config `store_kind: live` or
`MAP_REGISTER_SORTED_MEDIA_STORE_KIND=live`; leave it as `local` for validation/report runs.

## Source Boundaries

Map planning should reuse existing project assets instead of defining parallel sources:

- GIS block boundaries from `GIS/`
- current standalone sorter behavior from `scripts/ihv_sorter/`, used as an operational
  comparison source while map-owned `map.ingestion` modules become the reusable API
- field data availability from the `storage/` local -> S3 -> CephFS flow
- notebooks and experiments from `notebooks/`
- retrieval/indexing concepts from `mcp/` where map search needs overlap

Keep this README as the map planning entrypoint. Put detailed product behavior in `MAP.md`,
asset provenance in `ASSET_SOURCES.md`, schema decisions in `SCHEMA.md`, and implementation
tasks in `TODO.md`.
