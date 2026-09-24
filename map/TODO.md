# Map Application TODO

- [x] Add group checkboxes for UGCS, Blocks, and Sensors. Add a sensor Group dropdown with
      Block and Sensor type options. Preserve individual selections, show mixed group state,
      and save the sensor grouping choice.

- [x] Repair the standalone Scout image attachment failure (`Failed to fetch`). Use a public
      HTTPS signing endpoint, send every signed upload header, and align CSP and bucket CORS.
      Deployed both images. Verified a fresh private standalone note through upload,
      processing, and image display. Full validation passed: 4,147 main tests and 147 Dagster
      tests, with four TiTiler tests skipped because they require the pinned image. Evidence:
      `tmp/scout-attachment-20260922/report.md`.

- [x] Align map controls and restore hidden Active Layers panels. Center the vegetation-help
      text, match the basemap button to navigation controls, and keep timeline labels within
      the control. Space labels for the available width and align ticks with the slider thumb.
      Add Show active layers in Imagery and a Hide active layers button on the floating panel.
      Restore the panel with one or more selected layers, including after reload.

- [x] Restore styles in the Vite development preview without weakening the production CSP. Each
      development page gets a fresh style nonce. Browser style injection and hot updates pass.
      Production builds and static preview retain the original CSP. Both review axes pass. The
      full `make all` gate passes: 4,148 main tests and 147 Dagster tests, with four existing
      skips. Evidence: `tmp/vite-csp-20260922/report.md` and
      `tmp/vite-csp-gate-20260922/make-all.log`.

- [x] Audit same-day boundary contributions against ODM source membership. Compare 152 native
      set IDs across 43 capture dates against the live queue and catalog. Confirm June 17 Big 3
      and March 3 G processing gaps, two additional label gaps, and four older joint-processing
      candidates. Preserve the 85% policy and all production state. Evidence:
      `tmp/same-day-contribution-audit-20260922/report.md`.

- [x] Apply the confirmed June 17 and March 3 ODM membership repairs. Add all three sources for
      each same-day reconstruction. Preserve incomplete N coverage, separate raw folders,
      existing products, and all 58 earlier queue entries. Evidence:
      `tmp/contribution-repairs-20260922/report.md`.

- [x] Correct eight source and product catalog records and the durable processing metadata. Add
      June 1 Big 3 and June 8 Big 4 associations. Record the existing June 17 product's partial
      Big 3 coverage and the March 3 product's actual single-source coverage. Preserve broader
      historical review evidence separately from actual product inputs.

- [x] Review the four joint-processing trials. Admit August 27, 2025 H5 and December 13, 2025
      Cd. Exclude June 5, 2026 F because one native image has a minus 23 degree pitch. Exclude
      October 2, 2025 P because of non-nadir images, incomplete band families, low-resolution
      RGB, and photo-to-MRK disagreement. Preserve all raw files and products. Evidence:
      `tmp/contribution-repairs-20260922/source-validation.json`.

- [x] Restore the repository prose gate for the solar-power documentation update. Replace the
      prohibited table placeholder, format both documents, and refresh their checksums. All
      numbers and calculation code blocks remain unchanged. The full `make all` gate passes.
      Evidence: `tmp/vite-csp-gate-20260922/make-all.log`.

- [x] Verify reconstruction and publication of the four contribution-repair groups. Compare
      registration and valid raster pixels before replacing existing products. Compare H5 and
      Cd trial quality against the separate products. Retain all separate products because the
      checks do not justify replacement. The N source capture remains incomplete at 68.584%,
      and this verification does not claim complete N input coverage. Queue:
      `ortho-completion-controller-v20-20260923`.
  - September 22 check: H5 and Cd completed and have public catalog records. Their separate
    products remain available. March 3 completed reconstruction and is uploading. June 17
    remains queued for normal admission. Registration, optical quality, and valid-pixel
    comparisons remained open at this point. Evidence:
    `tmp/contribution-verification-20260922/`.
  - Half-meter overview sampling gives joint H5 99.9869% and joint Cd 100.0000% valid boundary
    pixels. Gains over the separate-product unions are 0.0345 and 0.0347 percentage points. No
    sampled coverage is lost. Row distortion remains visible. These results do not establish
    full-resolution quality or justify replacing existing products.
  - Native-read patch review: H5 retains 577 positions. Cd retains all 565 earlier positions
    and adds 37. Supported relative shifts are 0.080 to 0.326 meters for H5 and 0.747 to 0.814
    meters for Cd. Four Cd comparisons fail the match-consistency threshold. All 18 joint-band
    checks pass the local screening threshold. Distortion remains visible. Keep both trials
    beside the separate products. Resolve registration and geometry before replacement. March 3
    retains the same 1,612 reconstructed positions as the three separate products. Six of nine
    patch comparisons pass, with relative shifts of 0.050 to 0.277 meters. Thirteen of eighteen
    joint-band checks pass. The remaining checks are inconclusive. Public COG verification
    passed on September 23. Catalog registration also passed. Evidence:
    `tmp/contribution-verification-20260923/`.

  - March 3 half-meter coverage: G remains 100% in both the joint raster and the separate
    union. N falls from 99.5132% to 99.3418%, a net loss of 0.1713 percentage points. The
    native object version is unchanged. Keep the separate products. COG delivery passed on
    September 23, including six exact native-patch comparisons. The public catalog contains all
    three source IDs and retains incomplete N coverage. June 17 finished downloading and
    started reconstruction. The metadata-report Pod failed at its four-hour deadline and
    released its lock normally.

  - September 23 COG overview sampling gives G 100% and N 99.4305%. The separate union remains
    G 100% and N 99.5132%. N loses a net 0.0827 percentage points. This overview result differs
    from native sampling and does not establish full-resolution coverage. Both comparisons
    support retaining the separate products.

  - Final September 23 check: June 17 is reconstructed, public, and registered with exactly its
    three approved source IDs. Half-meter overview sampling gives Big 2 99.9995%, Big 3 100%,
    and Big 4 100% valid boundary pixels. The separate Big 2 product remains 100%. One of three
    Big 2 registration patches passes the match-consistency threshold. Nine of 27 local
    cross-band checks pass. The remainder fail consistency or lack stable matches. TiTiler
    delivery and band labels pass. A stretched overview preview shows coherent coverage without
    a large missing area. It does not prove full-resolution optical quality. Keep the joint
    product beside the separate Big 2 product. Evidence:
    `tmp/contribution-verification-20260923/june17/`.

- [x] Resolve the February 8 `DJI_202602081241_003` workspace sizing investigation. Its Pod was
      evicted because the workspace exceeded 328 GiB. Audit peak workspace demand and available
      node storage before a bounded retry. Preserve source files and unrelated running jobs.
      Evidence: `tmp/contribution-verification-20260922/march3/other-job-failure.json`.
  - September 23: deployed the optional workspace budget to both Dagster services and the
    controller. All 62 default manifests remain unchanged. The 656 GiB capacity preflight
    passed. Queued suspended retry
    `map-odm-retry-drone-multispectral-20260208-dji-2026020-b03bb499` through normal admission.
    Its download checks for 720 GiB free before transfer. The old failed Job remains intact.
    Actual peak demand and retry completion remain open. Evidence:
    `tmp/odm-workspace-20260923/`.
  - The retry downloaded its inputs but the processor was `OOMKilled` at its 320 GiB memory
    limit on September 23. The upload stage did not run. Sampled memory reached 285 GiB, and
    the node had about 414 GiB available just before the kill. These samples do not show the
    exact peak. The processor sent its log only to the lost workspace, so its last ODM stage is
    unknown. This run did not establish enough memory for texturing.
  - A 512 GiB retry stopped at its 720 GiB free-space guard on a different node with only about
    369 GiB free. It did not download sources or run ODM. A Fiona-pinned retry could not
    schedule its 512 GiB memory request and was closed before any container started. A third
    retry uses the same memory and workspace budgets on an audited node with over 3 TiB free on
    the kubelet filesystem. Its processor reserves 16 CPUs and sets ODM concurrency to 16.
    Controller v23 runs the verified image. The third Job scheduled on that node, and its
    download guard measured 3,642,598,712 KiB free against the 754,974,720 KiB minimum.
    Download finished at 21:04:57 UTC. ODM reached texturing, then the processor was
    `OOMKilled` at its 512 GiB limit on September 24 at 18:27 UTC. The uploader never started.
    The 656 GiB workspace avoided another disk eviction through texturing, but the full peak
    disk and memory needs remain unknown. The source is also mixed view: 298 of 697 RGB headers
    are oblique. Close this combined-source retry under the whole-set orientation exclusion. Do
    not requeue or publish it. Preserve all native source files, failed Jobs, approval history,
    and logs. A separate nadir-only proposal needs new review. Evidence:
    `tmp/odm-memory-20260923/`, `map/ORIENTATION_SOURCE_AUDIT.md`.

- [x] Compare the retained June 17 joint and separate Big 2 products with other Big 2 dates.
      Offsets vary across Big 2: 0.05 m at the central pad, 0.38 m at the eastern track, and
      0.69 m at the southern road. May 25, June 1, June 8, June 22, and August 17 provide
      relative date checks. Both June 17 products remain public. Use surveyed control before an
      absolute accuracy claim or product replacement. Evidence: `map/JUNE17_BIG2_COMPARISON.md`
      and `tmp/june17-comparison-20260923/`.

- [x] Reconcile `ingestion/dagster/k8s/dagster.yaml` with the live Dagster resources before a
      full apply. Separate the health CronJob manifest so its image and command rollout cannot
      join a Dagster service apply. Match the live Deployment env order. The remaining core
      diff changes only the instance ConfigMap text; parsed values match live. The server dry
      run accepted the core manifest with last-applied annotation warnings. No full apply was
      made. Evidence: `map/DAGSTER_MANIFEST_RECONCILIATION.md` and
      `tmp/dagster-manifest-reconcile-20260923/`.

- [x] Repair the large video-frame metadata scan that exceeded its four-hour Pod deadline. Run
      `acfe30cd-0978-4392-aec2-75b7d611aad2` failed while reading May 25 Big 3 frame headers.
      Profile and split the slow mapped step. Retain completed outputs, retry only failed work,
      and verify report publication and lease cleanup. Do not treat lock release as report
      success. Evidence: `tmp/contribution-verification-20260923/metadata-failed-pod.json`.
  - September 23: deployed direct S3 image reads and cache checkpoints every 64 objects. The
    live 66-frame test saved 64 results before interruption and retried only two. All 390
    completed per-set reports remain available. Reexecution
    `1ef2b498-af3e-4d86-b797-2230b6df9f36` selected only the failed step and merge. Both
    passed. The final 391-part report was published to S3, and the retry lease was released.
    The original failed run remains intact. Production cache samples confirm completed frames
    0, 63, 64, and 127. Evidence: `tmp/metadata-scan-20260923/`.

- [x] Consolidate image-reader endpoint and region resolution in `embedded_gps_s3.py`. Preserve
      resolved endpoint/region cache keys and current environment defaults. This is a
      maintenance follow-up from `tmp/metadata-scan-20260923/reviews.json`. Both image read
      paths pass default, endpoint-override, and region tests. Full validation passes 4,188
      main tests and 147 Dagster tests, with five runtime-only skips.

- [x] Investigate TiTiler statistics band descriptions. March 3 COG band 1 is Red in its raster
      metadata, but `/cog/statistics` labels `b1` as RedEdge when selecting bands 1–4. Preserve
      pixel values and confirm single-band versus multi-band responses before a fix. Evidence:
      `tmp/contribution-verification-20260923/march3-delivery.json` and
      `tmp/contribution-verification-20260923/band-descriptions.json`.
  - September 23: corrected the upstream reader's repeated last-band label. Deployed adapter
    hash `951081f24ee2` passes all five runtime tests. Single, multiband, and reordered live
    responses have correct labels and exactly unchanged numeric statistics. Full validation
    passes 4,173 main tests and 147 Dagster tests; five runtime-only tests skip locally.
    Evidence: `tmp/titiler-band-descriptions-20260923/`.

- [x] Rename the TiTiler reader image-preparation helper to describe both band metadata and
      alpha validity. `_restore_band_metadata_and_alpha_validity` restores both. All five
      integration tests pass with the changed source in the pinned TiTiler runtime. Evidence:
      `tmp/titiler-band-descriptions-20260923/reviews.json`.

- [x] Require complete native-header checks for future joint-processing admissions. New
      approvals load and hash the review artifact, then require full native/RGB header counts,
      band families, nadir pitch, source identity, and capture-ID/timestamp MRK matching for
      every member. Keep the June 5 F and October 2 P trials excluded under the mixed-view
      policy. Do not drop bad frames to admit whole sets. Existing durable approvals remain
      intact. Evidence: `map/ODM_QUALITY.md` and
      `tmp/contribution-repairs-20260922/source-validation.json`.

- [x] Resolve the January 7 `DJI_202601071353_001` count mismatch: 260 complete M3M families
      match the 260 MRK rows by filename sequence and relative time. The other 26 RGB frames
      form a later segment without spectral or MRK partners. Audit both December 13 E folder
      pairs: all 3,933 corresponding direct objects matched in name, size, and ETag. Retire the
      duplicate source IDs and delete their current source versions after catalog repair.
      Retire inaccurate Cd and H5 source aliases. Keep their distinct COGs as alternate Ce and
      H4 products with corrected lineage. Evidence: `map/JAN7_DEC13_SOURCE_AUDIT.md`.

- [x] Correct imagery boundary labels and recover omitted approved ODM inputs. Include the
      August 11 Big 3 completion source in the queued same-day reconstruction. Restore the five
      earlier approved Big 1 photo sets to the processing queue. Preserve running jobs and raw
      source folders. Evidence: `tmp/boundary-queue-fix-20260922/`.

- [x] Review the secondary H4 scan in May 29 `DJI_202605291338_005` before moving or processing
      that source. Preserve its proposed Cb association and unresolved H4 association.
      Pitch-only H4 coverage is 11.837%; the same-day native H4 `1257_002` companion estimates
      90.646%. The Cb-only crop does not settle H4 scope. Video frames confirm a distinct
      oblique H4 pass and show non-vine views within H4 GPS positions. Retain the source at its
      unsorted path under both holds until optical scope and intended use are reviewed.
      Evidence: `map/MAY29_H4_VIDEO_REVIEW.md`, `tmp/sorting-older10c-20260919/`.

- [x] Reject `excluded_native_image_names` when the direct ODM download scope is not
      `root_native_only`. Preserve empty lists and workspace uploads. Fix exclusion basenames
      overwriting transfer Job names. The packaged runtime and controller v18 pass the live
      guard probe. Remove the controller product-code overlays. Preserve all 62 candidates and
      four active reconstruction Jobs. Validation: 39 focused tests, 4,156 main tests, and 147
      Dagster tests pass, with four existing skips. Evidence:
      `tmp/odm-exclusion-scope-20260922/`.
