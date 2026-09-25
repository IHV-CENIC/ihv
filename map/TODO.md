# Map Application TODO

- [x] Place Scout workspace controls and show note titles on the map and record cards. Move
      Sign out to the lower right. Add an upper-right close control that returns to the map.
      Use the saved Title / source text as the map label and in public and private cards.
  - [x] Group Standalone field note and Scout records in separate collapsible containers. Save
        both open/closed states across reloads.
  - [x] Hide the Scout records user filter for non-admin accounts. Keep owner-only reads for
        those accounts.
  - [x] Let owners edit and delete existing records from the web UI. Retain deleted records and
        hide them from live private and public lists and map points.
  - [x] Store an immutable starting version for every existing note and an immutable version
        for every subsequent change. Let owners inspect and recover earlier versions.
  - [x] Simplify Active Layers, add per-layer eye and 100%–10% opacity controls, include Scout,
        Boundaries, and Sensors, and add All, None, and Invert visibility actions.
  - [x] Assign `joeording3@gmail.com` the `admin` role, build immutable auth, API, and frontend
        images, apply the schema upgrade, roll them out, and verify live note and layer
        workflows.
  - Local checks passed: 2 isolated PostGIS tests, 52 focused API and frontend tests, 4,218
    main tests, 148 Dagster tests, frontend typecheck and build, browser workflows, and full
    lint. Live checks confirmed three titled public Scout records, the admin User filter,
    persisted workspace sections, record history, and Active Layers controls.

- [x] Resolve the February 8 `DJI_202602081241_003` workspace sizing investigation; source is
      mixed view: 298 of 697 RGB headers are oblique - are they stills/video or both? could
      this folder have captures from other sets mixed in?

- [x] Resolve the January 7 `DJI_202601071353_001` count mismatch: 260 complete M3M families
      match the 260 MRK rows by filename sequence and relative time. The other 26 RGB frames
      form a later segment without spectral or MRK partners. Audit both December 13 E folder
      pairs: all 3,933 corresponding direct objects matched in name, size, and ETag. Retire the
      duplicate source IDs and delete their current source versions after catalog repair.
      Retire inaccurate Cd and H5 source aliases. Keep their distinct COGs as alternate Ce and
      H4 products with corrected lineage. Evidence: `map/JAN7_DEC13_SOURCE_AUDIT.md`.

- [x] Review the secondary H4 scan in May 29 `DJI_202605291338_005` before moving or processing
      that source. Preserve its proposed Cb association and unresolved H4 association.
      Pitch-only H4 coverage is 11.837%; the same-day native H4 `1257_002` companion estimates
      90.646%. The Cb-only crop does not settle H4 scope. Video frames confirm a distinct
      oblique H4 pass and show non-vine views within H4 GPS positions. Retain the source at its
      unsorted path under both holds until optical scope and intended use are reviewed.
      Evidence: `map/MAY29_H4_VIDEO_REVIEW.md`, `tmp/sorting-older10c-20260919/`.
  - September 25: 32 more video frames show Cb vineyard rows and a separate H4-position row
    pass, along with grass-obscured and parking views. Keep one source with both links and use
    it as contextual video. The exact H4 optical footprint and processing hold remain open.
    Evidence: `map/MAY29_H4_VIDEO_REVIEW.md`.

- [x] Recheck the frontend image download on `hcc-nrp-shor-c5905.unl.edu` before removing its
      workload-specific scheduling exclusion. The September 22 pull timed out on that node. The
      same immutable image started on `nrp-g1.nysernet.org`. This proves recovery, not the
      cause of the first failure.
  - September 23: an image-pull probe for the current frontend digest stayed unschedulable on
    that node, even with issue and node-health tolerations. No new pull occurred. Keep the
    exclusion. A later Prometheus query showed that the node is Ready and not cordoned, but has
    `nautilus.io/reservation=nrp:NoSchedule`. The reservation appeared after the original pull
    failure and explains why this probe could not schedule. Repeat the direct pull after the
    reservation ends or its owner authorizes a diagnostic Pod. Evidence:
    `map/FRONTEND_IMAGE_PULL_RECHECK.md`.
  - September 24 10:02 UTC: fresh node metrics still show Ready, schedulable, and the
    `nautilus.io/reservation=nrp:NoSchedule` taint. No new pull was attempted. Keep the
    workload exclusion until the reservation ends or its owner authorizes a probe.
  - September 24 follow-up: the reservation remains. Close this recheck without removing the
    workload exclusion. Retry the direct pull during the regular node-exclusion audit after the
    reservation ends; a successful pull and frontend health check are still required to remove
    the exclusion.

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

- [x] Review and roll out the separate `map-dagster-run-pod-health` CronJob manifest. Both
      pinned images, the Python module path, runtime copy command, and `PYTHONPATH` passed
      direct checks. The 06:20 UTC scheduled run succeeded with both new images. Preserve the
      schedule, alert owner, node exclusions, and history limits. Evidence:
      `map/DAGSTER_RUN_POD_HEALTH_ROLLOUT.md` and `tmp/dagster-health-rollout-20260924/`.

- [x] Audit video-frame exports before processing May 25 Big 3 source `DJI_202605251334_004`.
      All 12,632 consecutive TIFFs correspond to the first F video; six video/SRT streams have
      matching frame counts and continuous timing. Sample TIFFs have three unreferenced
      channels with 8 bit video values stored as 16 bit, not native multispectral bands.
      Full-rate frames are redundant, and a safe ODM sample cannot be chosen without overlap
      and optical checks. Keep all source files and the processing hold. Evidence:
      `map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md`.

- [/] Reconcile missing video counterparts in March 25 M3M sources before moving them.
  `DJI_202603251241_001` lacks `DJI_20260325124259_0001_D_point0.MP4` in S3.
  `DJI_202603251254_002` lacks `DJI_20260325125705_0001_D_point0.MP4` and retains only chunks
  0–2 of the declared four-part upload. The Mac Studio copies and live Nextcloud paths also
  lack the complete videos. The current account's Nextcloud trash has neither; the
  shared-folder owner's trash denied access. Preserve chunks and all source folders until a
  complete source is recovered and verified. Evidence: `map/MARCH25_VIDEO_RECOVERY_AUDIT.md`,
  `integrity_holds`.

