# Map Application TODO

## MVP Checklist

- Upload and register I360 row-video captures.
- Upload and register drone RGB imagery and video.
- Upload and register drone multispectral captures.
- Upload and register sensor inventory and InfluxDB time-series references.
- View imagery on a map.
- Filter map data by time.
- Filter map data by block, device/source, and modality.
- Show sensor locations.
- Query InfluxDB readings.
- Click into a 360 POV capture.
- Find captured assets by block, date, source device, and modality.
- Confirm ingestion can sort, categorize, register, and expose newly captured data while app
  development continues.

## Suggested Milestone Order

- S3 + PostGIS/pgSTAC + stac-fastapi catalog foundation.
- Dagster-aligned dataset ingestion pipeline.
- Drone RGB, multispectral, and vegetation-index map tiles through TiTiler.
- Sensor overlays from InfluxDB.
- 360 POV mode.
- Global time slider.
- 3D / 3DGS / NeRF integration.

## Priority Task

- [x] webapp: i tried to create an account, after filling out the form and clicking 'create' it
      went back to the empty create account form with no other info; unclear if the account was
      successfully created? if it was successful, it should progress; exercise the account
      creation flow e2e and confirm you can create one and log in successfully
  - Live E2E on 2026-07-19 created an isolated account, showed the explicit sign-in/verification
    state after submission, verified the emailed link, and reached `Ready for field capture`.
    The email URL normalizer now preserves Better Auth's existing `/api/auth/` prefix instead of
    emitting the broken `/api/auth/api/auth/verify-email` link; the corrected auth broker is
    deployed at digest `sha256:1c2aee35374c15f128801ae1ce66ebd4e5e1a330e7b77064ba3346d35f33064c`.

- [x] layer sorting: add button to cycle through ascending/descending sort order to the right
      of the sort dropdown
  - Added an accessible, persisted ascending/descending toggle beside the catalog sort
    selector. It reverses imagery browser groups and entries without changing MapLibre Active
    Layers draw order.

- [x] webapp: replace floating vegetation index scale with fixed scale to the right of the
      distance scale element
  - Replaced the draggable overlay with a fixed MapLibre control immediately right of the
    metric scale. It appears only while an enabled vegetation-index layer is visible and no
    longer persists a floating-card position.

- [x] currently imagery layers are grouped by type (RGB, multispectral) - add a dropdown next
      to the selection buttons to change the grouping (none, type, block, date); add a dropdown
      to sort layers (type, block, date)
  - Added validated, persisted grouping and sorting preferences without changing Active Layers
    draw order. The imagery browser supports no grouping or type/block/date groups, with a
    separate type/block/date sort selector and group-wide selection controls.

- [x] add these vegetation indices to the dropdown: MSAVI, EVI, NDWI; for rgb orthomosaics, add
      dropdown to select RGB and VARI
  - Added MSAVI, EVI, and NDWI expressions to the persisted multispectral selector and an
    RGB/VARI selector for true RGB orthomosaics. Public TiTiler requests validated every new
    expression; MSAVI uses explicit multiplication because TiTiler interprets `^` as XOR.