- [x] Recheck the frontend image download on `hcc-nrp-shor-c5905.unl.edu` before removing its
  workload-specific scheduling exclusion. The September 22 pull timed out on that node. The
  same immutable image started on `nrp-g1.nysernet.org`. This proves recovery, not the cause of
  the first failure.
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
    workload exclusion. Retry the direct pull during the regular node-exclusion audit after
    the reservation ends; a successful pull and frontend health check are still required to
    remove the exclusion.

- [x] Diagnose the initial Dagster startup stall on `nautilus-it-gpu06.fullerton.edu` during
      the September 22 rollout. The processes did not open the webserver port, although a fresh
      database query succeeded. Restarting on other nodes restored both services. Preserve the
      distinction between recovery and cause. An isolated same-image Pod reproduced the stall
      inside `psycopg2.connect()`. A five-second connection timeout let Dagster retry and start
      on that node. Both live services are ready with the setting, and future run Pods inherit
      it. The lower-level cause of the failed first connection remains unknown. Evidence:
      `map/DAGSTER_STARTUP_STALL.md`, `tmp/boundary-queue-fix-20260922/`.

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

- [x] Audit remaining retired storage paths across runtime code, manifests, tests,
      documentation, and deployed references. Keep historical evidence and standalone GIS
      publications intact. Verify generated output paths and record pending live migration
      work. Fixed six standalone manifests and the catalog product fallback. Products retain
      their source-set folder under PUBLISHED. Corrected seven split-string URIs and added
      paired destination checks. All 100 focused tests pass. Installed Studio filters are
      verified. The final runtime image is published and verified. The probe checked eight
      module hashes and actual catalog output paths. Activate it with the migration cutover.
      Evidence: `tmp/path-audit-20260921/`.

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

- [x] Prepare verified ODM metadata before reserving heavy processing resources. Large M3M jobs
      spend substantial time reading metadata with low CPU use. Preserve the pinned ODM parser,
      metadata schema, and source-byte checks when separating this stage. The pinned ODM 3.6.2
      `dataset` Job parsed all 665 May 25 Big 2 RGB photos with 2 CPU/16 GiB requests. Readback
      showed 665 parsed photos and 665 recorded source hashes, with temporary images removed. A
      ten-image replay loaded the cache after exact-byte verification. Dagster digest
      `sha256:2e0b8277c880e76c465d33e8a83436d59ef47a5f547528f456f35f3f1b368e7a` is live in the
      webserver, daemon, and run launcher. Evidence: `tmp/odm-metadata-preflight-20260924/`.

- [x] Exclude known oblique sets from orthomosaic processing. The September 20 instruction
      supersedes the March 25 boundary recovery and June 3 H4 nadir-subset experiment.
      Controller v12 excludes March 25 `DJI_202603251120_004`, June 3 H4
      `DJI_202606031418_006`, and the January 17 Cd group containing oblique source
      `DJI_202601171530_001`. Preserve source files and prior execution history. The March 25
      failure checkpoint verified 2,306 files with zero differences before the Job stopped. The
      separate boundary experiment is suspended. Other reviewed oblique video sets remain held.
      Evidence: `tmp/odm-oblique-exclusions-20260920/`.

- [/] Add camera-orientation eligibility checks before ODM admission. Exclude whole oblique and
      mixed-view sets. Keep unknown pitch explicit. Audit remaining source imagery before
      claiming all queued sets are nadir. Review the January 17 companion separately rather
      than processing the excluded combined mission. See `ODM_QUALITY.md`.
  - The metadata preflight now matches every selected source image to its parsed photo and
    checks each pitch. It rejects the whole set before it reserves the high-memory processor
    when any photo has unknown or non-nadir pitch. Processor cache checks repeat the rule. Audit
    existing approvals and retries, which can carry old metadata evidence, before closing this
    item.
  - The January 17 `DJI_202601171603_002` companion is also wholly oblique: all 298 RGB
    headers show about −60° gimbal pitch. Its 298 five-band capture sequences are complete when
    five one-second RGB/spectral timestamp splits are paired by sequence. Keep the companion
    and combined mission held. See `JAN17_COMPANION_ORIENTATION.md`.
  - Versioned metadata Jobs now mark successful orientation preflights. Processor admission
    and explicit retries reject older metadata Jobs. Dagster digest
    `sha256:669d6505ffac5d3fe28fbbf4d9058e911212e280f643f6490bdfc9c041832a2b` is live in the
    webserver, daemon, and run launcher. The running September batch controller still uses its
    older image; reload it after its active February 8 Job is reconciled. Require a fresh
    low-resource preflight for any legacy failed entry before retrying it.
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
    February 8 Cb+Cc Job. Four failed entries have nadir RGB headers. July 24 F passed a fresh
    all-image preflight: 970 parsed photos and source hashes, with no unknown or non-nadir
    pitches. August 7 B-North also passed with 1,540 parsed photos and source hashes and no
    unknown or non-nadir pitches. July 24 Ca–Cc and May 25 Big 1 still need preflights. See
    `ORIENTATION_SOURCE_AUDIT.md`. Keep the broader completed-source audit open.

- [ ] Reduce measured ODM delays without reducing orthomosaic quality. June 1 Big 2 still uses
      Ceph. Metadata loading took 3 hours 43 minutes, and undistortion workers wait on Ceph I/O
      without CPU throttling. Compare local-stage timings before migrating its workspace. New
      direct-ODM jobs now use `--skip-3dmodel`, retaining dense reconstruction and the 2.5D
      surface. Existing runs retain their recorded arguments. Verify the next admitted job.
      March 25 cloud outliers caused a 964 by 668 km extent and over seven hours of rendering.
      Add a fail-fast geometry guard for eligible nadir sets. Evidence:
      `tmp/odm-slow-20260920/`.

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
    west-edge gaps. Keep publication on hold pending seam, row-gap, and ground-height review.

- [x] Recover invalid geometry in July 3 P before publication. June 3 H4 recovery is cancelled
  under the September 20 whole-set oblique exclusion. Retain the following historical evidence.
  Both failed during orthophoto rendering with OOM. H4's mesh spans 951 by 1,739 metres, while
  camera positions span 153 by 170 metres. P's mesh spans 2,162 by 665 metres, while camera
  positions span 267 by 232 metres. Inspect outliers and valid surface extent before selecting
  a recovery. Evidence: `tmp/ingestion-reconcile-20260919/`. June 3 H4 includes 16 oblique
  capture families, of which 12 entered reconstruction. The isolated June 3 nadir alignment
  reconstructed 57 of 72 positions, versus 64 in the original run. Sparse extent is now 157 by
  158 metres with no kilometre-scale outliers. The plot retains survey gaps. Job
  `h4-june3-nadir-dense-20260919` is testing a full mosaic in a separate workspace. Check
  geometry, coverage, rows, and band alignment before publication. Preserve all 440 source
  files and both previous reconstructions. July 3 P has nadir inputs but 23 sparse points more
  than 10 km from the median. This observation is not an approved filtering threshold.
  September 24 review found 381 complete near-nadir families, all source bytes present, and
  63.52% of terrain vertices outside a 100 m camera margin. That trial margin also contains the
  live P block. Bounded Job `map-odm-july3-p-boundary-trial-20260924` completed with a separate
  output path. Its mesh spans about 292 by 257 m, and 380 of 381 cameras were retained. The
  full raster audit found 99.735% valid P pixels with no empty P rows. Vineyard rows are
  continuous in four previews. Five native windows show at most a one-pixel relative band
  shift. The canonical COG passed public range, TiTiler, and spatial checks. Its derived
  record points to the actual unsorted `1213_003` source, with corrected individual
  coverage and no empty sorted alias. The batch marks P completed and preserves the old plan
  and hold in recovery history. The source files and isolated trial remain intact.
  Evidence: `map/JULY3_P_RECOVERY.md`, `tmp/odm-quality-results-20260919/`, and
  `tmp/odm-nadir-review-20260919/`.

- [ ] Add an input-family check for mixed RGB and multispectral sources. June 26 B North has
      592 RGB files but only 360 complete four-band multispectral families. The recovery
      retains all 2,032 inputs and processes 1,440 multispectral files. It has passed band
      matching. Preserve unmatched RGB sources and report their separate processing status.

- [ ] Reconcile historical orthomosaic source-record links. The pre-migration catalog contains
      twelve `derived_from` IDs with no matching source record. Verify the grouped capture
      identities before adding records or changing links. Preserve existing layer IDs.
      Evidence: `tmp/storage-layout-20260921/missing-source-records.json`.

- [x] Keep imported Dragino reference HTML and OpenWrt source outside repository formatters.
      Exclude only `sensors/dragino-gateway/reference-pages/` and its upstream `source/` clones
      from Prettier. Format our research notes and preserve multiplication formulas in code
      blocks. Refresh checksums for the three formatted collection documents. All 12 vendor
      HTML snapshots remain unchanged. Evidence: `tmp/dragino-lint-20260920/`.

- [ ] Prevent return-flight paths from inflating capture coverage. The July 15 P/Q set
      `DJI_202607151114_003` falsely covers 93.492% of F when its straight return leg enters a
      convex footprint. Use scan segments in production estimates and retain excluded ranges.
      June 2 Cb also shows a return leg with unchanged scan pitch. Pitch filtering alone is
      insufficient. Scoped review evidence is in `tmp/sorting-older10c-20260919/`. Handle July
      14 oblique-video scan pitch and empty sidecars. Resolve the MRK/photo clock offset before
      automatic grouping across telemetry sources. Reproduce from
      `m3m-next10-20260918/evidence.tgz` in the map-ingestion reports prefix.

- [x] Verify the August 17 B-North COG retry after migration restoration. Its first download
      container exited with code 255 and reason `Unknown` on `hcc-nrp-shor-c5913.unl.edu`. The
      controller queued an automatic retry. A retry alone does not establish the cause.
      Preserve evidence in `tmp/storage-layout-20260921/pods-after-restoration.json` and
      confirm public raster delivery before closing this follow-up. The retry completed, and
      public metadata and preview decoding passed. The original exit cause remains unproven.

- [/] Verify the July 24 B-North recovery after node eviction. Kubernetes recorded a taint
  eviction and node API connectivity loss. The retry downloads fresh sources and excludes
  `gp-engine.usd.edu` for this attempt. It remains suspended in `recovery_queued` until the
  normal controller admission check allows it. Preserve the original failed Job and evidence in
  `tmp/odm-recovery-20260922/`. Confirm reconstruction and public delivery. The underlying node
  failure cause remains unproven.

<!-- working-on: Refine the ingestion/sorting pipeline to sort 90% of existing sets by Monday, September 14, 2026. -->