<!-- working-on: Validate the quality-focused ODM policy on RGB and multispectral captures. -->

- [/] Validate the quality-focused ODM policy on RGB and multispectral captures. Remove the RGB
  sparse-only shortcut, use high dense reconstruction, retain sensor calibration, and keep GSD
  limits. Double standard processing memory and allow 48 hours. Verify the live controller uses
  the policy for new jobs. Compare reconstruction completeness, gaps, band alignment, and
  geometry before declaring improvement. Add publication quality gates beyond nonempty pixels.
  Audit RTK/GCP evidence before claiming absolute accuracy. See `ODM_QUALITY.md` and
  `tmp/odm-quality-policy-20260919/`. July 27 H4 high point-cloud comparison completed with
  59/67 positions. Fixed-grid gaps declined from 10.08% to 9.07%, but row distortion and
  eastern gaps remain. Keep the current publication. The comparison changes shot parameters, so
  it does not isolate one setting.
  - September 25: the repository publisher now holds RGB and multispectral outputs when ODM
    retains fewer than 90% of initial camera shots or reports more than one component. Four
    retained June reports keep 99.78%–100%; the held July 27 H4 control keeps 59/67. This
    screen cannot detect warped rows or band misalignment. Focused tests pass. Kubernetes OIDC
    discovery still returns HTTP 500, so rollout and a live admitted-job check remain open.
    Evidence: `ODM_SHOT_COMPLETENESS_GATE.md`.
  - September 25: all 4,494 RGB source headers in four saved June products were traced to seven
    current source folders. The June 1 and June 8 Big 2 products include 144 RTK float photos,
    despite every header reporting `GpsStatus=RTK`. The maximum correction age is 476.4
    seconds. The four ODM reports have no GCPs or independent checkpoint result. Obtain
    surveyed checkpoints before claiming absolute accuracy, and define how source RTK solution
    status affects future publication. Evidence: `ODM_RTK_GCP_AUDIT.md`.
  - September 25: the repository publisher now measures valid COG pixels inside assigned live
    boundaries before catalog registration. Four retained June multispectral products pass the
    99% overview screen; the held July 27 H4 product has 90.00% boundary coverage and fails.
    The screen also has synthetic internal-gap and cropped-COG tests. Rollout and a live
    admitted-job check remain blocked by OIDC. This coarse screen cannot establish row geometry
    or cross-band alignment; review those on representative RGB and multispectral outputs. See
    `ODM_COG_COVERAGE_GATE.md`.
  - September 25: Kubernetes access recovered and the historical July 27 combined raster
    received a public quality hold. GitLab registry readback still returns HTTP 503, so the
    shot, GPS-error, and COG-coverage gates remain undeployed. Verify the pushed image and the
    next admitted RGB and multispectral jobs before closing this item.
  - September 25: a read-only band screen measured five public June landmark windows at 0.1 m
    and two at 0.04 m. Red–Green and Red–RedEdge have consistent local matches in both June
    products. NIR is inconclusive in several windows, and a coarse southeast shift did not
    persist at the finer grid. This does not prove whole-product alignment or improvement from
    the ODM policy. Evidence: `ODM_BAND_ALIGNMENT_REVIEW.md`.

- [x] Prepare verified ODM metadata before reserving heavy processing resources. Large M3M jobs
      spend substantial time reading metadata with low CPU use. Preserve the pinned ODM parser,
      metadata schema, and source-byte checks when separating this stage. The pinned ODM 3.6.2
      `dataset` Job parsed all 665 May 25 Big 2 RGB photos with 2 CPU/16 GiB requests. Readback
      showed 665 parsed photos and 665 recorded source hashes, with temporary images removed. A
      ten-image replay loaded the cache after exact-byte verification. Dagster digest
      `sha256:2e0b8277c880e76c465d33e8a83436d59ef47a5f547528f456f35f3f1b368e7a` is live in the
      webserver, daemon, and run launcher. Evidence: `tmp/odm-metadata-preflight-20260924/`.

- [x] Add camera-orientation eligibility checks before ODM admission. Exclude whole oblique and
      mixed-view sets. Keep unknown pitch explicit. Audit remaining source imagery before
      claiming all queued sets are nadir. Review the January 17 companion separately rather
      than processing the excluded combined mission. See `ODM_QUALITY.md`.
  - The metadata preflight now matches every selected source image to its parsed photo and
    checks each pitch. It rejects the whole set before it reserves the high-memory processor
    when any photo has unknown or non-nadir pitch. Processor cache checks repeat the rule.
    Audit existing approvals and retries, which can carry old metadata evidence, before closing
    this item.
  - The January 17 `DJI_202601171603_002` companion is also wholly oblique: all 298 RGB headers
    show about −60° gimbal pitch. Its 298 five-band capture sequences are complete when five
    one-second RGB/spectral timestamp splits are paired by sequence. Keep the companion and
    combined mission held. See `JAN17_COMPANION_ORIENTATION.md`.
  - Versioned metadata Jobs now mark successful orientation preflights. Processor admission and
    explicit retries reject older metadata Jobs. Dagster digest
    `sha256:669d6505ffac5d3fe28fbbf4d9058e911212e280f643f6490bdfc9c041832a2b` is live in the
    webserver, daemon, and run launcher. The older v23 batch controller is terminal with no Pod
    or queued candidate. Do not restart it. Use the orientation-aware image for any new
    controller. Require a fresh low-resource preflight for any legacy failed entry before
    retrying it.
  - Failed CephFS entries can now request a token-specific orientation preflight without
    submitting another processor. The command leaves their failed state and approval manifest
    intact. Review the successful metadata Job before an explicit retry with the same token.
    Node-local entries now download sources into temporary disk during preflight and persist
    the cache and review under a token-specific path. Their later processor retries download
    again and verify the source bytes. The September 24 approval had one CephFS processor
    failure, seven node-local processor failures, and three oblique holds. The remaining source
    audit is still open.
  - A September 24 ETag-bound RGB header screen covers nine failed or active processor entries:
    4,555 readable M3M JPGs. Five entries are oblique or mixed view, including the then-active
    February 8 Cb+Cc Job. Four failed entries have nadir RGB headers. Fresh all-image
    preflights passed for July 24 F (970 photos), August 7 B-North (1,540), and July 24 Ca–Cc
    (2,400), and May 25 Big 1 (2,930). Each has one source hash per photo and no unknown or
    non-nadir pitch. See `ORIENTATION_SOURCE_AUDIT.md`. Keep the broader completed-source audit
    open.
  - The completed-source RGB screen covers all 50 candidates: 33,674 header reads across 31,647
    distinct objects, with no unknown pitch, model, or read errors. June 26 B-North has 230
    oblique RGB-only captures; its 360 complete spectral families match nadir RGB. March 25 F
    has 140 oblique photos among the 141 RGB inputs of its historical completed run. The other
    48 candidates have no non-nadir RGB headers. This source screen does not prove every
    spectral pitch or completed product quality. See `ORIENTATION_SOURCE_AUDIT.md`.
  - The admission rule and source audit are complete. The historical completed March 25 F
    product needs a separate publication and quality review before it can support any nadir
    claim.

