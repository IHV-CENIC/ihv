# July 27 Big-route geometry review

The published July 27 combined Big 1–4 orthomosaic has valid raster pixels across most route
boundaries. Its image geometry fails review near the join of `DJI_202607271233_002` and
`DJI_202607271308_003`. Rows in a 120 m Red-band window bend and tear around UTM zone 10N
`(508780, 4257228)`. The same mapped area has stable building, road, tree, and row shapes in
the July 20, August 4, August 11, and August 17 COGs. The visual difference does not identify
which processing step caused the defect.

The retained ODM `odm_orthophoto.tif` has the same geotransform as the public COG. A direct
GDAL window read shows the same torn rows in that source TIFF. The COG conversion did not
introduce the visible shape defect. The source TIFF is 19,281,234,414 bytes and its public ETag
is `"ecd8be833d23ae98811604da5efecc27-3678"`.

## Ten source joins

The current approval names five published Big-route groups, with three physical captures in
each. For each adjacent source pair, the saved MRK points identified its nearest two flight
positions. Their distances range from 0.469 to 7.113 m. A 120 m square Red-band window was read
from each public COG at those ten positions. Valid alpha covers 93.32–100% of the sampled
windows. The July 27 second join shows a clear row distortion. The other nine windows do not
show an equally clear defect at this scale; that visual screen does not establish precise
cross-source registration.

A 500 m square phase-correlation screen around the July 27 join compared each published date
with August 11 on the same 0.5 m grid. The July 20, August 4, and August 17 responses were
0.62918, 0.63868, and 0.59036. July 27 gave 0.00415. The weak July 27 response means the screen
found no reliable single translation. Its reported shift must **not** be treated as a measured
offset. The paired date images show a larger shape difference, not merely a shifted image.

## ODM camera evidence

The retained ODM statistics report `components: 1`. It reconstructed 1,927 of 1,937 selected
Green camera shots. Its average GPS error is 26.104 m and its horizontal CE90 is 44.871 m. The
same fields for the other published combined groups are:

| Capture date | Average GPS error (m) | Horizontal CE90 (m) |
| ------------ | --------------------: | ------------------: |
| July 20      |                 0.268 |               0.434 |
| July 27      |                26.104 |              44.871 |
| August 4     |                 0.874 |               1.369 |
| August 11    |                 0.350 |               0.536 |
| August 17    |                 3.648 |               5.077 |

The July 27 ODM run requested `gps_accuracy: 3` and did not force GPS positions. We joined all
1,927 reconstructed shots to the source folder and input photo GPS. The table measures the
horizontal distance between each input geotag and ODM's optimized camera position. It is a
reconstruction consistency check, not surveyed absolute accuracy.

| Source suffix | Shots | Median distance (m) | 90th percentile (m) | Over 10 m | Maximum (m) |
| ------------- | ----: | ------------------: | ------------------: | --------: | ----------: |
| `1158_001`    |   684 |               0.678 |              32.928 |       182 |      55.489 |
| `1233_002`    |   728 |              24.945 |              44.573 |       594 |      77.190 |
| `1308_003`    |   515 |               6.744 |             227.359 |       235 |     490.950 |

The large differences span all three sources. The worst five cameras in `1308_003` occur in a
short sequence around 13:22 and differ from their input GPS by 462–491 m. These values, the
weak cross-date match, and the visible torn rows support a reconstruction geometry failure.
They do not prove whether false feature matches, input geotags, camera calibration, or another
step caused it.

## Saved match graph and camera continuity

The OpenSfM view graph contains 1,937 images and 55,769 shared-track edges. It has two
connected image groups: 1,472 and 465. The 465-image group contains only early `1158_001`
shots. The larger group contains all `1233_002` and `1308_003` shots and the later `1158_001`
shots. The visible Big 2–3 to Big 3–4 join defect lies within that larger group, so the early
disconnected group alone does not explain it. The OpenSfM reconstruction report records four
bootstrap groups of 1,458, 465, 2, and 2 images. Those report groups and ODM's `components: 1`
field have different meanings; do not infer a single connected match graph from the ODM field.

For the 515 reconstructed `1308_003` Green shots, compare each adjacent filename-time pair's
source-photo GPS separation with its optimized camera separation. Nineteen of 514 pairs have an
optimized separation more than 200 m above the GPS separation. The largest three are:

| Adjacent capture times | Source GPS (m) | Optimized (m) | Shared tracks |
| ---------------------- | -------------: | ------------: | ------------: |
| 13:26:00–13:26:03      |         23.505 |       458.329 |         1,594 |
| 13:25:55–13:25:57      |         23.785 |       452.586 |         1,482 |
| 13:23:59–13:24:01      |         22.920 |       446.662 |         1,275 |

These adjacent frames retain many shared feature tracks despite jumps of hundreds of metres in
the final camera positions. The contradiction is stronger evidence of failed camera geometry
than the aggregate GPS-error number alone. It does not identify whether matching, track
construction, alignment, bundle adjustment, or input metadata caused the failure. Do not tune
one setting or rerun the entire combined job on that evidence alone. A bounded trial should
first isolate the late `1308_003` segment and compare its input track graph, optimized camera
path, and native-image overlap at these named pairs. Keep the trial output separate from the
public product.

## Native overlap at a displaced camera

Four current sorted Green TIFFs from `1308_003` were checked against their exact S3 object
identities. The worst adjacent pair, 0387–0388, has source geotags 23.505 m apart. The saved
ODM camera centers are 458.329 m apart: frame 0387 is 0.333 m from its geotag, while frame 0388
is 446.335 m away. A nearby pair, 0393–0394, has source and optimized separations of 23.553 and
23.875 m. Its two cameras are within 0.449 m of their source geotags.

An independent OpenCV SIFT check on the native Green images used a 0.7 match ratio and 5-pixel
homography RANSAC threshold. The 16-bit images were stretched from their first to 99th
percentiles for this check. The results are:

| Adjacent pair | Ratio matches | Homography inliers | Median inlier error | Estimated planar overlap |
| ------------- | ------------: | -----------------: | ------------------: | -----------------------: |
| 0387–0388     |         3,428 |              3,091 |             1.72 px |                    70.5% |
| 0393–0394     |         7,313 |              4,803 |             1.34 px |                    75.1% |

The 0387–0388 inliers span convex hulls covering 41.1% and 42.2% of the two full image
rectangles. The sampled matches show vineyard rows and distinct nearby ground features. This
supports substantial source-image overlap for that pair. The homography is a local planar
estimate; it does not model terrain relief or prove correct final map geometry. The observed
446 m camera-to-geotag difference remains a reconstruction fault to isolate. Focus the next
bounded trial on the late `1308_003` pose jumps and compare its native pair geometry with the
saved reconstruction before considering a replacement. Keep the public hold.

The
[native-pair evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-native-pair-20260925/evidence.tgz)
has SHA-256 `db54a13639536dae2c80bda3b9f42f147411422622423f7f3d421e8733a74e8c`. It contains the
four exact TIFFs, source object identities, saved ODM image and shot reports, scripts, results,
and sampled match sheets. S3 readback and a fresh archive replay matched.