- [/] Refine the ingestion/sorting pipeline to sort 90% of existing sets by Monday, September
  14, 2026.
  - Establish a current inventory baseline and rank review blockers.
  - [x] Align raw sets under `IHV/SORTED` with outputs under `IHV/PUBLISHED`. Normalize
        boundary directory aliases. Migrate pipeline and catalog references with verified
        copies, then reconcile Studio files and upload baselines before retiring old keys. Keep
        active processing workspaces intact. Evidence: `tmp/storage-layout-20260921/`.
    - Final verification passed: 323,821 retained originals and canonical destinations, with no
      stale active references or leftover metadata keys. Twelve Finder metadata keys were
      retired separately with original versions retained. All 65 public raster checks passed.
    - Released the owned migration lock and restored the prior Dagster and Studio schedule
      states. Controller v14 completed fresh cycles and submitted four COG jobs, one workspace
      upload, and a new B-North ODM job. Their raw and output paths use the canonical layout.
      Fresh Studio previews selected zero files from 488,806 intake files and 248,027 sorted
      files. The bisync dry run passed 977,612 checks with no changes or transfers.
    - Studio folder moves are complete: 60 raw sets on each volume and 44 output folders on the
      external volume. Same-volume exclusive renames preserved folder identities. Upload,
      bisync, and checksum schedules are restored. Retired Nextcloud folder syncs remain
      paused. The historical Cd workspace is preserved under Ce in `derivatives/legacy-cd`.
      Dagster ingestion schedules and sensors have their prior states.
    - The webapp boundary alias fix is deployed and its public bundle is verified. The final
      Dagster image is deployed and verified. Controller v14 is active. Parallel identity
      checks preserved 30,262 existing Studio upload approvals. The full gate passed 4,138
      repository tests and 147 Dagster tests. Four existing image-only tests were skipped.
    - Both copy plans are complete: 323,821 objects and 4.14 TB. Fresh inventories match all
      receipts, with no changed identities or unexpected legacy objects. The live catalog
      transaction updated 126 dataset records and 125 STAC items. Readback after commit
      verified both stores. All 91 pipeline and gallery references are installed and verified.
      All 65 published rasters passed public metadata and PNG-preview requests. Retain original
      object versions during old-key retirement.
    - Disabled LaunchAgents remained loaded and retried bisync. Its delete-limit guard stopped
      those attempts. All three agents are now unloaded. Both volumes retain all 60 moved sets,
      with no old folders restored. The saved inventories contain 110,359 moved entries on each
      volume. Every destination has the recorded size and modification time. The inventory
      correction is applied with the full previous state retained for rollback. Its installed
      dry run passed 977,612 checks with no changes or transfers. Both upload previews selected
      zero files across 488,806 unsorted files and 248,027 sorted files. No new approvals were
      created. Backup schedules are restored after final verification.
    - The catch-up copy completed 25,843 additional outputs without errors. Its destinations do
      not overlap the completed initial plan. The fresh inventory found no raw drift or active
      legacy upload jobs.
    - The persisted controller approval and 43 changed per-dataset reports are updated.
      Controller v14 is active. Its live configuration matches the prepared files. All 91
      installed references passed a fresh content check before restoration. Retained report
      snapshot: `/work/storage-layout-20260921/persisted-reports-20260921T041456Z`.
    - Both reviews passed the 125 applied STAC changes. Related asset and product records need
      no changes. Live readback after commit passed. Prevent duplicate NDVI scheduling for the
      corrected Cd/Ce and H5/H4 source aliases. Preserve historical job IDs while treating each
      canonical destination as one physical output. Evidence:
      `related-catalog-20260921T044841Z` in the migration artifact directory.
    - Retirement stopped at 239,000 keys before the next deletion batch. Older objects with a
      null version omit the version header in HEAD responses. The corrected check verifies the
      exact null version with size, ETag, and timestamp evidence. All seven regression checks
      and the live 1,000-pair preflight passed. Both reviews passed. The recovery checkpoint
      archive contains 239,000 receipts. The first corrected batch passed, bringing verified
      retirements to 240,000 keys.
    - Job `storage-layout-retirement-v3-20260921` completed all 323,821 operations. It retains
      original object versions and uses 256 workers for read checks. Recent full batches took
      36 to 41 seconds per 1,000 keys. The read benchmark improved, but full batch time did not
      improve. The initial final-verification Job found the twelve Finder metadata keys. After
      their retirement, the verifier passed with no findings. The persisted reports, S3
      mirrors, and controller configuration also passed checks before restoration. Evidence:
      `retirement-final-verifier-review.json` in the migration artifact directory.
    - Preserve the distinct legacy Cd and H5 COGs under their approved Ce and H4 set paths.
      Keep stable dataset IDs and explicit historical provenance. The March 18 P and January 7
      I360 demonstration records are fixture exceptions, not physical migration candidates.
  - [x] Accept all pending proposed sets and queue eligible processing. The acceptance manifest
        contains 63 sources and 110,804 verified objects. Queue 42 native-image sources as 32
        datasets. Preserve 21 processing holds and twelve unassigned review holds. Six combined
        missions have camera, timing, and visual-overlap evidence. Process the two February 8
        sources separately because their sampled camera angles differ. Keep source folders
        fixed during processing. Store mission outputs separately and retain every boundary
        association. Controller v9 has all 32 new datasets queued, with no errors. The prior 21
        execution records are unchanged, and the live checkpoint matches S3. Nineteen job tests
        and both reviews pass. Evidence: `tmp/sorting-accept-all-20260920/` and
        `m3m-accept-all-20260920/` in the reports prefix.
  - [ ] Verify the accepted batch through reconstruction, COG publication, and live raster
        coverage. Inspect cross-source registration for the six combined missions. Resolve the
        21 processing holds through frame extraction, source recovery, or the recorded scope
        review. Physical sorting and boundary-clipped views remain separate follow-ups.
  - [ ] Replace the acceptance controller native-root transfer overlay with a tested option in
        the transfer owner before reuse. Preserve nested source files, while excluding them
        from another capture date. See `tmp/sorting-accept-all-20260920/transfer-overlay.py`.
  - [x] Review ten April 29–June 3 M3M captures with fourteen same-day companions. Verify
        15,711 primary files and 20,378 source files overall. Seven sets have nine proposed
        associations. Big 3 video coverage is 94.423%. May 29 still coverage is Ca 93.747%, Cb
        97.973%, and Cc 90.450%. Two Cb video sets qualify through that same-day group. Keep
        June 2 Cb at 31.413%, June 3 Ca at 69.874%, and B North at 33.378% incomplete. Three
        transit-loop sets remain unassigned. Retain the May 25 frame-export processing hold.
        Video estimates use audited pitch ranges and buffered scan regions, excluding return
        paths even when pitch stays fixed. No files moved. Evidence:
        `tmp/sorting-older10c-20260919/` and `m3m-older10c-20260919/` in the reports prefix.
  - [x] Review ten March 3–26 M3M captures with four same-day companions. Verify 5,382 primary
        files plus three preserved upload chunks, and 15,501 total source objects. Propose nine
        associations across six sets, all retaining an incomplete boundary. March 3 G qualifies
        through a 99.911% same-day union, but N remains 68.584%. March 25 F union is 72.264%.
        March 26 Big 3 and Big 4 unions are 80.043% and 42.651%. Keep four video-led sets
        unassigned and two proposed sources on integrity hold. Use MRK still positions only for
        these estimates. Four March 25 MRK clocks are invalid, so relative photo timing remains
        unresolved. No media moved. Evidence: `tmp/sorting-older10b-20260919/` and
        `m3m-older10b-20260919/` in the reports prefix.
  - [x] Review ten older M3M sets from January 17 through February 19 with three sorted
        same-day companions. Verify 13,092 primary files and 22,336 files including companions.
        Propose five sets for Cd, Cb, Cb/Cc, and P. January Cd union is 94.550%. February 8
        Ca-Cc union is 99.982%, including the sorted Ca companion. P union is 88.740%. Hold the
        Cc perimeter pass and four video-heavy captures because convex enclosures do not
        establish interior coverage. Keep six boundary associations proposed. No media moved.
        Evidence: `tmp/sorting-older10-20260919/` and `m3m-older10-20260919/` in the
        map-ingestion reports prefix.
  - [x] Separate the weekly checksum audit from nightly upload. The installed Studio agents
        retain the 02:00 upload and run the audit independently on Sunday at 04:00. Uploads
        release the media lock after copying. Installed schedule checks and the audit dry run
        passed. Evidence: `tmp/separate-checksum-audit-20260920/`.
  - [ ] Add independent checksum-audit watchdog monitoring. Read the separate
        `checksum-audit-state.json` without changing the nightly-upload alert identity.
  - September 20 local scratch: new approvals use sequential download, ODM, and verified upload
    containers in one Pod. The approved 141-image March 25 pilot started on local XFS. Retain
    the four existing CephFS processors. Controller v10 adopts the pilot and migrates queued
    entries only. Local retries download sources again. Peak resources remain reserved
    throughout each Pod. Completion and publication evidence remain open until the pilot
    finishes. Evidence: `tmp/odm-local-scratch-20260920/`.
  - [ ] Enable local PVC scratch for separate ODM stage Pods. The September 20 1 GiB
        `local-storage` probe remained unbound. The scheduler found no matching volumes on 266
        nodes. Other nodes failed scheduling constraints. The class has no dynamic provisioner.
        Arrange eligible local volumes or a local provisioner, then verify cross-Pod
        persistence, NVMe backing, and cleanup after upload verification. The test Pod and PVC
        were deleted. Evidence: `tmp/odm-local-pvc-probe-20260920/`. Production jobs were
        unchanged.
  - September 19 recovery: controller v7 replaced the shared two-dataset cap with four ODM
    slots and six active workspaces. June 26 B North passed its previous band-matching failure.
    June 1 Big 4 resumed its partial download with byte verification. July 3 Ca–Cc advanced to
    upload. The checkpoint has nine completed, six active, four queued, and two geometry holds.
    Big 4 byte verification then found 106 differing local files and 1,629 matches. A second
    repair preserves the differing files, forces their transfer, and requires a full byte
    check. The quality controller v8 retains separate stage limits and uses a larger scratch
    budget. Review reconciliation scanned 50 records for 118 unsorted capture names. Name
    mentions do not prove approval. Retain all unaccepted sorting proposals.
  - September 18 execution instruction: apply the 35 approved assignments now and verify the
    pipeline. This supersedes the earlier move deferral below. Keep the four pending proposals
    and all mixed holds outside execution. The pinned approval contains 46,385 files and
    711,838,501,493 bytes. Preserve all individual coverage estimates, same-day groups, and the
    14 complete, 18 group-qualified, and three incomplete status tags.
  - September 18 pipeline checks: a fresh extractor run on newly sorted May 27 Big 2 data
    produced 13 successful outputs across ExifTool, GDALinfo, and Rasterio. All 44 completed
    ODM datasets have live STAC items, accessible public COGs, and nonempty pixel statistics
    through the frontend proxy. Deployed the TiTiler reader fix for float rasters with
    byte-valued alpha. Verified a decoded preview, correct transparency, and the deployed
    source hash. All six frontend vegetation-index requests return nonempty tiles through the
    public HTTPS route. Four regression tests pass in the pinned TiTiler image. The older
    December 16 H4 COG failure remains a separate recovery task.
  - [x] Apply all 35 approved cloud assignments and align their Mac Studio folders. Verify all
        46,385 destination files and preserve local device, inode, size, and modification time.
        Both held upload chunks remain. Publish and read back the merged copy report in S3 and
        WebDAV, retaining all 106,094 operations. Release both operation locks after
        verification. The Mac uploader resumed its coordination wait at 14:32 UTC. Cloud
        receipts: `m3m-apply-20260918-execution-03/`. Publication receipts:
        `m3m-apply-20260918-publication/`. Both folders are in the map-ingestion reports
        prefix. The S3 endpoint rejected correct conditional-update ETags. Recovery used the
        shared writer lock, exact prior-byte checks, immutable backups, and full readback.
        WebDAV retained its conditional update. This guard requires cooperating S3 writers.
  - [x] Verify registration for all 35 approved S3 inventories in an isolated report catalog. A
        repeat skips all 35 duplicates. Fresh upload selection first found 26,339 existing
        legacy baselines still bound to unsorted paths. Carry those exact snapshots after
        source ETag, size, local identity, and timestamp checks. Preserve the original database
        backup. The repeat uses the actual updated Mac baseline and a fresh cache. It selects
        zero of all 46,385 moved files and creates no baselines. Resume the scheduled uploader
        after this check. Automatic baseline carry for future moves remains a separate task.
  - [x] Refresh both full inventory reports after publication. Sorted run
        `c562c299-ec6f-4c41-8e07-d580e376ff2d` passed all 332 steps. Unsorted run
        `b3b4a01a-ad05-42bf-939e-1c13cf2cddff` passed all 121 steps. Verify all 35 destination
        sets and 46,385 file keys and sizes. No approved source set remains in the unsorted
        review table. The sorted report retains 15 sets with heuristic split, continuation, or
        grouping findings alongside the approved assignments. Keep those findings in the
        evidence. The actual scheduled Mac upload completed at 15:31:29 UTC. Its full upload
        and sorted trees selected zero files after reconciliation. Applied report:
        `/Users/josephording/Downloads/ihv-m3m-applied-2026-09-18/index.html`. Cloud report
        folder: `m3m-applied-20260918/` in the map-ingestion reports prefix. The broader
        source-review queue remains open. New full ODM processing was not launched.
  - [x] Review ten remaining July and earlier M3M holds with 21 same-day companions on
        September 22. Propose 18 boundary associations and verify 52,636 unchanged source
        objects. July 8 Big 3 reaches 94.05%. July 13 Big 2 and Big 3 reach 97.63% and 97.70%.
        June 1 Big 2 reaches 98.00%. Keep March 26 Big 3 and Big 4 incomplete at 80.04% and
        42.65%. June 3 P remains incomplete at 57.00%. Keep July 13 native Big 4 geometry
        separate from its B North video. The B North video-only union is 47.33%. Native
        coverage within the same-day Big 1 scan brings the sorting union to 100%, without
        removing video processing holds. Retain the July 24 H4-video/H5-photo move hold. No raw
        moves, catalog changes, or new ODM jobs occurred. Report:
        `tmp/sorting-next10d-20260922/index.html`. Cloud report folder:
        `m3m-next10d-20260922/`.
  - [x] Review ten June 22–July 8 M3M captures and 17 same-day companions on September 22.
        These ten captures were previous mixed-boundary holds. Record 20 proposed associations
        and verify 43,279 unchanged source objects. Big 3 unions are June 22 93.90%, June 29
        93.89%, and July 8 94.05%. Big 2 unions are June 22 97.95%, June 29 97.20%, and July 8
        97.35%. Keep June 26 P and F incomplete. Retain two oblique-video processing holds, the
        July 3 P/Q recovery hold, and the June 26 `1243_006` upload-fragment move hold. No raw
        moves or new ODM approvals occurred. Report: `tmp/sorting-next10c-20260922/index.html`.
        Cloud report folder: `m3m-next10c-20260922/`.
  - [x] Correct the temporary review filter that split native passes at concave boundary edges.
        Use buffered regions as anchors for continuous survey intervals. Split at another
        reviewed region. Rebuild both earlier September 22 reports and retain rejected
        evidence. The June 17 Big 3 union is 93.79%, replacing the incorrect 81.54%. The June 8
        Big 3 estimate is 96.94%, replacing the incorrect 84.67%. Verify the July 8 regression
        and all three batch validations. Evidence:
        `tmp/sorting-next10c-20260922/correction.json` and `big3-comparison.png`.
  - [x] Review ten June 12–19 M3M captures and five same-day companions on September 22, 2026.
        Record nine proposed sets with 14 boundary associations. Hold June 17 `1519_007` near
        Cc. Three native still sets have proposed assignments. Seven video-led sets retain
        processing holds. The June 17 Big 2 union is 98.83%. The corrected Big 3 union is
        93.79%. Big 4 is 96.84%. June 12 `1152_004` covers F 90.14% and B South 81.55%. Keep
        its B South tag incomplete. Same-day Big 1 coverage qualifies the Ca video group, but
        does not remove its processing holds. Verify 21,204 unchanged source objects. No moves,
        catalog changes, or processing approvals occurred. Report:
        `tmp/sorting-next10b-20260922/index.html`. Cloud report folder:
        `m3m-next10b-20260922/`.
  - [x] Review ten June 5–12 M3M captures and eight same-day companions on September 22, 2026
        UTC. Propose 20 boundary associations with individual, uncovered, union, and
        best-individual estimates. Five native still surveys have proposed assignments. Five
        oblique-video sets retain processing holds. The June 8 1156 set covers 96.81% of Big 4.
        Its Big 2 strip reaches 98.59% with the sorted 1122 companion. Keep Cc incomplete for
        June 5 1151 (81.95%) and June 12 1036 (81.41%). Exclude transit through reviewed scan
        regions and retain exact point ranges and source hashes. Verify 31,006 unchanged source
        objects. No moves, catalog changes, or processing approvals occurred. Report:
        `tmp/sorting-next10-20260922/index.html`. Cloud report folder: `m3m-next10-20260922/`.
  - [x] Carry June 12 `DJI_202606121152_004` into the June 12–19 primary sorting review. Its
        reviewed estimates are F 90.14% and B South 81.55%. Keep both scan regions and the raw
        folder.
  - [x] Withdraw the proposed June 8 `DJI_202606081322_003` catalog correction. Continuous
        survey intervals confirm the stored Big 3 estimate of 96.94%. The incorrect 84.67%
        value came from the temporary review filter. No live catalog value was changed.
        Preserve its existing assignment and processing history. Evidence:
        `tmp/sorting-next10b-20260922/big3-reconciliation.json`.
  - [x] Carry July 8 `DJI_202607081306_003` into primary sorting review. Propose Big 3 and Big
        4, at 63.23% and 96.83% individual coverage. Its Big 3 union with `1234_002` is 94.05%.
        Assignment and processing approval remain separate.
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
  - [x] Generate a GPS comparison image for each M3M, Mini, and i360 capture in the report
        snapshot, including deferred NO_GPS sets. The gallery has 434 physical sets: 207 M3M,
        64 Mini, and 163 i360. It contains 381 GPS maps and 53 deferred NO_GPS cards. All 86
        former report-metadata gaps now have recovered GPS. Separate grouped i360 report rows
        into their physical capture folders. Use current PostGIS boundaries and display
        aliases, keep file tracks separate, and identify single-point GPS. No media moves or
        assignments were applied. All PNGs decode, image paths are unique, and gallery links
        resolve. Local gallery:
        `/Users/josephording/Downloads/ihv-capture-gps-gallery-2026-09-13/index.html`. The
        bundle includes the input snapshot, manifest, and repeatable rendering scripts.
        Automatic pipeline regeneration remains unconfigured. The reports prefix also contains
        `capture-gps-gallery-20260913.zip` and its verification JSON. Cloud readback matches
        the local bundle SHA-256. Repository lint passed.
  - [x] Recover GPS for 86 sorted i360 sets skipped by the report's 5 GB embedded-GPS limit.
        Extract all 94 INSV files in Kubernetes. Metadata range reads recover the tracks
        without downloading 2.12 TB of videos. A full-file pilot confirms matching GPS fields.
        Exclude unverified container fields from the ranged results. Verify full-track and
        500-point caches. Deploy cache lookup before the media-size limit and prove reuse with
        a one-byte limit. Rebuild the 97 physical sets in the affected grouped-report closure
        and verify their caches. Regenerate the 434-image gallery with no report-metadata gaps
        and verify the cloud bundle. Full repository checks pass, including 3,694 main tests
        and 126 Dagster tests. Review blockers were resolved before the report refresh.
        Evidence: `i360-gps-recovery-20260914-verification.json` and
        `capture-gps-gallery-20260913-verification.json` in the map-ingestion reports prefix.
        Exclude all seven correction-backup fragments from capture-gallery discovery.
  - [x] Remove the 5 GB GPS exclusion and use automatic S3 metadata range extraction. Sorted
        and unsorted cluster scans have no media-size exclusion by default. INSV files use
        verified trailer ranges through both shared loaders. Photos retain header-range
        extraction. Unsupported layouts use full files, with one video staged at a time. Failed
        transfers raise errors instead of producing cached no-GPS results. Deploy both services
        and the run launcher. Verify direct, batch, and uncached sorted-report extraction
        against the saved full-file GPS reference. Both reviews pass. Validation passes: 25
        focused tests, 3,705 main tests, and 126 Dagster tests. Evidence:
        `i360-auto-range-verification-20260914.json` in the reports prefix.

  - [x] Regenerate the capture gallery automatically after routine metadata-report updates. The
        Imagery status row now has a Sources button linking to `/sources/`. Each sorted or
        unsorted metadata step publishes its GPS plot. Complete root reports reconcile the
        inventory and deferred NO_GPS cards. Scoped reports cannot remove unrelated entries.
        Observation timestamps preserve newer results during older refreshes. The live gallery
        contains 434 captures: 263 sorted, 118 unsorted, and 53 NO_GPS. All 381 GPS captures
        retain GPS. A real H4 extraction automatically published its card, and reconciliation
        removed its stale unsorted entry. Browser checks cover placement, filtering, images,
        and filter retention during refresh. Both reviews pass. The isolated full gate passes
        4,100 main tests and 147 Dagster tests, with four existing TiTiler skips. Isolation
        excludes concurrently added Dragino prose that fails the shared checkout's prose gate.
        Evidence: `sources-gallery-20260918/` in the map-ingestion reports prefix. Working
        files stay under the ignored project folder `tmp/sources-gallery/`.
  - [x] Review the six August 4 and August 11 M3M captures. Record ten user-confirmed boundary
        associations across five sets and propose Big 4 for August 11 `1232_006`. Verify all
        18,082 source keys, sizes, and ETags twice. August 4 coverage for Bigs 1–4 is 98.601%,
        97.348%, 95.831%, and 92.131%. The two confirmed August 11 captures cover Bigs 1–3 at
        98.604%, 97.068%, and 91.122%. The third covers Big 4 at 96.779%. Preserve individual
        and same-day union estimates, including uncovered percentages. Exclude 28 nested August
        7 files from August 4 `1242_006`; all match counterparts in the standalone August 7
        folder by size and ETag. Retain them without deletion. The earlier Ca–Cc trace in that
        gallery card came from this nested track. Other geometric intersections do not grant
        route assignments. No media moved. Evidence: `m3m-august-review-20260918/` in the
        map-ingestion reports prefix. Both evidence reviews pass. Readback confirms the four
        published artifacts. Before collector reuse, bind each sidecar read to its listed ETag
        and use one shared assignment record for collection and rendering. No production code
        changed.
  - [ ] Exclude nested captures from other dates in source GPS summaries and gallery plots.
        Refresh August 4 `1242_006` after that guard is deployed. Its review geometry already
        excludes the August 7 fragment; the existing gallery plot still contains both tracks.
  - [ ] Support one same-day mission across multiple boundaries. Retain source folders and full
        RGB and multispectral mosaics. Add boundary-clipped views and an All view. Count each
        product once. Measure final coverage from valid raster pixels. Keep August 7 outside
        the August 4 group and check image overlap before joint processing. Infer mission
        continuations from actual image or flight-log time intervals, spatial overlap, and
        compatible capture settings. Use gaps between one set's end and the next set's start.
        Keep separate survey sessions distinct, even on the same day. Retain member intervals
        and the reason for each group; avoid chains that merge unrelated flights across a day.
        Folder names and upload times are not sufficient.
  - [x] Use the title IHV Capture GPS Gallery and group capture cards by day, newest first.
        Show visible counts on each date heading and hide empty dates during filtering.
        Preserve filter values on refresh. Keep all physical captures separate. Both reviews
        and 15 focused checks pass. Browser checks cover date order, counts, empty results, and
        retained search filters after a changed manifest. Deploy frontend image
        `sha256:235b0e724a872e6b7c6e25d2daeefbfb4b72566fdf06db67d72d64e7b9718299`. Evidence:
        `tmp/gallery-days-20260918/`. The full gate remains blocked by the imported Dragino
        files recorded above; no new full-gate result is claimed.
  - [x] Label gallery GPS filters and cards as GPS available, GPS absent, and No GPS. Keep
        filter values and classifications unchanged. Explain that absent GPS can await
        extraction or cataloging, while No GPS means a reviewed absence. Deploy frontend image
        `sha256:60d6971bfecd031021ac361c9b78728f12e354039649deb1dcb1ae46405cbe9e`. Both reviews
        and 15 focused checks pass. The full gate remains blocked by the imported Dragino files
        recorded above. Live browser checks confirm 381 GPS available, zero GPS absent, and 53
        No GPS captures. Each filter works and resets to all 434 captures.
  - [x] Review the next ten M3M captures after July 13: five from July 14, four from July 15,
        and July 20 `1033_001`. Verify 10,466 files (213,785,501,850 bytes), plus five same-day
        companions, for 22,094 verified files. Record proposals without moving media. Six sets
        remain incomplete. July 14 estimates: Ca–Cc `1110_001` 23.580% and `1141_002` 23.442%,
        with 47.022% union; B North `1211_003` 41.805%; P `1241_004` 25.717%; F `1301_005`
        34.943%. July 15: Ca–Cc `1031_001` 97.738%; B North `1057_002` 99.023%; P/Q `1114_003`
        98.707% and 96.529%; F `1133_004` 89.499%. July 20 `1033_001` covers Big 1 at 98.607%
        and Big 2 at 29.363%. Its companion `1110_002` brings Big 2 to 97.390%; that companion
        and `1144_003` bring Big 3 to 93.952%. The last companion covers Big 4 at 96.832%.
        Their capture gaps are 3m16s and 7m27s. Later H2/H4 captures stay separate. Keep P/Q
        and Big route associations together in each source record, with separate source
        folders. Both companion sets were inspected for this batch; their proposed assignments
        still need approval. Remove July 14 return frames from estimates using the recorded
        scan-pitch ranges. Remove the July 15 P/Q straight return leg; it does not complete F.
        Preserve the excluded evidence. Flag one empty RGB SRT and a roughly one-hour
        MRK/photo-filename clock difference. Do not infer groups across clock sources. Reports
        include covered and uncovered estimates, membership, timestamps, and exact source
        identities. Evidence: `m3m-next10-20260918/` in the map-ingestion reports prefix;
        working files stay under `tmp/sorting-next10-20260918/`. Next unreviewed capture: July
        23 `1342_008`. Both reviews pass. S3 readback verifies the report, CSV, evidence
        archive, and plots. Before collector reuse, bind manual index exclusions to one
        telemetry key/hash and retain separate intervals for each clock source in a
        mixed-source capture.
  - [x] Apply the user-approved 85% coverage threshold and accept the last batch. The current
        policy is `ingestion/capture_coverage_policy.json`: individual coverage at least 85%,
        or a same-day group union strictly above 85%. Keep unrounded estimates and count
        overlap once. Three incomplete records become complete, and five group-qualified
        records become individually complete. Historical receipts and physical object tags
        retain their earlier values; the new assessment governs current review status. Approve
        all ten July 14–20 captures and both July 20 companions: 12 sets, 16,809 files. All
        current source keys, sizes, and ETags match. Eight single-boundary sets have native
        approval plans for 4,953 files; all eight destination prefixes are empty. Preserve the
        four mixed-boundary approvals without inventing a single destination. Their destination
        plans await the mission layout. Keep moves deferred until source review is complete.
        Evidence: `m3m-85-approved-20260918/` in the reports prefix.
  - [x] Review the next ten captures from July 23–27 under the 85% policy. Verify 14,079
        primary files (217,975,740,700 bytes), plus three companions, for 17,694 files. Six
        primary sets qualify and four remain incomplete. July 23 B North: `1342_008` 38.729%,
        `1420_009` 13.505%, union 39.727%. July 23 Ca: `1448_010` 48.767%, `1521_011` 18.261%,
        union 55.535%. July 24 Ca–Cc `1118_012` covers 97.956%, F `1154_013` 89.454%, B North
        `1209_014` 98.915%, and P/Q `1228_015` 98.541% and 96.698%. July 27 `1158_001`,
        `1233_002`, and companion `1308_003` cover Bigs 1–4 at 98.659%, 97.366%, 94.258%, and
        96.858%. Their gaps are 6m46s and 5m34s. These new assignments remain proposed. Keep
        the prior July 24 mixed H4/H5 hold and July 27 sorted H4 approval unchanged. Exclude
        return frames and the P/Q return leg using recorded ranges and telemetry hashes. Keep
        mixed clock intervals separate. Evidence: `m3m-next10b-20260918/` in the reports
        prefix. Both reviews pass. All 26 published objects pass exact S3 readback. Six
        approval tests, threshold checks, and geometry checks pass. Before script reuse, derive
        exclusion ranges and threshold labels from their recorded policy fields. No media
        moved. Next review: July 30 `1208_001`, `1248_002`, and `1322_003`.
  - [x] Record the user's acceptance of the July 23–27 batch: ten primary sets and the July 27
        `1308_003` companion. The 11 approved sets contain 16,668 files. Fresh keys, sizes, and
        ETags match. Seven standard destination plans contain 4,948 files, and their
        destinations are empty. Four mixed-boundary approvals await the mission layout. Keep
        the July 24 H4/H5 hold separate. No media moved. Evidence:
        `m3m-next10b-approved-20260918/` in the map-ingestion reports prefix.
  - [x] Review the next ten sets from July 30 through August 17, plus two August 17 companions.
        Verify 15,106 primary files (238,969,137,228 bytes), or 18,964 files with companions.
        Seven primary sets qualify and three remain incomplete. July 30 Ca–Cc row videos
        `1208_001`, `1248_002`, and `1322_003` cover 25.979%, 21.108%, and 26.929%, with a
        54.543% union. These are camera-track estimates, not optical coverage. August 7 Ca–Cc
        `1139_001` covers 97.668%, B North `1204_002` covers 99.186%, and P/Q `1222_003` covers
        98.663% and 92.896%. August 17 `1153_001`, `1221_002`, and `1248_003` together cover
        Bigs 1–4 at 98.424%, 97.172%, 93.982%, and 96.680%. Their MRK gaps are 4m17s and
        10m42s. August 17 F `1320_004` covers 89.023%. Companion B North `1334_005` covers
        99.319%, and Ca–Cc `1349_006` covers 97.487%. All 12 sets and their 16 boundary
        associations remain proposed. The July 30 telemetry hashes and retained scan ranges are
        recorded. Existing August 4 and August 11 reviews remain unchanged. Evidence:
        `m3m-next10c-20260918/` in the reports prefix. No media moved. This reaches the last
        date in the current M3M gallery. Reconcile older holds and review coverage before
        declaring the source-review queue complete.
  - September 18 closeout: all 24 objects from the accepted July 23–27 batch and the next
    review pass exact S3 readback. Both reviews pass. Six approval tests and source, coverage,
    and geometry checks pass. Scoped format and prose checks pass. Root lint still fails on the
    imported Dragino files tracked above. Evidence: `tmp/sorting-next10c-20260918/`.
  - [x] Compare July 27 H4 multispectral quality with controlled ODM reruns. Test 32 matching
        neighbors, ultra feature quality, and 20,000 minimum features against an unchanged
        control. All four runs use the same 335 source images and pinned ODM 3.6.2 image. The
        control reconstructs 59 of 67 positions, 32 neighbors retains 59, ultra retains 48, and
        20,000 features retains 62. Full renders have H4 gaps of 10.08% for the control, 6.05%
        for 32 neighbors, and 14.27% for 20,000 features. The 32-neighbor image fills some gaps
        with severely bent rows and seams. No candidate warrants replacement. Published layers
        and production defaults remain unchanged. Source and single-variable checks pass.
        Evidence: `tmp/h4-quality-tests-20260919/`; archive destination: `h4-quality-20260919/`
        in the map-ingestion reports prefix.
  - [x] Inspect omitted July 27 H4 eastern frames, overlap, and primary-band detail. Read all
        67 green images and all bands at 14 positions. Consecutive problem intervals span about
        19–23 metres and usually have zero shared tracks despite attempted matching. The
        omitted green frames retain visible detail and 10,059–15,000 detected features. Capture
        spacing and weak connectivity are the leading explanation. Footprint estimates depend
        on unknown canopy clearance; no complete causal proof or repaired mosaic is claimed.
        Evidence: `tmp/h4-frame-inspection-20260919/` and the matching reports prefix.
  - [ ] Confirm July 27 H4 flight settings and canopy clearance before another salvage test.
        Consider RGB-guided or alternate-primary reconstruction, with geometry checks before
        replacement. Preserve the published layer. Keep artifacts separate by asset class and
        run ID because RGB and multispectral share the derivatives archive path.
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
  - September 17 review checkpoint: all 19,793 source files across 14 M3M sets still match the
    saved keys, sizes, and ETags. All nine proposed destination prefixes were empty. The user
    then approved five Big 2 proposals and one H4 proposal, covering 16,639 files
    (164,911,693,338 bytes). The three H2 assignments remain approved and deferred. Five
    smaller flights still need individual review. No media moved. Fresh inventory and
    comparison evidence: `/tmp/ihv-sorting-resume-20260917/verification.json`. The September 13
    GPS assessment remains the basis for the proposed labels. Recheck under the shared lock
    before moves.
  - Saved the September 17 approvals as `m3m-six-approval-20260917.json`,
    `m3m-six-intake-20260917.json`, and `m3m-six-deferred-20260917.json` in the reports prefix.
    Cloud readback matches all three local records. Both reviews pass. Keep all six sets
    separate. The complete deferred queue now contains 13 sets and 25,625 files
    (269,898,048,144 bytes). Recheck all sources and destinations under the shared lock before
    any move. No media move job was launched.
  - The user approved four smaller flights from the Big 2 assessment. Assign H4 to May 29
    `DJI_202605291316_003`, June 3 `DJI_202606031418_006`, and July 20 `DJI_202607201400_005`,
    plus H1 for June 1 `DJI_202606011140_001`. Hold July 24 `DJI_202607241301_016` for a
    mixed-set decision. Both RGB photo GPS positions are in H5 and match the MRK positions.
    Their gimbals point about 35 degrees down. Later video tracks cover H4 and the H2 edge. Do
    not infer a whole-set H4 assignment from sample percentages. The four approved sets contain
    470 files (31,780,600,505 bytes). Their approval, intake, and deferred records use the
    `m3m-four-*-20260917.json` names in the reports prefix. Cloud readback matches all three
    local records. Both reviews pass. The full deferred queue now contains 17 sets and 26,095
    files (301,678,648,649 bytes). No media moved. Evidence: `/tmp/ihv-m3m-four-20260917/`. The
    July 24 set remains unapproved.
  - Continue with the Big 3 and Big 4 route review. The September 17 report has 153 active M3M
    sets, including the 17 approved sets that await moves. Full MRK extraction and current
    PostGIS boundaries support four proposals: May 27 `DJI_202605271438_005` to Big 3, May 27
    `DJI_202605271502_006` and `DJI_202605271529_007` to Big 4, and June 1
    `DJI_202606011448_004` to Big 4. Preserve all four as separate sets. They contain 7,886
    files. These assignments remain unapproved. All 13,099 source files across the six assessed
    sets match the report keys, sizes, and ETags. Hold March 26 `DJI_202603261335_001`, which
    crosses Big 3 and Big 4. Also hold June 1 `DJI_202606011407_003`, which captures Big 3 and
    southern Big 2. These are capture passes, not only travel between blocks. Full tracks,
    manifests, and current boundary evidence: `/tmp/ihv-m3m-four-20260917/`.
  - [x] Apply the user-requested completeness policy to all 21 approved deferred M3M sets. Use
        assigned-boundary area covered by the GPS footprint, not the percentage of GPS points
        inside it or the older boundary-sample score. Tag individual coverage below 90% as
        incomplete. A documented group qualifies only when its footprint union covers more than
        90%. Exactly 90% is complete for an individual but does not qualify for the group
        exception. Count overlap once. Keep each capture separate and retain group membership
        and estimates. The current queue has nine complete sets, seven group-qualified sets,
        and five incomplete sets. The three group unions cover 98.619% for May 27 Big 2,
        97.951% for June 22 Big 2, and 99.172% for May 27 Big 4. Individual incomplete
        estimates: June 1 Big 2 `DJI_202606011327_002` 85.688%, June 17 Big 2
        `DJI_202606171244_002` 87.268%, May 29 H4 `DJI_202605291316_003` 50.180%, June 3 H4
        `DJI_202606031418_006` 89.639%, and July 20 H4 `DJI_202607201400_005` 27.965%. These
        are GPS-footprint estimates, not image-coverage proof. Use this rule for subsequent
        review batches. Unknown coverage must stay unknown.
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
  - The next six-flight review checks June 8, June 17, and June 22 with current full MRK tracks
    and boundaries. All 15,434 source files match the saved report identities. Propose June 8
    `DJI_202606081322_003` for Big 3, with 96.943% estimated area coverage and 2,559 files. The
    other five sets have capture passes across multiple routes and remain held for separate
    assignment review. Their largest-route coverage estimates are 96.814%, 65.706%, 96.838%,
    98.671%, and 96.764%; high coverage alone does not settle mixed-route assignment. Evidence:
    `/tmp/ihv-m3m-next-20260917/`. The June 8 Big 3 proposal is now approved below.
  - September 17 next-ten checkpoint: approve June 8 `DJI_202606081322_003` for Big 3. Its
    2,559 files add 24,938,822,588 bytes and 96.943% estimated coverage. The current deferred
    queue has 22 sets, 36,540 files, and 404,987,165,629 bytes: 10 complete, seven complete by
    group, and five incomplete. Use `m3m-coverage-approval-20260917-v2.json` and
    `m3m-deferred-queue-20260917-v2.json`. The v2 assessment and HTML/CSV/JSON reports preserve
    the prior 21 records and add the approved capture. Cloud readback matches all nine approval
    artifacts. No media moved.
  - Review the next ten captures in date order: eight June 26 sets and the first two June 29
    sets. Propose June 26 `1026_001`, `1057_002`, `1126_003`, and `1310_007` for C High PG.
    Their estimated area coverage is 34.273%, 32.669%, 19.546%, and 98.100%. The first three
    form the previously documented video continuation group. Its union covers 63.510%, so all
    three remain incomplete. The later photo survey stays separate from that video group.
    Propose June 26 `1144_004` and `1337_008` for B North, at 52.944% and 99.507%. These six
    proposals contain 5,038 files and were approved at the September 18 checkpoint below. Four
    assignments have planned incomplete tags. The four mixed captures in this batch remain
    held.
  - Hold four mixed captures: June 26 `1213_005` covers P (45.406%) and B North (26.079%);
    `1243_006` covers F (36.804%) and P (10.964%). June 29 `1149_001` covers Big 1 (98.669%)
    and Big 2 (33.264%); `1224_002` covers Big 2 (63.939%) and Big 3 (32.121%). These values
    estimate each boundary separately. Held captures have no assigned boundary or coverage tag.
    All 12,091 reported source files match size and ETag. Three extra upload-chunk objects
    remain in June 26 `1026_001`, `1057_002`, and `1243_006`. Keep them outside proposed copy
    plans and reconcile them before any move. All six proposed destinations are empty. The
    sorted scan checked 219,076 objects and found no matching source filenames. Reports:
    `m3m-ten-review-20260917.{html,csv,json}`, `m3m-ten-measurements-20260917.json`, and
    `m3m-ten-pending-20260917.json`. The CSV includes 14 boundary estimates for ten captures.
    Local evidence: `/tmp/ihv-m3m-ten-20260917/`. Preserve separate folders and defer all media
    moves until source review finishes.
  - September 18 checkpoint: approve all six June 26 proposals from the preceding review. Add
    5,038 files and 137,312,063,524 bytes. Preserve their two complete and four incomplete
    coverage tags. The current deferred queue contains 28 sets, 41,578 files, and
    542,299,229,153 bytes: 12 complete, seven complete by group, and nine incomplete. Use
    `m3m-coverage-approval-20260918.json` and `m3m-deferred-queue-20260918.json`. Preserve the
    two extra chunk objects in the approved source folders as holds before moves. Fresh source
    checks match all planned files and both known extras. Destinations are empty. The seven
    approval and coverage artifacts pass cloud readback. No media moved.
  - Review the next ten captures: June 29 `1255_003`, eight July 3 sets, and July 8 `1157_001`.
    Propose July 3 `1123_001` for C High PG (97.667%) and `1154_002` for B North (98.668%).
    Propose July 3 `1255_005` for F (36.754%), `1323_006` for P (36.362%), and `1352_007` for B
    North (49.082%), all incomplete. Propose `1423_008` and `1452_009` for C High PG, at
    26.759% and 40.088%. Their documented video continuation group covers 63.242%, so both
    remain incomplete. Keep the photo survey separate from this video group. These seven
    assignments contain 4,807 files and 169,539,272,340 bytes. They are approved in the second
    September 18 checkpoint below.
  - Hold June 29 `1255_003` across Big 3 (61.765%) and Big 4 (96.842%). Hold July 3 `1213_003`
    across P (98.714%) and Q (93.874%). Hold July 8 `1157_001` across Big 1 (98.556%) and Big 2
    (25.519%). High coverage does not settle a mixed assignment. All 12,834 source files match
    size and ETag, with no extra objects. Reports contain 13 numeric boundary estimates for ten
    captures. Use `m3m-ten-review-20260918.{html,csv,json}`,
    `m3m-ten-measurements-20260918.json`, and `m3m-ten-pending-20260918.json`. Evidence and
    scripts: `/tmp/ihv-m3m-ten-20260918/`. A raw report download was truncated. Compressed
    downloads now verify remote byte counts and SHA-256 before parsing or saving. Keep all
    media moves deferred until source review finishes.
  - Second September 18 checkpoint: approve the seven July 3 proposals from the preceding
    review. Preserve all five incomplete tags and two complete tags. The deferred queue now
    contains 35 sets, 46,385 files, and 711,838,501,493 bytes: 14 complete, seven complete by
    group, and 14 incomplete. Use `m3m-coverage-approval-20260918-v2.json` and
    `m3m-deferred-queue-20260918-v2.json`. Retain both earlier chunk holds. All 4,807 newly
    approved source files match size and ETag, with no extras and empty destinations. The
    updated HTML/CSV/JSON coverage reports retain numeric values for all 35 sets.
  - Review the next ten captures: two July 8 sets, four July 12 sets, and four July 13 sets.
    Propose July 12 `1112_001` for C High PG (98.114%), `1145_002` for B North (99.014%), and
    `1223_004` for F (89.993%). These three pending assignments contain 6,597 files and
    65,938,819,937 bytes. Tag F incomplete: its unrounded ratio is 0.8999252171372973. Do not
    round before applying the 90% threshold. No group exception is proposed.
  - Hold seven mixed captures. July 8 `1234_002` covers Big 2 (71.833%) and Big 3 (30.820%);
    `1306_003` covers Big 3 (63.233%) and Big 4 (96.834%). July 12 `1204_003` covers P
    (98.675%) and Q (97.495%). July 13 `1007_001` covers Big 1 (98.662%) and Big 2 (18.695%);
    `1059_002` covers Big 2 (78.868%) and Big 3 (29.558%); `1134_003` covers Big 3 (97.686%)
    and Big 2 (2.963%); `1200_004` covers B North (46.786%) and Big 4 (96.849%). These are
    separate boundary estimates, not approved assignments or coverage tags for the held sets.
    All 25,774 source files match size and ETag, with no extras. The reports contain 17 numeric
    boundary estimates. Use `m3m-ten-review-20260918-b.{html,csv,json}` and
    `m3m-ten-pending-20260918-b.json`. Evidence: `/tmp/ihv-m3m-ten-20260918-b/`. A Kubernetes
    exec stream ended early with unexpected EOF. Report downloads now use separate compressed
    transfers with byte-count and SHA-256 verification and bounded retries. Preserve separate
    folders and defer media moves until source review finishes.
  - Same-day grouping correction, September 18: finish the remaining July 13 capture,
    `DJI_202607131232_005`. Propose its four files (4,381,999,104 bytes) for B North, with
    52.226% individual coverage. Together with `DJI_202607131200_004`, coverage reaches only
    52.267%; this is mostly repeated coverage. The proposal remains incomplete and unapproved.
    Its B South segment is travel, not scan passes. All five July 13 captures are now reviewed.
    The three July 12 proposals remain unapproved.
  - Recheck 55 reviewed unsorted captures through July 13 and the known sorted July 3 F scan.
    Verify 102,322 unsorted source files and 5,043 objects in the sorted F folder. Keep the
    three known extra upload chunks held. The 77 boundary associations form 22 same-day groups.
    Twenty groups exceed 90%. Thirteen cross the threshold only in combination, including ten
    newly recognized groups. Best-individual and union values distinguish these groups from
    groups with an already-complete member. Never combine dates, including for repeats. New
    complementary unions: June 1 Big 2 98.000%; June 17 Big 2 98.833% and Big 3 93.794%; June
    22 Big 3 93.897%; June 29 Big 2 97.202% and Big 3 93.886%; July 3 F 90.205%; July 8 Big 2
    97.352% and Big 3 94.053%; July 13 Big 2 97.625%. The sorted July 3 F scan covers 89.979%
    alone. Its union with the 36.754% video scan crosses 90%.
  - Use `m3m-group-coverage-approval-20260918.json` and
    `m3m-group-deferred-queue-20260918.json` as the current deferred records. Eleven approved
    sets change from incomplete to `complete_group`. All 35 approved assignments, 46,385
    operation identities, and 711,838,501,493 bytes remain unchanged. Status counts are 14
    complete, 18 complete by group, and three incomplete. Both older chunk holds remain in the
    queue. Tags remain planned destination tags; no media moved. Review report:
    `m3m-same-day-review-20260918.html`, with JSON, group CSV, association CSV, and footprint
    plots. The approved-set report uses `m3m-group-coverage-review-20260918.{html,csv,json}`.
    Source evidence and repeatable scripts: `/tmp/ihv-m3m-groups-20260918/`. The scope does not
    claim a complete sorted-archive audit or assessment of earlier captures that have not yet
    been reviewed. Scheduled intake still does not regenerate this manual group assessment.
    Retain it for subsequent reviews and the final approved move batch.
  - [x] Consolidate OFFICE into `IHV/SORTED/OFFICE/` in cloud storage and on Mac Studio. Move
        30 cloud files, delete eight Finder metadata files, and retarget the reconciliation
        ledger. Locally, move 28 files with unchanged inode, size, and mtime, delete two Finder
        files, and restore two missing Mini JPGs from checksum-verified cloud copies. All 38
        retained files (25,642,445,578 bytes) match local paths and sizes. The old OFFICE
        folder is absent in both locations. Shared destination builders and the installed
        nightly parser use the top-level collection. Both services match tested source hashes;
        the Mac parser passes a real move and idempotent repeat. Validation passed 3,694
        general tests, 126 Dagster tests, and 11 deployment tests. Both reviews are clear.
        Evidence: `office-consolidation-20260913-completion.json` in the map-ingestion reports
        prefix.
  - [x] Use readable boundary display labels and hyphenated sorting paths. Displays use `Big 1`
        through `Big 4`; paths use `Big-1` through `Big-4`. Keep `Ca-Cc` in both forms.
        Hyphenate multiword BLOCKS folders and retain canonical boundary identities. Migrate 57
        capture sets and folder markers: all 34,963 cloud objects (960,010,613,608 bytes)
        passed content, tag, and source-removal checks. The old prefixes are empty and
        reconciliation records use the new destinations. Both consumers are deployed; runtime
        source hashes match, and a live copy probe verifies explicit tags before source
        deletion. Validation passed 3,685 general tests, 126 Dagster tests, and 11 deployment
        tests. Both reviews are clear. Durable evidence:
        `boundary-aliases-20260913-verification.json` and
        `boundary-aliases-20260913-tag-runtime-verification.json` in the map-ingestion reports.
  - [x] Delete the 22 Finder metadata files from this migration after user authorization.
        Verify their exact keys, sizes, and ETags before deletion, then confirm absence and
        update the ledger. Future approved folder cleanup deletes `.DS_Store` and AppleDouble
        `._*` files instead of archiving them. Evidence:
        `boundary-aliases-20260913-finder-cleanup-verification.json`.
  - [x] Rename existing local sorted folders to the boundary path aliases. Connect through
        UniFi Teleport and bind SSH to its assigned address; the Mac is `ihv@192.168.1.200`.
        Under the shared local lock, rename 34,939 files with unchanged inode, size, and mtime,
        and delete 23 Finder metadata files. Restore two missing i360 files from verified cloud
        copies. All 34,941 retained cloud files now match local paths and sizes. Both reviews
        are clear. Evidence: `boundary-aliases-20260913-local-verification.json` in the reports
        prefix. The connection procedure is in `storage/README.md`.
  - [x] Sort six approved M3M missions into `UGCS/Big 1/Still boundary/` in cloud storage. Keep
        the May 25 video and photo missions separate, followed by the May 27, June 1, June 8,
        and June 17 sets. Job `m3m-big1-sort-20260913` verified all 14,381 destinations
        (162,028,506,400 bytes), confirmed all source files absent, and saved all 14,381 moves
        in the cumulative reconciliation ledger. All 31 chunks completed without reported
        failures. A fresh filtered inventory found 153 active M3M sets, down from 159. Both
        batch reviews are clear. Durable evidence: `m3m-big1-verification-20260913.json` and
        `m3m-big1-copy-20260913.json` under the map-ingestion reports prefix. Local proof:
        `/tmp/ihv-m3m-big1-20260913/completion-proof.json`.
  - [x] Verify local reconciliation of the six M3M Big 1 sets. All 14,381 destination files
        match expected sizes under `UGCS/Big-1/`. Their old unsorted sources are absent from
        both local volumes. Evidence: `boundary-aliases-20260913-local-verification.json`.
  - [x] Support the slash in canonical Big route names before applying M3M review decisions.
        Preserve `Big 1/Still boundary` through planning, organization, scans, and local
        reconciliation. The former path builder rejected this real route name. Validation
        passed 3,667 general tests, 126 Dagster tests, and 15 focused route tests. Both
        deployed services pass the route round-trip check and match the reviewed source hash.
        The run launcher uses the same immutable image. Durable proof:
        `m3m-big-route-runtime-verification-20260912.json`.
  - [x] Finish the Mini review backlog with five OFFICE captures, one dated NO_GPS clip, and
        one personal photo under `_misc/personal`. Correct the December video and photo already
        filed under I to OFFICE on December 14, using SRT, GPS time, and photo EXIF. Job
        `mini-final-sort-20260912` verified 15 retained files (6,704,194,858 bytes), removed 12
        verified duplicates, and confirmed all 27 old cloud keys absent. The cumulative ledger
        records all 27 moves and corrects older sorted destinations. A fresh filtered listing
        found zero active Mini groups. The NO_GPS clip remains deferred, not assigned. Local
        cleanup under the Mac media lock moved 19 files across both drives and removed 25
        redundant copies after SHA-256 comparisons. All 44 old local paths are absent. Local
        proof: `mini-final-local-verification-20260912.json` in the same report directory.
        Evidence: `/tmp/ihv-mini-final-20260912/mini-final-verification-20260912.json`; the
        report is also published under the durable map-ingestion reports prefix.
  - [x] Sort seven remaining July 20 Mini clips into H4 after user review. Preserve each whole
        video and its sidecars. Batch `mini-july20-sort-20260912` verified all 21 cloud files
        (24,125,418,570 bytes) and removed their unsorted source keys. The cumulative ledger
        includes all 21 moves for nightly local reconciliation. A fresh Mini scan found seven
        groups and 17 scannable objects remaining. Durable evidence:
        `mini-july20-copy-verification-20260912.json` and
        `mini-july20-remaining-verification-20260912.json`.
  - [x] Sort the ten remaining June 1 Mini clips: six B North flights and four OFFICE
        launch-area recordings. Batch `mini-june1-sort-20260912` verified all 30 destination
        files (26,491,112,918 bytes) and removed their old unsorted source keys. The cumulative
        ledger includes all 30 moves for nightly local reconciliation. A fresh Mini scan found
        14 groups and 38 scannable objects remaining. Keep the GPS-dropout repair open. Durable
        evidence: `mini-june1-copy-verification-20260912.json` and
        `mini-june1-remaining-verification-20260912.json`.
  - [x] Sort six Mini return-flight continuations: two F, two B North, and two C High PG.
        Correct three sorted June 2 Cb/Cc folders to C High PG. Batch
        `mini-continuations-sort-20260912` verified all 27 cloud files (28,982,208,072 bytes).
        All old source keys are absent. The cumulative ledger includes the nine approved sets.
        No older ledger entries pointed to the corrected folders. A fresh Mini scan found 24
        groups and 68 scannable objects remaining. Moved the nine local files in the three
        corrected sorted folders under the Mac media lock. Each file kept its device, inode,
        and size. The previous paths are absent. The six unsorted sets remain scheduled for
        local reconciliation through the nightly ledger. Both batch reviews are clear. Durable
        evidence: `mini-continuations-copy-verification-20260912.json`,
        `mini-continuations-remaining-verification-20260912.json`, and
        `mini-continuations-local-sorted-verification-20260912.json`.

  - [x] Apply the 16 approved Mini block assignments: seven B North, five F, three P, and one
        H4. Batch `mini-blocks-sort-20260912` verified all 48 destination files (65,449,497,586
        bytes). It removed their unsorted source keys and updated the cumulative move ledger.
        Keep each video and its sidecars together. The H4 capture uses July 20, as confirmed by
        its SRT timestamp. A fresh listing found 30 Mini groups remaining. Local media
        reconciliation remains for the nightly job. Durable evidence:
        `mini-blocks-copy-verification-20260912.json` and
        `mini-blocks-remaining-verification-20260912.json`.

  - [x] Support reviewed UGCS route destinations across approval, archive scans, and local
        reconciliation. Keep route IDs separate from physical block IDs. Preserve manual review
        for partial routes, weak route identity, and split or continuation candidates. The
        September 12 report contains 15 M3M footprints enclosing `C High PG boundary`, with
        only 9.6-17.4% of their sampled GPS points inside that route. Do not auto-file these
        sets from containment alone. Evidence:
        `/tmp/ihv-i360-review-20260912/ugcs-full-fit.json`. Deployed image
        `9f09584115a8a67ede575b6f0be7d01a5afe96c89c19d563e78d8484d0cbcdba` to both ready
        Dagster services. The full gate passed 3,666 general tests and 126 Dagster tests. Both
        review axes are clear after adding shared local-path validation. Installed the Mac
        helpers and verified a temporary file move, repeat reconciliation, and traversal
        rejection. The old Mac payload used the legacy `scripts.s3_uri` path. Added its missing
        canonical `storage.s3_uri` dependency before replacing the two helpers. Live checks
        verified all 15 source objects for five Mini route proposals before user approval.
        Durable evidence: `ugcs-routing-verification-20260912.json`.
  - [x] Move the five approved Mini captures to `IHV/SORTED/UGCS/C High PG boundary/`. Keep the
        June 2 clip and four July 24 clips in separate dated capture folders with their
        sidecars. Batch `mini-ugcs-sort-20260912` verified all 15 destination files
        (20,909,187,230 bytes), removed all 15 unsorted source keys, and updated the cumulative
        move ledger. A fresh Mini listing found 46 groups and 134 scannable objects remaining.
        Local media reconciliation remains for the nightly job. Durable evidence:
        `mini-ugcs-copy-verification-20260912.json` and
        `mini-ugcs-remaining-verification-20260912.json`.
  - [x] Assign both remaining July 23 glasses boundary-row clips to H4, as requested. Batch
        `glasses-boundary-sort-20260912` verified both cloud files (801,048,618 bytes), removed
        their unsorted source keys, and updated the move ledger. Keep the videos intact.
        Durable evidence: `glasses-boundary-copy-verification-20260912.json`.
  - [x] Apply the 23 approved glasses assignments: 20 H4, two H5, and one B North. Batch
        `glasses-confirmed-sort-20260912` verified all 25 destination files (7,446,421,327
        bytes), removed their unsorted source keys, and updated the move ledger. The approved
        manifest preserves the GPS and timestamp evidence without changing media tags. Two July
        23 clips remain for boundary-row review: `20260723_100421_c3e3013a` and
        `20260723_100739_a9a027c4`. Their synchronized I360 tracks follow the H4/H5 line.
        Preview and track evidence: `/tmp/ihv-i360-review-20260912/boundary-tracks.png` and
        `boundary-previews/boundary-contact-sheet.jpg`.
  - [x] Move two orphan glasses XMP files dated August 18 to `NO_GPS/2026-08-18/glasses/`. No
        matching media filenames were found in sorted, active glasses, or NO_GPS storage. Batch
        `glasses-sidecars-sort-20260912` verified both files (840 bytes), removed the source
        keys, and updated the move ledger. Local copies were content-verified and moved to the
        same relative path.
  - [x] Move Tom's two remaining I360 exports to
        `IHV_UPLOAD/_unsorted/NO_GPS/2025-08-28/i360/`. Both exports carry the August 28
        QuickTime creation date. The original capture date remains unconfirmed. Batch
        `tom-no-gps-sort-20260912` verified 1,039,201,480 bytes and removed both source keys.
        The local upload copies were content-verified and moved to the same relative path.
        Durable evidence: `tom-no-gps-copy-verification-20260912.json`.
  - [x] Exclude `I360/9 Jun data/MISC/` and its children from discovery and review. Image
        `2660caf170885c7f9c81354c4fd3240f15e061afb4087e710274816251fe9c3e` passed a live scan:
        only Tom's two exported videos remain in I360 review, while all 27 support objects
        remain stored. Focused tests, 3,652 general tests, 126 Dagster tests, and both source
        reviews passed. The image manifest passed 11 checks.
  - [x] Sort the three reviewed I360 captures into OFFICE, Ca, and B North. Batch
        `i360-review-sort-20260912` verified 11 destination objects (1,587,667,865 bytes) and
        removed all 11 unsorted source objects. This includes five presentations already
        present with matching ETags under `IHV_UPLOAD/_misc/presentations/`. The local upload
        source now keeps those presentations under `_misc/presentations/` after content
        verification. Durable evidence: `i360-review-copy-verification-20260912.json`.
  - [x] Apply the user-approved July 10 iPhone assignments: `IMG_1468` and `IMG_1472` to P, and
        `IMG_1482` to F. Job `iphone-sort-20260912` verified all six files (51,931,937 bytes),
        removed the six source objects, and updated the move ledger. Durable evidence:
        `iphone-copy-verification-20260912.json` in the ingestion reports. Each destination
        uses `BLOCKS/<block>/2026-07-10/iphone/<set>/`.
  - Skip the 213 Sony A7CR sets for now. The user reports H3 or H5 and no GPS. Keep them
    visible in the overall baseline without assigning either block.
  - Read glasses XMP capture timestamps and match missing GPS to the nearest sample within an
    overlapping I360 track. Keep source identity and time differences.
  - Fix the largest supported sorting gaps and verify canonical copies.
  - The September 9 baseline contains 1,492 unsorted sets, with 51 ready and 1,441 in review.
    The 213 deferred Sony sets remain visible in this baseline.
  - September 11 evidence: all 931 glasses XMP sidecars have capture timestamps on seven days.
    Across 36 I360 files, 845 timestamps have a close overlapping GPS sample. Of those, 843
    coordinates fall inside a field block. These are candidate counts, not verified copies.
  - The nearest-sample matcher now preserves XMP capture dates and I360 GPS timestamps. It
    retains native GPS and rejects missing track overlap, gaps over 60 seconds, and conflicting
    positions. Same-track distance ties use the earlier sample.
  - Validation: 3,591 general tests and 125 Dagster tests passed, with 18 documented skips.
    Type checks and both semantic reviews passed.
  - Deployed matcher image
    `sha256:b0869db2ac4c4465a752fd76517631ba726958b38c59f437b26866a5bd79a6c3`. Both Dagster
    deployments are ready. The live report has 852 ready original glasses sets, grouped into 25
    date/block destinations: 1,704 objects and 20,079,057,855 bytes. The other 103 original
    glasses sets remain in review: 78 without usable GPS and 25 outside blocks.
  - Job `glasses-i360-sort-20260911` completed at 17:51 Pacific on September 11. It moved 852
    original glasses sets: 1,704 objects and 20,079,057,855 bytes. Verification confirmed every
    destination and source removal, with zero failed moves. Inventory refresh
    `8f66658a-fc20-4566-9a90-6f3cc3d29b4c` completed successfully.
  - Job `ready-captures-sort-20260911` completed. Its 47 I360 groups and three iPhone groups
    moved 139 objects and 1,517,062,494,389 bytes. The durable verification report confirms all
    destinations and source removals, with zero failed operations.
  - [x] Move sets with no usable GPS into `IHV_UPLOAD/_unsorted/NO_GPS/YYYY-MM-DD/source/` for
        later manual sorting. Preserve each source set and its sidecars. Keep this backlog out
        of automatic intake and preserve its paths during local backup reconciliation. Do not
        use S3 upload dates as capture dates. Keep deferred sets visible in overall progress
        totals.
  - The NO_GPS preflight selects 325 original capture identities in 329 dated groups: 213 Sony,
    64 glasses, and 52 I360 groups. All 660 source objects passed size and ETag checks, with
    zero destination collisions. Total size is 254,087,075,371 bytes. Support-only folders,
    seven undated mixed-pool files, and all M3M records stay in place. Job
    `no-gps-sort-20260911` completed. Its durable verification confirms all 660 destinations
    and source removals. These 325 capture identities remain deferred, not block-sorted.
  - Deployed intake exclusion and video timestamp fixes in image
    `sha256:e31d167f14f5b46b6207e6e55b46d09fa4da2bd7c0609804017ad47c00a8a419`. Both deployments
    rolled out. Live intake excludes NO_GPS while retaining ordinary captures; cache version
    is 25. All 3,616 general tests and 125 Dagster tests passed, with 18 documented skips. Both
    reviews passed. The installed Mac Studio reconciliation passed an actual local move, a
    repeat run, content verification, and rejection of an unsafe destination path.
  - September 12: scheduled run `e83f47cb-4167-465f-a266-c777bad50d91` overwrote the matched
    report with an empty I360 reference setting. The preceding manual run had the reference.
    Set the persistent reference on the webserver, daemon, and run launcher so scheduled scans
    retain cross-source GPS after I360 media moves. Reanalysis produces 12 videos in six ready
    date/block groups, including one short clip with its own GPS match. Job
    `glasses-video-sort-20260912` completed: 24 objects and 5,810,545,548 bytes. All 24
    destinations and source removals are verified, with zero failed operations. Inventory
    refresh `05e5d49a-1ad3-46a0-844e-bb65ba6c990a` was submitted.
  - The durable reference is `i360-gps-reference.json`, with 36 I360 files and timed GPS
    samples. Both the PVC file and S3 report copy were verified before deployment.
  - `M3M/DJI_001` contains two JPEGs without confirmed duplicates. Neither filename appears
    elsewhere in the inventoried M3M or sorted archive. Streamed SHA-256 comparisons rejected
    all 10 same-size candidates. Camera XMP identifies Mini4 Pro. Both images show a patio,
    with zero flight speed and relative altitude. No other January 14 Mini or M3M captures were
    found. The user assigned the pair to OFFICE as one Mini set. Job
    `office-mini-sort-20260912` completed: two JPEGs, 10,461,184 bytes, destination
    `IHV/SORTED/BLOCKS/OFFICE/2026-01-14/mini/DJI_001/`. Fresh preflight and both reviews
    passed. Evidence: `m3m-dji001-duplicate-check-20260912.json`,
    `m3m-dji001-exif-20260912.json`, and `office-mini-approval-20260912.json`. Both
    destinations and source removals are verified, with zero failed operations. Follow-up:
    populate set-level object count and total size in future manual approvals; this approval
    retains both values at the operation level.
  - Glasses timestamp correction: prefer XMP capture time over video-container time for GPS
    matching and date selection. A conflicting-container regression failed before the fix.
  - Refresh `05e5d49a-1ad3-46a0-844e-bb65ba6c990a` completed successfully and retained the I360
    reference. The refreshed intake contains 246 review groups, with no ready groups. Keep the
    90% task open. Compare original identities because date/block grouping changes row counts.
  - [x] Restore GPS from DJI sidecars that exceed the review byte limit and reassess affected
        sets. The 4 MB default rejected 146 SRT files across 61 sets. The largest file is
        4,707,205 bytes and contains 12,614 valid GPS points. A loader/parser regression failed
        with the old limit. The shared review default is now 8 MB, with existing overrides and
        cache invalidation retained. Both deployments and the run launcher use image
        `sha256:d7710f32a7a787474b4d9753be3c88109c6eb11a7d9ffdab97c7543595c9f353`. Live
        defaults retain the I360 reference. Validation passed: 3,645 general tests, 126 Dagster
        tests, 23 focused tests, and 11 manifest tests. Both semantic reviews passed. Refresh
        `db5d0269-0788-482d-b874-b6951e4958fc` completed all 249 steps with zero failures in 28
        minutes six seconds. Verification confirms all 146 previously skipped SRT files parse,
        restoring 1,831,240 GPS samples. All 246 groups still need review. Route-continuation
        flags increased from 13 to 24. No additional block-sorted sets are claimed for this
        repair. The durable S3 report was published at 13:03 Pacific and matches the local
        report size. The continuation assessment is recorded below. Evidence:
        `/tmp/ihv-sorting-resume-20260912/`.
  - [x] Assess newly detected route continuations against the sorted archive. The 11 new flags
        form five medium-confidence groups, all on C High PG boundary: June 19, June 26, July
        3, July 14, and July 23. Their union covers 22.73–36.36% of sampled route-boundary
        points. None proves complete field or route coverage. June 19 adds no coverage beyond
        its stronger member. July 3 and July 14 mix Ca with Cb/Cc. The later frame-level
        telemetry assessment below refines the initial ranking. Fresh S3 inventory checked
        204,461 sorted objects. The only same-day M3M set is
        `F/2026-07-03/m3m/DJI_202607031233_004`. Re-extraction with the 8 MB limit confirms all
        372 GPS points in F. Its last image precedes the new group by 97 minutes 47 seconds.
        The joint relation check found no cross-archive candidates. No media or markers
        changed. Assessment and all 11 source paths:
        `/tmp/ihv-sorting-resume-20260912/route-continuation-assessment.md`. The frame-level
        telemetry check below completes the timing and path follow-up.
  - [x] Assess frame-level timing and paths for all five new continuation groups. Actual gaps
        are 3m19s on June 19, 3m46s/3m02s on June 26, 4m21s on July 3, 3m16s on July 14, and
        5m57s on July 23. These replace filename-only gap estimates. Later-track proximity
        within 5 m of earlier tracks is 94.0%, 10.7%/88.1%, 0.6%, 0.3%, and 67.0%,
        respectively. July 3 and July 14 are the strongest complementary sections. June 19 is
        mostly a repeat pass. June 26 mixes new and repeated coverage. July 23 is a six-minute
        partial repeat, not the strongest continuation as first inferred. The ranking remains
        similar at 2 m. These are path metrics, not duplicate-content proof or complete field
        coverage. Keep all source folders separate. The sorted cross-check still provides no
        matching continuation. The detailed assessment includes a track figure.
  - September 11 upload diagnosis: the overnight job waited for inventory admission from 02:00
    to 09:02 Pacific. Its raw-tree pass ran from 09:05 to 14:52. The sorted-tree pass then
    checked 202,486 files before transfers because it uses `--checksum --check-first`. At
    15:29, checks advanced by 417 in 25 seconds while the external disk handled about 160–180
    MB/s. The full nightly scan and shared lock delay sorting.
  - [x] Install nightly size/modification-time copies with transfer integrity checks and a
        read-only full content audit after the Sunday 02:00 Pacific upload. The audit reports
        mismatches in both trees and releases the inventory lock when it fails. The existing
        run keeps its old settings. Older S3 objects without stored modification times can
        still need an initial hash check or repeat upload. Validation passed: 3,602 general
        tests, 125 Dagster tests, 18 documented skips, real rclone corruption detection, and
        both semantic reviews.

