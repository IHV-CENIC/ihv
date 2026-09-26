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

- [x] Resolve the February 8 `DJI_202602081241_003` workspace sizing investigation; source is
      mixed view: 298 of 697 RGB headers are oblique - are they stills/video or both? could
      this folder have captures from other sets mixed in?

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
    screen cannot detect warped rows or band misalignment. Focused tests pass. The initial
    Kubernetes OIDC failure delayed rollout; a live admitted-job check remains open. Evidence:
    `ODM_SHOT_COMPLETENESS_GATE.md`.
  - September 25: all 4,494 RGB source headers in four saved June products were traced to seven
    current source folders. The June 1 and June 8 Big 2 products include 144 RTK float photos,
    despite every header reporting `GpsStatus=RTK`. The maximum correction age is 476.4
    seconds. The four ODM reports have no GCPs or independent checkpoint result. Obtain
    surveyed checkpoints before claiming absolute accuracy, and define how source RTK solution
    status affects future publication. Evidence: `ODM_RTK_GCP_AUDIT.md`.
  - September 25: the repository publisher now measures valid COG pixels inside assigned live
    boundaries before catalog registration. Four retained June multispectral products pass the
    99% overview screen; the held July 27 H4 product has 90.00% boundary coverage and fails.
    The screen also has synthetic internal-gap and cropped-COG tests. A live admitted-job check
    remains open. This coarse screen cannot establish row geometry or cross-band alignment;
    review those on representative RGB and multispectral outputs. See
    `ODM_COG_COVERAGE_GATE.md`.
  - September 25: Kubernetes access recovered and the historical July 27 combined raster
    received a public quality hold. GitLab registry readback returned HTTP 503 at that check.
    The replacement image is now deployed; verify the next admitted RGB and multispectral jobs
    against the shot, GPS-error, and COG-coverage gates before closing this item.
  - September 25: a read-only band screen measured five public June landmark windows at 0.1 m
    and two at 0.04 m. Red–Green and Red–RedEdge have consistent local matches in both June
    products. NIR is inconclusive in several windows, and a coarse southeast shift did not
    persist at the finer grid. This does not prove whole-product alignment or improvement from
    the ODM policy. Evidence: `ODM_BAND_ALIGNMENT_REVIEW.md`.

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