## Bounded source-only trial

Job `map-odm-july27-1308-opensfm-20260925` started on September 25 with UID
`3cb21be0-2624-456f-90f0-763bc18f9fd2`. It selects capture indexes 0350–0420 from the sorted
`1308_003` source: 71 complete RGB and four-band families, or 355 images totaling 3,563,208,704
bytes. The current sorted folder matches the saved acceptance inventory by relative name and
size. All selected S3 sizes, ETags, and modification times matched again before Job creation.
The selected filename list has SHA-256
`813d4cc9f97ecca1bd6ab01e7b81d34ad8507596c0dc3fbf982beb00fa6ff1dc`.

The Job uses the pinned ODM 3.6.2 image and current multispectral options, with
`--end-with opensfm`. It reserves 8 CPU, 96 GiB memory, and a 64 GiB local workspace. The
download stage checks its 355 exact filenames and compares downloaded bytes with the current S3
objects. A successful OpenSfM result goes only to the source's
`derivatives/odm-trials/map-odm-july27-1308-opensfm-20260925/` prefix; a failed processor uses
the matching `odm-checkpoints/` prefix. Both were empty before launch. This trial cannot
register a COG or change the held combined catalog item. Inspect reconstructed shot count,
camera path, and the 0387–0388 pair before selecting another reconstruction or publication.

The
[trial preflight archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1308-opensfm-trial-20260925/preflight.tgz)
has SHA-256 `ff2390bdf64d2ceefe48ae2635acbf6bd7baea50878360cd978fe5f18dbfc3cf`. It contains the
exact source selection, object listing, builder, entry, submitted Job, and launch IDs. S3
readback matched. The first Job was later suspended before download.

The first Pod, `map-odm-july27-1308-opensfm-20260925-mxm55`, never started its download
container. On `hcc-nrp-shor-c6013.unl.edu`, two pulls of `rclone/rclone:1.75.0` failed with
`context canceled`. The Job is suspended. A new, separate Job,
`map-odm-july27-1308-opensfm-r2-20260925` (UID `13eda79e-1456-434e-8e3f-c99d472ec3a5`),
excludes that node. Before launch, all 355 selected S3 objects still matched their saved sizes,
ETags, and modification times, and the new trial and checkpoint prefixes were empty. Its Pod,
`map-odm-july27-1308-opensfm-r2-20260925-cslbc`, landed on `rci-nrp-gpu-05.sdsu.edu`. It pulled
both images, downloaded and checked all 355 images, and started ODM's OpenSfM stage. Its output
remains separate from the combined product.

The
[retry preflight archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1308-opensfm-r2-20260925/preflight.tgz)
has SHA-256 `f68ae29759f821fd181049aec432166eae2d9b5e04aea0fa9adb3a415b2ddc7a`. It contains
both Job identities, the failed Pod and events, the selected S3 inventory, and the retry
manifest. S3 readback matched.

## Isolated reconstruction result

The retry Job completed with Pod `map-odm-july27-1308-opensfm-r2-20260925-cslbc` (UID
`ac2b73f9-bb88-48c9-9d89-ed1e7207f671`). Its uploader compared downloaded bytes for all 823
output objects against S3 and found no differences. The separate trial prefix contains
6,005,531,875 bytes, including derived undistorted images. It has no root-level raw `images/`
copy. Its checkpoint prefix is empty. The uploaded `opensfm/reconstruction.json` and
`opensfm/stats/stats.json` match the copies read from the running Pod. Their SHA-256 values are
`55fc6acf6a9fe46f13a525bdfab0924be928f417d595a63c425f181e222f04e8` and
`4af91589c99be1cfa338fa36c024e6976020fed1f92a909d2be3cdd4b7aa4fc2`. The reconstruction object
has S3 version `O72coMYUx8ceNIQOB4qQOJ0g1E-QnHK`.

OpenSfM reconstructed all 71 selected Green shots in one component. Its mean reprojection error
is 0.494 pixels, and its mean GPS error is 0.135 m. For the same 70 adjacent pairs, the held
combined reconstruction has nine horizontal camera gaps more than 200 m beyond the source GPS
gap; the isolated trial has none. The largest trial excess is 0.355 m. At frames 0387–0388, the
source GPS gap is 23.505 m, the held combined camera gap is 458.329 m, and the trial camera gap
is 23.424 m. The isolated source supports a continuous camera path. This does not yet identify
which wider-group reconstruction choice caused the combined geometry defect or prove a
replacement mosaic's optical quality.

The
[trial review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1308-opensfm-r2-20260925/review.tgz)
has SHA-256 `62356247904286ac955c8fdcefdbfce5cd41b2214cabc55ef74ac23ed2e480ef`. S3 readback
matched. It contains the trial reconstruction, exact selected names and source GPS, held camera
positions, OpenSfM stats, comparison scripts, and replay instructions. Keep the combined raster
held. Test the interaction between the three source groups before a new full mosaic and compare
any candidate at fixed landmarks and across all four route boundaries before publication.

## Full `1308_003` source diagnostic

A replay of the saved camera reports fails the 0387–0388 continuity check for the held mosaic.
The source GPS gap is 23.505 m, but the held cameras are 458.329 m apart. The same check passes
for the isolated 71-frame trial, whose cameras are 23.424 m apart. This is a fast check of the
saved outputs. It does not identify which input or processing step caused the failure.

The held and isolated ODM options differ in source scope, maximum concurrency, and the stop
stage. The held run used 32 concurrent workers and continued through postprocessing. The
isolated run used eight workers and stopped after OpenSfM. Both used `gps_accuracy: 3`, left
`force_gps` off, and used the same quality and radiometric options. A full-source trial can
test whether the late segment stays continuous when all `1308_003` photos are present.

On September 27, a new isolated Job, `map-odm-july27-1308-full-opensfm-20260927` (UID
`bcbcc9d4-b2d4-4acb-bfee-bac32893288c`), began a full-source OpenSfM trial. The sorted
`1308_003` folder has 517 complete five-image families. The Job selects all 2,585 images,
totaling 25,541,169,152 bytes. A fresh S3 listing matched every selected name, size, ETag, and
modification time before launch. The output goes only to the source's separate
`derivatives/odm-trials/map-odm-july27-1308-full-opensfm-20260927/` prefix. The failure
checkpoint prefix was empty before launch. The Job stops after OpenSfM, checks downloaded
bytes, and cannot register a COG or change the held catalog item. Its default profile requests
32 CPUs, 320 GiB memory, and 238 GiB local workspace. The Pod ran on
`node-2-9.sdsc.optiputer.net`. Its transfer check found 2,585 matching files and no
differences. The Job completed at 18:27 UTC on September 27, including its upload and S3 check.

The
[full-source trial preflight](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1308-full-opensfm-20260927/preflight.tgz)
has SHA-256 `638e0d8b32ce4add90c9aaba29c47bcada79e12686d8712935866c4f49db5e0a`. S3 readback
matched. The
[launch readback](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1308-full-opensfm-20260927/launch.tgz)
has SHA-256 `b518059fd36d241e3cfeadef75a3cacb9ed8abe97ea4d524e88a933d4a4d768d`. It records the
unsuspended Job, Pod identity, completed byte check, and running process container. S3 readback
matched.

