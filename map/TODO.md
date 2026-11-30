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

- [x] Bind companion multispectral JPEGs to complete survey families. June 8 and June 17 Big 1
      each retain two extra `_F.JPG` views. Native headers match their RGB capture UUIDs and
      timestamps. Preserve all source objects and headers. Keep unmatched views and incomplete
      families held. Retain MRK, pose, clock, multipart and same-day checks. Verify full native
      reports before clearing either old hold. The original checkpoints had a family-count hold
      and no header rows. The fresh native scans qualified 5,704 headers, 1,140 five-image
      families and 5,600 multipart layouts. The deployed ExifTool release matched all eight
      sampled companion and RGB headers. The isolated preview selects 585 and 547 Big 1
      families. It also suppresses both Big 2 choices under the overlap rule. An isolated
      replay excludes each flight's first three families from area discovery and preserves all
      six Big 2–4 selection hashes. The maintained Dagster tick froze both Big 1 plans in
      isolation and preserved all six other plan versions. GitLab job 200071 supplied the
      Dagster image. A native Job matched all three workflow hashes and verified both launch
      bindings. Kubernetes accepted dry runs for the daemon, webserver, and run launcher. The
      staged policy preserves all 188 live seeds, and both held inventories match their
      reviewed hashes. The daemon, webserver, and run launcher now use the deployed digest. The
      code location and daemon heartbeats pass. The 18:50 UTC scheduled worker passed. The two
      reviewed checkpoints and bound policy are live. A separate Pod verified the installed
      files and their backups. The 19:10 UTC worker passed. Its review cursor stopped at 125 of
      210, before it wrapped to the two held source reports. Their holds and five of the
      isolated plan versions remained unchanged. The 19:20 UTC worker also passed. The two live
      Big 1 catalog identities reproduce their expected plan versions. June 8 Big 3 uses a
      different production dataset ID and keeps the same 511-family selection. The 21:10 UTC
      run admitted 585 June 8 families and 547 June 17 families. Each admission contains two
      companion proofs. Both plans reached `odm_download_submitted`. A separate read matched
      both admission hashes and all six live neighboring hashes. See the
      [publication and review cursor](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md),
      [runtime rollout](../tmp/tasks/dev/big1-dagster-rollout-20261129-ywJ9Ym4P/README.md),
      [image and live input checks](../tmp/tasks/dev/big1-ci-image-20261129-pmD4O1lo/README.md),
      [admission and release checks](../tmp/tasks/map/big1-admission-0631-XPJ568kf/README.md),
      and the
      [live holds and fresh scan](../tmp/tasks/map/companion-native-0541-bH4g8ZX0/README.md).