- [x] Exclude M3M support files and remove verified duplicate captures.
  - [x] Exclude `M3M/MISC/` from automatic scans. Both deployments use image
        `sha256:6a97ba4563768b0fb3a7026c08b782b56ee4b87eab16afa6ced292ccc686591a`. The live
        check excludes nested support files and retains similarly named capture folders.
  - Validation: 3,617 general tests and 125 Dagster tests passed, with 18 documented skips.
    Both code reviews and the final deletion-plan reviews passed. Fault injection verified
    recovery after failed verification, failed ledger publication, and a lost DELETE response.
  - [x] Job `m3m-duplicate-cleanup-20260912` completed with all deletions verified. It covers
        all four requested DCIM folders and the standalone video: 5,640 objects, 66,055,596,459
        bytes. The plan is `m3m-cleanup-plan-20260912.json`, SHA-256
        `a1c06f05a57fdd9c2c800dae44cda9ec4de7a8fd6bc9f181e30ee448d296c69c`.
  - Verification found 3,244 matching size/ETag pairs, 2,394 matching streamed SHA-256 pairs,
    the previously hashed standalone video, and one approved MRK formatting difference. The
    sorted MRK has one extra space before `13,E` on its first line; all values match.
  - The deletion report is `m3m-duplicate-deletion-20260912.json`. All 5,640 source removals
    and retained counterparts passed verification. The durable ledger is published.
  - Keep every M3M record out of the NO_GPS batch, as requested by the user.
  - `M3M/MISC/THM/DJI_202512171652_016` contains only SCR/THM sidecars. It must not count as a
    complete capture set without GPS. `M3M/MISC` contains four camera database files.
  - `M3M/probably dupes - m3m/DJI_20260219124908_0001_D_point0.MP4` is an extra video copy. The
    main `M3M/DJI_202602191239_001` folder has the same video name and byte size, plus its SRT
    with 5,881 GPS points. Full streaming SHA-256 checks confirmed identical video content:
    `5888ce68bc7f6bbd9740381693a5bd0c0c5105fa93c9076b49f2f146ab8c93de`. The durable report is
    `m3m-duplicate-content-proof-20260911.json`. The approved duplicates are now deleted.
    Associate auxiliary files with their source captures and retain their provenance.

