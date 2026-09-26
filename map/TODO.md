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

- [ ] Complete CILogon sign-in for the field workspace.
  - [ ] Register the map callback with CILogon for client
    `cilogon:/client_id/676ea24c778ee2e30433392f40bb72fb`:
    `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon`. Preserve the
    JupyterHub callback on the shared client.
  - [ ] Verify live sign-in, private session and note writes, public Scout data, and media
    access. The July 30 callback check failed with an invalid redirect. See `../CHANGELOG.md`.

## Phase 1: Foundation follow-up

- [ ] Recheck live capture-path and footprint records. The July 13 audit found zero in both
  side tables although schema and writers existed. Populate real approved captures, verify their
  geometry in PostGIS and STAC, and then use them for map paths and footprints.

## Phase 2: Ingestion tooling

- [ ] Run the full external extractor toolchain for each explicitly approved production set
  that still lacks a verified extractor report. The Ca and July 3 F M3M runs completed; the
  scheduled inventory report records requirements but does not run every extractor. Use the
  bounded `map_sorted_extractor_job`, then verify output counts and errors for each selected set.
- [ ] Reconcile each approved derivative processor and processed-output upload with its public
  COG, STAC item, and source identity. The Priority Tasks own the September assignment batch,
  failed stages, and deferred moves. Do not treat a planned derivative as a published one.
- [ ] Decide whether intake must run when S3 uploads arrive. If it must, add and verify an S3
  notification watcher; otherwise keep the nightly schedule and manual run as the contract.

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
