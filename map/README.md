# map/

**[Open the map webapp](https://map-ihv-cenic.nrp-nautilus.io/)** ·
[Field workspace](https://map-ihv-cenic.nrp-nautilus.io/field-capture) (sign-in required).

Planning documents for the map-first vineyard operations application.

This area describes the intended product surface, available data sources, initial schema, and
implementation backlog for a vineyard map. The map combines block geometry, field imagery,
sensor readings, notes, and time-aware exploration.

The active regional copies are `map-postgis-east-recovery-20261116` and
`map-postgis-pacific-recovery-20261116`. Their
[managed aliases](k8s/postgis-regional-recovery-20261116.yaml) retain the existing regional
service names and TLS identities. The West writer remains on timeline 10. On December 18 we
archived the six claims of the October 12 copies and of the old West replica `map-postgis-west`
to West S3. We then deleted those Clusters. See the
[retirement record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18).
We also archived the native `map-postgis-data` claim and the original East and Pacific claims
to West S3. We deleted all 5 claims after their archives passed both checks. See the
[claim record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/pin-owners-1216/README.md#retained-claims-without-a-database-december-18).
Never route clients to a retained claim or reuse one without a separate recovery task.
Protected logical exports and native restores preserve both histories. The guarded history
repair restores missing terminal Dagster records and raw sensor rows while preserving newer
writer records. See the
[recovery record](../tmp/tasks/k8s/map-replication-recovery-2026-11-16/README.md).

The [retained-address Services](k8s/postgis-regional-retained-addresses-20261116.yaml) preserve
the six original regional IPs. Keep them until direct-address clients are separately retired.
The alias objects received new UIDs during transfer. The recovery record documents the failed
identity check and the verified address, endpoint and TLS compatibility.

## Quick Access

- [STAC catalog](https://map-ihv-cenic.nrp-nautilus.io/stac/)
- [PostGIS and QGIS access](QGIS.md)
- [InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/)
- [Dagster reports](https://ihv-dagster-webdav.nrp-nautilus.io/) (project credentials required)

Public raster requests remain anonymous. TiTiler accepts only the bucket's explicit public
prefixes, `IHV/` and `IHV_UPLOAD/_unsorted/`. It has no S3 credentials or Kubernetes token. It
rejects private prefixes, local paths, unrelated hosts, and alternate resource readers. Only
GeoTIFF inputs are accepted, preventing other formats from opening indirect resources. Use
`map/scripts/deploy_titiler.sh` to deploy the source guard and reader together.

Use the [deployed map](https://map-ihv-cenic.nrp-nautilus.io/). Production database audits,
backfills, and reconciliations run as bounded Kubernetes Jobs.

Cluster `map-postgis-west` was the original West writer until the October 2 recovery. We
archived its claims to S3 and deleted it on December 18. Later that day we deleted its client
quarantine NetworkPolicy, which then selected no Pod. See the
[retirement record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18)
and the
[recovery record](../k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md).

For the one intrinsic desktop exception, see [QGIS.md](QGIS.md). The workstation LaunchAgent
maintains one loopback PostGIS tunnel for the read-only QGIS connection. Dagster reports remain
available from the authenticated WebDAV endpoint rather than through a workstation supervisor.

The reports mount expects
[Dagster WebDAV manifest](../ingestion/deploy/dagster/k8s/dagster-pvc-webdav.yaml) to expose
the Dagster PVC at `https://ihv-dagster-webdav.nrp-nautilus.io`. It also expects a local rclone
remote named `map-dagster-pvc` to point at that endpoint. The editable review sheet is
`~/mnt/map-dagster-reports/unsorted-media-review-table-decisions.csv`.

## Sensor history reader

`frontend/src/sensorHistory.ts` provides the query contract for public sensor history. It uses
the existing anonymous readings API without credentials. The reader accepts an explicit
measurement and time window of at most 31 days. It reads up to four serialized 5,000-row pages
with a 60-second request deadline and a 2 MiB response bound per page. A non-null `nextOffset`
means that history is partial, including an empty decoded page. Keep that distinction visible
in chart controls.

Successful results use a 60-second cache with at most eight selections. Returned objects are
independent copies. Failed and cancelled requests do not enter the cache. Source timestamp
strings retain their original precision. Anonymous sensor aliases remain anonymous. Named map
links remain pending.

`aggregateSensorHistory(history, intervalMilliseconds)` summarizes this bounded history for
charts and overlays. Buckets start at the selected window's start and exclude their stop time.
Each sensor alias has a separate series with count, mean, minimum and maximum values. Empty
buckets have zero observations and null values; they do not become zero-valued readings. The
last bucket ends at the selected stop time. All input observations count, including repeated
rows. First and last source timestamp strings retain nanosecond precision.

The result preserves fetch time, page count, next offset and an explicit `partial` flag.
Partial history produces partial summaries. The function does not alter its input or fetch more
data. It rejects selections that would produce more than 20,000 buckets across all observed
sensors. Select a larger interval or filter the input to fewer sensor aliases.

### Public history panel

Open **Sensors**, then **Open sensor history**. Select a measurement and an absolute UTC
window, then select **Load history**. The panel offers eight advertised measurements with
verified units. Generic names without verified units remain unavailable. The chart code loads
only when the panel opens. Every JavaScript file remains below the existing 500 KB limit.

Compare up to eight public sensor aliases. Choose the interval and mean, minimum or maximum
without another reading request. Each alias keeps its color when other series are hidden.
Missing intervals remain gaps. The observation table shows counts, ranges and exact source
timestamps. It identifies a missing final interval without assuming a device reporting cadence.
A partial-history notice identifies the existing four-page limit.

A new load cancels the previous request. Closing the panel cancels active requests and releases
the chart and size observer. The reader keeps credentials off the client. The content security
policy permits the existing anonymous sensor origin while retaining strict script and style
rules. Named sensor links and cadence-based stale flags remain pending.

While the map colors sensors by a reading, the panel and the map share the measurement, window,
and statistic. The pure rules are in `frontend/src/sensorView.ts`. The panel opens with the map
settings. Each load, and each statistic change after a load, moves the map to the panel
settings. The map keeps **Latest reading**, which has no interval statistic. On the default
window, the panel opens on the window that the map shows. A load of that window keeps the map
on the default window.

A click on a sensor marker opens the panel for all linked devices at that point. While the map
shades the vineyard blocks, a click on a block opens the panel for its named sensors.
`mapClickSensorFocus` in `frontend/src/mapSensorPresentation.ts` holds this rule. While the map
colors by a reading, a panel with a map focus loads the map measurement at once.

After each change of the charted sensors, the map draws a ring in the chart line color around
each charted device. The rings stay after the panel closes, until **Clear the rings** in
**Sensors**. When the map colors the loaded measurement and window, the panel shows the map
legend and a map value column with the marker color of each device.

Run the reader, chart projection, overlay, and shared setting checks with:

```bash
npm --prefix map/frontend test -- test/sensorHistory.test.ts test/sensorHistoryAggregation.test.ts test/sensorChart.test.ts test/sensorOverlay.test.ts test/sensorView.test.ts
```

## Documents

- [WEBAPP.md](WEBAPP.md) - user-facing map and field-workspace functionality guide
- [ARCHITECTURE.md](ARCHITECTURE.md) - catalog, serving, authentication, and application
  architecture
- [SCALEODM.md](SCALEODM.md) - direct-ODM execution, paused ScaleODM reference, and recovery
  operations
- [MAP.md](MAP.md) - product goals, target users, core workflows, and desired user experience
- [ASSET_SOURCES.md](ASSET_SOURCES.md) - source-of-truth rules for imagery, GIS assets,
  standalone-sorter boundaries, sensor data, and metadata exports
- [SORTING.md](SORTING.md) - current Dagster sorting, spatial matching, review, and approval
  rules by source type
- [SCHEMA.md](SCHEMA.md) - initial map dataset, spatial asset, sensor, time-query, and
  asset-state schema
- [TODO.md](TODO.md) - map-specific implementation backlog

Capture audits, processing trials, and rollout notes live in the
[map task records](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/README.md#map).
Use the guides above for supported behavior. Keep open quality holds and publication gates in
TODO.md with links to their evidence.

## Manual GIS Import Pod

For ad-hoc GDAL and raster inspection inside the cluster, apply
[k8s/map-gis-import-pod.yaml](k8s/map-gis-import-pod.yaml). It starts a bounded
single-container pod in `ihv-cenic`. This uses the same GDAL image family as map ingestion for
manual imports and inspection.

```bash
kubectl -n ihv-cenic apply -f map/k8s/map-gis-import-pod.yaml
kubectl -n ihv-cenic exec -it pod/map-gis-import -- bash
kubectl -n ihv-cenic delete pod map-gis-import --ignore-not-found
```

## Serving Stack

The map plan uses S3 as the durable media store and Dagster as the ingestion orchestrator.
PostGIS/pgSTAC holds spatial and catalog metadata. InfluxDB plus the Postgres `chirpstack`
schema holds sensor time-series. The plan uses stac-fastapi for catalog search and TiTiler for
raster tiles from S3-hosted COGs. The MapLibre/deck.gl frontend uses Pannellum for 360
inspection and Cesium for later 3D/digital-twin work.

The serving stack now includes a live TiTiler Deployment and a React/TypeScript MapLibre
frontend. The frontend uses Vite, shadcn/ui controls, and a dependency-free native range
timeline. The frontend loads the current typed 39-block plus 5-route-boundary layer from
`map/frontend/public/boundaries.geojson`. It searches the existing STAC API for HTTP(S) raster
assets. It sends their explicit COG URLs to the internal TiTiler Service. It renders the
returned WebMercator tiles as toggleable raster layers.

The Nginx frontend proxy keeps `/stac/` and `/titiler/` same-origin with the public UI. Thus,
the first slice does not require public catalog or tile-service hostnames or browser CORS
exceptions. Catalog raster sources and the MapLibre camera request TiTiler tiles through
zoom 24. This avoids the default zoom-22 ceiling for close inspection of published imagery.

Map-domain parsing, metadata extraction, sorting candidates, classification, spatial
assignment, and catalog registration remain in modular `ingestion` components. Shared workflows
may import those modules when they need the same map rules. The standalone sorter is an
operational comparison path, not the long-term owner of new map logic.

### Protected field-capture API

The Scout workspace and Active Layers changes described below are live on the production map.

`map/field_capture/` is a separate FastAPI service for the private field workspace. Better Auth
accepts either a native email/password field-workspace account or a CILogon login at the same
map origin. It stores its secure session cookie there. The workspace exchanges that session for
a short-lived JWT before each protected `/field-capture-api/v1/` request. The FastAPI service
verifies the JWT locally against the Better Auth JWKS, issuer, and audience. `/healthz` and the
deliberately limited `/v1/public/scout/*` read path are unauthenticated.

All writes and owner workspace reads require that Bearer token.

Users can create an account in the initial workspace with an email and an
at-least-eight-character password. They then see a dedicated confirmation screen that explains
the email-verification next step. Its callback URL retains that confirmation state. Thus, an
auth-page reload cannot return a newly registered user to the account form without an
explanation. The verification link returns to the workspace for sign-in. Users can also recover
a forgotten password or continue with CILogon.

The workspace always presents a standalone note form. A field session is not required for a
note or its attachments. Users start an owned Scout session only when they want browser GPS
tracking, route context, or browser audio/video capture. The API creates owned sessions,
appends GPS track points, records note/scout events, and issues server-owned S3 PUT URLs. It
queues media processing only after S3 confirms the declared object size.

The workspace submits geolocated notes or scout observations with typed source/severity
metadata, editable transcript drafts, and photo/audio/video attachments. It uses current
browser GPS when available and retains manual coordinate entry as a fallback. Its draggable GPS
picker shows only block and sensor reference layers (no catalog imagery). It shows each file
secure-upload or processing-queue state.

The workspace shows the entered Title / source text on each record card. Public records also
show that title beside their map point. Close the workspace with the upper-right X to return to
the map. Sign out from the lower-right button. The Standalone field note and Scout records
sections collapse separately and remember their open state after a reload.

After a field session starts, Scout mode is opt-in. `hooks/useScoutMode.ts` records
high-accuracy browser GPS points to that private session no more than once every five seconds.
It updates the note form to the latest tracked point.

`hooks/useScoutMediaRecording.ts` separately owns the audio/video `MediaRecorder` lifecycle: it
first creates a geolocated `scout_observation` on the same session, then captures the stream.
Stopping the recorder sends the completed blob through the normal server-owned signed upload
flow. Audio/video continue to the durable worker and Canary STT queue. This exposes no new
media endpoint and records nothing outside an owned session. Stop Scout mode before signing out
so any in-flight recording can finish its secure upload.

The Scout records panel scopes ordinary accounts to their own records. It filters by date,
source, event type, and severity. Better Auth's Admin plugin supplies a verified role; an
account assigned `admin` can also filter by owner ID and read other owners' record summaries.
Editing, deletion, history, recovery, route context, and private media access remain with the
record owner. A selected owned record shows its note and finished transcript. It gets a fresh
expiring playback URL for each owned photo/audio/video item. It renders GPS points from 15
minutes before and after the event as compact route context.

Each record is private by default. Its owner can make that one record public or private without
changing access for any other account. The owner can edit a record or hide it from live and
public views. The API keeps its row, media, and immutable numbered snapshots. The history view
can restore any non-deleted snapshot as a new version, including after deletion. On the first
schema upgrade, each existing note gets a baseline snapshot of its then-current state. Earlier
changes made before this versioning feature cannot be reconstructed from that snapshot.

The public map Scout layer fetches only events whose owner marked them `public`. It filters by
date, public user ID, source, event type, and severity. It renders points colored by severity.
Selecting an entry opens its note, processed media, and bounded route context.

Making an event public intentionally publishes its event note, coordinates, display metadata,
processed attachments, and the 15-minute route context. It also exposes the stable owner ID
needed for the public user filter.

The public Scout route and public-media owners independently recheck that event visibility.
They do so before returning route points or an expiring download URL. The authenticated-media
owner separately binds uploads, completion, and private playback to the verified identity. No
private event, route, or media is included in the public path.

The public map and its STAC/TiTiler requests remain usable with no session or with an expired
cookie: those public source requests explicitly omit credentials, while the Nginx proxy strips
cookies before forwarding them. A stale Better Auth session therefore returns the field
workspace to its sign-in state. Catalog, imagery, boundary, and sensor loading remain
unaffected.

The additive PostGIS schema is isolated from the public catalog in these tables:
`gis.field_capture_sessions`, `gis.field_capture_track_points`, `gis.field_capture_events`,
`gis.field_capture_event_versions`, `gis.field_capture_media`, and
`gis.field_capture_media_jobs`. The API does not persist the STT key: it records only the
configured endpoint and model in the durable job record. The Dagster-started media worker
claims those `queued` jobs and reads the private object from S3. It calls the internal STT
endpoint and updates the media status/transcript.

The persistence owners are in `field_capture/persistence/`, the HTTP route owners in
`field_capture/api/`, and the STT adapter in `field_capture/stt/`. The aggregate persistence
repository owns only connection recovery and schema composition. API routes use its
connection-bound `capture_records` owner for session, track-point, and event writes,
`scout_event_queries` for visibility-gated private/public reads, `scout_event_visibility` for
verified-owner sharing updates, and `scout_routes` for independently authorized route windows.

`scout_event_projection` supplies the display-safe record and database-value normalization
consumed by the query owner. The media service and worker use `media_records` for upload
identity, parent authorization, and explicit private/public playback queries. These queries
share only access-scoped execution and storage-row projection. The media service shares
completed-upload validation and signing after either query. The separate HTTP route owners
share only the 404/409 mapping and download response from
`map.field_capture.api.http_boundary`. Their authentication and visibility boundaries remain
independent.

`media_jobs` owns queue transitions, while `media_job_projection` supplies the immutable
claimed-job record and database-row conversion directly to the queue repository and worker.
Business persistence methods and record APIs therefore do not return to the aggregate facade.

`map.field_capture.persistence.ownership` owns the shared not-found contract and one typed
record-kind ownership predicate used by those direct owners. Session and event authorization
retain their exact tables and identifier columns without separate helper surfaces. Focused
tests separate photo-job completion, S3 key signing, and upload authorization from Scout
browsing, visibility, route, playback, and source-boundary workflows.

`common.postgres.json_adapter` is the single psycopg JSON-adapter owner shared directly by
Field Capture and live-catalog writers.

`common.s3.client` likewise owns typed botocore configuration and boto3 client construction for
Map services, Field Capture, and ingestion. Field Capture retains explicit credential and
presigning policy. Some standalone operator scripts still build their own clients. Examples are
the recovery, YOLO, and upload tools and the Field Capture CORS setup script.

`ingestion.sensors` owns the separate ChirpStack HTTP boundary, additive schema, idempotent
event/uplink writes, and bounded Influx history reconstruction.

`event_records` owns searchable raw-event projection, reconstructed replay payloads, and
historical/live identity reconciliation.

`influx_history_queries` owns the bounded metadata, decoded-payload, and independent
source-count Flux contracts.

`influx_history` retains HTTP streaming, typed row merging, source-specific numeric conversion
and diagnostics, and canonical uplink materialization. It reuses `common.values.numeric_values`
for finite-float and exact-integer validation.

`backfill_reports` owns schema-v1 window and report construction, persisted-range projection,
and contiguous-part validation.

`backfill_windows` owns the per-window contract that makes a window atomic, along with the
bounded Influx retry. This contract permits reuse only on an independent count match and
requires a re-count after every write. The producer and merger CLIs retain database,
filesystem, and command orchestration.

`repository_writes` owns raw-event and bulk-uplink SQL persistence, source-aware conflict
merging, and stored-identity reuse.

`repository` retains connection recovery, transactions, and read queries while composing that
direct write owner. Its historical aggregate readers share one half-open Influx-source window
and optional device scope while retaining independent projections and result normalization.
Build its immutable image with
`FIELD_CAPTURE_COMPONENT=sensor k8s/images/build_runtime_image_in_k8s.sh`, create the dedicated
runtime token Secret documented in `ingestion/deploy/sensors/k8s/sensor-ingestion.yaml`, and
deploy the rendered manifest. The public path accepts only the configured Bearer token. The
ClusterIP-only `/livez` endpoint proves that the HTTP process can serve requests without
touching PostgreSQL.

`sensor_ingestion.api` owns application lifecycle and integration routes. `api_watchdog` owns
heartbeat writes, status reads, and heartbeat validation. Both use `api_requests` for the same
authorization and bounded JSON-body rules.

`/readyz` performs the database check that controls Service admission. Blocking repository
operations from asynchronous request handlers run in the application thread pool. Thus, a slow
database call cannot stall the Uvicorn event loop or process liveness. Live connections default
to a 5-second connect timeout, 10-second statement timeout, and 5-second lock timeout. Override
them with `SENSOR_INGESTION_POSTGRES_CONNECT_TIMEOUT_SECONDS`,
`SENSOR_INGESTION_POSTGRES_STATEMENT_TIMEOUT_MS`, and
`SENSOR_INGESTION_POSTGRES_LOCK_TIMEOUT_MS` only when the deployment bounded-failure policy
changes deliberately.

Schema initialization refreshes planner statistics after creating query indexes. It gives the
multi-million-row event table a one-percent auto-analyze scale factor. Thus, the rare watchdog
lookup continues to select its partial expression index as ingestion grows.

Historical backfill runs with the in-cluster sensor reconciliation image and rejects
workstation execution before opening either database:

The manual backfill Job names the reconciliation image by digest:

```bash
kubectl -n ihv-cenic apply -f sensors/reconciliation/k8s/sensor-history-backfill.job.yaml
```

The command defaults to the checked-in read-only Influx route, persists a credential-free
reconciliation report, and labels rows `thingsboard_reconciled`. The retained ThingsBoard fleet
was replayed into Influx and identity-verified before this export. Repeating any completed
window is safe. The command reuses a non-empty window only after an independent Influx identity
count exactly matches Postgres.

The backfill and the merger read their Postgres destination from the `POSTGRES_HOST`,
`POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` variables, as the
reconciliation Job does. The Job sets the database, user, and password from the
`map-postgis-credentials` Secret. They have no `--postgres-*` options.

The sensor image includes the exact Influx transport for this CLI, notebook runtime and
source-contract dependencies, and report helpers. Thus, large recovery ranges run beside their
cluster services.

Long date ranges may be run as contiguous Jobs. The in-cluster-only merger validates every part
and rereads the full persisted range before writing the canonical report. Each part first
passes through the repository-wide object-JSON loader. Arrays and scalar documents fail at the
same boundary as other map and sensor-ingestion report consumers.

Producer and merger final artifacts now share the canonical sorted JSON emitter with their
byte-identical stdout. The producer retains flushed compact JSON for each completed window as
distinct long-running progress output.

Live HTTP delivery and Influx history use different timestamps for the same radio frame. Thus,
timestamp equality alone does not define historical overlap. Exact device/timestamp identity is
still preferred. Otherwise one and only one existing HTTP row with the same DevEUI and frame
counter within five seconds is reused. Ambiguous matches fail closed.

The merge retains the richer HTTP raw event and decoded values and unions the source labels. It
prevents a second Postgres uplink for the same physical transmission. The backfill report
separately records rows with and without decoded payload objects. An empty object is source
evidence, not proof that the Postgres write was lost.

Scout bytes are stored in the existing `ihv-cenic` bucket at the server-generated key
`IHV/SCOUT/<better-auth-sub>/<session-or-event-uuid>/<media-uuid>/<safe-filename>`. The browser
never chooses that key or receives reusable credentials. The private PostGIS
`gis.field_capture_*` tables retain sessions, WGS84 track points, and note/scout event geometry
and metadata. They also retain media identity, processing state, and the resulting transcript.

The public Scout layer does not add anything to STAC. It reads a strictly visibility-filtered
projection from those tables. The current presign and internal STT contracts cap each media
object at 512 MiB.

The private API is ClusterIP-only. The public map frontend owns the same-origin
`/field-capture-api/` proxy. It forwards an explicit Bearer token for owner routes but never
the browser cookie. Public Scout calls omit credentials and send no authorization header.

[k8s/better-auth.yaml](k8s/better-auth.yaml) defines the Better Auth/CILogon broker and its
isolated Postgres `auth` schema. [k8s/field-capture.yaml](k8s/field-capture.yaml) defines the
protected API and its additive `gis.field_capture_*` schema. Better Auth retains its schema
init container. Field Capture uses an explicit
[k8s/field-capture-schema-migration.yaml](k8s/field-capture-schema-migration.yaml) Job before
deployment. Ordinary Field Capture Pod startup does not run schema DDL. Both Field Capture
clients use `PGSSLMODE=verify-full` and the certificate-only `map-postgis-native-ca`
projection. The migration Job has no automatic retries and bounds lock waits and individual
statements.

The Better Auth init container migrates legacy 1.7.0–1.7.2 account constraints before the
1.7.14 broker starts. It audits duplicate provider/account keys under a table lock. It adds a
unique provider/account index, removes the obsolete issuer index and makes `issuer` optional.
Existing account values remain unchanged. Unexpected index definitions stop the migration.
Fresh installations use the normal Better Auth schema. Migration and runtime startup share one
auth policy, without starting the broker during migration.

Each stack manifest names its image by digest. Build images through the
[review image pipeline](../k8s/README.md#review-image-pipeline) or the in-cluster build helpers
in [Service image builds](#service-image-builds). The pipeline runs the same in-cluster build
helpers. Kaniko builds the image and pushes it to the private registry with the namespace
registry Secret. Do not use a local Docker build or a hand-written Kaniko Job. To release a
build, follow [Deploy the serving stack](#deploy-the-serving-stack). It completes the explicit
schema Job before it applies the Field Capture manifest. Direct manifest application requires
the same completed migration.

Before deployment, create `map-better-auth-runtime`, the broker-only `map-better-auth-email`,
`map-field-capture-runtime`, and `map-sensor-ingestion-runtime` Secrets as documented in their
manifests, and retain the existing `s3-credentials` and `map-postgis-credentials` Secrets.
`map-better-auth-email` holds `BETTER_AUTH_SMTP_HOST`, `BETTER_AUTH_SMTP_PORT`,
`BETTER_AUTH_SMTP_SECURE`, `BETTER_AUTH_SMTP_USER`, `BETTER_AUTH_SMTP_PASSWORD`, and
`BETTER_AUTH_EMAIL_FROM`. Keep its SMTP credential outside the repository. Better Auth reads
the CILogon client secret directly from the JupyterHub-owned `cilogon-oauth` Secret
`client-secret` key. Do not copy it into a second Secret.

Register `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon` with the
existing CILogon client. The new-client registration form cannot edit Basic-tier approved
clients. Ask `help@cilogon.org` to add the map callback while preserving the active
`https://ihv-cenic.nrp-nautilus.io/hub/oauth_callback` JupyterHub callback. Verify the accepted
registration from the live Better Auth-generated authorization request:

```bash
python3 map/scripts/verify_cilogon_callback.py
```

The stack deployment helper runs the same check after verifying all three immutable image
digests. It exits nonzero when CILogon returns its HTTP-200 invalid-redirect error page.
Override `MAP_PUBLIC_URL` only when deploying an alternate HTTPS map origin.

Better Auth requires `BETTER_AUTH_URL`, a high-entropy `BETTER_AUTH_SECRET`, the CILogon client
ID, trusted map origin, and allowed CILogon email domains. These default to the existing Sonoma
State, UC San Diego, and UC Riverside domains.

Native field-workspace accounts must verify their email before they can sign in. The broker
sends a new verification link on an unverified sign-in attempt. It normalizes duplicate
`/api/auth` action prefixes and serves password-reset links through `/api/auth/` before
returning the browser to `/field-capture`. Reset requests retain the Better Auth
non-enumerating response.

The field API requires `FIELD_CAPTURE_BETTER_AUTH_ISSUER`,
`FIELD_CAPTURE_BETTER_AUTH_JWKS_URL`, `FIELD_CAPTURE_BETTER_AUTH_AUDIENCE`,
`FIELD_CAPTURE_UPLOAD_PREFIX`, `FIELD_CAPTURE_STT_URL`, and `FIELD_CAPTURE_STT_MODEL`.
`FIELD_CAPTURE_STT_API_KEY` is optional and is only needed when the configured endpoint uses
API-key authentication.

The service also requires its dedicated `FIELD_CAPTURE_S3_BUCKET`,
`FIELD_CAPTURE_S3_ACCESS_KEY_ID`, `FIELD_CAPTURE_S3_SECRET_ACCESS_KEY`,
`FIELD_CAPTURE_POSTGRES_HOST`, `FIELD_CAPTURE_POSTGRES_DATABASE`,
`FIELD_CAPTURE_POSTGRES_USER`, and `FIELD_CAPTURE_POSTGRES_PASSWORD` settings. Its S3 endpoint
and region are optional. The field-capture manifests map the existing generic keys from
`s3-credentials` and `map-postgis-credentials` into those names. Thus, the API and worker never
inherit broad project S3 or Postgres configuration.

The API deployment uses `https://s3-west.nrp-nautilus.io` for signed browser URLs. Internal
cluster endpoints are not reachable from a browser. The page policy permits this exact host.
The upload response includes `upload_headers`. The browser sends these signed content-type and
metadata headers with the image, audio, or video bytes.

Apply the browser upload CORS rule with credentials that can configure the bucket:

```bash
python -m map.scripts.configure_field_capture_cors \
  --endpoint-url https://s3-west.nrp-nautilus.io
```

The script preserves unrelated CORS rules. Its rule permits PUT from the map origin with the
required upload headers. CORS does not grant object access or change the bucket access policy.
Browser playback uses a signed GET URL after the protected API checks owner access.

Better Auth trusts the `10.0.0.0/8` internal proxy range when resolving a client address from
the Nginx forwarded-address chain. The broker remains a ClusterIP Service, so public traffic
cannot bypass the map frontend to supply that header. This preserves per-client authentication
rate limits instead of forcing every user into one shared bucket.

### Internal Canary STT service

[k8s/field-capture-stt.yaml](k8s/field-capture-stt.yaml) deploys a separate GPU-backed,
ClusterIP-only adapter for `nvidia/canary-qwen-2.5b`. It has no Ingress. Configure the API and
media worker with
`FIELD_CAPTURE_STT_URL=http://map-field-capture-stt:8080/v1/audio/transcriptions` and
`FIELD_CAPTURE_STT_MODEL=nvidia/canary-qwen-2.5b`. The adapter exposes the minimal
OpenAI-compatible `/v1/audio/transcriptions` multipart shape. It normalizes audio/video to 16
kHz mono WAV and breaks it into 35-second segments before invoking NeMo. This keeps every
segment inside the 40-second training duration of the model card while handling longer field
recordings.

The image pins stable NeMo Toolkit 3.0.0 and PEFT 0.20.0 on the immutable PyTorch 2.13.0 CUDA
12.6 runtime. It does not follow the NeMo moving development branch. Hugging Face Hub is
explicitly aligned with the repository-wide 1.28.0 runtime.

A clean application virtual environment links only the base large Torch/CUDA distributions.
Thus, unrelated base development tools cannot constrain or contaminate the runtime dependency
graph. The in-cluster field-capture builder gives large CUDA archive exports a two-hour wait by
default. `WAIT_TIMEOUT` remains overrideable for operator-controlled builds.

`field_capture/stt/audio_preparation.py` directly owns MIME validation, bounded upload writes,
ffprobe duration enforcement, ffmpeg normalization, and segment discovery.

`field_capture/stt/runtime.py` owns bounded Canary settings, CUDA model lifecycle, and segment
inference, while `field_capture/stt/server.py` owns only the internal HTTP adapter and error
mapping. None of these owners forwards another owner API.

`NUMBA_DISABLE_JIT=1` avoids an upstream `librosa` import-time cache that cannot resolve a
writable locator in this read-only Conda runtime. CUDA inference remains enabled.

The model is public, so the local `HF_TOKEN` is not required by default. If a cluster pull is
rate-limited or later requires authentication, create the narrowly scoped
`map-field-capture-stt-huggingface` Secret from the existing `HF_TOKEN`. The manifest reads it
optionally and never exposes it through the API or PostGIS.

KEDA is already installed in the cluster, but field capture does not depend on it.

The perpetual Dagster daemon `map_unified_upload_watcher` sensor evaluates every 15 seconds.
Uploaders write one immutable ready marker under `IHV_UPLOAD/_watch/` only after a batch is
complete. The sensor first records the current settled marker snapshot without processing
historical objects. It then launches the catalog-only production pipeline whenever that bounded
marker snapshot changes.

In the same sensor tick it reads `gis.field_capture_media_jobs`. It uses the Kubernetes
`deployments/scale` subresource to start the worker for `queued` or `running` work. It starts
the GPU Service only for audio/video work. Its daemon-only ServiceAccount can scale exactly
those two Deployments. The webserver and launched run pods cannot. Photos drain through the
worker without starting the GPU. The worker command, `python -m map.field_capture.worker`,
starts the queue loop and keeps polling an empty queue until the daemon scales it to zero.
Audio/video start both components, and they return to zero after five idle minutes.

The deployed watcher has loaded and evaluated its empty marker/queue in-cluster. Its daemon
identity has passed a real `deployments/scale` dry run. The STT image has loaded Canary-Qwen on
the requested GPU and passed its internal health and multipart request checks.

A real future ready marker and queued field-media job will exercise the later pipeline-launch
and scale-up paths. Do not manufacture production work merely to test them. Canary-Qwen is
English ASR, so the private workspace should not promise reliable transcription for other
languages.

### Frontend ownership

`map/frontend/src/MapApp.tsx` is the public shell plus MapLibre/control composition boundary.

`hooks/useMapAppState.ts` directly owns restored browser preferences, the catalog lifecycle,
loaded-slice persistence, timeline correction, overlay mutations, and derived display gates.

`catalog/mapCatalogRequests.ts` owns the three independent, cookie-free public-source requests.

`catalog/mapCatalogRecords.ts` turns their payloads into persisted-selection-aware datasets,
boundaries, and sensors. It privately owns compatible selection, draw-order, vegetation-index,
and RGB-rendering restoration for those current records.

`uiStateSchema.ts` validates the versioned browser contract, `uiStateSnapshot.ts` builds the
current snapshot from loaded map slices, and `uiStateStorage.ts` alone reads and writes local
storage.

`useMapAppState.ts` consumes only the storage boundary.

`hooks/useMapCatalogData.ts` owns only the cancellable React lifecycle state around the two
catalog owners and is composed by the direct application-state hook.

`hooks/useMapRuntime.ts` creates the one MapLibre instance and replaces its basemap style.

`hooks/useMapCatalogLayerSync.ts` owns catalog raster creation, tile refresh, date visibility,
opacity, and draw order.

`hooks/useMapReferenceLayerSync.ts` owns boundary, UGCS-label, and scale-aware sensor overlays.
`hooks/useActiveLayerDisplay.ts` remembers Active Layers visibility and opacity.

`hooks/useInitialMapFit.ts` owns the one-time loaded-data camera fit.

`MapApp.tsx` composes those direct hooks.

`hooks/useFieldCaptureSubmission.ts` owns record scope, form state, validation, and event
creation. It composes `hooks/useFieldCaptureLocation.ts` for Scout-track, browser, picker, and
manual coordinates and `hooks/useFieldCaptureUploads.ts` for attachment selection, signed
upload, and per-file status.

`hooks/useScoutMode.ts` owns continuous GPS capture and track-point persistence, while
`hooks/useScoutMediaRecording.ts` owns browser media acquisition, recorder cleanup,
capture-event creation, and signed upload. The stable Scout-mode hook composes that direct
media owner.

`components/ScoutRecordBrowser.tsx` owns filter fields, record summaries, and attachment
playback shared by the authenticated and public Scout browsers.

`scoutRecordPresentation.ts` owns their source inventory and playback view model.

`ScoutRecordsPanel.tsx` owns owner-only controls and record-detail presentation, while
`ScoutRecordRevisionControls.tsx` owns edit, deletion, history, and recovery controls. The
`hooks/useScoutPrivateRecords.ts` owns authenticated filtering, cancellable loading, selection,
playback and route requests, and visibility mutations.

`ScoutPublicMapControls.tsx` owns only public controls and record-detail presentation.

`hooks/useScoutPublicRecords.ts` owns credential-free loading, filtering, selection freshness,
and route and playback requests. It composes `hooks/useScoutPublicMapLayer.ts` for the public
MapLibre projection.

Browser API contracts live in `fieldCaptureContracts.ts`. Authenticated and credential-free
JSON mechanics live in `fieldCaptureTransport.ts`. Session, event, track, and signed-upload
mutations live in `fieldCaptureCaptureApi.ts`. private/public Scout listing, visibility,
playback, and route requests live in `fieldCaptureScoutApi.ts`. Consumers import their direct
owner.

`mapPublicSources.ts` owns only same-origin endpoint paths.

`mapDatasetMetadata.ts` turns STAC metadata into eligible raster assets, dataset groups,
capture dates, stable labels, and rendering capabilities.

`mapRasterRendering.ts` separately owns user-facing render labels and guidance, persisted
render-mode validation, TiTiler expressions, and vegetation-scale policy.

`mapFeatureState.ts` owns stable feature IDs, safe MapLibre layer IDs, and fit bounds, while
`mapSensorPresentation.ts` owns sensor display/grouping rules and label-scale visibility.

`mapDatasetOrdering.ts` owns the persisted Active Layers reorder operation, while
`mapDatasetBrowsing.ts` owns the imagery menu grouping and catalog sort rules. This keeps
catalog, MapLibre, persistence, sensor, drag-control, and imagery-browser consumers from
importing mixed utility or dataset-rendering owners.

`mapBasemap.ts` owns viewport defaults and basemap styles.

`mapCatalogRaster.ts` owns TiTiler-backed catalog specifications.

`mapFeatureSources.ts` owns typed GeoJSON source construction.

`mapReferenceLayers.ts` owns boundary, sensor, and above-raster draw-order specifications.

`mapScoutLayers.ts` owns the deliberately public Scout source and layer IDs.

The synchronization hooks import these owners directly. They decide only when to create,
update, show, or reorder their established specifications. Initial camera framing remains
independent of source or layer mutation.

`components/ImageryControls.tsx` composes the focused `DatasetSelectionList.tsx` catalog
browser. `MapApp.tsx` places the `ActiveLayerStack.tsx` draw-order owner in its own movable map
overlay.

`FeatureSelectionActions.tsx` owns the shared All/None/Invert control chrome while
`BoundaryControls.tsx` and `SensorControls.tsx` retain their feature-specific state updates.

`MapOverlayCard.tsx` owns bounded draggable overlay mechanics, `TimelineControl.tsx` owns the
native date-range input, and `useMapVegetationScaleControl.ts` owns the MapLibre vegetation
legend/help trigger. This split keeps persisted application state, catalog requests, MapLibre
lifecycle work, and control markup isolated. It preserves the single public map route and
browser-persistence contract.

### Deploy the serving stack

Deploy TiTiler with `map/scripts/deploy_titiler.sh`. The full stack deploy script calls this
helper and waits for rollout. A pinned operations image provides the reader and source guard.
The TiTiler container reads the files from its read-only code mount.

The COG reader handles float rasters whose alpha band stores byte values from 0 through 255. It
corrects their mask before statistics, expressions, or image scaling. Standard byte alpha,
full-range float alpha, and explicit nodata retain their normal behavior. This prevents empty
map tiles from valid ODM rasters without changing the source COG. To check real raster
fixtures, `make test-titiler` runs the cases of `tests/map/tiler/titiler_alpha_cases.py` in the
pinned TiTiler image with Docker. The cases need `rio_tiler` and `titiler`, which only that
image has.

The deployment reads the dedicated `s3-readonly-credentials` Secret when it needs private S3
access. Published HTTPS COGs work without exposing credentials to the browser.

Each stack manifest names its image by digest. The
[review image pipeline](../k8s/README.md#review-image-pipeline) builds each changed image.
Verify the receipt's `commit`. Then write its `immutable_image` into each manifest that names
the image. Set `NEW_IMAGE` to the `immutable_image`, and `IMAGE_NAME` to the same reference
without its tag and digest:

```bash
python3 -m dev.tools.image_pins update "$NEW_IMAGE" --from "$IMAGE_NAME"
```

Run the update once for each changed build. The API update also moves the media worker and the
schema Job. The sensor update also moves the sensor migration Job and the alert audit API. For
a manual build, the in-cluster build helpers print the digest of the build.

Commit and push the pins. Then release the stack. The first command checks the pins before the
schema Job changes the database:

```bash
python3 -m map.scripts.map_stack_images check
export MAP_FIELD_CAPTURE_MIGRATION_JOB=map-field-capture-schema-release-1
sed "s|generateName: map-field-capture-schema-|name: ${MAP_FIELD_CAPTURE_MIGRATION_JOB}|" \
  map/k8s/field-capture-schema-migration.yaml > field-capture-schema-release.yaml
kubectl -n ihv-cenic create -f field-capture-schema-release.yaml
kubectl -n ihv-cenic wait --for=condition=complete \
  "job/$MAP_FIELD_CAPTURE_MIGRATION_JOB" --timeout=60s
MAP_SENSOR_MIGRATION_JOURNAL="$PWD/tmp/sensor-migration-release-1" \
  direnv exec . bash map/scripts/deploy_map_stack.sh
curl -fsS https://map-ihv-cenic.nrp-nautilus.io/healthz
```

Before any cluster change, `deploy_map_stack.sh` refuses an image without a digest. It also
refuses a migration on another image than the containers that it gates. After the rollouts, it
confirms that each Deployment runs the digest of its manifest.
`map/scripts/map_stack_images.py` holds both checks.

Choose a unique field-capture migration Job name for each release. Retain its rendered manifest
and name before creation. If creation has an uncertain response, inspect that named Job before
retrying. If observation times out, inspect the same Job and its logs. Do not start another
migration. Continue only after it completes. The stack helper rejects unfinished Jobs and
changes to the migration image, database settings, trust projection, or command.

Choose a new migration journal directory for each release. Reuse that directory when retrying
the deployment after an observation timeout. For a first install without a sensor API, set
`MAP_SENSOR_MIGRATION_BOOTSTRAP=true`. See [migration safeguards](../ingestion/README.md).

The image-build helper creates a minimal context from the checked-in frontend sources and
lockfile. It runs `npm ci` and the Vite build in Kaniko. Kaniko pushes the image with the
namespace registry secret, and the helper then resolves the registry manifest digest.

The deployment helper rejects mutable image tags and applies only that digest. Thus, the
bundle, Nginx proxy configuration, and rollout are atomic and reproducible. HTML responses
disable ETag and modification-time validation. Nginx derives both from the file size and time,
so a cached copy could otherwise validate HTML that names an old bundle. The image serves
React, shadcn/ui, MapLibre 6.8.0, and all app assets. Thus, the map has no runtime dependency
on a third-party JavaScript CDN.

Vite resolves the MapLibre application code from the installed package source so Rolldown can
split it at module boundaries. The matching upstream worker modules remain explicit same-origin
assets. The build fails when any emitted JavaScript file exceeds the default 500 kB Vite
warning boundary. Dependency upgrades must preserve that limit rather than raise the warning
threshold. MapLibre 6.9 and later ship worker assets above the limit, so a hold in
`dev/config/version-holds.json` keeps MapLibre on 6.8.0.

The public UI is `https://map-ihv-cenic.nrp-nautilus.io`. The first route loads the checked-in
typed boundary export into a collapsible selector with all, none, and invert actions.

Physical blocks have `boundary_type=vineyard_block`. The separate `UGCS` subgroup in the
boundary selector is selected by `boundary_type=ugcs_route_boundary` and presents the four
`Big */Still boundary` envelopes as `Big 1` through `Big 4` and `C High PG boundary` as
`Ca-Cc`.

The Boundaries menu has separate UGCS and Blocks containers. Each container has a checkbox that
selects or clears its members. Partial selections show a mixed checkbox state.

Boundaries use stable pseudo-random display colors that differ from spatial neighbors. Regular
blocks use solid 50% fills. The UGCS subgroup uses 10% sparse-stipple fills below the block
layers.

Big 1–4 use stable, feature-owned points on their own outer edges. Each label has a small fixed
screen-space offset outward. It uses the edge with the clearest separation from the other UgCS
boundaries. Their position therefore does not change while panning or zooming. `Ca` uses a
stable free-space point inside Big 1 while staying outside every other boundary.

Frontend ownership keeps pure polygon predicates in `mapBoundaryGeometry.ts`, map-only
names/colors/fill fields in `mapBoundaryPresentation.ts`, and feature-anchored UgCS label
features in `mapUgcsLabels.ts`. Catalog loading, boundary controls, and MapLibre
synchronization each import only the owner they need.

The public map discovers registered raster assets through `POST /stac/search`, filters to
explicit HTTP(S) GeoTIFF assets, and labels each layer as
`<generation source> - <map format> - <block>` (for example, `Pix4D - Orthomosaic - All` and
`ODM - Orthomosaic - Ca`). The source label uses published STAC provenance, the format derives
from product metadata, and missing block IDs render as `All`.

One STAC item can publish its full mosaic as the `data` asset and boundary-clipped COGs as
attached assets with the `boundary-clip` role. Each clip must carry a typed boundary ID and
name. The imagery menu then offers `All` and one view per published clip. Changing the view
changes that item's TiTiler source; it does not add another catalog item or change the layer
count. The selected view survives a reload while its asset remains published. A product with no
clip assets continues to show its full raster.

`ingestion.spatial.boundary_clip_cog.build_boundary_clip_cog` accepts one full COG and a typed
live boundary record. It writes a separate lossless COG on the source pixel grid, sets pixels
outside the boundary to zero, and reports the count of boundary-center pixels with positive
source alpha. The boundary denominator includes pixels beyond the full mosaic. The function
requires an explicit alpha band and refuses to overwrite an existing output. A caller must
verify and publish the new object, then attach it to the existing dataset; this function does
not change catalog records or the full mosaic.

`ingestion.workflows.pipeline.attach_boundary_clip` adds a measured clip to a published derived
raster. It requires caller-supplied full-source identity and boundary snapshot hash, consistent
native-pixel counts, an HTTPS URL for the same S3 object, and a unique asset key for that
boundary. It does not compare the identity or hash with live storage or boundary records.
Before calling it, we must confirm that the uploaded COG is public and still matches the source
and boundary used for generation, then add that identity and hash to the writer's report. The
function saves the clip as a related asset and refreshes the existing STAC item. A failed STAC
refresh can leave the related asset saved; retrying the same asset and report refreshes the
item without changing the full mosaic.

The imagery toolbar sits beside the all/none/invert actions. It can show no groups or group
layers by type, boundary, or date. It can independently sort the catalog controls by type,
boundary, or date. A button immediately right of the sort selector reverses the catalog between
ascending and descending order. Boundary group labels omit the `Block` prefix. UgCS routes use
labels such as `UgCS - Big 1`, based on the shared boundary aliases. Boundary-tab selections do
not filter imagery. The Active Layers draw order stays unchanged.

Type grouping retains RGB and multispectral categories. Static vegetation products remain in
the multispectral group and show their index type. The public map omits cloud-optimized
orthomosaics whose STAC footprint is smaller than 50 m in both dimensions. It retains their
source and catalog records. The imagery status reports available RGB and multispectral counts
out of the same available-layer total used by the header. Both exclude source-only catalog
records and hidden tiny orthomosaics. The header count means selected layers out of available
layers.

Each multispectral orthomosaic exposes an NDVI, NDRE, GNDVI, MSAVI, EVI, or NDWI selector. This
renders the matching TiTiler expression against the confirmed Red, Green, NIR, and RedEdge band
layout.

The current Pix4D orthomosaic has only Red, Green, Blue, and Alpha bands, so it exposes an
RGB/VARI selector instead: VARI uses its RGB bands but it cannot produce the NIR- or
RedEdge-dependent multispectral indices.

All, none, and invert controls apply to every imagery layer while preserving the selected-date
filter. The map has a bottom timeline whose availability markers and slider range contain only
currently enabled imagery dates. If a layer toggle removes the selected date, it moves to the
newest remaining enabled date. Above the category selectors, each category checkbox enables or
disables its complete RGB or multispectral group.

The Active Layers floating card lists Scout, Boundaries, Sensors, and selected rasters. Each
row has an eye button and opacity choices from 100% to 10% in 10% steps. All, None, and Invert
change visibility for the listed rows. Hiding imagery here keeps it selected so it can be shown
again. Dragging a raster changes its MapLibre draw order while reference layers remain above
the rasters. Visibility, opacity, imagery order, and floating-card position survive a reload.

The full-width map has a horizontal top control bar. The project text stays centered while
Imagery, Boundaries, and Sensors align left as independently scrollable menus. Their full
controls remain available without reserving a permanent sidebar.

The map also has a compact Street, Topo, and Satellite basemap switcher. Its selection is
persisted locally and changing it rehydrates the current camera and selected IHV layers.

Bottom-left MapLibre controls include a metric distance scale plus a fixed red-to-green
`RdYlGn` legend immediately to its right while a visible vegetation-index layer uses the `-1`
to `+1` scale. Sensor `label` values appear beside their markers only at a visual scale below
100 m. This avoids clutter while viewing the whole vineyard.

The layer-list date uses the unambiguous `YYYY-MM-DD` form. The reference panel also shows the
41 sensor locations from the generated inventory GeoJSON. The Group dropdown organizes sensors
by Block or Sensor type. Sensor types use explicit catalog metadata or the catalog label
without its location suffix. Each group checkbox selects or clears its members. Changing groups
preserves individual selections.

This remains a static map layer, while a live PostGIS sensor-query API remains Phase 4 work.
Footprint inspection and metadata panels remain follow-up Phase 3 work.

Select Show active layers in Imagery to restore the floating panel. It expands at the upper
left corner. The panel's Hide active layers button preserves layer selections. Timeline labels
adapt to the available width while every date remains selectable.

The browser retains the map viewport, selected imagery date, imagery grouping, sort field and
direction, and per-layer render choices, imagery/boundary/sensor selections, sensor visibility,
sensor grouping, and collapsed control groups in versioned local storage under
`ihv-map-ui-state-v2`. The state uses stable STAC and GeoJSON feature IDs and validates every
stored field before reuse. It ignores prior schema versions and never writes preferences back
to the catalog or map services. Public catalog and tile requests omit browser cookies, so stale
browser sessions cannot affect map data requests.

Regenerate the static boundary layer after updating canonical PostGIS boundaries with:

```bash
./.venv/bin/python -m map.scripts.export_boundary_geojson
./.venv/bin/python -m map.scripts.export_sensor_geojson
```

The image build includes both generated GeoJSON files, so rebuild and redeploy it after
regenerating boundaries or sensor locations.

For frontend-only iteration, start the local catalog services and Vite will proxy `/stac/` and
`/titiler/` to their loopback ports. The development server also serves the same installed
MapLibre worker modules that the production build emits:

```bash
npm run map:dev
```

Each development page gets a fresh CSP nonce for styles that Vite injects during hot reload.
Production builds and `vite preview` retain the static `style-src 'self'` policy.

For the production-like static Nginx frontend, build it before starting Compose:

```bash
cd map
docker compose -f deployment/docker-compose.yml up -d postgis
docker compose -f deployment/docker-compose.yml run --rm pgstac-migrate
cd ..
npm run map:build
cd map
docker compose -f deployment/docker-compose.yml up -d stac-api titiler frontend
open http://127.0.0.1:4173
```

## Pipeline Overview

[Ingestion architecture](../ingestion/ARCHITECTURE.md) owns processing and orchestration. This
section retains operator examples and historical implementation context. Map owns catalog,
serving, and application design in [its architecture guide](ARCHITECTURE.md).

The pipeline can now discover, inventory, plan extraction for, parse paths for, and coarsely
classify a new dataset. It can register the dataset into the local/Dagster catalog store and
represent it as local STAC JSON. This does not yet constitute full production ingestion. The
intake report records which ExifTool/ffmpeg/GDAL/Rasterio extractors are required and can parse
bounded GPS sidecar text. Remote sidecar reads reuse the repository AWS CLI byte runner while
the map owner retains size admission and decoding. The intake can optionally record bounded
extractor outputs from local files. It does not execute those external extractors across full
media files by default or automatically execute derivative processors.

Immutable recording settings and injectable runner, Rasterio-reader, and materializer types
live in `ingestion.media.extractor.recording_config`. Complete per-object input admission,
command execution, Rasterio inspection, and bounded output normalization live in
`ingestion.media.extractor.object_recording`. Pure report aggregation lives in
`ingestion.media.extractor.output_summary`. Concurrent file attachment retains its direct
owner.

The pipeline can now write a derivative-generation plan for ready organized sets. The
`map_ingestion_production_pipeline_job` materializes the production path as numbered Dagster
assets in sequence: unsorted intake, spatial classification, asset organization, derivative
planning, storage locations, STAC registration, publish decision, and final summary. The
production job defaults to a report-local catalog and catalog-only publish decisions. Set
`store_kind=live` and `catalog_only=false` only for an intentional production catalog publish.

Explicit COG publication is now proven for a production drone RGB raster: the June 1 Pix4D
orthomosaic is available at
`https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/COG/GIS/IHV-2026-06-01/Orthomosaic.rgb.cog.tif`.
`storage/scripts/publish_cog.sh` uses the GDAL `/vsicurl/` reader for public Ceph RGW sources
and preserves source dimensions, CRS, bands, and georeferencing in the lossless COG. Its
published `derived-rgb-20260601-pix4d-orthomosaic` item belongs to `ihv-derived-rasters`, so
the frontend STAC search discovers the map-loadable COG. Registering every planned imagery
product remains a separate, deliberate catalog operation.

For an M3M drone capture with RGB, multispectral, video, and sidecars across multiple blocks,
the intended end-to-end flow is:

1. Raw files land in S3 under `s3://ihv-cenic/IHV_UPLOAD/_unsorted/`.
2. Dagster scans the prefix from its nightly schedule or from an intentional manual run. An
   event-driven S3 notification watcher is not deployed yet.
3. Scanner inventories all objects.
4. Metadata extractor reads S3 object metadata plus ExifTool, ffmpeg, GDAL/Rasterio, and
   sidecars such as `.SRT`, `.MRK`, `.NAV`, and `.OBS`.
5. The sorter/organizer proposes the canonical sorted prefix, currently
   `s3://ihv-cenic/IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`. After explicit review
   approval, the guarded action path verifies the source ETag, copies/tags the objects, and
   verifies the destinations. It removes the unsorted source only after the complete source
   group succeeds.
6. Set assembler groups sorted files into logical datasets such as `drone_rgb_image`,
   `drone_rgb_video`, `drone_multispectral`, derived rasters, thumbnails, and proxies.
7. Spatial classifier derives footprints and capture paths, intersects GIS block boundaries,
   and records one or more block assignments with confidence.
8. Review queue catches missing GPS, ambiguous multi-block assignments, unknown media types,
   and conflicting timestamps.
9. Derivative jobs create COGs, NDVI or other vegetation-index rasters, thumbnails, proxy
   videos, and ODM outputs. The direct ODM Job is the canonical production route for a selected
   M3M set. It produces the calibrated orthophoto before COG publication and public-COG-gated
   STAC registration. Historical ScaleODM deployment resources remain audit evidence only. Map
   ingestion has no API submission route. See [SCALEODM.md](SCALEODM.md).
10. Registrar writes STAC items to pgSTAC and spatial geometry to PostGIS.
11. stac-fastapi, TiTiler, and the frontend expose datasets by block, time, modality, and
    layer.

What happens today:

- `map_ingestion_01_unsorted_intake` scans `_unsorted` as the first production pipeline stage,
  groups upload sets, extracts S3 and filename metadata, records per-file extractor
  requirements for ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio, can optionally persist bounded
  extractor outputs when local files are mounted, optionally parses GPS-bearing sidecar text,
  coarsely classifies media, writes sorting/tagging candidates, and emits structured
  review-queue records for unresolved edge cases. `operator_review_unsorted_intake` does the
  same scan for standalone review, validation, and smoke jobs.
- `standalone_sorted_media_metadata_report` scans every sorted object and records bucket/key
  /URI, size, modified time, ETag, parsed path fields, filename hints, media/sidecar role,
  sidecar links, and optional bounded extractor outputs.
- `standalone_sorted_media_registration` scans `IHV/SORTED/BLOCKS`, groups parent prefixes,
  classifies each group, creates dataset metadata, validates it, writes local catalog records,
  and writes local STAC JSON.

Current limitations:

- Complex M3M folders are still coarse parent-prefix groups. They are not yet split into linked
  RGB still, RGB/video, multispectral source, NDVI/derived raster, and spatial-footprint
  records. New splitting rules should live under `ingestion`.
- Sidecar GPS points and bounded embedded-media GPS samples can now be intersected with typed
  PostGIS block polygons for single-block assignments. Those samples also derive GeoJSON
  `capture_path`, `footprint`, and `spatial_record_candidates` payloads. The live catalog
  writer stores dataset capture paths and footprints in dedicated PostGIS tables when those
  fields are present.

  `common.values.planar_polygon` owns GeoJSON-ordered coordinate bounds.
  `ingestion.spatial.blocks.polygon_lookup` groups those bounds for named-polygon point lookup,
  while `ingestion.spatial.blocks.hit_summaries` owns shared hit counting, ranking, and report
  ordering.

  `ingestion/spatial/footprints/geometry.py` owns segmented convex-footprint construction,
  `ingestion/spatial/footprints/boundary_geometry.py` owns polygon coverage and field
  adjacency, and `ingestion/spatial/footprints/boundary_fit.py` composes the stable fit report.
  `ingestion.spatial.assignment.block_assignment` owns complete assignment with private
  evidence-bound containment and point voting. `ingestion/spatial/assignment/contract.py`
  retains immutable report contracts and serialization.
  `ingestion/spatial/assignment/payload.py` retains shared decision builders. Full default
  media extraction and multi-block split/approval logic still need to be added before broad
  automated sorting/tagging.

- Review is represented as structured JSON queue records, editable review-table decisions, and
  guarded approval/rollback action manifests. A richer user-facing review UI is still pending.

## Ingestion Scaffold

The first ingestion slice lives in [ingestion/](../ingestion/). It has:

- Dataset metadata validation against the fields in [SCHEMA.md](SCHEMA.md). Dataset
  registration and STAC code import `ingestion.catalog.dataset_contracts` directly.

  `source_normalization.py` owns capture-source path normalization, and
  `dataset_review_policy.py` owns review-queue reasons. Operator observations use the
  independent `ingestion.contracts.note_contracts` schema, while `contract_validation.py` owns
  their common required-field, enum, and timestamp checks and `validation.py` owns the shared
  error and clock primitives.

- Raw captures use `IHV/SORTED/BLOCKS/<boundary>/<date>/<source>/<set>/` or the corresponding
  `IHV/SORTED/UGCS/` tree. Processing outputs use the same relative set path under
  `IHV/PUBLISHED/`. Products stay below their capture set in `derivatives/`. Operational intake
  uses `IHV_UPLOAD/_unsorted/`. Existing standalone GIS publications retain
  `IHV/PUBLISHED/COG/GIS/`; that exception does not apply to capture outputs.
- Local JSON persistence for development, split into direct dataset and related-record query
  and write owners plus STAC and event/audit owners.

  `ingestion.catalog.local.store.CatalogStore` composes those owners through `dataset_queries`,
  `dataset_writes`, `related_record_queries`, `related_record_writes`, `stac`, and `audit`
  properties rather than forwarding an aggregate save/load API.

- Local catalog audit history under `logs/catalog_audit.jsonl` and
  `catalog/history/<record_type>/<record_id>.jsonl`, including previous and new state for each
  record mutation.
- Local STAC collection/item JSON and a search command that mirrors the planned stac-fastapi
  query contract.
- An opt-in live catalog backend, `ingestion.catalog.live.catalog.LiveCatalogStore`, that
  exposes the same six typed components, writes dataset rows into PostGIS, mirrors dataset
  `capture_path` and `footprint` GeoJSON into dedicated spatial tables, upserts STAC
  collections/items through pgSTAC, and writes the same append-only audit payloads into
  `gis.map_catalog_audit`. The public collection/item readers retain their distinct pgSTAC SQL
  and key order while sharing one private JSON-cell read lifecycle. Fixture-free owner tests
  guard the aggregate, dataset query/write, and pgSTAC public surfaces. Fake-connection
  integration tests separately cover schema creation, audited SQL, persistence, reads, and
  geometry parameters.
- CLI-equivalent commands for `register`, `assets`, `process`, and `publish`.
- Optional Dagster assets, jobs, and schedules in `ingestion.dagster.dagster_defs`, with the
  PVC report directory and intermediate S3-root policy in
  `ingestion.dagster.config.artifact_config`, shared embedded-GPS environment policy in
  `ingestion.dagster.config.media_environment`, direct sorted-media and unsorted-intake
  defaults in `ingestion.dagster.sorted.media_defaults` and
  `ingestion.dagster.unsorted.media_defaults`, validation/review/smoke defaults in
  `ingestion.dagster.config.operational_config`, job launch config in
  `ingestion.dagster.config.run_config`, one defaults-and-run-config module for each of the
  production, selected sorted-set ODM, selected extractor, and direct-ODM batch jobs
  (`ingestion.dagster.production.config`, `ingestion.dagster.sorted.odm_config`,
  `ingestion.dagster.sorted.extractor_config`, and
  `ingestion.dagster.direct_odm.batch_config`), and direct materialization preview renderers in
  `ingestion.dagster.reports.media_report_previews`,
  `ingestion.dagster.sorted.registration_preview`, and
  `ingestion.dagster.standalone.validation_preview`.
- Fixture datasets in [fixtures/datasets/](fixtures/datasets/) for tests and local smoke runs.

The map ingestion workflow owns the raw-upload intake and sorted registration as separate
stages. New field uploads land under `s3://ihv-cenic/IHV_UPLOAD/_unsorted/`. The unsorted
intake pass runs before sorting, extracts the metadata needed for organization, and proposes
canonical sorted destinations. The report-based `asset-organize` step rewrites ready candidates
to `IHV/SORTED/BLOCKS/...`. Those sorting candidates are the handoff into the guarded
copy/tagging step.

Pipeline details live in [EXTRACTION.md](EXTRACTION.md) and
[CLASSIFICATION.md](CLASSIFICATION.md).

Example local smoke flow:

```bash
python -m ingestion.commands.cli --store-root tmp/map-ingestion register \
  map/fixtures/datasets/i360_h4_20260107.json
python -m ingestion.commands.cli --store-root tmp/map-ingestion process \
  i360-20260107-h4-vid-022 preview
python -m ingestion.commands.cli --store-root tmp/map-ingestion publish \
  i360-20260107-h4-vid-022
python -m ingestion.commands.cli --store-root tmp/map-ingestion search \
  --block-id H4 --modality i360 --processing-state published
```

Local registration writes STAC-like artifacts under
`tmp/map-ingestion/catalog/stac/collections/` and `tmp/map-ingestion/catalog/stac/items/`.
Search returns a STAC FeatureCollection filtered by the same core fields planned for
stac-fastapi: block, bounding box, time range, modality, source, scale, asset class, and
processing state.

For a live catalog smoke run, execute the live backend in a bounded Kubernetes Job. It reads
only the canonical `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and
`POSTGRES_PASSWORD` settings, initializes the `gis.map_catalog_*` tables, writes spatial
geometry fields when present, and uses pgSTAC for collection/item upserts. Do not run this
production backend from a workstation.

```bash
python -m ingestion.commands.cli --store-kind live register \
  map/fixtures/datasets/i360_h4_20260107.json
```

The representative I360 fixture `i360-20260107-h4-vid-022`, drone RGB fixture
`drone-rgb-20260318-p`, and drone multispectral fixture `drone-multispectral-20260318-p` were
registered in the live catalog on June 13, 2026 and verified in both `gis.map_catalog_datasets`
and pgSTAC. The representative sensor time-series fixture `sensor-timeseries-b-north-202604`
was also registered against the live `ihv` InfluxDB bucket and verified through the STAC API
with point geometry.

The Phase 1 foundation was rechecked against the live cluster on August 4, 2026: PostGIS
contains 44 boundaries and 41 sensor points. The July 13 pgSTAC check found 7 collections and 5
items. The capture-path and footprint side tables are present, and tests cover their writers.
They currently contain 0 rows because the registered fixtures do not yet carry those geometry
payloads. The August 4, 2026 refresh populated `record.influx_device_id` on all 41 sensor rows
from the checked-in inventory export. A bounded live InfluxDB query also confirmed current
decoded readings for the four newly reconciled EM500 CO2 devices. The map-facing readings and
time-window query remain Phase 4 work.

Migrate the complete historical GIS snapshot after the live catalog is reachable:

```bash
python -m ingestion.commands.cli --store-kind live migrate-gis-reference \
  --source "gis/maps/IHV-2026-06-24.kmz" \
  --archive-id ihv-2026-06-24
```

This one-time command stores the byte-exact archive, KML, ZIP manifest, every embedded
resource, and normalized 3D placemark features. Normal operations read
`gis.map_catalog_boundaries` and `gis.map_catalog_sensors`. They do not reopen the KMZ.

`ingestion/spatial/gis_reference/archive.py` owns complete archive retention, ZIP manifests and
embedded-resource joins. `ingestion/spatial/gis_reference/kml.py` projects retained KML into
feature hierarchy, identity, normalized geometry and embedded references. Intermediate
projections stay within archive construction. `common.gis.xml_namespaces` supplies local names
shared with GPX parsing, `ingestion/spatial/gis_reference/kml_queries.py` owns document
queries, and `ingestion/spatial/gis_reference/geometry.py` owns recursive geometry conversion
and coordinate counts. Catalog persistence consumes the complete archive result.

`load-boundaries`, `load-sensors`, and `load-probe-depths` are live-catalog commands. Each
requires `--store-kind live` and initializes the PostGIS/pgSTAC backend before it writes. They
do not write to the local JSON catalog. `load-probe-depths` loads the soil probe depth changes
from `sensors/data/probe_depths.json`. See
[Probe Depth History](SCHEMA.md#probe-depth-history).

Load the enriched sensor sheet into PostGIS after copying it into the shared report PVC or when
running locally from the repo root:

```bash
python -m ingestion.commands.cli --store-kind live load-sensors \
  --source "gis/data/IHV Sensors.csv" \
  --influx-device-source "metadata/influxdb device query.csv"
```

This skips rows without usable `PostGIS coords`, excludes the other-location `RS485-LS-US915`
and `WT201-915M` identities by name or DevEUI, and upserts sensor points plus NAVD88
`altitude_asl_m` records into `gis.map_catalog_sensors` with matching audit rows. When the
Influx device export contains a matching `device_name` tag, the loader records
`influx_device_id`, `influx_bucket`, `influx_tags`, `influx_tag_source`, and source references
on the sensor JSON payload.

For a cluster reload, name both files explicitly. The mounted GIS sheet is normally
`/var/lib/map-ingestion/gis/IHV-Sensors.csv`. The Influx inventory export must be mounted or
copied separately before the identity fields can be populated.

The sorted-media S3 scanner runs after the sorter/organizer has placed vineyard media into
`IHV/SORTED/BLOCKS`. It inventories that block-only output prefix and groups objects by their
parent media-set prefix. The non-block `IHV/SORTED/OFFICE` and `IHV/SORTED/CREEK` collections
are sibling roots and are intentionally outside this block metadata scan:

```bash
python -m ingestion.commands.cli scan-s3 \
  --s3-uri s3://ihv-cenic/IHV/SORTED/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --set-limit 25
```

`ingestion.contracts.sorted_media_scan_contracts` owns the canonical source URI and immutable
scan records consumed by configuration, classification, path parsing, and validation.

`ingestion.storage.s3_scanner` alone owns S3 listing, object filtering, grouping, and
scan-result construction, so contract-only consumers do not import the transport stack.

This first scanner pass reports object totals, total bytes, and discovered parent prefixes. The
sorted-path parser then extracts block, capture date, source, and set name fields from prefixes
such as `IHV/SORTED/BLOCKS/H4/2025-10-03/m3m/DJI_.../`. Classification remains a separate step:
the classifier maps sampled object names and parsed source fields to I360 row video, RGB image,
RGB video (including iPhone video and `timelapse` modality), drone multispectral, derived 3D,
or review-needed records. The parser accepts the classifier-selected `asset_class` and
`modality` when building a validated dataset record. IPhone-labelled folders such as `iphone16`
are stored under the normalized `iphone` source, and Sony A7CR labels are stored as `a7cr`.
Matching A7CR `.ARW`/`.HIF` stems remain one logical still capture.

To run a bounded batch registration pass against the sorted prefix:

```bash
python -m ingestion.commands.cli --store-root tmp/map-ingestion ingest-sorted-s3 \
  --s3-uri s3://ihv-cenic/IHV/SORTED/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --max-sets 10
```

The matching Dagster asset is `standalone_sorted_media_registration`, which is materialized by
`standalone_validation_reports_job` as part of the report-local validation catalog. It shares
the canonical `MAP_SORTED_MEDIA_URI` source with sorted-metadata reporting. Set that once for
normal operations, or set the asset `s3_uri` op config for an explicit one-run exception. Do
not use `_test/unsorted_media_report.json` as the map ingestion source of truth. Generate fresh
reports from the sorted and unsorted S3 prefixes instead.

Before sorted registration, run unsorted intake against the upload prefix:

```bash
python -m ingestion.commands.cli unsorted-intake \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/_unsorted/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --max-sets 10 \
  --parse-sidecar-content \
  --boundary-source postgis://gis/map_catalog_boundaries \
  --parse-embedded-gps \
  --max-embedded-gps-files-per-set 1 \
  --embedded-gps-sample-every 5 \
  --embedded-gps-cache-root s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/cache/embedded-gps \
  --set-report-cache-root s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/cache/unsorted-set-reports \
  --output tmp/unsorted-media-intake-report.json
```

`ingestion.intake.unsorted.options` owns the source URI, sorted-prefix defaults, and immutable
extraction/cache settings shared by CLI, Dagster, spatial, and report consumers.
`ingestion.intake.unsorted.report` uses that contract to orchestrate S3 discovery, per-set
assembly, cache reads and writes, and report merging without re-exporting the options surface.

`ingestion.media.media_inspection_options` owns the embedded-GPS, cache, and bounded-extractor
settings inherited by both sorted and unsorted report contracts, including their shared CLI
flags and Dagster mapping. Existing command invocations retain the same defaults. Use
`--extract-embedded-gps-with-sidecars` only when embedded tracks should be inspected even after
sidecar GPS points are found.

Embedded GPS cache lookup precedes extraction. Sorted and unsorted cluster scans have no
media-size exclusion by default. An explicit positive size limit remains available for bounded
manual scans. Photos use header ranges. INSV videos use identity-checked S3 trailer ranges and
sparse staging, returning GPS fields only. Unsupported trailers or absent GPS trigger full-file
extraction. Other video formats still use full files. Videos are staged one at a time,
including fallbacks. Transport failures remain errors, so incomplete reads cannot become cached
no-GPS results.

Exact Nextcloud desktop transfer parts named
`*-chunking-<transfer-id>-<chunk-count>-<chunk-index>` are excluded before unsorted set
assembly. They are transport state rather than media, and their separate six-hour/24-hour
orphan audit is owned by the Mac archive watchdog. That audit checks an aged candidate path,
size, and nanosecond mtime across two scans. All must remain unchanged before the audit
declares it orphaned. The standalone sorted and unsorted Dagster jobs also join the
token-specific S3-server-ordered queue below `IHV_UPLOAD/_coordination/media-inventory.lock.d/`
with the backup uploader. This prevents either report from listing S3 while reconciliation or
upload is in progress. It does not rely on the Ceph unsupported conditional-create behavior.

The matching standalone Dagster asset is `operator_review_unsorted_intake`. The matching
production stage is `map_ingestion_01_unsorted_intake`. Their cluster output paths should live
under `/var/lib/map-ingestion/reports/`, for example
`/var/lib/map-ingestion/reports/unsorted-media-intake-report.json`. For quick inventory-only
passes, leave `parse_sidecar_content` and embedded GPS parsing disabled. Full cluster
extraction runs may enable both sidecar and embedded GPS parsing when they run through Dagster
with the shared report PVC, per-set report cache, and cluster S3 credentials. When
`--boundary-source postgis://gis/map_catalog_boundaries` is enabled, typed current polygons are
queried directly from PostGIS and intersected with parsed sidecar GPS points. Single-block
evidence can produce a `ready` sorting candidate under that block. Missing, outside, or
multi-block evidence remains in `_review`. Embedded GPS parsing localizes sampled media objects
and runs ExifTool for embedded GPS. It feeds those points into the same block-assignment path.
Keep `--max-embedded-gps-files-per-set` small for local runs or one-off bounded validation
until runtime and network costs are clear. Use `--record-extractor-outputs` only when the
report process can see a local or mounted copy of the scanned objects. The path in
`--extractor-local-root` must mirror S3 object keys under that root, for example
`${ROOT}/IHV_UPLOAD/_unsorted/...`. Otherwise extractor records are marked skipped. The same
opt-in flags are available on `metadata-report`, and Dagster exposes matching fields named
`record_extractor_outputs`, `extractor_local_root`, and `max_extractor_output_bytes`.
Environment defaults are `MAP_UNSORTED_RECORD_EXTRACTOR_OUTPUTS`,
`MAP_UNSORTED_EXTRACTOR_LOCAL_ROOT`, `MAP_SORTED_MEDIA_RECORD_EXTRACTOR_OUTPUTS`, and
`MAP_SORTED_MEDIA_EXTRACTOR_LOCAL_ROOT`. The report includes a top-level `review_queue` array
with `missing_timestamp`, `missing_gps`, `block_assignment_pending`,
`ambiguous_block_assignment`, and `unknown_source_type` categories. Use `--max-sets` locally,
or `MAP_UNSORTED_MAX_SETS` / the Dagster run config in cluster, to limit a dry run before
scanning every grouped upload set. A value of `0` in Dagster means all sets.

For one reviewed sorted set without a mounted object root, use `map_sorted_extractor_job`. It
defaults to no selected set and `apply_extraction=false`. With an explicit set path and
`apply_extraction=true`, it excludes `derivatives/`, downloads each source input into
`extractor_s3_temp_root`, removes that temporary file after the external tool exits, and skips
objects above `max_extractor_input_bytes`. Set `max_extractor_media_files` to a positive value
for a bounded live proof before running the full selected set. The job uses its own
`dagster-k8s/config` tag rather than the small generic run-pod limit: the default
`MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE=throughput` requests 16 CPU and 32 GiB, permits 16 CPU
and 64 GiB, and defaults to 16 workers. Use `small` (4 CPU, 8–16 GiB, 4 workers) for a proof or
`large` (32 CPU, 64–128 GiB, 32 workers) for an unusually large selected set. Configure the
same profile on the webserver, daemon, and run launcher before launching a run. Each worker
materializes and removes only its current source object. The Kubernetes Job releases its CPU
and memory allocation as soon as the run exits. The completed Job record remains for the
configured 24-hour TTL.

For the explicitly approved M3M orthomosaic backlog, use `map_direct_odm_batch_job` instead of
the selected-set planning and registration job. Its first launch writes
`direct-odm-batch-approval.json` from the current sorted metadata report, queues every ready
`drone_multispectral` and `drone_rgb_image` M3M set, and explicitly excludes ready
`drone_rgb_video` source sets. It creates one independent source-transfer/ODM sequence per
approved still-image set. The active September batch records limits of six workspaces and four
processors, subject to its shared-scratch reserve and available node resources. Check a later
batch's approval and status before assuming those limits. New direct-ODM work runs in
`ihv-cenic` and uses the shared CephFS scratch claim below. Each entry first copies its
selected source files with a separate low-resource Job. The resource-heavy ODM processor is not
scheduled until that CephFS workspace is ready. The processor selects a profile from the
approved source inventory: compact (`<=512` objects and `<=8 GiB`) uses 8 CPU/96 GiB; balanced
(`<=1200` and `<=16 GiB`) uses 16 CPU/192 GiB; larger or incomplete inventories use 32 CPU/320
GiB. Explicit recovery profiles require separate review. ODM's maximum concurrency equals the
selected CPU tier, and each processor Job has a 48-hour deadline. A separate 1-CPU/2-GiB upload
Job then copies the workspace to S3 and removes it. This releases the processor reservation
during transfer. The three standard tiers cap ODM's host-visible GDAL cache at 4, 8, or 16 GiB,
respectively. Create the scratch claim before submitting a new direct-ODM entry:

```bash
kubectl -n ihv-cenic apply -f map/k8s/direct-odm-scratch.yaml
```

Each later ten-minute Dagster tick advances a completed source-transfer Job to its ODM
processor, then advances the canonical workspace upload through the full-resolution COG Job,
public HTTP range inspection, TiTiler `cog/info`, live source/derived STAC registration, and
durable per-set plan/registration reports. The runner records the canonical Job namespace with
each state transition. COG conversion is an init stage ahead of the uploader. An OOM or
conversion error fails its Job instead of leaving an upload sidecar waiting for an unwritten
status marker. COG conversion uses a bounded eight-thread GDAL profile with a 64-GiB memory
reservation and 8-GiB GDAL cache. Its download and publication adapters reuse `common.s3.uri`
for scheme, bucket, and key normalization, then enforce the map-specific `ihv-cenic` bucket
policy before rendering rclone paths. The runner automatically replaces a failed or missing
workspace-upload or COG Job up to twice. Expensive direct-ODM Jobs remain terminal after a
failure so we must explicitly reapprove their retry within the durable manifest.

We may record `odm_resource_profile: high-memory` on a previously approved entry only after a
confirmed orthophoto OOM with its normal tier. That recovery profile uses 16 CPU/192 GiB,
16-way concurrency, and the same 8-GiB GDAL cache cap. It adds only the memory the renderer
needs, without restoring host-sized caching or the previous 32-way parallelism.

The manifest is the approval boundary. Set `create_approval=true`, `submit=true`,
`store_kind=live`, and an explicit `approved_by` value only for the initial approved launch.
The enabled `map_direct_odm_batch_schedule` then resumes the same manifest with
`create_approval=false` and never discovers or submits newly eligible sets on its own. This
uses the canonical direct Job path only. It does not alter the paused ScaleODM API/Argo
executor, Helm release, or credentials.

New direct-ODM metadata preflights bind an RTK source summary to the selected-source manifest.
RTK solution status and correction age are recorded without requiring source-position approval.
Fixed, float, and unknown solutions can proceed when the other quality checks pass. Observed
position conflicts still hold publication. Absolute accuracy remains unverified. Existing
source reports keep their original bytes and hashes. Registration applies the current review
policy after it verifies those reports. See
[ODM_RTK_GCP_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_RTK_GCP_AUDIT.md)
for the review record and visual-publication decision. Pause the schedule while editing the
durable approval manifest so its next tick does not overwrite our review.

The separate `map_sorted_odm_pipeline_job` also checks the uploaded source summary before its
registration stage opens the catalog. Set `position_review_path` on that stage to a JSON file
with `schema_version=1`, the matching `source_set_id`, and the `position_review` fields in the
position audit when supplying an optional review. An explicit conflict in that review keeps
publication on hold. RTK status alone does not require a review file. This route requires
preflight summary and manifest files at the product's `derivatives/odm/` path.

If an existing intake report already has `extracted_metadata.capture_geometry` but still needs
block and route assignment, run the standalone spatial classifier against the report and the
GIS boundary source:

```bash
python -m ingestion.commands.cli spatial-classify \
  --report tmp/unsorted-media-intake-report.json \
  --boundary-source postgis://gis/map_catalog_boundaries \
  --output tmp/unsorted-media-intake-spatial.json
```

The command writes an augmented intake report with refreshed `spatial_assignment`,
`spatial_record_candidates`, sorting candidates, review queue, and a
`summary.spatial_classification` block. Line-based capture paths also receive a stable
`route_id` such as `<set_id>-capture-path`.

After spatial classification has produced ready candidates, rewrite the report to the canonical
`IHV/SORTED/BLOCKS/...` organization layout:

```bash
python -m ingestion.commands.cli asset-organize \
  --report tmp/unsorted-media-intake-spatial.json \
  --output tmp/unsorted-media-intake-organized.json
```

This command updates ready candidates with `destination_prefix`, `destination_uri`, and
`extracted_metadata.asset_organization` values under
`IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`. It refreshes `summary.asset_organization`
and the review queue, but it does not copy, tag, move, or delete S3 objects.

Once an organized report has ready sorted destinations, plan derivative products for the
supported source classes:

```bash
python -m ingestion.commands.cli derivative-plan \
  --report tmp/unsorted-media-intake-organized.json \
  --output tmp/unsorted-media-intake-derivatives.json
```

This command writes `derivative_jobs` for COGs, NDVI COGs, thumbnails, frame samples, proxy
videos, I360 panoramas, and OpenDroneMap outputs where the source asset class supports them.
Each job records its source prefix, destination prefix, product type, and required processor.
I360 panorama jobs use the `i360_media_sdk` processor contract, record the expected
`stabilized.mp4` plus validation sidecars, and preserve a three-stage execution plan: source
download, Media SDK stitching, and publication. Common dual-lens `_00_`/`_10_` `.insv` tracks
are grouped as one MediaSDK segment before multi-segment sets are concat-copied. For
multispectral source sets, NDVI and other vegetation-index jobs are also mirrored into
`vegetation_index_products` links on the set metadata and registered STAC item properties. The
command is still non-destructive: it plans derivative work but does not run GDAL, ffmpeg, I360
stitching, or OpenDroneMap.

To render runnable Kubernetes Jobs for planned I360 panorama derivatives, first build or select
an immutable image. It must contain the Insta360 Desktop MediaSDK C++ runtime and the
repo-owned `ihv-i360-media-sdk-stitch` adapter. Then write the manifest. The checked-in build
helper stages the Linux SDK zip from the local S3 mount into the temporary Kaniko context. It
stops before the upload when the zip holds no `MediaSDK-*-linux64` tarball. A builder stage
unpacks the MediaSDK deb and installs the system libraries of its `Depends`. Then it compiles
the packaged sample stitcher as `ins_mediasdk_stitcher` with the vendor CMake file. The runtime
stage takes the SDK prefix and the stitcher, and fails when a library of the SDK is missing.
Only `libcuda` and the NVIDIA video libraries may be missing, because the GPU driver mounts
them into each Pod. The helper also stages the shared JSON helper used by attachment
verification and prints the immutable `MAP_I360_STITCH_IMAGE` export:

```bash
eval "$(TAG=20261224-i360-mediasdk-3.2.0 bash map/scripts/build_i360_media_sdk_image_in_k8s.sh)"

python -m ingestion.commands.cli i360-stitch-jobs \
  --report tmp/unsorted-media-intake-derivatives.json \
  --output tmp/i360-stitch-jobs.json \
  --batch-id 20260726-i360-stitch \
  --process-image "$MAP_I360_STITCH_IMAGE" \
  --apply
```

Without `--apply`, the generated manifest is a Kubernetes `List` for review. With `--apply`,
the CLI creates exactly one low-resource source-download Job, waits for it, then creates the
GPU-scheduled Media SDK stitch Job, waits for it, and finally creates the low-resource
publish/cleanup Job. It uses `kubectl create`, so a retry must use a new batch ID instead of
silently treating an old completed Job as a new run. The processor adapter maps to the Desktop
MediaSDK C++ APIs for `SetInputPath`, `SetOutputPath`, `SetOutputSize`, `EnableFlowState`,
`SetStitchType`, `SetSoftwareCodecUsage`, and `EnableH265Encoder`. Ffmpeg is used only to
concat-copy multiple stitched segments into one MP4. Processor Jobs select the MediaSDK
software decode and encode path. The isolated Nautilus GPU allocation does not expose NVENC
video capabilities. The allocated GPU remains dedicated to MediaSDK stitching and rendering.
For a set of up to 2 GiB of source bytes, the stitch Job reserves 8 CPU and 8 GiB of memory. A
larger set, or a row without `source_total_size`, keeps 16 CPU and 96 GiB. The small class is
20% above the 4.9 GiB peak of one 80 MB set, rounded up to 4 GiB. The process script emits
multiple `--input` flags for paired `_00_`/`_10_` raw tracks and asks the adapter to resolve a
2:1 output size from the source stream. Local SDK staging currently starts at
`/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk`. The expected Linux source package is
`/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/Linux_CameraSDK-2.2.4_MediaSDK-3.2.0.zip`. Set
`I360_SDK_ZIP_PATH` to build from another copy. MediaSDK 3.2.0 supports Ubuntu 22.04 with GCC
11 only. Its deb carries its own CUDA 11.7 libraries. Thus the image builds on the CUDA 11.7.1
runtime base of Ubuntu 22.04. A hold in `dev/config/version-holds.json` records that reason.
The deb installs `/opt/MediaSDK-<version>-linux`, and the link `/opt/insta360/mediasdk` names
it. The adapter ends `-model_root_dir` with `/`. Without it, MediaSDK 3.2 skips each model
feature, such as AI stitching. Build the production processor image from the Linux Desktop
MediaSDK package documented by Insta360Develop.

After stitching, the pinned ExifTool release expands the complete Insta360 metadata trailer
from every source file. The processor stores that JSON as deterministic gzip+base64 in
`metadata/stabilized.telemetry-attachment.json`, embeds the same attachment in the MP4 XMP
description, and verifies an exact readback before publication. The validation sidecar reports
which metadata categories were present. A source without GPS does not fabricate coordinates.
Any available GPS, accelerometer, gyroscope, timecode, exposure, or magnetometer fields remain
attached.

The final validation command is `python3 -m ingestion.media.i360_stitch_validation`. It checks
video geometry and attachment source counts, streams the output hash, and writes the validation
manifest. The processor image must include this module; rebuild it before deploying generated
Jobs that use the command.

The processor also calls the MediaSDK public `SetStabDataOutputPath` for every stitched segment
and includes any resulting native stabilization payload in the attachment. MediaSDK 3.2.0
stores that path but never reads it, so it writes no stabilization payload. Thus, the complete
attached raw motion trailer remains the authoritative source of motion data. MediaSDK exposes
no public API or packaged CLI flag for attaching its source metadata directly to an exported
MP4. The native metadata-writer path in Insta360 Studio is private to that application. The
MediaSDK output of each segment goes to `metadata/segment-NNN.mediasdk.log`, and the publish
stage copies it with the JSON metadata. MediaSDK 3.2 prints a Feature Status block there, which
shows whether FlowState ran or the SDK skipped it.

For a deliberately bounded manual proof or retry, an I360 derivative job may include
`source_files`, a list of relative `.insv` paths below its `source_prefix`. The download stage
then fetches only those sources rather than every raw INSV below the prefix.

When a CephFS mount issue is isolated to one worker, `--transfer-node <hostname>` pins only the
source-download and publish Jobs to a known-good Linux node. It does not constrain GPU
scheduling for the MediaSDK stage. On the West claim, the pinned node must be in us-west.

The three stages use the West scratch claim of the direct-ODM Jobs,
`map-direct-odm-scratch-west-v1`, by default. Each stage reads or writes that claim in bulk, so
it must run in us-west. The stages also avoid the nodes of the `dagster-runs` exclusion
profile. The older `map-direct-odm-scratch` claim is in the Pacific Ceph pool. For a bounded
recovery proof, pass `--scratch-claim <existing-rwx-pvc>` (or set
`MAP_I360_STITCH_SCRATCH_CLAIM`) to place every stage in one alternate batch-isolated
workspace. On another claim, the stages prefer us-west. The alternate claim must have enough
free space for the raw source, stitched output, and validation sidecars. Do not mix claims
between stages.

A `Bound` scratch claim is not proof that the next I360 Job can mount it. Before submitting a
new batch, inspect fresh workload events. If `MountDevice` failures occur for more than one
CephFS storage class or volume, do not create another I360 batch and do not treat a
`--transfer-node` pin as a repair. Wait for the cluster operator to restore CSI mount health.
Then confirm a fresh mount before retrying with a new batch ID.

Before registration or processor execution, locate the raw source files, sorted-copy
destinations, and processed-output targets in one storage report:

```bash
python -m ingestion.commands.cli storage-locations \
  --report tmp/unsorted-media-intake-derivatives.json \
  --output tmp/storage-location-report.json
```

The storage-location report contains `raw_files`, `sorted_locations`, and `processed_locations`
sections. It is non-destructive and does not upload or copy objects. The approved copy/tagging
workflow still gates raw source copies, and derivative processors still own writing their
planned output prefixes.

Register ready report sets into the selected catalog store after review, organization, and
optional derivative planning:

```bash
python -m ingestion.commands.cli --store-root tmp/map-ingestion stac-register \
  --report tmp/unsorted-media-intake-derivatives.json \
  --output tmp/stac-registration-report.json
```

For live PostGIS/pgSTAC registration, use the same report with the live store backend:

```bash
python -m ingestion.commands.cli --store-kind live stac-register \
  --report /var/lib/map-ingestion/reports/unsorted-media-intake-derivatives.json \
  --output /var/lib/map-ingestion/reports/stac-registration-report.json
```

The registrar skips non-ready sets and converts ready sets into validated dataset records. It
carries capture geometry, route IDs, and planned derivative job metadata forward, then reuses
the selected catalog components. With `--store-kind live`, the dataset and STAC owners upsert
spatial tables, STAC collections, and STAC items through PostGIS/pgSTAC.

After registration, apply the publish decision for the report. The default mode marks the
registered dataset IDs as `published`, refreshes their STAC items, and makes them visible to
frontend searches that include published data:

```bash
python -m ingestion.commands.cli --store-root tmp/map-ingestion publish-report \
  --report tmp/stac-registration-report.json \
  --output tmp/publish-report.json
```

When frontend features are not ready for a dataset class yet, keep the same registered records
catalog-only and record the decision in catalog audit history:

```bash
python -m ingestion.commands.cli --store-kind live publish-report \
  --report /var/lib/map-ingestion/reports/stac-registration-report.json \
  --catalog-only \
  --output /var/lib/map-ingestion/reports/publish-report.json
```

The publish report defaults to `registered_dataset_ids` from the registration report. Use
`--dataset-id` one or more times to publish or retain a smaller subset.

The Dagster UI can launch `operator_review_unsorted_intake` or
`map_ingestion_01_unsorted_intake` without pasting a run-config YAML block. Both assets ship
with defaults for every config field. The run page also shows a readable preview in
materialization metadata. We can inspect the summary and a few sample sets without opening the
JSON file.

### Running The Validation Reports In Dagster

Use `standalone_validation_reports_job` for the current operator-facing validation path. It is
safe to launch from the Dagster UI. It only scans S3, writes JSON reports to the Dagster PVC,
and writes sorted validation records to a report-local catalog. It does not copy, tag, move, or
delete S3 media.

1. Open the deployed Dagster control plane for `ihv-cenic`. No persistent workstation tunnel is
   supported.
2. In the left navigation, open **Jobs**.
3. Select `standalone_validation_reports_job`.
4. Click **Launchpad**.
5. Leave the generated config unchanged for the full validation run, or edit only these fields
   for a bounded run:
   - `ops.operator_review_unsorted_intake.config.max_sets`
   - `ops.standalone_sorted_media_registration.config.max_sets`
   - `ops.operator_review_unsorted_intake.config.parse_sidecar_content`
   - `ops.operator_review_unsorted_intake.config.record_extractor_outputs`
   - `ops.operator_review_unsorted_intake.config.extractor_local_root`
   - `ops.standalone_sorted_media_metadata_report.config.record_extractor_outputs`
   - `ops.standalone_sorted_media_metadata_report.config.extractor_local_root`
6. Click **Launch Run**.
7. Open the run, then inspect the materialization metadata:
   - `standalone_validation_reports_summary` reads completed report files and the report-local
     catalog into one combined materialization summary. It does not write, copy, tag, move, or
     delete media.
   - `operator_review_unsorted_intake` has the unsorted dry-run `output_path`, JSON summary,
     and readable preview.
   - `standalone_sorted_media_metadata_report` has the sorted metadata `output_path`, JSON
     summary, and readable preview.
   - `standalone_sorted_media_registration` has the report-local catalog root and sorted
     registration counts.

Default output locations for `standalone_validation_reports_job` are:

- `/var/lib/map-ingestion/reports/sorted-media-metadata-report-full.json`
- `/var/lib/map-ingestion/reports/unsorted-media-intake-full.json`
- `/var/lib/map-ingestion/reports/sorted-validation-catalog/`

The full unsorted validation report enables sidecar parsing, GIS block assignment, and one
sampled embedded GPS media file for sets that still have no sidecar GPS points. Embedded media
GPS extraction is capped by `MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS=12` for interactive
review refreshes. Set that cap to `0` only for a deliberate full embedded-GPS pass.

### Running The Cluster Smoke Job In Dagster

Use `standalone_cluster_smoke_job` for a bounded, non-destructive in-cluster validation run
before broader operator runs. The job samples unsorted uploads and writes a smoke review table.
It registers one sorted-media set into a report-local smoke catalog. It runs the production
review-actions workflow with copy/tagging enabled in dry-run mode only. It does not execute S3
copies, tags, moves, deletes, or live PostGIS/pgSTAC writes.

Default smoke limits are intentionally bounded but deep enough to reach current ready M3M
sorting candidates. Thus, the job exercises the copy/tagging dry-run path by default:

- `MAP_CLUSTER_SMOKE_UNSORTED_MAX_SETS=125`
- `MAP_CLUSTER_SMOKE_SORTED_REGISTRATION_MAX_SETS=1`
- `MAP_CLUSTER_SMOKE_APPROVAL_READY_SET_LIMIT=3`
- `MAP_CLUSTER_SMOKE_MAX_COPY_OPERATIONS=10`

Default smoke outputs are:

- `/var/lib/map-ingestion/reports/cluster-smoke-unsorted-intake.json`
- `/var/lib/map-ingestion/reports/cluster-smoke-unsorted-review-table.{md,csv,json}`
- `/var/lib/map-ingestion/reports/cluster-smoke-sorted-catalog/`
- `/var/lib/map-ingestion/reports/cluster-smoke-sorting-approval.json`
- `/var/lib/map-ingestion/reports/cluster-smoke-sorting-copy-report.json`

### Running The Production Reports Job In Dagster

Use `map_ingestion_production_pipeline_job` after review inputs are ready and we want the
report chain to proceed through catalog registration and publish decisions. The job
materializes the ordered production pipeline assets listed below. It does not execute S3
copy/tagging or derivative processors.

Production pipeline sequence in the Dagster asset graph:

1. `map_ingestion_01_unsorted_intake`: use the unsorted intake report as production input.
2. `map_ingestion_02_spatial_classification`: assign blocks, routes, and spatial records.
3. `map_ingestion_03_asset_organization`: write canonical sorted-layout destinations.
4. `map_ingestion_04_derivative_planning`: plan derivative products.
5. `map_ingestion_05_storage_locations`: locate raw, sorted-copy, and processed paths.
6. `map_ingestion_06_stac_registration`: register ready sets in the selected catalog.
7. `map_ingestion_07_publish_decision`: publish registered datasets or record catalog-only
   decisions.
8. `map_ingestion_08_pipeline_summary`: summarize the stage outputs and report paths.

The default config is intentionally conservative:

- `store_kind=local`
- `catalog_only=true`
- `max_register_sets=0`

For live catalog writes, launch the same job with
`ops.map_ingestion_06_stac_registration.config.store_kind=live`. To make successfully
registered datasets visible as `published`, set
`ops.map_ingestion_07_publish_decision.config.catalog_only=false`. Otherwise the job records
catalog-only audit events and leaves dataset states unchanged.

Default production report outputs are:

- `/var/lib/map-ingestion/reports/production-unsorted-intake.json`
- `/var/lib/map-ingestion/reports/production-unsorted-spatial.json`
- `/var/lib/map-ingestion/reports/production-unsorted-organized.json`
- `/var/lib/map-ingestion/reports/production-unsorted-derivatives.json`
- `/var/lib/map-ingestion/reports/production-storage-locations.json`
- `/var/lib/map-ingestion/reports/production-stac-registration.json`
- `/var/lib/map-ingestion/reports/production-publish-report.json`

### Sorting Approval And Rollback Manifests

Reviewed drone routes use `IHV/SORTED/UGCS/<route>/YYYY-MM-DD/source/set/`. Physical blocks
retain `IHV/SORTED/BLOCKS/<block>/YYYY-MM-DD/source/set/`. In the review-action Launchpad,
`route_overrides_json` maps set IDs to reviewed UGCS route IDs. Select the same IDs in
`approve_set_ids` before executing the guarded copy workflow. Route overrides are limited to
M3M and Mini. Conflicting block and route overrides fail before copy planning. Route identity
stays in `route_boundary_id`, with `block_id` unset. Containment or route overlap alone does
not authorize a move. Partial routes and weak matches remain in review until we select their
destination.

OFFICE captures belong in `IHV/SORTED/OFFICE/`, alongside `BLOCKS` and `UGCS`. The pipeline
accepts legacy `BLOCKS/OFFICE` input but writes the top-level OFFICE path.

During approved folder cleanup, delete Finder metadata (`.DS_Store` and AppleDouble `._*`
files). Do not archive these files.

Boundary display labels and folder names share `ingestion/config/boundary_aliases.json`.
Displays use `Big 1` through `Big 4` and readable block names such as `B North`. Paths use
`Big-1` through `Big-4`, `B-North`, `B-South`, `Train-Barn`, and `Triangle-A`. The `Ca-Cc`
alias keeps its hyphen in both forms. Big routes have no intermediate `Still boundary` folder.
Canonical boundary IDs remain unchanged. Review input and archive scans accept display labels,
path aliases, and legacy spellings. Reports and STAC properties expose display aliases
separately.

The deployed sorted scanner uses `MAP_SORTED_MEDIA_URI=s3://ihv-cenic/IHV/SORTED/` to include
both collections. Local CLI defaults still scan `BLOCKS`. Supply the parent `SORTED` URI to
include routes. Sorted mismatch corrections must use the same scan root as their source report.
The deployed correction job shares that environment setting. Nightly reconciliation reads
verified route moves from the copy ledger and places local files in the sibling `UGCS` tree.

Use the unsorted validation report as the source of truth for any future copy/tagging run. The
approval workflow is intentionally separate from the scanner:

1. Regenerate `/var/lib/map-ingestion/reports/unsorted-media-intake-full.json` with
   `standalone_validation_reports_job`, then use `spatial-classify` and `asset-organize` when
   the report needs post-processing before approval.
2. Review `summary`, `review_queue`, `extracted_metadata.spatial_assignment`, and
   `extracted_metadata.capture_geometry` for every proposed ready set.
3. Generate an approval manifest and rollback manifest:

   ```bash
   python -m ingestion.commands.cli sorting-approval-plan \
     --report /var/lib/map-ingestion/reports/unsorted-media-intake-organized.json \
     --output /var/lib/map-ingestion/reports/sorting-approval-manifest.json \
     --rollback-output /var/lib/map-ingestion/reports/sorting-rollback-manifest.json
   ```

4. Leave candidates as `pending` until we explicitly approve the set ID. Narrow approvals can
   be generated with repeated `--approve-set-id <set_id>` flags and `--approved-by <operator>`.
5. A future copy/tagging command must reject any candidate whose `approval.status` is not
   `approved`, verify the recorded source key and ETag, and keep the original unsorted object.
6. If a copied destination needs rollback, use the generated rollback manifest to delete only
   the approved destination copies. The rollback plan never deletes source objects.

`ingestion.sorting.approval.candidates` owns ready-candidate construction and the ordered
approved-status selector reused by approval summaries, rollback planning, review-action copy
requests, and local alignment.

`ingestion.sorting.approval.manifests` owns the inert approval and rollback payload policy.

`ingestion.sorting.approval.workflow` owns report loading and manifest filesystem writes.

### Review Table Artifacts

`operator_review_table` turns the full unsorted intake report into compact operator-facing
artifacts plus an editable decision sheet:

- Markdown: `/var/lib/map-ingestion/reports/unsorted-media-review-table.md`
- CSV: `/var/lib/map-ingestion/reports/unsorted-media-review-table.csv`
- Decisions CSV: `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv`
- JSON: `/var/lib/map-ingestion/reports/unsorted-media-review-table.json`

The Markdown table is surfaced directly in the Dagster materialization metadata as the
`preview` and `review_table` fields. The materialization also exposes `review_csv_path` for the
editable sheet. The table includes priority, set path, asset class, sorting status, review
categories, block evidence, GPS point count, average altitude for drone sets, geometry source,
proposed destination, review reasons, and duplicate-set markers. When a `set_id` appears more
than once, the CSV/JSON rows include the duplicate count, duplicate index, whether all copies
point at the same accepted block, that block ID, its tracked-split/tracked-combination/true-
duplicate classification, and the duplicate relative paths. The Markdown preview shows a
compact `Dupes` column such as `1/2 same block H4`.

Use `operator_review_table_job` when we want to refresh only the unsorted intake report and its
review table from the Dagster UI. `standalone_validation_reports_job` also writes the same
review-table artifacts as part of the broader validation flow.

Review-table and validation runs parse GPS sidecars with an 8 MB default cap
(`MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES`) so complete Mini and M3M `.SRT` telemetry is
included. Some standard DJI sidecars exceed 4 MB. Sorted and unsorted review defaults share
this limit. Their environment overrides remain available. I360 captures usually have no text
sidecar in `_unsorted`, so these jobs also enable embedded media GPS extraction by default. The
extraction covers supported video plus A7CR ARW/HIF, glasses HEIC/HEIF, and other declared
image formats. It also retains Exif capture time and camera make/model. It reuses
`ingestion/sorter` ExifTool behavior and only runs for sets that still have zero parsed sidecar
GPS points. Set `MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET` or
`MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS` to a positive value only for a deliberately
bounded refresh. The deployed full report uses `0` for both. When I360 embedded GPS points are
parsed, the set metadata also records `i360_embedded_metadata` links to the GPS telemetry
records in `metadata/I360_EMBEDDED.csv`. Registration carries the same reference onto dataset
records and STAC item properties. Ready I360 video captures from the same camera folder,
capture date, and assigned block are tagged as one catalog group when adjacent segment start
times are within 15 minutes and the last GPS point of the previous segment is within 75 meters
of the first GPS point of the next segment. This does not merge sorting records or rewrite
sorting destinations. Each segment keeps its own `relative_set_path`, `set_id`, files, and
`sorting_candidate`, while `i360_segment_group` adds the shared catalog group ID and member
order for registration. I360 spatial matching is intentionally field-block only. It excludes
route-boundary polygons before assignment. Small adjacent field-block overlap remains review
evidence rather than a Big-route match. Big-number route boundaries are only eligible for M3M
multispectral sets when the set-level average altitude is greater than 50 m. Relative altitude
is preferred when available. MRK `Ellh` is accepted as the fallback for current M3M route
captures, while MSL, GPS, absolute, and generic altitude tags do not enable Big-number route
boundaries.

`spatial_boundary_labels.py` owns field/route/Big label classification, and
`ingestion/spatial/capture/boundary_policy.py` owns source and altitude applicability.

Review decisions should usually be entered by editing
`/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv`, which contains all
review rows plus editable columns:

- `review_action`: `approve`, `ignore`, `reject`, `set_block`, or `split`. These are the only
  accepted values. Leave the field blank to make no decision for that row.
- `reviewed_block_id`: operator-selected block ID such as `H4`. For `split`, use a comma or
  newline separated block list such as `H4,H5`.
- `reviewed_by`: operator name or email.
- `review_notes`: optional review notes.

Refreshing the review-table job preserves existing decision values by `review_row_id`. Decision
CSV rows without that key are ignored. Retained decision CSVs on the report PVC were migrated
to the canonical key before the legacy path-key fallback was removed. Duplicate `set_id` rows
keep separate decision-sheet rows through their path-qualified `review_row_id` values.

`operator_review_actions_job` imports the editable sheet by default, then writes approval,
rollback, and copy reports to the report PVC. The Dagster Launchpad still has override fields
for small manual adjustments:

Internally, candidate mutation, safe split-child materialization, and top-level decision
routing have separate direct owners. One candidate owner also applies the exact approved-status
gate before summary, copy, rollback, or local-alignment policy. The operator-facing review
contract and report schemas remain shared across the editable sheet and Launchpad inputs.

Local alignment artifacts also keep rendering separate from output effects. The direct shell
owner renders the static dry-run template, escaped approved-move commands, cleanup, inventory,
and conflict summary. The script writer only creates the artifact path and applies executable
permissions. Neither output owner is forwarded through approval-plan assembly.

- `approve_set_ids`: newline or comma separated set IDs to approve.
- `reject_set_ids`: newline or comma separated set IDs to reject.
- `block_overrides_json`: a JSON object mapping set IDs to operator-selected block IDs, for
  example `{"m3m-2026-03-25-dji-001": "H4"}`.
- `trigger_copy_tagging`: build a copy/tagging operation report from approved candidates.
- `execute_copy_tagging`: actually run the guarded S3 copy/tagging operations. Leave this
  disabled for review-only dry runs.
- `trigger_rollback`: build a rollback execution report from the generated rollback manifest.

Approval manifests and copy/move reports also carry the duplicate-set fields. Destination
object tags include the duplicate set ID, index, count, same-block flag, and relation
classification. Thus, moved duplicate sets remain auditable after source cleanup. Copy and
rollback report paths share their stable maximum-operation selection through
`s3_operation_reports`. Each request owner retains its own eligibility and mutation policy.

- `execute_rollback`: delete approved destination copies from the rollback manifest after
  source-object preflight checks. Leave this disabled unless intentionally rolling back a prior
  copy/tagging execution.

Copy/tagging verifies source ETags and refuses mismatched or unsafe existing destinations. It
moves the source only after every selected destination copy for that source succeeds. It only
executes when both `trigger_copy_tagging` and `execute_copy_tagging` are enabled. Rollback
verifies the original source object and ETag, verifies the destination copy exists, and only
deletes destination copies when both `trigger_rollback` and `execute_rollback` are enabled.
Review-action copy Jobs default to four S3 copy workers with adaptive boto3 retries and bounded
request timeouts. Thus, large multipart-copy batches back off when Nautilus S3 returns
throttling or temporary service errors. Override `MAP_REVIEW_ACTION_COPY_WORKERS` only for
small, known-stable batches or after confirming the target endpoint is healthy. Mixed-block
sets can either be kept together with `set_block` or split with `split`. Split decisions now
require a ready route-footprint plan: media files are assigned to exactly one child, complete
sidecars are duplicated to every child, unresolved media blocks execution, and each child
receives a plaintext `_SPLIT SET - from set ..._.txt` marker before any source media moves.

The Dagster UI intentionally exposes a small operator surface:

- `operator_review_table_job`: refresh the unsorted dry-run report and Markdown/CSV /JSON
  review-table artifacts.
- `operator_review_actions_job`: approve, reject, override block assignments, and optionally
  trigger guarded copy/tagging from the review artifacts.
- `operator_sorted_mismatch_corrections_job`: apply approved sorted-media tag mismatch rows by
  relocating sorted set prefixes to the accepted destination. Vineyard blocks resolve below
  `IHV/SORTED/BLOCKS/<block>/`. Reviewed `OFFICE` and `CREEK` destinations resolve below the
  sibling roots `IHV/SORTED/OFFICE/` and `IHV/SORTED/CREEK/`. Conflict backups are written
  outside `BLOCKS/`. The completed `sorted-media-mismatch-apply-report.json` is also published
  to the configured Dagster S3 report root for backup-machine reconciliation. It uses the
  launcher-set `MAP_AWS_CLI`, or `aws` from `PATH` for a local run. It has no per-job
  executable override.
- `standalone_validation_reports_job`: refresh the full sorted and unsorted validation reports,
  report-local sorted catalog, review-table artifacts, and combined summary.
- `standalone_cluster_smoke_job`: run a bounded non-destructive cluster smoke pass across
  unsorted intake, review-table generation, local sorted registration, and copy/tagging dry-run
  reporting.
- `map_ingestion_production_pipeline_job`: run the ordered production asset sequence from
  unsorted intake through publish decision and final summary.
- `map_sorted_odm_pipeline_job`: select one ready sorted M3M RGB or multispectral set, write
  its canonical ODM/COG plan, then register only a publicly verified COG directly from that
  plan. Direct ODM execution is an explicit operator-led Kubernetes Job.
- `map_sorted_extractor_job`: select one source-only sorted set, then explicitly run bounded
  ExifTool/ffprobe/GDAL/Rasterio extraction through temporary S3 downloads.
- `map_direct_odm_batch_job`: persist an explicit M3M still-image approval manifest, download
  each approved source set to shared scratch, and run the pinned ODM 3.6.2 dataset stage with 2
  CPUs and 16 GiB before submitting full-resource processing. The Dagster run worker requests
  one CPU and 4 GiB to coordinate the separate Kubernetes Jobs. The metadata Job writes ODM's
  native `images.json` and a SHA-256 manifest for every source file. The processor checks the
  cache, source bytes, camera pitch, and complete multispectral input families before using the
  metadata. RGB images in a multispectral source hold the combined input; the unmatched images
  receive a separate processing status. Node-local processing downloads its sources again and
  checks them against the same manifest; the shared scratch path keeps its sources. Completed
  CephFS workspaces go to a separate low-resource uploader, then resume through full-resolution
  COG publication, public inspection, TiTiler, and live STAC registration.
- `map_direct_odm_rerun_job`: add a rerun entry of a published direct-ODM set for each request
  of its run config. A request with `map_id` reruns a map of several sets as one processing
  group ([SCALEODM.md](SCALEODM.md)). A refused request does not stop the others, and the run
  fails with each refusal in its metadata. The batch tick runs the entries, and it promotes a
  rerun with `auto_promote: true` after a clean quality review while
  `MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED` is true.
- `map_direct_odm_promote_job`: promote one reviewed rerun, such as a held flagged map, and
  record the promotion on its entry. The batch job and both rerun jobs carry the run tag
  `map/direct-odm-manifest`, and the run coordinator admits one such run at a time.
  [Rerun a published set](SCALEODM.md#rerun-a-published-set)
- `map_orthophoto_visual_review_job`: record our approval or rejection of published
  orthophotos, with the blocks that an approval leaves out. An approved map can be the
  reference of later orthophoto reviews, and a rejected map never is.
  [Validation and limits](ODM_QUALITY.md#validation-and-limits)
- `map_reflectance_scale_job`: scale published single-flight multispectral maps to reflectance
  with their panel factors, register each new COG beside the old one, and list each refused
  map. It reads only until `dry_run` is false. The method is in
  [ODM_QUALITY.md](ODM_QUALITY.md#reflectance-calibration).
- `map_reflectance_verify_job`: check the scaled maps over the vine rows of each block, the
  seams of neighbouring flights, and the survey medians.
- `standalone_sorted_media_metadata_report_job`: refresh only the sorted file-level metadata
  report by discovering sorted sets, extracting each set through the current unsorted intake
  set logic in its own Kubernetes step pod, and merging the partial reports into the standard
  report path. Sorted path-versus-GPS validation remains layered on top. Set
  `MAP_SORTED_MEDIA_SET_POD_CONCURRENCY` or override `execution.config.max_concurrent` to cap
  simultaneous sorted set pods. Unsorted review-table set pods use the matching independent
  `MAP_UNSORTED_MEDIA_*` family. Both jobs can set their own concurrency, backoff, deadline,
  and node-exclusion values without one job inheriting the other environment.

Unsorted and sorted per-set partial reports, embedded GPS caches, and per-set report caches
default to S3 under `s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/`. Override
`MAP_DAGSTER_ARTIFACT_ROOT` to move all intermediate roots together, or use the scoped
`MAP_UNSORTED_*` / `MAP_SORTED_MEDIA_*` cache, partial-root, and final-report variables for one
report type. The lightweight `ingestion.dagster.config.artifact_config` owner supplies this
root to media, validation, and review publishers without importing their workflow defaults.
Review-action publication uses the separate `MAP_OPERATOR_REVIEW_ACTIONS_FINAL_REPORT_ROOT`.
Final operator-facing JSON/CSV/Markdown reports still write to `/var/lib/map-ingestion/reports`
so they remain available through the reports PVC/WebDAV mount. The same owner keeps that
directory as `DAGSTER_REPORT_DIR`, and `dagster_report_path(name)` builds each default report
path below it.

File-backed ingestion reports, approvals, manifests, and summary artifacts are object-shaped
JSON contracts. Their consumers use repository-wide `common.io.json_helpers.load_json_object`,
which rejects array and scalar documents before workflow-specific planning or mutation starts.

Repository-wide `common.s3.cli` owns AWS executable and endpoint selection, captured text
execution, checked object-shaped JSON decoding, and paginated raw-object listing for map, GIS,
sorter, and storage workflows. It uses `MAP_AWS_CLI` when the runtime supplies an explicit
executable. Local commands otherwise resolve `aws` from `PATH`. Dagster run pods set
`MAP_AWS_CLI` in their launcher configuration, so they do not infer an executable from the
Dagster home, virtual environment, or an image-specific path. Consumers apply their own media
and placeholder policy after that shared raw listing. Within map ingestion,
`s3_media_objects.py` owns the normalized object record and listing callback shared by sorted
and unsorted paths. Scanners retain only their source-specific filtering and grouping.

In the asset catalog, the same surfaces are split into explicit groups so `default` does not
look like a safe all-purpose launch point:

- `operator_review`: standalone unsorted intake, review table, and guarded review actions.
- `standalone_sorted_media`: sorted file-level metadata and sorted-media registration.
- `standalone_validation`: combined validation summary.
- `standalone_smoke`: bounded cluster smoke summary.
- `direct_odm_batch`: explicit approved direct-ODM backlog state.
- `production_pipeline`: numbered production pipeline stages.

```bash
python -m ingestion.commands.cli metadata-report \
  --s3-uri s3://ihv-cenic/IHV/SORTED/BLOCKS/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output tmp/sorted-media-metadata-report.json
```

The metadata report scans every sorted object and records S3 object metadata, parsed path
fields, filename-derived hints, media/sidecar roles, sidecar links, and bounded textual sidecar
content metadata when sidecar files are available. It also writes `set_validation` records that
group sorted objects by set prefix, classify each group, and flag sorted groups that need
review because their path metadata or classification confidence does not confirm a clean sorted
assignment. Use `--no-sidecar-content` for a faster inventory-only run.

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
as typed records, links media to available sidecars, processes or records skipped embedded GPS
for eligible image/video files in each sorted set, and records set coordinate summaries. Drone
set metadata includes an `altitude_summary` when DJI sidecars or embedded ExifTool tags expose
altitude, including selected altitude tag/reference counts when known. GPS coordinates and
altitude samples share repository finite-float normalization, while geographic bounds and
tagged-altitude parsing/provenance remain with their ingestion owners. I360 video sets
intentionally omit altitude summaries because they are treated as ground-level captures. The
coordinate summaries preserve `ignored_block_counts` when combined tiny `I`, `H2`, or `H4`
takeoff/landing GPS tails are excluded from block assignment because they are under 1% of the
set valid coordinates. Best-fit evidence reports point-based `identity_confidence` and
`identity_percent` separately from boundary `coverage_completeness`, so a confidently
identified partial route does not look like an uncertain identity. Set-level `set_flags`
identify `no_gps`, `tiny`, and `route_continuation` cases. Tiny detection covers UAV still sets
with no more than two capture groups and two GPS points as well as any parsed video shorter
than 60 seconds, including ground video. Detected continuation members are exempt. After I360,
phone, or glasses source/day/block grouping changes set membership, quality is recomputed from
the final grouped files and grouped spatial point count. A source member without GPS therefore
cannot leave a GPS-backed final group marked `no_gps`. The
`standalone_sorted_media_metadata_report_job` writes per-set partial reports under
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/sorted-media-metadata-set-parts/<run-id>/`
before merging the final report. The parallel merge requires a local `output_path` so it can
write the JSON, CSV, and Markdown companion reports beside it. Set `final_report_root` to an S3
URI to publish the final report and all six companions. An S3 `output_path` fails before
partial reads or report writes, and the operation releases its coordination lock.

A field that is geometrically contained but supported by fewer than half of the capture points
stays in review when a route has at least 75% identity or the footprint has multiple
disconnected GPS segments. The report retains the contained field as low-identity best-fit
evidence but does not suggest or assign it. A separately typed route suggestion is retained
only when that route has a strict GPS-point majority.

When sorted-set GPS points intersect multiple blocks, the report also evaluates whether the
ordered GPS samples look like contiguous block sections instead of a truly mixed set. Clean
sections with repeated/revisited block evidence at or below the 25% overlap threshold get a
`split_candidate` payload in `extracted_metadata` and a `split_candidate` finding in
`set_validation`. `sorted-media-tag-mismatches.*` flattens the proposed split blocks, section
counts, overlap percent, per-section point counts, and a `split_candidate_plan_json` payload
for operator review. Approved split-candidate rows can be applied through
`operator_sorted_mismatch_corrections_job`: the guarded executor copies media into the reviewed
destination folders, including the sibling `OFFICE` and `CREEK` roots when selected, duplicates
complete sidecar files across each split destination, writes and verifies a plaintext split
lineage marker in every child, verifies destination objects, and deletes only source objects
that are not supposed to remain in the original block folder. The report coordinator delegates
the immutable runtime/report envelope to `ingestion.sorting.mismatch.execution_context`,
destination inventory and conflict backups to
`ingestion.sorting.mismatch.destination_preflight`, and the later copy/verify/delete sequence
to `ingestion.sorting.mismatch.execution`. Operation-specific object mutation belongs to
`ingestion.sorting.mismatch.s3_transport`, while common AWS command construction, captured
execution, object-response decoding, and paginated raw listing come from `common.s3.cli`. The
correction transport passes its bounded connect/read timeout options and adds
operation-specific failure context. Destination evidence belongs to
`ingestion.sorting.mismatch.s3_verification`. That sequence is one logical move:
general-purpose S3 has no separate move operation, so both versioned and non-versioned buckets
copy and verify before deleting the source. Versioning makes that deletion recoverable. It does
not change the move mechanics.

Potential sections do not become executable solely from point percentages. Each section gets an
independent route footprint. Its target boundary must be fully contained or its missing
coverage must be proven by a time-adjacent combination candidate. Combination-only rows live in
`sorted-media-set-relations.*`, together with reciprocal `_COMBINED SET - continues ..._.txt`
marker plans and exact relative-path/size duplicate classifications, rather than in
`sorted-media-tag-mismatches.*`.

`ingestion/intake/split_candidates/routes.py` owns those per-section footprint windows and the
disconnected-contained-boundary fallback.

`ingestion/intake/split_candidates/report.py` retains report eligibility and payload
composition.

Time-adjacent UAV fragments with at least 75% point identity to the same UgCS route are
reported as route-continuation candidates when the end-to-start capture gap is at most 30
minutes and every member belongs to the same Pacific-local calendar day. Aware timestamps are
converted to `America/Los_Angeles`. Naive camera metadata and capture-path timestamps are
interpreted as Pacific time, while naive S3 last-modified fallbacks are interpreted as UTC
before conversion. A set whose real capture window crosses Pacific midnight is not eligible.

Known altitude references must agree and mean altitude must stay within 15 metres. Missing
altitude caps confidence at medium, and incompatible altitude prevents the match. Ground
imagery uses timestamp and GPS adjacency only.

Continuation reports retain per-member identity plus combined, summed, and overlapping route
coverage, allowing intentional repeated waypoints to make summed coverage exceed 100% without
corrupting completeness.

Repeated sorted metadata runs avoid redundant extraction work where the sorted inventory is
unchanged. Embedded GPS results are cached by S3 bucket/key/ETag/size under
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/cache/embedded-gps`, and per-set
partial reports are cached by set inventory signature under
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/cache/sorted-set-reports`. The
sorted and unsorted per-set report cache schemas must be bumped whenever matching or report
semantics change, even if object inventories do not. Reusing older semantic output in a fresh
aggregate report is not intentional. Schema-version invalidation forces those set parts to be
rebuilt.

The shared embedded-GPS cache owner delegates S3 objects to a direct transport owner with one
reusable boto3 client, so a set no longer starts an AWS CLI process for every cache GET and
PUT. The cache owner retains identity, metadata envelopes, local JSON persistence, and local/S3
dispatch. The transport owner retains URI validation, streaming reads, writes, client settings,
and S3 error translation. It supplies its cache-specific settings to the same
`common.s3.client` builder used by Field Capture and review actions.

Requests default to 5-second connect and 30-second read timeouts, five adaptive retry attempts,
and a 16-connection pool. Override those bounds with
`MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT`, `MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT`,
`MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS`, `MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS`, and
`MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE` when an alternate S3 endpoint requires different
settings.

Live verification on `Ce/2025-12-15/mini/images` read all 437 cached objects in 55.714 seconds
through one client. Cache-forced Dagster run `75eddd13-c3b9-41f6-a167-63687f896c01` then
rebuilt that 437-file set in a 65-second extraction step and published byte-matching
1,279,083-byte partial and final reports.

Sidecar-backed sets skip embedded GPS downloads by default. Set
`MAP_SORTED_MEDIA_EXTRACT_EMBEDDED_GPS_WITH_SIDECARS=true` or pass
`--extract-embedded-gps-with-sidecars` for an exhaustive embedded pass. M3M multispectral
sibling bands reuse one embedded GPS extraction per capture, and still-image extraction tries a
bounded S3 header range before falling back to a full object download. Within each sorted set,
the selected local range/full downloads are parsed through batched ExifTool calls instead of
one ExifTool process per media file.

`ingestion.sorting.metadata_report.report` owns the full-inventory entrypoint,
`ingestion.sorting.metadata_report.fanout` owns per-set discovery, cache routing, construction,
and merging, and `ingestion.sorting.metadata_report.assembly` owns shared object-to-envelope
assembly.

`ingestion.sorting.metadata_report.options` owns the immutable sorted-report configuration
shared by the CLI, Dagster, inventory, and record assembly.

`ingestion.sorting.set_validation.findings` owns all sorted-set review finding construction,
including cross-set combination and mixed split evidence.
`ingestion.spatial.capture.set_relations` only discovers and annotates those relationships.
`tests/ingestion/sorting/set_validation/test_findings.py` guards that direct policy separately
from full report assembly and mismatch artifact coverage.

`ingestion.intake.unsorted.options` owns the corresponding unsorted source and extraction
contract without importing S3 orchestration. `ingestion.sorting.metadata_report.assembly`
configures shared set inspection directly from native sorted-report settings and preserves
embedded-GPS cache status. It privately adds sorted-path, sidecar, and coordinate evidence
before validation and complete report assembly.

`ingestion.contracts.metadata_file_contracts` owns shared extensions, sidecar-loader typing,
and file role/kind policy without importing extractor execution.

`ingestion.media.metadata_report_files` owns extractor-backed file records and sidecar relation
payloads. The shared intake owns extraction, cache identity, sidecar-skip payloads, and M3M
band reuse.

`ingestion.sorting.metadata_report.merge` owns partial file/set deduplication and the ordered
spatial-relation, combination-lineage, source-grouping, sibling-split, and duplicate-lineage
reconciliation pipeline. It also owns the final versioned source envelope and private aggregate
file/set summaries. Full and per-set workflows share complete reconciliation. One-shot partial
iterables retain their set records through file admission and validation.

`ingestion.contracts.report_sets` owns stable report source, set, path, and filename
projection. Combination and duplicate-lineage owners share its explicit or path-derived
filename contract while retaining their marker and inventory policy. Relative-parent
normalization used by sorted report files, inventories, scanners, and unsorted capture grouping
comes directly from `ingestion.storage.object_grouping`. Focused tests mirror that boundary:
fanout discovery, per-set assembly, wrapper deduplication, and daily i360 grouping stay
separate from direct reconciliation and final payload-summary coverage. Fixture-free owner
tests separately guard the report module surfaces and configured S3 text transport. Builder
integration tests retain report assembly, extraction, CLI output, and preview behavior.

The Dagster UI can launch `standalone_sorted_media_metadata_report_job` without pasting a
run-config YAML block. The job ships with defaults for every config field, and the run page
shows a readable preview in materialization metadata.

The in-cluster Dagster webserver and daemon scaffold is
[dagster.yaml](../ingestion/deploy/dagster/k8s/dagster.yaml). The run-pod health CronJob has a
[separate manifest](../ingestion/deploy/dagster/k8s/dagster-run-pod-health.yaml) and rollout.
On September 23, the webserver, daemon, and Kubernetes run launcher used immutable image
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:8f6f2b848914687e48e49e91b64c297c6f614fee53313f68a06c9f92734c8fa9`.

That digest was published by build Job
`build-ihv-map-dagster-20260923-odm-memory-logging-130607`. Earlier sorted verification run
`90803df5-949b-4897-8456-bfd49fba047a` reached Dagster `SUCCESS`: all 128 Kubernetes Jobs
succeeded, 95 of 100 logical sets are ready, and the only five review findings are intentional
route-continuation candidates. Live unsorted extraction parent
`ac173aec-96cf-4457-85af-c48d0a552ef2` discovered 1,504 raw paths. That is 279 more than the
preceding 1,225-path discovery: 278 glasses paths and one iPhone path.

The earlier 299-path comparison mixed the new raw count with the preceding 1,205 grouped-set
count.

Merge-only recovery `cd6eddb1-c495-401e-baee-6b0c68dc9048` reached Dagster `SUCCESS` and
published the 1,484-set report: 44 ready, 1,440 needing review, 1,197 `no_gps`, eight `tiny`,
28 combination candidates, 42 split candidates, and 13 continuation members across five chains.
Both live reports have zero invalid footprints, zero `no_gps` contradictions, zero
cross-capture-date relations, and zero cross-Pacific-day continuations.

The May 27 Big 4 continuation contains only `M3M/DJI_202605271502_006` and
`M3M/DJI_202605271529_007`: together they cover 55.56% of the route samples with 5.55% overlap.
No other May 27 set covers the remainder. Sets from other Pacific-local capture days are
deliberately excluded. Even their non-match audit union covers only 61.11%, leaving 14 of 36
route samples unseen. Both verification paths use only the pinned image digest and publish
their current reports under
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/`.

Build the packaged Dagster runtime image whenever `ingestion` product code, a Python package, a
system package, or an extractor binary changes. The canonical path is an in-cluster Kaniko +
shared-publisher build through
[build_dagster_image_in_k8s.sh](../ingestion/deploy/dagster/build_dagster_image_in_k8s.sh):

```bash
TAG=20260625-exiftool-1359-cache-bump bash ingestion/deploy/dagster/build_dagster_image_in_k8s.sh
```

Prerequisites for that command:

- `kubectl` must point at a context that can create Jobs in `ihv-cenic`.
- The namespace must contain the `gitlab-registry-push` dockerconfig Secret with push access to
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv`.
- The namespace must contain the `s3-credentials` Secret with write access to
  `s3://ihv-cenic/buildctx/`.
- Local `python3` is required. Local `aws` is optional in the default
  `BUILD_CONTEXT_UPLOAD_MODE=auto` path. When available, the upload helper reads S3 credentials
  from the Kubernetes Secret and uploads the context archive directly to the public NRP S3
  endpoint. Set `BUILD_CONTEXT_UPLOAD_MODE=k8s` to force the in-cluster `upload-buildctx` Job
  instead. That Job receives the archive on stdin through `kubectl attach`.

The image is built from
[Dockerfile.dagster](../ingestion/deploy/dagster/k8s/Dockerfile.dagster) and carries ExifTool,
ffmpeg/ffprobe, GDAL, procps/`ps`, Rasterio, Dagster, dagster-k8s, dagster-postgres,
dagster-webserver, `psycopg2-binary`, checksum-pinned AWS CLI v2, the complete `ingestion`
workspace, shared `common.postgres.json_adapter`, `ihv`, and geographic-distance helpers,
sorter/GIS packages, and immutable dataset fixtures. The runtime owns `/workspace` on
`PYTHONPATH`. Its build smoke-imports the spatial boundary-fit path with bytecode disabled so
the Kaniko new-run snapshot cannot replace the staged source tree with a whiteout layer. The
live catalog requires that packaged adapter owner and driver for every JSON write. It does not
silently send raw Python mappings to Postgres. Product Python and fixtures must not be overlaid
with ConfigMaps: the webserver, daemon, and Kubernetes-launched run pods all execute the exact
source in one image digest.

`../requirements-dagster.txt` is the single exact-version owner for Dagster, dagster-k8s,
dagster-postgres, and dagster-webserver in both the dedicated local environment and runtime
image. The build script copies it into the minimal context. The Dockerfile installs it, runs
`pip check`, and smoke-imports all four packages. Updating this contract affects only a future
image build and rollout. It does not mutate the currently deployed immutable digest.

The build script performs these steps:

1. Creates `map-dagster-context.tgz` with the Dockerfile and each file and folder that
   [dagster-sources.list](../ingestion/deploy/dagster/k8s/dagster-sources.list) names. These
   include each `ingestion` folder except `ingestion/sensors/`, which runs in its own image,
   the GIS packages, fixtures, the pinned requirements, and the shared modules.
   `tests/dev/test_image_source_lists.py` fails when a staged Python file imports a repository
   module that the list leaves out. To add a module from `common/`, `k8s/`, `sensors/`, or
   `storage/` to the image, add its path to that list. A file from another folder also needs
   its own `COPY` line in `Dockerfile.dagster`. `dagster-sources.list` leaves out
   `k8s/config/cluster-node-exclusions.json`. Dagster reads the
   [published registry](../k8s/config/README.md#published-registry) from the read-only
   `ihv-node-exclusions` claim. After the initial volume switch, the next Job placement uses a
   published change without a new image or service restart.
2. Uploads it to `s3://ihv-cenic/buildctx/ihv-map-dagster-<tag>.tgz`.
3. Renders
   [../splat/k8s/jobs/build-train-image.job.yaml](../splat/k8s/jobs/build-train-image.job.yaml)
   as a one-off Kaniko Job named `build-ihv-map-dagster-<tag>-<time>`.
4. Kaniko builds the image from `/workspace/ingestion/deploy/dagster/k8s/Dockerfile.dagster`
   and pushes it to `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster:<tag>`.
5. [../k8s/jobs/wait_job.sh](../k8s/jobs/wait_job.sh) waits for the build Job to complete.
6. The script verifies the pushed manifest and runs the published image in an isolated Job.
   After its sorting imports pass, the script prints immutable `MAP_DAGSTER_IMAGE`, audit-tag
   `MAP_DAGSTER_IMAGE_TAG`, `MAP_DAGSTER_BUILD_JOB`, and `MAP_DAGSTER_VERIFY_JOB` exports.

The isolated check uses `ingestion/deploy/dagster/verify_dagster_image_in_k8s.sh`. Its Pod has
no source mounts and imports the guarded copy owner and receipt module from the published
image. This checks the final image even when the build context exposes files omitted by `COPY`.

For a build where we want to keep the emitted variables in the current shell, run:

```bash
eval "$(TAG=20260625-exiftool-1359-cache-bump bash ingestion/deploy/dagster/build_dagster_image_in_k8s.sh)"
kubectl -n ihv-cenic get job "$MAP_DAGSTER_BUILD_JOB"
```

The builder performs the registry verification automatically. To inspect the mutable audit tag
again before rollout:

```bash
./.venv/bin/python -m k8s.dev.gitlab_registry_v2_probe \
  --registry-repo ihv-cenic1/ihv/ihv-map-dagster \
  --tag "${MAP_DAGSTER_IMAGE_TAG##*:}" \
  --layer-limit 0
```

Known successful evidence:

- `TAG=20260925-sorted-contamination-b0fa796` published digest
  `sha256:fe871f5e9f17e2611d21dca2622bb84bdc1051034bbda19ff43fc358f21cc854`. A second isolated
  Job completed the detector check after the first Job stalled on its node. The West v2 run
  launcher, daemon, and webserver now use this digest. Both Deployments are ready, and the
  webserver returned HTTP 200. See
  [SORTED_SET_DETECTOR_ROLLOUT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/SORTED_SET_DETECTOR_ROLLOUT.md).
- `TAG=20260924-odm-source-links-94def5b` passed the published-image check. Its immutable
  digest `sha256:b7240483658060cc97f3de99c25da15defd4b0670b9d2bbfe7538237f83a9d7f` is live on
  the West v2 run launcher, daemon, and webserver. Both Deployments became ready, the webserver
  returned HTTP 200, and the deployed daemon resolved nine historical product lineages while
  rejecting nine virtual group sources.
- `TAG=20260924-odm-families-41f3a86` passed the published-image check. Its immutable digest
  `sha256:68f55a8d11bc983d18e43ab656d8344d0ecf9dd275a565ae0c207267afa3c853` is live on the West
  v2 run launcher, daemon, and webserver. Both Deployments became ready, the webserver returned
  HTTP 200, and the deployed daemon admitted spectral-only input while holding paired RGB input
  in a representative metadata check.
- `TAG=20260924-odm-geometry-driver-24c7ba3` passed the build's PostgreSQL driver check and
  published-image verification. Its immutable digest
  `sha256:e1aebc83e900de16f623d835c4f408de13dd4cace0bbbf311b9843a273d316de` previously ran on
  the West v2 run launcher, daemon, and webserver. Both Pods became ready; the webserver
  returned HTTP 200, and the deployed guard import and representative check passed.
- `TAG=20260611-extractors` built and pushed as
  `build-ihv-map-dagster-20260611-extractors-231706`, then rolled out to the webserver and
  daemon.
- `TAG=20260611-k8s-run-launcher` is present in the GitLab registry and was the first live
  image in [dagster.yaml](../ingestion/deploy/dagster/k8s/dagster.yaml) for the webserver,
  daemon, and Dagster run launcher.
- `TAG=20260622-sorted-set-pods-ps` built and pushed as
  `build-ihv-map-dagster-20260622-sorted-set-pods-ps-201255`, then rolled out to the webserver,
  daemon, and Dagster run launcher. The live webserver reports `/usr/bin/ps`, the `k8s`
  executor for `standalone_sorted_media_metadata_report_job`, and
  `MAP_SORTED_MEDIA_SET_POD_CONCURRENCY=12`.
- `TAG=20260625-exiftool-1359-cache-bump` pinned upstream ExifTool 13.59, rolled out to the
  webserver, daemon, and Dagster run launcher, and invalidated embedded GPS/report caches for
  expanded I360 telemetry extraction.

After the image exists, set its immutable digest in
[dagster.yaml](../ingestion/deploy/dagster/k8s/dagster.yaml), in the run launcher `job_image`
and in both Deployments. No build context holds that file, so the pin commit rebuilds no image.
Review the live diff before a full apply. For an image-only runtime update, patch the two
Deployment images and the run launcher's `job_image` directly. The health CronJob uses a
separate operations image. Review and apply its manifest on its own schedule.

```bash
kubectl -n ihv-cenic diff -f ingestion/deploy/dagster/k8s/dagster.yaml
kubectl -n ihv-cenic apply -f ingestion/deploy/dagster/k8s/dagster.yaml
kubectl -n ihv-cenic rollout status deploy/map-dagster-webserver
kubectl -n ihv-cenic rollout status deploy/map-dagster-daemon
```

When health scripts change, use the `operations` image receipt from
[GitLab CI](../k8s/README.md#review-image-pipeline). Pin its `immutable_image` in
`ingestion/deploy/dagster/k8s/dagster-run-pod-health.yaml`. Review the diff and apply that
manifest.

The daemon evaluates the schedules defined in `ingestion.dagster.dagster_defs`: the full sorted
metadata report refreshes nightly at `03:00 UTC`, and the full unsorted intake report refreshes
nightly at `04:00 UTC`. These are inventory/report refreshes rather than event-driven S3
notifications, and they do not perform automatic S3 copy/tagging or derivative processing.
Dagster uses `dagster_k8s.launcher.K8sRunLauncher`, so scheduled and UI-launched runs execute
as separate Kubernetes Jobs labeled `app=map-dagster-run`. Keep the daemon at one replica.
Horizontal run isolation comes from the per-run Jobs, not daemon replicas. Run-launcher Jobs
set `backoff_limit=2` and `active_deadline_seconds=43200` so Kubernetes can retry transient
startup failures and give large S3 review-action runs enough time to finish while still
eventually failing a pod that never completes.

The `map-dagster-run-pod-health` CronJob checks those `app=map-dagster-run` pods every 10
minutes for permanent image-pull, invalid-image, container-create, crash-loop, unknown, and
concretely failed pending states. Generic capacity queueing and registry/network errors such as
HTTP 503 or a kubelet pull request ending in `context canceled` remain Kubernetes retry
concerns. The checker does not page while those conditions remain recoverable.

When it finds a stuck pod, it bulk-reads current Kubernetes Warning events and includes the
latest matching reason and message, so a scheduled Pod blocked before container startup reports
`FailedMount` or another concrete kubelet cause instead of generic `Pending`. It exits nonzero
through the shared failure-logging wrapper, which persists S3 diagnostics and sends the
optional SMTP alert from `jhub-hub-restart-email`. Its pod-failure policy ignores exit `255`
and Kubernetes `DisruptionTarget` failures so isolated node or container-runtime loss gets a
replacement pod, while a real checker exit remains visible to the CronJob controller.

Diagnostic capture keeps the concrete checker pod identity, but SMTP transition state uses the
stable `cronjob/map-dagster-run-pod-health` identity and persists on that CronJob
`ihv-cenic.org/failure-alert-state` annotation. The narrowly bound
`map-dagster-health-alert-state` Role permits only the `map-dagster` service account to get and
patch that one CronJob. Consequently, continuing failures still produce a failed checker Job
and fresh S3 diagnostics every ten minutes without resending the same failure email.

A later successful check records the return to OK so a new incident can alert. The probe
excludes terminal `Succeeded` and `Failed` pod phases before downloading pod JSON so retained
Dagster history does not turn the health check into a large completed-pod scan.

`ingestion/dagster/health/check_run_pods.sh` owns service-account kubeconfig, bounded `kubectl`
retries, and temporary payload files.

`ingestion/dagster/health/run_pod_freshness.py` owns scheduled-run and token-age classification
plus their shared CLI dispatch lifecycle.

`ingestion/dagster/health/run_pod_health.py` owns pure pod/event analysis.

`ingestion/dagster/health/run_pod_health_cli.py` owns payload loading, deterministic
diagnostics, and process status. The operations image contains all four files under
`/map-health`.

The health CronJob uses replacement concurrency, so a pod left terminating on an unreachable
node cannot block every later ten-minute check. It excludes the Chase node already omitted by
Dagster run pods plus both Great Plains Cisco nodes after observed kubelet, container-runtime,
startup, and terminal-phase failures.

Before configuring `kubectl`, the checker reads the controller-assigned Job name from the pod
label and skips invocations older than its four-minute execution cutoff. It then decodes the
projected service-account token and skips API access when that token is expired or more than
five minutes old. The schedule guard expires before the Job five-minute active deadline and is
the authoritative check for a delayed terminating pod because Kubernetes can project a newly
issued token whose binding is already revoked. Token issue time alone cannot identify that
state.

Obsolete invocations are skipped rather than reported as RBAC failures, the next scheduled
replacement performs the real check, and credential failures from a current invocation remain
actionable.

Dagster run monitoring polls every 60 seconds and uses a 43,500-second start timeout, slightly
longer than the 43,200-second active deadline of the launcher Job. This reconciles a terminated
or expired Kubernetes Job into a terminal Dagster run instead of leaving a stale `STARTING`
record. The scheduled direct-ODM batch also returns a `SkipReason` while any prior direct-ODM
run is nonterminal, preventing a storage incident from accumulating overlapping 12-hour
launcher Jobs.

The sorted metadata report job also uses the Dagster Kubernetes step executor. The discover and
merge steps run as normal step pods, while each dynamic `sorted_metadata_extract_set[...]` step
handles exactly one sorted set path. The per-run cap defaults to `12` via
`MAP_SORTED_MEDIA_SET_POD_CONCURRENCY`. Lower it if the cluster is memory constrained or raise
it when the namespace has enough spare CPU and memory. Each step Job also gets
`MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT=2` by default so transient node loss or eviction can
recreate that set pod before Dagster marks the step failed. `MAP_SORTED_MEDIA_STEP_AVOID_NODES`
accepts a comma-separated list of Kubernetes node hostnames that should be added to a `NotIn`
node-affinity rule for sorted extraction steps, and
`MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS` sets a finite pod lifetime so a step stuck
in startup or CephFS disk sleep can be failed by Kubernetes and retried by the Job controller.

The live sorted-report launcher uses a 14400-second default to accommodate the largest current
unsorted-intake metadata sets.

Unsorted review-table extraction independently uses `MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY`,
`MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT`, `MAP_UNSORTED_MEDIA_STEP_AVOID_NODES`, and
`MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS`. The live manifest declares the same
values for both jobs, but we can tune either job without an inherited configuration.

The `ingestion/dagster/reports/parallel_report_sets.py` owner shares only dynamic set mapping,
run-isolated partial artifact paths, persistence, and lifecycle logging. The sorted and
unsorted adapters retain their separate config, options, discovery, report-building, merge, and
publication policy.

The executor health adapter treats only terminal Kubernetes `Failed` or `FailureTarget` Job
conditions as step failure. A failed pod count by itself is not terminal because the Job
controller may still create a replacement within `backoffLimit`. A Job that completes after one
failed pod remains successful.

The adapter also checks for pre-start mount failures every executor health pass, normally every
20 seconds. A Pending pod becomes eligible for replacement after five minutes if its events
report `FailedMount` or `FailedAttachVolume`. It must belong to that step Job, have no started
container, and have no completed container sandbox. Deletion uses the observed UID and resource
version. A changed or absent pod is left for the next check. Kubernetes counts the deleted
attempt against the existing `backoffLimit`, which allows two retries in production.

This startup limit does not reduce the four-hour runtime limit for active workers. A permanent
mount failure exhausts retries instead of holding every worker slot until the parent deadline.
Replacement does not guarantee placement on a different node. Ceph repair remains a cluster
operation if retries cannot mount the volume.

Keep bad-node exclusions on both the run-worker and step affinity lists because Kubernetes
evaluates separate `nodeSelectorTerms` as alternatives.

The `map-dagster-run-launcher` Role grants pod delete only for core `pods`, while keeping
`pods/log` and `events` read-only. the Dagster Kubernetes step executor needs that pod delete
permission to clean up failed step pods after parent run failures or admission errors.

Dynamic step pods still depend on shared Dagster local artifact storage because discovery
outputs are loaded by later extraction pods.
[dagster.yaml](../ingestion/deploy/dagster/k8s/dagster.yaml) sets `local_artifact_storage` to
`/var/lib/map-ingestion/dagster-storage` on the `map-dagster-data-west-v1` West CephFS PVC. Do
not move it back to the default `/dagster-home/storage` emptyDir path unless the job stops
using dynamic cross-pod inputs. The write-heavy report partials and metadata caches use the S3
artifact root described above, leaving Dagster step outputs as the remaining PVC-backed
intermediate artifact class.

Live run `2f7ab523-8284-481c-a863-78c7ed7c42f1` verified the fan-out path: discovery found 37
sorted media sets, the first extraction batch launched 12 simultaneous
`sorted_metadata_extract_set[...]` jobs, and partial reports began writing under
`/var/lib/map-ingestion/reports/sorted-media-metadata-set-parts/2f7ab523-8284-481c-a863-78c7ed7c42f1/`.

A June 23, 2026 in-cluster A/B benchmark from the Dagster image compared the current
`map-dagster-data-v5` PVC with S3 from the same pod. Writing 1,000 small JSON files took
140.816 seconds on the PVC and 34.423 seconds through S3, while three 250 MiB JSON writes were
similar at 7.373 seconds on PVC and 6.855 seconds on S3. That benchmark is why partial-output
and cache roots moved to S3 first while final reports remain on the PVC.

The June 11, 2026 launcher smoke run `10ac2092-ddad-4b04-89e8-13d0151107de` completed as
`job/dagster-run-10ac2092-ddad-4b04-89e8-13d0151107de` and wrote
`/var/lib/map-ingestion/reports/k8s-run-launcher-smoke.json`.

The Dagster pods also mount the minimal `scripts` package because the ingestion store reuses
`common/io/json_helpers.py` for local JSON persistence.

The webserver, daemon, and run pods store Dagster run/event/schedule metadata in `map-postgis`
through `dagster-postgres`. Runtime dependencies come from the packaged image and its
`/opt/map-dagster-venv` virtual environment. The webserver and daemon use disposable local
scratch storage. Both services and the run launcher require the separate registry claim at
`/etc/ihv/node-exclusions`. Check that claim and shared storage if the mount blocks startup.
Run workers and WebDAV use the `map-dagster-data-west-v1` ReadWriteMany `rook-cephfs` PVC and
its restored `map-ingestion-west` directory. Central v6 is available as a verified S3 archive
for [later reconciliation](TODO.md). The direct-ODM approval was recovered from Pacific
storage, and its live catalog was intact. A normal batch run succeeded on West with all
candidate records unchanged. Its schedule is running again. See the
[West recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-startup-isolation.md#west-worker-recovery-during-central-maintenance).

The [restart CronJob](../ingestion/deploy/dagster/k8s/dagster-restart.yaml) validates the
`Recreate` strategy on both deployments. It restarts the webserver and waits for readiness
before restarting the daemon. It skips deployments with zero desired replicas and never changes
replica counts. A timeout stops the Job without leaving a deployment scaled to zero. Kubernetes
continues the requested rollout after the Job exits. The Job does not retry. Hostname placement
changes require a separate assessment of current node constraints.

If we need to inspect Dagster definitions from inside a pod, use
`/opt/map-dagster-venv/bin/python` rather than system `python`.

The original `map-dagster-data`, intermediate `map-dagster-data-v2`, and stale
`map-dagster-data-v3` claims were removed from the live namespace on June 15, 2026 after
important report and Dagster metadata paths were archived under
`/var/lib/map-ingestion/_legacy-pvc-backup/20260615T221243Z/` on the Pacific recovery claim
`map-dagster-data-v5`. On November 27 a read-only check found nine archive files under the
claim's `map-ingestion` subdirectory and hashed one complete file. A direct ODM batch passed on
`map-dagster-data-west-v1`. The WebDAV copy of the current report matched the bytes on that
West claim. See the
[archive and West runtime checks](../tmp/tasks/dev/pacific-dagster-v5-readonly-2141-Wl9wWe/README.md).
The Pacific v5 claim was deleted on December 11. On December 12 we compared its partial S3
archive set and the Central v6 archive with West. West holds every archived run record, and the
archives alone keep the older reports and step outputs. See the
[comparison](../tmp/tasks/map/dagster-history-reconcile-1212/README.md).

Use in-cluster run status, logs, and report artifacts for production Dagster operations. Do not
restore a workstation supervisor or a detached port-forward.

## PostGIS and pgSTAC

The local scaffold in [docker-compose.yml](deployment/docker-compose.yml) is manual-only and
runs:

- `postgis/postgis:18-3.6-alpine` with database and user `ihv-cenic`
- `python:3.14.7-slim-trixie` as a one-shot migration service that installs
  `pypgstac[psycopg]==0.10.0`
- `ghcr.io/stac-utils/stac-fastapi-pgstac:7.1.0` at the pinned digest on
  <http://localhost:8080>

Both recipes use [the shared migration script](scripts/pgstac_migrate.py). It drains queued
maintenance through a fresh administrative connection after the schema transaction commits. A
final version and empty-queue check makes incomplete maintenance fail. An init container copies
the script from the pinned `ihv-operations` image. When the script changes, pin the
`immutable_image` from the `operations`
[GitLab CI receipt](../k8s/README.md#review-image-pipeline) in the migration Job. The migration
Job has a ten-minute deadline and cannot restart or retry. Its connection uses verified TLS and
the existing namespace owner credential. Retain a verified recovery copy before each production
migration.

The Compose ports are explicitly bound to `127.0.0.1`. This manual scaffold is intended for
local development and does not publish PostGIS or STAC on non-local host interfaces.

```bash
cd map
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
docker compose -f deployment/docker-compose.yml up -d postgis
docker compose -f deployment/docker-compose.yml run --rm pgstac-migrate
docker compose -f deployment/docker-compose.yml up -d stac-api
unset POSTGRES_PASSWORD
```

Stop local containers when finished:

```bash
docker compose -f deployment/docker-compose.yml down
```

The live Kubernetes stack is [k8s/postgis-pgstac/](k8s/postgis-pgstac/). Create the
`map-postgis-credentials` owner Secret from a password held outside the repository first. Then
run the read-role reconciler: it creates runtime-only QGIS and pgSTAC credentials when absent,
keeps existing credentials unchanged, grants QGIS only `SELECT` on `gis`, and grants the API
the pgSTAC built-in `pgstac_read` role. The manifest routes the `map-postgis` Service to the
CNPG writer and runs the pgSTAC migration as a Job. It exposes stac-fastapi through the
`map-stac-api` ClusterIP Service with the dedicated pgSTAC read credential.

These scaffold commands are for new installs. Existing migration Job templates are immutable.
Production upgrades require verified backup, guarded migration, and coordinated API acceptance.
See the
[October 10 upgrade record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-stac-latest-qualification-2026-10-10.md).

```bash
python3 -m k8s.dev.apply_committed apply map/k8s/postgis-readonly-roles
python3 -m k8s.dev.apply_committed apply map/k8s/postgis-pgstac
kubectl -n ihv-cenic logs job/map-pgstac-migrate
```

The role Job generates missing passwords and patches only the two named Secrets inside the
cluster before reconciling the database roles. See [QGIS.md](QGIS.md) for the sole foreground
desktop PostGIS exception and the public native STAC connection.

The live `map-stac-api` service was reconfirmed on June 13, 2026: the service root,
`/collections`, and the registered
`/collections/ihv-i360-row-video/items/i360-20260107-h4-vid-022` item all returned HTTP 200
from inside the cluster. A live `/search` POST with collection, bbox, datetime, `ihv:block_id`,
`ihv:modality`, and `ihv:processing_state` filters returned the same I360 item. The migration
Job was rerun on August 17, 2026. `pgstac.get_version()` returned `0.9.12`, both database and
API workloads were ready, and an in-cluster `/collections` request returned all seven retained
collections after the migration.

On October 10, the live stack upgrades to STAC backend 7.1.0, core API 7.0.0, and PgSTAC
0.10.0. Full native pagination preserves all seven collections and 212 items. TLS, read-role,
standby replay, and database-backed readiness controls pass. The complete schema backup retains
owners and grants in encrypted, versioned private East storage. It uses the existing recovery
identity. PostGIS core, topology, and Tiger SQL definitions now match the 3.6.4 libraries in
both the application and template databases. A complete affected-scope backup and restored
old-definition rehearsal qualify that patch. Both standbys replay it, and native consumer
checks pass. PostgreSQL 18.6 and the production `en_US.utf8` locale remain unchanged. Complete
shared-database recovery remains a separate task. See the
[PostGIS record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-postgis-extension-rehearsal-2026-10-10.md)
and the
[upgrade record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-stac-latest-qualification-2026-10-10.md).

Dagster sorted-media registration remains report-local by default. To deliberately write live
catalog records, set the asset config `store_kind: live` or
`MAP_REGISTER_SORTED_MEDIA_STORE_KIND=live`. Leave it as `local` for validation/report runs.

## Source Boundaries

Map planning should reuse existing project assets instead of defining parallel sources:

- GIS block boundaries from `gis/`
- current standalone sorter behavior from `ingestion/sorter/`, used as an operational
  comparison source while map-owned `ingestion` modules become the reusable API
- field data availability from the `storage/` local -> S3 -> CephFS flow
- notebooks and experiments from `notebooks/`
- retrieval/indexing concepts from the standalone `../mcp/` repository where map search needs
  overlap

Keep this README as the map planning entrypoint. Put detailed product behavior in `MAP.md`,
asset provenance in `ASSET_SOURCES.md`, schema decisions in `SCHEMA.md`, and implementation
tasks in `TODO.md`.

### Report admission before Kubernetes launch

`MediaReportRunCoordinator` keeps the sorted metadata and unsorted review-table jobs in
`QUEUED` while the shared inventory is busy. `media_report_queue_sensor` polls their durable S3
tickets before opening the Dagster concurrency gate. The queue wait has a 24-hour limit. It
consumes neither the 12-hour run deadline nor the four-hour processing-pod deadline. Manual
launches and reexecutions use the same admission gate. Other jobs use the ordinary Dagster
queue without the inventory gate.

After admission, a report has at most one hour to start processing. The start deadline is
shorter when the ticket has less than thirteen hours left. The sensor fails an admitted run
that remains queued past this deadline. The worker also checks the deadline, so a delayed
launch cannot bypass the timeout. This deadline applies to new admissions. Runs already in
processing keep their existing processing limit.

Each admitted report validates its ticket before reading media. A missing, foreign, or nearly
expired ticket fails before extraction. Final publication releases the ticket. Failed run
cleanup requires terminal Kubernetes Jobs and pods before release. The ticket has a 37-hour
fallback expiry that covers both queue waiting and the processing lease.

### Intake support folders

Automatic intake excludes `M3M/MISC/` and `I360/9 Jun data/MISC/`, including their children.
These camera support folders remain in storage but do not create capture review rows or
extraction jobs. The manual `NO_GPS/` backlog also stays outside automatic intake.

Direct ODM batches can include `source_inputs` for reviewed same-day photo groups. Each input
retains its dataset ID, source prefix, and capture date. Downloads reject cross-date folders
and colliding image names. Original folders remain intact. Derived records retain contributing
sources and capture coverage estimates; those estimates do not prove the final raster's
coverage. Video coverage does not establish multispectral coverage. Canonical sorted UgCS
inputs publish under `IHV/PUBLISHED/UGCS/`. The frontend follows STAC continuation tokens
through the public proxy so catalogs larger than 100 records remain visible.

A coverage group does not create an ODM processing group. Approve compatible same-day
`source_inputs` to reconstruct their photos together in one ODM run. Check contiguous scans for
contributions even when one set already meets the coverage threshold. The imagery menu uses
route IDs and approved boundary associations, including combined labels for mosaics that span
boundaries. Proposed associations do not change these labels.

When a capture date already has a product for each Big, do not build a separate combined
product of those Bigs. We set this rule on December 7, 2026. One product can still span several
Bigs when one capture or one approved same-day group covers them in a single ODM run.

For `root_native_only` downloads, an approval can list exact `excluded_native_image_names`. The
download stage removes these files from its scratch copy before checking the selected image
count. Source files remain intact. This supports reviewed exclusions such as M3M multispectral
preview JPEGs while retaining the native RGB and four spectral-band captures. The transfer
owner passes `--max-depth 1` to each root-scoped rclone copy. A same-day group uses the limit
for every physical source folder. Nested files from another capture date stay in the source
archive and do not enter ODM scratch. A real rclone regression checks the group copy and the
expected native image count. The older acceptance controller mounts a temporary transfer
overlay. Do not reuse that controller until it runs an image with the tested transfer owner and
no overlay mount.

On September 27, no `ortho-completion-controller` Job was active. The latest retained Job,
`ortho-completion-controller-v23-20260923`, reached `BackoffLimitExceeded` on September 24. Its
Pod was no longer present for a log read. Its durable approval is terminal: 50 completed, nine
failed, and three excluded entries, with nothing queued or active. The controller script exits
nonzero when failed entries remain, and the Job has `backoffLimit: 0`. Do not restart v23 as a
queue recovery. The retained v16 ConfigMap still holds the temporary transfer module, but this
is historical configuration, not an active controller. For any new approved batch, use a
current image with the tested root-depth owner and omit the overlay mount. Verify the
source/scratch boundary on that new run. See
[ORIENTATION_SOURCE_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md)
for the failed-entry disposition.

### Capture Sources gallery

The Imagery menu's **Sources** button opens `/sources/`. The gallery shows one GPS plot per
physical M3M, Mini, or i360 capture. Filters select the source, inventory state, GPS status,
assigned block, inclusive capture-date range, or search text. Search ignores case and repeated
spaces, treats path separators as spaces, and requires every word. Block choices come from
explicit sorted BLOCKS assignments, including each block in a composite assignment. Unknown
dates remain visible until a date filter is set. The page checks for updates each minute and
retains the filters.

Sorted and unsorted metadata steps publish each capture after saving its report. Complete
reports at the canonical inventory root also remove stale entries. Scoped reports retain other
entries. Observation timestamps preserve newer results when an older refresh finishes late.
File tracks stay separate. A single GPS position stays a point. Plots show current PostGIS
boundaries and stored folder labels. They do not approve assignments or group capture dates. If
an M3M folder contains a nested DJI capture from another date, intake scopes GPS extraction and
gallery tracks to each capture date. Sorted validation flags the nested folder for physical
separation. The August 7 files once nested under an August 4 folder were identical to files in
the already registered standalone August 7 set, so the misplaced copies were retired.

`MAP_CAPTURE_GALLERY_URI` enables publication. The cluster uses
`s3://ihv-cenic/IHV/PUBLISHED/SOURCES`. Immutable PNGs are uploaded before the manifest
changes. A Postgres advisory lock serializes manifest updates across pods. Failed publication
fails the metadata step so its retry can finish the update. The webapp proxies this public
prefix through `/sources/data/` with read-only access. The source reports and extraction caches
remain separate.

For bounded delivery diagnostics, run this command from the repository root:

```bash
python3 -m map.scripts.check_gallery_delivery > tmp/gallery-delivery.json
```

The collector checks the page, script, proxied manifest and direct S3 manifest separately. Each
worker has a six-second total deadline and reads at most 4 MiB. The report retains HTTP status,
MIME type, latency, byte count, hashes and manifest counts. It saves no response body, source
values or raw error text. A failing endpoint does not prevent later checks. Exit status one
means at least one endpoint is unhealthy. A later successful capture does not establish the
cause of an earlier failure or prove a repair.

## Architecture operations

These procedures support [the Map architecture](ARCHITECTURE.md). Run image-build helpers from
the repository root. Local-development steps change directories explicitly.

### Service image builds

Build with the review image pipeline or the in-cluster build helpers. Do not use a local Docker
build or a hand-written Kaniko Job. Each helper prints the immutable digest of its build:

```bash
eval "$(FIELD_CAPTURE_COMPONENT=auth TAG=field-capture-auth bash \
  k8s/images/build_runtime_image_in_k8s.sh)"
eval "$(FIELD_CAPTURE_COMPONENT=api TAG=field-capture-api bash \
  k8s/images/build_runtime_image_in_k8s.sh)"
eval "$(FIELD_CAPTURE_COMPONENT=stt TAG=field-capture-stt bash \
  k8s/images/build_runtime_image_in_k8s.sh)"
eval "$(FIELD_CAPTURE_COMPONENT=sensor TAG=sensor-ingestion bash \
  k8s/images/build_runtime_image_in_k8s.sh)"
eval "$(TAG=map-frontend bash map/scripts/build_frontend_image_in_k8s.sh)"
```

Then pin and release each digest as [Deploy the serving stack](#deploy-the-serving-stack)
shows.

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
docker compose -f deployment/docker-compose.yml up -d postgis
docker compose -f deployment/docker-compose.yml run --rm pgstac-migrate
cd ..
npm run map:build
cd map
docker compose -f deployment/docker-compose.yml up -d stac-api titiler frontend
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

Dagster run-pod health checks follow the bounded schedule and token policy documented in
[the Dagster guide](../ingestion/dagster/README.md#run-pod-health-checks).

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

## Local environment

The direnv file lives in `environment/.envrc`. From the repository root, use
`direnv allow map/environment`, then `direnv exec map/environment <command>`. The file selects
the existing `map/.venv` from its own location. Entering `map/` alone does not load it.