- [/] Finish real Big metadata qualification and processing handoff. All 31 initial inputs are
  ready. The qualified worker and survey schedule are active. Verify full metadata results
  before each processor handoff. Keep immutable inputs, old Job identities and prior products.
  See the
  [activation record](../tmp/tasks/map/big-preparation-policy-2026-10-30/rollout/README.md).
  - [x] Qualify the 250m CPU / 1 GiB canary. Its 2,240 selected spectral images complete.
  - [x] Admit eleven cache-preserving replacements after both reviews and all eleven native
        preflights. The qualified operator records each new UID and retains the old identity.
  - [x] Verify all eleven replacement downloads complete with zero failed replacement Jobs.
        Twenty-nine of the 31 initial inputs are prepared; all eleven old specifications remain
        unchanged.
  - [x] Qualify maintained cache, stage-budget and processor-admission renderers. All 6,144
        tests and native controls pass, with eight existing skips. See the
        [qualification record](../tmp/tasks/map/big-preparation-policy-2026-10-30/README.md).
  - [x] Complete the final two input retries. All 31 initial inputs are prepared. Retain the
        original failed Jobs and verify both retry histories. See the
        [retry record](../tmp/tasks/map/big-failed-input-recovery-2026-10-30/README.md).
  - [x] Activate the maintained runtime and survey schedule. The first natural run succeeds
        with the qualified image in its actual run Pod and submits 30 metadata Jobs. Preserve
        the scoped database credentials and three-processor cap.
  - [x] Admit one June 8 Big 2 metadata retry after node failure. Both reviews and the exact
        native preflight pass. Preserve the original failed Job and prepared images. See the
        [retry record](../tmp/tasks/map/big-metadata-failure-2026-10-30/README.md).
  - [x] Complete the June 8 Big 2 metadata retry. Both containers exit zero with no restarts.
        Its 3,728-image metadata stage finishes in 8 minutes 47 seconds. Keep the processor
        handoff separate and preserve the three-processor cap. See the
        [metadata result](../tmp/tasks/map/big-metadata-failure-2026-10-30/metadata-success.json).
  - [x] Reduce unchanged survey-journal checkpoints. All 6,198 tests and seven native controls
        pass, with ten existing skips. Both reviews and the guarded image rollout pass. The
        first natural run succeeds with matching source in its actual Pod. Preserve all 31
        admission references and hashes, existing completions, operator holds and prior
        products. See the
        [task record](../tmp/tasks/map/survey-journal-checkpoints-2026-10-31/README.md).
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
  - [x] Verify the June 8 and June 17 Big 1 source downloads. Both scheduled Jobs passed with
        2,340 and 2,188 spectral files. The native transfer lists and cache mappings matched
        the reviewed admissions. See the
        [download and handoff checks](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md#source-download).
  - [x] Read both Big 1 metadata reports from the original scratch claim. Both original Jobs
        completed. One read-only reader verified all six reports for each date. June 8 has
        2,340 nadir spectral images in 585 complete families. June 17 has 2,188 in 547 complete
        families. Every image has a fixed RTK solution. See the
        [metadata readback](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md#metadata-report-readback).
  - [x] Verify both scheduled Big 1 processor handoffs. Both natural Dagster runs completed.
        The native Jobs matched the approved plan versions. The active count was two under the
        limit of three. See the
        [native handoffs](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/processor-handoffs-2320.json).
  - [/] Verify both Big 1 processor results. Both original Jobs finished staging inputs and
    started ODM. June 17 started at 23:21:10 UTC and June 8 at 23:38:01 UTC on November 29. The
    read-only observer follows both original Job UIDs and checks their upload receipts. Check
    the outputs before publication. See the
    [armed observer](../tmp/tasks/dev/big1-processor-watch-20261130-SurT7GFn/README.md) and
    [native processor states](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/processor-init-state-2348.json).
  - [x] Reduce XMP reads in ODM metadata Jobs. The new command returned the same metadata after
        reading 384 KiB for six Big 1 TIFFs. The pinned parser read 60.5 MB. The full
        repository gate and both Kubernetes dry runs passed. See the
        [native parser comparison](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/xmp-prefix/README.md).
  - [/] Publish the bounded XMP reader through the Dagster CI image and qualify it on a later
    scheduled metadata Job. Match the CI receipt, verify the deployed module, and compare
    metadata and I/O for the native Job. The isolated release passed 46 focused tests on the
    protected main base. GitLab requires Maintainer access. The terminal API returned HTTP 401,
    and the verified SSH endpoint rejected the local key. See the
    [release preflight](../tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/xmp-prefix/release.md).

- [x] Qualify the full repository gate within its existing time limits. The unchanged
      `make lint build test` command passes 6,114 Python cases with eight existing skips.
      Preserve the 20-second import bound, full collection and 30-minute run deadline. The
      historical import timeout remains unreproduced. Its cause remains unknown. See the
      [gate record](../tmp/tasks/dev/repository-test-gate-2026-10-30/README.md).

- [x] Restore direct-ODM preparation through the qualified West scratch volume. All 31
      replacement containers start. The next natural Dagster run succeeds with the qualified
      worker. Preserve the original claim, suspended Jobs, immutable admissions, 25 previous
      Big rasters, 221 original catalog records and 44 boundaries. All 87 focused controls,
      both reviews, native controls and 6,113 aggregate cases pass, with eight existing skips.
      See the
      [recovery record](../tmp/tasks/map/big-history-pipeline-2026-10-29/scratch-recovery/README.md).

- [/] Regenerate historical Big survey areas and activate automatic same-day processing in
  Dagster. Combine compatible captures from each date, then select complete image families for
  each Big. Measure union coverage with overlap counted once. Preserve prior products and
  physical sources. Use separate immutable product versions. Admit clear cases and retain
  explicit holds for ambiguity.
  - [x] Qualify immutable versioned plans against all four September 25 reference selections.
        All 44 focused controls, both reviews and the full gate pass. See the
        [planning record](../tmp/tasks/map/big-history-pipeline-2026-10-29/slice-1/README.md).
  - [x] Qualify native inputs and versioned admission plans for 32 initial Big products across
        15 dates. Check 34 captures and each of their 59,306 multipart objects. Hold two July13
        repeat groups and preserve the existing June22Big2 quality hold. All 124 focused
        checks, both reviews, native image controls and 6,102 aggregate cases pass, with eight
        existing skips.
  - [x] Keep the existing June22Big2 processing hold in the maintained capture approval gate.
        Prefix moves, inventory refreshes and processing revisions cannot clear it. All 83
        focused controls, both reviews, the native image and 6,112 aggregate cases pass, with
        eight existing skips. See the
        [guard record](../tmp/tasks/map/big-history-pipeline-2026-10-29/slice-3/README.md).
  - [/] Extend discovery across all historical and future Big captures. Complete native
    qualification across the discovered physical prefixes. Retain explicit source, coverage and
    attempt holds.
    - [x] Prioritize unfinished survey-source layouts without starving inventory review. All
          6,203 tests and twelve native controls pass, with ten existing skips. The guarded
          rollout and first scheduled run pass. March 26 layout checks advance from 1,200 to
          all 2,064 multipart images. Keep the ordinary cursor, source bindings and holds. See
          the
          [task record](../tmp/tasks/map/survey-source-layout-priority-2026-10-31/README.md).
    - [x] Prioritize unfinished companion captures without delaying ordinary source review. The
          qualified image is active. Its first scheduled run matches fifteen runtime source
          files. March 26 advances from 456 to all 2,260 native headers and passes source
          qualification with an unchanged inventory. Keep the same-day hold, native checks and
          source caps. See the
          [progress record](../tmp/tasks/map/march26-companion-review-2026-10-31/progress-20261101/README.md).
  - [x] Connect discovery, native qualification, processing and verified publication to the
        active Dagster schedule. Both immutable images are ready. The first natural run submits
        31 input-preparation Jobs without admission errors. Preserve all 221 original catalog
        records, 44 boundaries and 25 prior Big raster objects. See the
        [activation record](../tmp/tasks/map/big-history-pipeline-2026-10-29/activation/README.md).
  - [x] Verify the first three historical publications in the public map. June 8 Big 4 covers
        its full route boundary. August 11 Big 2 completes block M, and September 11 Big 3
        completes block Q. Both partial products retain partial labels. Preserve all 221
        original catalog records, 44 boundaries and 25 previous Big rasters. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/checkpoint/README.md).
  - [x] Verify July 20 Big 1 as the fourth historical publication. Its raster covers about
        99.999% of the route boundary. Both vegetation views render in the public map. Preserve
        all 221 original catalog records, 44 boundaries and 25 previous Big rasters. Absolute
        positional accuracy remains unverified. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/fourth-publication/README.md).
  - [x] Verify June 1 and June 29 Big 1 as the fifth and sixth historical map products. Each
        raster covers more than 99.999% of its route boundary. Both vegetation views render.
        Preserve all 221 original catalog records, 44 boundaries and 25 previous Big rasters.
        Absolute positional accuracy remains unverified. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/fifth-sixth-publications/README.md).
  - [x] Verify June 17 Big 3 as the seventh historical map product. Its raster covers about
        84.31% of the route boundary and passes the coverage threshold for block Q. Keep the
        partial label. Both vegetation views render. Preserve original catalog records,
        boundaries and previous Big rasters. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/seventh-publication/README.md).
  - [x] Verify August 17 Big 2 as the eighth historical map product. Its raster covers more
        than 99.999% of the route boundary. All ten declared fields pass the coverage
        threshold. Both vegetation views render. Preserve original catalog records, boundaries
        and previous Big rasters. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/eighth-publication/README.md).

  - [x] Verify July 20 Big 3 as the ninth historical map product. Its raster covers about
        66.02% of the route boundary and passes the coverage threshold for block Q. Both
        vegetation views render with the partial label. Preserve original catalog records,
        boundaries and previous Big rasters. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/ninth-publication/README.md).

  - [x] Verify 23 more historical publications, for 32 public products in total. Native Job
        identities, public catalog entries, object reads and both vegetation tiles pass.
        Preserve all 221 original catalog records, 44 boundaries and 25 previous Big objects.
        Keep separate product versions and unverified absolute accuracy. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261101/batch-publications/README.md).

  - [x] Verify June 17 Big 4 and August 4 Big 2 as the next two public products, for 34 in
        total. Big 4 covers its full route boundary. Big 2 covers about 81.10% and completes
        six declared fields. Keep its partial label. Native identities, public reads and both
        vegetation tiles pass. Preserve original records, boundaries and previous rasters. See
        the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261101/thirty-third-fourth-publications/README.md).

  - [x] Verify three more historical Big 4 products: September 25, August 4 and July 8. The
        verified total is now 37. September 25 and July 8 cover their full route boundaries.
        August 4 covers about 98.00% and completes eight declared fields. Keep its partial
        label. Native identities, public reads and both vegetation tiles pass. Preserve all
        original records, boundaries and previous rasters. Absolute positional accuracy remains
        unverified. See the
        [publication checkpoint](../tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261101/verified-35-37/README.md).

  - [/] Backfill the 31 clear initial products and verify new and previous map products remain
    available. Continue other clear dates while held cases remain under review. See the
    [pipeline record](../tmp/tasks/map/big-history-pipeline-2026-10-29/).

