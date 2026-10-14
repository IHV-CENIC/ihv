# Map Application TODO

<!-- working-on: Validate the quality-focused ODM policy on new RGB and multispectral work. -->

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

- [x] Repair ThingsBoard direct dashboard routes before claiming anonymous dashboard access.
  - The October 13 gateway repair supplies a missing UI `Accept` header. October 14 checks pass
    all 30 HTTP/HTTPS route controls and render populated charts on all three anonymous
    dashboards. See [dashboard access](../ACCESS.md#thingsboard-public-dashboards), the
    [repair record](../tmp/tasks/k8s/stack-repair-2026-10-13/README.md), and the
    [verification](../tmp/tasks/map/thingsboard-routes-2026-10-14.json).

- [x] Add prominent service access links to service docs and the main project README.
  - Verify 37 new or corrected local links and all 23 owned docs. Markdown, formatting, prose,
    and `make lint` passed. Live checks separate working pages, protected endpoints, the absent
    Coder application, and broken ThingsBoard dashboard routes.

- [x] Add prominent map webapp links to MAP.md, WEBAPP.md, map/README.md, and the main project
      README.
  - Map and field-workspace routes returned HTTP 200. Link, Markdown, formatting, and prose
    checks passed. The aggregate `make lint` stopped at pre-existing root `TODO.md` formatting.

- [x] Recheck root TODO.md formatting after its storage-recovery edits. The later aggregate
      check passed repository formatting. This documentation task did not edit the root TODO.

- [ ] SKIP Recover the two missing March 25 M3M D videos before moving their source folders.
  - [ ] Obtain an owner-side Nextcloud deleted-files check or another original backup for
        `DJI_202603251241_001` and `DJI_202603251254_002`. The current account cannot read the
        shared-folder owner's trash.
  - [ ] Verify complete video bytes and reconcile the second set's four-part upload before
        clearing either integrity hold. Preserve the existing chunks and folders meanwhile. See
        [MARCH25_VIDEO_RECOVERY_AUDIT.md](../tmp/tasks/map/MARCH25_VIDEO_RECOVERY_AUDIT.md).

- [/] Validate the quality-focused ODM policy on new RGB and multispectral work.
  - October 14 admission check: no current ODM processor Jobs exist. The latest scheduled run
    has no approval manifest and cannot admit work. Eight of nine checked policy modules match
    the daemon. The registration module still lacks the saved-plan path fix tracked below. Keep
    new-job, public-metadata, source-position, raster, and checkpoint checks open. See
    [admission evidence](../tmp/tasks/map/odm-policy-admission-2026-10-14.json).
  - [ ] Verify an admitted job uses the deployed dense, calibration, GSD, memory, time, shot,
        GPS-error, and boundary-pixel gates. Check both modalities before closing this task.
  - [ ] Compare output gaps, row geometry, and spectral band alignment with source images and
        retained products. Do not infer improvement from the gate results alone.
  - [x] Review RTK float and correction-age evidence in four retained June products and define
        how RTK status affects visual publication and absolute accuracy claims. See
        [ODM_RTK_GCP_AUDIT.md](../tmp/tasks/map/ODM_RTK_GCP_AUDIT.md).
  - [ ] Review RTK solution and correction-age evidence for the next admitted RGB and
        multispectral products.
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

- [ ] Deploy the saved-plan path fix to the main Dagster runtime before new ODM admission.
  - October 14 readback finds the old string-path call in the live daemon. A direct probe fails
    with `'str' object has no attribute 'parent'` before writing a file. The repository fix
    passes all three focused registration tests. Build and verify a packaged image, compare the
    live specification, and update the daemon, webserver, and run launcher together. Preserve
    active runs and approval records. Verify the saved-string-path case in the image and
    confirm all three image references. See
    [admission evidence](../tmp/tasks/map/odm-policy-admission-2026-10-14.json).

- [ ] Verify the next admitted nadir ODM processor against the delay controls. Check that the
      pre-mesh extent guard and `--skip-3dmodel` reach the processor, record stage times, and
      compare a like-for-like result before claiming a speed gain. See
      [ODM_DELAY_REVIEW.md](../tmp/tasks/map/ODM_DELAY_REVIEW.md).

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

<!-- working-on: Finish sorting acceptance and its pending production work. -->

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
    - [x] Measure March 3 `DJI_202603031519_004` against G and N. Valid alpha covers 15.99% of
          G and 99.43% of N. Hold the combined public raster with no data asset.
    - [x] Review N optical quality, spectral alignment, and source RTK evidence. Publish a
          native-pixel-verified N-only product with absolute accuracy unverified. The separate
          G+N item remains held. See
          [MARCH3_GN_NATIVE_COVERAGE_HOLD.md](../tmp/tasks/map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md).
    - [x] Find other March 3 source coverage for G. The existing three-source repair mosaic has
          100% native valid G alpha; both standalone G products have partial coverage and are
          held. See
          [MARCH3_GN_NATIVE_COVERAGE_HOLD.md](../tmp/tasks/map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md).
    - [x] Review sampled row geometry and spectral alignment across the three-source March 3
          G+N repair mosaic against native RGB photos and the standalone COGs. Public metadata
          marks absolute accuracy unverified and records a relative position conflict. See
          [MARCH3_GN_NATIVE_COVERAGE_HOLD.md](../tmp/tasks/map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md).
    - [x] Compare the brighter eastern G patch with both standalone G COGs. The same local NDVI
          drop appears in all three products, so it is not unique to the repair mosaic. The
          shared cause remains unproven. See
          [MARCH3_GN_NATIVE_COVERAGE_HOLD.md](../tmp/tasks/map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md).
    - [x] Set visual-only scope for the March 3 repair mosaic's 0.25–0.51 m difference from the
          `1411_002` G COG and 0.15–0.24 m difference from the N-only COG. Choose primary
          public G and N views and retire redundant partial views after checking source and COG
          retention. The three-source repair is the visual G view; the N-only clip is the
          primary N view. Both partial G catalog views are retired, with physical sources and
          COGs retained. See
          [MARCH3_GN_NATIVE_COVERAGE_HOLD.md](../tmp/tasks/map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md).
    - [ ] Check the March 3 repair and N-only positions against independent control. Revisit
          their visual scopes and the two retired standalone G COG objects after the position
          audit. Do not claim precise ground position from the current raster comparisons.
    - [x] Screen May 25 Big 3's three D and three F videos. All six SRTs have continuous frame
          sequences and nadir pitch. D-camera samples contain crop and non-crop views; one
          36-frame RGB window has strong local overlap and SRT links. See
          [MAY25_BIG3_FRAME_EXPORT_AUDIT.md](../tmp/tasks/map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md).
    - [x] Test a second May 25 Big 3 D-camera pass with SRT links and a bounded sparse trial.
          All 72 sampled frames register in one model. After correcting the selected-frame
          times, the first-pass fit predicts the second SRT path with 1.64 m horizontal RMS
          error. See
          [MAY25_BIG3_FRAME_EXPORT_AUDIT.md](../tmp/tasks/map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md).
    - [x] Check focal and radial sensitivity on the May 25 two-pass model. Refinement moves the
          focal length from 640 to 567 px and leaves 1.25 m corrected held-out pass error. The
          lens remains independently uncalibrated. See
          [MAY25_BIG3_FRAME_EXPORT_AUDIT.md](../tmp/tasks/map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md).
    - [x] Recover exact selected source PTS for the May 25 video frames and correct their SRT
          links. Test two more return-lane pairs from separated route locations; both 24-frame
          models register and have less than 0.8 m held-out SRT path error. See
          [MAY25_BIG3_FRAME_EXPORT_AUDIT.md](../tmp/tasks/map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md).
    - [x] Check same-day D-camera still and video metadata for May 25. Two Big 2 JPGs and all
          Big 3 D SRT rows support a conditional 640 px focal estimate at trial width, but the
          Big 3 video crop and distortion remain unverified. See
          [MAY25_BIG3_FRAME_EXPORT_AUDIT.md](../tmp/tasks/map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md).
    - [x] Screen May 25 Big 3's third D video and a return-lane pair across the second and
          third D files. A 39-frame visual sample mixes crop and non-crop views. All 24
          file-boundary trial frames register, with 9,610 shared sparse points. See
          [MAY25_BIG3_FRAME_EXPORT_AUDIT.md](../tmp/tasks/map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md).
    - [ ] Verify May 25 Big 3 D-video intrinsics independently and screen full-route geometry.
          Select sharp crop-only frames before a raster trial; the file-boundary model is
          local.
    - [ ] If the camera and full-route checks pass, run an isolated multi-pass RGB raster
          trial. Check native valid pixels, row geometry, and optical crop coverage before any
          public raster. Keep F TIFFs out of the native multispectral path.
    - [x] Correct selected source PTS and SRT path fits for May 29 Cb's two 72-frame, 6 fps
          sparse trials. All rerun frames decode to the original pixels. See
          [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
    - [x] Correct May 29 Cb's 108-frame revisit and 765-frame full-interval SRT links with
          selected source PTS. Rebuild both match graphs under corrected pose filters. The
          local revisit fits, but the full route still fails path gates. See
          [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
    - [x] Repeat May 29 Cb's full optical revisit-candidate search with selected-frame SRT
          poses. Eight new pairs have at least 75 COLMAP matches but fail the prior under-4 m
          pose filter. See
          [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
    - [x] Check the eight new May 29 Cb pairs for distinct landmarks and test the four with a
          shared building roof in a separate full-path graph. Turn jumps improve, but the 6.43
          m SRT RMS still fails the 5 m limit. See
          [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
    - [x] Check May 29 Cb's 444–756 and 447–759 SW2–SW3 pairs with timed poses and roof
          matches. Try each edge alone. Both make the full path worse. See
          [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
    - [x] Test each May 29 Cb SW2–SW3 edge with only its verified roof matches. Both graph
          trials still fail the path checks. See
          [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
    - [ ] Fix May 29 Cb's SW3 path. Check the video camera settings and independent ground
          control, then estimate the roof-pair geometry again and test the full path. Keep the
          Cb raster held.
    - [x] Correct selected source PTS for July 13 B North's video trials. Recompute sparse path
          and return-screen geometry; both held dense inputs still use old EXIF poses. See
          [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md).
  - [x] Review retention of the retired August 11 standalone COG after confirming no live
        references. Its sole S3 version was removed; the source, ODM output TIFF, and combined
        public COG remain. See
        [AUG11_DUPLICATE_PRODUCT_REVIEW.md](../tmp/tasks/map/AUG11_DUPLICATE_PRODUCT_REVIEW.md).
  - [x] Exclude July 13 `DJI_202607131232_005` from orthomosaic processing. Its paired video is
        oblique at about −45° pitch. Keep the mixed B North/B South source registered as
        context and retain held trial evidence; the historical processing hold is not raster
        approval. See
        [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md).
    - [x] Select bounded down-camera RGB frames, link SRT poses, and test adjacent overlap and
          sparse geometry. Two 3 fps windows support a small processor trial; 1 fps fails on
          some passes.
    - [x] Build 36 geotagged RGB trial inputs from the reviewed frames and SRT poses. Run an
          isolated dense processor and measure native valid pixels against B North.
    - [x] Test the same 36 frames at native resolution and compare with the July 24 B North
          reference. The raster still has edge tearing and lower texture warp; cross-date
          matching is inconclusive. Keep both trials unpublished.
    - [x] Measure the 36-frame flight line and screen two adjacent return intervals for
          cross-pass matches. The trial has no cross-track baseline; neither tested return
          interval supplies a reliable shared-point link. See
          [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md).
    - [x] Regenerate the held July 13 36-frame inputs with selected-frame SRT poses and rerun
          an isolated dense trial. The matched-settings raster has 2,911,963 valid B North
          pixels but still has torn margins and lower-row warp. Keep all trial COGs
          unpublished. See
          [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md).
    - [x] Retire the partial COG path. Corrected poses did not clear edge tearing or lower-row
          warp, and the oblique capture is ineligible regardless of any later quality mask.
  - [/] Diagnose the held July 27 Big 1–4 mosaic's cross-source pose jumps. The isolated
    `1308_003` trial reconstructed all 71 Green shots, but the full combined product remains
    held. Verify a complete replacement before restoring its public raster asset. See
    [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
    - [x] Review the full `1308_003` OpenSfM trial against source GPS and the held camera path.
          Job `map-odm-july27-1308-full-opensfm-20260927` completed with all 517 Green shots in
          one component and no large adjacent pose jumps. Keep its output separate from the
          public catalog.
    - [x] Stage an isolated `1233_002` plus `1308_003` OpenSfM trial and compare within-source
          paths and the cross-source seam.
      - [x] Verify both current source inventories and launch the isolated `r3` Job on a node
            with checked local disk. Preserve the reviewed preflight and keep public assets
            held.
      - [x] Verify terminal upload and compare reconstructed cameras with source GPS and the
            held join. All 1,245 reconstructed Green shots share one component; neither source
            repeats the held large pose jump. The full S3 check found zero differences.
    - [x] Inspect the `1158_001` disconnected early match group and seven missing `1233_002`
          shots. The split follows two 838–867 m travel gaps; six omissions occur in both
          trials. Keep the causal question open.
    - [x] Test all three current sources in one isolated OpenSfM run. The 220 connected
          `1158_001` families join the stable two-source path without the held pose jumps. This
          bounds the current OpenSfM result; a full replacement still needs raster review.
      - [x] Verify all three current source inventories, select 7,360 native images, and start
            the isolated OpenSfM Job on a node with checked local disk.
      - [x] Verify the processor's three-source reconstruction and compare its camera paths
            with both retained trials. The final model has one component and no held pose jump;
            keep the raster quality hold. See
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
      - [x] Verify terminal upload and its one-way downloaded-content check. The Job succeeded;
            16,206 S3 files match with zero differences. See
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
    - [x] Reconcile 119 suffix copies in `1158_001`; the connected-source trial excludes them.
      - [x] Match full hashes against S3 base objects and both Mac Studio mirrors; check live
            catalog references and retain the audit evidence.
      - [x] Restore canonical names on both Studio mirrors after per-file audit. Remove 119
            live S3 suffix keys. Verify hashes, inventories, catalog, and S3 versions; see
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
    - [/] Reconstruct a full Big 1–4 replacement and check its raster at stable landmarks and
      across all four route boundaries. Verify row shape, band alignment, and native valid
      pixels before removing the public quality hold.
      - [x] Recheck all 7,360 selected source names and sizes, the ConfigMap, local disk, and
            empty isolated prefixes. Launch the full ODM Job without catalog publication; see
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
      - [x] Verify all three selected-source transfers. Their downloaded-content checks found
            zero differences across 7,360 files, and the full processor started. See
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
      - [x] Verify full processor exit and terminal S3 upload content check. All containers
            exited zero; 17,833 uploaded files passed the downloaded-content check. Keep the
            public quality hold. See
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
      - [x] Screen the isolated raster's native valid pixels and sampled row shape, bands, and
            stable landmarks. Reject this candidate: Big 1 has zero valid native pixels,
            although Big 2–4 are nearly full and the two sampled joins improve. See
            [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
      - [ ] Restore Big 1 coverage in a separate candidate using the early 465-shot `1158_001`
            group without reopening the held camera jump. Keep the public hold.
        - [x] Check the early group's MRK centers and saved five-image families. The omitted
              group has 452 of 465 centers inside Big 1 and 2,325 source images; see
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
        - [x] Test the early group in an isolated ODM trial. Measure Big 1 pixels and its join
              to the Big 2–4 raster. Reject the splice: Big 1 has full native coverage, but the
              two trials have no shared valid pixels; see
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
          - [x] Check all 2,325 live S3 objects, node disk, and output paths. Start the Job and
                verify its 2,325 downloaded files; see
                [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
          - [x] Check ODM exit and upload: 5,722 files match with zero differences. Count
                native Big 1 pixels: all 121,702,348 are valid. A full overlap scan finds zero
                shared valid pixels with the held Big 2–4 raster, so join checks cannot pass.
      - [x] Resolve the Big 1–2 gap with a private disjoint mosaic. Keep the held camera jump
            out of any new reconstruction and leave the interstitial area transparent.
        - [x] Screen existing July 27 source images and reconstruction links. Four same-day
              captures provide no verified bridge: the held graph has 569 proposed
              early-to-connected pairs but zero shared-track edges, and three closest native
              pair samples have no reliable shared-ground matches. See
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
        - [x] Check both rasters against August 11. Four road and building windows differ by at
              most 0.32 m in relative position. The Big 1 and Big 2 polygons are about 172 m
              apart. Test one private product with two valid regions; see
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
        - [x] Make a private July 27 mosaic from the two exact trial rasters. Keep four
              spectral bands, alpha, and no data between Big 1 and Big 2. The upload and native
              boundary checks passed. The sampled row, band, and landmark results are recorded
              in
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
      - [ ] Qualify the private July 27 disjoint mosaic before any public replacement.
        - [x] Count native valid pixels in Big 1–4. Coverage is 100%, 99.9994%, 100%, and
              99.9982%, respectively. Inspect four row windows and compare four road and
              building landmarks with August 11; see
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
        - [x] Screen spectral alignment and relative position on 105 route grid points beyond
              the four sampled windows. Green has support at all points, RedEdge at 101, and
              NIR at 83. July 27 to August 11 position has support at 101 points; see
              [JULY27_COMBINED_GEOMETRY_REVIEW.md](../tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md).
              These screens do not clear the public hold.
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
  - [x] Verify the first scheduled checksum audit writes `checksum-audit-state.json` and the
        watchdog reports its own result without changing the nightly-upload alert. See
        [CHECKSUM_AUDIT_20260927.md](../tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md).
  - [x] Review that audit's terminal state and both raw and sorted mismatch reports. The six
        sorted differences are the July 3 local F files whose exact bytes now live in S3 I. See
        [CHECKSUM_AUDIT_20260927.md](../tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md).
    - [x] Review the completed raw report: 488,806 matching files and zero differences. See
          [CHECKSUM_AUDIT_20260927.md](../tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md).
    - [x] Review the final failed state and sorted report: 242,886 matching files and six
          local-only F paths. The reviewed S3 split predates the audit.
  - [x] Align the six July 3 Studio photo and MRK files from F to I under its media-tree lock.
        Full hashes match S3 I, six duplicate live S3 F keys are cleared, and 15 video and
        mission-log files remain in F. See
        [CHECKSUM_AUDIT_20260927.md](../tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md).
  - [x] Confirm the next scheduled checksum audit no longer reports the July 3 F/I path
        mismatch. October 9 Studio reads verify the successful October 4 scheduled audit. Its
        reports have 506,094 raw matches and 242,892 sorted matches. Both full reports contain
        only match markers. All six I files and 15 retained F files match. See
        [CHECKSUM_AUDIT_20260927.md](../tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md).
  - [ ] Recompute the current sorted-set count and the 90% target after the holds and moves are
        resolved. Do not count an approved move as a completed move. See `SORTING.md`,
        [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md),
        and the orthomosaic task below.

- [ ] Finish one-product, same-day mosaic views across their assigned boundaries.
  - [ ] Review August 4 Big 4's 2,472,297 missing pixels inside the source grid. Hold its clip
        until source quality and valid coverage pass; Big 1–3 are already public.
    - [x] Locate the southern edge gap and compare it with retained RGB shot centers and a
          nearby native frame. See
          [COMBINED_MISSION_RASTER_AUDIT.md](../tmp/tasks/map/COMBINED_MISSION_RASTER_AUDIT.md).
    - [x] Check the live August 4 source selection. The three sorted sets have 691, 648, and
          615 RGB frames; all 1,954 appear in the retained ODM image list. No other August 4
          published raster or sorted set was found. See
          [COMBINED_MISSION_RASTER_AUDIT.md](../tmp/tasks/map/COMBINED_MISSION_RASTER_AUDIT.md).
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

- [x] Retire the May 29 Cb video as an orthomosaic candidate. Its tested windows are oblique
      and the full D video has mixed camera pitch. Keep its contextual Cb video link, do not
      claim H4 coverage from it, and retain the failed sparse trials as diagnostic evidence.
      The unresolved match identity and camera-calibration questions are not raster admission
      tasks. See [MAY29_CB_VIDEO_FOLLOWUP.md](../tmp/tasks/map/MAY29_CB_VIDEO_FOLLOWUP.md).
- [x] Make scheduled intake regenerate the same-day area assessment before future move batches.
      Retain individual and union coverage with overlap counted once. The September 18 deferred
      move queue was applied; do not replay it. See
      [DEFERRED_M3M_MOVE_RECONCILIATION.md](../tmp/tasks/map/DEFERRED_M3M_MOVE_RECONCILIATION.md),
      [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](../tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md),
      [RETURN_FLIGHT_COVERAGE.md](../tmp/tasks/map/RETURN_FLIGHT_COVERAGE.md), and
      [MISSION_CONTINUATION_REVIEW.md](../tmp/tasks/map/MISSION_CONTINUATION_REVIEW.md).
  - [x] Add the reviewed individual and same-day group area report to the scheduled intake job.
  - [x] Deploy the Dagster change and verify a live full run, its persisted area report, and
        overlap-counted union before using it in a future move review.

- [ ] Reconcile the December 16 H4 full-resolution COG and recovery record.
  - [/] Define and verify valid-pixel semantics for the existing four-band float32 orthophoto.
    Produce a native-grid COG with a valid mask without repeating the full ODM render.
    - [x] Check native sentinel, zero, and valid windows; preserve four float32 bands and prove
          an internal mask on a native transition window. Extend the coverage gate to read it.
    - [/] Scan the complete native grid for unexpected values, create the full masked COG, and
      verify base pixels, mask, overviews, and boundary coverage before replacement.
      - [x] Launch the isolated `map-h4-cog-native-mask-20260927` Job with checked source
            identity, script, disk, and empty trial prefixes.
      - [x] Review its terminal full-grid report and the 4,935 out-of-range pixels in one
            native block. Mask the exact reviewed patch and reject any other range anomaly.
      - [/] Rerun the corrected mask and verify the four-band COG, internal mask, overviews, S3
        readback, and native H4 valid pixels.
        - [x] Launch the reviewed-range Job with pinned source, exact code, checked node disk,
              and empty trial prefixes.
        - [x] Review the failed Job. Its mask scan reached the expected counts, but the 32 GiB
              process container was OOM-killed during COG creation. No output was uploaded. See
              [DEC16_H4_COG_RECONCILIATION.md](../tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md).
        - [x] Isolate COG cache use on masked native-source fixtures, then launch the private
              `map-h4-cog-bounded-cache-20260928` Job with a 64 GiB process limit, 128 MiB COG
              cache, pinned source, checked node disk, and persistent memory samples.
        - [x] Review the bounded-cache Job's terminal state and recover its memory samples. The
              retained result is `DeadlineExceeded`, with no published output. October 9 fresh
              Pacific scratch access recovers the complete 470,120-byte log with verified
              SHA-256. Its 7,580 samples reach a 68,717,400,064-byte peak, close to the 64 GiB
              limit. These samples do not establish the cause of memory growth. See
              [DEC16_H4_COG_RECONCILIATION.md](../tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md).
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
  - [x] Review the nine failed entries against the terminal approval and retained Jobs. The
        saved batch has 50 complete entries and three separate exclusions. See
        [ORIENTATION_SOURCE_AUDIT.md](../tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md).
  - [ ] Resolve the four orientation-held entries without retrying their combined failed Jobs:
        February 8 Cb, Cb+Cc, and P, plus August 7 P+Q. Keep separately reviewed Cc products
        under their physical source and actual capture scope.
  - [ ] Diagnose and retry the three nadir-screened failures: July 24 Ca–Cc, August 7 B North,
        and May 25 Big 1. Their all-image metadata preflights passed, but the old failed Jobs
        have no retained checkpoint objects at their configured paths. Persist processor logs
        and verify raster quality and live catalog items before completion.
    - [x] Stream node-local processor logs to the shared scratch claim and verify the live
          Dagster builder. The one-volume, two-mount layout passed on two nodes; see
          `ODM_QUALITY.md`.
    - [x] Complete the July 24 Ca–Cc four-band metadata preflight. The selected 1,920 TIFFs
          passed source-byte, family, orientation, and RTK checks. See `ODM_QUALITY.md`.
    - [x] Save the July 24 Ca–Cc test output and logs. The Job passed. The old Pod left no
          failure log. See `ODM_QUALITY.md`.
    - [ ] Check the July 24 Ca–Cc map. Ten of 170 sampled Cb sites have no pixels. Check the 18
          missing camera positions, full block edges, and bands. Keep the map private.
      - [x] Reconcile the 18 omitted Green cameras with the OpenSfM report and match log.
            Screen native alpha along all three outer boundaries and local band alignment in
            one interior window per block. See `ODM_QUALITY.md`.
      - [ ] Count native valid pixels across Ca, Cb, and Cc; map the internal gaps and edge
            defects. Check the omitted shots and compare all bands with native source images
            before any repair or publication.
  - [ ] Keep July 24 F on its separate seam and terrain hold. Require new overlap evidence and
        a verified raster before retrying publication. See
        [JULY24_F_RECOVERY.md](../tmp/tasks/map/JULY24_F_RECOVERY.md).
  - [x] Finish the corrected May 27 Big 2 two-source batch. Controller v9 completed after the
        3,716-file processor, COG, quality review, and exact physical source registration.
        Public STAC has one derived item with both source IDs. See
        [MISSION_CONTINUATION_REVIEW.md](../tmp/tasks/map/MISSION_CONTINUATION_REVIEW.md).
    - [x] Convert the saved plan path to a `Path` before its RTK update. Test the string path
          from the durable approval record.
    - [x] Review source hashes, RTK, full native Big 2 pixels, row shape, and band alignment.
          Native boundary coverage is 99.99979%; sampled visual and supported band matches
          pass. Record the limited NIR and RedEdge matches and unverified absolute accuracy.
          See
          [MISSION_CONTINUATION_REVIEW.md](../tmp/tasks/map/MISSION_CONTINUATION_REVIEW.md).
    - [x] Record the visual position review for the four families with correction age above 10
          seconds. The review matches the source manifest. Absolute accuracy is unverified.
    - [x] Register the two exact physical source folders. Check names, sizes, camera tracks,
          and live STAC rows. Do not register the virtual mission folder as a source alias.
    - [x] Resume the controller from `awaiting_public_cog` with the verified fixed image. Its
          terminal state is `completed`; the live derived item and COG range read pass.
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
