<!-- working-on: Queue the approved June 8 Big 2 metadata retry for scheduled capacity admission. -->

<!-- working-on: Finish real Big metadata qualification and processing handoff. -->

# Map Application TODO

## Priority

<!-- working-on: Regenerate the July 24, 2026 P + Q orthomosaic. -->

- [/] Regenerate the July 24, 2026 P + Q orthomosaic from the original multispectral survey
  `DJI_202607241228_015`. A 20 cm comparison confirms broken and bent rows in Block P. The July
  27 Big 3 raster shows continuous rows in the same area. The source listing contains all 380
  five-image groups. The original run logged eight components before its merge and
  reconstructed 364 shots. The exact dataset is absent from the live failed-processor queue.
  The live source report validates all 1,900 headers and holds the capture out of Big routes on
  height. Preserve that hold. The field preflight binds all 380 families and verified all 1,886
  multipart layouts. The field metadata Job now passes server dry run with a fresh Job name.
  The local ODM 3.6.2 metadata trial passed all 1,520 spectral inputs and 380 complete
  families. The local metadata matches the archived positions and orientation of both omitted
  Block P shots and the four worst camera-position outliers. The terrain screen estimated 19.86
  m median height above ground. All 225 camera centers in the Block P comparison window
  exceeded 18.74 m. The original track archive links both omitted Block P shots to the largest
  component. Their best logged resections reached seven and nine inliers. Both local sparse
  runs recovered all 225 Block P shots. RootDSP-SIFT registered 368 shots with a 0.81 m maximum
  horizontal error in Block P. RootSIFT registered 366 shots with a 26.97 m maximum there. The
  private Field trial started with the verified RootDSP-SIFT solution and read-only source
  images. Both Block P comparison controls passed on the saved grid. The first private raster
  covers 33% of Block P. The original covers 98%. Keep the first raster private. The next trial
  reused 360 verified depth maps. Per-tile filtering and a seven-GiB texturing retry produced a
  private raster. It covers 97.78% of P and 99.80% of Q. Two central P windows show straighter
  rows. Both blocks retain visible defects. A pinned NIR render exposed 4,679 Block P cells
  with zero signal after local seam blending was disabled. All fell in or beside faces with no
  assigned source view. Native view reselection on the same mesh recovered none of those cells.
  A calibrated NIR projection found 520 gap cells outside every tested footprint. Only 43 cells
  had at least two positive samples per exposure group on the saved mesh. The nearby surface
  gave the same count. The 12 omitted exposures were too far away under the tested ray bound.
  Four-band projection and mesh visibility verified 43 gap cells with at least two clear views
  per exposure group. A private preview marks the other 4,636 gap cells as no-data. Alpha
  coverage fell from 97.78% to 96.80%. The mask interrupted 29.4% of the 6.4 m row samples in
  the south window. Block Q's northeast smear contains 2,819 seam-filled cells. Only four had a
  clear view from each exposure group. The central row break kept positive NIR in every sampled
  cell. A local surface correction improved the central-core NIR correlation from 0.225 to
  0.380 on identical views. Row alignment improved from 91.0% to 98.1% on 743 fixed samples.
  The western control stayed near 0.655. The four-band preview covers 11,470 of 12,376 cells in
  the central window. The pinned native test kept alpha on all 12,376 central cells. Core row
  alignment rose from 79.5% to 97.6% on 2,134 common samples. The corrected mesh lost views on
  125 faces touching raised vertices. The four-band test kept positive values in 12,224 cells,
  50 fewer than the saved mesh. Keep the result private and preserve the original product. The
  full NIR render improved core alignment from 78.4% to 97.1% on 2,131 common cells. Block P
  kept its positive coverage. The northeast Q gap still contains 2,819 zero cells. The
  remaining bands use the same view labels, and the full readback matched the NIR pixels. The
  private COG shows zero-signal cells as transparent. Visible coverage is 96.79% in P and
  98.84% in Q. Private source previews recovered 686 cells in the south P gap and 1,437 in the
  northeast Q gap. The remaining 571 and 1,382 cells stay transparent. At 14 Q camera joins,
  the 20 cm NIR jump at the 90th percentile was 2.16 times nearby controls. The native review
  adds 31,840 checked samples. At native resolution the Q camera join reads 1.21 times the
  controls. Nineteen adjoining-view samples passed without improving the outer join. A local
  same-view calibration lowered the north-south outer NIR jump from 1.61 to 1.17 times nearby
  controls. A standalone private COG passed full-grid readback. Coverage is 96.93% in P and
  99.42% in Q. On the frozen comparison grid the south Block P gap interrupts 2,509 of 10,861
  reference-aligned segments that the published July 24 raster covered. Block Q adds 1,088
  cells and loses 382 compared with the published raster. Keep the combined raster private. At
  an eight-pixel inset, the registered views miss 566 of 579 transparent cells in the Block P
  south window and 1,326 of 1,411 in the Block Q northeast window. Only eight and 29 cells have
  clear calibrated views at that inset. None of the 12 omitted exposures reaches either window
  within the conservative 60-degree ray envelope. Filling the larger gaps needs source coverage
  beyond the verified views. See the
  [remaining source view checks](../tmp/tasks/map/july24-residual-views-ELgNG3/README.md),
  [coverage and row support comparison](../tmp/tasks/map/july24-final-footprint-BSO3hP/README.md),
  [Block Q seam calibration and private COG](../tmp/tasks/map/july24-q-join-view-3NnezI9v/README.md),
  [native-grid review and join checks](../tmp/tasks/map/july24-native-source-crops-KYMIAE4y/README.md),
  [P and Q source recovery previews](../tmp/tasks/map/july24-p-south-source-WN4UGZUg/README.md),
  [Block Q native correction and join](../tmp/tasks/map/july24-q-native-mesh-JNOp0Fk8/README.md),
  [Block Q local surface trial](../tmp/tasks/map/july24-q-central-surface-fkXzm6f5/README.md),
  [Block P continuity and Block Q source coverage](../tmp/tasks/map/july24-pq-continuity-h5ms2R8c/README.md),
  [multiband controls and masked preview](../tmp/tasks/map/july24-multiband-jDHOYbJQ/README.md),
  [camera projection and geometry checks](../tmp/tasks/map/july24-source-geometry-mmHqMDNc/README.md),
  [texture gap and reselection evidence](../tmp/tasks/map/july24-seam-test-hLMzXQAZ/README.md),
  [tiled result and smaller trial](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-private-tiling-result.md),
  [row-direction controls](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/row-direction-controls.md),
  [private trial and comparison controls](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-private-trial.md),
  [matched descriptor comparison](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-sparse-comparison.md),
  [native preflight](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/native-preflight.md),
  [sparse reconstruction evidence](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/sparse-reconstruction.md),
  [terrain screen](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/terrain-screen.md), and
  [comparison and source checks](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/README.md).