- [x] The five July 3 `_005` photos geolocate to block I, though their source folder remains
      under F; that source is marked for review.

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
  - [x] Exclude nested captures from other dates in source GPS summaries and gallery plots. The
        August 4 `1242_006` parent and nested August 7 capture remain separate. The parent
        gallery plot has 500 positions; the nested plot has 487 and is now dated August 7.
    - September 25: the intake date guard preserves nested source files and scopes GPS
      extraction, summaries, spatial geometry, and gallery tracks. The August 4 fixture and
      same-day nested case pass locally. At that checkpoint, runtime deployment and live
      gallery refresh remained. Studio S3 readback of the prior 5,760,477-byte set report found
      3,107 source files, including 28 in the nested August 7 folder. Its old gallery
      projection drew 500 August 4 and 487 August 7 sampled positions. The guarded projection
      retains all source files and draws only the 500 August 4 positions. Report key:
      `IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/unsorted-media-intake-set-parts/0f0a0aab-0afe-43b5-a90f-1734481105f5/set_M3M_DJI_202608041242_006_1ff861c204.json`
      (SHA-256 `64d5f16aac4888f3b9a8f6c7bf4b7d728e3401566924e2a8901cdb305b3d8dfd`).
    - September 25: verified all 3,107 current sorted source identities against the two saved
      per-set reports, then refreshed the live gallery with the deployed date guard. The
      anonymous manifest kept all 436 entries and now dates the nested 487-point plot August 7.
      The refreshed PNG passed visual inspection and public byte readback. Evidence:
      `map/AUG4_NESTED_GALLERY_REFRESH.md`.
  - [x] Separate the August 7 capture from the August 4 sorted folder and reject nested or
        foreign media in later scans. The 28 misplaced files were byte-identical to files in
        the existing standalone August 7 `Ca-Cc` set. Retire only those verified copies on S3
        and both Studio volumes; keep the 2,439-object canonical set and its registered
        product. Retire the obsolete nested gallery entry. The old partial report remains
        historical evidence for a path that no longer exists. See
        `map/AUG4_NESTED_GALLERY_REFRESH.md` and
        `map/SORTED_SET_CONTAMINATION_AUDIT_2026-09-25.md`.
  - [x] Resolve the exact cross-set media copies found in the September 25 sorted scan. The two
        December 13 E folders had returned from the Studio backup; 3,933 exact extra files and
        their current S3 versions are retired. The 1,174 Cd and H5 `images/` files also matched
        their capture folders. Their source aliases are retired; the two distinct RGB mosaics
        now cite the real captures. The old gallery rows are gone. See
        `map/SORTED_SET_CONTAMINATION_AUDIT_2026-09-25.md` and
        `map/CD_H5_IMAGES_RECONCILIATION.md`.

  <!-- working-on: Support one same-day mission across multiple boundaries. -->
  - [/] Support one same-day mission across multiple boundaries. Retain source folders and full
    RGB and multispectral mosaics. Add boundary-clipped views and an All view. Count each
    product once. Measure final coverage from valid raster pixels. Keep August 7 outside the
    August 4 group and check image overlap before joint processing. Infer mission continuations
    from actual image or flight-log time intervals, spatial overlap, and compatible capture
    settings. Use gaps between one set's end and the next set's start. Keep separate survey
    sessions distinct, even on the same day. Retain member intervals and the reason for each
    group; avoid chains that merge unrelated flights across a day. Folder names and upload
    times are not sufficient.
    - September 25: a source-image interval and GPS-hull review of the May 27, June 22, and
      July 20 candidates found both close continuations and separate-session risks. No new
      processing group was approved. Evidence and remaining optical/settings checks:
      `map/MISSION_CONTINUATION_REVIEW.md`.
    - September 25: current marker files and 16 byte-verified native frames confirm direct
      overlap for three same-boundary pairs and narrow Big 3 to Big 4 overlap. The old May Big
      2 three-source coverage label includes an oblique set; do not use it as a joint
      processing identity. July 20 H2 remains two sessions despite matching ground. The full
      native-header and MRK gate follows in the later review below. See
      `map/MISSION_CONTINUATION_REVIEW.md`.
    - September 25: six May and June sets passed all 12,330 native headers, MRK matching, and
      S3 byte checks. The corrected May Big 2 pair passed an approval dry run; it has not run.
      Two other pairs already have one public mosaic each. See
      `map/MISSION_CONTINUATION_REVIEW.md`.
    - The map and STAC contract now support one full `All` mosaic plus typed boundary-clip
      assets within one product, with a saved view choice. Generate and register real clipped
      COG assets, verify the public browser, and measure their valid pixels before closing this
      item.
    - The clip writer retains the full mosaic and counts valid native pixels within a live
      typed boundary. Its count includes boundary pixels outside the source. Run it on a pinned
      COG. Publish and register each clip, then check public tiles and browser reload.
    - The catalog attachment requires caller-supplied source identity and boundary revision,
      consistent native counts, a matching public URL, and unique clip identity before it
      refreshes the existing STAC item. Verify the source and boundary against live records
      before attaching.
    - September 25: published and attached the August 17 Big 1 clip. Native valid coverage is
      187,120,372/187,128,405 pixels (99.995707%). The existing STAC item retains its full
      mosaic, and the public All/Big 1 selector survives reload. The audit records the asset
      identity and public browser checks; see `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: published and attached the August 17 Big 2 clip. All 265,991,418 boundary
      pixels have valid alpha. The one product now offers All, Big 1, and Big 2 views; the Big 2
      choice survives reload. The audit records its public COG and STAC readback.
    - September 25: published and attached the August 17 Big 3 clip. All 137,181,987 boundary
      pixels have valid alpha. Its public tile and saved map view passed; see
      `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: published and attached the August 17 Big 4 clip. It has 172,603,044 valid
      pixels among 172,603,894 inside the boundary. All four typed views now share one product
      with `All`; the Big 4 choice survived a browser reload. Continue the other combined
      products and quality checks; see `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: published and attached the July 20 Big 1 clip. It has 172,065,189 valid
      pixels among 172,069,695 inside the boundary. The public tile and saved browser view
      passed. See `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: published and attached the July 20 Big 2, Big 3, and Big 4 clips. Their
      native valid pixels are 244,585,912/244,586,373, 126,142,593/126,142,593, and
      158,713,956/158,713,956. The one product retains `All` and four typed views; the Big 4
      map view survived reload. Continue the other combined products and quality checks; see
      `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: August 11 now has four clips on one item. Each public tile passed. Big 4
      rendered after reload. The audit has the pixel counts and retry record. Continue August 4
      and image quality review; see `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: August 4 now has Big 1–3 views on one item. Big 3 rendered after reload.
      Big 4 has 98.2623% valid pixels, so its view remains held. See
      `map/COMBINED_MISSION_RASTER_AUDIT.md`.
    - September 25: all 2,472,297 missing Big 4 pixels lie inside the source raster grid, in a
      narrow strip at the bottom of the local clip. The cause and image quality remain open.
  - [/] Confirm July 27 H4 flight settings and canopy clearance before another salvage test.
    Consider RGB-guided or alternate-primary reconstruction, with geometry checks before
    replacement. Preserve the published layer. Keep artifacts separate by asset class and run
    ID because RGB and multispectral share the derivatives archive path.
    - September 25: all 67 RGB headers show nadir M3M images with RTK tags and relative
      altitude from 9.088 to 19.032 m. The 67 frame indexes each have RGB and four spectral
      bands. Relative altitude does not prove canopy clearance. Obtain flight-log or
      independent terrain and canopy-height evidence before another salvage test. Keep the
      published layer. Evidence: `map/JULY27_H4_FLIGHT_SETTINGS.md`.
    - September 25: a May 28 surface model covers all 67 camera points. Its height reference
      and July fit remain unverified. The May 29 file labeled H4 covers none of those points.
      Keep salvage on hold; see `map/JULY27_H4_FLIGHT_SETTINGS.md`.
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