- [x] Connect survey-area recovery to durable COG publication and catalog registration. The
      scheduled worker publishes verified COGs with resumable copies and bounded retries. All
      four September 25 Big products pass native checks, anonymous catalog readback and real
      browser rendering as separate layers. Preserve all 217 prior datasets, 44 boundaries,
      private source objects and the historical approval. All 55 focused checks and the full
      gate pass. See the
      [handoff record](../tmp/tasks/map/recovery-catalog-handoff-2026-10-28/README.md).
  - [x] Activate the qualified worker image and admit the four immutable recovery plans. Verify
        all four area controls, NDVI and NDRE tile requests in the public map. Retain source
        lineage and unverified absolute accuracy. No ODM reconstruction was repeated.

- [x] Repair initial map fitting when the imagery catalog is empty. Reuse the existing boundary
      geometry owner for polygon extents. Preserve catalog bounds and one-time fitting. All 17
      focused checks, the production build and native browser controls pass. See the
      [repair record](../tmp/tasks/map/empty-catalog-boundary-fit-2026-10-28/).

- [x] Resolve existing frontend dependency advisories with bounded package updates. Keep
      independent runtime qualification and rollout checks. See the
      [repair record](../tmp/tasks/map/frontend-dependency-audit-2026-10-29/README.md).
  - [x] Qualify package updates that clear all critical and high advisories. The frontend audit
        falls from 22 advisories to three low advisories. The authentication service audit
        falls from six advisories to zero. Focused checks, the build, synthetic SMTP controls
        and 6,112 aggregate cases pass, with eight existing skips.
  - [x] Publish and qualify the frontend image. Verify its guarded rollout and anonymous
        browser, with 94 imagery layers, 44 boundaries and 41 sensors. Keep the auth image
        unchanged. See the
        [runtime receipt](../tmp/tasks/map/frontend-dependency-audit-2026-10-29/frontend-runtime-verification.json).
  - [x] Activate the qualified auth image after its bounded schema migration. Verify unchanged
        account, user and public key digests, the new identity index and broker readiness.
  - [x] Remove the unused shadcn CLI dependency and its vulnerable tooling chain. The audit has
        zero findings. Preserve the licensed stylesheet and unchanged compiled CSS. The full
        repository gate, native HTTP checks and public browser checks pass. See the
        [qualification record](../tmp/tasks/map/frontend-stylesheet-dependency-2026-10-30/verification.json).