- [/] webui: Build a protected field-capture API: sessions/tracks, notes/scout events,
  presigned media uploads, PostGIS writes, and async media/STT processing.
  - [x] implement user accounts with Better Auth and a private field-workspace UI
    - Added a self-hosted Better Auth broker that exchanges CILogon sessions for short-lived,
      JWKS-verifiable field-capture JWTs. The broker preserves the existing Sonoma State, UC
      San Diego, and UC Riverside access boundary, applies its own isolated Postgres schema,
      and is served behind the map's same-origin auth proxy.
    - [x] Enabled native email/password field-workspace accounts that do not require CILogon.
          The production sign-up endpoint rejects a deliberately too-short password without
          creating an account, and the public map remains available with a stale auth cookie.
  - [/] Deploy the Better Auth/CILogon broker and private field workspace to `ihv-cenic`.
    - Deployed the immutable Better Auth, field-capture API, and frontend images with the
      shared `cilogon-oauth` client-secret Secret. The live public map, Better Auth JWKS, and
      field API health routes return `200`; native email/password sign-up is live; and a
      deliberately stale auth cookie still receives a `200` from public STAC. Interactive
      CILogon sign-in remains blocked until CILogon registers
      `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon` for client
      `cilogon:/client_id/676ea24c778ee2e30433392f40bb72fb`.
  - [x] Configure transactional email delivery, then require verification and add password
        recovery for native field-workspace accounts.
    - The broker now reads its Gmail SMTP settings from the dedicated `map-better-auth-email`
      Secret, requires native-account verification before sign-in, resends verification on an
      unverified sign-in attempt, and revokes sessions after a token-backed password reset. The
      immutable Better Auth and frontend images were rolled out to `ihv-cenic`; the running
      broker verified the SMTP transport, and live map health, JWKS, and password-reset
      endpoint checks returned successfully.
  - [x] Build a protected field-capture API: sessions/tracks, notes/scout events, presigned
        media uploads, PostGIS writes, and async media/STT processing.
    - Added `map.field_capture` as a separate private FastAPI service with Better Auth JWKS
      bearer verification, owner-constrained sessions/tracks/events, server-owned S3 PUT
      presigning, additive PostGIS media/job tables, and an immutable-image Kubernetes
      Deployment/Service. The durable job payload records STT endpoint/model but never the STT
      API key.
  - [x] Add user authentication and a private field workspace to the frontend while keeping the
        public imagery map resilient to stale or absent sessions.
    - Added a CILogon sign-in/sign-out view at `/field-capture`, a first field-session action,
      same-origin authenticated API routing, and cookie-free STAC/TiTiler forwarding. A stale
      auth cookie returns only the field workspace to sign-in and cannot block public map data.
  - [x] Build note/scout submission UI: GPS or draggable pin, typed metadata, attached
        photos/audio/video, upload status, and editable transcript.
    - Added a session-bound private form with current-GPS/manual coordinates, typed metadata,
      editable transcript drafts, signed media PUTs, and per-file upload/queue status.
  - [ ] scout mode: when enabled, records gps track, optional streaming audio/video recording;
        audio transcript STT and geolocated notes added to track
  - [/] implement stt with NVIDIA NeMo Canary
    - [x] Added a ClusterIP-only GPU Canary-Qwen-2.5B adapter, a PostGIS queue worker that
          downloads server-owned S3 objects and persists transcripts, and KEDA PostgreSQL
          scalers that start the worker/GPU only for queued audio or video and return both to
          zero after the queue drains.
    - [x] Published immutable in-cluster images for the API/worker and STT adapter, then ran
          Kubernetes import smokes against both. The STT smoke imported NeMo SALM and the
          adapter; live model-weight startup remains gated on the protected runtime deployment.
  - [ ] Add a Scout menu/layer: filter by date, user, source, event type, and severity; click
        entries for media playback, note details, and route context.

## Frontend maintenance

- [x] Split public-map source, dataset, feature-state, sensor, and ordering utility ownership.
  - Replaced `mapUtils.ts` with direct owners for same-origin sources, STAC datasets, stable
    feature state, sensor presentation, and drag ordering. Catalog, controls, persistence, and
    MapLibre code now import only their required behavior; an absence regression protects the
    retired mixed module.

- [x] roll out webui updates and verify
  - Built `ihv-map-frontend:20260717-webui-rollout` in-cluster and deployed immutable digest
    `sha256:5c6b5bcf2487ba283258f6c37d48f09e81409c47d6c11ca0ebfc25ed426f49ea`. The first
    replacement Pod stalled during image pull; deleting only that unready Pod retained the
    healthy old replica and let the Deployment reschedule successfully. Public browser proof
    shows 10 published raster layers, 44 vineyard boundaries, 40 sensor points, the imagery
    controls, Active Layers, and timeline, with no console warnings or errors.

- [x] refactor the timeline slider to use the MUI Base component
  - Replaced the Radix slider wrapper with MUI Base Slider. Its scalar date selection and
    availability markers now derive only from enabled imagery; toggling a layer moves an
    invalid selection to the latest remaining enabled date, and the former Show all dates reset
    is gone.

- [x] make sure that all imagery is visible at all zoom levels; it looks like some of the ms
      maps disappear when you zoom in close
  - Catalog raster sources and the MapLibre camera now request through zoom 24 instead of the
    default zoom-22 ceiling. Live Ca NDVI and H4 GNDVI TiTiler responses returned image tiles
    at zoom 24.

- [x] refactor the imagery layers menu: add checkboxes for the top-level categories (rgb,
      multispectral, etc); separate the active layers to a floating card
  - RGB and multispectral category checkboxes now report full, partial, or empty selection and
    toggle their whole group. Active Layers is a collapsible, movable map card that preserves
    its position while still hiding when no imagery is enabled.

