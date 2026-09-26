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

## Priority Tasks

This section lists work that remains open. The linked audits and Git history retain completed
checks, failed attempts, and exact source identities. Refresh live state before a retry or move.

- [ ] Review mixed-view February 8 set `DJI_202602081241_003`. Classify its 298 oblique RGB
  images among 697 headers, check for video-associated or foreign media, and decide which images
  belong in a nadir mosaic. Keep the mixed set on hold until the source decision is recorded.
  See `ORIENTATION_SOURCE_AUDIT.md`.

- [ ] Recover the two missing March 25 M3M D videos before moving their source folders.
  - [ ] Check the shared-folder owner's Nextcloud deleted files or another original backup for
    `DJI_202603251241_001` and `DJI_202603251254_002`.
  - [ ] Verify complete video bytes and reconcile the second set's four-part upload before
    clearing either integrity hold. Preserve the existing chunks and folders meanwhile.
  See `MARCH25_VIDEO_RECOVERY_AUDIT.md`.

- [ ] Validate the quality-focused ODM policy on new RGB and multispectral work.
  - [ ] Verify an admitted job uses the deployed dense, calibration, GSD, memory, time, shot,
    GPS-error, and boundary-pixel gates. Check both modalities before closing this task.
  - [ ] Compare output gaps, row geometry, and spectral band alignment with source images and
    retained products. Do not infer improvement from the gate results alone.
  - [ ] Review RTK float and correction-age evidence and obtain surveyed checkpoints before
    claiming absolute accuracy. Define how RTK solution status affects publication.
  See `ODM_QUALITY.md`, `ODM_SHOT_COMPLETENESS_GATE.md`, `ODM_COG_COVERAGE_GATE.md`,
  `ODM_BAND_ALIGNMENT_REVIEW.md`, and `ODM_RTK_GCP_AUDIT.md`.

- [ ] Verify the next admitted nadir ODM processor against the delay controls. Check that the
  pre-mesh extent guard and `--skip-3dmodel` reach the processor, record stage times, and compare
  a like-for-like result before claiming a speed gain. See `ODM_DELAY_REVIEW.md`.

- [ ] Resolve the July 24 F multispectral quality hold before another full reconstruction.
  - [ ] Review native source tracks and actual overlap at the central 0087–0094 seam, including
    the omitted 0118, 0149, and 0156 shots. Obtain overlapping imagery if the source is thin.
  - [ ] Reconcile the western terrain defect against independent ground-height evidence.
  - [ ] Select and verify a trial that closes the central seam, 250 empty rows, west-edge gaps,
    and terrain defect before replacing the held catalog product.
  Keep the two existing trials isolated. See `JULY24_F_RECOVERY.md`.

- [ ] Resolve the July 3 `DJI_202607031255_005` source-path mismatch. Its five ODM photos
  geolocate to block I, but 21 source objects remain under F. Review the physical set, then
  correct the path and source record without losing the F product's lineage. See
  `ORTHO_SOURCE_LINKS.md`.

- [ ] Finish sorting acceptance and its pending production work.
  - [ ] Recheck the accepted batch against live COGs, STAC items, and valid pixels. Resolve each
    of the 21 processing holds by source recovery, verified video frames with GPS, or a recorded
    scope decision. Track ODM failures under the orthomosaic task below.
  - [ ] Diagnose the held July 27 Big 1–4 mosaic's cross-source pose jumps. The isolated
    `1308_003` trial reconstructed all 71 Green shots, but the full combined product remains
    held. Verify a complete replacement before restoring its public raster asset. See
    `JULY27_COMBINED_GEOMETRY_REVIEW.md`.
  - [ ] Remove the live acceptance controller's native-root transfer overlay after the tested
    root-depth transfer reaches its owner. Verify nested and foreign media stay in their source
    folders and out of ODM scratch.
  - [ ] Provide a local PVC or provisioner for separate ODM stage Pods. Verify persistence across
    Pods, NVMe backing, and cleanup after a checked upload. See the failed probe in
    `tmp/odm-local-pvc-probe-20260920/`.
  - [ ] Verify the first scheduled checksum audit writes `checksum-audit-state.json` and the
    watchdog reports its own result without changing the nightly-upload alert.
  - [ ] Recompute the current sorted-set count and the 90% target after the holds and moves are
    resolved. Do not count an approved move as a completed move.
  See `SORTING.md`, `M3M_PROCESSING_HOLD_SOURCE_AUDIT.md`, and the orthomosaic task below.