- [x] Migrate the legacy Better Auth account schema and activate 1.7.14. All 12 native
      controls, both source reviews, both activation reviews and the full gate pass. The
      guarded image-only rollout preserves two account rows, two user rows and the public key.
      Read-only schema and public health checks pass. See the
      [activation record](../tmp/tasks/map/auth-1-7-14-migration-2026-10-29/README.md).

- [x] Close the historical WebDAV journal-read diagnostic as unreproduced. One unchanged
      bounded read returns all 66,774,595 bytes as valid JSON in 2.13 seconds. Keep the failed
      receipts and direct compressed PVC read. No transport repair is claimed. Reopen on a
      concrete repeat. See the
      [read record](../tmp/tasks/map/webdav-journal-2026-10-29/README.md).

## Same-day survey-area recovery

- [x] Qualify transient recovery in the generated local ODM uploader. Use bounded rclone copy
      retries and skip matching files. Retry only temporary verification failures. Retain
      diagnostics, failure status and the workspace until all required checks pass. All 69
      focused cases and eight pinned-runtime controls pass. Six real HTTP 503 failures recover
      without sending the verified raster again. Both reviews and the full gate pass. See the
      [retry record](../tmp/tasks/map/odm-upload-retries-2026-10-28/).
- [x] Package the retry operator CLI in the Dagster build context and image recipe. Include
      both existing Kubernetes transport adapters and run the real CLI during the image build.
      The exported-context CLI, 32 focused controls, both reviews and the full gate pass.
      Native replacement image qualification and activation pass below. See the
      [packaging record](../tmp/tasks/map/dagster-retry-cli-packaging-2026-10-28/).
- [x] Activate the qualified uploader in the Dagster runtime. The immutable replacement image
      passes the native build, canonical import and actual uploader/CLI controls. Guarded image
      updates pass for the webserver, daemon and run launcher. Both live Pods use the verified
      source and mounted launcher image. The repository loads and required daemons are healthy.
      Preserve existing Jobs, source inventories and historical approval. See the
      [activation record](../tmp/tasks/map/odm-upload-retries-2026-10-28/rollout/qualification.json).

- [x] Retain local ODM uploader logs and exit status for diagnostics. Stream both output
      channels to the per-Job evidence claim. Preserve actual transfer failure status,
      verification, and cleanup. Verify nine native controls and read back logs after Pod
      removal. Retain Big 4's completed uploader log and actual exit status below. See the
      [diagnostic record](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/upload-diagnostics/).

- [x] Preserve completed ODM orthomosaics before bulk workspace upload. Verify the raster and
      available review reports first. Retain full workspace verification and failed processor
      checkpoints. Prove recovery after a controlled bulk transfer failure. See the
      [recovery evidence](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/priority-artifacts/).

- [x] Audit all 2026 capture sets for same-day boundary matches. Account for 720 physical
      source prefixes and 426 report records. Retain 41 additional area candidates across 22
      dates using strictly >95% estimated union coverage of at least one field. Preserve source
      lineage, typed boundaries, and the four reviewed September 25 selections. Keep missing or
      ambiguous evidence held and pre-2026 recovery deferred. See the
      [all-set audit](../tmp/tasks/map/all-set-match-audit-2026-10-27/README.md).
- [ ] Resolve held matches before admitting additional sources. Reconcile absent report members
      and unreported sources. Review sparse GPS, MRK timing, duplicate exposure IDs, and scan
      pose. Correct three Big route values in field slots with guarded catalog updates. Qualify
      complete image families, scan selections, and attempt boundaries for each candidate.
      Retain the [audit evidence](../tmp/tasks/map/all-set-match-audit-2026-10-27/README.md).