- [x] Keep each vineyard boundary label visually anchored to its own polygon at every map zoom
      level.
  - Big 1–4 now use stable points on their own exterior geometry edges plus a fixed text
    offset, instead of viewport-selected free space. A frontend regression verifies each Big
    label lies on its matching feature and stays identical across wide and close viewport
    inputs.

- [x] create an alternate page layout, replacing the 'sidebar' with a horizontal menu bar at
      the top of the page
  - Replaced the fixed control column with a compact horizontal control bar. Imagery,
    boundaries, and sensor controls now open as mutually exclusive, scrollable menus over the
    full-width map; the controls align left and the project text stays centered, including on
    narrow layouts.
  - A compact map control switches between Street, Topo, and Satellite basemaps without
    resetting selected imagery, boundaries, sensors, overlays, or the current camera view.

- [x] Layer stack: rename this 'Active Layers' and only list active layers; hide if no layers
      selected
  - The drag-enabled stack is now `Active Layers`, lists only selected rasters, and hides when
    every imagery layer is disabled.

- [x] for multispectral map layers; add an index selector to each multispectral orthomosaic =
      replace each layer's 'multispectral' type with a dropdown to select the veg index to be
      rendered; start with NDVI, NDRE, and GNDVI; remove 'vegetation indices' as a category and
      list under multispectral; for static veg. indices then show the index type without a
      dropdown; rename the current 'Ca/Cb/Cc' set to 'Ca' - i was mistaken that it was a mixed
      set; does the existing pix4d rgb orthomosaic present separate bands so we could generate
      false-color indices?
  - Multispectral orthomosaics now have persisted NDVI, NDRE, and GNDVI selectors; static
    vegetation products appear in the same category with their index label instead of a
    selector. `Ca/Cb/Cc` now renders as `Ca` in the map layer and UGCS-boundary controls.
  - Live TiTiler metadata on 2026-07-16 verified the Ca and H4 ODM COG layout as Red, Green,
    NIR, RedEdge, Alpha, so their expressions use `(b3-b1)/(b3+b1)`, `(b3-b4)/(b3+b4)`, and
    `(b3-b2)/(b3+b2)`. The current Pix4D orthomosaic is RGBA only; it can support display-only
    false color, but has no NIR or RedEdge band for these indices.

- [x] migrate the public MapLibre frontend to React, TypeScript, and a static Vite build while
      retaining the immutable Nginx image deployment, MapLibre controls, catalog API contract,
      browser persistence, and static boundary/sensor assets
  - Added a self-contained `map/frontend` Vite package with React, TypeScript, Tailwind, and
    shadcn/ui (Radix Nova) controls. Accordions, buttons, checkboxes, switches, cards, and drag
    guidance use checked-in shadcn primitives; the imagery timeline uses an unstyled MUI Base
    Slider, and MapLibre remains a custom imperative map integration.
  - The production image builds hashed static assets plus the boundary/sensor GeoJSON files
    from `map/frontend`, then pins the Nginx rollout to the pushed image digest. Root
    `npm run map:*` commands delegate to the frontend package, and Vite dev mode proxies the
    same-origin catalog routes to local STAC and TiTiler services.
  - The image-build helper resolves the registry manifest digest after push; deployment rejects
    mutable tags. MapLibre remains pinned to the prior `5.24.0` unpkg asset.
  - Accordion content now sizes from its loaded children, so asynchronous catalog, boundary,
    and sensor controls remain visible and reachable through the top-bar menus instead of being
    clipped at their initial loading height.
  - The imagery timeline and vegetation-index legend now use the same shadcn Card shell as the
    rest of the controls, while their map/date behavior remains unchanged.
  - Both map overlay Cards can be collapsed or repositioned from a dedicated drag handle; their
    layout state persists locally and remains bounded inside the map.

- [x] allow reordering imagery layers by dragging; render from top down; reference layers
      always render on top when enabled
  - Added a top-to-bottom draggable raster stack. Its selected order is persisted locally, and
    each reordering moves raster layers immediately below the first enabled reference layer.