- [ ] Diagnose the public Scout listing timeout observed during Sources verification. On
      September 18, the existing webapp returned HTTP 504 from
      `/field-capture-api/v1/public/scout/events` after about 51 seconds. Check the API and
      database connection before treating a retry as a repair. The Sources gallery uses S3.
  - September 25: 13 public requests returned `200` in 0.33–0.42 seconds. The API database
    has no current blocked Scout query. Retained API logs start September 24, so they do not
    cover the timeout. Keep this open for a timed ingress or API trace if it recurs.

- [ ] Investigate truncated large metadata transfers through `kubectl exec`. During GPS gallery
      recovery, `cat` returned success but transferred 11,894,784 of 16,447,550 bytes. The
      source JSON remained valid. Compressed transfer with exact size and SHA-256 checks
      succeeded. Retain verified transfers and identify the cause of the silent truncation.
  - September 25: five direct `kubectl exec ... cat` transfers of a 16,447,550-byte probe
    each matched the Pod's SHA-256. The earlier failure did not recur. Keep size and digest
    checks on every large transfer; capture the Pod, command, and stream errors if it recurs.

<!-- working-on: Recover the existing December 16 H4 full-resolution COG failure. -->

- [/] Recover the existing December 16 H4 full-resolution COG failure for
  `drone-multispectral-20251216-h4-dji-202512161333-007`. The current direct ODM approval
  manifest reports `fullres_cog_job_failed`. Its old COG job no longer exists. The canonical
  source orthophoto exists at
  `IHV/PUBLISHED/BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007/derivatives/odm/odm_orthophoto/odm_orthophoto.tif`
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
  - September 25: a 96 GB COG and STAC item are public. The recovery Job failed, its completion
    report is absent, and approval still records `fullres_cog_job_failed`. The COG lacks a
    validity mask, so the coverage gate holds it. Preserve the live object and prepare a masked
    native-grid replacement. See `map/DEC16_H4_COG_RECONCILIATION.md`.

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
  - September 25: saved batch state is 50 complete, 3 excluded, and 9 failed, with none active.
    The corrected May 27 Big 2 pair has a separate approved plan in S3. A later inspection Job
    passed NRP admission. The first controller failed when its node stopped responding. Two
    retries were suspended: one on that node, one after it found an empty local approval file.
    The fourth controller restored the file from verified S3 and is running on another node. It
    waits for an active Dagster media-report lock. No corrected ODM child Job or raster exists.
    Check the child, output, and live catalog after the lock clears. See
    `map/MISSION_CONTINUATION_REVIEW.md`.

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
