# Orthomosaic Quality

The processing goal is geometric accuracy and useful image detail. Processing speed is
secondary.

## Capture eligibility

Process oblique and mixed nadir/oblique sets like nadir sets, our decision of December 24. It
replaces the exclusion of September 20. The orthophoto review Job checks each published map in
place of that exclusion. It does not find a smear, such as the one in H2 2025-08-28 `_003`, a
close flight at −45°. An entry with `allow_oblique: false` still holds its set at the nadir
test. The pose recipe measures the heading offset of an oblique set on a first triangulation
pass. Each set keeps all of its images. Do not retry a set with a boundary crop or silently
remove its oblique images. Unknown camera pitch does not establish eligibility. The native
header check of a joint Big route group still requires nadir photos. Still frames extracted
from oblique video stay excluded, also from private dense or orthophoto trials. Geotagging
those frames, improving sparse geometry, or masking a warped raster does not make the capture
eligible. Keep the video available as context imagery.

The low-resource ODM metadata Job requires every selected source image to appear exactly once
in its parsed cache before a high-memory processor is submitted. It records
`odm-orientation-review.json` and `odm-input-family-review.json` in the workspace. It fails the
whole set when any pitch is absent or invalid. An entry admits photos more than 10 degrees from
nadir unless it sets `allow_oblique: false`, which fails the set on them. The review lists each
oblique photo in `non_nadir` and records `allow_oblique`. A multispectral input also needs
complete Green, Red, RedEdge, and NIR families under each capture UUID. Paired RGB images,
RGB-only captures, duplicate bands, and unknown family metadata hold the workspace and remain
in the input-family report with separate processing status. Processor cache checks repeat these
rules. The June 26 B North source and its spectral-only recovery are reviewed in
[BNORTH_INPUT_FAMILIES.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/BNORTH_INPUT_FAMILIES.md).
Existing approvals and targeted retries still need an admission audit; a past metadata Job
without this check does not establish orientation eligibility.

New metadata Jobs use a versioned name and record their orientation policy in the batch
execution. The updated batch controller refuses to admit a processor from an older successful
metadata Job. An explicit retry also requires the matching versioned Job to have succeeded.
Older failed CephFS entries can request a new low-resource metadata preflight with
`ingestion.odm.direct.retry_batch --preflight-only --retry-token TOKEN`. The entry stays failed
until we review the successful metadata Job and submit an explicit processor retry with the
same token. The preflight uses the retained CephFS source images or downloads node-local
sources into a temporary disk workspace. Node-local reviews and cache files persist under a
token-specific path on the shared scratch claim; the later processor downloads the sources
again and checks their bytes. A past metadata Job success cannot be treated as pitch evidence.
The running September batch controller still uses the older image until its active February 8
Job is reconciled.

A failed metadata stage can use the same two-step retry command before any processor exists.
The entry must record its current versioned metadata Job and a metadata-failed or
metadata-missing reason. The preflight preserves the failed approval. It creates a distinct
metadata Job for the requested token and refuses an active or successful original metadata Job.
Review the completed preflight reports before requesting the processor with that same token. A
different token, stale version, or unsuccessful preflight cannot admit a processor.

The processor retry retains the original metadata identity and reason in its history. It
records the successful metadata Job and `odm_metadata_retry_token` in execution state. A later
processor retry validates that token against the recorded versioned Job name. Node-local
retries keep using that verified token-specific cache and download the sources again. Existing
failed processor retries retain their prior contracts. Neither action deletes the original Job.

Direct-ODM downloads with a nonempty `excluded_native_image_names` list require
`source_image_scope: root_native_only`. Other scopes reject these exclusions before job
creation. Empty exclusion lists retain the existing download behavior. Workspace uploads do not
apply source-selection rules. Reviewed preview exclusions do not permit removal of oblique
native captures to admit a mixed-view set.

A native M3M RGB trial uses `source_image_selection: m3m_rgb`, `asset_class: drone_rgb_image`,
and `source_image_scope: root_native_only`. Its positive integer `processing_file_count` must
match the selected camera RGB images. The transfer includes only root `*_D_*.JPG` or JPEG
files. It rejects image exclusions. The shared transfer owner applies this policy to metadata
preflight, local processing, and grouped sources. The source files stay in place. The
orientation and source-byte gates still apply.

Each capture of the M3M multispectral camera has four band TIFFs and one RGB JPG, and the
metadata step holds a `drone_multispectral` set with any RGB photo. So a new approval and a
rerun of a single-folder multispectral set take `source_image_selection: m3m_four_band` and
`source_image_scope: root_native_only`. The transfer then includes only the root `*_MS_*.TIF`
files, and each RGB JPG stays at the source. `processing_file_count` is the count of those band
TIFFs in the file rows of the sorted-media metadata report, such as 428 for the 107 captures of
H2 2025-08-28 `_003`. The download checks that count. The rows must list each file of the set,
as its `file_count` says. Otherwise a new approval skips the set as
`report_file_rows_incomplete`, and a rerun refuses it. A set record or joint set with its own
selection keeps it.

New joint ODM approval requires a complete native-header review for every source member. The
approval builder loads the review artifact and checks its SHA-256 digest against the proposed
`native_header_review.evidence_sha256`. Each member's review must match its source inventory
digest and report a header check for every selected native image. It must confirm complete
five-band families, all RGB headers, nadir pitch, M3M model and full RGB dimensions, matching
photo clocks, unique capture IDs, and photo-to-MRK registration within 2 m. Match MRK samples
by capture ID and timestamp, not by array position. The review must include every native image;
`excluded_native_image_names` cannot remove bad frames from a joint candidate. A missing or
failed review leaves the candidate in the approval report's `skipped_sets` list. Keep the June
5 F and October 2 P pairs excluded under this policy. The existing durable batch approval keeps
its prior decisions; this gate applies when building a new approval.

A reviewed `source_family_selection` can select complete survey-area families from otherwise
eligible sources. Each member declares its whole `source_native_image_count`. Native header
review must cover that entire physical inventory, including images outside the selection. A
partial header review or any oblique image still holds the source. The loaded evidence must
also bind the exact selection digest. Selected keys, bands, capture UUIDs, sizes, ETags, and
header digests remain explicit. The source downloader admits only listed spectral images.

Selected-family source copies reserve 250m CPU and 1 GiB memory independently of processor
size. Their init restores completed cache files to the original source-member layout before
copying. It retains interrupted fragments and identical duplicates outside the product
workspace, under a separate Pod identity. Conflicts, unknown files and symbolic links stop
recovery before the first move. The main copy keeps that cache. It does not reset the selected
workspace. Original source objects remain unchanged. Each product must have one active download
writer.