- [x] <https://gitlab.nrp-nautilus.io/nrp/scaleodm/> - record the ScaleODM investigation for
      future reference; the direct GPU ODM implementation is the canonical map production path.
      The selected H4, February 8 Ca, and July 3 F M3M sets completed full-quality ODM
      processing, full-resolution COG publication, live STAC registration, and TiTiler
      verification through that direct path. Retain the report-driven `scaleodm-submit`
      integration and related manifests as reference only; do not pursue ScaleODM API
      submission, Helm/RBAC, or secret changes unless explicitly reopened.
  - Rechecked on 2026-07-15: the strict API-created `odm-pipeline-6nbb4` pod remains failed.
    Its `wait` container reports that `argo-odm` cannot create `workflowtaskresults`, and
    `kubectl auth can-i` denies both create and patch. The Helm-managed
    `scaleodm-workflow-executor` Role still omits those verbs; the existing `scaleodm-s3-creds`
    S3 failure (`InvalidAccessKeyId`) remains a separate blocker. The direct Job uses the
    separate working `scaleodm-secrets` source and completed. Fixing the API path requires the
    ScaleODM Helm release owner to update its executor RBAC and S3 secret/endpoint
    provisioning; do not copy credentials or patch the generated Role directly from this
    repository.
  - Rechecked on 2026-07-16: synchronized the worker secret from the proven direct-job secret,
    including its in-cluster S3 endpoint, without exposing values. The service-account still
    cannot create or patch `workflowtaskresults`; applying the additive Role is rejected
    because the current Kubernetes identity cannot grant those verbs. A ScaleODM Helm-release
    owner must add the executor permissions before a fresh API task can be safely verified.
    This work is intentionally paused; do not reopen it from this repository without an
    explicit decision.

- [x] <https://map-ihv-cenic.nrp-nautilus.io/> - let's get a layer with the vineyard boundaries
  - Added a toggleable MapLibre vineyard-boundary overlay sourced from the current 44-feature
    June 24 KMZ export, with labels, fill/line styling, a generated static GeoJSON asset, and
    deployment/test coverage.
  - The image-backed public route serves all 44 features; the replacement pod's pinned Nginx
    image pull timed out on its newly selected node while the existing pod stayed healthy.

- [x] wire multispectral set > odm ms/rgb orthomosaic > STAC pipeline in dagster for sorted
      sets
  - Added `map_sorted_odm_pipeline_job`: selected ready M3M RGB/multispectral set -> ODM plan
    and paused ScaleODM audit record -> verified-public-COG STAC registration. Live run
    `549539be-94e6-4ae5-8a22-6617f79a483b` verified and report-locally registered the H4 M3M
    orthomosaic with `apply=false`; no new processing job was submitted.

## Phase 0: Define Data Contracts

- [x] Reconcile the four EM500 CO2 devices between live ThingsBoard/InfluxDB and the checked-in
      inventory export: `EM500-CO2-915M-5` (`24e124126f426180`, B North), `EM500-CO2-915M-6`
      (`24e124126f427032`, Ca), `EM500-CO2-915M-7` (`24e124126f427423`, F), and
      `EM500-CO2-915M-8` (`24e124126f427446`, P). Confirm their live `device_name`, `dev_eui`,
      block, and readings mappings, add the verified rows to the checked-in inventory export,
      and refresh the PostGIS sensor links.
  - Live ThingsBoard records match all four requested `device_name`, `dev_eui`, block, label,
    and coordinate mappings. Live InfluxDB records use the same `device_name` and `dev_eui`
    tags and expose current CO2, temperature, humidity, pressure, battery, and uplink fields
    for all four.
  - Added inventory rows 20-23 to `metadata/influxdb device query.csv`; the local loader now
    matches 40 of 40 coordinate-bearing sensor rows to 24 unique device names.
  - Refreshed the live catalog through the PostGIS port-forward; all four target rows and all
    40 spatial sensor rows now carry `record.influx_device_id`.

- [x] Complete the checked-in Influx identity join for all 40 spatial sensor rows. The
      map-facing readings query and selected time-window support remain owned by Phase 4.

## Phase 1: MVP Foundation

### Phase 1 audit (2026-07-13)

- Boundaries are aligned: the checked-in KMZ parser produces 44 records and the live
  `gis.map_catalog_boundaries` table contains 44 rows.
- Sensor locations are aligned as spatial records: the current loader produces 40
  coordinate-bearing records and the live `gis.map_catalog_sensors` table contains 40 rows with
  `dev_eui` values.
- Capture-path and footprint schema/writers are implemented and covered by tests, but the live
  side tables currently contain 0 capture paths and 0 footprints. Current registered fixtures
  exercise bbox and point geometry only; the Phase 3 footprint and Phase 5 route work remains
  open.