- [x] Remove fallback comparison hashes from nightly uploads while preserving transfer checks.
  - September 12 run started at 02:00 Pacific. Its raw `rclone copy` began at 02:11 and still
    held the inventory lock seven hours later. The command has no `--checksum` flag and had
    sent about 343 GB. A process sample resolved to `crypto/md5.(*digest).Write` and
    `crypto/md5.block`. Normal rclone comparison still hashes when equal-size files have
    different or unreadable modification times. The weekly audit was not running.
  - A metadata-selection prototype passed real local copy, repeat-run, and weekly corruption
    detection checks. It selects changes by size/time, then copies only selected files with
    normal transfer verification. It is not the installed uploader.
  - User stopped the September 12 run after more than eight hours. The uploader and the serial
    metadata trial are stopped. The explicit inventory lock was released after all upload
    writers stopped, so queued sorting jobs can proceed.
  - Installed replacement uses cached remote timestamps, 32 parallel HEAD requests, and eight
    selected-file transfers with normal integrity checks. Both reviews passed. Validation:
    3,643 general tests, 125 Dagster tests, and 19 focused tests passed. Installed S3 checks
    verified initial uploads, repeat skips, nanosecond timestamps, timestamp-only changes,
    downloaded contents, and weekly corruption detection.
  - Full-volume measurements finished. Raw selection: 232,363 files, 1,944,807,074,387 bytes.
    Its cold metadata check took 871 seconds against the 09:19 local snapshot. Sorted
    selection: 147,346 files, 3,213,698,921,687 bytes. Most selected objects lack stored S3
    timestamps. The sampled raw files with usable timestamps all matched local times.
  - User approved current local size/time baselines on September 12. Durable, source-scoped
    records cover 226,694 raw files and 147,346 sorted files with missing or different S3
    times. Media and S3 metadata were not changed. Normal replays reused every baseline without
    adding entries. Sorted selection is now zero. Raw selection is 5,669 files and
    72,131,233,954 bytes before the next backup reconciliation. The baseline avoids about 5.09
    TB of repeat uploads.
  - Installed code passed live S3 checks for cache removal, later edits, repeat skips after
    successful uploads, and weekly corruption detection. Both final reviews passed. The
    LaunchAgent is enabled and loaded for 02:00 Pacific, with no immediate restart. The
    installed policy selects the Sunday audit. Final validation passed: 3,645 general tests,
    125 Dagster tests, and 32 focused tests. Evidence is in
    `/tmp/ihv-legacy-baseline-20260912/`.
  - The aggregate exposed a stale hardcoded CVAT node-list assertion after registry changes.
    The test now reads its existing workload profile. This mechanical assertion change does not
    change runtime behavior and did not require another semantic review.
  - Evidence: `/tmp/ihv-nightly-fix-20260912/`. The Mac Studio raw metadata measurement uses
    the 09:19 local inventory snapshot: `/tmp/ihv-nightly-measure.log`. The sorted plan uses a
    fresh local scan: `/tmp/ihv-nightly-plan-sorted.log`. Both are read-only for media.