- [x] Review the historical March 25 F `DJI_202603251213_005` RGB orthomosaic. Its completed
      ODM run used 141 RGB photos, including 140 with oblique pitch. Check the live COG,
      catalog visibility, and optical quality. Apply the current whole-set exclusion to future
      ODM attempts. Preserve the native source and historical product while deciding whether
      the published layer remains usable. The 140 oblique inputs and warped east texture make
      it unsuitable as a nadir orthomosaic. The live dataset and STAC item now have review
      holds; the STAC item has no raster asset, so a fresh map load omits it. The source and
      COG remain intact. Evidence: `MARCH25_F_ORIENTATION_REVIEW.md`.

<!-- working-on: Reduce measured ODM delays without reducing orthomosaic quality. -->

- [/] Reduce measured ODM delays without reducing orthomosaic quality. June 1 Big 2 completed
  on Ceph. Its dataset stage took 3 hours 43 minutes. The June 1 Big 1 node-local job's dataset
  stage took 58 seconds, but it used fewer images and different mesh settings, so this does not
  isolate storage speed. Big 2 no longer needs migration. The completed Big 1 job confirms
  `--skip-3dmodel` reached ODM and retained the orthophoto; existing runs retain their recorded
  arguments. A new pre-mesh guard checks filtered-cloud extent against source GPS span for
  versioned nadir admissions. The March 25 964 by 668 km cloud and its bounded vertical outlier
  fail the rule; four completed June sets pass its limits. The corrected Dagster image is live
  on the West v2 run launcher, daemon, and webserver. Verify the next admitted nadir processor
  before closing this item. Evidence: `ODM_DELAY_REVIEW.md` and `tmp/odm-slow-20260920/`.

- [x] Reconcile B North product coverage provenance. The June 26 plan declared capture
      `DJI_202606261337_008` as its only source but carried capture 004's 52.9443% individual
      estimate. The approved input and current S3 files confirm capture 008. The corrected
      source-specific GPS estimate is 99.5068%. Preserve the historical plan and publish a
      corrected report. The live catalog and public STAC item now name capture 008 with the
      corrected ratio; the COG URI and pixels are unchanged. New single-source plans reject a
      coverage-source mismatch. Evidence: `map/BNORTH_COVERAGE_PROVENANCE.md` and
      `tmp/odm-quality-followup-20260919/report.md`.

<!-- working-on: Recover July 24 F multispectral reconstruction before publication. -->