- The storage contract now distinguishes operational intake/sorting prefixes
  (`IHV_UPLOAD/_unsorted/` and `IHV_UPLOAD/_sorted_data/BLOCKS/`), canonical map organization
  (`IHV/SORTED/...`), and published raster delivery (`IHV/PUBLISHED/COG/...`). Dedicated 360
  and 3D production objects do not exist yet, so those portions remain a contract rather than a
  live-data claim.
- The checked-in Influx identity join is complete for the 40 coordinate-bearing sensor rows and
  the live PostGIS rows now contain 40 `record.influx_device_id` values. Phase 4 owns the
  map-facing readings query, selected time windows, and sensor charts.
- STAC is aligned: the live API exposes all 7 initial collections and 5 items. Live searches
  were verified for collection, bbox, block, datetime, modality, and processing-state filters.

## Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

- [x] Remove the superseded sorted-metadata file/set builders now that
      `sorted_metadata_report_assembly` and `sorted_metadata_report_adaptation` own the current
      intake-based path.
  - `metadata_report` switched to the current unsorted-intake record assembly in the July 11
    refactor. Removed both now-unreferenced builder modules and corrected `map/SORTING.md` to
    name the active owner.

- [/] Execute the approved production side effects: full extractor runs, canonical S3
  copy/tagging, derivative processors, and processed-output uploads.
  - [x] Execute the approved canonical S3 copy/tagging batch. On 2026-07-13, 8 approved sets
        produced 1,950 successful moves with 0 failures; 1,816 sources were deleted after
        verified destination copies and 134 were already absent. Evidence:
        `~/mnt/map-dagster-reports/sorting-copy-report.json`.
  - [ ] Run the full external extractor toolchain across the approved production inputs.
        `map_sorted_extractor_job` now supplies the bounded source-only S3 materialization
        contract; run and record each approved set before closing this item. A one-file H4
        proof succeeded in Dagster run `afe804d1-ebf7-4527-b44c-62165d420e50`; the first full
        approved Ca M3M batch (`3,389` source objects / `34,311,155,639` bytes, excluding
        derivatives) was restarted as `cdd5b982-9935-4b8f-b278-4ec6d5ce2fe1` with the
        extractor-only throughput profile: 16 CPU and 32 GiB requested, 16 CPU and 64 GiB
        limited, and 16 extraction workers. Run `cdd5b982-9935-4b8f-b278-4ec6d5ce2fe1`
        completed in 71 minutes with 8,801 successful extractor outputs and 0 errors across all
        3,389 files. The superseded four-worker run and the earlier serial launch were
        terminated before either produced a final report. The next approved F M3M set (`1,864`
        source files / `18,815,321,224` bytes) completed no-side-effect Dagster preflight
        `faa111ac-251a-458b-a61d-0ffcf6a23d5f` with zero review findings. Full 16-worker
        extraction `58935e6d-8a51-4475-af06-0d012ee49e5d` then completed in about 40 minutes
        with 4,836 successful tool outputs and 0 errors: ExifTool 1,860, GDAL 1,488, and
        Rasterio 1,488. Its 22 MiB report is verified on the cluster, through WebDAV, and
        locally at `~/mnt/map-dagster-reports/sorted-extractor-F-20260703.json`. On 2026-07-16,
        repaired local mount availability: a stale S3 mountpoint daemon owned `/Volumes/ihv-s3`
        as `root:wheel`, preventing the user LaunchAgent from mounting it; its installed
        arguments now preserve `josephording:staff`. Dagster's WebDAV service remained healthy;
        its local report mount needed stale macFUSE readers to clear after a locally
        interrupted mount, then remounted successfully.
  - [/] Run the planned derivative processors. The first approved Ca M3M set completed direct
    GPU Job `scaleodm-odm-ca-202602081133-r3` after restoring the verified r2 sparse checkpoint
    and bounding ODM concurrency at 4. It reconstructed all 677 Green primary images, produced
    a 49,600,572-point dense cloud, and completed the 23,092 x 31,307 Red/Green/NIR/RedEdge
    orthophoto. The ScaleODM API path remains blocked by the upstream Argo
    `workflowtaskresults` RBAC and S3-endpoint configuration failures.
  - [/] The explicitly approved July 17 M3M backlog has a durable 45-still-image manifest from
    the 48 ready primary candidates; its three video-only source sets are excluded. Three
    pre-existing public COGs were range-read, TiTiler/spatially inspected, and registered with
    preserved reports. Dagster run `630ad3b6-de64-4928-be32-ed1d6d073834` submitted all
    remaining 42 direct ODM Jobs without a local cap after preserving and requeuing the failed
    renderer attempt. The three already-running Jobs retain their original GPU allocation; the
    38 pending Jobs are recreated as CPU-only ODM Jobs with no NVIDIA selector or GPU request,
    while retaining the 32-CPU, 160-GiB, and 100-GiB ephemeral-storage production profile. The
    first corrected Job entered ODM with 3,940 images, 0.1 m orthophoto resolution, and camera
    radiometric calibration; follow-up schedule ticks own COG publication, public inspection,
    and live STAC registration for each successful workspace.
  - The next ready F M3M set completed through direct-GPU fallback
    `scaleodm-odm-f-202607031233`: its 18.8 GB source materialized, ODM produced the full
    22,326 x 19,434 five-band orthophoto, and its workspace upload completed. The direct path
    is the canonical production route; the ScaleODM API integration is paused for future
    reference.
  - [/] Upload and verify processed derivative outputs. The Ca ODM workspace upload completed
    with 5,585 objects / 34,308,168,532 bytes. COG Job `scaleodm-cog-ca-202602081133` published
    and verified the 6,332,291,327-byte, full-resolution five-band COG with six overview levels
    and exact source geotransform. Dagster run `b72a6e57-f007-4dc0-b721-fe0fc5c9ea28`
    registered both the source and derived items in live pgSTAC with the COG-derived footprint
    and extractor/ODM provenance. F COG Job `scaleodm-cog-f-202607031233` then published and
    range-verified the 6,157,907,425-byte, five-band F COG with six overview levels; TiTiler
    confirms its COG layout, exact 22,326 x 19,434 shape, and alpha mask. Dagster run
    `f2ed65d5-a05a-4d9e-96b4-db7832cae3ff` registered
    `drone-multispectral-20260703-f-dji-202607031233-004` and `derived-odm-f-202607031233-004`
    in live pgSTAC. All three F reports are verified on the cluster and locally under
    `~/mnt/map-dagster-reports/`. The current executed copy manifest names only the completed
    Ca and F M3M sets; although the metadata report has 48 ready primary M3M candidates, do not
    infer approval for another costly ODM batch without an explicit selected-set manifest or
    operator decision.