- [ ] Finish one-product, same-day mosaic views across their assigned boundaries.
  - [ ] Review August 4 Big 4's 2,472,297 missing pixels inside the source grid. Hold its clip
    until source quality and valid coverage pass; Big 1–3 are already public.
  - [ ] Complete the held July 27 combined product and its boundary views only after its
    geometry passes. Keep August 7 separate from August 4 and separate survey sessions distinct.
  - [ ] Check source overlap and capture settings before admitting another same-day group. For
    each accepted product, keep one full `All` mosaic, attach typed clips to that item, measure
    native valid pixels, and verify public tiles and saved map views.
  August 17, July 20, and August 11 already have four public clips each. See
  `COMBINED_MISSION_RASTER_AUDIT.md` and `MISSION_CONTINUATION_REVIEW.md`.

- [ ] Confirm July 27 H4 canopy clearance before another salvage test. Obtain the flight path
  or independent terrain and canopy heights; the May 28 surface model's height reference and
  July fit remain unverified. Then test an isolated RGB-guided or alternate-primary approach
  and verify geometry before replacing the published layer. See `JULY27_H4_FLIGHT_SETTINGS.md`.

- [ ] Complete the deferred source moves after source-by-source review.
  - [ ] Recheck the 21 approved sets against exact S3 keys, sizes, ETags, and destination
    conflicts under the shared lock. Use `m3m-coverage-approval-20260917.json` and its queue as
    the current move approval, then verify each copy before source cleanup.
  - [ ] Keep the two March 25 sets and May 29 Cb video on their recorded holds. Do not claim
    H4 coverage from the May 29 Cb video. Review its frames and GPS only for contextual use.
  - [ ] Make the scheduled intake regenerate the same-day area assessment before future move
    batches; retain individual and union coverage with overlap counted once.
  See `M3M_PROCESSING_HOLD_SOURCE_AUDIT.md`, `MAY29_CB_VIDEO_FOLLOWUP.md`, and
  `MISSION_CONTINUATION_REVIEW.md`.

- [ ] Capture a timed ingress, API, and database trace if the public Scout listing timeout
  recurs. Thirteen September 25 requests passed, and the September 18 logs are unavailable;
  the cause is still unknown. This incident does not block media work.

- [ ] Capture the Pod, command, stream errors, byte count, and digest if a large `kubectl exec`
  transfer truncates again. Five September 25 probes matched exactly. Keep size and SHA-256
  checks on large transfers; the earlier cause is still unknown.

- [ ] Reconcile the December 16 H4 full-resolution COG and recovery record.
  - [ ] Define and verify valid-pixel semantics for the existing four-band float32 orthophoto.
    Produce a native-grid COG with a valid mask without repeating the full ODM render.
  - [ ] Verify its public COG, coverage, preview, STAC item, and source URI. Then repair the
    failed approval state and write a successful completion report. Preserve the current public
    object until a verified replacement is ready.
  The current 96 GB COG and STAC item are live, but the COG lacks a validity mask and the
  recovery Job failed. See `DEC16_H4_COG_RECONCILIATION.md`.

- [ ] Finish processing and publication for the September 18 sorted assignments.
  - [ ] Review the nine failed entries in the saved batch, retry only their failed stages, and
    verify each resulting raster and live catalog item. Keep the three exclusions recorded.
    The saved checkpoint has 50 complete entries; refresh it before acting.
  - [ ] Inspect the terminal May 27 Big 2 controller Job and node events. Its Pod was evicted
    when the node became `NotReady`; no corrected ODM child Job started. The candidate remains
    `queued`, and its abandoned S3 ticket was released. Retry its verified two-source plan on
    a healthy node, then check output quality and live publication. See
    `MISSION_CONTINUATION_REVIEW.md`.
  - [ ] For video-only or insufficient-photo inputs, require verified frame extraction and GPS
    before an RGB mosaic. Keep capture-footprint estimates separate from raster coverage.
  Complete COG conversion, STAC registration, and public map checks before counting a set as
  published. See `M3M_PROCESSING_HOLD_SOURCE_AUDIT.md`.