- [/] Recover July 24 F multispectral reconstruction before publication. ODM exited 134 during
  texturing after producing a mesh with zero faces. The checkpoint upload verified 1,598 files
  with no differences. Inspect the geometry and reconstruction logs before selecting retry
  parameters. Preserve the failed checkpoint through the storage migration. Job:
  `map-local-odm-drone-multispectral-20260724-f-dji-20260-6e157b4a`. September 24 review found
  191 of 194 cameras in one component, 194 complete nadir families, a zero-face 3D mesh, and a
  valid-face terrain mesh with kilometre-scale outliers. Bounded Job
  `map-odm-july24-f-boundary-trial-20260924` completed with all 970 images and a reviewed
  point-cloud boundary. Its terrain mesh now spans about 185 by 166 m, but only 188 of 194
  camera positions were retained. A full raster audit found 94.959% valid pixels inside F;
  previews show a central smear and west-edge gaps in all four bands. Keep the trial isolated
  and publication on hold. The first checkpoint reuse Job stopped at a shell preflight error.
  Replacement Job `map-odm-july24-f-reuse191-trial-v2-20260924` reused the saved 191-camera
  reconstruction and produced a bounded terrain mesh, then failed texturing because its saved
  checkpoint lacked all nested OpenSfM undistorted images. The unrooted uploader filter omitted
  that cache; the filter is repaired for future uploads. Regenerate and verify the missing
  cache in another isolated trial before evaluating imagery or publication. Evidence:
  `map/JULY24_F_RECOVERY.md`.
  - September 24: started isolated Job `map-odm-july24-f-rebuild-cache-trial-20260924` from the
    verified v2 checkpoint. It checks the 191-shot reconstruction and all four bands' NVM image
    files before resuming texturing. Its success and failure outputs use new S3 prefixes.
    Publication and image-quality review remain open.
  - September 24: the rebuilt-cache Job finished and verified 2,458 S3 files, including 764
    nested undistorted images. It retained the saved 191-shot reconstruction. A full F raster
    audit found 96.873% valid pixels, up from 94.959% in the first bounded trial, but 250 F
    rows remain empty. All four band previews still show a central featureless seam and
    west-edge gaps. The reused terrain mesh reaches −62.890 m; 773 vertices below −20 m lie
    inside F near the west edge, while the 188-shot trial has none. Three unreconstructed shots
    lie near the centre and east. Keep publication on hold pending seam, row-gap,
    source-footprint, and independent ground-height review.
  - September 24: four source Green frames near the seam have sharp vineyard detail. A
    preliminary camera-footprint estimate finds only one retained frame at two central seam
    samples; missing shots 0118 and 0156 reduce estimated support farther east. This model does
    not prove native-pixel overlap. Verify that overlap and the western terrain height before
    another reconstruction trial. Evidence: `map/JULY24_F_RECOVERY.md`.
  - September 24: the saved Green match arrays contain no 0087–0094 pair across the central
    seam, while both shots match other frames. Missing reconstruction shots 0118 and 0156 also
    have matches to retained frames. Review native overlap and track geometry before changing
    matching settings; keep the quality hold.
  - September 24: independent SIFT matching of native Green TIFFs produced only four affine
    inliers for central pair 0087–0094, versus 18 for a connected comparison pair. This
    strengthens the seam concern but does not prove zero physical overlap. No publishable F
    replacement has been selected.
  - September 25: projecting the native Green frame corners through both saved adjusted camera
    reconstructions gives a 1.12–1.19 m gap between shots 0087 and 0094 at a flat 4 m terrain
    height. Each connected comparison pair still overlaps there. The two saved terrain meshes
    have only four and zero vertices visible in both central frames, respectively. This is
    model-based evidence of thin support, not proof of zero physical overlap. Keep publication
    on hold pending source-track and independent western ground-height review. Evidence:
    `map/JULY24_F_RECOVERY.md`.
  - September 25: compare both trial meshes with a saved USGS 3DEP bare earth DEM. After a
    fitted height offset for each mesh, 773 low vertices inside F in the reused mesh are a
    median 43.3 m below the DEM. The 188-shot mesh has no such low region. This confirms a
    large relative western terrain defect, not absolute survey accuracy. Keep both trials and
    the catalog on hold. The remaining work is to resolve the central seam, empty rows, and
    source track geometry before selecting a replacement. Evidence: `map/JULY24_F_RECOVERY.md`.
  - September 25: decode the saved binary OpenSfM track file. Central frames 0087 and 0094
    share no track ID; their strongest alternate camera path has a 21-ID bottleneck. Omitted
    shots 0118, 0149, and 0156 each have only 10–15 track IDs that became final 3D points,
    despite hundreds of raw observations. Review source flight coverage or obtain new
    overlapping imagery before another full trial. Keep both trials and the catalog on hold.
    Evidence: `map/JULY24_F_RECOVERY.md`.

- [x] Recover invalid geometry in July 3 P before publication. June 3 H4 recovery is cancelled
      under the September 20 whole-set oblique exclusion. Retain the following historical
      evidence. Both failed during orthophoto rendering with OOM. H4's mesh spans 951 by 1,739
      metres, while camera positions span 153 by 170 metres. P's mesh spans 2,162 by 665
      metres, while camera positions span 267 by 232 metres. Inspect outliers and valid surface
      extent before selecting a recovery. Evidence: `tmp/ingestion-reconcile-20260919/`. June 3
      H4 includes 16 oblique capture families, of which 12 entered reconstruction. The isolated
      June 3 nadir alignment reconstructed 57 of 72 positions, versus 64 in the original run.
      Sparse extent is now 157 by 158 metres with no kilometre-scale outliers. The plot retains
      survey gaps. Job `h4-june3-nadir-dense-20260919` is testing a full mosaic in a separate
      workspace. Check geometry, coverage, rows, and band alignment before publication.
      Preserve all 440 source files and both previous reconstructions. July 3 P has nadir
      inputs but 23 sparse points more than 10 km from the median. This observation is not an
      approved filtering threshold. September 24 review found 381 complete near-nadir families,
      all source bytes present, and 63.52% of terrain vertices outside a 100 m camera margin.
      That trial margin also contains the live P block. Bounded Job
      `map-odm-july3-p-boundary-trial-20260924` completed with a separate output path. Its mesh
      spans about 292 by 257 m, and 380 of 381 cameras were retained. The full raster audit
      found 99.735% valid P pixels with no empty P rows. Vineyard rows are continuous in four
      previews. Five native windows show at most a one-pixel relative band shift. The canonical
      COG passed public range, TiTiler, and spatial checks. Its derived record points to the
      actual unsorted `1213_003` source, with corrected individual coverage and no empty sorted
      alias. The batch marks P completed and preserves the old plan and hold in recovery
      history. The source files and isolated trial remain intact. Evidence:
      `map/JULY3_P_RECOVERY.md`, `tmp/odm-quality-results-20260919/`, and
      `tmp/odm-nadir-review-20260919/`.

- [x] Add an input-family check for mixed RGB and multispectral sources. June 26 B North has
      592 RGB files but only 360 complete four-band multispectral families. The recovery
      retains all 2,032 inputs and processes 1,440 multispectral files. It has passed band
      matching. Preserve unmatched RGB sources and report their separate processing status.
  - September 24: the source still has 1,440 TIFFs and 592 JPEGs. The saved ODM metadata names
    exactly the 1,440 TIFFs in 360 complete four-band families. A readback-verified status
    report records all 592 preserved JPEGs: 360 paired nadir D-camera files, 230 separate
    oblique D-camera files, and two alternate F-camera files. The new versioned metadata gate
    holds any RGB mixed into a multispectral workspace and reports the families. The full
    repository gate passed (4,262 main tests, 148 Dagster tests). The published image and live
    daemon each passed isolated checks; the run launcher and both Deployments use digest
    `sha256:68f55a8d11bc983d18e43ab656d8344d0ecf9dd275a565ae0c207267afa3c853`. Both Pods became
    ready and the webserver returned HTTP 200. Evidence: `map/BNORTH_INPUT_FAMILIES.md`.