- [/] Recover September 25 Big 1–4 as separate survey-area products.
  - [x] Plan separate same-day survey-area products from complete image families. Retain
        physical source folders and ordered capture evidence. Hold ambiguous and
        outside-boundary families for review. See the
        [partition record](../tmp/tasks/map/same-day-area-partitions-2026-10-27/README.md).
  - [x] Select contiguous same-day captures with complete Big coverage or >95% union coverage
        of a vineyard block. Preserve separate area products and original source families. See
        the [coverage record](../tmp/tasks/map/contiguous-coverage-2026-10-27/README.md).
  - [x] Admit the four reviewed whole-family partitions to native processing. Bind exact source
        allowlists to inventory, capture UUIDs, and whole-source native header evidence.
        Preserve physical source folders and full-byte checks. See the
        [four-run record](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/README.md).
  - [x] Complete and qualify one September 25 orthomosaic per Big. All four separate products
        pass native geometry and sampled alpha coverage. Full source and tiled-object reads
        match every native band and mask hash. Preserve Big 4's 87.29% source estimate
        separately from its measured 99.99899% route validity. All five source inventories, the
        historical approval and 44 boundaries remain unchanged. See the
        [final review](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/evidence/four-product-review/).
    - [x] Qualify the separate Big 1, Big 2, and Big 3 orthomosaics. Native geometry and
          sampled alpha coverage pass. Lossless tiled copies preserve every base pixel and
          mask.
    - [x] Review native-resolution samples around the Big 1–3 flight continuations. All nine
          windows contain valid pixels; band descriptions match the native source outputs. The
          user accepted the September 25 Big 2 output, including its observed canopy texture
          and blending artifacts, on October 29. Retain the original visual observations. See
          the [acceptance record](../tmp/tasks/map/big-2-acceptance-2026-10-29/README.md) and
          the
          [flight-join review](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/evidence/flight-join-review/README.md).
    - [x] Bind each Big 1–3 source and COG to its native proof through full conditional reads.
          Verify every band and mask hash, actual metadata, layout and overviews. Retain exact
          object versions and complete file hashes. See the
          [object bindings](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/evidence/current-object-bindings/verification.json).
    - [x] Complete one review packet with all four separate products, source-family provenance
          and measured coverage. Verify current native Jobs, objects and source preservation.
          See the
          [combined review](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/evidence/four-product-review/orthomosaics.png).
    - [x] Recover Big 4 in the separate reviewed retry. All 456 selected shots reconstruct in
          one component. Geometry, tiled conversion, full object binding and coverage pass. The
          uploader exits zero after verifying all 5,162 workspace files. Retain its completed
          log and the earlier observer error. Preserve the original failed Job and artifacts.
          See the
          [recovery record](../tmp/tasks/map/big-four-orthomosaics-2026-10-27/big-4-recovery/README.md).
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
  - [x] Update `WEBAPP.md` for the public standalone sensor-history panel. Verify the current
        frontend controls and a real history query. Document aliases, UTC windows, aggregation,
        gaps and partial results. Keep named map links and overlays planned.
  - [ ] Define the sensor data contract and shared controls. Readings and charts must be
        public, as selected on October 27. Keep query credentials and the alias key on the
        server.
    - [ ] Resolve map inventory IDs and reading identities through an approved public or
          authenticated contract. Preserve public API privacy limits.
    - [x] Query sensor history with bounded time windows, paging, caching, and suitable
          aggregation. Connect the anonymous reader and aggregation to public chart controls.
          Preserve source precision and partial-result flags. The real panel renders 1,370
          readings. See the
          [panel record](../tmp/tasks/map/sensor-history-panel-2026-10-28/README.md) and
          [reader record](../tmp/tasks/map/sensor-charts-2026-10-27/README.md).
      - [x] Aggregate each sensor into bounded time buckets with counts, ranges, means and
            explicit gaps. Preserve source timestamps, input data and partial-history status.
            The shared result and anonymous chart controls pass verification. See the
            [aggregation record](../tmp/tasks/map/sensor-history-aggregation-2026-10-28/README.md).
    - [ ] Share measurement, time window, aggregation, sensor selection, units, and color scale
          between charts and overlays.
  - [/] Add Apache ECharts for sensor history and comparison.
    - [x] Load only required chart modules when the panel opens. Handle updates, resizing, and
          cleanup in React. All 16 native controls pass with the actual chart renderer. The
          production build retains the existing JavaScript size limit. See the
          [panel record](../tmp/tasks/map/sensor-history-panel-2026-10-28/README.md).
    - [x] Open public history from Sensors. Compare up to eight aliases with verified units,
          stable colors, gaps and exact source timestamps. Keep partial history visible.
    - [x] Publish and activate the qualified frontend image. The native build and guarded
          image-only rollout pass for immutable image `77efdf99`. The live public panel renders
          1,370 readings without credentials. Existing imagery and deployment settings remain
          unchanged. See the
          [rollout record](../tmp/tasks/map/frontend-chart-rollout-2026-10-28/).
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

## Code maintenance

- [x] Split sorted-ODM regression tests by planning and registration concern. Preserve product,
      physical-source identity, cached reuse, and coverage assertions. Share only the common
      metadata fixture. See the
      [local record](../tmp/tasks/dev/simplify-docs-2026-10-21/README.md).

- [x] Give shared kubectl Batch adaptation a direct owner. Remove diagnostic imports from the
      retry command. Preserve JSON decoding, Kubernetes-style error status, command arguments,
      and both operator entrypoints. See the
      [local record](../tmp/tasks/dev/simplify-docs-2026-10-21/README.md).