- [/] implement using the i360 sdk to stitch the raw insv videos to stabilized mp4s. Make sure
  this is done with minimal/no loss and that all metadata (i.e. gps, gyro) is attached to the
  stitched videos. For sets with multiple videos, merge the stitched mp4s into a single video.
  Split resource-heavy operations from file moves/etc. so we're not tying up resources idling
  during those phases
  - [ ] public SDK stabilization-output method was invoked but emitted no separate native
        payload. Investigate and fix.

- [/] webui: Build a protected field-capture API: sessions/tracks, notes/scout events,
  presigned media uploads, PostGIS writes, and async media/STT processing.
  - [/] Deploy the Better Auth/CILogon broker and private field workspace to `ihv-cenic`.
    - [x] Add a deployment-time live CILogon callback verifier. It derives the exact
          `redirect_uri` from Better Auth, validates the CILogon authorization target, and
          fails on CILogon's HTTP-200 invalid-redirect page instead of treating the rollout as
          complete.
    - Deployed the immutable Better Auth, field-capture API, and frontend images with the
      shared `cilogon-oauth` client-secret Secret. The live public map, Better Auth JWKS, and
      field API health routes return `200`. Native email/password sign-up is live, and a
      deliberately stale auth cookie still receives a `200` from public STAC. Interactive
      CILogon sign-in remains blocked until CILogon registers
      `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon` for client
      `cilogon:/client_id/676ea24c778ee2e30433392f40bb72fb`.
    - Rolled out the Scout frontend and field-capture API updates as immutable images. The
      public map renders its Scout entry point without console errors. The private workspace
      exposes its sign-in boundary, and the protected scout-records endpoint returns the
      expected `401` bearer challenge before any account data is accepted.
    - On 2026-07-20, replaced the stale API image with immutable
      `sha256:3259647646f1ecad09c6c8994d057e8fc86f0bd9a8205584cfc521a9a7e0af65` after fixing
      read-only repository calls to complete their PostgreSQL transactions. The proxy health
      route returns `200`, the public map loads Scout data, and PostGIS showed no idle-in-
      transaction session after that public read.
    - On 2026-07-30, the live broker again emitted the intended
      `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon` redirect, and
      CILogon returned `The given redirect_uri is not valid for this client.` The shared client
      still accepts the active `https://ihv-cenic.nrp-nautilus.io/hub/oauth_callback`, so
      CILogon support must add the map callback without replacing the JupyterHub callback.
  - [x] implement stt with NVIDIA NeMo Canary
    - On 2026-07-20, the in-cluster build Job
      `build-ihv-map-field-capture-stt-20260720-1445-field-capture-stt` completed and published
      `ihv-map-field-capture-stt@sha256:83fdb5e417b3f00c78b28f4f06f881e1f62cc0735945b1335cc08fec8c242765`.
      Its zero-replica STT and media-worker Deployments and ClusterIP-only Service are live. A
      temporary manual scale-to-one loaded `nvidia/canary-qwen-2.5b` on an NVIDIA GeForce RTX
      2080 Ti, returned `200` from `/healthz`, completed an internal multipart WAV request with
      `200`, and returned the GPU Deployment to `0/0`.
    - Replaced KEDA ScaledObjects with the Dagster-daemon `map_unified_upload_watcher`
      scaffold. It arms on the current settled `IHV_UPLOAD/_watch/` ready-marker snapshot
      without reprocessing the multi-page historical upload tree, launches one catalog-only
      production run for each subsequent complete-batch marker, and scales only the
      field-capture worker/STT Deployments from the durable Postgres queue. The daemon-only
      ServiceAccount has those two `deployments/scale` targets. On 2026-07-20, the deployed
      `map-dagster-daemon` logged the in-image `map_unified_upload_watcher` checks and its
      expected `No settled upload change; queue worker=0, stt=0` skip result. Both
      scale-to-zero Deployments remain ready for the next durable queue transition.
  - [x] Add a Scout map layer: filter by date, user, source, event type, and severity. Click
        entries for media playback, note details, route context, and public/private visibility.
    - Added private-by-default event visibility, owner-only visibility updates, and a
      public-only event/media/route read path. Every public query and short-lived media URL
      independently requires the event to be public. Private owner checks remain unchanged.
    - Rolled out immutable API
      `sha256:2e09a81f2833bf96c36965d43b4ae6de6069bd6b27ec1de2a665a28daac06064` and frontend
      `sha256:d923fb8d9df43a58e15aff2dbe3771fd0e20cd1c931e6cb559e3c6a86b2aff6b`. Live
      unauthenticated public listing returns `200` with no events, the owner listing still
      returns the expected `401` challenge without a bearer token, and the browser shows the
      public Scout filters and severity-point toggle.
  - [x] Repair Scout-session writes and expose a standalone note path.
    - Fixed the live `POST /v1/sessions` `psycopg2.ProgrammingError: can't adapt type 'UUID'`
      failure by registering UUID adaptation on every API connection. The replacement pod
      locally mogrifies a UUID as `::uuid` before any write.
    - Rolled out API `sha256:317a5c73b538e5e63d90f564f61b3125c24f112c2971e3e20da9640fd457c628`
      and frontend `sha256:7ec75c4b6139d8060ae9a7f129edb6270a569911930d85174be1f810df51b568`.
      The field workspace now always displays a standalone-note form. An active Scout session
      is optional and can be selected only for its GPS track, route context, or media capture.
    - On 2026-07-21, live `GET /field-capture-api/v1/public/scout/events` returned `500`
      because its long-lived psycopg2 connection had closed. The repository now reconnects
      through its UUID-enabled settings factory, and focused regression coverage passes. Once
      the NRP admission threshold cleared, build Job
      `build-ihv-map-field-capture-20260721-field-capture-reconnect-12` published immutable API
      `sha256:c9d9ca1237eb246986c860a55877083034e4e386faefa3c42f8bb367a18675d1`. The Deployment
      rolled out successfully. `/field-capture-api/healthz` returns `200 {"status":"ok"}` and
      the public Scout listing returns `200 {"events":[]}`. CILogon callback registration is
      the remaining external deployment blocker.