- [x] Measure the next nightly upload after baseline deployment.
  - The installed LaunchAgent completed successfully from 11:29:10 to 11:55:40 Pacific on
    September 12. Total duration was 26 minutes 30 seconds. The shared lock wait took six
    seconds.
  - Backup reconciliation took 19 minutes 33 seconds, including one-time duplicate byte checks.
    It removed 5,638 local duplicates and moved 26 files. The completed ledgers prevented these
    source paths from being uploaded again. The two OFFICE mini photos were absent locally.
  - The upload stage took six minutes 46 seconds. Raw inventory contained 660,113 files and
    selected five files totaling 265,091,947 bytes. Those transfers completed in 27.8 seconds.
    Sorted inventory contained 204,353 files and selected no uploads.
  - All 374,040 baseline entries were reused. No new entries were created. Raw comparison
    needed zero metadata requests, and sorted comparison needed 24 requests for newly moved
    files. The wrapper reported success and exited. The Saturday run did not select the Sunday
    audit.
  - These timings verify the changed uploader. Future total duration still depends on cleanup,
    directory scans, and changed data. Evidence: `/tmp/ihv-nightly-run-20260912/`.

- [x] Reject unusable zero-coordinate GPS from Mini sidecars before spatial assignment.
  - An earlier report gave `Mini/DJI_001 2026-06-08/DJI_20260608122112_0004` 630 GPS samples at
    `(0, 0)` and a vineyard-distance suggestion over 12,000 km away. Verify the raw sidecar and
    embedded metadata, reject sentinel coordinates, and route captures with no remaining usable
    GPS into dated NO_GPS review. Add a regression for this capture. Raw verification now
    confirms all 630 June 8 SRT coordinates are `(0, 0)`. ExifTool found no embedded GPS tags
    in the MP4. The approved dated NO_GPS move is complete; the general coordinate-filtering
    repair now drops `(0, 0)` across supported sidecars before point summaries and spatial
    assignment. The stored SRT has 630 zero pairs and yields no usable points. A report
    regression sends the capture to `missing_gps` review. Runtime image
    `sha256:b6e7acf1e535d1ab86ad3e5a06873d0c1c48adcae3c9d9a9be4626d482e92829` is live in the
    webserver, daemon, and run launcher. The deployed parser reads the stored SRT as 630 zero
    pairs and no usable points.
  - June 1 `DJI_20260601125112_0006` adds a partial-dropout case: its raw SRT has 5,476 valid
    launch-area coordinates followed by 959 `(0, 0)` records. Retain valid coordinates when
    rejecting invalid markers. The stationary preview and valid GPS support an OFFICE folder
    proposal. The stored SRT has 5,476 valid and 959 zero pairs; the parser retains all 5,476
    valid points. The set is now under `IHV/SORTED/OFFICE/2026-06-01/mini/`. The deployed
    parser retains all 5,476 valid points from its stored SRT.