The uploaded `opensfm/reconstruction.json` (199,631,169 bytes; SHA-256
`cec91b6e630e42326230452cdc35c300582e17f470d784af95de7b56fec33e4d`) and `images.json`
(3,133,539 bytes; SHA-256 `21dfc1dc3ecf4be2819357b229da7fa5292427e0880d3223f9a0ef2c54dbfd9a`)
were read back from the isolated trial prefix. OpenSfM produced one component with all 517
Green shots. All 516 adjacent source-time pairs are present in that component. Comparing
horizontal camera-center separation with source GPS separation gives a 0.035 m median absolute
difference and 0.267 m 95th percentile. No pair has over 100 m excess separation; the largest
excess is 0.685 m. The held 0387–0388 break instead has 23.505 m source separation and 458.329
m camera separation. In the full-source trial, the same pair is 23.505 m versus 23.357 m;
0393–0394 is 23.553 m versus 23.584 m. The full `1308_003` source therefore does not reproduce
the held camera discontinuity. This points to an interaction with the wider input or processing
path, but does not isolate its cause or establish raster quality.

Next stage a bounded OpenSfM trial with `1233_002` plus `1308_003`, retaining the same source
identities and an isolated output prefix. Compare both source tracks and the cross-source seam
before deciding whether the third source or processing options require review. Keep the public
quality hold until a replacement raster passes row, band, and boundary checks.

## Two-source OpenSfM trial

On September 27, live S3 listings found 735 complete five-image families in
`IHV/SORTED/UGCS/Big-2+Big-3/2026-07-27/m3m/DJI_202607271233_002` and 517 in
`IHV/SORTED/UGCS/Big-3+Big-4/2026-07-27/m3m/DJI_202607271308_003`. The 6,260 selected native
images total 60,781,080,576 bytes. The two source folders have no colliding image filenames.
Fresh S3 listing matched their names, sizes, ETags, and modification times before the retry;
both success and failure prefixes were empty. Only the five-image families enter the trial,
while each source's four PPK/MRK files remain in its sorted folder.

The first Job identity failed before transfer because embedding all selected filenames in one
shell argument exceeded the operating-system argument limit. Retry `r2` mounted the two lists
from a ConfigMap but landed on a node with less than the guarded 567 GiB of free local disk; it
also stopped before transfer. The active Job is `map-odm-july27-1233-1308-opensfm-20260927-r3`
(UID `2fda7474-c88c-4380-8406-1852e20a7a21`). It mounts the verified ConfigMap lists and limits
scheduling to two nodes probed with 3.1 and 3.8 TiB free on local XFS. Its download container
started on `exp-19-09.sdsc.optiputer.net` at 18:56 UTC. It requests 32 CPUs, 320 GiB memory,
and a 567 GiB local workspace, stops after OpenSfM, and writes only to the `1233_002`
`derivatives/odm-trials/map-odm-july27-1233-1308-opensfm-20260927-r3/` prefix. The uploader
checks its copy and cannot register or replace a public raster. No reconstruction result is
claimed while this Job is active.

The
[two-source preflight archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1233-1308-opensfm-20260927/preflight-r3.tgz)
has SHA-256 `ffe75bb2f017c3c75a8bdf11226eba0cc702064fb59c0d67b6922e103ab936cc`; S3 readback
matched. It contains the complete source inventory, selected filename lists, accepted Job
specification, ConfigMap readback, and node disk probes. Review the within-source pose paths
and cross-source seam after the Job finishes; keep the public quality hold.

The process container finished successfully at 20:25 UTC. The isolated trial produced one
OpenSfM component with 1,245 Green shots: 728 of 735 from `1233_002` and all 517 from
`1308_003`. Seven `1233_002` shots around 12:59–13:01 are missing. Of 723 adjacent `1233_002`
pairs with both shots, the median absolute difference between source GPS step and camera step
is 0.033 m; the 95th percentile is 0.291 m. For all 516 adjacent `1308_003` pairs, those values
are 0.036 and 0.258 m. Neither source has a camera step over 100 m beyond the source GPS step.

At the time boundary, source GPS centers are 2.014 m apart and reconstructed cameras are 1.910
m apart. The held 0387–0388 camera jump of 458.329 m is 23.375 m in this trial, close to its
23.505 m source GPS step. The 0393–0394 step is 23.586 m against 23.553 m in source GPS. These
measurements do not reproduce the held discontinuity.

All 6,260 shared input photo records match the held three-source run exactly. Both OpenSfM
config files have SHA-256 `8267d4abb38c1588efc8d6b298ecb861ad73d75612a549361e2476684fac8b3c`.
The trial adds an OpenSfM stop point; the held run also included `1158_001`. This narrows the
fault to that source, its interaction with the other inputs, or a later processing path. It
does not establish a cause or prove that a replacement raster will be good.

The
[geometry review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1233-1308-opensfm-20260927/geometry-review-r3-v2.tgz)
has SHA-256 `3a5402b16c8795785122f5981470204bfb680d175ba2a17a877868027028f3b0` and passed exact
S3 readback. It contains the camera analysis, source lists, input-photo comparison, configs,
and provenance.

The Job completed at 21:08:35 UTC. Its download, process, and upload containers all exited
zero. The uploader's `rclone check --download` found zero differences across 13,786 files. The
isolated S3 prefix holds 13,786 objects totaling 106,147,845,942 bytes, the same local count
and size measured before cleanup. The
[terminal review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1233-1308-opensfm-20260927/terminal-review-r3.tgz)
has SHA-256 `57c33d0ca03f6a65ae0513cf982de4c270a7c852d06d48ee2fa286ce4a91ba19` and passed exact
S3 readback. It contains the terminal Job and Pod records, upload log, and summary.

The two-source input does not include `1158_001`, which contributed Big 1–2 views to the held
three-source product. Inspect its disconnected early match group and the seven missing
`1233_002` shots before selecting a full-coverage replacement trial. The stable two-source
camera path does not by itself qualify a Big 1–4 raster. Keep the public quality hold until the
replacement passes row shape, band alignment, native valid-pixel coverage, and stable landmark
checks across all four route boundaries.

## Third-source split and missing shots

The held match graph has 685 selected Green images from `1158_001`. Its 465-image isolated
group spans indexes 0002–0466. Index 0001 and indexes 0467–0685 join the larger group with all
`1233_002` and `1308_003` images. The two changes in graph membership coincide with source GPS
steps of 837.928 m in 65 seconds and 866.984 m in 81 seconds. These travel gaps are consistent
with the lack of local feature links. They do not explain the held camera jumps within
`1308_003`.

The held graph has 2,326 shared-track edges between `1158_001` and `1233_002`, and 3,474
between `1233_002` and `1308_003`. It has no direct `1158_001` to `1308_003` edge. The held run
reconstructed all 465 early `1158_001` shots and 219 of its 220 shots in the larger group. Six
of the seven `1233_002` shots missing from the two-source trial are also missing in the held
run. The trial omits 0597 but reconstructs 0619; the held run does the reverse. Each of the
seven has ordinary adjacent source GPS steps of about 24–31 m. Their absence alone does not
account for the 1308 camera jumps.