## Frontend maintenance

## Phase 0: Define Data Contracts

## Phase 1: MVP Foundation

### Phase 1 audit (2026-07-13)

- Boundary counts agree: the checked-in KMZ parser produces 44 records and the live
  `gis.map_catalog_boundaries` table contains 44 rows.
- Sensor location counts agree for spatial records: the current loader produces 41
  coordinate-bearing records and the live `gis.map_catalog_sensors` table contains 41 rows with
  `dev_eui` values.
- Capture-path and footprint schema/writers are implemented and covered by tests, but the live
  side tables currently contain 0 capture paths and 0 footprints. Current registered fixtures
  exercise bbox and point geometry only. The Phase 3 footprint and Phase 5 route work remains
  open.
- The staged storage contract distinguishes raw intake (`IHV_UPLOAD/_unsorted/`), canonical map
  organization (`IHV/SORTED/BLOCKS/...`), and published raster delivery
  (`IHV/PUBLISHED/COG/...`). The canonical-prefix rollout is live. Retired the obsolete direct
  two-way S3 agents after moving the local sorted owner to the external volume. Dedicated 360
  and 3D production objects do not exist yet, so those portions remain a contract rather than a
  live-data claim.
- The checked-in Influx identity join is complete for the 41 coordinate-bearing sensor rows and
  the live PostGIS rows now contain 41 `record.influx_device_id` values. Phase 4 owns the
  map-facing readings query, selected time windows, and sensor charts.
- STAC matches the initial inventory: the live API exposes all 7 initial collections and 5
  items. Verified live searches for collection, bbox, block, datetime, modality, and
  processing-state filters.

## Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