- [x] Resolve conflicting Mini capture dates before grouping duplicate sets.
  - `DJI_20251214155315_0002` appears under both `Mini/2025-12-15/DCIM/DJI_001/` and
    `Mini/2026-01-08/DCIM/DJI_001/`. The report adopts each parent date despite a December 14
    filename timestamp. Compare raw capture timestamps and all source object identities, select
    the capture date from reliable metadata, and assess duplicates before deletion. The
    reviewed December video and preceding photo now use December 14 under OFFICE. Their
    duplicate copies were verified and removed. The general date selector now uses a valid,
    shared Mini filename date ahead of a conflicting folder date. The stored video SRT and
    creation time, plus the preceding photo's original timestamp, confirm December 14. Image
    `sha256:93cebc322ac5a9cf3f1c72f91d0cb0f4da5489bf48322a4edad6c9b5f49f0da3` is live in the
    webserver, daemon, and run launcher. Its date selector returns December 14 for both
    historical copy paths. The unsorted copies are absent, so there is no live report row to
    regenerate; the intake report regression verifies the date and evidence source.

- [x] Make unsorted report runs resilient to transient PostGIS restarts and stalled steps.
  - Run `c74e2c6a-981e-476d-b33a-0f9ce4a1f3b7` failed a glasses extraction step because PostGIS
    returned `FATAL: the database system is shutting down`. It later reached about 12 hours
    without merging. Runs `c0bd3ada-f4cd-4389-b6d5-7c548b9aa820` and
    `78d6d35b-43cd-42d7-ac59-3fa5cf28c9b0` also stopped with extraction steps in flight.
  - Add bounded transient database retries and verify step completion or recovery through final
    report publication. A passing rerun alone does not close this reliability task. Historical
    Dagster event errors confirm `FATAL: the database system is shutting down` in run
    `c74e2c6a-981e-476d-b33a-0f9ce4a1f3b7` and `Connection timed out` in run
    `78d6d35b-43cd-42d7-ac59-3fa5cf28c9b0`, both while opening the PostGIS boundary reader.
    Read-only boundary queries now retry those errors, stop after six attempts, and do not
    retry credential failures. Image
    `sha256:0ac1c7914d8db97087f30457702999ab845a01006f24e5a9983e333ca9e5f2b7` is live in the
    webserver, daemon, and run launcher. An injected shutdown error in that image recovered on
    the second attempt and loaded 39 blocks and five routes. The earlier terminal-step health
    and event-reread repairs remain deployed. After the Mac Studio upload released the shared
    inventory lock, run `1d0274d5-0e72-47a1-9ee8-1820f3db4987` completed all 61 steps with no
    failures and two materializations. All five final artifacts have fresh S3 modification
    times; the reopened review JSON has 58 rows, matching the report summary.

