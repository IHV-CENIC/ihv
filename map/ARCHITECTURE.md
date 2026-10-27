# IHV-CENIC Map Architecture

**Service access:** [Map webapp](https://map-ihv-cenic.nrp-nautilus.io/) ·
[STAC catalog](https://map-ihv-cenic.nrp-nautilus.io/stac/) · [PostGIS and QGIS setup](QGIS.md)
· [InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/).

## Scope and current-state rule

This is the implementation and operations guide for the map stack. It describes the components
that currently own data, serving, authentication, and processing. It also identifies planned
components without presenting them as deployed. The user-facing behavior is documented in
[WEBAPP.md](WEBAPP.md). Data contracts are documented in [SCHEMA.md](SCHEMA.md), and the
current sorting decision process is documented in [SORTING.md](SORTING.md).

The stack is intentionally split by responsibility:

- S3 stores immutable or durable media and reports.
- PostGIS stores spatial records and private field-capture records.
- pgSTAC stores STAC collections and items.
- Dagster coordinates ingestion, review, processing, and durable reports.
- stac-fastapi and TiTiler publish catalog and raster views.
- The React/MapLibre frontend is the public map and the same-origin gateway to private
  services.
- Better Auth, the field-capture API, and the internal STT adapter support private Scout work.

All production map resources live in the `ihv-cenic` Kubernetes namespace. The checked-in local
Compose stack is for development and inspection. It is not a substitute for the deployed
services or a production-control plane.

## System context (staged sorted-media target)

```text
Backup Mac
  /Volumes/ihv-studio-ext/IHV-UPLOAD
  /Volumes/ihv-studio-ext/IHV/SORTED
       |
       | scheduled sync
       v
S3: s3://ihv-cenic/
  |_ IHV_UPLOAD/_unsorted/ -------------+
  |_ IHV_UPLOAD/_dagster_artifacts/     | inventory, metadata, classification,
  |_ IHV_UPLOAD/_watch/ ready markers   | review, approved copy/tagging
       |                                v
       +--> CephFS intake mirror
       +--> Dagster webserver / daemon --> run pods and reports PVC
                                                   +--> canonical S3: IHV/SORTED/BLOCKS/...
                                                   +--> derivative workspaces and COG publication
                                                                    |
                                                                    v
                         PostGIS spatial records <---- registration ----> pgSTAC items
                                   |                                      |
                                   |                                      v
Public browser --> Map frontend / Nginx --> /stac/ --> stac-fastapi ----> catalog search
                     |                    /titiler/ --> TiTiler --------> COG tiles from S3
                     +--> MapLibre: imagery, boundaries, sensors, public Scout projection
```

The private field-capture path is deliberately separate from the catalog path:

```text
Field browser --> map frontend / Nginx --> /api/auth/ --> Better Auth
     |                                             |
     | short-lived JWT                             +--> auth schema in PostGIS
     v
/field-capture-api/ --> FastAPI --> private gis.field_capture_* tables
     |                     |
     | server-issued PUT   +--> queued media jobs --> Dagster watcher
     v                                                  |
S3: IHV/SCOUT/... <-------------------------------------+
                                                        +--> media worker --> internal Canary STT
```

Only intentionally public Scout records are projected back into the public map. Field-capture
records do not become STAC items.

ChirpStack sensor delivery is isolated from browser traffic. Each application sends JSON events
over HTTPS with a dedicated Bearer token to `/chirpstack-integration`. The
`map-sensor-ingestion` service validates that token and persists raw events plus query-facing
uplinks in the `chirpstack` schema. The same machine boundary accepts bounded Mac Studio
watchdog events at `/chirpstack-integration/watchdog-heartbeat` and returns the latest
PostgreSQL receipt time and server-computed age to an external cluster dead-man. InfluxDB
remains a live sink, while the Postgres copy is an independently queryable backup and
notebook/dashboard source. Historical rows carry exact nanosecond identities and explicit
`influxdb` plus `thingsboard_reconciled` provenance. Within the service, `event_records` owns
raw-event projection, replay payload reconstruction, identity lookup bounds, and pure
historical/live identity reconciliation. `repository_writes` owns raw-event and bulk-uplink
persistence, while `repository` owns connection recovery, transactions, and read queries.
Historical aggregate readers reuse one half-open Influx-source window and optional device scope
without coupling their projections or result normalization. Its deployment excludes
`bak-hpc2.csub.edu`, whose kubelet stalls caused repeated heartbeat API liveness failures.
Remove that quarantine only after independent node health verification.

Within `map/field_capture/`, the aggregate repository owns only connection recovery and schema
composition. `api` owns configuration, authentication, middleware, and lifecycle assembly, then
composes four versioned HTTP owners. `api_capture_routes` adapts authenticated session,
track-point, event, and visibility writes. `api_scout_routes` owns public and owner-scoped
Scout reads. `api_public_media_routes` owns visibility-gated public playback.
`api_authenticated_media_routes` owns authenticated upload, completion, and playback workflows.
`api_http` owns the shared identity-dependency type and non-enumerating 404 contract. The two
media playback owners additionally reuse its identical 404/409 mapping and download-response
projection without merging their authenticated and public endpoints. The capture and Scout
route handlers call the connection-bound `capture_records`, `scout_event_queries`,
`scout_event_visibility`, and `scout_routes` owners directly, so request-model adaptation stays
at the matching HTTP boundary and display-safe Scout projection stays in its focused owner
instead of passing through an aggregate route or service facade. `scout_event_queries` owns the
distinct owner-scoped and public read predicates, `scout_event_projection` owns display-safe
records and database-value normalization, while `scout_event_visibility` owns only the
verified-owner update and `scout_routes` independently rechecks session ownership or
public-event visibility before reading a bounded route window. `media_service` owns only
workflows that cross PostGIS, S3 presigning, and the durable queue. It uses `media_records` for
upload identity, parent authorization, explicit private-owner and public-event playback
queries, plus their shared execution/row projection. The service then reuses one
completed-upload validation and signing path while `media_jobs` retains atomic queue
transitions. `media_job_projection` owns the immutable claimed-job record and database-row
conversion consumed directly by the queue repository and worker. `persistence` owns the single
typed record-kind ownership predicate used by those direct persistence owners. Session and
event authorization select their trusted table and identifier column without separate query
flows. The map-wide `postgres_json` owner supplies the required psycopg JSON adapter directly
to Field Capture and live-catalog writers. `postgres_runtime` owns UUID-enabled connection
construction, locked closed-connection replacement, process-owned closure, the canonical host,
port, database, user, and password settings record, prefixed environment decoding, and the
environment-settings-to-repository bootstrap and initialize-and-always-close lifecycle shared
by Field Capture and sensor ingestion. Each service retains its exact environment prefix and
configuration exception, while sensor ingestion retains its runtime identity and timeout
policy. Transaction retry policy, repositories, schemas, and direct module entrypoints remain
service-specific.

## Data domains and durable locations

| Domain                       | Owner                                         | Durable location after the staged rollout                                       | Operational meaning                                                                                           |
| ---------------------------- | --------------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Raw field intake             | Backup Mac and S3                             | `IHV_UPLOAD/_unsorted/`                                                         | New files waiting for inventory, classification, and review.                                                  |
| Canonical sorted media       | Dagster/sorter and approved organizer actions | `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`                              | Candidate or validated sorted structure used by report paths and production organization.                     |
| Intermediate artifacts       | Dagster                                       | `IHV_UPLOAD/_dagster_artifacts/map-ingestion/`                                  | Per-set parts, caches, and report artifacts. Not user-facing media.                                           |
| Published raster delivery    | COG publisher                                 | `IHV/PUBLISHED/{BLOCKS,UGCS}/<boundary>/<date>/<source>/<set>/`                 | Public COGs eligible for TiTiler and catalog exposure after registration.                                     |
| Private Scout media          | Field-capture API                             | `IHV/SCOUT/<owner>/<session-or-event>/<media>/...`                              | Server-owned, access-controlled attachments.                                                                  |
| Operational reports          | Dagster                                       | `map-dagster-data-west-v1` West CephFS PVC, served through authenticated WebDAV | Review tables, run reports, manifests, and audit artifacts.                                                   |
| Spatial and catalog metadata | PostGIS and pgSTAC                            | `map-postgis`                                                                   | Boundaries, sensors, complete GIS archive/features/resources, STAC records, and private field-capture tables. |
| Sensor measurements          | ChirpStack, InfluxDB, and sensor ingestion    | InfluxDB plus `chirpstack` tables in `map-postgis`                              | Live readings with an independently queryable Postgres copy. The map location inventory remains in `gis`.     |

The synchronized backup-machine rollout is complete. Its versioning-guarded nightly uploader
first reconciles the local backup, then synchronizes raw intake from
`/Volumes/ihv-studio-ext/IHV-UPLOAD` to `s3://ihv-cenic/IHV_UPLOAD/` and the sibling
`/Volumes/ihv-studio-ext/IHV/SORTED` tree to `s3://ihv-cenic/IHV/SORTED/`. No direct two-way S3
agent runs: there is no NVMe sorted root, and a raw agent would compete with the
external-volume upload owner. Missing Mac-owned keys receive S3 delete markers. The S3-owned
`IHV_UPLOAD/_dagster_artifacts/` and `IHV_UPLOAD/_watch/` namespaces are excluded from local
mirror comparison and deletion. The `ihv-s3-to-cephfs-nightly` CronJob continues to mirror the
operational intake prefix to `/home/shared/ihv-data/IHV_UPLOAD` on the shared CephFS PVC.

S3 remains the durable media authority. The CephFS copy, Dagster PVC, local rclone report
mount, and browser cache are operational replicas or views and must not be treated as
independent sources of truth.

Dagster service startup isolation is deployed and verified in
[the rollout record](../tmp/tasks/storage/dagster-startup-isolation.md). The webserver and
daemon use local scratch space, PostgreSQL state, and S3 compute logs in the new configuration.
Worker PVCs and historical logs remain on Central until their separate migration is verified.

## Ingestion and publication pipeline

`common.environment` is the direct owner for generic process-environment normalization shared
by Dagster configuration, guarded S3 clients, Field Capture, and sensor ingestion. Boolean and
general integer readers retain strict run-config behavior. Bounded readers preserve each
service's public configuration exception, and the positive-integer reader can deliberately
restore maintained client defaults for malformed timeout, retry, and connection-pool overrides.
Comma-separated process lists and exact required database credentials use the same repository
owner without normalizing password bytes. The sorted-media configuration owner retains only its
domain-specific `MAP_INGESTION_STORE_ROOT` default. There is no map-wide, ingestion-specific,
Dagster-specific, or per-runtime environment facade. Dagster, Field Capture, sensor-ingestion,
and sorter images stage `common.environment` directly.

`map.s3_client` is the direct boto3 construction owner shared by Field Capture, embedded-GPS
cache transport, and review actions. Each consumer retains its own environment, credential,
timeout, and retry policy, then supplies one immutable resolved runtime to the shared builder.
Both Field Capture images and the Dagster image stage this map-wide dependency explicitly.
Consumer modules do not construct botocore configuration or boto3 clients themselves.

Dagster materialization previews also follow direct ownership. The sorted and unsorted media
inventory assets share `dagster_media_report_previews.py`. Sorted catalog registration uses
`dagster_registration_preview.py`, and the consolidated no-write validation asset uses
`dagster_validation_preview.py`. Five asset/job modules import only the renderer for their own
materialization.

Dagster media configuration follows direct workflow ownership too.
`dagster_media_environment.py` translates the embedded-GPS fields and constants genuinely
shared across media workflows, while `dagster_sorted_media_defaults.py` and
`dagster_unsorted_media_defaults.py` own their independent source, report, catalog, and
extractor settings.

`dagster_schema.py` owns both default-to-Dagster-field projection and runtime configuration
precedence shared by production, standalone, direct-ODM, selected-set, and parallel report
assets. Source defaults are copied first, Dagster op config replaces them second, and only
explicit durable values propagated by a later stage may override both. The production context
owner now retains only upstream-output and registration projection. It is not a second config
merge surface.

Dagster execution definitions use the same direct composition boundary. `dagster_asset_jobs.py`
constructs the ten explicit named asset jobs in stable display order, while
`dagster_schedules.py` owns the two nightly report schedules plus approval and active-run
guards for the direct-ODM schedule. `dagster_defs.py` composes those owners with the unified
upload-watcher sensor.

The root `requirements-dagster.txt` file owns the exact Dagster, Kubernetes, Postgres, and
webserver package versions for both the dedicated local definitions environment and the next
runtime image build. The build-context script includes that file, and the Dockerfile installs
it before running `pip check` and direct import smoke checks. It does not carry independent
Dagster pins. The general environment remains separate for ChirpStack's newer Protobuf runtime.
The root validation gate runs every `test_map_ingestion_dagster_*` module in that isolated
environment and excludes the same modules from general pytest discovery, so dependency
separation does not create skipped or duplicate coverage.

Production result ownership is direct as well. `dagster_production_workflow.py` owns sequential
execution of the six effectful report stages for the standalone helper, while
`dagster_production_results.py` owns the typed materialized-stage contract and pure final
summary/path shaping used by the stage-eight asset.

### Intake trigger and safety boundary

The ordinary map intake path is a scheduled Dagster inventory/report refresh or an intentional
manual run. The current schedules refresh sorted-media metadata at `03:00 UTC` and the unsorted
review table at `04:00 UTC`. A separate ten-minute schedule advances only an explicitly
approved direct-ODM manifest and skips while an earlier batch remains active. There is no
deployed direct S3 event-notification trigger for this workflow.

The separate `map_unified_upload_watcher` Dagster sensor is not an S3 event listener. Its
`dagster_upload_watcher_sensor` adapter supplies the daemon runtime, while
`dagster_upload_watcher_settings` owns validated environment configuration,
`dagster_upload_watcher_snapshot` owns the bounded S3 snapshot, `dagster_upload_watcher_state`
owns durable cursor decoding plus pure queue-count and replica decisions, and
`dagster_upload_watcher_scaling` owns Postgres queue access and Kubernetes scale-subresource
transport. Snapshot and cursor decoding share strict optional-string normalization directly
from `common.text_values` without sharing provider or state policy. The sensor checks immutable
ready markers under `IHV_UPLOAD/_watch/` every 15 seconds, records the settled starting
snapshot without replaying historic uploads, and starts a catalog-only production pipeline only
when a later complete-batch marker appears. It also scales the private field-capture worker and
STT Deployment from the durable media-job queue. Uploaders must write a ready marker only after
the batch is complete.

An intake or report run is safe to launch only when it is configured for report-local catalog
state and no-copy actions. Any production copy, tag, delete, derivative, or live-catalog action
requires the corresponding explicit approval and production settings. No run should infer that
authority merely because data is present in `_unsorted`.

### Processing stages

The production asset sequence in `map_ingestion_production_pipeline_job` is:

1. Inventory grouped raw upload sets from `_unsorted`.
2. Parse file paths and metadata. Record the external extractor requirements and bounded output
   for ExifTool, ffmpeg/ffprobe, GDAL, Rasterio, and available GPS sidecars.
3. Classify source, modality, date, and capture-set shape. Segment each drone set's GPS
   sequence at implausible jumps, trim short launch/landing endpoints only when they add no
   unique typed field or route evidence, build a hull per retained segment, and calculate
   smallest-contained block/route evidence directly from canonical typed PostGIS boundaries.
4. Produce a review queue for missing timestamps or GPS, partial or ambiguous footprint fits,
   time-adjacent combination candidates, nonadjacent-block splits, unknown media, conflicting
   evidence, and duplicate cases. I360, phone, and glasses media remains single-block and is
   grouped by source, day, and block only after individual-file assignment.
5. Propose canonical organization and derivative plans without mutating S3 by default. A split
   plan is executable only when each media file maps to one independently verified route
   footprint. Sidecars are duplicated intentionally and lineage markers distinguish those
   copies from true duplicates.
6. After explicit review approval, verify source ETags, copy/tag to the approved canonical
   destination, verify all destinations, and only then remove a complete source group when the
   approved action permits removal.
7. Run selected derivative processors. For approved M3M still-image work, a low-resource source
   transfer Job first materializes the selected set on CephFS. Only then does the size-tiered
   direct ODM processor reserve its CPU and memory. A measured output-grid outlier can opt into
   the 1-TiB per-Pod recovery ceiling. When its verified multispectral meshes align, the
   recovery tiles each mesh and renders every band/tile at the original GSD, mosaics each band,
   then streams them into the same four-band TIFF instead of asking Kubernetes for an
   inadmissible larger single- Pod renderer. `nodeodm-service` is a separate, bounded internal
   API for explicitly submitted small image sets: it queues one task at a time, rejects sets
   over 512 images, and limits ODM to four-way concurrency. It is not a ScaleODM worker and it
   does not replace the direct-ODM Job route. Historical ScaleODM deployment manifests remain
   as operational evidence. Map ingestion owns no API client, CLI, or Dagster submission stage
   for that service. CPU direct-ODM processors pin their GDAL-capable image and preflight the
   renderer's GDAL executables before expensive work. An operator-selected retry receives a
   distinct Job name and retains both the failed-job evidence and the CephFS workspace.
8. Publish COGs, range-inspect public outputs, validate them through TiTiler, and register
   source and derived items plus spatial geometry in the live catalog.
9. Apply the publish decision. Catalog-only decisions retain registered records without
   exposing a data class in the frontend. Publishing refreshes the STAC items that public map
   search sees.

`spatial_capture_geometry.py` owns bounded GPS-to-GeoJSON point/path construction, derived
footprints, and assignment-ready point extraction. Capture, live-boundary, and public-COG
adapters serialize their distinct records while reusing the GeoJSON-ordered coordinate-bounds
primitive from `GIS.kmz.kml_polygon_geometry`. `spatial_record_candidates.py` separately owns
stable spatial asset IDs and projection of capture geometry plus block evidence into
dataset-facing records. Intake analysis, regrouping, extracted-metadata assembly, and spatial
reclassification import those direct owners.

`gps_metadata_summary.py` owns source-neutral file-level parsed state and one typed
sidecar/embedded set-evidence projection that reuses a source-record selection for report
summaries, ordered points, and altitude provenance. `embedded_gps.py` retains complete bounded
point-list serialization, while `unsorted_intake_sidecar_gps.py` retains format-specific
parsing and its separate 500-point sampling policy.

`single_block_source_grouping_policy.py` owns shared readiness/source/block eligibility, stable
group identity and lineage schema, merged spatial-assignment policy, and one typed projection
selector for the exact sorted or unsorted group path and `grouped_for` label.
`single_block_source_grouping.py` owns the distinct unsorted and sorted record projections and
selects that shared identity policy directly. The redundant former sorted grouping module and
projection-specific identity functions are absent rather than retained as forwarding surfaces.

`geojson_polygon_geometry` is the direct PostGIS GeoJSON decoder shared by live boundary
consumers and explicit archive exporters. It validates coordinate pairs once, preserves full
polygon ring groups for KMZ rendering, projects exterior rings for block lookup, recurses
through GeometryCollections, and rejects unsupported geometry types instead of silently
dropping a boundary.

Spatial evidence follows direct production owners within that sequence.
`spatial_boundary_source` and `postgis_reference` load typed current rows directly into
separate physical-vineyard-block and UgCS-mission-envelope namespaces. Names never establish
the category. `spatial_kml` retains the same explicit taxonomy only for KML/KMZ archive import
and parser tests. Direct files and KMZ member streams share one ElementTree parse and
malformed-document boundary. `spatial_footprint_points` selects safe contiguous GPS segments
using the repository unit-selected Haversine owner also consumed by sorter geometry.
`spatial_footprint_geometry` constructs and serializes their convex rings while preserving
typed field/route evidence for disconnected-segment retention. `spatial_boundary_geometry`
measures explicitly typed boundary coverage and field adjacency, and `spatial_boundary_fit`
composes category-separated schema-version-three results into the stable report and best-match
policy. Spatial-record assembly imports footprint geometry directly rather than routing it
through the fit-report owner.

The review-table workflow is the normal human gate. `operator_review_table_job` writes
Markdown, CSV, JSON, and an editable decisions CSV to the Dagster reports PVC. The decision
sheet accepts approval, rejection, block override, or split decisions.
`operator_review_actions_job` consumes those decisions and emits approval, rollback, copy, and
audit reports. It defaults to dry-run behavior and must remain guarded when running against
production media. `sorting_approval_candidates` owns candidate construction plus ordered
approved-status selection shared by manifest summaries, rollback planning, copy requests, and
local alignment. `review_action_copy_requests` owns the complete guarded copy lifecycle:
approved selection, marker prerequisites, source grouping, bounded concurrency, destination
verification, conditional source deletion, and stable report assembly.
`review_action_rollback_requests` owns guarded rollback report execution. `review_actions`
binds normalized decisions to amendment and metadata. It owns complete workflow artifacts,
stable amended names, and report persistence order. General-purpose S3 uses a copy-then-delete
move sequence. Bucket versioning makes the deletion recoverable but does not provide a separate
move operation.

Local embedded GPS extraction owns its requested ExifTool fields and CSV normalization in
`embedded_gps_local`. Its single-file and batch APIs retain subprocess injection. Shared text
GPS parsers, altitude samples, and coordinate sampling remain independent owners.

### Current and planned processing scope

| Capability                                                            | State                                         | Notes                                                                                                                                                       |
| --------------------------------------------------------------------- | --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Inventory, path parsing, grouping, classification, and review records | Current                                       | Implemented in `ingestion` and surfaced through Dagster reports/jobs.                                                                                       |
| Live spatial/catalog registration                                     | Current when deliberately selected            | Writes explicit PostGIS spatial tables and pgSTAC/STAC records.                                                                                             |
| Review-gated copy/tagging                                             | Current                                       | Requires an approved decision/manifest. Default workflows are non-destructive.                                                                              |
| Direct ODM, COG publication, and derived STAC registration            | Current for explicitly selected approved sets | Resource-heavy processing is not an automatic consequence of a scan.                                                                                        |
| Bounded NodeODM API task execution                                    | Current for explicitly submitted small sets   | Internal `nodeodm-service` accepts standard NodeODM tasks, one at a time. Direct ODM remains the route for large, multispectral, or resource-profiled work. |
| Direct S3 notification for ordinary intake                            | Planned                                       | The ready-marker sensor is an intentional bounded trigger, not this capability.                                                                             |
| Full automatic processing of every future source set                  | Planned                                       | Requires explicit policy, capacity, and approval decisions.                                                                                                 |
| 360 viewer, 3D/3DGS/NeRF delivery, and map sensor charts              | Planned                                       | These need serving and frontend work beyond current catalog/map functionality.                                                                              |

## Serving components

| Component          | Deployment and interface                                         | Responsibility                                                                                          | Administration notes                                                                                                                                                                                                                                                                     |
| ------------------ | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Map frontend       | `map-frontend`, public HTTPS Ingress                             | Vite-built React UI served by Nginx. Same-origin proxy for public and private paths.                    | Deploy only an immutable frontend image digest built by `build_frontend_image_in_k8s.sh`.                                                                                                                                                                                                |
| STAC API           | `map-stac-api`, ClusterIP                                        | stac-fastapi search over pgSTAC.                                                                        | The frontend issues cookie-free `POST /stac/search` requests.                                                                                                                                                                                                                            |
| TiTiler            | `map-titiler`, ClusterIP                                         | Raster tile and COG inspection service.                                                                 | Reads S3 credentials only in-cluster when needed. A browser receives tiles, never S3 credentials.                                                                                                                                                                                        |
| NodeODM            | `nodeodm-service`, ClusterIP                                     | Standard NodeODM API for bounded, explicitly submitted small image sets.                                | One 512-image task at a time. `/info` is the health endpoint. Uses `nodeodm-results-pvc` at `/var/www/data`, not the raw source-archive PVC.                                                                                                                                             |
| PostGIS/pgSTAC     | `map-postgis`, ClusterIP and PVC                                 | Spatial tables, pgSTAC schema, catalog records, and private API tables.                                 | Migrations run before dependent services accept traffic.                                                                                                                                                                                                                                 |
| Dagster            | Webserver, daemon, run pods, reports PVC                         | Asset graph, schedules, sensors, jobs, materializations, and reports.                                   | The daemon receives narrow scale RBAC. Run pods use a separate service account.                                                                                                                                                                                                          |
| Better Auth        | `map-better-auth`, ClusterIP                                     | Native account, verification/reset, and CILogon session broker.                                         | Owns the isolated `auth` schema and reads its secrets only at runtime.                                                                                                                                                                                                                   |
| Field-capture API  | `map-field-capture-api`, ClusterIP                               | Owner-scoped sessions, tracks, events, media presign/complete, playback, and visibility checks.         | Public access is limited to health and visibility-gated Scout reads.                                                                                                                                                                                                                     |
| Sensor ingestion   | `map-sensor-ingestion`, public path-only Ingress                 | Authenticates ChirpStack JSON events and persists raw events, uplinks, and bounded watchdog heartbeats. | Two node-separated replicas retain one endpoint during a node-network stall. Only the `/chirpstack-integration` machine API is public, while process-only `/livez`, database-backed `/readyz`, offloaded repository calls, and bounded PostgreSQL operations protect the HTTP processes. |
| Field media worker | `map-field-capture-media-worker`, normally scaled to zero        | Claims durable media jobs and updates processing status/transcripts.                                    | The watcher scales it only when work is queued or running.                                                                                                                                                                                                                               |
| Canary STT adapter | `map-field-capture-stt`, ClusterIP, GPU, normally scaled to zero | Converts audio/video and invokes `nvidia/canary-qwen-2.5b`.                                             | Starts only for audio/video work and returns to zero after idle time.                                                                                                                                                                                                                    |

### STAC reads during the West database outage

The October 2 recovery routes only `map-stac-api` to the East standby at
`map-postgis-east-rw.ihv-cenic.svc`. Its Pod runs on East compute. It retains the dedicated
`map-pgstac-readonly-credentials` identity. TLS uses `verify-full` and the public certificate
from `map-postgis-native-ca`. The container does not receive the CA private key.

`SERVER_SETTINGS` sets `pgstac.readonly=true` and `default_transaction_read_only=on`. PgSTAC
search must disable cache writes to run on a standby. The readiness probe queries
`/collections`, which requires database access. Liveness still checks the process landing page.

The canonical `map-postgis` Service still selects the West writer. East and Pacific remain
standbys. This recovery serves retained catalog data. It does not restore database writes or
prove that the unreachable writer stopped. Restore the West database and verify replica
catch-up before returning STAC reads and compute placement. See the
[incident record](../k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md).

### NodeODM boundary and operation

`map/k8s/nodeodm.yaml` owns the single-replica `nodeodm` Deployment and its existing
`nodeodm-service` Service in `ihv-cenic`. The deployment uses a `Recreate` strategy because its
task-data PVC is `ReadWriteOnce`. A replacement cannot attach the task store concurrently. It
requests and limits 4 CPU and 16 GiB, so the service cannot burst beyond its admitted
reservation. NodeODM enforces one queue slot, a 512-image maximum, four-way ODM concurrency, a
12-hour task runtime, one-day stale-upload cleanup, and one-week completed-task retention.

The retained `nodeodm-images-pvc` is a 50-GiB raw-source archive and is intentionally not
mounted into the API worker. A preloaded directory has no NodeODM task identity or lifecycle
and must not be mistaken for a submit-ready job. API clients submit a task through NodeODM.
NodeODM owns its uploads, task metadata, logs, and results under `/var/www/data` on the
separate 500-GiB `nodeodm-results-pvc`. The Service is ClusterIP-only and exposes no public
Ingress. Its health check is
`GET http://nodeodm-service.ihv-cenic.svc.cluster.local:3000/info`.

ScaleODM is a distinct deployment in the separate `scaleodm` namespace. Its S3-backed,
NodeODM-compatible request shape does not make it a client of this local NodeODM Service. The
map pipeline has no ScaleODM submission surface. Its direct-ODM transfer and processor Jobs
remain the current selected-set execution path, including their size-specific resource profiles
and recovery stages.

### Public request path

The public browser reaches `https://map-ihv-cenic.nrp-nautilus.io`. Nginx serves the static
frontend and proxies:

- `/stac/` to stac-fastapi.
- `/titiler/` to TiTiler.
- `/api/auth/` to Better Auth.
- `/field-capture-api/` to the FastAPI field-capture service.
- `/chirpstack-integration` and its watchdog-heartbeat child route directly to the
  token-authenticated sensor-ingestion service.

The public catalog, imagery, boundary, sensor, and public Scout requests omit browser
credentials. Nginx removes cookies before forwarding public-source requests, so an expired
Better Auth cookie cannot affect public map loading. The browser sends a short-lived Bearer
JWT, not its auth cookie, for protected field-capture requests.

The React application gets boundaries and sensors from static GeoJSON packaged in the frontend
image. The two exporters share FeatureCollection extent aggregation through
`map.scripts.frontend_geojson` and compact, newline-terminated persistence through
`common.json_helpers.write_json`. The application gets map-loadable imagery by searching STAC
for HTTP(S) GeoTIFF assets and asks TiTiler to render those explicit COG URLs. MapLibre owns
map presentation. It does not access PostGIS, S3, or InfluxDB directly.

The TiTiler reader adapter restores each selected band description from the source raster
before expression evaluation. This corrects the pinned reader's repeated last-band label. Pixel
values and numeric statistics remain unchanged. The same adapter preserves ODM float alpha
validity for previews, statistics, spatial reads, and point queries.

### Catalog and spatial stores

PostGIS holds the operational spatial source of truth. Important schemas and tables include:

- `gis.map_catalog_boundaries` for typed physical vineyard blocks and multi-block UgCS route
  boundaries. Block-only consumers filter to `vineyard_block`.
- `gis.map_catalog_sensors` for canonical field-GPS points and NAVD88 ASL altitude.
- `gis.map_catalog_gis_archives`, `gis.map_catalog_gis_features`, and
  `gis.map_catalog_gis_resources` for byte-exact historical archive retention and queryable
  placemark/resource projections.
- `gis.map_catalog_sensors` for physical deployment locations and Influx identity links.
- `gis.map_catalog_datasets`, capture paths, and footprints for registered spatial datasets.
- `gis.field_capture_sessions`, track points, events, media, and media jobs for private Scout
  records.
- `chirpstack.events` for source-preserving live and reconstructed integration events.
- `chirpstack.uplinks` for typed device/application/frame columns, decoded `object` JSON, exact
  nanosecond identity, radio metadata, and source provenance.
- `auth` for Better Auth data, isolated from catalog and Scout tables.

pgSTAC owns STAC collections and items. stac-fastapi is the catalog HTTP interface, not the
authoritative write API. The registrar writes PostGIS spatial records and pgSTAC metadata as
explicit steps so a failed processing or catalog action can be retried without silently
changing unrelated storage.

`stac_collections.py` owns the STAC version, initial collection payloads, and stable
dataset-to-collection IDs. `stac_items.py` separately owns dataset properties, geometry, links,
and browser-loadable asset serialization. Pipeline registration and local search import those
direct owners.

Catalog-agnostic ingestion code depends on the typed component boundary in
`catalog_backends.py`: `dataset_queries` owns validated load/list operations, `dataset_writes`
owns audited save/update and derived review records, `related_record_queries` owns
kind-selected asset and processed-product reads, `related_record_writes` owns their
kind-selected audited mutations, `stac` owns collection/item persistence, and `audit` owns
explicit lifecycle events. `related_record_contracts.py` is the shared asset/product selection
owner for local directories, live tables, identifier fields, and audit actions. `store.py` and
`live_catalog.py` are composition roots for the filesystem and PostGIS/pgSTAC implementations.
Neither exposes an aggregate save/load method surface. Local JSON persistence lives in
`local_catalog_dataset_queries.py`, `local_catalog_dataset_writes.py`,
`local_catalog_related_record_queries.py`, `local_catalog_related_record_writes.py`,
`local_catalog_stac.py`, and `catalog_audit.py`. Direct live dataset and related-record
query/write owners call `live_catalog_record_queries.py` for current JSON state and
`live_catalog_audit.py` for previous-state-aware audit rows. The live related-record writer
selects asset/product SQL and parameters through one kind-selected policy inside one shared
audited transaction. `live_catalog_spatial.py` directly owns kind-selected boundary/sensor
upserts through one typed spatial-record policy plus the separate boundary-taxonomy
reconciliation. `live_catalog_schema_plan.py` owns the immutable ordered PostGIS
object/migration and index statements, while `live_catalog_schema.py` owns only submitting that
plan through the transaction-bound cursor. Live-only spatial operations do not pretend the
report-local backend supports them.

InfluxDB remains the time-series authority. The current sensor loader joins location inventory
to Influx device identifiers/tags where available, but it does not make the frontend a direct
Influx client. A future map-facing sensor-query service must keep credentials and query policy
server-side.

`sensorHistory.ts` owns bounded browser reads from the approved anonymous sensor API. Its small
interface discovers measurement names and reads one fixed time window. It validates each page,
keeps source timestamp strings, limits response size and page count, and caches only successful
results. A non-null next offset marks partial history. Anonymous aliases do not resolve
physical map identities. Named identity links, aggregation, chart rendering and overlays remain
pending. The reader does not change current map requests or expose a new server route.

The public frontend restores and persists map preferences through `uiStateStorage.ts`, the sole
browser local-storage owner. `uiStateSchema.ts` owns current-version validation and safe
decoding, while `uiStateSnapshot.ts` owns feature-ID collection and snapshot assembly from
loaded datasets, boundaries, and sensors. `useMapAppState.ts` consumes the storage API without
depending on either pure policy owner directly.

`MapApp.tsx` composes the public MapLibre lifecycle through direct hooks. `useMapRuntime.ts`
owns instance creation and basemap replacement. `useMapCatalogLayerSync.ts` owns catalog raster
creation, tile refresh, date visibility, and draw order. `useMapReferenceLayerSync.ts` owns
boundary, UGCS-label, and scale-aware sensor overlays, and `useInitialMapFit.ts` owns only the
first loaded-data camera fit.

`vite.config.ts` owns MapLibre's build-time source-module resolution and the matching upstream
worker-module delivery for both the development server and production artifacts. Rolldown
groups the application-side MapLibre graph before minification, then the build rejects every
JavaScript chunk or worker asset above 500 kB. This keeps the default Vite warning boundary as
an executable deployment contract instead of hiding an indivisible dependency bundle behind a
higher threshold. The production transform also preserves MapLibre's upstream class-field
semantics and strict execution order across its circular source-module graph.

## Private Scout and transcription architecture

Better Auth stores a same-origin secure session after native email/password or configured
CILogon sign-in. The workspace exchanges that session for a short-lived JWT. The FastAPI
service validates the token against the broker's issuer, audience, and JWKS before every owner
route. Owner checks constrain session, event, media, playback, route, and visibility operations
to the JWT subject.

Within the frontend, `useFieldCaptureAccount` owns URL-derived account modes, native and
CILogon sign-in, registration, email-verification transitions, password recovery/reset, and
their account-scoped messages. `FieldCaptureAccountCard` owns only the unauthenticated account
and verification presentation. `useFieldCaptureSubmission` owns standalone/session record
scope, form state, validation, and event creation. It composes `useFieldCaptureLocation` for
Scout-track, browser, picker, and manual coordinate state and `useFieldCaptureUploads` for
attachment selection, signed upload, and per-file status. `FieldCaptureSubmissionForm` owns
only the corresponding controls and status presentation. `FieldCaptureWorkspace` owns the
session gate, guarded sign-out, capture-session creation, and composition of the authenticated
Scout tools. The workspace consumes both presentation components directly and refreshes its
session only after a successful native sign-in. `useScoutMode` owns continuous GPS capture and
track-point persistence, while `useScoutMediaRecording` owns browser MediaRecorder acquisition,
cleanup, event creation, and signed media upload. The stable Scout-mode hook composes that
direct media owner. `ScoutRecordBrowser` owns only record-filter/list/media presentation shared
by the private and public Scout surfaces, while `scoutRecordPresentation.ts` owns their source
inventory and playback view model. `ScoutPublicMapControls` owns public control/detail
rendering. `useScoutPublicRecords` owns credential-free filtering, cancellable requests,
selection freshness, route/playback loading, and composition of the direct MapLibre projection
hook. `ScoutRecordsPanel` owns private control/detail rendering. `useScoutPrivateRecords` owns
authenticated filtering, cancellable requests, selection, route/playback loading, and
owner-authorized visibility mutation. `fieldCaptureContracts.ts` owns inert browser/wire
records, `fieldCaptureTransport.ts` owns authenticated and credential-free JSON mechanics,
`fieldCaptureCaptureApi.ts` owns capture mutations, and `fieldCaptureScoutApi.ts` owns
private/public Scout requests. Frontend consumers import those direct owners. There is no mixed
API facade.

The API generates S3 keys under `IHV/SCOUT/` and issues short-lived PUT URLs. After the browser
uploads the declared bytes, the API uses `HeadObject` to confirm the expected size before it
queues processing. A media row moves from `awaiting_upload` to queued/processing and eventually
to processed or failed. The private job queue is durable in PostGIS. No browser request keeps a
worker or GPU allocated.

The Dagster daemon checks the queue every sensor tick. Photos need only the media worker. Audio
and video scale both the worker and internal STT Deployment. The STT adapter normalizes input
to 16 kHz mono WAV, splits it into 35-second segments, invokes Canary-Qwen, and returns an
OpenAI-compatible transcription payload to the worker. The adapter is ClusterIP-only and has no
public Ingress. Its current model is English ASR, so callers must not promise reliable results
for other languages. `stt_audio_preparation.py` owns MIME/size/duration admission plus ffprobe,
ffmpeg, and segment discovery. `stt_runtime.py` separately owns configuration, CUDA model
lifecycle, and inference, and `stt_server.py` composes both behind the internal HTTP contract.

An owner can independently mark one event public. Public list, route, and media-download paths
each repeat the visibility check. A private record is never exposed merely because a list
result or old playback URL was cached. Public Scout data is a visibility-filtered projection
from the private records, not a second store.

## Kubernetes permissions, secrets, and image policy

### Least privilege

Application Pods default to no Kubernetes API access. The Dagster run service account can
create and observe its Job/Pod resources. The separate Dagster daemon service account has an
additional role limited to `deployments/scale` on exactly `map-field-capture-media-worker` and
`map-field-capture-stt`. The webserver and launched run pods cannot use that scale permission.

The field-capture API, Better Auth, frontend, TiTiler, STT, and sensor-ingestion workloads are
ClusterIP services. Browser traffic stays behind the frontend ingress boundary. The sole direct
service path is the machine-to-machine `/chirpstack-integration` route hierarchy, which
validates its dedicated Bearer token. It is not a general API or browser-debugging ingress.

### Secrets and configuration

Do not commit secrets into manifests, docs, images, or Dagster run config. Runtime manifests
map the existing S3 and map-Postgres Secret keys into component-specific environment variables.
The important dedicated Secrets are:

| Secret                              | Consumer                             | Purpose                                                                         |
| ----------------------------------- | ------------------------------------ | ------------------------------------------------------------------------------- |
| `map-postgis-credentials`           | PostGIS clients                      | Database name, user, and password.                                              |
| `s3-credentials`                    | TiTiler, field capture, Dagster jobs | S3 endpoint and scoped runtime credentials.                                     |
| `map-better-auth-runtime`           | Better Auth                          | Broker URL, high-entropy secret, allowed domains, and public CILogon client ID. |
| `map-better-auth-email`             | Better Auth only                     | SMTP delivery configuration and credential.                                     |
| `cilogon-oauth`                     | Better Auth                          | Existing JupyterHub-owned CILogon client secret. Do not duplicate it.           |
| `map-field-capture-runtime`         | Field-capture API/worker             | JWT contract, private upload prefix, STT endpoint/model, and allowed origin.    |
| `map-sensor-ingestion-runtime`      | Sensor-ingestion API                 | Dedicated ChirpStack HTTP integration Bearer token.                             |
| `map-field-capture-stt-huggingface` | STT adapter, optional                | Model-hub token only if a future pull requires it.                              |

Every container runs non-root with a read-only root filesystem where its runtime supports it,
no privilege escalation, and dropped Linux capabilities. Preserve these settings when a
manifest is changed.

### Immutable builds and rollout

The build helpers create minimal contexts, use in-cluster Kaniko to produce an image tarball,
smoke-test packaged modules through the runtime-owned `/workspace` Python path without writing
bytecode into the staged source tree, push through the namespace registry secret with a Skopeo
sidecar, and resolve an immutable manifest digest. Keeping that smoke import side-effect-free
also prevents Kaniko's new-run snapshotter from emitting a final `/workspace` whiteout layer.
`deploy_map_stack.sh` rejects mutable image tags. Build and deploy the frontend, Better Auth,
field-capture API/worker, and STT service together so dormant workers already reference current
code when Dagster scales them from zero. After all rollouts retain their requested digests, the
deployer asks the live Better Auth broker for its CILogon authorization URL and verifies that
CILogon accepts the exact callback. This upstream check intentionally recognizes CILogon's
HTTP-200 invalid-redirect page as a deployment failure. The existing JupyterHub callback must
remain registered when the map callback is added.

Use the checked-in helpers rather than a local Docker build or a direct Kaniko registry push:

```bash
eval "$(FIELD_CAPTURE_COMPONENT=auth TAG=field-capture-auth bash \
  k8s/build_runtime_image_in_k8s.sh)"
eval "$(FIELD_CAPTURE_COMPONENT=api TAG=field-capture-api bash \
  k8s/build_runtime_image_in_k8s.sh)"
eval "$(FIELD_CAPTURE_COMPONENT=stt TAG=field-capture-stt bash \
  k8s/build_runtime_image_in_k8s.sh)"
eval "$(FIELD_CAPTURE_COMPONENT=sensor TAG=sensor-ingestion bash \
  k8s/build_runtime_image_in_k8s.sh)"
eval "$(TAG=map-frontend bash map/scripts/build_frontend_image_in_k8s.sh)"
MAP_BETTER_AUTH_IMAGE="$MAP_BETTER_AUTH_IMAGE" \
  MAP_FIELD_CAPTURE_IMAGE="$MAP_FIELD_CAPTURE_IMAGE" \
  MAP_FIELD_CAPTURE_STT_IMAGE="$MAP_FIELD_CAPTURE_STT_IMAGE" \
  MAP_FIELD_CAPTURE_WORKER_IMAGE="$MAP_FIELD_CAPTURE_IMAGE" \
  MAP_SENSOR_INGESTION_IMAGE="$MAP_SENSOR_INGESTION_IMAGE" \
  MAP_FRONTEND_IMAGE="$MAP_FRONTEND_IMAGE" \
  bash map/scripts/deploy_map_stack.sh
```

Build the I360 MediaSDK processor image separately when applying generated panorama stitch
Jobs:

```bash
eval "$(TAG=i360-mediasdk bash map/scripts/build_i360_media_sdk_image_in_k8s.sh)"
```

The `i360-stitch-jobs --apply` operator path creates source download, MediaSDK processing, and
publication Jobs serially. Each stage shares a batch-isolated CephFS workspace, but only the
middle stage reserves a GPU. `kubectl create` rejects an already-used batch instead of reusing
a completed Job. An optional `--transfer-node` host pin applies only to the two CephFS transfer
stages when a worker has a transient volume-mount failure. `--scratch-claim` may select one
existing alternate RWX claim for all three stages during a storage-volume recovery. It never
mixes transfer and GPU workspaces.

## Operator procedures

### Workstation runtime policy

Production map workloads, database scans, backfills, and health probes run in Kubernetes. Use
the public map and authenticated WebDAV endpoints for ordinary access.

QGIS is the narrow exception because the desktop client must open a PostgreSQL socket. Its
guide permits the workstation LaunchAgent `com.ihv.map-port-forwards` to maintain one loopback
PostGIS tunnel. QGIS uses the read-only database role. This exception does not extend to other
services or production processing.

### Local development stack

For a production-like local read path, start the local PostGIS/pgSTAC services, build the
frontend, then start the local STAC API, TiTiler, and Nginx frontend:

```bash
cd map
docker compose up -d postgis
docker compose run --rm pgstac-migrate
cd ..
npm run map:build
cd map
docker compose up -d stac-api titiler frontend
open http://127.0.0.1:4173
```

For frontend iteration, `npm run map:dev` runs Vite and proxies `/stac/` and `/titiler/` to the
loopback services. Validate a frontend change with `npm run map:typecheck` and
`npm run map:build` before creating a deployment image. The production build enforces the 500
kB JavaScript output limit and includes the same-origin MapLibre worker modules used by the
development server. The Compose stack uses a local data volume and intentionally has no restart
policy. Do not point it at production credentials or mistake its catalog for the live one.

After canonical PostGIS boundary or sensor records change, regenerate the GeoJSON copied into
the frontend image before rebuilding it:

```bash
./.venv/bin/python -m map.scripts.export_boundary_geojson
./.venv/bin/python -m map.scripts.export_sensor_geojson
```

### Routine operational checks

Use the smallest read-only check that establishes the relevant layer of the system:

| Question                          | Preferred evidence                                                                   |
| --------------------------------- | ------------------------------------------------------------------------------------ |
| Is the public map serving?        | `curl -fsS https://map-ihv-cenic.nrp-nautilus.io/healthz` and a browser load.        |
| Is catalog data queryable?        | A STAC search through the deployed frontend proxy.                                   |
| Does a COG render?                | TiTiler `cog/info` and a bounded tile request against the registered public COG.     |
| Did an intake make a decision?    | The named Dagster run plus its report/decision artifacts on the reports PVC.         |
| Is a production copy safe to run? | An explicit approved manifest, source ETags, and dry-run/report evidence.            |
| Is private media draining?        | Queue state in `gis.field_capture_media_jobs` and worker/STT Deployment scale state. |
| Are run pods healthy?             | The scheduled `map-dagster-run-pod-health` results and targeted pod logs.            |

The run-pod health CronJob replaces a still-active prior check at the next ten-minute tick.
Each pod receives its controller-assigned Job name through the Downward API. The checker
rejects a run more than four minutes old before Kubernetes access, then trusts a projected
service-account token for at most five minutes. The schedule cutoff intentionally precedes the
Job's five-minute active deadline. This two-part gate handles newly issued tokens whose
already-terminating pod binding has been revoked, so a delayed pod can neither block later
checks nor misreport its credentials as an RBAC regression. `check_dagster_run_pods.sh` owns
the preflight, service-account kubeconfig setup, bounded Kubernetes reads, and temporary JSON
payloads. It invokes the colocated `dagster_run_pod_freshness.py` owner for scheduled-run and
projected-token classification through one shared CLI dispatch lifecycle,
`dagster_run_pod_health.py` for pure pod/event evaluation, and `dagster_run_pod_health_cli.py`
for payload loading and deterministic process diagnostics. All four files are required in the
`map-dagster-health-scripts` ConfigMap.

Do not treat a healthy TiTiler, a successful STAC search, or a completed intake report as proof
that a browser-visible layer is useful. Verify the named map surface after a deployment, and
use the report/manifest for a data-processing claim.

### Failure and recovery boundaries

- A report or smoke run is not approval to move or delete source objects.
- A completed derivative Job is not public delivery until COG validation and STAC registration
  both succeed.
- A catalog-only registration intentionally does not make a dataset visible to public map
  search.
- A queue retry must retain ownership checks and the durable media status transition. Do not
  re-upload media from an arbitrary local path to bypass the API.
- Use the authenticated WebDAV service for report access. Do not create a separate
  unsynchronized review sheet or run a local report supervisor.
- If CILogon registration or SMTP delivery is not configured, native account flows should
  retain their verification/error state. Do not weaken email verification or redirect handling.

## Source ownership and change map

| Change area                                   | Primary owner                                                                                                                                                                                                                                                                                                                                                                                                              | Related contracts                                                                           |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| Public map composition and UI state           | `map/frontend/src/MapApp.tsx`, `hooks/useMapAppState.ts`, `uiStateStorage.ts`, `uiStateSchema.ts`, `uiStateSnapshot.ts`, `catalog/mapCatalogRecords.ts`                                                                                                                                                                                                                                                                    | [WEBAPP.md](WEBAPP.md) and current frontend tests.                                          |
| Catalog requests and MapLibre synchronization | `frontend/src/catalog/`, `frontend/src/hooks/useMapRuntime.ts`, `frontend/src/hooks/useMapCatalogLayerSync.ts`, `frontend/src/hooks/useMapReferenceLayerSync.ts`, `frontend/src/hooks/useInitialMapFit.ts`, `mapDatasetMetadata.ts`, `mapRasterRendering.ts`, `mapCatalogRaster.ts`                                                                                                                                        | Same-origin source paths and STAC/TiTiler contracts.                                        |
| Shared Scout record presentation              | `ScoutRecordBrowser.tsx`, `scoutRecordPresentation.ts`                                                                                                                                                                                                                                                                                                                                                                     | Filter, record-list, and attachment display contracts.                                      |
| Public Scout controls and layer               | `ScoutPublicMapControls.tsx`, `useScoutPublicRecords.ts`, `useScoutPublicMapLayer.ts`                                                                                                                                                                                                                                                                                                                                      | Public visibility-gated field-capture API.                                                  |
| Private workspace and capture client          | `useFieldCaptureAccount.ts`, `FieldCaptureAccountCard.tsx`, `FieldCaptureWorkspace.tsx`, `useFieldCaptureSubmission.ts`, `useFieldCaptureLocation.ts`, `useFieldCaptureUploads.ts`, `useScoutMode.ts`, `useScoutMediaRecording.ts`, `ScoutRecordsPanel.tsx`, `useScoutPrivateRecords.ts`, `fieldCaptureContracts.ts`, `fieldCaptureTransport.ts`, `fieldCaptureCaptureApi.ts`, `fieldCaptureScoutApi.ts`, `field_capture/` | Better Auth JWT and PostGIS/S3 media contract.                                              |
| Frontend styling                              | `map/frontend/src/styles.css` (import manifest) and `map/frontend/src/styles/` partials                                                                                                                                                                                                                                                                                                                                    | Cascade order is the import order. `tests/map_frontend_support.py` reads them as one sheet. |
| Ingestion and registration                    | `ingestion/`                                                                                                                                                                                                                                                                                                                                                                                                               | [SORTING.md](SORTING.md), [SCHEMA.md](SCHEMA.md), and Dagster definitions.                  |
| Kubernetes stack                              | `map/k8s/`                                                                                                                                                                                                                                                                                                                                                                                                                 | Secrets, ServiceAccounts, immutable image policy, and namespace resources.                  |
| Image/deployment helpers                      | `map/scripts/`                                                                                                                                                                                                                                                                                                                                                                                                             | In-cluster build and digest rollout contract.                                               |

Keep this guide synchronized whenever a public route, storage authority, Dagster trigger,
component owner, secret boundary, or operator command changes. Keep implementation detail in
its specific owner documentation when it does not change the cross-stack contract.

`dagster_stage_outputs.py` owns the detached report-path and summary projection shared by
production workflow results, production and standalone materializations, specialized sorted
report assets, parallel report merges, and file-backed report reconstruction without importing
Dagster. `dagster_stage_metadata.py` owns the common path, summary, and preview metadata shared
by production, standalone, sorted-parallel, and unsorted-parallel materializations. Parallel
merge owners retain their specialized metadata and full report outputs.
`dagster_artifact_io.py` owns local/S3 location normalization, stable local JSON persistence,
remote dispatch, and best-effort optional-cache behavior. `dagster_artifact_s3.py` owns S3 JSON
transfer, same-parent batch downloads, final report publication, endpoint selection, and
bounded AWS CLI retries. Review-action, mismatch-correction, and parallel report publishers
import that transport directly instead of routing publication through the generic IO owner.
File-backed ingestion report, approval, manifest, and summary consumers use repository-wide
`common.json_helpers.load_json_object`, so every local workflow rejects a non-object document
at the same boundary before applying report-specific policy. Its non-copying `mapping_or_empty`
adapter owns tolerant nested-object traversal for ingestion reports, all five Dagster previews,
sensor-event projection, reviewed split planning, capture grouping, and local-archive Compose
state. Those callers retain their report text, event identity, split-policy, and service-health
decisions. Review-action report and split-set mutation also reuse the owner's JSON-round-trip
object clone rather than retaining map-only cloning or mapping surfaces. The Dagster and sensor
images plus the generated failure-logging ConfigMap and local-archive bundle stage this direct
dependency. Repository-wide `storage.s3_cli` owns AWS executable/endpoint selection, captured
text and byte execution, object-shaped JSON validation, and paginated raw-object listing shared
by map, GIS, sorter, and storage workflows. Sorted sidecar loading retains maximum-size and
decode policy while reusing that byte runner. Sorted-mismatch corrections pass their bounded
CLI timeout options through the listing owner while retaining local mutation and verification
policy. Map scanner and intake owners retain source-specific placeholder filtering, while
`s3_media_objects.py` owns the normalized object and listing contracts shared by sorted and
unsorted ingestion.

The map-ingestion CLI keeps process composition separate from command-family details.
`cli_parser.py` preserves the stable global flags and command order while composing parser
builders from the direct dataset, catalog-report, reference, sorted-media, unsorted-intake,
intake-workflow, and derivative command owners. `cli_report_parser.py` owns parser creation
plus the required input-report path shared by eight prepared-report commands. Their direct
command owners retain all command-specific options and ordering. `cli_dataset_commands.py` owns
dataset lifecycle and catalog search, while `cli_catalog_report_commands.py` owns sorted
ingestion plus report-driven registration and publication. The reference owner keeps live-only
boundary, sensor, and complete GIS archive loaders separate from dataset catalog operations.
`cli_sorted_media_commands.py` owns S3 scan and metadata-report acquisition.
`cli_unsorted_intake_commands.py` owns unsorted report acquisition.
`cli_intake_workflow_commands.py` owns transformations of prepared intake reports. All seven
owners provide thin request adapters consumed by `cli_commands.py` in its established early,
live-source, catalog, and post-catalog phases. `cli_output.py` owns the shared full-payload
versus summary-only JSON result policy. The thin `cli.py` process owner delegates canonical
sorted pretty JSON stdout rendering to `common.json_helpers` while retaining parser dispatch
and exit policy. `media_inspection_options.py` owns the embedded-GPS, cache, and extractor
fields shared by the sorted and unsorted report contracts, along with their common CLI
registration and Dagster/namespace translation.

Direct-ODM and I360 one-container transfer stages share a 12-hour Job assembly through
`kubernetes_rclone_container.py`. Their source-download stages also share its workspace reset,
common derivative exclusions, filtered S3 copy, and nonempty-result guard while retaining
pipeline-specific include patterns, required source type, names, labels, resources, paths,
PVCs, validation, and scheduling. The multi-container full-resolution COG stage continues to
compose the generic manifest owner directly.

Shared Kubernetes batch mechanics have direct owners: `kubernetes_job_identity.py` owns bounded
names, slugs, and stage labels. `kubernetes_job_manifest.py` owns the generic `batch/v1`
envelope, resource requirements, and volume-mount fragments. `kubernetes_rclone_container.py`
owns the rclone image, secret, generated configuration volume/mount, S3 bootstrap contract,
filtered source-download lifecycle, and default low-resource profile shared by I360 publish,
direct-ODM workspace upload, and full-resolution COG publication containers. Download owners
retain their source-type filters and larger stage-specific reservations.
`direct_odm_batch_job_support.py` owns the direct-ODM namespace, scratch-PVC contract, and
processor/retry names. `direct_odm_batch_process_job.py` owns the high-resource ODM processor
manifest, while `direct_odm_batch_transfer_jobs.py` owns one stage-parameterized name and Job
surface for low-resource source download and workspace publication.
`direct_odm_batch_context.py` owns the shared read-only context fields. Retry and registration
retain narrow views; ordinary and publication states use their combined execution view.
`direct_odm_batch_transitions.py` owns the typed transition view plus queued, source-download,
and ODM processor advancement. `direct_odm_batch_publication.py` consumes that structural
contract and owns the later workspace-upload and COG state registry plus observation policy.
`direct_odm_batch_kubernetes.py` owns create/delete/observe transport, typed persisted-stage
Job identity resolution, canonical namespace fallback, and identity persistence shared by
ordinary transitions, publication, and retries. Retry replacement probes retain direct
observation of the rendered replacement identity before it becomes durable.
`direct_odm_batch_publication_retries.py` owns bounded automatic publication retry policy,
deletion, and replacement decisions, while `direct_odm_batch_registration.py` owns public COG
evidence persistence and catalog registration. `sorted_odm_publication.py` owns the shared HTTP
reachability, range-read, TiTiler metadata, and GDAL spatial-evidence policy used by that state
machine and selected-set registration. `direct_odm_batch_process_scripts.py` owns the ordinary
full-workspace processor invocation and dispatches explicitly selected recovery strategies.
`direct_odm_gdal_preflight.py` owns the GDAL capability check shared by every processor path.
`direct_odm_orthophoto_recovery.py` validates measured settings and selects the approved
strategy. `direct_odm_orthophoto_sequential.py` renders one aligned band at a time.
`direct_odm_orthophoto_tiled.py` owns OBJ mesh partitioning plus tiled band rendering.
`fullres_cog_jobs.py` owns the later orthophoto download, GDAL conversion, and verified COG
upload. I360 source download and verified publication share one stage-parameterized name and
Job owner in `i360_stitch_transfer_jobs.py` while retaining their distinct containers and
labels. The GPU-scheduled Media SDK stage belongs to `i360_stitch_process_job.py`.
`i360_stitch_job_support.py` owns only their shared derivative validation, workspace, PVC, and
naming contracts. `i360_stitch_runner.py` owns complete manifest construction and serial
execution with private selection, summaries, and validated Job records. It invokes source
transfer, processing, and publication in order after admission. `derivative_planning.py` owns
complete derivative reports with private source facts, product rules, and I360 processing
contracts. `i360_media_sdk_adapter.py` owns complete CLI admission, environment defaults,
source probing, private sizing and model policy, command construction, and execution. Its
stitch vocabulary drives both parser choices and SDK names.
`i360_metadata_attachment_contracts.py` owns typed source/stabilization inputs, schema markers,
source validation, and telemetry summaries. `i360_metadata_attachment_encoder.py` owns
deterministic gzip+base64 payload construction, while `i360_metadata_attachment_decoder.py`
owns attachment integrity checks and exact XMP readback parity. `i360_metadata_attachment.py`
retains command orchestration while using the repository file-digest and JSON document owners.
The generated processor imports the decoder directly, and the MediaSDK image packages every
direct dependency, including `common.file_hashes` and `common.json_helpers`. The generated
processor script emits only options consumed by this active contract. Derivative reports retain
set eligibility, source identity, report metadata, events, and summaries. `common.text_values`
owns surrounding and internal whitespace collapse shared by GIS, dashboard, and map
sensor/reference adapters. Present optional conversion, optional stripped text, strict nonempty
provider strings, and first-seen stripped-text deduplication shared by catalog, S3 inventory,
spatial, metadata, review/publish, and upload-watcher adapters. Lowercase ASCII alphanumeric
keys shared by GPS headers, altitude tags/labels, and capture-source alias matching, and
false-like report text, lowercase ASCII identifier slugs, and Markdown report-cell escaping
shared by map dataset identity, lineage, split-planning, and mismatch artifacts. Map and sorter
callers retain placeholder, field-selection, format-parsing, source-classification, fallback,
stable-ID length, and report policy. `common.summary_values` owns string coercion, counting,
and lexical key order shared by map report summaries and dashboard evidence. The Dagster image
stages that direct dependency. `common.numeric_values` owns finite-float, exact-integer,
invalid-as-default, loose non-negative, zero-clamping positive, and guarded one-decimal
percentage normalization shared by bounded sensor-history reconstruction, dashboard source
adapters, altitude and I360 count projections, sorter persisted assignment versions, direct-ODM
inventory facts, split planning, mismatch artifacts, and spatial analysis. Those consumers
retain raw conversion diagnostics, resource tiers, report decisions, refresh policy, and
unavailable-total rendering. The Dagster, sensor-ingestion, and sorter images stage the direct
owner.

`path_helpers.py` owns relative-parent normalization shared by sorted reports, scanners, and
unsorted grouping. `filename_metadata.py` owns capture-token parsing, date/timestamp rendering,
and stable report-file ordering for scanners, review tables, and split-candidate planning.
`report_sets.py` owns normalized report source, set, path, and explicit-or-derived filename
accessors. Combination and duplicate-lineage reconciliation share that filename projection. It
also owns the capture source resolved across extracted, path, and sorting-candidate projections
and the set reference that names cross-set candidate members, so route continuation, set
relation, and quality-flag detection read one identity rule. `metadata_report_files.py` owns
common scanned-file records and one parent/stem/extension lookup primitive shared by the
explicit media-to-sidecar and sidecar-to-media relationships.
`sorted_split_media_assignment.py` owns typed media/sidecar inventory, capture-point grouping,
section-path resolution, and assignment-gap evidence. `sorted_split_candidate_plan.py` owns
route and combination safety gates, status selection, lineage markers, and the stable review
plan. `sorted_metadata_report_merge.py` owns partial file/set deduplication and the ordered
cross-set spatial, combination, grouping, sibling-split, and duplicate-lineage reconciliation
pipeline. It owns the final source envelope and private aggregate file/set summaries. Separate
lazy views retain files and set records from one-shot partial iterables.