- [x] Consolidate the duplicated cross-set annotation helpers in `ingestion` onto the shared
      report, sorting-candidate, file-contract, and numeric helpers.
  - `metadata_file_contracts` gained `PRIMARY_MEDIA_KINDS` and `is_primary_media_file`,
    `report_sets` gained `report_capture_source` and `report_set_reference`,
    `sorting_candidates` gained `require_sorting_review`, and the new `set_relation_candidates`
    owns the idempotent relation-candidate append.
  - `set_quality_flags`, `spatial_route_continuations`, `spatial_set_relations`,
    `review_table_base_rows`, and `split_candidate_evidence` dropped their private copies, and
    float coercion moved to `common.numeric_values.finite_float`. Net 62 fewer lines across the
    five detectors with direct coverage added for each new shared owner.

- [x] Remove the superseded sorted-metadata file/set builders now that
      `sorted_metadata_report_assembly` and `sorted_metadata_report_adaptation` own the current
      intake-based path.
  - `metadata_report` switched to the current unsorted-intake record assembly in the July 11
    refactor. Removed both now-unreferenced builder modules and corrected `map/SORTING.md` to
    name the active owner.

- [/] Execute the approved production side effects: full extractor runs, canonical S3
  copy/tagging, derivative processors, and processed-output uploads.
  - [x] Execute the approved canonical S3 copy/tagging batch. On 2026-07-13, 8 approved sets
        produced 1,950 successful moves with 0 failures. Deleted 1,816 sources after verifying
        destination copies. Another 134 were already absent. Evidence:
        `~/mnt/map-dagster-reports/sorting-copy-report.json`.
  - [ ] Run the full external extractor toolchain across the approved production inputs.
        `map_sorted_extractor_job` now supplies the bounded source-only S3 materialization
        contract. Run and record each approved set before closing this item. A one-file H4
        proof succeeded in Dagster run `afe804d1-ebf7-4527-b44c-62165d420e50`. The first full
        approved Ca M3M batch (`3,389` source objects / `34,311,155,639` bytes, excluding
        derivatives) was restarted as `cdd5b982-9935-4b8f-b278-4ec6d5ce2fe1` with the
        extractor-only throughput profile: 16 CPU and 32 GiB requested, 16 CPU and 64 GiB
        limited, and 16 extraction workers. Run `cdd5b982-9935-4b8f-b278-4ec6d5ce2fe1`
        completed in 71 minutes with 8,801 successful extractor outputs and 0 errors across all
        3,389 files. Terminated the superseded four-worker run and the earlier serial launch
        before either produced a final report. The next approved F M3M set (`1,864` source
        files / `18,815,321,224` bytes) completed no-side-effect Dagster preflight
        `faa111ac-251a-458b-a61d-0ffcf6a23d5f` with zero review findings. Full 16-worker
        extraction `58935e6d-8a51-4475-af06-0d012ee49e5d` then completed in about 40 minutes
        with 4,836 successful tool outputs and 0 errors: ExifTool 1,860, GDAL 1,488, and
        Rasterio 1,488. Verified its 22 MiB report on the cluster, through WebDAV, and locally
        at `~/mnt/map-dagster-reports/sorted-extractor-F-20260703.json`. On 2026-07-16,
        repaired local mount availability: a stale S3 mountpoint daemon owned `/Volumes/ihv-s3`
        as `root:wheel`, preventing the user LaunchAgent from mounting it. Its installed
        arguments now preserve `josephording:staff`. Dagster's WebDAV service remained healthy.
        Its local report mount needed stale macFUSE readers to clear after a locally
        interrupted mount, then remounted successfully.
  - [/] Run the planned derivative processors. The first approved Ca M3M set completed direct
    GPU Job `scaleodm-odm-ca-202602081133-r3` after restoring the verified r2 sparse checkpoint
    and bounding ODM concurrency at 4. It reconstructed all 677 Green primary images, produced
    a 49,600,572-point dense cloud, and completed the 23,092 x 31,307 Red/Green/NIR/RedEdge
    orthophoto. The ScaleODM API path remains blocked by the upstream Argo
    `workflowtaskresults` RBAC and S3-endpoint configuration failures.
  - [/] The explicitly approved July 17 M3M backlog has a durable 45-still-image manifest from
    48 ready primary candidates. The report excludes its three video-only source sets and skips
    two candidates. Live Kubernetes evidence on 2026-07-20 shows all 45 direct-ODM Jobs were
    dispatched: 42 succeeded and three failed (`H4/2025-12-16/m3m/DJI_202512161333_007`,
    `H4/2025-12-16/m3m/DJI_202512161357_008`, and `F/2026-03-03/m3m/DJI_202603031350_001`). The
    manifest records 36 end-to-end completed COG/STAC publications and nine failures: those
    three direct-ODM jobs plus five COG-publication failures and one workspace-upload failure.
    After the 2026-07-20 tracker refresh, all nine exact manifest entries were retried through
    their failed stage only: three ODM Jobs, five COG Jobs, and one workspace-upload Job. At
    `2026-07-20T19:35Z`, all nine replacements were running. Retry audits preserve the previous
    terminal state and no other manifest candidate was requeued. Investigation then confirmed
    that the two remaining COG Jobs were OOM-killed at 32 GiB, while their upload sidecars
    waited forever for an EXIT-trap marker that SIGKILL cannot create. Their corrected
    replacements use a sequential 64-GiB COG init stage and bounded automatic publication
    retries. Deleted the two old stuck COG Jobs. The NRP admission webhook initially rejected
    their replacements because active resource use by the account was too low. At
    `2026-07-21T00:28Z`, that pressure had cleared: the stale 32-GiB COG sidecar Job for
    `H4/2025-12-16/m3m/DJI_202512161357_008` was removed, and corrected sequential 64-GiB COG
    Jobs for it plus `Cd/2025-12-17/m3m/DJI_202512171218_012` and
    `H5/2025-12-16/m3m/DJI_202512161645_010` were all admitted and completed. The remaining
    `H4/2025-12-16/m3m/DJI_202512161333_007` processor had been OOM-killed despite its
    32-CPU/160-GiB reservation because ODM used half of the host's visible memory (471 GiB) as
    its GDAL cache while rendering the orthophoto. At `2026-07-21T03:14Z`, its already
    materialized 859-file/8.03-GiB CephFS workspace was retried without another source transfer
    at the inventory-selected 16 CPU/96 GiB profile, 16-way concurrency, and an 8-GiB GDAL
    cache cap. That bounded run still OOM-killed at the renderer, proving it is a genuine
    high-memory orthophoto outlier rather than just a cache-sizing failure. At
    `2026-07-21T03:22Z`, the explicit `high-memory` recovery profile was admitted on the
    retained workspace: 16 CPU, 192 GiB, the same 16-way concurrency, and the same 8-GiB cache
    cap. It too OOM-killed during the same orthophoto render after five minutes. The retry
    created no upload or COG Job. Direct inspection then measured a 698.22 m × 1,363.18 m mesh
    bounding box. At ODM's 0.23 cm/pixel native GSD that is a 307,059 × 599,491,
    184-billion-pixel four-band render with a 1,371-GiB 16-bit raw-raster lower bound. NRP
    rejects any Pod above its 1-TiB memory ceiling, so the first 1.8-TiB request never created
    a Pod. At `2026-07-21T06:27Z`, the durable manifest was explicitly requeued at that
    maximum: 16 CPU/1 TiB, the same 16-way concurrency and 8-GiB GDAL cache, reusing CephFS,
    and it was admitted on `stratus1.nrp-espm.berkeley.edu`. It OOM-killed after 14 minutes,
    confirming that a four-band renderer cannot fit in NRP's hard 1-TiB ceiling. Inspection
    verified that all four textured meshes have the same 167,424 vertices and exact bounds. At
    `2026-07-21T07:09Z`, the replacement began the Red, Green, NIR, and RedEdge renders
    sequentially at the original GSD, then streams the four aligned TIFFs into the canonical
    four-band output. It reuses the same CephFS workspace and starts with the Red mesh, so it
    no longer holds four texture sets in one renderer process. The Red-only render nevertheless
    OOM-killed at the same 1-TiB ceiling at `2026-07-21T07:22Z`. The measured recovery now
    divides each band mesh into four spatial tiles at the same GSD, mosaics each band, and only
    then assembles the canonical four-band TIFF. Its first attempt exposed ODM's relative
    texture-map lookup. The tile directories now symlink the retained source textures. That
    retry then failed before raster allocation because ODM rejects a filtered OBJ face/material
    sequence even though every retained texture is a float32 TIFF. A 1-pixel/m probe proved the
    unmodified source mesh succeeds while the filtered tile fails independently of memory. The
    corrected tile preserves its complete source material and face sequence, collapsing
    non-tile faces to a zero-area in-tile anchor. The same 1-pixel/m tile probe then completed.
    The corrected 16-CPU/1-TiB Job was admitted at `2026-07-21T15:41Z`, still reusing the
    retained CephFS workspace and rendering all tiles at the original GSD.
  - The next ready F M3M set completed through direct-GPU fallback
    `scaleodm-odm-f-202607031233`: its 18.8 GB source materialized, ODM produced the full
    22,326 x 19,434 five-band orthophoto, and its workspace upload completed. The direct path
    is the canonical production route. The ScaleODM API integration is paused for future
    reference.
  - [/] Upload and verify processed derivative outputs. The Ca ODM workspace upload completed
    with 5,585 objects / 34,308,168,532 bytes. COG Job `scaleodm-cog-ca-202602081133` published
    and verified the 6,332,291,327-byte, full-resolution five-band COG with six overview levels
    and exact source geotransform. Dagster run `b72a6e57-f007-4dc0-b721-fe0fc5c9ea28`
    registered both the source and derived items in live pgSTAC with the COG-derived footprint
    and extractor/ODM provenance. F COG Job `scaleodm-cog-f-202607031233` then published and
    range-verified the 6,157,907,425-byte, five-band F COG with six overview levels. TiTiler
    confirms its COG layout, exact 22,326 x 19,434 shape, and alpha mask. Dagster run
    `f2ed65d5-a05a-4d9e-96b4-db7832cae3ff` registered
    `drone-multispectral-20260703-f-dji-202607031233-004` and `derived-odm-f-202607031233-004`
    in live pgSTAC. Verified all three F reports on the cluster and locally under
    `~/mnt/map-dagster-reports/`. The current executed copy manifest names only the completed
    Ca and F M3M sets. Although the metadata report has 48 ready primary M3M candidates, do not
    infer approval for another costly ODM batch without an explicit selected-set manifest or
    operator decision.