- [x] Rework set-to-block/route sorting around GPS-boundary containment and smallest-fit
      matching.
  - [x] revisit this now that we have revised the boundary classification
  - Build each set's GPS-coordinate boundary and compare that footprint with the vineyard's
    internal block boundaries and UGCS route boundaries.
  - Prefer the smallest candidate boundary contained within the set's GPS footprint. A single
    contained block is a direct match. Drone sets may match the best-fitting internal block(s)
    or UGCS route represented by their capture footprint.
  - When one set's footprint does not fully contain any single block, inspect the
    capture-time-adjacent sets. If their combined footprints supply the missing area of a
    plausible block or route, mark the implicated sets as combination candidates for review.
  - When one set's footprint fully contains multiple blocks that are not physically adjacent,
    mark it as a split candidate instead of accepting a multi-block match.
  - Treat combination and split outcomes as composable block-level decisions, not mutually
    exclusive set-level labels. A time-adjacent set may contain the remainder needed to
    complete the preceding set's block while also covering another block: mark the contributing
    portion as a combination candidate for the first block and the other block portion as a
    split candidate, preserving both decisions on the same source set.
  - Treat ordinary overlap with blocks adjacent to the target as expected drone-flight
    evidence. Direct matches come from field or route boundaries fully contained by a coherent
    route footprint. Partial-boundary percentages alone must not override a clear point
    majority or create a move recommendation.
  - Distinguish one incomplete route from multiple routes stored in one drone folder. Compare
    incomplete route footprints with time-adjacent sets for combination evidence. Split only
    when ordered media forms separate coherent route footprints over different blocks, and use
    the footprint transition to choose the media-file boundary between child sets.
  - Plan split children with their block-specific media, duplicated complete set-level
    sidecars, explicit source-set lineage, and a plaintext provenance marker in every child.
    Track those children as splits so expected sidecar duplication is not reported as a true
    duplicate.
  - Keep combination members in separate folders, add reciprocal plaintext continuation
    markers, and track their source-set relationship explicitly.
  - Classify cross-path duplicate candidates as tracked split copies, tracked combination
    peers, untracked legacy copies, or true duplicates before recommending deletion or moves.
  - Restrict I360, phone, and glasses sets to exactly one block match.
  - Treat each I360, phone, or glasses source folder as a pool of individual videos and stills,
    not as a pre-grouped set. Classify the individual files by GPS block and capture date, then
    form one output set per source, day, and block. Do not use the folder boundary as the set
    boundary or merge media across dates or blocks.
  - Add focused regression coverage for containment ranking, time-adjacent combination
    candidates, nonadjacent-block split candidates, mixed combination-plus-split sets, drone
    multi-block/UGCS-route matching, single-block-only source rules, and per-file
    source/day/block grouping before changing the live sorter.
  - Completed with shared segmented-footprint boundary-fit and cross-set relation owners used
    by both sorted and unsorted reports. The live unsorted report now contains 302 logical
    sets: 18 combination-candidate sets, 31 nonadjacent-boundary split candidates, and 17 sets
    that preserve mixed combination-plus-split decisions. I360 and iPhone ready records have
    unique source/day/block tuples, while I360, iPhone, and glasses records produce no split
    candidates.
  - Follow-up footprint hardening segments ordered drone GPS at implausible jumps, removes
    short detached or H2/H4/I launch/landing endpoints, and retains substantive disconnected
    runs as separate hulls. Raw point counts remain available as evidence, while filtering
    diagnostics explain every excluded endpoint range.
  - Published immutable Dagster image
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:a1e6cf09189fb3653053db542796535d2bcf204776c43be35f294ea992835e4b`
    with build Job `build-ihv-map-dagster-20260802-gps-footprint-segments-183332`. Sorted run
    `2573f44c-9c9d-41ba-b51e-f838d8c2509f` completed all 127 steps and produced 101 logical
    sets. Unsorted run `0bffe2cd-3247-4d74-9b4e-70e0748fd89f` completed all 317 steps and
    atomically published the refreshed intake and queue/table outputs to the shared PVC and S3
    report root. The previously false-G set `F/2026-06-05/m3m/DJI_202606051257_004` is ready
    with suggested block F: its raw evidence remains 221/226 F points, while the footprint
    records and excludes indices 0-4 and 225 across 154.575 m and 501.862 m discontinuities.
  - Final containment/lineage hardening is deployed as immutable image
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:4297a1f727888eafabb60d09d523856e54aba164a144d5adcac6f47e0f4c21f3`
    from build Job `build-ihv-map-dagster-20260802-route-lineage-v3-221120`. Sorted run
    `bc0bcd12-6931-4d5c-8e7c-ec024eedb6b7` and unsorted run
    `b157cff2-3e32-444f-8cb0-9e7c5b3fddc8` both completed successfully and published fresh
    artifacts. The final unsorted report has 302 logical sets: 18 combination candidates with
    valid reciprocal marker plans, 31 split candidates, and 17 mixed combination-plus-split
    candidates. None of the split candidates has a coherent ordered route section yet, so the
    review table emits zero actionable split rows instead of risking an overlap-driven
    mis-split. I360, phone, and glasses produce zero split candidates, and all 25 ready
    source/day/block tuples are unique.
  - Final sorted proof keeps `F/2026-06-05/m3m/DJI_202606051257_004` on F, excludes
    combination-only `Ce/2025-12-16/m3m/DJI_202512161206_006` from the mismatch report, and
    keeps the questioned H5 sets on H5 or without a forced move. Only
    `H5/2026-01-08/m3m/DJI_202601081557_002` still suggests H4 from its strict 188/344-point
    majority. The Cd/Ce copies of `DJI_202512161124_005` are tracked as a true duplicate
    because all 1,324 relative paths and byte sizes match despite multipart-copy ETag
    differences.
  - Applied the reviewed cleanup with S3 versioning enabled: removed all 3,596 objects from the
    rejected Cd prefix after matching its 1,324 direct objects to Ce, and all 4,643 objects
    from the rejected H5 prefix after matching its 1,724 direct objects to H4. Verified that
    retained Ce/H4 derivative inventories were unchanged. Wrote reciprocal Ce continuation
    markers for `DJI_202512161124_005` and `DJI_202512161206_006`. Merge-time marker detection
    now clears accepted combination findings only when both markers exist. Immutable image
    `ihv-map-dagster@sha256:0afa6a2f5bf554b1d5e1c4669799c24c9586492bed8307bf18c6347016cc530c`
    from build Job `build-ihv-map-dagster-20260803-combo-acceptance-013630` is live. Final
    sorted run `815d987e-8ff2-41c1-b81e-ae6ff7c0d0ee` passed all 125 steps and published 99
    ready sets, zero review-needed sets, zero mismatch rows, and two `tracked_combination` Ce
    relation rows.
  - Revisited endpoint filtering against the typed PostGIS boundary classification. A short
    disconnected segment now survives when it uniquely intersects an applicable UgCS route
    boundary, even when that route and a field share the same display label. Field and route
    identities remain distinct through smallest-contained matching. Focused regression coverage
    proves retention of both footprint segments and both typed best-fit results.
  - Published immutable Dagster image
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:4eb42fcde4fae2b6fdc75992f3b48c9db6f77ec7be517f5284a5c59e5239f8f2`
    from build Job `build-ihv-map-dagster-20260903-typed-route-footprint-v3-230943`. Sorted run
    `33d94f6c-95b3-4d7f-8c37-962edb958cd2` completed all 128 Kubernetes Jobs and published 100
    ready sets with no validation findings. Unsorted review run
    `f1a2980a-798e-4463-9de3-ef3189b78b45` completed all 1,229 Jobs and published 1,205 sets:
    45 ready, 1,160 needing review, 10 route-boundary best-fit rows, 28 combination candidates,
    and 27 mixed combination-plus-split source sets. Successfully materialized current local
    and S3 intake/review artifacts.
  - Final source-scoped continuation hardening separates point identity from coverage,
    recognizes same-route UAV fragments only within one Pacific-local day, keeps tiny/no-GPS
    quality independent from spatial identity, and recomputes quality after I360/phone/glasses
    grouping. Immutable v9 digest
    `sha256:b39a6359b4515e29f99dc6fe25eb39f73b6d4a01c1761244e23948492b0df70b` is live. Sorted
    run `ddf2dc5a-eb09-4404-adc5-a44edebb90ae` published 100 sets with 95 ready and five
    intentional continuation reviews. Unsorted merge retry
    `f504af60-213a-41cb-8c82-8b635acdc3c6` reused 1,504 successful per-set reports and
    published 1,484 grouped sets: 44 ready, 1,440 needing review, 28 combination candidates, 27
    mixed combination/split source sets, and 13 continuation members across five chains.
    Assigned single-block sources have 44 unique source/day/block tuples, while
    grouped-quality, same-Pacific-day, no-split, and no-GPS invariants all pass in both live
    reports.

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

- [ ] Investigate the `sphinx.sdstate.edu` NotReady event and stale evicted pods. Kubernetes
      reported NodeNotReady at 03:28 UTC on September 14, then eviction at 03:33 UTC. The old
      daemon and webserver pods blocked a Recreate rollout until their stale records were
      removed. Replacements are healthy on other nodes. Node-level reads are denied by cluster
      RBAC, so the underlying node failure remains unproven. Evidence is included in
      `office-consolidation-20260913-completion.json`.

- [ ] Investigate truncated large metadata transfers through `kubectl exec`. During GPS gallery
      recovery, `cat` returned success but transferred 11,894,784 of 16,447,550 bytes. The
      source JSON remained valid. Compressed transfer with exact size and SHA-256 checks
      succeeded. Retain verified transfers and identify the cause of the silent truncation.

- [x] Carry approved legacy upload baselines automatically through verified sorting moves. The
      September 18 check selected 26,339 moved files again because their S3 objects lacked
      modification-time metadata and their existing baselines still used unsorted paths. The
      current batch carries those exact snapshots to destination paths after source ETag, size,
      local timestamp, and completed-move checks. Integrate this step with pre-upload
      reconciliation for future moves. Preserve existing rows and reject changed local files,
      stale remote identities, conflicting targets, and unverified copies. Use a transactional
      backup and an audit report. Do not establish new baselines or claim content verification
      from size and time. Add persisted-path tests and prove zero repeat selections with the
      actual uploader and a fresh cache.
  - Deployed September 18 to the Studio nightly payload and Dagster image
    `sha256:5f90695a08651a62f6b3616a12628e55bfc4a9da94d19f1bc55ed58ef3271be8`. The published
    image passed isolated import Job `verify-map-dagster-gkv47`. The live sorter produced a
    receipt, the installed Studio reconciler carried the existing approval, and the actual
    uploader selected zero files from a fresh cache. The source baseline stayed unchanged. The
    isolated test object and its two baseline databases were removed after proof; retained
    copies are in `../ihv-baseline-h4-recovery-20260918/`.
  - The full installed nightly plan completed at 18:25 UTC: zero selections from 599,165 intake
    files and 265,293 sorted files. Validation passed 4,084 main tests, 145 Dagster tests, and
    12 final runtime-context tests. Four existing image-only tests were skipped. The final
    aggregate rerun stopped at the unrelated new sensor-research document's prose threshold;
    its prior aggregate passed. Shellcheck and the changed documents' prose checks passed.
    Review retained one baseline-carry owner for receipt interpretation and transactional
    writes because those checks enforce the same approval boundary.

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

- [x] Split `map/frontend/src/styles.css` into ownership-scoped partials.
  - `styles.css` is now a 15-line import manifest over `src/styles/`: `base`, `app-shell`,
    `auth`, `scout`, `capture`, `control-panel`, `map-surface`, `timeline`, `responsive`, and
    `theme`, imported in the original cascade order. The largest partial is 450 lines.
  - Verified by rebuilding: the emitted stylesheet is byte-identical to the pre-split build,
    down to its content hash (`index-CmVXwFJr.css`, 64,633 bytes).
  - `tests/map_frontend_support.py` reads the entry's imports and concatenates the partials, so
    existing style assertions still see one cascade and negative assertions stay sound. A new
    test pins that every partial is imported and that the entry holds no rules of its own.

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