- [x] Reconcile historical orthomosaic source-record links. The pre-migration catalog contains
      twelve `derived_from` IDs with no matching source record. Verify the grouped capture
      identities before adding records or changing links. Preserve existing layer IDs.
      Evidence: `tmp/storage-layout-20260921/missing-source-records.json`.
  - September 24: the twelve snapshot gaps now resolve. Nine physical sources were registered,
    seven empty group aliases retired, and four product links corrected without changing the
    ten orthomosaic layer IDs or COG URIs. The five July 3 `_005` photos geolocate to block I,
    though their source folder remains under F; that source is marked for review. Public STAC
    readback passed. A fresh whole-catalog audit found 31 other products with 48 unique
    unresolved source IDs at that checkpoint. Empty group aliases also needed a registration
    guard. Evidence: `map/ORTHO_SOURCE_LINKS.md`.
  - September 24: 25 old IDs matched populated physical source records at exact S3 paths. Their
    54,158 objects were checked before a guarded transaction changed 23 product links. Public
    STAC readback preserved every product asset map. Nine products and 23 unique source IDs
    remained unresolved at that checkpoint. Evidence: `map/ORTHO_SOURCE_LINKS.md`.
  - September 24: the remaining nine products were reconciled against 22 physical folders and
    74,430 saved ODM input photos. Twenty-one sources were registered, one existing source was
    reused, and nine empty group aliases were retired. Six review rows tied to the virtual
    groups were retired with audit history. Public readback passed. The live catalog now has
    zero unresolved `derived_from` IDs. Evidence: `map/ORTHO_SOURCE_LINKS.md`.
  - September 24: direct ODM registration now skips virtual groups and binds every published
    input to one catalog source at the exact physical S3 path. Image
    `sha256:b7240483658060cc97f3de99c25da15defd4b0670b9d2bbfe7538237f83a9d7f` is live on the
    daemon, webserver, and run launcher. The deployed guard resolved all nine historical
    lineages, both Deployments are ready, and the webserver returned HTTP 200. Evidence:
    `map/ORTHO_SOURCE_LINKS.md`.

<!-- working-on: Prevent return-flight paths from inflating capture coverage. -->

- [/] Prevent return-flight paths from inflating capture coverage. The July 15 P/Q set
  `DJI_202607151114_003` falsely covers 93.492% of F when its straight return leg enters a
  convex footprint. Use scan segments in production estimates and retain excluded ranges. June
  2 Cb also shows a return leg with unchanged scan pitch. Pitch filtering alone is
  insufficient. Scoped review evidence is in `tmp/sorting-older10c-20260919/`. Handle July 14
  oblique-video scan pitch and empty sidecars. Resolve the MRK/photo clock offset before
  automatic grouping across telemetry sources. Reproduce from
  `m3m-next10-20260918/evidence.tgz` in the map-ingestion reports prefix.
  - September 25: reviewed scan selection and a read-only production replay are committed as
    `56a386f`. The replay matched all nine reviewed boundary ratios across seven sets. July 15
    F changed from 93.492% with the raw return path to 0% with positions 352..374 excluded.
    June 2 Cb stayed at 31.413% after its same-pitch return was excluded. Nine MRK/photo pairs
    show a one-hour camera clock offset with residuals within five seconds. Evidence and replay
    instructions: `map/RETURN_FLIGHT_COVERAGE.md`.
  - Runtime rollout remains open. The local amd64 image passed import checks, and a registry
    push reported digest
    `sha256:562409e363b4699bf288a878cdc20fa104c95eabf7b4d6add970f9698aaab0f9`. Independent
    registry readback failed with GitLab HTTP 500. Kubernetes rejected the build Job twice with
    `etcdserver: mvcc: database space exceeded`. The live daemon, webserver, and run launcher
    still use the previous image. Verify registry readback and the published image, then roll
    out and replay before marking this item complete.
  - September 25: Kubernetes namespace access recovered, but an independent registry read of
    the staged digest returned HTTP 503. The live daemon, webserver, and run launcher still use
    the previous image. Keep rollout and production replay open.
  - September 25 12:50 UTC: the registry returned its normal 401 authentication challenge for
    both the staged digest and the live digest, but the GitLab token exchange returned 503 for
    both. GitLab's root and health URLs also returned 503 from this Mac. Its health URL
    returned 503 from a running Dagster Pod. The probe could not establish either digest.
    Recheck the exact staged digest after GitLab recovers before rollout.

- [x] Verify the July 24 B-North recovery after node eviction. Kubernetes recorded a taint
      eviction and node API connectivity loss. The retry downloaded fresh sources and excluded
      `gp-engine.usd.edu` for this attempt. The controller resumed it on September 22, and the
      ODM and full-resolution COG Jobs completed. The catalog published the derived raster,
      public STAC returns the asset, and anonymous byte-range and GDAL reads opened the COG.
      Preserve the original failed Job and evidence in `tmp/odm-recovery-20260922/`. The
      underlying node failure cause remains unproven. Evidence: `map/BNORTH_ODM_RECOVERY.md`.

<!-- working-on: Refine the ingestion/sorting pipeline to sort 90% of existing sets by Monday, September 14, 2026. -->