- [x] Add scheduled unsorted-intake/review jobs that detect new unsorted S3 uploads.
- [ ] Add an event-driven S3 notification watcher if intake must run on arrival instead of on
      the current nightly schedule or a manual run.
- [x] Add a metadata-extractor path that records extractor requirements and optional bounded
      ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio outputs.
- [x] Add a spatial-classifier path that assigns blocks, routes, and assignment confidence from
      GIS boundaries and capture geometry.
- [x] Add a report-first asset-organizer path that proposes the canonical
      `IHV/SORTED/BLOCKS/...` S3 layout.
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
      InfluxDB tags. Live inventory population remains a later sensor-integration task.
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

- The CLI implements register, attach-assets, process, publish, scan, intake, classify,
  organize, derivative planning, STAC registration, and publish reporting. Focused ingestion
  tests cover these commands. No HTTP `/datasets/*` service is deployed. The completed
  checklist items are intentionally the CLI-equivalent path.
- The live Dagster definitions load `7` jobs, `17` assets, and `2` schedules. The scheduled
  sorted-media report and unsorted review-table runs both completed successfully on July 13.
  The current unsorted report contains `215` review rows across `200` source sets. The sorted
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
  failures. Full extraction, derivative processing, and processed-output upload remain open.
- The live sorted report currently records `0` extractor outputs because the scheduled path
  records requirements and does not run the full external toolchain across every object. The
  existing extractor subprocess path is bounded and local-root/opt-in, which remains useful for
  fixtures and deliberately mounted samples.