The
[third-source review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1233-1308-opensfm-20260927/third-source-review-r3.tgz)
has SHA-256 `1b6a5e630097971b859ff71fbc8b1e471629f90757fd40095e7eb1c981f50b02` and passed exact
S3 readback. It contains the source records, graph, shot positions, script, and result. The
next bounded test should add only the 220 `1158_001` shots connected to `1233_002` to the
verified two-source OpenSfM input. Compare its camera path with the stable two-source and held
three-source paths. If it remains stable, inspect the early isolated group and later ODM stages
before selecting a full-coverage reconstruction. Do not claim that the third source caused the
defect from this graph review alone.

## Connected third-source trial

Fresh S3 listings matched the two sources used in the completed trial. The sorted `1158_001`
folder had 685 complete five-image families and four PPK files at launch. It also held 119
suffix copies whose base objects had the same sizes and ETags. The trial excluded those copies
and selected only the 220 native families in the connected match group. The later suffix
cleanup is recorded below. Its three-source input has 1,472 families, 7,360 images, and
71,757,656,064 selected bytes.

Job `map-odm-july27-connected-opensfm-20260927` (UID `a5355dec-78aa-48c7-a39e-cb2b4bc63e0f`)
runs on `exp-19-09.sdsc.optiputer.net`. A fresh XFS probe found 3,306,383,564 KiB free, above
the 669 GiB workspace guard. The suspended Job and selected-file ConfigMap passed live
readback, and both trial prefixes were empty. The
[preflight archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-opensfm-20260927/preflight.tgz)
has SHA-256 `1b37a0728048471b890e093813fee6971eb27d7881acdc57ccba190d3d4c6bf9` and passed exact
S3 readback. The download container started at 21:26:55 UTC. The
[launch archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-opensfm-20260927/launch.tgz)
has SHA-256 `ba77d26357659391b72d4641ac97ccacf4f47ed89f0872e23b48aa672e837d63` and passed exact
S3 readback. This OpenSfM-only Job cannot replace a public raster. Its transfer, processor, and
full upload check have completed. The terminal upload result is recorded below.

### Connected third-source geometry

The processor completed at 23:20:38 UTC. Its final S3 `reconstruction.json` and `images.json`
matched the Pod's SHA-256 values. The reconstruction has one component with 1,465 Green shots.
The seven missing `1233_002` Green shots are the same seven missing from the retained
two-source trial. OpenSfM reports a 0.577 px mean reprojection error.

| Source     | Selected Green shots | Reconstructed | Adjacent pairs over 100 m excess | 95th-percentile adjacent distance error |
| ---------- | -------------------: | ------------: | -------------------------------: | --------------------------------------: |
| `1158_001` |                  220 |           220 |                                0 |                                 0.575 m |
| `1233_002` |                  735 |           728 |                                0 |                                 0.287 m |
| `1308_003` |                  517 |           517 |                                0 |                                 0.245 m |

All reconstructed shots share one component. Among nearest source-GPS pairs within 50 m, the
`1158_001` to `1233_002` seam has 54 same-component pairs with a 0.878 m 95th-percentile
absolute camera-distance error. The `1233_002` to `1308_003` seam has 95 such pairs with a
0.745 m error. The `1308_003` 0387–0388 camera step is 23.358 m, close to its 23.505 m source
GPS step. The held combined model put that camera step at 458.329 m. The new three-source
OpenSfM path does not repeat the held pose jump. It matches the stable isolated and two-source
trials at this stage.

These are source-GPS consistency checks, not independent ground control. Keep the public
quality hold until a replacement raster passes row shape, band alignment, native boundary-pixel
coverage, and stable landmark review. The
[geometry evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-opensfm-20260927/geometry-evidence.tgz)
has SHA-256 `5458d33a269a0af328ad31925b113b9f826fc21cd4aade52b531691d79dd4f48`; exact S3
readback passed. It contains the analysis, selected filenames, source identities, and live Job
snapshot. The complete reconstruction remains at the versioned S3 key recorded in that archive.

### Terminal trial upload

The connected-source Job completed at 00:09:16 UTC on September 28. Its processor and upload
container each exited zero. The uploader copied trial output except the downloaded input
images, then ran a one-way `rclone check --download` on the same selection. The terminal log
reports zero differences and 16,206 matching files. A separate direct S3 listing found 16,206
objects totaling 125,110,571,603 bytes, and the uploaded `local-process.exit` is zero. This
closes the isolated OpenSfM trial and its transfer check. It does not clear the raster quality
hold or prove absolute ground accuracy.

The
[terminal upload evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-opensfm-20260927/terminal-upload-evidence.tgz)
contains the Job and Pod terminal status, upload log, S3 count and bytes, and process exit
readback. Its SHA-256 is `b45fb86eea0101c346869b834001f8811accafd67c7e46ce7fdc51aaaa912ad8`;
exact S3 readback matched.

### Full replacement launch

A fresh S3 listing on September 27 found the same 7,360 selected image names and sizes as the
completed OpenSfM trial: 1,100 from `1158_001`, 3,675 from `1233_002`, and 2,585 from
`1308_003`, totaling 71,757,656,064 bytes. The three source folders have no remaining suffix
copies. Available single-part MD5 hashes match the earlier ETags; most selected objects are
multipart or have no MD5 in this listing. The new Job checks each downloaded source with
`rclone check --download` before processing. The selected-file ConfigMap readback matches the
reviewed lists.

A fresh probe on `exp-19-09.sdsc.optiputer.net` found XFS with 3,306,339,320 KiB free. The
isolated Job `map-odm-july27-connected-full-20260927` (UID
`abfa9ddb-40ac-47b1-bba1-06e31d89c494`) has a guarded 900 GiB workspace, 32 CPUs, 320 GiB
memory, and a 48-hour deadline. Its server-validated, suspended specification passed live
readback. Both its trial and failure checkpoint prefixes were empty. The Job keeps the selected
OpenSfM settings but proceeds through orthophoto output. Its upload requires a nonempty
orthophoto and writes only to an isolated trial or failure prefix. It cannot change the public
catalog.

The Job was unsuspended at 00:32:26 UTC on September 28. Pod
`map-odm-july27-connected-full-20260927-26m79` (UID `ca042f8d-5cdd-4d7c-abf1-c55ede1695c6`)
scheduled on the probed node, and its download container started at 00:33:00 UTC. Transfer,
full processing, upload, and raster review were open at launch. Keep the public quality hold.

The
[full replacement preflight](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-full-20260927/preflight.tgz)
contains current source inventories, selected-file and ConfigMap comparisons, disk probe, empty
prefix check, and the planned and suspended Job specifications. Its SHA-256 is
`f42d0b167da39e3596b7ebeb3ca6f306c1e423d47e9abb4c610e625479efeecf`. The
[launch archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-full-20260927/launch.tgz)
contains the resumed Job and Pod snapshot; its SHA-256 is
`0881bcb0711aa149c72d61d1036ad4cd79e463152b88a69fe0911c581cc8a208`. Exact S3 readback matched
both archives.