Standalone metadata preparation reserves one CPU, 2 GiB memory and 512 MiB ephemeral storage.
Its dataset, source-byte, family, orientation and RTK checks remain unchanged. Callers compose
raw metadata code before encoding it for Linux argument limits. Scheduled admission sets no
limit on processor Jobs by default. `MAP_DIRECT_ODM_MAX_ACTIVE_PROCESSORS` in the run launcher
of `ingestion/deploy/dagster/k8s/dagster.yaml` can set one, for example if NRP refuses our new
Pods because too many of our Pods use under 20% of their memory request. Under a limit, pending
and terminating Jobs consume slots, and verified entries wait in metadata state until a slot
opens. An existing matching processor can still be adopted. The scheduler retains its single
active worker rule. Under a limit, API failures stop new processor admission.

A verified full-byte native preflight can supply per-image cache records for a complete-family
subset. Match the original report hashes and source inventory before selecting those records.
Retain the original successful Job identity. Bind the subset cache, source hashes, RTK summary,
and exact selection. The processor checks its downloaded bytes and parsed family identities
again before reconstruction. This reuse does not qualify final geometry or raster coverage.

The reviewed June 5 F source `DJI_202606051257_004` has one RGB header with a minus 23 degree
pitch. The October 2 P source `DJI_202510021649_002` has seven non-nadir headers, nine
incomplete band families, one 1920 × 1080 RGB image, and a photo-to-MRK difference of 51.47 m.
The full source-quality findings remain at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/contribution-repairs-20260922/source-validation.json`
(SHA-256 `b3783bf044968fee36cc83f1e0bddb4c68ba2396eac8808c851beeecdcd4e61d`). The reviewed
group decisions are retained beside them as `group-decisions.json` (SHA-256
`de0889f36e3e178770ec8a586639c678a0ff4d5f84e24725a339183d4e1e43ce`).

Put the JSON review at an `s3://` URI and record that URI and the raw file SHA-256 in the
proposed set's `native_header_review`. The artifact has a `sources` object keyed by each
`source_inputs[].source`. Each source record contains `source_manifest_sha256`,
`native_headers_checked`, `rgb_headers`, `missing_pitch`, `incomplete_families`, `non_nadir`,
`models`, `dimensions`, `all_photo_clocks_match_names`, `capture_uuid_present`,
`capture_uuids_unique`, `mrk_registration_samples`, `mrk_match_method`, and `mrk_max_delta_m`.
Set `mrk_match_method` to `capture_id_timestamp` only after verifying that matching method. The
approval builder reads the artifact through the S3 client, checks its digest and all source
records, and records the evidence pointer in the durable approval.

The current batch excludes March 25 `DJI_202603251120_004`, June 3 H4 `DJI_202606031418_006`,
and the January 17 Cd group containing oblique source `DJI_202601171530_001`. The March 25
boundary experiment is suspended. The controller retains their approval and execution history
and reports these exclusions separately from failures.

The January 17 companion `DJI_202601171603_002` was reviewed on its own. All 298 native RGB
headers show a gimbal pitch near −60°, so it also remains excluded as a whole oblique set. Five
one-second filename splits still pair into complete capture sequences. See
[JAN17_COMPANION_ORIENTATION.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/JAN17_COMPANION_ORIENTATION.md).

The historical completed March 25 F product `derived-odm-f-202603251213-005` used 140 oblique
RGB photos among 141 inputs. Its public map layer is held for review because the east-side
texture is warped. The source and COG remain intact. See
[MARCH25_F_ORIENTATION_REVIEW.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/MARCH25_F_ORIENTATION_REVIEW.md).

### Home shots

No home shot enters an ODM generation. A home shot is a capture in or near I, H2, or H4, where
our drones take off and land, that is not part of a survey. Most come at the start or the end
of a flight, and a few come from a stop at the pad in the middle of one. Each direct-ODM
processor on the metadata preflight path runs the step of
[home_shot_step.py](../ingestion/odm/direct/home_shot_step.py) after its source checks. The
step reads the verified `images.json` and applies the rule of
[home_shots.py](../ingestion/odm/direct/home_shots.py). It moves every band of each home shot
to `images/home-shots/` in the scratch workspace. Then it writes `images.json` again without
them. The source objects stay in their set folders. The step covers single and joint sets. It
splits a joint photo list into flights where the capture number starts again.

The rule walks from the start, and from the end, of each flight. It takes each capture in or
within 30 m of I, H2, or H4, up to the first capture that is not. Such a capture stays only
when it is a survey capture in the mapped area of the set. It must lie in a block or route of
the sorted path. Its gap to the next capture toward the route must be at most 1.5 times the
median trigger interval. It must also move at half the median speed of the flight or faster. So
a Big 2 route keeps its captures over the home blocks, and its launch and landing shots leave.
An H5 survey line that crosses a corner of H4 keeps its captures in H5 and loses the 3 in H4. A
set outside the sorted tree has no known mapped area, so it keeps no capture near home. Each
walk ends at the first run of three survey captures, where the survey starts, and the walk from
the end stops where the walk from the start ended. A capture within 2 m of the mapped area
counts as in it, as a line flown on the edge of a block does. So a survey of a home block loses
its launch and landing shots and keeps each hover at the end of a line. Before December 24 the
walk of a survey of H4 covered the whole flight, and H4 2025-12-16 `_008` lost 75 of its 341
captures. Its photo list now loses 2, and that of H2 2025-08-28 `_003` loses 6 of 107. Speed
takes the place of the height test of our December 23 trial. `images.json` holds no height
above takeoff, and the median height of a terrain-following flight can be near 0 m.

Between the walks, the rule takes each capture in or within 30 m of I, H2, or H4 that moves at
less than half the median speed, when one of two tests holds. In the first test, the capture
lies at least 12 m below the median GPS altitude of its flight: a descent to the pad or the
panel. In the second test, it lies outside the mapped area, and no capture with another number
comes within 1.5 times the trigger interval before or after it: a lone shot over the pad. On
December 27 a replay over all 63,018 M3M captures of the archive found 6 such captures and
changed no other result. Three are descents near I in flights that survey 64 to 131 m higher,
on 2026-06-01, 2026-06-17, and 2026-08-17. The first shows our panel in its band images, and
the second shows it only in the corner of its RGB image. Two are the `point0` shots 20 m over
H2 at the start of each mission of F+P 2026-03-25 `_004`. The sixth is the RGB name of the
2026-06-01 capture, a second after its band names. No survey capture near home lies more than
10.4 m below its flight median. A hover at the end of a line in a survey of a home block keeps
its height and its neighbours, so it stays. Above blocks lower than the take-off point, a
flight's median altitude can lie below the pad. There the first test misses a descent, and only
the second test can find it.