- STAC registration and publish decisions are implemented for selected local/live catalog sets.
  This does not claim that all raw media has been migrated to `IHV/SORTED/BLOCKS/...` or that
  every planned COG, panorama, proxy, or ODM product exists. Those side effects remain
  downstream work for the raster, 360, and 3D phases.

## Phase 3: Raster Imagery Pipeline

**Rough estimate:** ~1-4 weeks.

- [x] Ingest drone RGB imagery as Cloud Optimized GeoTIFFs.
  - Published the full-resolution Pix4D RGB orthomosaic from
    `IHV_UPLOAD/GIS/IHV-2026-06-01/Orthomosaic.rgb.tif` to
    `IHV/PUBLISHED/COG/GIS/IHV-2026-06-01/Orthomosaic.rgb.cog.tif`. The 2,818,926,279-byte
    HTTPS COG preserves the 40,828 x 35,613 EPSG:32610 RGBA raster, reports `LAYOUT=COG`, and
    exposes six overview levels per band. Its published `ihv-derived-rasters` STAC item makes
    the RGB layer discoverable in the map. Registering every planned imagery product remains a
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

- [ ] Correct iPhone capture-time selection and video classification.
  - The July 10 `IMG_1468`, `IMG_1472`, and `IMG_1482` MOV files have timezone-bearing
    `CreationDate` values that agree with their XMP `DateCreated` values. The intake instead
    selects `CreateDate`, which is 91 to 144 seconds later after UTC conversion.
  - Prefer the original capture time with its timezone and test date-boundary cases. These
    ground-level iPhone clips also receive `drone_rgb_video`. Use the confirmed camera source
    to select the video class. Recheck existing sorted iPhone records.
  - Evidence: `/tmp/ihv-sorting-resume-20260912/iphone/` and `iphone-review-before.json`.