- [/] Refine the ingestion/sorting pipeline to sort 90% of existing sets by Monday, September
  14, 2026.
  - Establish a current inventory baseline and rank review blockers.
  - [ ] Verify the accepted batch through reconstruction, COG publication, and live raster
        coverage. Inspect cross-source registration for the six combined missions. Resolve the
        21 processing holds through frame extraction, source recovery, or the recorded scope
        review. Physical sorting and boundary-clipped views remain separate follow-ups.
    - September 25: five Big-route combined COGs are public, appear in live STAC, and pass
      anonymous byte-range reads. A 1 m alpha-band sample finds at least 97.729% valid raster
      cells inside each of their four route boundaries. January 17 Cd is excluded as oblique.
      August 11's separate Big 4 product reuses a source from its combined product. A paired
      Red-band and cross-band screen supports keeping the combined item public. Preserve the
      standalone COG for audit during catalog retirement. Other cross-source registration and
      finer boundary coverage remain open. Evidence: `map/COMBINED_MISSION_RASTER_AUDIT.md` and
      `map/AUG11_DUPLICATE_PRODUCT_REVIEW.md`.
    - September 25: retired the duplicate August 11 standalone dataset, public STAC item, and
      stale review row after checking dependencies and both COG identities. Public item
      readback returns 404; public search returns only the combined Big 1–4 item with its data
      asset. The physical source, both COGs, and audit history remain. Evidence:
      `map/AUG11_DUPLICATE_PRODUCT_REVIEW.md`.
    - September 25: a ten-join public COG screen found torn rows near the July 27 Big 2–3 to
      Big 3–4 source join. ODM's average GPS error is 26.104 m, versus 0.268–3.648 m for the
      other four combined groups. Optimized July 27 camera positions differ from their input
      geotags by up to 490.950 m. Hold this product from quality acceptance and public
      measurement use. At this checkpoint, a guarded public raster hold and reconstruction
      diagnosis remained. Evidence: `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
    - September 25: the saved July 27 match graph has connected groups of 1,472 and 465 images.
      The join defect lies in the larger group. In the late `1308_003` capture, 19 adjacent
      camera pairs jump more than 200 m beyond their source GPS separation even though the
      worst pairs retain over 1,000 shared tracks. Isolate those named pairs in a bounded
      reconstruction trial. At this checkpoint, the cause and public raster hold remained open.
      Evidence: `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
    - September 25: a native Green check found 3,091 consistent matches and about 70.5% planar
      overlap for the worst `1308_003` adjacent pair, 0387–0388. Their input geotags are 23.505
      m apart, but saved camera centers are 458.329 m apart; frame 0388 is 446.335 m from its
      own geotag. A nearby control pair has normal camera separation. Focus a bounded trial on
      the late pose jumps. No new trial or public replacement was launched. Evidence:
      `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
    - September 25: started isolated OpenSfM-only Job `map-odm-july27-1308-opensfm-20260925` on
      71 complete `1308_003` families around the worst pose jumps. Source identities and
      separate trial paths passed preflight. Inspect its reconstructed camera path and outputs
      before deciding whether to retry or replace the held combined product. Evidence:
      `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
    - September 25: the first trial Pod failed before download while pulling rclone on one
      node. Suspended that Job and started `map-odm-july27-1308-opensfm-r2-20260925` on a
      different node. All 355 source identities still matched. The retry checked its download
      and started OpenSfM. Evidence: `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
    - September 25: the retry completed and uploaded 823 checked output objects. All 71 Green
      shots reconstructed in one component with 0.135 m mean GPS error. In the same 70 adjacent
      pairs, the held combined run has nine camera gaps over 200 m beyond source GPS, while the
      isolated run has none. Keep the combined product held. Isolate the wider-group cause and
      verify a complete replacement before publication. Evidence:
      `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
    - September 25: the repository now screens uploaded multispectral ODM GPS errors before COG
      submission and again before catalog registration. A replay of all five saved combined
      reports passes four and holds July 27. Tests cover job and catalog blocking. Controller
      rollout and the historical July 27 public raster hold were pending cluster access at this
      checkpoint.
    - September 25 access check: a fresh `kubectl` request reached the documented NRP OIDC
      client, but Authentik returned `Bad Request` before sign-in. The current
      `https://nrp.ai/config` file has the same issuer and client ID as the local config. The
      documented device-code fallback returned HTTP 405. An independent registry read of the
      staged Dagster image returned HTTP 503. Cluster write recovery and image readback remain
      unverified; no deployment or reconstruction was launched from this check.
    - September 25: cluster reads and writes recovered. A guarded transaction changed the July
      27 combined dataset and public STAC item to `needs_review` and removed its raster asset.
      Public item and search readback omit the asset, while the COG ETag and version are
      intact. The reconstruction diagnosis remains open. The Dagster registry still returns
      HTTP 503, so the new controller quality gates are not yet deployed. Evidence:
      `map/JULY27_COMBINED_GEOMETRY_REVIEW.md`.
  - [ ] Replace the acceptance controller native-root transfer overlay with a tested option in
        the transfer owner before reuse. Preserve nested source files, while excluding them
        from another capture date. See `tmp/sorting-accept-all-20260920/transfer-overlay.py`.
    - September 25: the transfer owner now passes an explicit root-depth option to each member
      copy. A real two-source rclone check excludes nested files from ODM scratch and leaves
      them in the source folders. Repository rollout and removal of the live controller's
      transfer overlay remain pending while the cluster API rejects writes.
  - [x] Add independent checksum-audit watchdog monitoring. Read the separate
        `checksum-audit-state.json` without changing the nightly-upload alert identity.
    - September 25: the Mac Studio watchdog uses the current repository bundle and reports
      distinct `nightly-upload` and `checksum-audit` checks. The nightly check is healthy. The
      checksum check reports missing state because the independent weekly audit has not run
      since installation. Both identities appear in the live alert state. The first scheduled
      audit is Sunday, September 27 at 04:00 local time.
  - [ ] Enable local PVC scratch for separate ODM stage Pods. The September 20 1 GiB
        `local-storage` probe remained unbound. The scheduler found no matching volumes on 266
        nodes. Other nodes failed scheduling constraints. The class has no dynamic provisioner.
        Arrange eligible local volumes or a local provisioner, then verify cross-Pod
        persistence, NVMe backing, and cleanup after upload verification. The test Pod and PVC
        were deleted. Evidence: `tmp/odm-local-pvc-probe-20260920/`. Production jobs were
        unchanged.
  - For future native scans, inspect retained intervals for transit excursions. Buffered-region
    anchors alone do not prove that each intervening point is a scan. Keep imagery types
    separate when a physical folder contains native still surveys and oblique-video scans.
  - Current review rule: never group sets from different capture dates. Before classifying a
    partial set, check its same-day scan companions for each associated boundary, especially
    the Big routes. Include reviewed companions already in the sorted archive. Preserve
    multiple boundary associations and separate source folders. Exclude travel-only boundary
    associations. Report individual coverage, group union coverage, and the best individual
    value. Count overlap once. Individual coverage below 85% is incomplete unless its same-day
    group exceeds 85%. Use unrounded ratios. Coverage grouping does not approve assignments.
    Earlier individual-only and video-only checkpoints below are historical. The same-day group
    assessment supersedes their effective coverage status where applicable.
  - [/] Exclude nested captures from other dates in source GPS summaries and gallery plots.
    Refresh August 4 `1242_006` after that guard is deployed. Its review geometry already
    excludes the August 7 fragment; the existing gallery plot still contains both tracks.
    - September 25: the intake date guard preserves nested source files and scopes GPS
      extraction, summaries, spatial geometry, and gallery tracks. The August 4 fixture and
      same-day nested case pass locally. Runtime deployment and live gallery refresh remain.
      Studio S3 readback of the prior 5,760,477-byte set report found 3,107 source files,
      including 28 in the nested August 7 folder. Its old gallery projection drew 500 August 4
      and 487 August 7 sampled positions. The guarded projection retains all source files and
      draws only the 500 August 4 positions. Report key:
      `IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/unsorted-media-intake-set-parts/0f0a0aab-0afe-43b5-a90f-1734481105f5/set_M3M_DJI_202608041242_006_1ff861c204.json`
      (SHA-256 `64d5f16aac4888f3b9a8f6c7bf4b7d728e3401566924e2a8901cdb305b3d8dfd`).
  - [ ] Support one same-day mission across multiple boundaries. Retain source folders and full
        RGB and multispectral mosaics. Add boundary-clipped views and an All view. Count each
        product once. Measure final coverage from valid raster pixels. Keep August 7 outside
        the August 4 group and check image overlap before joint processing. Infer mission
        continuations from actual image or flight-log time intervals, spatial overlap, and
        compatible capture settings. Use gaps between one set's end and the next set's start.
        Keep separate survey sessions distinct, even on the same day. Retain member intervals
        and the reason for each group; avoid chains that merge unrelated flights across a day.
        Folder names and upload times are not sufficient.
    - September 25: a source-image interval and GPS-hull review of the May 27, June 22, and
      July 20 candidates found both close continuations and separate-session risks. No new
      processing group was approved. Evidence and remaining optical/settings checks:
      `map/MISSION_CONTINUATION_REVIEW.md`.
  - [/] Confirm July 27 H4 flight settings and canopy clearance before another salvage test.
    Consider RGB-guided or alternate-primary reconstruction, with geometry checks before
    replacement. Preserve the published layer. Keep artifacts separate by asset class and run
    ID because RGB and multispectral share the derivatives archive path.
    - September 25: all 67 RGB headers show nadir M3M images with RTK tags and relative
      altitude from 9.088 to 19.032 m. The 67 frame indexes each have RGB and four spectral
      bands. Relative altitude does not prove canopy clearance. Obtain flight-log or
      independent terrain and canopy-height evidence before another salvage test. Keep the
      published layer. Evidence: `map/JULY27_H4_FLIGHT_SETTINGS.md`.
  - [/] Finish source-by-source review before executing further media moves, as requested. Four
    M3M Big 2 assignments are approved and deferred: May 25 `DJI_202605251306_003` and May 27
    `DJI_202605271323_002`, `DJI_202605271338_003`, and `DJI_202605271416_004`. Preserve 6,324
    files (78,914,448,404 bytes) as separate sets under `UGCS/Big-2/`. No copy job was
    launched. Durable approval and deferred status: `m3m-big2-approval-20260913.json` and
    `m3m-big2-deferred-20260913.json` in the map-ingestion reports prefix. Recheck exact source
    keys, sizes, ETags, and destination conflicts under the shared lock when the final move
    batch starts. Three H2 sets are also approved and deferred after the user confirmed the
    photo-GPS crosscheck: `DJI_202607201325_004`, `DJI_202607201602_006`, and
    `DJI_202607221538_007`. Preserve 2,662 files (26,071,906,402 bytes). Durable records:
    `m3m-h2-approval-20260913.json`, `m3m-h2-intake-20260913.json`, and
    `m3m-h2-deferred-20260913.json` in the map-ingestion reports prefix. Twenty-one sets are
    now approved for the final move queue. On September 17, the user approved the five
    remaining Big 2 proposals and the July 27 H4 proposal. Four smaller-flight assignments are
    also approved. The mixed July 24 set remains on hold. Evidence and exact proposed
    destinations: `/tmp/ihv-m3m-big2-remaining-20260913/review.md`.
    - September 25: a current S3 readback located the separate 21 processing-hold sources.
      Eighteen now have sorted prefixes, while two March 25 sources and the May 29 secondary
      H4/Cb scan remain unsorted. At the initial audit, all 13,217 relative names and sizes
      matched the saved acceptance inventory, including May 25's nested frames. The old
      unsorted prefixes in that acceptance file are historical. Two July 30 Nextcloud transfer
      fragments were verified as exact prefixes of complete videos, then removed from Studio
      and S3 under both media locks. Current inventory is 13,215 objects and 483,612,460,505
      bytes; both video frame-extraction holds remain. Recheck ETags before any move or
      processing run. Evidence: `map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md`.
    - September 25: the May 29 `DJI_202605291411_006` Cb video source has no one-second D
      camera positions inside H4 or its 20 m buffer. Its first video shows Cb vineyard rows;
      later videos include oblique and near-ground views. Keep it as contextual video under its
      frame-extraction hold. Do not infer an H4 coverage claim from this source. Evidence:
      `map/MAY29_CB_VIDEO_FOLLOWUP.md`.
  - Use `m3m-coverage-approval-20260917.json` as the authoritative deferred move manifest. It
    supersedes the five earlier batch manifests, preserves their approved source and
    destination identities, and adds coverage metadata and planned destination copy tags.
    `m3m-deferred-queue-20260917.json` identifies that manifest and its checksum. The queue
    contains 21 sets and 33,981 files (380,048,343,041 bytes). The four latest route approvals
    are recorded under the `m3m-routes-*-20260917.json` names. No media moved. Coverage tags
    take effect on destination objects during the final approved move batch. Recheck sources
    and destinations under the shared lock first. Measurement evidence:
    `m3m-coverage-assessment-20260917.json`. Local scripts and validation:
    `/tmp/ihv-m3m-coverage-20260917/`. The HTML, CSV, and JSON review reports use the
    `m3m-coverage-review-20260917` basename. Each row includes numeric individual coverage,
    status, group identity, and combined group coverage where present. Cloud readback matches
    all reports. The reports prefix also holds `m3m-coverage-evidence-20260917.zip` with
    measurement inputs, scripts, and verification records. Both approval reviews and the
    threshold and geometry checks pass. Scheduled intake does not yet regenerate this area
    assessment; preserve it as an explicit review and final-batch requirement.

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