- [x] Separate direct-ODM preflight, processor retry, and diagnostic owners. Share manifest and
      retry policy without forwarding exports. Preserve reachable legacy manifests, Job
      identities, audit order, and approval mutations. Validate direct callers and command
      entrypoints. See the [local record](../tmp/tasks/dev/simplify-docs-2026-10-21/README.md).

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
  - [x] Deploy and verify the record-only RTK policy on both registration paths. Accept
        verified older reports without rewriting their bytes. Keep source hashes, counts, and
        other gates.
    - [x] Implement both paths and verify native fixed, float, and unknown cases. The image
          build, import check, policy probe, and both code review axes pass.
    - [x] Prepare guarded patches and rollback. All eight server dry runs and both preparation
          reviews pass. See the
          [rollout record](../tmp/tasks/map/ODM_RTK_RECORD_ONLY_ROLLOUT_2026-10-16.md).
    - [x] Finish the full gate on frozen candidate sources. The main suite passes 5,303 tests
          with 38 skips. All 148 isolated Dagster tests pass. Native workspace checks also
          pass.
    - [x] Deploy approved `6afae641` and qualify both services and their mounted and loaded
          launchers. Both services are ready with zero restarts. Seven fresh daemon heartbeats
          have no errors. All sixty claims, 39 protected Jobs, twenty prior runs, and five
          schedule or sensor states pass preservation checks. Native policy and web health
          pass.
    - [ ] If the temporary workspace audit becomes maintained, use one owner for COPY selection
          and file classification. Test raw-image, startup-created, and mounted files. The
          current frozen rollout checks remain temporary reviewed helpers.
  - Our October 16 direction: prioritize results across sets and skip the July 3 repair. Keep
    the current parameters while comparing actual options and visual outcomes. Passing examples
    exist, but no majority pass rate under identical settings is established. See the
    [cross-set review](../tmp/tasks/map/ODM_CROSS_SET_REVIEW_2026-10-16.md).
  - [x] Compare saved settings and sampled raster quality across four completed June captures.
        All four pass fresh shot, GPS-error, and sampled coverage screens. Three Big 2 captures
        share all 89 saved options after excluding names and paths. Big 1 differs only in
        `skip_3dmodel`. All 36 Green windows contain valid pixels. Vineyard rows look
        continuous, but the Big 2 samples show tree-canopy distortion. This is not a majority
        visual pass rate.
    - [x] Verify the retained February RGB trial's camera-option differences against the actual
          successful July processor. Shared quality flags match. February explicitly uses
          perspective and fixed camera parameters. Keep these results in separate option
          groups. See the
          [configuration receipt](../tmp/tasks/map/odm-cross-set-2026-10-16/evidence/options.json).
    - [x] Read twelve saved option, report, and timing files with full hashes and fixed object
          identities. Refresh four version-addressed COG checks against current boundaries.
          Retain all native-window images and measurements in the
          [June comparison](../tmp/tasks/map/odm-cross-set-2026-10-16/evidence/june-option-comparison.json).
  - [/] Verify the current profile on the next independent eligible RGB and multispectral
    captures. Keep the parameters unchanged. Check full source eligibility, spatial overlap,
    and same-day companion scans. Use vineyard row detail and band alignment to assess useful
    output. The completed-reference comparison does not replace this admission test.
    - [x] Audit all 561 June 1 Big 1 RGB headers and all 2,204 June 17 Big 1 spectral headers.
          The corrected spectral selection has 551 complete four-band families. Retain all
          selected native images. Check same-day companions and keep the dates separate.
    - [x] Complete both native metadata preflights. Preserve the first failed spectral Job.
          Correct the eight plain-band filenames omitted by the initial local audit.
    - [x] Verify all five native reports and full source-byte manifests for both selections.
          Both private diagnostic Jobs have started after fresh source, claim, and Job checks.
          Reconstruction and raster quality remain open. See the
          [independent-capture record](../tmp/tasks/map/odm-independent-profile-2026-10-16/README.md).
    - [x] Verify both actual native startup profiles after the mandatory source-byte, cache,
          family, and orientation checks. Both use high feature and cloud quality, the GSD cap,
          and `skip-3dmodel`. Spectral uses camera radiometric calibration.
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
    - [x] Compare both actual admitted Job specifications with the reviewed native builders.
    - [x] Verify both native startup logs after full source-byte and cache checks.
    - [x] Observe processing and final gate decisions for both modalities. Spectral output
          fails its shot gate. RGB passes shot, extent, COG, and sampled boundary gates, then
          stops at the required source-position review. No held product is registered.
  - [/] Compare output gaps, row geometry, and spectral band alignment with source images and
    retained products. Do not infer improvement from the gate results alone.
    - [x] Count native alpha pixels against the full June 22 boundary and compare three local
          spectral windows with the retained same-date product. Keep the failed shot gate.
    - [x] Scan all native RGB alpha pixels against the full B-North boundary. Coverage is
          99.9916%. Preserve the northeast texture defect and source-position hold.
    - [ ] Resolve northern NIR support and row variation. Complete RGB and full-scene checks.
  - [x] Review RTK float and correction-age evidence in four retained June products and define
        how RTK status affects visual publication and absolute accuracy claims. See
        [ODM_RTK_GCP_AUDIT.md](../tmp/tasks/map/ODM_RTK_GCP_AUDIT.md).
  - [x] Review RTK solution and correction-age evidence for the next admitted RGB and
        multispectral products. RGB has 338 fixed and 16 float solutions, with 213 correction
        ages above ten seconds. The June 22 spectral sources are fixed. Record both without an
        RTK-only hold under the current policy.
  - [ ] Obtain surveyed checkpoints, measure horizontal and vertical residuals, and approve an
        accuracy threshold before making any absolute accuracy claim.
  - [/] Mark new sorted-ODM STAC products' absolute accuracy as unverified in public metadata.
    - [x] Deploy the contract and verify the live builder for RGB and multispectral products.
    - [x] Repair the manually registered February 8 Cc RGB and spectral items. Their live
          records and STAC items now state `unverified`; see
          [ODM_RTK_GCP_AUDIT.md](../tmp/tasks/map/ODM_RTK_GCP_AUDIT.md).
    - [x] Deploy the registration guard for manually authored reports and verify it in the
          running Dagster image.
    - [ ] Verify the field on the first automatically published sorted-ODM STAC item for each
          modality.
  - [/] Add source RTK solution and correction-age summaries to future product metadata and
    verify them on both modalities. See `ODM_QUALITY.md`,
    [ODM_SHOT_COMPLETENESS_GATE.md](../tmp/tasks/map/ODM_SHOT_COMPLETENESS_GATE.md),
    [ODM_COG_COVERAGE_GATE.md](../tmp/tasks/map/ODM_COG_COVERAGE_GATE.md),
    [ODM_BAND_ALIGNMENT_REVIEW.md](../tmp/tasks/map/ODM_BAND_ALIGNMENT_REVIEW.md), and
    [ODM_RTK_GCP_AUDIT.md](../tmp/tasks/map/ODM_RTK_GCP_AUDIT.md).
    - [x] Bind a selected-source XMP summary to the direct-ODM preflight manifest and register
          it only after its uploaded digest and counts pass.
    - [x] Deploy the summary and review gate; verify the running Dagster code and synthetic RGB
          and multispectral summaries in the live daemon.
    - [ ] Verify the summary on the next admitted RGB and multispectral public STAC products.
    - [x] Review the exact source RTK evidence for the manually published February 8 Cc RGB and
          spectral products. Add both source summaries and visual-use reviews to live STAC;
          keep absolute accuracy unverified. See
          [ODM_RTK_GCP_AUDIT.md](../tmp/tasks/map/ODM_RTK_GCP_AUDIT.md).
    - [x] Check the standalone sorted-ODM registration path: it still calls generic catalog
          registration from its plan and does not bind the source summary.
    - [x] Close the standalone registration bypass. Require a verified uploaded source summary
          and source-matched visual review for flagged products before derived STAC
          registration.
    - [x] Deploy the standalone gate and verify live RGB summary binding and multispectral
          review hold in the Dagster daemon.