- [ ] Extend pre-upload move reconciliation to destinations under `IHV_UPLOAD/_misc/`.
  - `storage/scripts/preupload_reconcile_unsorted_report.py` recognizes sorted destinations and
    the manual NO_GPS backlog but does not map `_misc/` destinations to the upload root.
  - Five presentations remained in the local unsorted source despite matching cloud copies
    under `_misc/presentations/`. Repair the local files in this batch, then add a regression
    for future completed moves to `_misc/` so nightly uploads cannot restore old paths.

- [ ] Recheck Dagster placement after the September 12 deployment interruption.
  - Both new services on `k8s-chase-ci-07.calit2.optiputer.net` became unavailable. Repeated
    API requests for logs and exec timed out to `67.58.51.150:10250`.
  - The live deployments temporarily select `nrp-ai-100-01.sdsc.optiputer.net`, which completed
    the image build. This recovery override is not a permanent node exclusion. Verify the
    original node and remove the override when ordinary placement is safe.
  - Evidence: `/tmp/ihv-i360-review-20260912/`. Recovery does not establish the root cause.

- [ ] Include sorted I360 telemetry in glasses timestamp matching and detect conflicting GPS.
  - July 23 has three sorted I360 recordings under H4 and H5. The retained reference file
    omitted them, and the sorted metadata report skipped extraction due to media size. Local
    extraction recovered 41,813 timed GPS samples without downloading the videos.
  - The 23 July glasses captures reuse two embedded locations near B North and B South. Actual
    I360 timestamps match them exactly and support 19 H4 captures, two H5 photos, and two H4/H5
    boundary clips. Video capture times come from filenames, with the Pacific timezone.
    Container creation times differ. Keep this provenance explicit.
  - The August 21 photo is 0.845 m outside H4. The August 5 video has 223 I360 samples inside B
    North during its duration despite its initial nearest sample falling outside.
  - Rechecked sorted I360: chunk 001 is mainly H4, chunk 003 is H5, and chunk 002 contains
    substantial H4 and H5 coverage. Keep its H5 placement pending a separate coverage review.
  - Evidence: `/tmp/ihv-i360-review-20260912/july23-assessed.json`,
    `july23-sorted-track-assessment.json`, and `aug05-glasses-clip-assessment.json`.