`odm-home-shot-review.json` names each home shot with its reasons and facts and gives the
counts. The upload keeps it with the ODM output of the set. The polygons come from
[home_area_boundaries.json](../ingestion/config/home_area_boundaries.json). It holds each
boundary of our export `map/frontend/public/boundaries.geojson` within 30 m of home, as only
those can hold a capture near home. A test fails when the export changes. Then
`python3 -m ingestion.odm.direct.home_shot_step` and Prettier refresh the file. On December 23
the rule found the same home shots as our decisions for all 28 rerun inputs of the 35-map
review.

A multispectral processor then reads our reflectance panel in the held home shots. Each home
shot of the review gets a `panel` tag, true when the shot gives a usable panel value. A panel
shot serves the calibration only, and like every home shot it never enters the map.

## Postprocessing geometry screen

The repository direct-ODM batch checks the uploaded `odm_report/stats.json` before it submits a
COG Job. It checks again before catalog registration. Both RGB and multispectral products must
reconstruct at least 90% of initial camera shots in one component. For a multispectral product
with source GPS, average camera-to-GPS error must be at most 5 m and horizontal CE90 at most 10
m. A missing, oversized, or invalid report fails the entry. A temporary S3 read error leaves
the entry at its current publication state for another tick. The decision and report digest are
saved in a per-set `*-geometry-review.json` report. The shot rule, retained report examples,
and live rollout status are in
[ODM_SHOT_COMPLETENESS_GATE.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_SHOT_COMPLETENESS_GATE.md).

These limits screen out lost camera shots and gross reconstruction drift. They do not prove
absolute accuracy, cross-source alignment, local image detail, or cross-band registration. The
five current Big-route ODM reports pass for July 20, August 4, August 11, and August 17. July
27 fails with 26.104 m average error and 44.871 m CE90. See
[JULY27_COMBINED_GEOMETRY_REVIEW.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md)
for its visible damage and source-by-source camera differences. The deployed screens still need
validation through new admitted jobs. The historical July 27 catalog item has a guarded public
raster hold; its COG remains available for audit.

## Production settings

RGB and multispectral jobs use SIFT features, high feature quality, high point-cloud quality,
and dense reconstruction. RGB jobs no longer use `--fast-orthophoto`. Orthophotos use lossless
DEFLATE compression. ODM reports remain enabled.

New direct-ODM jobs use `--skip-3dmodel` as directed on September 20. This skips the separate
full 3D mesh and its textures. Dense reconstruction and the 2.5D surface used by the
orthomosaic remain enabled. Existing jobs retain their recorded arguments and completed model
files.

A completed June 1 Big 1 node-local job confirms that ODM received `skip_3dmodel: true` and
produced an orthophoto. The completed June 1 Big 2 CephFS job used the earlier setting. Their
different source inventories prevent a same-source storage speed claim. Stage times and source
evidence are in
[ODM_DELAY_REVIEW.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_DELAY_REVIEW.md).

Standard direct-ODM processors that use the versioned metadata preflight stop after point
filtering for a capture-relative geometry check. They resume at meshing only when the filtered
cloud has bounded horizontal and vertical spans. The check preserves the cloud and source
images and writes a decision file in the workspace.
[ODM_DELAY_REVIEW.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_DELAY_REVIEW.md)
records the limits, completed-set measurements, and live verification still needed.