- [x] Add scheduled unsorted-intake/review jobs that detect new unsorted S3 uploads.
- [ ] Add an event-driven S3 notification watcher if intake must run on arrival instead of on
      the current nightly schedule or a manual run.
- [x] Add a metadata-extractor path that records extractor requirements and optional bounded
      ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio outputs.
- [x] Add a spatial-classifier path that assigns blocks, routes, and assignment confidence from
      GIS boundaries and capture geometry.
- [x] Add a report-first asset-organizer path that proposes the canonical `IHV/SORTED/...` S3
      layout.
- [x] Add a derivative-generator path that plans COGs, thumbnails, frame samples, proxy videos,
      panoramas, and ODM outputs.
- [x] Add a stac-registrar path that creates or updates local or live pgSTAC records for
      registered report sets.
- [x] Add a publish-service path that publishes catalog state or records catalog-only decisions
      while frontend features catch up.
- [x] Locate raw files and planned sorted/processed destinations in the agreed S3 prefix
      layout.
- [x] Sort and categorize files in reports by source, capture date, block or route, and
      modality.
- [x] Record image/video extractor requirements and optional bounded ExifTool/ffmpeg output.
- [x] Record raster extractor requirements and optional bounded GDAL/Rasterio output.
- [x] Categorize Insta360 `.insv` and exported video files as I360 row-video captures.
- [x] Categorize drone still-image folders as RGB or multispectral capture sets.
- [x] Categorize drone video files as drone video capture sets.
- [x] Classify M3M-style multispectral sets and plan links to derived vegetation-index products
      when present.
- [x] Link I360 captures to `metadata/I360_EMBEDDED.csv` records when possible.
- [x] Support optional sensor-reference links to `metadata/influxdb device query.csv` and
      InfluxDB tags; live inventory population remains a later sensor-integration task.
- [x] Create STAC items for registered datasets.
- [x] Write dataset footprints, routes, and capture geometry to PostGIS when capture geometry
      is present.
- [x] Add a dry-run mode for previewing how files will be categorized.
- [x] Add logging that records source path, destination path, dataset ID, and publish status.
- [x] Add duplicate detection for repeated uploads or reprocessed captures.
- [x] Add a review queue for files with missing timestamps, missing GPS, ambiguous block
      assignment, or unknown source type.