The download container completed at 00:38:51 UTC with exit code zero. Its three
`rclone check --download` results found zero differences and 1,100, 3,675, and 2,585 matching
files. A count in the process container also found 7,360 source files. The full ODM processor
started at 00:38:52 UTC. This verifies input transfer, not its output or public quality. The
[source transfer evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-full-20260927/source-transfer.tgz)
contains the complete download log, Pod state, and file count. Its SHA-256 is
`1960c7129827f00f2c9aa2dd6464de490c181b7caf69daad28fb8e5448777957`; exact S3 readback matched.

### Full replacement terminal upload

On September 28, the full Job completed at 06:28:15 UTC. Its download, processor, and upload
containers each exited with code zero. The upload container's downloaded-content check found
17,833 matching files and zero differences. A fresh S3 listing found the same 17,833 objects,
totaling 265,746,213,579 bytes, under the isolated trial prefix. A direct S3 HEAD confirms the
11,404,083,570-byte `odm_orthophoto.tif` at version `tNULHebJGJYpDsYLkNlYZEwPP5GUogK`. This
verifies terminal output transfer, not the raster's row shape, band alignment, valid pixels, or
ground position. Keep the public quality hold.

The
[terminal upload evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-full-20260928/terminal-evidence.tgz)
contains Job and Pod status, processor tail and upload logs, the S3 listing and orthophoto
HEAD, and a checked summary. It has 181,786 bytes and SHA-256
`13b85dc10739d4c6f5d53fb9ff3850a4de2ac73522472af9efc02b4878c0aa71`. Mounted S3 readback
matched.

### Full replacement raster review

We read the exact S3 TIFF on Mac Studio NVMe. It has five Float32 bands: Red, Green, NIR,
RedEdge, and Alpha. Its EPSG:32610 grid has 38.28 mm pixels and measures 38,712 by 38,912
pixels. We counted valid alpha pixels within each Big boundary on that native grid:

| Route boundary | Native pixels inside | Valid pixels | Coverage |
| -------------- | -------------------: | -----------: | -------: |
| Big 1          |           95,841,999 |            0 |   0.000% |
| Big 2          |          251,235,969 |  251,234,528 |  99.999% |
| Big 3          |          129,572,031 |  129,572,031 | 100.000% |
| Big 4          |          163,028,963 |  163,026,124 |  99.998% |

The 1 m sample also found zero Big 1 coverage. The held public raster covered all of Big 1 at
that scale. This trial cannot replace the full route. It used 220 `1158_001` shots. The held
match graph kept those shots apart from the first 465 shots. The trial did not include that
early group. Check its footprint to confirm why Big 1 is absent.

We sampled two 120 m Red windows at the source joins on a fixed 0.2 m grid. The first join has
continuous road and row shapes. The second shows a house, path, trees, and rows without the
held raster's tears. SIFT found 80 of 115 August 11 matches at the first join and 277 of 311 at
the second within 3 px of an affine model. Those matches span 79.7% and 73.4% of the two
windows. At the second join, July 20, August 4, and August 17 gave 163, 547, and 233 matches.
The held July 27 raster gave 17 matches in only 1.1% of that window. These matches test
relative landmark shape. They do not measure ground accuracy.

At the same two windows, Green, NIR, and RedEdge edges shift by at most 0.55 sample pixel (0.11
m) from Red. The phase responses range from 0.416 to 0.862. This local screen does not clear
the full raster's band alignment. The second join window has 94.1% valid alpha. Keep the public
hold. Add Big 1 coverage, then check the next candidate's native coverage, rows, bands, and
landmarks.

The
[raster review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-full-20260928/raster-review-evidence.tgz)
has 19,580,609 bytes and SHA-256
`d5b2475b2b3045943e3d3784ce4636ec524cf688f229164b6ec1ce516a65d7d4`; direct S3 readback matched.
The archive has the source version, boundary and join inputs, pixel counts, images, band
arrays, scripts, and match results. The full TIFF stays at its versioned S3 key.

### Missing Big 1 source footprint

The `1158_001` MRK has 685 indexed camera points. Index 1 is in Big 2. Indexes 2–466 form the
early 465-shot group: 452 camera centers lie inside Big 1, and all 465 are within 30 m of its
boundary. Indexes 467–685 form the late 219-shot group: all 219 centers lie inside Big 2, and
the nearest is 172.5 m from Big 1. Index 1 is 483.6 m from Big 1. Thus the selected 220 shots
do not fly over Big 1, while the omitted early group does.

The saved September 27 source inventory has all five images for each early shot: 2,325 files
and 23,346,876,416 bytes. None entered the connected trial. Its selection includes all five
images for index 1 and each late shot. These checks tie the missing input group to the Big 1
coverage gap. Camera positions do not prove that an early-group orthophoto will have valid
pixels. Recheck live S3 objects before processing the group, then test its raster and any join
with the stable Big 2–4 candidate.

The
[footprint evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-full-20260928/early-footprint-evidence.tgz)
has 1,097,719 bytes and SHA-256
`367fe9aabb15186bc8cd99070fe915ce2b83e919f63d55ecec813d9eddc56708`. Direct S3 readback matched.
It contains the MRK record, boundary data, saved inventory, selected names, script, input
hashes, and counts.

### Isolated early Big 1 trial

On September 28, a live S3 listing matched all 2,325 early source objects against the saved
names, sizes, ETags, and modification times. They total 23,346,876,416 bytes. Their sorted
filename list has SHA-256 `8683f0b2dc9b4edb2ff7b80c1cd6f1e5a1381505ea7adaacdd5d06068984af45`.
The live ConfigMap has that same list. Both isolated output prefixes were empty. A node-local
probe found XFS with 3,220,700,232 KiB free on `exp-19-09.sdsc.optiputer.net`.

Job `map-odm-july27-1158-early-full-20260928` (UID `8e3e2e72-bd40-4390-aa0c-34ea9f6dc66d`)
selects only indexes 0002–0466. It requests 32 CPU, 320 GiB memory, and 330 GiB local scratch.
The Job uses the current full multispectral ODM settings, checks the downloaded source bytes,
and writes only to its isolated trial or failure prefix. It cannot register a public raster.
The server accepted the suspended Job and its live spec matched the planned scripts and
resources. The Job resumed at 09:10:07 UTC. Pod `map-odm-july27-1158-early-full-20260928-2gdd9`
started its download on the probed node at 09:10:58 UTC. Processing, upload, and Big 1 raster
review remain open.

The
[trial preflight](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/preflight.tgz)
has SHA-256 `a2007203f780a13a6eb7fbbb72681af83ca628088a6c2220cad12d0a75df164d`. The
[launch readback](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/launch.tgz)
has SHA-256 `5b8f87c425a28a708237f062894196d0ec4ac944779cf90a7a0e72105f5c794f`. Direct S3
readback matched both archives.