- [ ] Diagnose the public Scout listing timeout observed during Sources verification. On
      September 18, the existing webapp returned HTTP 504 from
      `/field-capture-api/v1/public/scout/events` after about 51 seconds. Check the API and
      database connection before treating a retry as a repair. The Sources gallery uses S3.

- [ ] Investigate truncated large metadata transfers through `kubectl exec`. During GPS gallery
      recovery, `cat` returned success but transferred 11,894,784 of 16,447,550 bytes. The
      source JSON remained valid. Compressed transfer with exact size and SHA-256 checks
      succeeded. Retain verified transfers and identify the cause of the silent truncation.

<!-- working-on: Recover the existing December 16 H4 full-resolution COG failure. -->

- [/] Recover the existing December 16 H4 full-resolution COG failure for
  `drone-multispectral-20251216-h4-dji-202512161333-007`. The current direct ODM approval
  manifest reports `fullres_cog_job_failed`. Its old COG job no longer exists. The canonical
  source orthophoto exists at
  `IHV/SORTED/BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007/derivatives/odm/odm_orthophoto/odm_orthophoto.tif`
  and contains 70,120,178,619 bytes. The saved plan still names its absent legacy path. Correct
  that source URI before recovery. The published COG and live STAC item are absent. Check the
  existing orthophoto, saved COG-stage logs, storage, and memory before retrying only COG
  conversion and publication. Preserve native resolution. Earlier render attempts exhausted up
  to 1 TiB of memory. Do not repeat the full render without a supported resource plan. The
  September 18 pipeline check found 44 completed candidates with live STAC items and accessible
  public COGs, plus this one failed candidate.
  - September 18 recovery started in `h4-cog-recovery-20260918`. It reuses the pinned source on
    the 2 TiB `map-direct-odm-scratch` volume. Conversion has 16 CPUs, 64 GiB memory, an 8 GiB
    GDAL cache, and a 48-hour deadline. The native grid is 307,060 by 599,500 pixels with four
    float32 bands. `h4-cog-publication-20260918` waits for conversion success, then checks the
    grid, band semantics, overviews, and sampled pixels before upload. Publication checks
    public range reads, a preview, and live STAC. Its finalizer preserves the other 44 manifest
    entries and saves both stores' previous bytes before updates. Keep this item open until
    `h4-recovery-20260918-completion.json` records success. The publication job uses the same
    verified image as the sorter. Recovery scripts, pinned input metadata, manifests, and
    deployment backups are retained in `../ihv-baseline-h4-recovery-20260918/`. A verified
    archive is at
    `s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/baseline-h4-recovery-20260918/evidence.tgz`.
    At 18:47 UTC, source integrity checking was still progressing and publication was waiting;
    no recovered COG or STAC completion is claimed yet.
  - The later live check found conversion failed at 19:24 UTC because `gdalinfo` was absent
    from the container command's PATH. Download and integrity checking completed. The dependent
    publication job stopped without publishing. Repair and verify the conversion toolchain
    before retrying against the retained source on the scratch volume.
  - The corrected preflight adds the ODM image's SuperBuild binary and library directories. The
    exact image passed checks for all three GDAL tools. Recovery and publication resumed in
    `h4-cog-recovery-v2-20260918` and `h4-cog-publication-v2-20260918`. Conversion opened the
    native grid successfully. Completion still requires the validation and publication report.