- [x] Create small fixture datasets for I360, drone RGB, drone video, drone multispectral, and
      sensor references.
- [x] Verify current uploads and sorted media can be discovered through report scans and
      catalog registration before the frontend is complete.

### Phase 2 audit (2026-07-13)

- The CLI equivalents for register, attach-assets, process, publish, scan, intake, classify,
  organize, derivative planning, STAC registration, and publish reporting are implemented and
  covered by the focused ingestion tests. No HTTP `/datasets/*` service is deployed; the
  completed checklist items are intentionally the CLI-equivalent path.
- The live Dagster definitions load `7` jobs, `17` assets, and `2` schedules. The scheduled
  sorted-media report and unsorted review-table runs both completed successfully on July 13.
  The current unsorted report contains `215` review rows across `200` source sets; the sorted
  report covers `78,848` objects across `130` sets, with `125` ready and `5` needing review.
- The deployed schedules are inventory/report refreshes, not event-driven S3 notifications. The
  report-first production job and approval actions are aligned with the current operator model:
  intake, classification, canonical destinations, derivative jobs, storage locations, STAC
  registration, and publish decisions are recorded as reports or catalog state.
- The previously completed claims for automatic S3 organization, full extractor execution,
  derivative generation, and processed-output upload were too strong and are now reopened as
  runtime work. `asset_organizer` rewrites proposed destinations, `derivative_generator` emits
  planned jobs, and guarded copy/tagging remains an explicit operator action. One approved
  copy/tagging batch has now executed: 1,950 operations across 8 sets completed with 0
  failures; full extraction, derivative processing, and processed-output upload remain open.
- The live sorted report currently records `0` extractor outputs because the scheduled path
  records requirements and does not run the full external toolchain across every object. The
  existing extractor subprocess path is bounded and local-root/opt-in, which remains useful for
  fixtures and deliberately mounted samples.
- STAC registration and publish decisions are implemented for selected local/live catalog sets;
  this does not claim that all raw media has been migrated to `IHV/SORTED/...` or that every
  planned COG, panorama, proxy, or ODM product exists. Those side effects remain downstream
  work for the raster, 360, and 3D phases.

## Phase 3: Raster Imagery Pipeline

**Rough estimate:** ~1-4 weeks.

- [x] Ingest drone RGB imagery as Cloud Optimized GeoTIFFs.
  - Published the full-resolution Pix4D RGB orthomosaic from
    `IHV_UPLOAD/GIS/IHV-2026-06-01/Orthomosaic.rgb.tif` to
    `IHV/PUBLISHED/COG/GIS/IHV-2026-06-01/Orthomosaic.rgb.cog.tif`. The 2,818,926,279-byte
    HTTPS COG preserves the 40,828 x 35,613 EPSG:32610 RGBA raster, reports `LAYOUT=COG`, and
    exposes six overview levels per band. Its published `ihv-derived-rasters` STAC item makes
    the RGB layer discoverable in the map; registering every planned imagery product remains a
    separate task.
- [x] Publish the June 1 NDVI RGB proof raster as an HTTPS COG and register its loadable STAC
      item under `ihv-derived-rasters`.
- [x] Verify one full-quality M3M ODM orthomosaic end to end: preserve the native 24,543 x
      22,397 five-band output, publish a full-resolution COG under `IHV/PUBLISHED/COG/...`,
      register its derived-raster STAC item, and verify live STAC search plus TiTiler RGB and
      vegetation-index tiles.
- [x] Add an explicit `public_asset_uri`/media-type contract so STAC clients receive supported
      HTTP(S) assets without rewriting internal storage references.
- [ ] Ingest drone multispectral imagery as Cloud Optimized GeoTIFFs or source rasters.
- [ ] Create derived NDVI or other vegetation-index rasters from multispectral captures.
- [ ] Use OpenDroneMap for orthomosaic, DEM, point-cloud, or vegetation-index products when
      source captures need photogrammetry processing.
- [ ] Create STAC items for each RGB, multispectral, and derived vegetation-index dataset.
- [x] Expose imagery through TiTiler tile endpoints.
- [x] Add MapLibre raster layers for RGB imagery.
- [x] Add MapLibre raster layers for NDVI or other vegetation-index imagery.
- [x] Add a frontend control for toggling RGB, multispectral, and vegetation-index layers.
- [x] Add dataset selection by time.
- [ ] Show dataset footprints on the map.
- [ ] Add a metadata inspection panel or popup.
- [ ] Support map filtering by block, date/time, source device, and modality.
- [ ] Verify map rendering against at least one representative vineyard block.
- [ ] Generate COGs, thumbnails, frame samples, processed panoramas, proxy videos, or ODM
      products when source media requires conversion.