The download container exited zero at 09:12:47 UTC. Its `rclone check --download` found 2,325
matching files and no differences. A count inside the processor container also found 2,325
source files. The full ODM processor started at 09:12:49 UTC. Transfer is complete; processor
exit, upload, and raster quality were reviewed separately below. The
[source transfer evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/source-transfer.tgz)
has SHA-256 `cf11f768f6b7d7c7ad0119bd684bac1311acb14e355ba4bb3fd4d3d8ff109fa6`. Direct S3
readback matched.

The processor exited zero at 10:56:48 UTC and the Job completed at 11:17:44 UTC. The output
`rclone check --download` found 5,722 matching files and zero differences. A fresh S3 listing
found the same 5,722 objects, totaling 82,396,381,067 bytes. The raw orthophoto has
2,850,983,042 bytes at version `3iwELl2R5vMRVJskRPDu92dMIyWm5vA`. The OpenSfM report has one
component and reconstructed all 465 early shots; it reports source GPS and no GCP. These
results verify this isolated run and its upload, not a full-route replacement. The
[terminal evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/terminal-evidence.tgz)
has 206,451 bytes and SHA-256
`2b0100e89d0f69ffb80c6962c372457f95e9c97f6d56a42b18cf636d4de9ef76`. Exact S3 readback matched.

The early orthophoto has five Float32 bands: Red, Green, NIR, RedEdge, and Alpha. Its
EPSG:32610 grid has about 46.13 mm pixels and measures 21,081 by 15,194 pixels. On this native
grid, all 121,702,348 pixels inside the exact Big 1 boundary have valid alpha. No boundary
pixel falls outside the raster. This confirms that the omitted early source covers Big 1 in
isolation.

We aligned the held Big 2–4 trial's alpha to the early raster's native grid and scanned their
entire shared geographic bounding rectangle. The early raster has 104,045,095 valid pixels in
that rectangle and the held raster has 20,126,926, but they have **zero shared valid pixels**.
Five sample windows containing pixels from both rasters show separated edges; their
within-window nearest-edge distances range from 27.09 to 36.63 m. These samples do not
establish the global minimum gap. The zero-overlap result prevents a same-ground landmark,
row-continuity, or band alignment check at the Big 1–2 join. The isolated rasters cannot be
spliced into an accepted replacement. Keep the public hold and seek original coverage or a
verified bridge across that gap before another full-route candidate. Any bridge must also avoid
the held camera pose jump. The
[raster review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/raster-review-evidence.tgz)
has 484,957 bytes and SHA-256
`cb7927396b1671396eeb5374784f01f0ed06e5ab6bd669e66496b8ff8190d83d`. Exact S3 readback matched.
The full TIFF stays at its versioned S3 key.

### Big 1–2 source bridge screen

The reviewed July 27 mission inventory has four M3M source captures. The early 465-shot group
in `1158_001` is closest to a later `1158_001` camera at 175.07 m, to `1233_002` at 179.23 m,
to `1308_003` at 150.43 m, and to the H4 `1353_004` capture at 349.71 m. These are source
camera-center distances, not image-footprint or ground-accuracy measurements. The held full
OpenSfM run proposed 569 early-to-connected image pairs among 17,459 proposals, but none of its
55,769 shared-track edges joins the early group to the connected group. Its graph has a
465-shot early component and a separate 1,472-shot connected component.

We downloaded six exact, versioned native Green frames and checked three of the closest
cross-group pairs. A nearby early-group control pair had 1,312 ratio-test matches and 1,053
RANSAC inliers. The cross-group pairs had seven, four, and four ratio-test matches, with only
four fitted inliers each. Four points suffice to fit a homography, so those fits do not verify
shared ground. Visual inspection likewise found no convincing common landmarks in these
samples. This sample does not rule out every possible raw-frame link, but the complete saved
match graph and the zero-overlap orthophotos give no verified bridge in the current same-day
sources. Do not start another full ODM run on an assumed connection or splice the two rasters.

The
[source bridge review](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/source-bridge-review.tgz)
has 4,173,047 bytes and SHA-256
`17625428c1af9629563e4b6c871da50bb67b82e2ef9534c35933db7eeb89d797`. Exact S3 readback matched.
It contains source identities, the saved match graph, selected-name lists, screen scripts,
results, and sample images. The versioned native frames remain at their source keys. The next
decision is whether independent position evidence can qualify a single July 27 product with
separate valid regions or whether Big 1 and Big 2–4 must stay separate. A future capture would
have a different capture date and cannot fill a July 27 same-day gap.

### Disjoint product position screen

The current Big 1 and Big 2 route polygons have no shared area. On a 1 m EPSG:32610 grid, their
closest occupied pixel centers are 171.92 m apart. The two trial raster edges are about 27–37 m
apart in the five sampled gap windows. Thus the observed no-data strip falls between the
assigned Big 1 and Big 2 boundaries. The native checks above already found full Big 1 coverage
in the early trial and nearly full Big 2–4 coverage in the connected trial. A single product
with separate valid regions is therefore a testable option; these checks do not yet qualify a
composite raster.

We compared two 100 m road/building windows in each July 27 trial with the independent August
11 public COG on the same 0.2 m grid. SIFT and RANSAC retained 1,113 and 132 matches in the
early trial, and 840 and 535 in the connected trial. Their inlier hulls cover 78–94% of each
window. The four median offsets against August 11 range from 0.06 to 0.30 m in magnitude; the
largest difference between an early and connected window's offsets is 0.32 m. Visual inspection
confirms the same roads and buildings. This supports sampled **relative visual placement**.
August 11 is not surveyed control, vegetation changed between dates, and these four windows do
not prove the full route has no warp.

A four-band edge screen on those windows found Green offsets from Red of 0.002–0.060 m. NIR and
RedEdge offsets reach 0.206 m and 0.173 m, respectively, in windows with phase responses near
0.30–0.41. These local screens do not clear full-route spectral alignment. Keep the public
hold. The next candidate should combine the two current raster pieces privately on one grid,
preserve their alpha and the interstitial no-data area, then repeat native boundary, row, band,
and landmark checks before any public replacement. The
[position review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-1158-early-full-20260928/disjoint-position-review.tgz)
has 3,935,120 bytes and SHA-256
`28313d921889dbfdd6e3257937ed88e697a5932e921ce9581babbb257c5dbd23`. Exact S3 readback matched.
It contains the current source versions, grid and window scripts, counts, band shifts, and
inspected match images.

### Private disjoint composite trial

The two exact trial TIFFs remained at their recorded S3 versions: early Big 1
`3iwELl2R5vMRVJskRPDu92dMIyWm5vA` and connected Big 2–4 `tNULHebJGJYpDsYLkNlYZEwPP5GUogK`. A
local 0.2 m sample combined their valid regions with nearest-neighbor resampling and alpha. Its
2,426,154 valid pixels equal the sum of 1,481,200 early and 944,954 connected pixels, with no
shared source pixels. All four spectral bands matched the corresponding source pixels exactly;
723,846 pixels remained transparent. A lossless COG conversion preserved every sample pixel.