Direct-ODM metadata and processor Jobs run the `ihv-odm` image: ODM 3.6.2 with our patches and
the pose scripts of the [ODM image](../ingestion/odm/image/README.md). Multispectral processors
on the metadata preflight path run the pose recipe of the catalog pose trials. The opensfm
stage runs first with incremental SfM, and `pose_gate.py --heading-check` tests that
reconstruction against the DJI tags. A nadir set, with a median gimbal pitch of −80° or lower,
then gets the measured heading offset of each flight, a triangulation pass that holds each
camera near its corrected tag rotation, and the pose gate. Each flight of a processing group
gets its own time line and offset. The incremental reconstruction of an oblique set is no
heading reference. So an oblique set first runs a triangulation pass on the raw tags, and the
heading check of that pass gives the offset. A second triangulation pass then takes the offset,
and the pose gate follows. An oblique set needs an image database that holds the gimbal
heading. The `pose_recipe` field of an approved entry is `auto` or `on`, which are the same, or
`off`, which keeps the incremental reconstruction. A `heading_offset` field in degrees replaces
the measurement for one set after our review. A `reviewed_heading_check` field replaces it with
the flight offsets of a check record that a review stop left in the workspace, for the retry
after our review ([retry](SCALEODM.md#retry-a-failed-processor)). An
`accept_heading_scatter: true` field passes the scatter tests, the RMS about the line and the
95% within 3°, for one rerun whose map we review before promotion, so it refuses
`auto_promote`. The processor stops with exit 91 when the heading correction is not
straightforward, with exit 90 when the gate fails, and with exit 92 when the dense stages
change the sparse reconstruction. The
[port plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/map/odm-production-port-1222/README.md#limits-of-a-straightforward-correction)
records the limits and their evidence.

Multispectral jobs process aligned bands together and retain
`--radiometric-calibration camera`. The installed ODM 3.6.2 code uses DJI horizontal irradiance
metadata when present with this mode. Each photo then gets the panel factor of its flight, as
[Reflectance calibration](#reflectance-calibration) tells. Keep automatic primary-band
selection until a source inspection supports a different band. Check complete capture families
before comparing RGB-guided and spectral-band reconstruction. The pinned ODM 3.6.2
implementation removes Mavic 3M RGB photos from multispectral reconstruction because the lenses
differ. Automatic selection therefore uses Green for these inputs. Selecting RGB alone does not
bypass that filter. A joint RGB-guided recovery needs a separate validated workflow.

The requested orthophoto resolution remains 0.1 cm/pixel, with ODM's GSD cap enabled. This
request does not establish 1 mm image detail or positional accuracy. Measure the effective
output resolution against the source GSD. Do not force `--ignore-gsd` to create more pixels.

Standard processing tiers reserve 8 CPUs/96 GiB, 16 CPUs/192 GiB, or 32 CPUs/320 GiB. File
count and source bytes select the tier. Explicit recovery profiles retain their measured
reservations. Processing jobs have a 48-hour deadline. Transfers keep their smaller
reservations.

Local processing Jobs retain the same 48-hour deadline across download, processing, and
verified upload. This limit applies to newly rendered Jobs.

The active September batch uses a 4 TiB shared scratch volume. It admits up to four processors
and six total workspaces. New workspace admission requires 256 GiB free reserve plus the larger
of 64 GiB or ten times each active and proposed source inventory. This conservative estimate
does not guarantee peak scratch usage.

## Reflectance calibration

ODM `--radiometric-calibration camera` divides each photo by the M3M sunlight reading. That
gives values in proportion to reflectance, but DJI publishes no absolute constant. Our Sentera
panel sets the scale. It is version 2, with ArUco marker 63, and its reflectance is G 0.1096, R
0.1081, RE 0.1069, and NIR 0.1049.

After the home-shot step, each multispectral processor on the metadata preflight path runs
`/opt/ihv-odm/panel_factors.py` of the `ihv-odm` image
([reflectance_step.py](../ingestion/odm/direct/reflectance_step.py)). The script finds the
marker in each held home shot. It calibrates each band with the code of ODM, without our
factor, and reads a spot of the panel below the marker. The factor of a band is the panel
reflectance divided by that value. The script writes `odm-reflectance-factors.json` with the
factors of each flight, the method of each band, and the flight of each photo. The flights are
the `flight_ranges` of the home-shot review. Our edit of `dn_to_reflectance` multiplies each
photo by the factor of its flight and band, before the clip to 1 and before ODM blends the
photos. So a map of one flight and a map of several flights take the same path. The upload
keeps the factor file with the ODM output.

The rule takes a home shot from 3 m to 15 m above takeoff. A band of that shot counts when its
spot holds at least 20 pixels, with a coefficient of variation of 0.06 or less, no pixel at
65,000 or more, and a factor from 0.7 to 1.4 times the median. A flight takes the median of its
counting shots for each band. A band with no counting shot takes the panel shots of the same
camera date, with method `day`. They come from the other flights of the set and from our
survey: before the script runs, the processor writes the survey shots to
`odm-day-panel-shots.json`. Shots at most 2 minutes apart form one hover, with the median time
and the median factor of each band. The band takes the line between the hovers before and after
the middle of the flight, else the nearest hover. Within one day the factor falls as the sun
climbs, and the nearest shot of the same day comes within 4% to 5% of the flight's own panel.
Between days no weather, UV, date, or drone value predicts the factor better than about 10%. So
a band of a day without a panel shot takes the median of our survey, with method `median`. The
survey medians are G 5.41, R 5.24, RE 4.79, and NIR 4.15, from 14 panel shots. Until December
26 they were G 5.31, R 5.24, RE 4.74, and NIR 4.06, from 7 shots. A shot from the ground reads
12% to 15% low, as the open case lies on the landing pad next to the camera.

Our edit writes the SHA-256 of the factor file to a stamp beside the undistorted images. ODM
reuses finished undistorted images. So the processor stops with exit 93 before ODM when the
undistorted images of an earlier attempt have no stamp or another one. It also stops with exit
93 after ODM when the stamp is not there. A rerun from the opensfm stage then applies the
factors. A processor that runs an image without our edit stops with exit 2, as the script is
missing.

[reflectance_table.py](../ingestion/odm/direct/reflectance_table.py) applies the same rule to
the panel values of our survey, in
[reflectance_panel_survey.json](../ingestion/config/reflectance_panel_survey.json). Our
December 22 survey of the home shots of all M3M sets gave 8 shots. On December 26 a search of
every M3M capture of the archive for marker 63 gave 7 more shots from 3 m to 15 m, and
`panel_factors.py` in ODM 3.6.2 measured them. The panel shows on no flight after June
26, 2026. The factor table follows. B North 2026-06-26 has one panel shot, but from the ground,
so it takes the medians. The two H4 shots, 35 seconds apart, agree within 2.8%. The two shots
of the unsorted June 1 flight, 21 minutes apart, differ by 8% in G. Big 2 `_002` shows the
marker in its red frame only, so its other bands take the medians.

| Survey flight                              | G     | R     | RE    | NIR   | Method |
| ------------------------------------------ | ----- | ----- | ----- | ----- | ------ |
| B North 2026-06-05                         | 5.969 | 5.692 | 5.029 | 4.429 | panel  |
| B North 2026-06-26                         | 5.41  | 5.24  | 4.79  | 4.15  | median |
| Cd 2025-12-17 `_011` (2 shots)             | 5.464 | 5.406 | 4.813 | 4.088 | panel  |
| F 2026-06-05 `_004`                        | 5.520 | 5.524 | 4.790 | 4.345 | panel  |
| F 2026-06-05 `_005`                        | 5.501 | 5.475 | 4.816 | 4.159 | panel  |
| H4 2026-06-03                              | 5.023 | 4.893 | 4.275 | 3.965 | panel  |
| Unsorted 2026-06-01 `DJI_202606011407_003` | 5.148 | 4.910 | 4.225 | 3.729 | panel  |
| Unsorted 2026-06-05 `DJI_202606051241_003` | 5.856 | 5.616 | 4.871 | 4.402 | panel  |
| Big 2 route 2026-05-27 `_002` (red only)   | 5.41  | 5.212 | 4.79  | 4.15  | panel  |
| Big 2 route 2026-05-27 `_003`              | 5.202 | 5.041 | 4.394 | 4.065 | panel  |
| Big 3 route 2026-05-27                     | 5.414 | 5.238 | 4.932 | 4.297 | panel  |
| Big 4 route 2026-05-27                     | 5.706 | 5.477 | 4.914 | 4.468 | panel  |

The maps that we published before the step get a scale per band after ODM. For a map of one
flight, one factor per band scales each photo, so the scale of the map gives the same result.
`map_reflectance_scale_job` in Dagster does this work
([reflectance_scale_batch.py](../ingestion/odm/direct/reflectance_scale_batch.py)). Its config
takes `dataset_ids`, `all_single_flight: true` for each listed published multispectral map
without factors, or `all_scaled: true` for each map that this job scaled before. `limit` bounds
the maps of one run, 4 by default. `dry_run` is true by default, so the run reads only until we
set it to false. For each map the run reads the photo list of the ODM output. Each flight of
the map takes its factors by the rule below. It refuses a map whose flights take different
factors and a map that is not a multispectral orthomosaic, and lists them with their reason. A
map of several flights on days without a panel shot takes the medians in each flight, so one
scale serves it. A map takes the factors of the survey flight whose panel shot is in its photo
list, or within the flight gap of its first or last capture. Other maps take the panel shots of
their day, as a flight in ODM does, else the medians. The run then submits a Kubernetes Job for
each map, at most 4 at once, with 2 CPU, 2 GiB, and disk for three copies of the old COG. The
Job writes `odm_orthophoto.reflectance.cog.tif` and its receipt beside the old COG. It refuses
a key that exists and deletes nothing. The run waits for each Job. Then it points the catalog
record and its STAC item at the new COG, records the factors under
`processing_metadata.reflectance_calibration`, and keeps the old COG as `unscaled_storage_uri`.
The run metadata gives the state of each map. A failed Job or registration fails the run, and
so does a scaled COG without a receipt. A later run follows the Jobs of an earlier run and
registers their maps. The `plan`, `scale`, and `register` commands of
[reflectance_scale.py](../ingestion/odm/direct/reflectance_scale.py) stay as a recovery path. A
map whose flights take different factors needs a rerun.

When the survey gives a scaled map other factors, as a new panel shot or new survey medians do,
`all_scaled: true` scales it again. The plan reads the old COG of the map, not its scaled COG.
The Job writes to the next free name, such as `odm_orthophoto.reflectance-2.cog.tif`, and the
scaled COG of the earlier scale stays. Register points the record at the new COG and lists the
earlier scale under `replaced` in `processing_metadata.reflectance_calibration`. A map whose
factors match the survey stays `scaled`.

A map whose ODM run applied factors holds the factor file of that run. The scale keeps each
band that a panel shot or its day gave, and gives each band that took the survey median the
factor of its day, else the median of now. When the flights of a map take different factors of
their day, the map needs a rerun. The Job multiplies the published COG by the new factor over
the factor of the run, as ODM multiplies each photo by one factor in a band and blends them.
The record keeps the absolute factors in `factors`, the multiplier in `scale`, and the factors
of the run in `odm_factors`. The rows check compares the two COGs by `scale`. A map whose
flights took different factors in a band stays `calibrated` and needs a rerun.
`all_single_flight: true` finds these maps, as they have no `reflectance_calibration` yet.

Both paths lower NDVI, as the NIR factor is about 0.79 times the red factor. With the medians,
an NDVI of 0.80 becomes 0.75 and an NDVI of 0.30 becomes 0.19. That is the calibration, not a
fault.

`map_reflectance_verify_job` in Dagster checks that the medians cause nothing unexpected
([reflectance_verify.py](../ingestion/odm/direct/reflectance_verify.py)). Its config takes the
scaled maps in `dataset_ids`, or `all_scaled: true`, the neighbouring flights in `seam_pairs`,
and `loo`, true by default. The block outlines come from the `vineyard_block` boundaries of the
live PostGIS catalog, as in the orthophoto review. A flag or a read error fails the run. The
same checks stay as commands for a recovery run.

- `loo` takes each of the 11 flights with a panel, and sets the medians of the other flights
  against its own factors, in each band that its panel gives. The largest error is G 9.7%, R
  10.6%, RE 14.1%, and NIR 11.6%. The root mean square is 6% to 7%. The NIR and red errors
  partly cancel in NDVI. The largest NDVI error is 0.027 at NDVI 0.3 and 0.011 at NDVI 0.8,
  both for Big 3. So a flight without a panel lands within about 15% of its true scale in each
  band.
- `seams` reads two maps of neighbouring flights of one block, before the factors. On their
  overlap it gives the step between the flights in each band and in NDVI, before and after the
  factors of each flight. In a map of both flights ODM blends their photos, so that step shows
  at the seam. A band whose step grows past the larger of its step before and 3% flags the
  pair.
- `rows` reads each block under a scaled map, before and after the scale. It reads full pixels,
  never an overview, as the overviews of an old COG can come from another method than those of
  its scaled COG. A block side of at most 2,048 pixels reads whole, and a longer side reads 4
  windows of 512 pixels. Over the vine canopy, the top 40% of the block by NDVI, each band
  median must change by its factor within 2%. NDVI must match the NDVI that the factors predict
  within 0.01, with a rank correlation of 0.98 or more to the NDVI before. An exact scale keeps
  the order of NDVI, so its rank correlation is 1. A block with fewer than 200 canopy pixels is
  left out.

`seams` and `rows` wait on the first maps of the new image and the first scaled maps.

## Validation and limits

Check reconstructed capture positions, spatial gaps, band alignment, reprojection errors, and
geometry before concluding that a setting improved quality. Examine the actual mosaic and its
surface model. Nonempty pixels alone do not establish accuracy.

Absolute accuracy requires suitable position measurements and independent checkpoints. Inspect
RTK status, position uncertainty, GCPs, and checkpoints before making an accuracy claim. More
memory cannot recover missing overlap or correct bad position measurements.

The September 25
[position evidence audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_RTK_GCP_AUDIT.md)
matched all RGB source filenames in four saved June products. The source headers include 144
RTK float solutions in the June 1 and June 8 Big 2 products. Their saved ODM reports have no
GCPs, and no independent checkpoint result was available. Do not infer absolute accuracy from
RTK header status. The audit defines how fixed, float, unknown, and correction-age evidence
affects visual publication and accuracy claims.

Future direct-ODM products include a selected-source `source_rtk_summary` in public processing
metadata when their preflight evidence passes. The preflight reads bounded native XMP headers
and binds the summary to its source-byte manifest. A missing or changed summary holds new
direct-batch registration. RTK solution status and correction age stay in the source summary.
Fixed, float, and unknown solutions can proceed when the other quality checks pass. RTK status
and correction age alone do not require source-position approval. Registration accepts verified
older reports and applies the current review policy without changing their bytes or hashes. An
observed position conflict keeps the hold. Fixed and float counts describe source reports, not
measured ground error. Live product checks remain open in `TODO.md`.

The July 27 H4 experiment found that ultra feature extraction reconstructed fewer positions.
More features and more matching neighbors also failed to produce a publishable improvement. The
high point-cloud rerun retained the same 59 of 67 positions. Its fixed-grid gaps fell from
10.08% to 9.07%, but eastern gaps and wavy rows remained. Shot parameters also changed, so this
is a whole-run comparison, not an isolated causal estimate for point-cloud quality. Keep the
published H4 mosaic unchanged. Keep high feature quality as the baseline. Test higher settings
against it on representative RGB and multispectral captures before adopting them globally.

A September 25
[band alignment screen](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_BAND_ALIGNMENT_REVIEW.md)
measured local matches between spectral bands in the June 17 joint and June 1 Big 2 COGs.
Red–Green and Red–RedEdge matched in the sampled windows. Several NIR windows remained
inconclusive, and the two products used different captures. This screen does not establish
whole-product alignment or an ODM setting improvement.

Jobs already processing retain their recorded settings. New jobs use this policy after the
controller reload. Track older outputs for comparison and selective reprocessing. The new
defaults are configured and tested as commands. Their image-quality improvement still requires
completed comparisons. The COG Job checks dimensions and band count after conversion.
Registration checks public range access, TiTiler metadata, the WGS84 footprint, and measured
valid pixels inside assigned live boundaries. The
[COG coverage screen](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ODM_COG_COVERAGE_GATE.md)
holds products with less than 90% sampled boundary coverage (99% until December 23, 2026). It
is deployed but still needs an admitted-job check, and it does not measure row geometry or
cross-band alignment. These checks remain open in `TODO.md`.

A set that maps part of its block can never reach the floor, and nor can a rerun of it. So
since December 24, 2026 a rerun entry, one with `published_map`, is held to the map that it
replaces. The review measures the old COG with the same code, grid, and live boundaries. Each
boundary needs the old fraction less 5% of it, or the floor when that is lower. The tolerance
is relative, so a rerun of a set that maps 2.5% of its block still fails at half of that. A
survey product keeps its own rule, and a first product keeps the floor. The report records the
old measurement as `replaced_map`, and each new measurement has `replaced_valid_fraction` and
`required_valid_fraction`. When the old COG does not read, a rerun under the floor waits as
`cog_replaced_map_read_error` and does not fail.

We measured the 5% on December 24. Grids of 1024 to 3072 cells moved the fractions of four real
COGs by at most 0.2%. The rest allows for shots that a rerun leaves out, such as the 6 of 107
captures that the home-shot step leaves out of H2 2025-08-28 `_003`. The two finished reruns of
partial sets covered more than their old maps.

| Set               | Old map | Rerun  | Needed |
| ----------------- | ------- | ------ | ------ |
| H5 2025-12-16 010 | 0.1997  | 0.2800 | 0.1897 |
| Cd 2025-12-17 015 | 0.0218  | 0.0244 | 0.0207 |

The rerun entries that the floor failed go back to registration through
`map_direct_odm_requeue_publication_job` ([SCALEODM.md](SCALEODM.md#rerun-a-published-set)).

After a COG Job succeeds, the batch submits an orthophoto review Job
(`ingestion/odm/direct/orthophoto_quality_review.py`). It writes `*.quality-review.json` next
to the COG. It counts enclosed holes inside each live vineyard block and reports holes outside
the blocks apart. For each block it looks up a reference map in the catalog. That is the
published orthophoto of the same modality, closest in capture date but from another date, that
covers half the block or more, and that a review qualified for that block. A map of another
season can break the co-registration. On December 24, 2026, the H5 2025-12-16 `_010` rerun
measured a false 4.9° turn against the newest map, of September 2026, and 0.03° against maps of
December and January.

A map qualifies for a block when our visual review approved it and did not leave out that
block. It also qualifies when its own review is clean and measured that block against a
reference. A map that we rejected is passed over. So is a map with no review, a flagged map,
and a map whose review failed. On December 24, 2026, E 2025-12-13 `_002` flagged a 5.6 m misfit
against a map of October 2025 that no review had checked. So an early map is no baseline until
a review qualifies it. A map on hold, an unlisted map, and a rerun that we have not promoted
are never candidates. The review looks at the 25 closest candidates of each block. It
co-registers the block with the first qualified map, and measures shift, turn, and misfit. It
records which map it used and the review that qualified it (`qualified_by`), or `no_reference`.
It also lists each closer map that it passed over, with the reason (`passed_over`). It flags a
hole over 10 m² in a block, a turn over 1°, or a misfit over 1 m. A shift alone never flags.
The row direction per block is a diagnostic field only.

We record our visual reviews with the Dagster job `map_orthophoto_visual_review_job`. Its run
config gives `reviewed_by`, and for each map its `dataset_id`, `status` `approved` or
`rejected`, and optional `exclude_blocks`, `reviewed_on`, and `note`. The job writes
`*.visual-review.json` next to the COG. The review Job never writes that file. A refused
request does not stop the others, and the run then fails so that we see it.

Publication never waits for the review. If NRP refuses the Job, the entry records
`quality_review: not_submitted` and the reason. The Dagster job
`map_orthophoto_review_backfill_job` runs at 20 minutes past each hour. Each run submits review
Jobs for the published maps that have no result, up to 4 active Jobs by default, and returns.
Its run metadata holds the counts. So a missed review heals itself within the hour, and the
first runs clear the backlog a few Jobs at a time.
`python -m ingestion.odm.direct.orthophoto_quality_backfill` runs the same pass by hand, as a
recovery fallback. Each review Job requests 1 CPU and 2 GiB, and so does the backfill run Pod.
The review reads at 0.1 m from the COG overviews, so its memory follows the ground area of the
map. A test map that claims 4.5 Gpx at 2.5 mm, with its pixels in one 8 cm overview, peaked at
127 MiB. The review runs in production since December 24, 00:03 PT, in Dagster image
`5edfe0f1`. The backfill job starts with the next image rollout.

On September 27, the live Dagster image matched the repository geometry-review, COG-review, and
processor-option files byte for byte. The deployed profile and Job-builder files also match the
repository's 96/192/320 GiB standard tiers and 48-hour deadline. Its RGB options specify high
feature and point-cloud quality, lossless DEFLATE, and `--skip-3dmodel`. The multispectral
options also specify camera radiometric calibration and automatic primary-band selection. The
separate February 8 RGB and spectral trial manifests used their respective options, omitted
`--fast-orthophoto` and `--ignore-gsd`, and requested 0.1 cm orthophoto resolution. Their
effective native resolutions were about 0.717 and 1.217 cm per pixel, respectively. These were
isolated trials, not admitted standard-batch processor Jobs.

The deployed COG-review function read the current Cc boundary and both public February 8 Cc
COGs. RGB passed with 100% sampled valid area; spectral passed with 99.82%. The native-raster,
row, and spectral-window findings are in
[ORIENTATION_SOURCE_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md).
This live function check does not prove the standard controller invoked either publication
gate. The durable September 18 batch still records 50 completed, 3 excluded, and 9 failed
entries, with no active candidate or new standard processor after the gate rollout. Keep the
new-job and same-source quality comparison requirements open.

## Sources

- [ODM dense reconstruction shortcut](https://docs.opendronemap.org/arguments/fast-orthophoto/)
- [ODM point-cloud quality](https://docs.opendronemap.org/arguments/pc-quality/)
- [ODM primary-band selection](https://docs.opendronemap.org/arguments/primary-band/)
- [ODM multispectral calibration](https://docs.opendronemap.org/multispectral/)
- [ODM GSD cap](https://docs.opendronemap.org/arguments/ignore-gsd/)

## Local processing workspace

### Separate-stage local PVC status

The September 20 local PVC probe used `local-storage`. Its claim stayed `Pending`. The
scheduler found no PV to bind on 266 nodes. We removed the probe after the failed check. On
September 28, the class still had no provisioner. It waits for an existing PV. The cluster has
12 other static local classes. This tenant cannot list their PVs to check free space or disk
type.

This tenant can create claims and Pods in `ihv-cenic`. It cannot create or list PVs or create a
StorageClass. An operator must supply an NVMe-backed PV and claim, or a local provisioner. The
operator must name the node and path, check free space, and define cleanup after upload. A
local PV keeps the stage Pods on one node. It cannot move data to another node.

When a claim binds, write known bytes with one Pod. Remove that Pod, then read the same bytes
with a new Pod. Check the mount, NVMe disk, node, and claim state. Check an S3 upload before
deleting the workspace. Then confirm that cleanup clears the local path. Until these checks
pass, ODM uses the single-Pod `emptyDir` flow below.

New direct-ODM approvals use one Pod with sequential download and processor init containers,
then a final upload container. All stages share a disk-backed `emptyDir`. The storage request
is ten times source bytes, with a 64 GiB minimum. CPU and memory follow the existing dataset
profile by default. The scheduler reserves peak resources for the whole Pod lifetime.

An audited approval entry can set `local_workspace_gib` to a whole number of GiB at least as
large as that default. The same budget sets the volume limit and each container's storage
request and limit. Use this field for a bounded retry after a storage failure. Record the
previous limit, observed demand, and available node storage before retrying. An eviction gives
only a lower bound on peak demand. A larger budget does not prove that the retry will fit.

An audited entry can set `local_process_memory_gib` to a whole number of GiB at least as large
as its processing profile. This changes only the processor's memory request and limit. The
download and upload stages keep their smaller memory budgets. Record the failed processor's
limit, sampled memory use, and available node memory before a retry. A sampled peak is a lower
bound when the processor exits between samples. More memory does not prove that the retry will
complete. The processor writes its output to both Pod logs and the workspace log. An ordinary
processor failure retains its exit code for the checkpoint upload stage.

New node-local processor Jobs also stream the same log to
`/odm-diagnostics/local-process-logs/<job-name>/local-process.log` on the
`map-direct-odm-scratch-west-v1` claim. This small shared log survives a lost local workspace.
It does not preserve the raster or make an interrupted upload complete. Historical Jobs retain
their logs on the original `map-direct-odm-scratch` claim.

The small Kubernetes Job `map-local-odm-log-smoke-20260927` verified the mount and log path.
Its writer had both the local workspace and shared claim. Its reader mounted only the shared
claim, found the exact log text, and exited successfully. Both containers and the Job completed
with exit code 0. This verifies cross-container persistence, not survival of a failed node. The
[smoke evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/node-local-odm-log-20260927/evidence.tgz)
has 4,257 bytes and SHA-256 `dabbb8788fddd35219e3d55c4b14a697fd7d4cbb7e270508e2b73a7ae024fa3d`.
S3 readback matched. A second completed Job, `map-local-odm-one-pvc-two-mounts-20260927`,
mounted the same claim read-only for metadata and writable for diagnostics in its writer, then
read the shared log from its reader. Its
[evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/node-local-odm-log-20260927/one-pvc-two-mounts-evidence.tgz)
has 4,485 bytes and SHA-256 `aee04f9dcea2802fa3746c2876e19686de4e42a76bb1c63e2f70c5f988bb61f8`.
S3 readback matched. The same one-volume layout also completed on `igrok-la.cenic.net`; its
[evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/node-local-odm-log-20260927/one-pvc-igrok-evidence.tgz)
has 4,508 bytes and SHA-256 `ffed31f0ea9bc55909533009270ab2840cecdae1b50c274f5bc2890a311f0fcc`.
S3 readback matched. An earlier trial with two PVC volumes for the same claim stayed in
`PodInitializing` on that node for more than three minutes and was deleted; its events did not
identify a cause. The passing manifest uses one volume with two mounts. The Dagster runtime now
uses this builder through image digest
`sha256:97b0a6b4b02ea071a0cb3ca2d7b9f1fda5d7491b9d730bb7929d0b0b65922e29`. Both Deployments and
the active run launcher reference that digest. The running daemon's builder produced the
one-volume, two-mount manifest, and its source file SHA-256
`c7b8cd8c77cc8442324e5797a8715dc798158d9429546277989d23792d5fe2ce` matched the committed file.
A real processor failure has not yet exercised the shared log path.

The earlier July 24 Ca–Cc metadata cache contains `images.json`, a source hash manifest, and an
orientation review, but no RTK summary or input-family review. It cannot satisfy the current
processor gate. The new full-source preflight Job
`map-odm-metadata-drone-multispectral-20260724-dji-2026-1ef422e6` parsed all 2,400 images from
`DJI_202607241118_012`. The
[submission evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/preflight-submission-evidence.tgz)
has 5,737 bytes and SHA-256 `205673bbd504c0e083dd7999121c339ebfa9b5e0036067c50f71796b3606e456`;
S3 readback matched. The Job failed the current family gate: 480 complete four-band families,
480 paired RGB JPGs, no incomplete families, and no non-nadir photos. The
[failure evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/full-metadata-failure-evidence.tgz)
has 333,616 bytes and SHA-256
`ef7d8763e6b99873008fe05bc3874270c08246cdbb46ccb02374492e7f5235cf`. It contains the Job, Pod,
logs, cache, source hashes, family and orientation reviews, and RTK summary. S3 readback
matched.

A reviewed
[four-band approval copy](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/four-band-approval.json)
(SHA-256 `816e074c1bf35cf08e5e644d5972b5542ed0fa9b50f1089f0861561448f1cfcf`) selects 1,920
native spectral TIFFs through `m3m_four_band`. It retains the source dataset ID, full
2,400-file count, and original folder. All 480 RGB JPGs stay at source for separate review.
Preflight Job `map-odm-metadata-drone-multispectral-20260724-dji-2026-e21e299c` was submitted
with that selection. Its
[submission evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/four-band-submission-evidence.tgz)
has 5,325 bytes and SHA-256 `1612196da3f5122ced6c3e63791669439e4378898ce14efed13e407280e78fb0`.
S3 readback matched. The Job completed. Its cache and source manifest agree on 1,920 selected
files in 480 complete four-band families. It reports no paired RGB input, incomplete family,
unknown pitch, or non-nadir photo. All 1,920 headers report fixed RTK, with correction ages
from 1.6 to 3.4 seconds. The cache and RTK SHA-256 values match the source manifest. The
[terminal evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/four-band-terminal-evidence.tgz)
has 270,252 bytes and SHA-256
`601566dfc976f0539d1a6d83c818b0b5214c880a0d20529ff7cbf5d7f06c38c0`. S3 readback matched. This
admits a private diagnostic processor for the selected inputs; it does not establish a useful
raster or authorize public publication.

Private processor diagnostic Job
`map-odm-diagnostic-drone-multispectral-20260724-dji-20-57287492` was submitted with the same
four-band approval copy and successful metadata preflight. It runs on
`proc-02.ts.fresnostate.edu`, retains its processor log on the shared scratch claim, and sends
any output or checkpoint to
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/direct-odm-diagnostics/map-odm-diagnostic-drone-multispectral-20260724-dji-20-57287492/`.
Its
[submission evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/diagnostic-submission-evidence.tgz)
has 31,365 bytes and SHA-256
`2f7333f71491d93fc8d06400667f3817d83bdefb599ae15e45e018b3b8e6b601`; S3 readback matched. The
Job completed on September 28 at 05:07:51 UTC. Download, process, and upload containers all
exited zero. Upload checked 5,892 matching files with no differences. The private output has
5,892 objects and 129,588,082,478 bytes. Its four-band orthophoto is 14,305,209,528 bytes; the
fifth band is alpha. The geometry guard passed, with one reconstructed component and 462 of 480
camera positions reconstructed. The report gives a 0.552-pixel reprojection error. The old lost
Pod has no retained cause evidence, so this successful run does not explain that failure.

The
[terminal evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/diagnostic-terminal-evidence-20260928.tgz)
has 490,322 bytes and SHA-256
`ed15ceebdeefd530634a23722c9bb04cc32d40d3783e6be2eba41205070bbe14`; S3 readback matched. It
includes the Job, Pod, processor log, upload log, object listing, report statistics, and raster
sample. An EPSG:32610 alpha check found valid pixels at 12 of 12 sampled Ca sites and 12 of 12
sampled Cc sites. The full 20 m Cb grid had valid alpha at 39 of 41 sites. Empty sites were at
(509471.739, 4256887.902) and (509511.739, 4256887.902) in UTM metres. The Ca and Cc checks
were partial samples. Full boundary coverage, gap geometry, and band alignment remain open.
Keep the output private until these checks pass.

A
[denser Cb review](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-diagnostic-20260927/cb-gap-review-20260928.tgz)
has 67,886 bytes and SHA-256
`c2ec9ac96cef705737ff409f3a317e89195e3c10345d063c6a0f9c7dc9b22e96`; S3 readback matched. A 10 m
grid found valid alpha at 160 of 170 Cb sites (94.1%). ODM reconstructed 462 of 480 Green
camera positions. Nine of the ten empty grid sites are closest to source positions among the 18
it omitted. This links the gap to the omitted shots but does not prove why they were omitted or
whether their recovery would fill the gap. Review their image matches and measure the native
boundary mask before any repair or publication.

A September 28 read-only follow-up compared the 480 selected Green filenames with the 462
reconstructed shots. OpenSfM's failure report lists 15 of the 18 omitted images. The other
three are `0417`, `0440`, and `0444`. Each appears in 17–27 candidate match log entries, but
none has a successful pair. Their largest logged robust match counts are 11, 12, and 10.

Several of the other 15 have successful pair matches yet lack final camera positions. This
reconciles the counts. It does not prove why the 15 failed reconstruction or that adding any
shot would fill the raster.

The private 14,305,209,528-byte TIFF was still S3 version `gaRRTx75B58D8UuVR57v3-EU2LGD8t3`
during the screen. The screen placed points at most 2 m apart along each outer boundary and
moved them 1 m inside the vineyard polygon. It used a smaller inward offset at thin bends.
Native alpha was absent at 40 of 494 Ca points, 28 of 462 Cb points, and 67 of 420 Cc points.
Some misses form runs of 7–11 points. This extends the Cb interior gap evidence to the other
block edges. It is a perimeter sample, not a full native-pixel boundary count.

One 1,024 × 1,024 native-pixel interior window per block had full alpha and finite values in
Red, Green, NIR, and RedEdge. Local Red-to-other-band SIFT fits had 74–572 inliers per pair.
Their median matched-feature distances ranged from 0.008 to 0.027 m.

Small negative band values also occurred in the windows. These local matches do not validate
all rows, source-to-raster band placement, or radiometric quality. Keep the diagnostic raster
private. Count the full native mask, inspect the edge and interior gaps, and compare bands with
native source images before any repair or publication.

The
[native screen evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-cacc-native-screen-20260928/review-evidence.tgz)
has 579,304 bytes and SHA-256
`ea7c16c6a42de978d4af68caf1f535cdff540f01060227da104458d10b4f108e`. Exact S3 readback passed.
It includes the boundary geometry, sample points, raster values, scripts, omitted-camera match
summary, processor log, and the reviewed source records.

Upload verifies remote bytes before local cleanup. Ordinary processor errors upload a separate
checkpoint and fail the Job. OOM, eviction, deadlines, or node loss can prevent that upload.
Explicit local retries download sources again. Existing CephFS executions keep their original
workspace and state transitions.

The September 20 pilot uses 141 approved RGB images from `DJI_202603251213_005`. Its workspace
mounted a local XFS device on `node-2-1.sdsc.optiputer.net`. This proves local storage use, but
does not independently establish the physical drive type. Evidence is in
`tmp/odm-local-scratch-20260920/`.

This follows the
[NRP High I/O Jobs guide](https://nrp.ai/documentation/userdocs/running/io-jobs/).

## Output storage

Raw capture sets belong under `IHV/SORTED/<set path>`. Processing products belong under
`IHV/PUBLISHED/<set path>`. Both trees use the same boundary directory aliases, date, camera,
and set names. For example, use `BLOCKS/B-North` for storage and `B North` for display. ODM
workspaces use `derivatives/odm` beneath the published set. A failed processor keeps its
workspace under `derivatives/odm-checkpoints/<job>` in that set. The web COG uses
`odm_orthophoto.cog.tif` beneath that same set.
[ingestion/storage/media_storage_paths.py](../ingestion/storage/media_storage_paths.py) owns
this layout.

The September 21 migration completed. The catalog and pipeline use the matching raw and
published set paths. The Studio has 60 raw sets in matching folders on each volume and 44
output folders under `PUBLISHED` on its external volume. Upload, bisync, and checksum schedules
are restored. Retired Nextcloud folder syncs remain paused. The old S3 keys were retired after
identity and reference checks, with their original object versions retained. See `map/TODO.md`
and `tmp/storage-layout-20260921/` for the verification record.