## Phase 4: Sensor Overlay

**Rough estimate:** ~2-4 weeks.

- [x] Load or reference the InfluxDB device inventory export.
- [ ] Query sensor locations from PostGIS.
- [ ] Query sensor readings from InfluxDB.
- [ ] Resolve sensor serial numbers, device IDs, and InfluxDB tags into one map-facing sensor
      identity.
- [ ] Link sensor IDs, capture paths, and related datasets when available.
- [ ] Add sensor markers to the map.
- [ ] Add sensor popups with current or latest readings.
- [ ] Add time-series charts for selected sensors.
- [ ] Add comparison between current readings and historical windows for the same sensor or
      block.
- [ ] Add selected time-window support for sensor queries.
- [ ] Add a heatmap or interpolation layer for spatial sensor context.
- [ ] Connect sensor overlays to the global time range control.
- [ ] Link selected capture sessions to nearby sensor readings for the same time window.
- [ ] Verify that clicking a sensor or region shows readings for the selected time window.
- [ ] Handle missing, stale, or sparse sensor readings clearly in the UI.

## Phase 5: 360 POV Mode

**Rough estimate:** ~2-4 weeks.

- [ ] Store 360 capture locations and paths in PostGIS.
- [ ] Store raw 360 files, processed panoramas, thumbnails, and proxy video in S3.
- [ ] Register 360 metadata in STAC.
- [ ] Connect 360 records to `metadata/I360_EMBEDDED.csv` and any available GPS/camera
      calibration fields.
- [ ] Add a Pannellum viewer.
- [ ] Add map interaction for selecting a 360 capture location.
- [ ] Find the nearest 360 capture for the selected map location and time.
- [ ] Open the selected capture in the POV viewer.
- [ ] Add navigation along a capture path.
- [ ] Keep the POV viewer linked to map position and selected time.
- [ ] Verify the flow with at least one real 360 capture.

## Cross-Cutting Track: Notes and Observations

**Rough estimate:** ~2-4 weeks after the core map and identity model are stable.

- [ ] Add point-based notes attached to a specific map location.
- [ ] Add area-based notes for selected blocks, multiple blocks, or custom polygons.
- [ ] Add global notes for operational context not tied to one location.
- [ ] Support text, photo, and video attachments for notes.
- [ ] Store note timestamps and make notes visible through time-aware map filtering.
- [ ] Make notes searchable by block, date, author/source, and text.
- [ ] Show note markers or area overlays without obscuring imagery, sensors, or 360 paths.
- [ ] Link notes to nearby sensors, capture sessions, imagery, and vineyard blocks when useful.
- [ ] Verify a field user can create a note on mobile or tablet and rediscover it later from
      the map.

## Phase 6: Unified Time Controller

**Rough estimate:** ~2-3 weeks.

- [ ] Define one global time model for the frontend.
- [ ] Add a time range slider.
- [ ] Add a dataset picker.
- [ ] Add playback mode.
- [ ] Add snap-to-capture-time behavior.
- [ ] Connect MapLibre imagery layers to the global time model.
- [ ] Connect deck.gl sensor layers to the global time model.
- [ ] Connect the 360 POV viewer to the global time model.
- [ ] Connect Cesium 3D scene metadata to the global time model.
- [ ] Connect note visibility and note search to the global time model.
- [ ] Connect metadata panels to the global time model.
- [ ] Verify that changing time updates imagery, sensors, 360 assets, and available datasets
      together.

## Phase 7: 3D Assets

**Rough estimate:** ~3-6 weeks.

- [ ] Store meshes, point clouds, splats, 3D Tiles, and viewer-ready exports in S3.
- [ ] Add metadata and footprints for 3D assets in STAC.
- [ ] Add anchor geometry for 3D assets in PostGIS.
- [ ] Add a Cesium 3D/digital-twin view.
- [ ] Add a Three.js local 3D panel only if a lightweight non-geospatial viewer is needed.
- [ ] Add the ability to open a 3D asset in a side panel.
- [ ] Add an option to overlay a local 3D scene on the map.
- [ ] Add a transition from map view to local 3D scene view.
- [ ] Verify users can discover and load 3D reconstructions for a selected place and time.
- [ ] Defer advanced 3D polish until the core space-time data model is stable.