<!-- working-on: Process and publish orthomosaics for the 35 assignments sorted on September 18. -->

- [/] Process and publish orthomosaics for the 35 assignments sorted on September 18. The apply
  report confirms full ODM processing was not launched. Registration checks used an isolated
  report catalog. A live catalog check found no matching captures among its 94 records.
  Preserve same-day complementary groups and boundary associations when preparing the batch.
  Complete rendering, COG conversion, and live publication before claiming these sets appear in
  the imagery menu.
  - The fresh inventory produced 21 photo-processing candidates, including same-day groups.
    Twelve video or insufficient-photo inputs are recorded separately. Five companion folders
    remain in unsorted storage; processing reads them without moving or deleting the sources.
    The durable `ortho-completion-controller-v6-20260918` job advances two active workspaces.
    Its manifest, plans, verification, and registration reports are retained on the scratch
    volume and in S3 under `ortho-completion-20260918/`. The July 27 H4 orthomosaic passed COG,
    pixel, preview, and live catalog checks. The June 3 H4 render is active, and the May 25 Big
    2 input download has started. Local inputs and manifests are in
    `../ihv-ortho-completion-20260918/`.
  - Keep source capture coverage estimates distinct from actual output coverage. Video-only
    inputs need verified frame extraction and GPS before they can produce RGB orthomosaics.
    Never treat their coverage as multispectral coverage. Keep this item open during
    processing. The full repository gate passed 4,236 tests with four existing image-runtime
    skips. Both review axes passed after the group-download retry repair. Before registration,
    the controller checks image-band statistics and a PNG preview. Publication uses a
    persistent lease. After an eviction, inspect `publication-lease.json` and confirm that its
    recorded pod has stopped before releasing the token.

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