- [x] Support explicit retry when ODM metadata fails before a processor exists.
  - The operator CLI now requires a matching versioned preflight, preserves the failed Job, and
    records metadata-stage retry history. Later processor retries keep the verified cache. Both
    reviews, 99 focused tests, the full gate, and the packaged native probe pass. See the
    [retry record](../tmp/tasks/map/ODM_METADATA_STAGE_RETRY_2026-10-14.md).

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

- [x] Define the optional ODM execution Job UID contract across retries.
  - The shared owner archives prior UID observations and records actual creation-response UIDs.
    It handles same-name recreation, unknown conflict responses, and unchanged verified caches.
    Metadata recovery uses the same identity owner. All 80 focused checks, the full gate,
    native image, and runtime probes pass. Both independent reviews pass. See the
    [UID record](../tmp/tasks/map/ODM_JOB_UID_CONTRACT_2026-10-15.md).

- [x] Qualify the local Python Kubernetes client's API certificate validation. The current API
      chain passes strict OpenSSL verification and has both required key identifiers. Both
      local Python SDKs and both Dagster services read the two Big 1 metadata Jobs with
      standard strict verification and matched their UIDs. See the
      [live certificate and SDK checks](../tmp/tasks/map/local-kubernetes-tls-20261129-KfWjA6OO/README.md).

- [/] Retire the old Kubernetes TLS compatibility hook from Dagster. The webserver and daemon
  passed authenticated SDK reads with isolated Python and strict defaults. Both build paths now
  omit the hook. The full repository gate and protected-main CI input checks passed. Restore
  GitLab write access, publish the scoped image, and qualify both services and a scheduled run
  on the immutable digest. Check the other service-account clients before changing their
  settings. See the
  [source and release checks](../tmp/tasks/map/dagster-strict-tls-20261129-Vmr7xmQ7/README.md).

- [x] Bind cached ODM report inputs to canonical catalog source IDs before registration.
  - The registration owner resolves physical URI and asset class before writes. It reuses
    canonical source IDs through `source_inputs` and preserves source annotations and related
    records. Ambiguous matches fail before any source write. The 42 focused checks, full gate,
    rebuilt native image, and retained-input probe pass. Both independent reviews pass. See the
    [record](../tmp/tasks/map/ODM_CANONICAL_SOURCE_BINDING_2026-10-15.md).