The private cluster Job `map-july27-disjoint-composite-20260928` used GDAL 3.13.2 on the probed
local XFS scratch disk. It downloaded and checked both exact TIFFs, warped them onto a 0.04 m
EPSG:32610 grid with alpha and nearest-neighbor sampling, and made a lossless COG with
nearest-neighbor overviews. The terminal Job and upload check succeeded: six uploaded files had
zero downloaded-content differences. The COG has 45,839 × 38,511 pixels and 18,804,868,441
bytes at S3 version `5lTcTQl8zgRBnoDKiWnmWz91n8Agjwx`. Its processing SHA-256 is
`b93dedc01c33df158e2ba4a318f9fb1e6d21b345a24e594e1747fdf07022b90e`. GDAL reports Red, Green,
NIR, RedEdge, and alpha as five Float32 bands, with seven overview levels. The private object
is at
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/trials/july27-disjoint-composite-20260928/mosaic.cog.tif`;
the Job did not register or publish it.

On a 0.2 m whole-route screen, valid alpha covered 6,475,648/6,475,648 Big 1 pixels,
9,204,700/9,204,752 Big 2 pixels, 4,747,253/4,747,253 Big 3 pixels, and 5,972,912/5,973,015 Big
4 pixels. A 10 m window between Big 1 and Big 2 held zero valid pixels out of 62,500. Four 40 m
native-grid windows, two in each source region, matched all source spectral pixel values
exactly across 1,000,000 valid pixels per window. Direct comparisons of four 100 m road and
building windows with August 11 retained 126–943 feature inliers per window; their median
offsets were within 0.38 m, as relative visual evidence. Four inspected 100 m Red-band windows
showed continuous vineyard rows and roads without an obvious new tear. The composite band-edge
screen measured Green offsets of 0.003–0.059 m from Red. NIR and RedEdge reached 0.209 m and
0.173 m, respectively, in windows with phase responses near 0.29–0.40. These samples do not
establish surveyed accuracy or full-route spectral alignment. The public quality hold remains
in place.

The native 0.04 m alpha scan counted valid pixels within every route boundary:

| Route boundary | Native pixels inside | Valid pixels | Coverage |
| -------------- | -------------------: | -----------: | -------: |
| Big 1          |          161,871,362 |  161,871,362 | 100.000% |
| Big 2          |          230,090,072 |  230,088,778 |  99.999% |
| Big 3          |          118,666,297 |  118,666,297 | 100.000% |
| Big 4          |          149,307,062 |  149,304,427 |  99.998% |

These counts cover the four assigned polygons. They do not establish surveyed position
accuracy.

The
[private composite review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-disjoint-composite-20260928/review-evidence.tgz)
has 2,174,370 bytes and SHA-256
`dda1af2a549d84a912b77ee742afedf5d2300a83b1032bd8c232e1c0569515f3`. Exact S3 readback matched.
It contains source versions, the accepted and terminal Job state, transfer logs, raster
metadata, the compositing recipe, native and sampled checks, and inspected row images. Keep the
composite private until the remaining full-route spectral and position checks pass.

### Full-route private composite screen

We screened 105 centers on a fixed 100 m grid within the four route polygons: 26 in Big 1, 36
in Big 2, 20 in Big 3, and 23 in Big 4. Every 100 m position window used the Red band on a 0.2
m grid. SIFT matches counted as supported only with at least 30 inliers, an inlier fraction of
0.55, a match hull covering 25% of the window, and at most 0.6 m of 95th-percentile translation
residual. July 27 to August 11 had supported matches at 101 points. Median offset by block was
0.256, 0.271, 0.278, and 0.367 m; the largest supported offset was 0.809 m in western Big 4.
Four points lacked enough stable matches. These are relative comparisons between two
orthomosaics, not measured ground-position errors.

The four unsupported position points are Big 1 `(509250, 4256950)`, Big 3 `(508950, 4256850)`,
and Big 4 `(508050, 4256350)` and `(508150, 4256450)`, in UTM zone 10N. These points and the
western Big 4 offset need a stable-landmark check.

The August 17 public COG supplied a second relative comparison, but not surveyed control. The
same method supported 0/26 Big 1, 26/36 Big 2, 20/20 Big 3, and 19/23 Big 4 points. Median July
27 to August 17 offsets at supported Big 2–4 points were 1.691, 2.265, and 1.902 m. Two western
Big 4 structural windows also gave July 27 to August 11 phase offsets near 0.3–0.4 m, and July
27 to August 17 offsets near 2 m. The three mosaics differ in position; this comparison cannot
determine which one is correct. The local western Big 4 variation needs a stable-landmark
review before replacement.

For bands, each grid point used a 40 m window at 0.1 m per pixel. We compared Green, NIR, and
RedEdge with Red using SIFT/RANSAC and a separate high-pass phase-correlation screen. A SIFT
match required at least 12 inliers, 50% inliers, 15% inlier hull coverage, and at most 0.5 m of
95th-percentile translation residual. Phase support required response at least 0.25 and an
offset at most 0.25 m. These are screen rules for reliable correspondence, not approved
publication tolerances.

| Band    | Big 1 supported | Big 2 supported | Big 3 supported | Big 4 supported | Total |
| ------- | --------------: | --------------: | --------------: | --------------: | ----: |
| Green   |           26/26 |           36/36 |           20/20 |           23/23 |   105 |
| NIR     |           25/26 |           34/36 |           12/20 |           12/23 |    83 |
| RedEdge |           26/26 |           34/36 |           19/20 |           22/23 |   101 |

"Supported" here means that at least one method found a coherent local match. The largest
supported SIFT/phase offsets were 0.057/0.039 m for Green, 0.110/0.106 m for NIR, and
0.091/0.116 m for RedEdge. One Big 4 Red-to-NIR SIFT fit appeared to shift 2.392 m, but its
matched points had a 23.506 m 95th-percentile translation residual. We rejected that false
association. The 22 NIR and four RedEdge points without support remain unqualified; most NIR
gaps lie in Big 3 and Big 4. Their exact coordinates and raw responses are in the evidence.
Inspected Red and NIR images at the rejected Big 4 point show similarly placed vine rows, but
that visual check does not qualify the other weak windows. Keep the private composite
unpublished until the band gaps and local position variation are reviewed.

The earlier 100 m `north_road` window had a 0.209 m NIR shift with phase response 0.294. The
`central_road` window had a 0.173 m RedEdge shift with response 0.397. Both came from the same
private mosaic. The new grid uses different 40 m windows and a different high-pass screen, so
its smaller supported maxima do not invalidate those observations. The exact-window recheck
follows.

The exact-coordinate recheck gave different results. At `north_road`, high-pass phase gave a
0.056 m Red-to-NIR shift with response 0.476. SIFT found only two ratio matches and could not
qualify it. At `central_road`, high-pass phase gave a 0.096 m Red-to-RedEdge shift with
response 0.476. SIFT retained 63 inliers and a 0.005 m median shift. The original edge-only
results are not a stable measure of the same local shift. The recheck does not show which image
features should anchor these comparisons. At `central_road`, Red-to-NIR SIFT retained 19
inliers at 0.031 m. Its 0.242 m phase result had a weak response of 0.214. Contact sheets for
the 22 NIR and four RedEdge weak points show matching vine rows or roads. Different spectral
edge patterns still prevent a reliable shift measure. The band task remains open.

We rechecked the four July 27 to August 11 position windows that failed the broad SIFT screen.
Full-window phase found offsets of 0.543, 0.336, and 0.319 m at the Big 1 and two Big 4 points.
Responses were 0.797, 0.602, and 0.428. The Big 3 point covers a pond whose water appearance
changed. Its full-window response was only 0.154. Four 15–30 m strips around the stable west
road gave 0.203–0.291 m offsets with responses of 0.443–0.471. At the western Big 4 point where
SIFT reported 0.809 m, phase reported 0.376 m with response 0.436. The six sampled Big 4 phase
offsets were 0.319–0.392 m. SIFT values vary more. These samples support relative placement
against August 11 at stable structures. They do not settle the August 17 discrepancy or provide
surveyed position.

The
[targeted review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-targeted-review-20260928/review-evidence.tgz)
has 7,830,963 bytes and SHA-256
`c90fbde5dcc6a41868bde6ec3471dbb66a8b8ebc7464ed691304f6d302ef3950` at S3 version
`N2brRPhaqbfgY36fgMa.IP1qXWliHjY`. Exact S3 readback matched. It contains the exact-window and
selected-position results, scripts, and all weak-band contact sheets. Keep the private mosaic
unpublished while the band and position tasks remain open.

The
[full-route review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-fullroute-review-20260928/review-evidence.tgz)
has 4,802,706 bytes and SHA-256
`018e3b903399b1183caa5176a27903caee0a8613f4fe550d68d77cba8c56fc7e` at S3 version
`Rm.j-H98mwnUQoKB892JIPF8lCyO6ky`. Exact S3 readback matched. It contains the grid, source
versions, scripts, all point results, position plot, and selected comparison images.

### `1158_001` suffix copy audit

The 119 `.nvme-before-external-20260728T004241Z` objects total 1,190,043,648 bytes. Each S3
suffix object and its canonical base object have identical sizes, ETags, and full streamed
SHA-256 hashes. Both Mac Studio mirrors have the same 119 suffix files, whose hashes match S3,
but neither mirror has their canonical base names. The live catalog has no suffix references;
its source record counts only the 3,425 canonical native images. The
[read-only audit archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-opensfm-20260927/suffix-audit.tgz)
has SHA-256 `db119d2af515482d71b9b4cd428cbe706f2f46991dfb913827da8e6159e87c70` and passed exact
S3 readback.

The scheduled Studio checksum audit had already returned `=` for all 119 affected suffix files,
although its full sorted-tree run was still active. Under the Studio media-tree lock and the
shared S3 inventory lock, the cleanup rehashed and renamed each local suffix to its absent
canonical base name on both mirrors. It then removed the 119 redundant live S3 suffix keys.
Each mirror now has 3,429 files and no suffix names. S3 has 3,429 live objects and
34,371,755,741 bytes in the set, with all 119 canonical base objects intact. All 119 suffix
versions remain in version history behind current delete markers. The live catalog still has no
suffix references and counts 3,425 native JPG/TIF images, totaling 34,323,451,904 bytes. The
shared inventory lock was released. The
[cleanup evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-connected-opensfm-20260927/suffix-cleanup-evidence.tgz)
has SHA-256 `1db68da969d10b8dd2ded3bb2d14df6dca24c057a5a4f6534967199076ffb786` and passed exact
S3 readback. Review of the full scheduled checksum audit remains a separate task.

## Disposition and evidence

Hold the July 27 combined orthomosaic from quality acceptance and public measurement use.
Preserve its source media, ODM workspace, COG, and catalog history. On September 25, a guarded
live transaction changed the dataset to `needs_review`, queued a review, and added a STAC
quality hold with the measured geometry reason. It removed the item’s `data` raster asset.
Public STAC item and search readback still return the record, both without an asset. The public
map no longer offers this orthomosaic as a raster layer.

The 25,877,420,285-byte COG remains at its prior URL with ETag
`"5924463a0bf168d5d255cc131a3a96a3-4936"` and S3 version `cP71diHhA78zPtDlQlV1BtZ9iECP45y`. The
source records and COG bytes were not changed. The transaction wrote dataset, review, and STAC
audit rows. The
[hold evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july27-public-hold-20260925/evidence.tgz)
has SHA-256 `ade808c41f43ced1cd728e73359c913ed3018df3e325d38c19376be9c2de3e5b` and passed S3
readback. It contains the guarded script, before and after catalog and public STAC records, the
apply output, and the COG identity.

Compare the successful isolated camera path with staged two-source and three-source trials to
locate the wider-group failure. Check a replacement mosaic against the current COG and other
dates at fixed landmarks and across all four route boundaries before restoring a public asset.

The report data are under the July 27 published `derivatives/odm/` prefix. Its
`odm_report/stats.json` has SHA-256
`7ef8cfdd252e16fe8044a9cee58dde28336ef3e9987877bef81bc96a3984ec04`, and its `images.json` has
SHA-256 `5fd8761ca62ef5bb4dc3ec78f9921aa5f1b972385852e65716f59e9c02cb2022`. The
`odm_report/shots.geojson` SHA-256 is
`c6a26733b03a6dcc7bae44db8634489108902fc0ac1433a0874083cf7f9746f5`. The local
camera-displacement summary has SHA-256
`08e28a4bfbaf329be615b59ac293bdece39ef48521749ad42d63becfa52c9a55`; the script has SHA-256
`71558fa0f4731cd969f63468dbc74ce32da61c594a363d46c69cc65e2d70b3b1`. The ten-join contact sheet
has SHA-256 `0c9b203d9e04624bcbcd4877f6287c5c0e7034ecc594711c222c9afe5d2e83a8`. The five-date
comparison sheet has SHA-256
`975bde3621e49c7ae2a30b7d1f25931ddabde95afa29e1ff64c138b61045dc89`. The phase-screen JSON has
SHA-256 `d578d1bc56e6dae13b556cd742f233c29700c62f22a1c727ee2183c28eb054de`. All local evidence
is under `tmp/combined-mission-audit-20260925/`.

The saved OpenSfM `reports/matches.json`, `reports/reconstruction.json`, `reports/tracks.json`,
and `stats/stats.json` are under the same published ODM `opensfm/` prefix. Their SHA-256 values
are `41de5b7acdad9998b17c56ac5fbcef305ac21a9576b5c8b2d27a280e6d408bfa`,
`67008f7a080d186aaa4e922282e6e904e2cdc5a5f78b4adef511fece2d4701ee`,
`76ee33ce2cd6b38ceddd74e1abfa385406ea64c331b42c7475e8e3f6b78018f0`, and
`6d2f80874f6053300c4d701298be1805d52ee741862ed1e8863d60d0e6f20231`, respectively. The read-only
graph analysis, its `bb2836ec3fc320f93e7d6dd1909d80d6f0352fa2bd9e22acaf239be1c271cb5b` summary,
and the inspected matchgraph image are in `tmp/july27-match-review-20260925/`.
