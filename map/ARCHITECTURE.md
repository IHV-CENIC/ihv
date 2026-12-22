# IHV-CENIC Map Architecture

**Service access:** [Map webapp](https://map-ihv-cenic.nrp-nautilus.io/) ·
[STAC catalog](https://map-ihv-cenic.nrp-nautilus.io/stac/) · [PostGIS and QGIS setup](QGIS.md)
· [InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/).

## Scope and current-state rule

This is the implementation and operations guide for the map stack. It describes the components
that currently own catalog data, serving, authentication, and application behavior. It also
identifies planned components without presenting them as deployed. The user-facing behavior is
documented in [WEBAPP.md](WEBAPP.md). Data contracts are documented in [SCHEMA.md](SCHEMA.md),
and the current sorting decision process is documented in [SORTING.md](SORTING.md). Processing
and orchestration belong to [the ingestion architecture](../ingestion/ARCHITECTURE.md).

The stack is intentionally split by responsibility:

- S3 stores immutable or durable media and reports.
- PostGIS stores spatial records and private field-capture records.
- pgSTAC stores STAC collections and items.
- Ingestion supplies reviewed, verified products and catalog registrations through its own
  Dagster workflows.
- stac-fastapi and TiTiler publish catalog and raster views.
- The React/MapLibre frontend is the public map and the same-origin gateway to private
  services.
- Better Auth, the field-capture API, and the internal STT adapter support private Scout work.

All production map resources live in the `ihv-cenic` Kubernetes namespace. The checked-in local
Compose stack is for development and inspection. It is not a substitute for the deployed
services or a production-control plane.

## System context

```text
Ingestion: inventory -> review -> approved processing -> verified S3 products
                                      |                        |
                                      +-- registration --------+
                                                |
                                                v
                                 PostGIS spatial records and pgSTAC
                                                |
Public browser -> Map frontend / Nginx -> STAC API and TiTiler
                         |
                         +-> MapLibre imagery, boundaries, sensors, and public Scout
```

[Ingestion architecture](../ingestion/ARCHITECTURE.md) owns the producer workflow and its
Dagster services. The catalog handoff supplies verified product identity and spatial evidence.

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

Sensor delivery uses a separate machine boundary behind the frontend ingress.
`/chirpstack-integration` and its watchdog route validate a dedicated Bearer token. The
receiver persists telemetry independently of browser traffic. Delivery, replay, historical
identity, and receiver ownership belong to
[the sensor architecture](../sensors/ARCHITECTURE.md#postgresql-receiver). Map retains ingress
routing and its spatial sensor-location inventory.

`map/field_capture/` has three layer folders. `api/` holds the FastAPI application and its
route owners, `persistence/` holds the schema, the aggregate repository, and the record owners,
and `stt/` holds the internal speech-to-text adapter. The entry points, settings,
authentication, request contracts, S3 storage, and the media service stay at the top. The
aggregate repository owns only connection recovery and schema composition.
`map.field_capture.api.app` owns configuration, authentication, middleware, and lifecycle
assembly, then composes four versioned HTTP owners. `map.field_capture.api.capture_routes`
adapts authenticated session, track-point, event, and visibility writes.
`map.field_capture.api.scout_routes` owns public and owner-scoped Scout reads.
`map.field_capture.api.public_media_routes` owns visibility-gated public playback.
`map.field_capture.api.authenticated_media_routes` owns authenticated upload, completion, and
playback workflows. `map.field_capture.api.http_boundary` owns the shared identity-dependency
type and non-enumerating 404 contract. The two media playback owners additionally reuse its
identical 404/409 mapping and download-response projection without merging their authenticated
and public endpoints. The capture and Scout route handlers call the connection-bound
`capture_records`, `scout_event_queries`, `scout_event_visibility`, and `scout_routes` owners
directly, so request-model adaptation stays at the matching HTTP boundary and display-safe
Scout projection stays in its focused owner instead of passing through an aggregate route or
service facade. `scout_event_queries` owns the distinct owner-scoped and public read
predicates, `scout_event_projection` owns display-safe records and database-value
normalization, while `scout_event_visibility` owns only the verified-owner update and
`scout_routes` independently rechecks session ownership or public-event visibility before
reading a bounded route window. `media_service` owns only workflows that cross PostGIS, S3
presigning, and the durable queue. It uses `media_records` for upload identity, parent
authorization, explicit private-owner and public-event playback queries, plus their shared
execution/row projection. The service then reuses one completed-upload validation and signing
path while `media_jobs` retains atomic queue transitions. `media_job_projection` owns the
immutable claimed-job record and database-row conversion consumed directly by the queue
repository and worker. `map.field_capture.persistence.ownership` owns the single typed
record-kind ownership predicate used by those direct persistence owners. Session and event
authorization select their trusted table and identifier column without separate query flows.
The shared `common.postgres.json_adapter` owner supplies the required psycopg JSON adapter
directly to Field Capture and live-catalog writers. `common.postgres.runtime` owns UUID-enabled
connection construction, locked closed-connection replacement, process-owned closure, the
canonical host, port, database, user, and password settings record, prefixed environment
decoding, and the environment-settings-to-repository bootstrap and initialize-and-always-close
lifecycle shared by Field Capture and sensor ingestion. Each service retains its exact
environment prefix and configuration exception, while sensor ingestion retains its runtime
identity and timeout policy. Transaction retry policy, repositories, schemas, and direct module
entrypoints remain service-specific.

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
[the rollout record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-startup-isolation.md).
The webserver and daemon use local scratch space, PostgreSQL state, and S3 compute logs in the
new configuration. Worker PVCs and historical logs remain on Central until their separate
migration is verified.

## Ingestion and publication pipeline

[Ingestion architecture](../ingestion/ARCHITECTURE.md) owns discovery, metadata, spatial
assignment, review approval, Dagster triggers, processing Jobs, retries, and product
verification. Map owns spatial/catalog schemas, public search, raster serving, and application
visibility.

| Handoff                 | Producer obligation                                                                        | Map responsibility                                                 |
| ----------------------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
| Spatial reference reads | Use current typed vineyard-block and mission-envelope records.                             | Maintain canonical geometry, taxonomy, and read contracts.         |
| Product registration    | Supply verified source lineage, product identity, spatial evidence, and public asset URLs. | Persist spatial/STAC records and expose catalog queries.           |
| Publish decision        | Explicitly select catalog-only or public publication after the required checks.            | Apply visibility rules to public search and map layers.            |
| Scout worker demand     | Observe the durable queue and use the daemon's narrow scale permission.                    | Own authorization, durable queue/API state, and result visibility. |

A catalog-only record is intentionally absent from public imagery search. A completed processor
is not proof of a usable map layer. See
[the ingestion failure boundaries](../ingestion/ARCHITECTURE.md#execution-recovery-and-failure-boundaries)
and [Map verification procedures](README.md#routine-operational-checks).

## Serving components

| Component          | Deployment and interface                                         | Responsibility                                                                                          | Administration notes                                                                                                                                                                                                                                                                     |
| ------------------ | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Map frontend       | `map-frontend`, public HTTPS Ingress                             | Vite-built React UI served by Nginx. Same-origin proxy for public and private paths.                    | Deploy only an immutable frontend image digest built by `build_frontend_image_in_k8s.sh`.                                                                                                                                                                                                |
| STAC API           | `map-stac-api`, ClusterIP                                        | stac-fastapi search over pgSTAC.                                                                        | The frontend issues cookie-free `POST /stac/search` requests.                                                                                                                                                                                                                            |
| TiTiler            | `map-titiler`, ClusterIP                                         | Raster tile and COG inspection service.                                                                 | Reads S3 credentials only in-cluster when needed. A browser receives tiles, never S3 credentials.                                                                                                                                                                                        |
| PostGIS/pgSTAC     | `map-postgis`, ClusterIP to the CNPG writer                      | Spatial tables, pgSTAC schema, catalog records, and private API tables.                                 | Migrations run before dependent services accept traffic.                                                                                                                                                                                                                                 |
| Better Auth        | `map-better-auth`, ClusterIP                                     | Native account, verification/reset, and CILogon session broker.                                         | Owns the isolated `auth` schema and reads its secrets only at runtime.                                                                                                                                                                                                                   |
| Field-capture API  | `map-field-capture-api`, ClusterIP                               | Owner-scoped sessions, tracks, events, media presign/complete, playback, and visibility checks.         | Public access is limited to health and visibility-gated Scout reads.                                                                                                                                                                                                                     |
| Sensor ingestion   | `map-sensor-ingestion`, public path-only Ingress                 | Authenticates ChirpStack JSON events and persists raw events, uplinks, and bounded watchdog heartbeats. | Two node-separated replicas retain one endpoint during a node-network stall. Only the `/chirpstack-integration` machine API is public, while process-only `/livez`, database-backed `/readyz`, offloaded repository calls, and bounded PostgreSQL operations protect the HTTP processes. |
| Field media worker | `map-field-capture-media-worker`, normally scaled to zero        | Claims durable media jobs and updates processing status/transcripts.                                    | The watcher scales it only when work is queued or running.                                                                                                                                                                                                                               |
| Canary STT adapter | `map-field-capture-stt`, ClusterIP, GPU, normally scaled to zero | Converts audio/video and invokes `nvidia/canary-qwen-2.5b`.                                             | Starts only for audio/video work and returns to zero after idle time.                                                                                                                                                                                                                    |

### STAC read routing

`map-stac-api` runs on West compute and reads from the West standby through
`map-postgis-west-recovery-20261002-ro.ihv-cenic.svc`. The `-ro` Service selects ready
standbys. The API uses `map-pgstac-readonly-credentials` and verifies the database hostname
against the public CA certificate in `map-postgis-native-ca`.

`SERVER_SETTINGS` sets `pgstac.readonly=true` and `default_transaction_read_only=on`. PgSTAC
search must disable cache writes to run on a standby. The readiness probe queries
`/collections`, which requires database access. Liveness still checks the process landing page.

The canonical `map-postgis` Service selects the West writer. East and Pacific remain standbys.
During the October 2 outage, STAC temporarily used the East standby. See the
[incident record](../k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md).

### NodeODM boundary and operation

NodeODM is an ingestion processing dependency, not a catalog or browser-serving component. Its
[service and task-store boundary](../ingestion/ARCHITECTURE.md#bounded-nodeodm-service) is
documented with ingestion. Its manifest retains the existing `map/k8s/` location.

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
`common.io.json_helpers.write_json`. The application gets map-loadable imagery by searching
STAC for HTTP(S) GeoTIFF assets and asks TiTiler to render those explicit COG URLs. MapLibre
owns map presentation. It does not access PostGIS, S3, or InfluxDB directly.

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

The catalog code in `ingestion/catalog/` has three folders: `live/` for PostGIS and pgSTAC,
`local/` for the filesystem catalog, and `stac/` for the shared STAC model.
`stac/collection_definitions.py` owns the STAC version, initial collection payloads, and stable
dataset-to-collection IDs. `stac/items.py` separately owns dataset properties, geometry, links,
and browser-loadable asset serialization. Pipeline registration and local search import those
direct owners.

Catalog-agnostic ingestion code depends on the typed component boundary in
`catalog_backends.py`: `dataset_queries` owns validated load/list operations, `dataset_writes`
owns audited save/update and derived review records, `related_record_queries` owns
kind-selected asset and processed-product reads, `related_record_writes` owns their
kind-selected audited mutations, `stac` owns collection/item persistence, and `audit` owns
explicit lifecycle events. `related_record_contracts.py` is the shared asset/product selection
owner for local directories, live tables, identifier fields, and audit actions.
`local/store.py` and `live/catalog.py` are composition roots for the filesystem and
PostGIS/pgSTAC implementations. Neither exposes an aggregate save/load method surface. Local
JSON persistence lives in the other `local/` modules: `dataset_queries.py`,
`dataset_writes.py`, `related_record_queries.py`, `related_record_writes.py`, `stac.py`, and
`audit.py`. Both audit owners take the change-source label from `change_source.py`. Direct live
write owners call `live/record_queries.py` for the record that a write replaces and
`live/audit.py` for previous-state-aware audit rows. The live related-record query owns its own
read SQL. The live related-record writer selects asset/product SQL and parameters through one
kind-selected policy inside one shared audited transaction. `live/spatial.py` directly owns
kind-selected boundary/sensor upserts through one typed spatial-record policy plus the separate
boundary-taxonomy reconciliation. `live/schema.py` owns the immutable ordered PostGIS
object/migration and index statements. It also submits that plan through the transaction-bound
cursor. Live-only spatial operations do not pretend the report-local backend supports them.

InfluxDB remains the time-series authority. The current sensor loader joins location inventory
to Influx device identifiers/tags where available, but it does not make the frontend a direct
Influx client. A future map-facing sensor-query service must keep credentials and query policy
server-side.

`sensorHistory.ts` owns bounded browser reads from the approved anonymous sensor API. Its small
interface discovers measurement names and reads one fixed time window. It validates each page,
keeps source timestamp strings, limits response size and page count, and caches only successful
results. A non-null next offset marks partial history. Anonymous aliases do not resolve
physical map identities. `/anonymous/v1/sensors` gives the inventory device of each alias, and
named identity links remain pending. The reader does not expose a new server route.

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
groups the application-side MapLibre graph, the sensor charts, and React before minification,
then the build rejects every JavaScript chunk or worker asset above 500 kB. This keeps the
default Vite warning boundary as an executable deployment contract instead of hiding an
indivisible dependency bundle behind a higher threshold. The production transform also
preserves MapLibre's upstream class-field semantics and strict execution order across its
circular source-module graph.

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

Background media execution and the internal transcription adapter are documented in
[ingestion architecture](../ingestion/ARCHITECTURE.md#scout-media-processing). Map owns private
record authorization, durable queue/API state, and result visibility.

An owner can independently mark one event public. Public list, route, and media-download paths
each repeat the visibility check. A private record is never exposed merely because a list
result or old playback URL was cached. Public Scout data is a visibility-filtered projection
from the private records, not a second store.

## Application delivery scope

The frontend includes a standalone sensor-history panel using the bounded anonymous sensor API
and ECharts. `frontend/src/MapApp.tsx` mounts `components/SensorHistoryDialog.tsx`, which
renders `components/SensorHistoryChart.tsx`. `sensorHistory.ts` owns bounded transport and its
success cache. `sensorHistoryAggregation.ts` owns pure buckets and precision rules. Both use
`sensorHistoryContract.ts` for public reading validation and limits. Chart callers import the
aggregation owner directly. `sensorOverlay.ts` projects one reading statistic onto the sensor
markers and blocks. `sensorView.ts` holds the rules that the chart and the map share: settings,
charted device rings, and map colors in the chart table. Named sensor-point links remain
separate work in [the sensor-chart task](TODO.md#sensor-charts-and-map-overlays).

A dedicated 360 viewer and 3D/3DGS/NeRF delivery remain planned application capabilities. They
require serving and frontend work beyond catalog registration. Dataset processing alone cannot
qualify those application surfaces. See [the product backlog](TODO.md).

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

The build helpers create minimal contexts, use in-cluster Kaniko to build and push the image,
smoke-test packaged modules through the runtime-owned `/workspace` Python path without writing
bytecode into the staged source tree, push through the namespace registry secret, and resolve
an immutable manifest digest. Keeping that smoke import side-effect-free also prevents Kaniko's
new-run snapshotter from emitting a final `/workspace` whiteout layer. `deploy_map_stack.sh`
rejects mutable image tags. Build and deploy the frontend, Better Auth, field-capture
API/worker, and STT service together so dormant workers already reference current code when
Dagster scales them from zero. After all rollouts retain their requested digests, the deployer
asks the live Better Auth broker for its CILogon authorization URL and verifies that CILogon
accepts the exact callback. This upstream check intentionally recognizes CILogon's HTTP-200
invalid-redirect page as a deployment failure. The existing JupyterHub callback must remain
registered when the map callback is added.

Image-build, rollout, and local-development commands live in
[the Map operational guide](README.md#architecture-operations). I360 processing commands live
with [ingestion](../ingestion/README.md#i360-operator-stages).

## Operator procedures

Use [the Map operational guide](README.md#architecture-operations) for builds, local
development, read-only checks, and failure handling. QGIS retains its narrow read-only desktop
tunnel exception in [QGIS.md](QGIS.md). Production processing and database checks remain in
Kubernetes.

## Source ownership and change map

| Change area                                   | Primary owner                                                                                                                                                                                                                                                                                                                                                                                                              | Related contracts                                                                                   |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Public map composition and UI state           | `map/frontend/src/MapApp.tsx`, `hooks/useMapAppState.ts`, `uiStateStorage.ts`, `uiStateSchema.ts`, `uiStateSnapshot.ts`, `catalog/mapCatalogRecords.ts`                                                                                                                                                                                                                                                                    | [WEBAPP.md](WEBAPP.md) and current frontend tests.                                                  |
| Catalog requests and MapLibre synchronization | `frontend/src/catalog/`, `frontend/src/hooks/useMapRuntime.ts`, `frontend/src/hooks/useMapCatalogLayerSync.ts`, `frontend/src/hooks/useMapReferenceLayerSync.ts`, `frontend/src/hooks/useInitialMapFit.ts`, `mapDatasetMetadata.ts`, `mapRasterRendering.ts`, `mapCatalogRaster.ts`                                                                                                                                        | Same-origin source paths and STAC/TiTiler contracts.                                                |
| Shared Scout record presentation              | `ScoutRecordBrowser.tsx`, `scoutRecordPresentation.ts`                                                                                                                                                                                                                                                                                                                                                                     | Filter, record-list, and attachment display contracts.                                              |
| Public Scout controls and layer               | `ScoutPublicMapControls.tsx`, `useScoutPublicRecords.ts`, `useScoutPublicMapLayer.ts`                                                                                                                                                                                                                                                                                                                                      | Public visibility-gated field-capture API.                                                          |
| Private workspace and capture client          | `useFieldCaptureAccount.ts`, `FieldCaptureAccountCard.tsx`, `FieldCaptureWorkspace.tsx`, `useFieldCaptureSubmission.ts`, `useFieldCaptureLocation.ts`, `useFieldCaptureUploads.ts`, `useScoutMode.ts`, `useScoutMediaRecording.ts`, `ScoutRecordsPanel.tsx`, `useScoutPrivateRecords.ts`, `fieldCaptureContracts.ts`, `fieldCaptureTransport.ts`, `fieldCaptureCaptureApi.ts`, `fieldCaptureScoutApi.ts`, `field_capture/` | Better Auth JWT and PostGIS/S3 media contract.                                                      |
| Frontend styling                              | `map/frontend/src/styles.css` (import manifest) and `map/frontend/src/styles/` partials                                                                                                                                                                                                                                                                                                                                    | Cascade order is the import order. `tests/support/map_frontend_support.py` reads them as one sheet. |
| Ingestion and registration                    | `ingestion/`                                                                                                                                                                                                                                                                                                                                                                                                               | [SORTING.md](SORTING.md), [SCHEMA.md](SCHEMA.md), and Dagster definitions.                          |
| Kubernetes stack                              | `map/k8s/`                                                                                                                                                                                                                                                                                                                                                                                                                 | Secrets, ServiceAccounts, immutable image policy, and namespace resources.                          |
| Image/deployment helpers                      | `map/scripts/`                                                                                                                                                                                                                                                                                                                                                                                                             | In-cluster build and digest rollout contract.                                                       |

Keep this guide synchronized whenever a public route, storage authority, catalog handoff,
component owner, secret boundary, or operator command changes. Keep implementation detail in
its specific owner documentation when it does not change the cross-stack contract.

Processing and orchestration owners are documented in
[ingestion implementation contracts](../ingestion/README.md#implementation-contracts). Shared
primitives retain their contracts in [common/](../common/README.md).