- [x] Deploy and qualify the ODM identity fixes in shared Dagster services.
  - Approved image `c97901dd` now runs in both services and both mounted and loaded launchers.
    Both services are ready with zero restarts. All 553 source hashes, six native probes,
    application queries, and seven required daemon heartbeats pass. All 60 claims, 16 protected
    Jobs, both 20-run snapshots, and five schedule/sensor identities and statuses remain.
    Source inventories, catalog records, and both quality-hold manifests remain exact. See the
    [rollout record](../tmp/tasks/map/ODM_IDENTITY_ROLLOUT_2026-10-15.md).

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
  - [x] Fix the comparison crops and check the unchanged native/COG failure control.
  - [x] Project the retained mesh and locate the source region. The bounded source search has
        32 homography inliers against the unchanged minimum of 20. This local fit does not
        approve position, every pixel, or visual release.
  - [x] Isolate mesh geometry from texture-view selection in a bounded native comparison.
        Preserve the original output and use the fixed comparison before full-scene
        qualification.
    - The repeatable native UV check detects all three fixed smear crops in 0.2 seconds. A
      single unchanged triangle has 23:1 texture anisotropy. A reviewed native diagnostic holds
      the full mesh and seven local cameras fixed while comparing nadir mode with strict
      area-based visibility. Original outputs and quality holds remain. See the
      [isolation record](../tmp/tasks/map/rgb-texture-isolation-2026-10-15/README.md).
  - [x] Resolve strict source-view admission for the retained face. Changing only native
        geometric visibility admits the three blocked front-facing views. Disabling that check
        cannot qualify repair. All eight input identities match the prior native run.
  - [x] Test a bounded geometry repair with unchanged source bytes. The retained dense-cloud
        crop has 496,320 unchanged records. Both native budget and heightfield trials retain
        the fixed failure controls. No candidate passes visual repair.
    - Native local budget and stage comparisons find folded surfaces before cleanup. The denser
      mesh reduces local DSM error but retains reversed winding elsewhere. A regular XY
      heightfield with strict visibility still fails with all eleven possible local views. It
      leaves 152,629 pixels without admitted source labels, and all three fixed smear crops
      remain above threshold.
  - [x] Separate image masks and color filtering from geometric rejection at the 152,629
        unsupported pixels. Native comparisons isolate 118,395 occlusion rejections and 34,234
        angle or frustum rejections. Exact pixel masks match the independent screen. Color
        filtering changes neither native costs nor labels. See the
        [support record](../tmp/tasks/map/rgb-photographic-support-2026-10-16/README.md).
  - [x] Test a depth-supported point subset against the retained native grid and 80 frozen
        photographic controls. Bind all 353 retained depth headers and twenty context cameras.
        The candidate keeps 372,060 unchanged point records and passes those controls. It still
        fails repair with 98,410 unsupported labels, new gaps, and two mapping failures. Its
        selected-source depth check also leaves support unresolved. See the
        [surface test](../tmp/tasks/map/rgb-depth-surface-test-2026-10-16/README.md).
  - [ ] SKIP Resolve the remaining surface-model and source-admission failures before a
        full-scene trial. Test a 3D surface from the retained normal-bearing points. First
        verify visible upper-face labels and UV mapping against the retained grid and original
        failure. Hidden faces cannot count as visible smear. Exposed lower faces cannot conceal
        an unsupported upper surface. Keep photographic controls and establish correspondence
        over changed areas. These tests do not prove that new captures are necessary or that
        existing captures suffice. Missing or untextured areas cannot pass repair. Keep the
        source-position and publication holds.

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

- [x] Verify the next admitted nadir ODM processor against the delay controls. The June 1 Big 1
      survey passes its native nadir review for all 2,240 spectral images. The actual processor
      runs the geometry guard before meshing and uses the 3D-model skip option. Published
      receipts retain the passing guard and both stage benchmarks. The process container
      finishes in 122 minutes 6 seconds. We make no speed claim. Any later speed claim needs a
      matched comparison. See the
      [native qualification](../tmp/tasks/map/nadir-delay-controls-2026-10-31/README.md) and
      [dated reference](../tmp/tasks/map/ODM_DELAY_REVIEW.md).

- [x] Set an explicit GDAL Python exception policy in the native ODM entrypoint. The bootstrap,
      50 focused tests, both reviews and the complete local gate pass. The approved native
      helper control clears the warning with identical pixels and unchanged missing-input
      behavior. Successful owned cleanup is verified. Production workloads stay unchanged. See
      the [qualified result](../tmp/tasks/map/odm-gdal-policy-2026-11-04/README.md).

- [ ] Resolve the July 24 F multispectral quality hold before another full reconstruction.
  - [x] Review native source tracks and overlap at the central 0087–0094 seam, including the
        omitted 0118, 0149, and 0156 shots. The omitted shots overlap eastern neighbors but do
        not provide a raw-track bridge for 0087–0094. See
        [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md).
  - [x] Plan a new F overlap capture across the central seam and western defect. The proposed
        area and overlap targets are in
        [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md); the route still needs
        field safety and terrain review.
  - [ ] Obtain the original new F capture, with complete five-image families and RTK evidence.
        Check native overlap and reconstruction support before another full ODM trial.
  - [x] Reconcile the western terrain defect against independent ground-height evidence. The
        USGS 3DEP comparison confirms a large localized depression in the 191-shot mesh; the
        188-shot mesh lacks it. See
        [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md).
  - [ ] Select and verify a trial that closes the central seam, 250 empty rows, west-edge gaps,
        and terrain defect before replacing the held catalog product. Keep the two existing
        trials isolated. See [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md).

- [/] Finish sorting acceptance and its pending production work.
  - [x] Screen the 50 completed entries against live COG URLs, STAC items, and sampled valid
        pixels. See
        [SEPTEMBER_ACCEPTANCE_LIVE_SCREEN.md](../tmp/tasks/map/SEPTEMBER_ACCEPTANCE_LIVE_SCREEN.md)
        and
        [MARCH3_GN_NATIVE_COVERAGE_HOLD.md](../tmp/tasks/map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md).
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
    - [x] Check native sentinel, zero, and valid windows; preserve four float32 bands and prove
          an internal mask on a native transition window. Extend the coverage gate to read it.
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