- [/] Finish real Big metadata qualification and processing handoff. All 31 initial inputs are
  ready. The qualified worker and survey schedule are active. Verify full metadata results
  before each processor handoff. Keep immutable inputs, old Job identities and prior products.
  See the
  [activation record](../tmp/tasks/map/big-preparation-policy-2026-10-30/rollout/README.md).
  - [/] Queue the approved June 8 Big 2 metadata retry for scheduled capacity admission.
    Preserve exact metadata identity, immutable inputs, retry history and the three-processor
    cap. Keep ordinary identity checks and all quality holds. The implementation passed the
    full gate and 42 focused checks. The exact published image passed the native smoke test.
    The daemon, webserver, and run launcher use that image. Both service Pods are Ready and all
    three schedules remain running. The 18:00 UTC batch passed on the new image. It reported 44
    complete candidates and one failed candidate. The June 8 journal still matches the frozen
    admission for 4,660 images. The fresh metadata Job and separate reader passed. They
    verified 3,728 spectral images in 932 complete families. The exact processor plan passed
    server dry run. The November 29 recheck matched the Job UID, plan digest, and admission
    fingerprint. The metadata Job becomes eligible for cleanup on December 3 at 18:25 UTC.
    Obtain approval for this exact UID and processor digest before the scheduled handoff. See
    the
    [current approval preflight](../tmp/tasks/dev/june8-big2-approval-1931-20261129/README.md),
    the
    [scheduled run and metadata preflight](../tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/dagster.md),
    [native rollout checks](../tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/dagster.md),
    [release and admission evidence](../tmp/tasks/dev/dagster-retry-release-1226-20261126-nKLpvy/README.md)
    and the [handoff checks](../tmp/tasks/dev/big2-metadata-1214-20261126-dsbaPX/README.md).
  - [/] Verify full metadata results and processor handoffs. Thirty-seven historical products
    pass public map checks. Guard the June 8 Big 2 processor handoff after token-specific
    metadata checks. Preserve the three-processor cap. Remaining metadata, publication and map
    checks stay open.
  - [/] Verify both Big 1 processor results. Both original Jobs finished staging inputs and
    started ODM. June 17 started at 23:21:10 UTC and June 8 at 23:38:01 UTC on November 29. The
    read-only observer follows both original Job UIDs and checks their upload receipts. Check
    the outputs before publication. See the
    [armed observer](../tmp/tasks/dev/big1-processor-watch-20261130-SurT7GFn/README.md) and
    [native processor states](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/processor-init-state-2348.json).
    Use the
    [metadata readback](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md#metadata-report-readback)
    to match the outputs to the 585 June 8 and 547 June 17 complete spectral families. June 17
    completed at 02:21 UTC. An independent reader matched the stored orthophoto and eight
    priority files to the upload receipt. The report retained all 547 shots in one component.
    Raster coverage and map publication checks remain open. The original June 8 Job remains
    active. See the
    [June 17 output checks](../tmp/tasks/dev/big1-june17-processor-20261130-CYb2QoMi/README.md).
  - [/] Publish the bounded XMP reader through the Dagster CI image and qualify it on a later
    scheduled metadata Job. Match the CI receipt, verify the deployed module, and compare
    metadata and I/O for the native Job. The isolated release passed 46 focused tests on the
    protected main base. GitLab requires Maintainer access. The terminal API returned HTTP 401,
    and the verified SSH endpoint rejected the local key. See the
    [release preflight](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/xmp-prefix/release.md).

- [/] Regenerate historical Big survey areas and activate automatic same-day processing in
  Dagster. Combine compatible captures from each date, then select complete image families for
  each Big. Measure union coverage with overlap counted once. Preserve prior products and
  physical sources. Use separate immutable product versions. Admit clear cases and retain
  explicit holds for ambiguity.
  - [/] Extend discovery across all historical and future Big captures. Complete native
    qualification across the discovered physical prefixes. Retain explicit source, coverage and
    attempt holds.
  - [/] Backfill the 31 clear initial products and verify new and previous map products remain
    available. Continue other clear dates while held cases remain under review. See the
    [pipeline record](../tmp/tasks/map/big-history-pipeline-2026-10-29/).

## Same-day survey-area recovery

- [ ] Resolve held matches before admitting additional sources. Reconcile absent report members
      and unreported sources. Review sparse GPS, MRK timing, duplicate exposure IDs, and scan
      pose. Correct three Big route values in field slots with guarded catalog updates. Qualify
      complete image families, scan selections, and attempt boundaries for each candidate.
      Retain the [audit evidence](../tmp/tasks/map/all-set-match-audit-2026-10-27/README.md).

- [/] Recover September 25 Big 1–4 as separate survey-area products.
  - Preserve the published rasters and the October 29 Big 2 visual acceptance, including the
    recorded canopy texture and blending artifacts. See the
    [publication and acceptance summary](../CHANGELOG.md#2026-10-29).
  - [ ] Qualify detection of incomplete captures, continuations, and restarted attempts.
        Compare ordered captures, route progress, coverage, overlap, and image quality. Keep
        repeated attempts separate until selection. Missing evidence must remain unknown. A
        partial capture alone must not count as a complete area.
  - [ ] Review edge images and source compatibility for each area. Measure individual and union
        coverage without counting overlap twice. Prepare one bounded processing plan per area.
        Verify native output geometry and valid coverage before catalog publication.

<!-- working-on: Add linked sensor charts and optional map overlays with Apache ECharts and MapLibre. -->

## Sensor charts and map overlays

- [/] Add linked sensor charts and optional map overlays with Apache ECharts and MapLibre.
  - [ ] Define the sensor data contract and shared controls. Readings and charts must be
        public, as selected on October 27. Keep query credentials and the alias key on the
        server.
    - [ ] Resolve map inventory IDs and reading identities through an approved public or
          authenticated contract. Preserve public API privacy limits.
    - [ ] Share measurement, time window, aggregation, sensor selection, units, and color scale
          between charts and overlays.
  - [/] Add Apache ECharts for sensor history and comparison.
    - [ ] Open a chart panel from a sensor or block selection. Compare sensors and historical
          windows with clear units.
    - [ ] Show missing readings as gaps. Mark stale data and show the observation time.
  - [ ] Add sensor overlays through native MapLibre layers.
    - [ ] Color sensor markers by the selected reading or statistic. Shade vineyard blocks
          using defined same-unit summaries.
    - [ ] Add layer toggles, opacity, and a legend with a stable color scale. Keep labels
          visible above imagery and overlays.
    - [ ] Connect overlays to the shared time controls. Open matching chart history when a
          sensor or block is selected.
  - [ ] Keep support for later spatial overlays.
    - [ ] Define optional interpolated surfaces and contours with an explicit spatial method,
          coverage limits, and uncertainty. Label estimated values separately from
          measurements.
    - [ ] Evaluate deck.gl only when native MapLibre layers cannot meet a defined overlay
          requirement. Check MapLibre compatibility and layer order.
  - [ ] Verify the charts and overlays with real sensor data.
    - [ ] Check sensor identity, units, aggregation, missing readings, stale readings, and
          chart/map selection across representative time windows.
    - [ ] Check mobile layouts, accessible controls, loading and error states, query volume,
          and rendering performance.
    - [ ] Update the map guide with verified chart and overlay capabilities after
          implementation.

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

- [ ] SKIP Recover the two missing March 25 M3M D videos before moving their source folders.
  - Duplicate cleanup is a likely explanation. Keep recovery parked unless a clip is needed or
    an original backup surfaces. The duplicate identity and original bytes remain unverified.
  - [ ] If recovery resumes, obtain an owner-side Nextcloud deleted-files check or a backup for
        `DJI_202603251241_001` and `DJI_202603251254_002`. The current account cannot read the
        shared-folder owner's trash.
  - [ ] Verify complete video bytes and reconcile the second set's four-part upload before
        clearing either integrity hold. Preserve the existing chunks and folders meanwhile. See
        [archived March 25 recovery audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/MARCH25_VIDEO_RECOVERY_AUDIT.md).

- [/] Validate the quality-focused ODM policy on new RGB and multispectral work.
  - October 16 current RTK policy: record fixed, float, unknown, and correction-age evidence.
    These fields alone do not require approval or hold a set. Other quality checks still apply.
    Observed position conflicts still hold publication. Absolute accuracy remains unverified.
    This direction supersedes earlier RTK-only holds in the records below.
  - [ ] If the temporary workspace audit becomes maintained, use one owner for COPY selection
        and file classification. Test raw-image, startup-created, and mounted files. The
        current frozen rollout checks remain temporary reviewed helpers.
  - Our October 16 direction: prioritize results across sets and skip the July 3 repair. Keep
    the current parameters while comparing actual options and visual outcomes. Passing examples
    exist, but no majority pass rate under identical settings is established. See the
    [cross-set review](../tmp/tasks/map/ODM_CROSS_SET_REVIEW_2026-10-16.md).
  - [/] Verify the current profile on the next independent eligible RGB and multispectral
    captures. Keep the parameters unchanged. Check full source eligibility, spatial overlap,
    and same-day companion scans. Use vineyard row detail and band alignment to assess useful
    output. The completed-reference comparison does not replace this admission test.
    - [ ] If the temporary source auditor becomes maintained, reuse the native transfer
          selection owner and test plain and suffixed band filenames. The current complete
          source selection and corrected admission already pass.
  - October 14–15 native trials retain all sources and quality holds. The August 7 spectral
    cloud failed the extent guard. The first RGB cloud passed that guard, but its processor and
    controller failed together during georeferencing. The cause remains unproved. The June 22
    Big 2 native process and 1,202-file upload check passed. Its 83/94 reconstructed shots
    failed the 90% gate, so no COG or catalog write followed. Local raster checks found
    northern row variation and insufficient northern NIR matches. Native valid pixels cover
    only 13.60% of the full assigned boundary. A later RGB retry never started because of a CSI
    mount failure. Its isolated replacement completed native processing and a 2,261-file upload
    check with zero differences. All 354 RGB shots reconstructed in one component. Sampled
    B-North coverage passes at 99.9925%. Native northeast texture stretching remains. Keep
    source-position, public-metadata, raster-quality, and checkpoint checks open. See the
    [qualification record](../tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md).

  - [/] Verify an admitted job uses the deployed dense, calibration, GSD, memory, time, shot,
    GPS-error, and boundary-pixel gates. Check both modalities before closing this task.
  - [/] Compare output gaps, row geometry, and spectral band alignment with source images and
    retained products. Do not infer improvement from the gate results alone.
    - [ ] Resolve northern NIR support and row variation. Complete RGB and full-scene checks.
  - [ ] Obtain surveyed checkpoints, measure horizontal and vertical residuals, and approve an
        accuracy threshold before making any absolute accuracy claim.
  - [/] Mark new sorted-ODM STAC products' absolute accuracy as unverified in public metadata.
    - [ ] Verify the field on the first automatically published sorted-ODM STAC item for each
          modality.
  - [/] Add source RTK solution and correction-age summaries to future product metadata and
    verify them on both modalities. See `ODM_QUALITY.md`,
    [ODM_SHOT_COMPLETENESS_GATE.md](../tmp/tasks/map/ODM_SHOT_COMPLETENESS_GATE.md),
    [ODM_COG_COVERAGE_GATE.md](../tmp/tasks/map/ODM_COG_COVERAGE_GATE.md),
    [ODM_BAND_ALIGNMENT_REVIEW.md](../tmp/tasks/map/ODM_BAND_ALIGNMENT_REVIEW.md), and
    [ODM_RTK_GCP_AUDIT.md](../tmp/tasks/map/ODM_RTK_GCP_AUDIT.md).
    - [ ] Verify the summary on the next admitted RGB and multispectral public STAC products.
- [ ] Diagnose the concurrent RGB processor and controller failures and qualify isolated
      retries.
  - Both retained Jobs reached `BackoffLimitExceeded` near `2026-10-15T02:49Z` on
    `k8s-chase-ci-02.calit2.optiputer.net`. Their Pods are gone. The durable processor log
    records a passed extent guard, completed texturing, and point-cloud georeferencing before
    it ends. No RGB S3 checkpoint exists. Recover tenant-visible termination or host evidence,
    then verify placement and scratch access for a new isolated full-source trial. Capture Pod
    termination details durably before they disappear. Keep the original Jobs, shared log,
    source-position hold, and final quality gates. The replacement uses separate controller and
    processor hosts and saves sampled Pod states. This does not establish the original cause.
    See the [qualification record](../tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md).

<!-- working-on: Resolve June 22 Big 2 shot loss and raster variation before another full spectral trial. -->

- [/] Resolve June 22 Big 2 shot loss and raster variation before another full spectral trial.
  - The isolated raster has 83/94 Green shots and 13.60% native boundary coverage. The retained
    grouped model includes seven of its eleven missing shots and passes the current sampled COG
    coverage screen. Fresh companion headers verify 675 complete families, fixed RTK, and
    correction ages of 1.6–2.8 seconds. Both complete source folders pass the fresh header,
    clock, MRK, and canonical grouped-plan checks. The reviewed 3,076-image metadata preflight
    succeeds. All five reports verify, including full-file hash records and their cache
    binding. Resolve northern NIR support and row variation before another trial. Preserve the
    full source group, existing gates, native output, and retained products. See the
    [spectral record](../tmp/tasks/map/ODM_SPECTRAL_FOLLOWUP_2026-10-15.md).

- [/] Retire the old Kubernetes TLS compatibility hook from Dagster. The webserver and daemon
  passed authenticated SDK reads with isolated Python and strict defaults. Both build paths now
  omit the hook. The full repository gate and protected-main CI input checks passed. Restore
  GitLab write access, publish the scoped image, and qualify both services and a scheduled run
  on the immutable digest. Check the other service-account clients before changing their
  settings. See the
  [source and release checks](../tmp/tasks/map/dagster-strict-tls-20261129-Vmr7xmQ7/README.md).

- [ ] SKIP Resolve July 3 B-North RGB northeast texture stretching before visual release.
  - Skipped at our direction on October 16. Preserve this case and its release hold. Resume
    only if we request it. Complete file families and 354 reconstructed shots do not establish
    sufficient spatial overlap.
  - The public map lists the July 3 B North NDVI orthomosaic under Multispectral. The RGB
    output with the texture defect remains on visual release hold. See the
    [public map](https://map-ihv-cenic.nrp-nautilus.io/).
  - Both products use source `DJI_202607031154_002`. It has 354 nadir still exposures, each
    with four multispectral bands and one RGB image. Terrain-based clearance estimates range
    from 18.9 to 22.1 m. See the
    [source verification](../tmp/tasks/map/july3-bnorth-source-20261125-DkDe3m/README.md).
  - Nine native detail windows show a northeast defect despite complete shots and passing
    coverage. The exact 1,536-square RGB window is byte-identical in native ODM output and its
    COG. Preserve the visual release hold, original images, all output, and catalog records.
    Establish a fast defect-sensitive comparison before testing a bounded native repair. Do not
    infer quality or ground accuracy from pixel spacing, coverage, or reprojection error. See
    the [raster review](../tmp/tasks/map/ODM_RGB_RASTER_REVIEW_2026-10-15.md).
  - Six fixed crops now provide a local comparison in less than 0.2 seconds. The native and COG
    controls retain the same known failure. Visible smear boundaries follow steep projected
    2.5D mesh faces. Mesh and texture selection remain competing causes. No repair trial or
    publication occurred. See the
    [comparison record](../tmp/tasks/map/rgb-texture-comparison-2026-10-15/README.md).
  - [ ] SKIP Resolve the remaining surface-model and source-admission failures before a
        full-scene trial. Test a 3D surface from the retained normal-bearing points. First
        verify visible upper-face labels and UV mapping against the retained grid and original
        failure. Hidden faces cannot count as visible smear. Exposed lower faces cannot conceal
        an unsupported upper surface. Keep photographic controls and establish correspondence
        over changed areas. These tests do not prove that new captures are necessary or that
        existing captures suffice. Missing or untextured areas cannot pass repair. Keep the
        source-position and publication holds. Use the
        [previous surface and photographic support tests](../CHANGELOG.md#2026-10-16) as
        controls.

- [ ] Resolve the August 7 B-North pre-mesh geometry hold before another full trial.
  - Preserve the failed processor and checkpoint. The filtered cloud spans 13.3 km horizontally
    and 14.7 km vertically despite plausible camera positions and coarse GPS-error figures. The
    full scan finds 444 extreme dense points, with 72 already present in the sparse model. The
    native track screen binds all 72 extreme points to nearly parallel rays. A one-degree
    screen still leaves a 399 m vertical span. Establish the final-bundle cause and qualify a
    full-source isolated repair. Keep the extent guard, source-position hold, and public
    quality checks. See the
    [qualification record](../tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md).

- [ ] Investigate matching-ETag S3 replacement rejection before mutable state uses `IfMatch`.
  - October 14 diagnostic objects return HTTP 412 with matching ETags across quote, payload,
    and checksum controls. Preserve the trial's append-only journal. Diagnose the endpoint
    contract before claiming conditional replacement or writer fencing. See the
    [native qualification record](../tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md).

- [ ] Diagnose ODM metadata node eviction and scratch mount failures with tenant evidence.
  - Original native preflights failed on `k8s-haosu-23.sdsc.optiputer.net` and
    `gp-argo.usd.edu`. A later RGB retry never started because scratch mount operations
    remained busy on `exp-19-11.sdsc.optiputer.net`. The June 22 follow-up metadata worker also
    stalled in `ceph_mdsc_wait_request` on the first host, with no reports. Its scoped operator
    timeout produced a retained `DeadlineExceeded` failure. A later RGB attempt on
    `moff.sdstate.edu` had twelve CSI mount errors and never started a container. Its scoped
    deadline retained the real failure before replacement. Preserve the failed and suspended
    Jobs, events, and claim. Check node health and storage access through allowed tenant probes
    before reusing these hosts. Successful replacement preflights do not establish an
    infrastructure repair. See the
    [qualification record](../tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md).

  - October 15 follow-up readers hit a fresh CSI operation conflict on
    `node-2-3.sdsc.optiputer.net` after successful native processing. Preserve their Jobs and
    events. A read-only consumer on another node retrieves essential receipts and the exact
    dense-cloud crop. That readback does not establish storage repair. See the
    [RGB isolation record](../tmp/tasks/map/rgb-texture-isolation-2026-10-15/README.md).

- [ ] Resolve the July 24 F multispectral quality hold before another full reconstruction.
  - [ ] Review field safety and terrain before flying the proposed overlap route. Use the
        [archived capture plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/JULY24_F_RECOVERY.md).
  - [ ] Obtain the original new F capture, with complete five-image families and RTK evidence.
        Check native overlap and reconstruction support before another full ODM trial.
  - [ ] Select and verify a trial that closes the central seam, 250 empty rows, west-edge gaps,
        and terrain defect before replacing the held catalog product. Keep the two existing
        trials isolated. See [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md).

- [/] Finish sorting acceptance and its pending production work.
  - [ ] Measure native valid pixels inside each assigned boundary where no current quality
        audit exists. Resolve each of the 21 processing holds by source recovery, verified
        video frames with GPS, or a recorded scope decision. Track ODM failures under the
        orthomosaic task below.
    - [ ] Check the March 3 repair and N-only positions against independent control. Revisit
          their visual scopes and the two retired standalone G COG objects after the position
          audit. Do not claim precise ground position from the current raster comparisons.
    - [ ] Verify May 25 Big 3 D-video intrinsics independently and screen full-route geometry.
          Select sharp crop-only frames before a raster trial; the file-boundary model is
          local.
    - [ ] If the camera and full-route checks pass, run an isolated multi-pass RGB raster
          trial. Check native valid pixels, row geometry, and optical crop coverage before any
          public raster. Keep F TIFFs out of the native multispectral path.
    - [ ] Fix May 29 Cb's SW3 path. Check the video camera settings and independent ground
          control, then estimate the roof-pair geometry again and test the full path. Keep the
          Cb raster held.
  - [/] Diagnose the held July 27 Big 1–4 mosaic's cross-source pose jumps. The isolated
    `1308_003` trial reconstructed all 71 Green shots, but the full combined product remains
    held. Verify a complete replacement before restoring its public raster asset. See
    [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
    - [/] Reconstruct a full Big 1–4 replacement and check its raster at stable landmarks and
      across all four route boundaries. Verify row shape, band alignment, and native valid
      pixels before removing the public quality hold.
      - [ ] Restore Big 1 coverage in a separate candidate using the early 465-shot `1158_001`
            group without reopening the held camera jump. Keep the public hold.
      - [ ] Qualify the private July 27 disjoint mosaic before any public replacement.
        - [ ] Resolve the 22 NIR and four RedEdge grid points without reliable band matches,
              concentrated in Big 3 and Big 4. Inspect stable edges or obtain another
              independent band check at the exact listed points. Reconcile the earlier 100 m
              `north_road` NIR and `central_road` RedEdge edge shifts with their conflicting
              exact-window SIFT and high-pass results; see
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
        - [ ] Resolve cross-date position variation before publication. Stable-road or phase
              checks now support the four August 11 windows that lacked broad SIFT support, but
              western Big 4's SIFT and phase offsets differ. August 17 differs from July 27 by
              about 1–3 m in supported Big 2–4 windows and supplies no surveyed control. Check
              stable landmarks across dates and record any remaining placement conflict.
  - [ ] On the next approved acceptance batch, use the tested root-depth transfer owner without
        the historical controller overlay. The September batch is terminal with 50 completed,
        nine failed, and three excluded entries; do not restart v23 as a queue recovery. Verify
        nested and foreign media stay in their source folders and out of ODM scratch. See
        `README.md` and
        [ORIENTATION_SOURCE_AUDIT.md](../tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md).
  - [ ] Provide a local PVC or provisioner for separate ODM stage Pods. The September 20
        `local-storage` probe had no matching PV. On September 28, this tenant could create
        claims and Pods but could not create or list cluster-scoped PVs or create a
        StorageClass. See `ODM_QUALITY.md` and `tmp/odm-local-pvc-probe-20260920/`.
    - [ ] Obtain an operator-provisioned NVMe-backed local PV with a usable claim, or a
          provisioner that can create those PVs. Confirm node affinity, capacity, and the
          reclaim and cleanup policy before using it for ODM stages.
    - [ ] Run separate writer and reader Pods on the claim. Verify byte persistence, the NVMe
          mount, and cleanup only after a checked upload. Keep the current single-Pod workspace
          until that proof passes.
  - [ ] Recompute the current sorted-set count and the 90% target after the holds and moves are
        resolved. Do not count an approved move as a completed move. See `SORTING.md`,
        [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md),
        and the orthomosaic task below.

- [ ] Finish one-product, same-day mosaic views across their assigned boundaries.
  - [ ] Review August 4 Big 4's 2,472,297 missing pixels inside the source grid. Hold its clip
        until source quality and valid coverage pass; Big 1–3 are already public.
    - [ ] Find original same-day source coverage for the southern strip or verify an alternate
          reconstruction from the selected frames. If neither can fill the gap, record the Big
          4 view as unavailable for August 4. Repeat native valid-pixel and optical review
          before any publication. Do not use the separate August 7 capture as August 4 source.
  - [ ] Complete the held July 27 combined product and its boundary views only after its
        geometry passes. Keep August 7 separate from August 4 and separate survey sessions
        distinct.
  - [ ] Check source overlap and capture settings before admitting another same-day group. For
        each accepted product, keep one full `All` mosaic, attach typed clips to that item,
        measure native valid pixels, and verify public tiles and saved map views. August 17,
        July 20, and August 11 already have four public clips each. See
        [COMBINED_MISSION_RASTER_AUDIT.md](../tmp/tasks/map/COMBINED_MISSION_RASTER_AUDIT.md)
        and [MISSION_CONTINUATION_REVIEW.md](../tmp/tasks/map/MISSION_CONTINUATION_REVIEW.md).

- [ ] Confirm July 27 H4 canopy clearance before another salvage test. Obtain the flight path
      or independent terrain and canopy heights; the May 28 surface model's height reference
      and July fit remain unverified. Then test an isolated RGB-guided or alternate-primary
      approach and verify geometry before replacing the published layer. See
      [JULY27_H4_FLIGHT_SETTINGS.md](../tmp/tasks/map/JULY27_H4_FLIGHT_SETTINGS.md).

- [ ] Reconcile the December 16 H4 full-resolution COG and recovery record. **Deferred, low
      priority:** The source date is December 16, 2025. On October 25, the user asked to skip
      pre-2026 work. The revised strip trial was cancelled, and its exact Job and owned Pod are
      absent. Keep validity, publication and recovery completion unqualified. See the
      [cancellation record](../tmp/tasks/dev/todo-closeout-2026-10-25/h4-strip-native-r2/README.md).
  - The November 26 check confirmed the existing public object version. Signed metadata reads
    returned HTTP 404 for the current plan's COG and native TIFF keys. The batch still records
    the failed COG step and 16 previous retries. See the
    [read-only check](../tmp/tasks/dev/direct-odm-live-0813-20261126-tz7hdy/README.md#h4-approval).
  - [/] Define and verify valid-pixel semantics for the existing four-band float32 orthophoto.
    Produce a native-grid COG with a valid mask without repeating the full ODM render.
    - [/] Scan the complete native grid for unexpected values, create the full masked COG, and
      verify base pixels, mask, overviews, and boundary coverage before replacement.
      - [/] Rerun the corrected mask and verify the four-band COG, internal mask, overviews, S3
        readback, and native H4 valid pixels.
        - [ ] Select an isolated conversion trial from the recovered diagnostics. Verify TIFF
              bytes, internal mask, overviews, S3 readback, and native H4 coverage before any
              public replacement. The Pacific winddown archived and removed the bounded-cache
              Job. Preserve its saved definition, recovered diagnostic file, and the retained
              reviewed-range failure. See the
              [failed workload review](../k8s/monitoring/incidents/2026-10-04-completed-failed-followup.md).
  - [ ] Verify its public COG, coverage, preview, STAC item, and source URI. Then repair the
        failed approval state and write a successful completion report. Preserve the current
        public object until a verified replacement is ready. The current 96 GB COG and STAC
        item are live, but the COG lacks a validity mask and the recovery Job failed. See
        [DEC16_H4_COG_RECONCILIATION.md](../tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md).

- [/] Finish processing and publication for the September 18 sorted assignments.
  - [ ] Resolve the four orientation-held entries without retrying their combined failed Jobs:
        February 8 Cb, Cb+Cc, and P, plus August 7 P+Q. Keep separately reviewed Cc products
        under their physical source and actual capture scope.
  - [ ] Diagnose and retry the three nadir-screened failures: July 24 Ca–Cc, August 7 B North,
        and May 25 Big 1. Their all-image metadata preflights passed, but the old failed Jobs
        have no retained checkpoint objects at their configured paths. Persist processor logs
        and verify raster quality and live catalog items before completion.
    - [ ] Check the July 24 Ca–Cc map. Ten of 170 sampled Cb sites have no pixels. Check the 18
          missing camera positions, full block edges, and bands. Keep the map private.
      - [ ] Count native valid pixels across Ca, Cb, and Cc; map the internal gaps and edge
            defects. Check the omitted shots and compare all bands with native source images
            before any repair or publication.
  - [ ] Keep July 24 F on its separate seam and terrain hold. Require new overlap evidence and
        a verified raster before retrying publication. See
        [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md).
  - [ ] For video-only or insufficient-photo inputs, require verified frame extraction and GPS
        before an RGB mosaic. Keep capture-footprint estimates separate from raster coverage.
        Complete COG conversion, STAC registration, and public map checks before counting a set
        as published. See
        [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md).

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
        access. The July 30 callback check failed with an invalid redirect. See
        `../CHANGELOG.md`.

## Phase 1: Foundation follow-up

- [ ] Recheck live capture-path and footprint records. The July 13 audit found zero in both
      side tables although schema and writers existed. Populate real approved captures, verify
      their geometry in PostGIS and STAC, and then use them for map paths and footprints.

## Phase 2: Ingestion tooling

- [ ] Run the full external extractor toolchain for each explicitly approved production set
      that still lacks a verified extractor report. The Ca and July 3 F M3M runs completed; the
      scheduled inventory report records requirements but does not run every extractor. Use the
      bounded `map_sorted_extractor_job`, then verify output counts and errors for each
      selected set.
- [ ] Reconcile each approved derivative processor and processed-output upload with its public
      COG, STAC item, and source identity. The Priority Tasks own the September assignment
      batch and failed stages. Do not treat a planned derivative as a published one.
- [ ] Decide whether intake must run when S3 uploads arrive. If it must, add and verify an S3
      notification watcher; otherwise keep the nightly schedule and manual run as the contract.

## Phase 3: Raster imagery pipeline

- [ ] Process each approved multispectral capture into a verified source raster or public COG.
      Apply the quality holds in Priority Tasks; do not count a source footprint as raster
      coverage.
- [ ] Create NDVI or other vegetation-index rasters from accepted multispectral inputs. Verify
      band alignment, valid pixels, source identity, and public tile rendering.
- [ ] Use ODM for approved captures that need an orthomosaic, DEM, or point cloud. Check the
      output geometry and publication gates before registering any derivative.
- [ ] Register each approved RGB, multispectral, and vegetation-index dataset in live STAC with
      its public asset and footprint. Verify search results and public range reads.
- [ ] Show verified dataset footprints on the map and add a metadata inspection panel.
- [ ] Add map filters for block, date and time, source device, and modality. Verify their
      results with a representative vineyard block and real published imagery.
- [ ] Generate thumbnails, frame samples, panoramas, or proxy video for approved source media
      that needs conversion. Verify each derivative's source link and public access.

## Phase 4: Sensor Overlay

Use the [priority visualization task](#sensor-charts-and-map-overlays) for the chart and
overlay implementation.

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

- [ ] Store meshes, point clouds, splats, 3D Tiles, and viewer-ready exports in S3.
- [ ] Add metadata and footprints for 3D assets in STAC.
- [ ] Add anchor geometry for 3D assets in PostGIS.
- [ ] Add a Cesium 3D/digital-twin view.
- [ ] Add a Three.js local 3D panel only if a lightweight non-geospatial viewer is needed.
- [ ] Add the ability to open a 3D asset in a side panel.
- [ ] Add an option to overlay a local 3D scene on the map.
- [ ] Add a transition from map view to local 3D scene view.
- [ ] Verify users can discover and load 3D reconstructions for a selected place and time.

Defer advanced 3D polish until the core space-time data model is stable.

## Cross-cutting follow-ups

- [ ] Fix iPhone capture times and video types.
  - [ ] Use timezone-bearing `CreationDate` when XMP agrees. Test date boundaries. The July 10
        `CreateDate` values are 91–144 seconds later.
  - [ ] Use the camera source to classify ground-level clips. Recheck sorted iPhone records
        labeled `drone_rgb_video`.

- [ ] Handle completed moves under `IHV_UPLOAD/_misc/`.
  - [ ] Verify the five local presentations that have cloud copies, then resolve the local
        files.
  - [ ] Map `_misc/` destinations back to upload sources in
        `storage/scripts/preupload_reconcile_unsorted_report.py`. Test that nightly uploads do
        not restore retired paths.

- [ ] Review Dagster placement in the regular node exclusion audit. Check
      `k8s-chase-ci-07.calit2.optiputer.net` and the current placement override. Remove an
      override only when ordinary placement works. The September 12 kubelet timeouts have no
      proven cause.

- [ ] Include sorted I360 telemetry in glasses time and location matching.
  - [ ] Add the three July 23 recordings and their 41,813 GPS samples to the reference input.
        Keep the filename time and Pacific timezone for videos.
  - [ ] Flag location conflicts with time-matched I360 GPS. Review the H5 placement of chunk
        002, which crosses H4 and H5, before changing sorted associations.
