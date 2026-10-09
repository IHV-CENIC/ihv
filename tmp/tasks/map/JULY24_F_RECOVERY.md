# July 24 F ODM recovery

## Failed run

Job `map-local-odm-drone-multispectral-20260724-f-dji-20260-6e157b4a` failed on September 21.
Its source was `DJI_202607241154_013`. The failed checkpoint has 1,598 verified files at the F
published-set path. Keep that checkpoint and the 974 current source files. The source has 194
JPGs and 776 TIFs. The other four files are flight logs.

The saved ODM log shows exit 134 in `texrecon`. It tried to texture a 3D mesh with 579 vertices
and zero faces. The saved terrain mesh has 183,147 vertices and 365,632 faces. The short check
in `tmp/july24-f-20260924/mesh_gate.py` reads the 3D mesh header from S3. It fails on this
exact zero-face condition on repeated runs.

OpenSfM kept 191 of 194 camera positions in one component, with a mean reprojection error of
0.609 pixel. The saved image record has 194 complete five-image families. Its ODM pitch is 0 or
0.1 degrees, with no unknown pitch. These checks do not prove ground accuracy.

The camera positions span about 162 × 146 m. Yet 24 sparse points lie more than 1 km from the
median camera position, and 13 lie more than 10 km away. The terrain mesh spans more than 5 ×
21 km and extends far below the local ground height. These outliers make the terrain output
unsafe to publish, even if ODM skips the broken 3D texture step.

## Trial rule

The next trial should keep all 970 images and the pinned ODM 3.6.2 settings. It should skip the
separate 3D model and use a reviewed spatial bound before point filtering. A candidate box
extends 100 m beyond the saved camera positions in each direction. It contains every camera
position and all of the current F block boundary. It would omit 26 of 117,393 sparse points and
34,251 of 183,147 saved terrain-mesh vertices. This count tests the bound against old outputs;
it does not prove that a new run will succeed.

Run the trial in a separate workspace and keep its output outside the published ODM path. Check
camera retention, mesh extent, valid raster coverage, row shape, and band alignment before any
catalog or COG update. The failed Job and checkpoint remain in place.

The
[ODM 3.6.2 mesh stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/odm_meshing.py)
skips the full 3D mesh with `--skip-3dmodel` but keeps the terrain mesh. Its
[texturing stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/mvstex.py) then uses
the terrain mesh. Its
[point filter stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/odm_filterpoints.py)
applies a supplied boundary before meshing. These are code-path checks, not proof of the
trial's image quality.

## Bounded trial and raster review

Job `map-odm-july24-f-boundary-trial-20260924` started on September 24. It uses all 970 native
images, ODM 3.6.2, `--skip-3dmodel`, and the reviewed boundary. The boundary contains all saved
camera positions and the current F block polygon. Its GeoJSON SHA-256 is
`4149a3cc425abd1024e80aa761cd06d58cedd8657b340b205b0a73586431f271`.

The Job has a separate batch label and no controller handoff. Successful outputs go only to
`IHV/PUBLISHED/BLOCKS/F/2026-07-24/m3m/DJI_202607241154_013/derivatives/odm-trials/map-odm-july24-f-boundary-trial-20260924/`.
Failed outputs go to the matching `odm-checkpoints/` trial path. Neither path updates the
published ODM output or catalog. The download checks for 128 GiB of free node storage before
copying images. The Job requests 16 CPUs, 192 GiB of memory, and 91 GiB of local workspace
storage for processing. The reviewed Kubernetes Job spec was stored with `suspend: true`, then
started after confirming the isolated output path and boundary argument.

The Job completed on September 24 and verified its isolated S3 upload. The trial has 1,697
objects totalling 26,141,059,308 bytes. Its orthophoto is a five-band, float32 GeoTIFF in UTM
zone 10N at about 8.48 mm per pixel. S3 reports 4,246,087,218 bytes, ETag
`"41df66e2987290dadb156ace3c26d34e-810"`, and LastModified `2026-09-24T11:33:50Z` for that
TIFF. These identify this trial output, not a canonical published product.

The new terrain mesh has 199,748 vertices and 398,898 faces. Its horizontal extent is about 185
by 166 m, rather than the failed run's kilometre-scale extent. The georeferenced point cloud
also spans about 185 by 166 m. Its minimum height is still -32.374 m, and the terrain mesh
minimum is -16.753 m; the boundary fixed the horizontal outliers but does not prove elevation
accuracy. The new OpenSfM reconstruction retained 188 of 194 camera positions in one component,
with 0.596 pixel mean reprojection error. Retention is lower than the failed run's 191 of 194
and needs explanation before final use.

A separate low-resource raster audit Job, `map-odm-july24-f-raster-audit-20260924`, read the
completed TIFF in full and rasterized the current F boundary onto its exact pixel grid. Its
result is 248,593,494 valid pixels out of 261,789,056 F pixels, or **94.959% valid F area**.
All four spectral bands contain finite, nonzero values at those valid F pixels. Of 17,988 image
rows intersecting F, 269 have no valid F pixels; the median F row has 96.56% valid pixels. The
audit output and four band previews are under the separate
`derivatives/odm-reviews/map-odm-july24-f-boundary-trial-20260924/` S3 prefix. Its
`rclone check --download` found nine matching objects. The audit code and review copies are in
`tmp/july24-f-20260924/trial-audit/`.

Each band preview shows the vineyard rows in the same apparent positions, but all four also
show a broad central featureless smear and gaps along the west edge. The preview is not a
pixel-level registration test. These visible defects, the six dropped camera positions, and the
residual low elevation keep **publication and catalog registration on hold**. Inspect the
missing shots and the central texture/terrain seam before deciding on another trial or an
approved partial product. Preserve both the failed checkpoint and the bounded trial.

## Reuse the stronger reconstruction

The six camera positions omitted by the bounded trial are captures 0118, 0125, 0131, 0138,
0149, and 0156. They cluster near the central and east part of the visible smear. The failed
reconstruction retained 0125, 0131, and 0138, but omitted the other three. The six native RGB
and green image samples have visible vineyard detail without obvious motion blur. Their
location is evidence for investigating the seam, not proof that the missing positions caused
it. Contact sheets and the exact filename comparison are under
`tmp/july24-f-20260924/trial-audit/`.

The failed checkpoint contains 1,598 objects and 12,194,078,737 bytes, including its saved
191-shot OpenSfM reconstruction. Pinned ODM 3.6.2 accepts
[`--rerun-from odm_filterpoints`](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/opendm/config.py),
which reruns that stage and the following stages while retaining earlier results. The first
checkpoint reuse Job, `map-odm-july24-f-reuse191-trial-20260924`, copied the inputs, but its
preflight script had a shell quoting error. It stopped before ODM ran. Its failure output is a
copied checkpoint, not a new reconstruction. The replacement Job,
`map-odm-july24-f-reuse191-trial-v2-20260924`, moves the 191-shot check outside the nested ODM
shell command. Its shell syntax and Kubernetes server-side dry run passed. Its success and
failure S3 prefixes were empty before launch. It copies the saved checkpoint and the 970
current source images, checks the shot count, removes stale downstream artifacts, then reruns
from point filtering with the same reviewed boundary and `--skip-3dmodel`. It started on
September 24 and writes only to its own `odm-trials/` or `odm-checkpoints/` prefix. It does not
alter the original failed checkpoint, the earlier bounded trial, the published product, or the
catalog. Review its mesh, camera retention, raster validity, rows, and band registration before
any publication decision.

The first Job's failed-output prefix held 1,588 copied checkpoint files and the preflight log.
Its S3 readback check found zero differences. After that Job reached Failed, all 1,588 object
versions were removed from its unique prefix; a version listing found none remaining. The
original checkpoint's reconstruction object was checked before and after cleanup and remains
intact. The replacement Job printed its 191-shot preflight result and reached terrain meshing.

The replacement Job then failed in `texrecon`: its saved NVM references undistorted images that
the checkpoint does not contain. The original checkpoint has 191 reconstruction views, but no
objects under `opensfm/undistorted/images/`. The uploader used rclone's unrooted `images/**`
exclusion, which matches that nested directory as well as the root native-source `images/`
directory. This is a checkpoint-transfer defect, not evidence that the saved camera positions
or native images are unusable. The v2 Job reached Failed after verifying its separate
1,595-file checkpoint upload. Keep that output isolated while testing a way to regenerate the
missing undistorted cache from the saved reconstruction and native inputs. Do not publish or
catalog this trial.

The uploader now excludes only `/images/**`, so future checkpoints retain nested OpenSfM image
caches. This change does not repair the existing 191-view checkpoint; a further isolated trial
must regenerate and verify those files before resuming texturing.

## Isolated undistorted-cache trial

Job `map-odm-july24-f-rebuild-cache-trial-20260924` started on September 24. It reads the
verified 1,595-object v2 checkpoint and all 970 native images into a local workspace. The
checkpoint has a 191-shot reconstruction, the bounded terrain mesh, and four band NVM files.
Its success and failure prefixes were empty before launch. Neither path replaces the original
checkpoint, the earlier trials, the published output, or the catalog.

The trial uses ODM 3.6.2's band grouping, alignment, radiometric conversion, and OpenSfM
undistortion routines. It checks the reconstruction SHA-256 before and after rebuilding the
cache. It also checks that every image named by the four 191-view NVM files exists and has
nonzero size. Only then does it resume at `mvs_texturing` with the bounded mesh. The Job keeps
the root source images out of the upload but includes nested undistorted images. Review raster
validity, rows, band alignment, and surface height before any publication decision. The
recovery script and suspended-first Job manifest are in `tmp/july24-f-20260924/`.

## Rebuilt-cache trial result

The Job completed on September 24. ODM exited zero, and the uploader's S3 download check found
zero differences across 2,458 objects. The isolated output contains 41,927,456,574 bytes,
including 764 nested undistorted images totaling 15,380,119,972 bytes. The five-band orthophoto
is 4,336,300,278 bytes. Its S3 ETag is `"b7b175479a2104e2f835bef158d858e6-828"`, and its
LastModified time is `2026-09-24T13:41:46Z`. The saved OpenSfM reconstruction still has 191
shots. The terrain mesh has 198,102 vertices and 395,600 faces and spans about 191 by 166 m
horizontally. These checks show that the missing cache was repaired and texturing completed;
they do not establish usable ground pixels.

The separate Job `map-odm-july24-f-rebuild-cache-raster-audit-20260924` scanned the entire TIFF
against the current F boundary. It found 252,055,443 valid pixels out of 260,191,079 F pixels,
or **96.873% valid F area**. All four spectral bands are finite and nonzero at those valid
pixels. Of 17,926 image rows that cross F, 250 have no valid F pixels. The median F row has
97.42% valid pixels. The nine audit objects passed their S3 download check. The review output
is under the isolated `derivatives/odm-reviews/map-odm-july24-f-rebuild-cache-trial-20260924/`
prefix, with local inspection copies in `tmp/july24-f-20260924/rebuild-cache-audit/`.

The four stretched previews show vineyard rows in the same apparent positions. They also show a
broad featureless seam across the centre and gaps along the west edge. Compared with the first
bounded trial, valid F area rose from 94.959% to 96.873%, but the seam remains. The preview is
not a native-pixel band-registration test. Keep this trial, its checkpoint source, and the
earlier trials isolated. **Do not publish a COG or catalog item** until the seam, remaining row
gaps, and ground-height accuracy are resolved with stronger evidence.

## Terrain and seam follow-up

The 191-shot checkpoint's terrain mesh has a deeper western depression than the separate
188-shot bounded trial. The mesh files downloaded from S3 match their single-part ETags. The
191-shot mesh has the same ETag in the v2 checkpoint and rebuilt-cache output, so the cache
rebuild did not create this terrain change.

| Mesh                   | Vertices | Lowest mesh height | Vertices below −20 m inside F |
| ---------------------- | -------: | -----------------: | ----------------------------: |
| Bounded 188-shot trial |  199,748 |          −16.753 m |                             0 |
| Reused 191-shot trial  |  198,102 |          −62.890 m |                           773 |

The inside-F count uses the exact F polygon from the raster audit, projected onto the mesh's
UTM grid. The reused mesh has 3,571 vertices below −20 m overall; 773 are inside F near its
western edge. Its inside-F first height percentile is −6.02 m, versus −1.78 m in the bounded
trial. These model heights are not an absolute ground survey. The large local drop is enough to
keep the reused surface out of publication pending an independent height check.

The reused reconstruction retains 191 of 194 Green camera positions. The three missing shots
are 0118, 0149, and 0156 near the centre and east, away from the western mesh depression. The
saved OpenSfM overlap image and all four band previews still show the broad central seam. This
visual match suggests weak reconstruction support there; it does not prove that the native
images lack coverage. Check source footprints and native pixel windows before choosing another
full ODM trial or a bounded partial product. Preserve both trial workspaces and the failed
checkpoint. S3 keys, object identities, mesh hashes, vertex counts, the F intersection check,
and shot positions are in `tmp/july24-f-20260924/rebuild-analysis/`.

## Native image and footprint check

Four source Green TIFFs near the seam (shots 0087, 0094, 0144, and 0162) show distinct, sharp
vineyard rows. Their native pixels have scene detail that the flat areas of the mosaic lost.
This check does not establish that adjacent source frames overlap at those flat areas.

A preliminary footprint calculation placed all 194 source Green camera GPS positions over the
seam preview. It used each image's EXIF yaw and initial ODM focal ratio and treated the
188-shot trial's median terrain height within 2 m as a flat ground plane at each of ten sample
points. The estimated retained-frame count is one at preview positions (600, 605) and (700,
595). At (800, 585), source shot 0118 raises the estimate from one retained frame to two source
frames. At (1000, 565), shot 0156 raises it from two to three. These positions use the first
trial's raster bounds, so they are approximate locations on the rebuilt preview. Lens
distortion, adjusted camera poses, relief, and positioning error are absent from this
calculation. It is evidence of thin or missing reconstruction support, not a native-pixel
coverage measurement. The native sample contact sheet and calculation are under
`tmp/july24-f-20260924/rebuild-analysis/`. Check actual image overlap and the west-edge height
defect before selecting a new trial. The F publication hold remains.

## Saved feature matches at the seam

The original checkpoint retains OpenSfM pairwise match files for the Green images. Their saved
arrays contain these pair counts:

| Green image pair | Saved matches |
| ---------------- | ------------: |
| 0087–0094        |             0 |
| 0087–0105        |            63 |
| 0094–0111        |            47 |
| 0118–0131        |            40 |
| 0156–0138        |            81 |
| 0156–0144        |            25 |

Shots 0087 and 0094 sit on opposite sides of the thinly supported central seam. The saved
matcher found no pairwise link between them, although each has matches to another shot. The two
missing reconstruction shots, 0118 and 0156, also have saved matches to retained shots. Their
absence cannot be explained as a complete lack of detected image matches. These counts do not
establish actual footprint overlap, why the three camera poses were rejected, or ground-height
accuracy. The inspected match files are under
`tmp/july24-f-20260924/rebuild-analysis/matches/`. Check the native overlap and reconstruction
track geometry before changing matching settings or reprocessing F.

An independent check used OpenCV SIFT on the native Green TIFFs, with local contrast
adjustment, a 0.7 nearest-neighbor ratio, and a 5-pixel affine RANSAC threshold. It found 17
candidate matches and only 4 affine inliers for 0087–0094. The positive comparison 0156–0138
had 48 candidates and 18 inliers with the same settings. This supports the saved match result:
the selected central pair has no reliable shared feature geometry in these tests. Repeating
vineyard rows can create false feature matches, so this still does not prove zero physical
overlap. The independent counts and native TIFF samples remain in the local review directory.

## Adjusted-pose overlap check

The saved 188-shot and 191-shot reconstructions both contain Green shots 0087, 0094, 0105,
and 0111. A second footprint check projects each native image corner through its adjusted
OpenSfM pose and saved camera calibration. The corner rays meet flat planes at heights from 0
to 8 m in the reconstruction's local coordinates. Both reconstructions give nearly the same
result for the central 0087–0094 pair:

| Terrain plane | 188-shot pair   | 191-shot pair   |
| ------------- | --------------- | --------------- |
| 0 m           | 72.0 m² overlap | 70.1 m² overlap |
| 2 m           | 17.9 m² overlap | 16.2 m² overlap |
| 3 m           | 0.09 m gap      | 0.15 m gap      |
| 4 m           | 1.12 m gap      | 1.19 m gap      |
| 5 m           | 2.16 m gap      | 2.22 m gap      |

The bounded terrain mesh has a 4.22 m median height within 1 m of local point (-7, 3). The
reused mesh has a 3.61 m median there. This point lies between the two shot centers. At a flat
4 m plane, the connected 0087–0105 and 0094–0111 pairs still overlap by about 141 and 61 m² in
the reused reconstruction.

A separate check projects each terrain-mesh vertex into both native Green image frames. The
188-shot mesh has 4 vertices visible in both 0087 and 0094; the reused 191-shot mesh has none.
The two connected comparison pairs each have more than 1,100 shared vertices on both meshes.
The calculation rejects rays outside the camera's forward field before it applies radial
distortion. It uses the saved 188-shot mesh with the 188-shot poses and the reused mesh with
the 191-shot poses.

These results are consistent with the few native feature matches for this pair. They suggest
that more matching neighbors alone are unlikely to repair the seam. They do not prove that the
native photos have no physical overlap. The adjusted poses and terrain meshes came from ODM,
and the flat planes do not model local relief or position error. Keep both trials and the
original checkpoint. Keep publication on hold while reviewing source flight overlap and
reconstruction tracks before another full trial. The independent terrain check below tests the
western depression.

The
[calculation archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-f-native-overlap-20260925/evidence.tgz)
has SHA-256 `4c000f7d3c15c8bdbaf17897890f1cb62a8ee708d17803bf55e69def3c6426ad`. It contains the
projection scripts, results, source-image match summary, terrain context, and hashes of the
four input reconstruction and mesh files. S3 readback matched the local archive.

## Source track graph

The rebuilt-cache trial saved `opensfm/tracks.csv` as a binary OpenSfM v102 file. A parser
following the
[pinned OpenSfM reader](https://github.com/OpenDroneMap/OpenSfM/blob/c5328439465e6ace011f39077d1077d7b1cdd65d/opensfm/src/map/src/tracks_manager.cc)
found 311,685 observations across 194 shots and 128,689 track IDs. The saved reconstruction
contains 191 shots and 117,393 point IDs. These counts match the trial's OpenSfM statistics.
Its reported 287,403 reconstructed-point track observations include 35 observations from the
three shots without final poses. The other 287,368 belong to retained shots.

| Green image pair | Shared track IDs | IDs also in final 3D points |
| ---------------- | ---------------: | --------------------------: |
| 0087–0094        |                0 |                           0 |
| 0087–0105        |               82 |                          79 |
| 0094–0111        |               58 |                          56 |
| 0118–0131        |               43 |                           6 |
| 0156–0138        |               88 |                           7 |
| 0156–0144        |               30 |                           1 |

The two central seam frames have no direct shared track and no common neighbor in the graph
built from IDs that became 3D points. They connect only through other retained shots. Even the
route that maximizes its weakest link crosses an edge with 21 shared point IDs. An exploratory
50-ID edge cutoff splits the 191 retained shots into groups of 97, 93, and 1; 0087 and 0094
fall in different groups. This cutoff is a diagnostic view of the graph, not a quality gate.

| Shot without final pose | All track observations | Track IDs in final 3D points |
| ----------------------- | ---------------------: | ---------------------------: |
| 0118                    |                    721 |                           15 |
| 0149                    |                    515 |                           10 |
| 0156                    |                    900 |                           10 |

The omitted shots had detected features, but few of their track IDs became 3D points. A shared
point ID does not prove that every observation was accepted into the final camera solution.
These counts do not isolate why the poses were omitted or prove zero physical overlap. Together
with the independent native-image and footprint checks, they give no basis for another full ODM
trial that only increases matcher neighbors. Review the source flight coverage or obtain new
overlapping imagery before selecting a replacement. Keep the three checkpoints, trial outputs,
and publication hold.

The
[track graph archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-f-track-graph-20260925/evidence.tgz)
has SHA-256 `1acdb9827b951aa851a10253a662160bf6e81248ed158944102b0e70408da1a1`. It contains the
exact binary track file, saved reconstruction and statistics, object identity, parser, and
results. S3 readback matched the local archive.

## Native seam and missing-shot decision

A repeatable native Green TIFF check used percentile stretch, local contrast adjustment, SIFT
matching, and a 5-pixel affine RANSAC fit. It returned the same 0087–0094 result on two runs.
The independent source-image matches and the verified OpenSfM track archive give these pair
checks:

| Green image pair | Native affine inliers | Raw shared tracks | Tracks in final 3D points |
| ---------------- | --------------------: | ----------------: | ------------------------: |
| 0087–0094        |                     5 |                 0 |                         0 |
| 0118–0131        |                    18 |                43 |                         6 |
| 0138–0149        |                    29 |                88 |                         6 |
| 0149–0156        |                   200 |               366 |                         2 |
| 0149–0162        |                    80 |               215 |                         5 |
| 0156–0162        |                   299 |               583 |                         4 |

The missing 0118, 0149, and 0156 shots have measurable overlap with nearby source frames,
mainly east of the 0087–0094 pair. Yet 0118 has no raw track to 0087 and only two to 0094; 0149
and 0156 have none to either frame. The 0087 and 0094 frames have no raw common neighbor.
Recovering those three camera poses might improve the eastern part of the seam, but the saved
source and track evidence does not show that they can bridge its western 0087–0094 segment.
Repeated vineyard rows can produce false matches, and a low match count cannot prove zero
physical overlap. The pose and terrain calculations above also remain estimates.

The current sorted F July 24 M3M prefix contains one capture set, `DJI_202607241154_013`.
Obtain another original capture with overlapping native frames across the central seam or plan
a new overlap flight before choosing another full reconstruction. Both existing trials and the
catalog publication hold remain in place. Check any new source against the same native-pair and
track evidence, then require a trial that closes the seam, empty rows, west-edge gaps, and
terrain defect.

The
[native seam evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-f-native-seam-20260927/evidence.tgz)
has SHA-256 `5e9d5e0de4e7f8f982b18be100856706a65c663cc0f59176130231b4b89fe844`. It contains the
probe, output, ten source-image hashes, the missing-shot link report, and reproduction notes.
S3 readback matched the local archive.

## Proposed overlap capture

The [recovery capture area](../../../map/flight_plans/july24-f-recovery-aoi.geojson) covers the
current F boundary plus at least 15 m on each side of its UTM zone 10N bounding box. Its UTM
bounds are E 508723–508931 m and N 4256732–4256915 m. The area includes the weak 0087–0094 seam
near E 508826 m, N 4256829 m, as well as the western terrain defect and F's outer edges. It is
a planning area, not an executable aircraft route; check property limits, obstacles, airspace,
terrain clearance, and takeoff position before loading a mission. The F geometry was checked
against `GIS/qgis/vineyard_blocks.gpkg` and `map/frontend/public/boundaries.geojson`.

Plan a near-nadir Mavic 3M mapping grid across this area, with flight lines across the long
east–west axis and **at least 85% front and 80% side overlap** at the highest terrain or canopy
within each line. Add a north–south cross-tie through the central seam so new frames connect
both sides of the old 0087–0094 gap. Set height and capture speed from the actual camera
footprint and the multispectral capture interval in the mission app. As a planning check, DJI
lists the Mavic 3M multispectral field of view as 61.2° × 48.10° and a minimum TIFF interval of
2 seconds; at 30 m above the scene, the narrow footprint is about 26.8 m. An 85% step along
that narrow dimension is at most 4.0 m, so a two-second interval would require at most 2.0 m/s.
This calculation is illustrative: use the app's actual terrain-following height and camera
orientation to set the route. The higher overlap is a response to the repeated vineyard rows
and the measured weak connection, not a claim that the new reconstruction will pass. DJI's
[Mavic 3M specifications](https://www.dji.com/support/product/mavic-3-m) give the camera
dimensions and interval; its
[mapping guidance](https://enterprise-insights.dji.com/blog/drone-accident-reconstruction-workflow)
recommends at least 80% front and 70% side overlap, with more for low-variance scenes.

Capture complete D and four-band TIFF families with original EXIF/XMP, RTK solution and
correction-age records, and a flight log. Keep each new capture under its actual date and set
identity. Before any full ODM run, check that native adjacent images and a source track graph
bridge the old seam, including direct or common-neighbor support between both sides. Then run
an isolated trial and check valid F pixels, empty rows, west-edge gaps, band alignment, row
geometry, and the western ground-height defect against independent terrain or surveyed points.
A later capture cannot be relabeled as July 24 imagery. Both July 24 trials and their
publication hold remain in place until a verified replacement exists.

## Independent terrain comparison

The
[USGS 3DEP bare earth elevation service](https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer)
supplied a DEM export that covers F. A saved September 10 export has 3 m pixels in UTM zone
10N. The service identifies a USGS one-meter Northern California source at a western F sample,
but the saved export samples it at 3 m. The export is an independent surface reference, not a
survey of the July 24 vineyard.

The saved OpenSfM reference position maps to UTM (508833, 4256826) m. The check adds this
origin to each ODM mesh vertex, samples the DEM at that position, and selects vertices inside
the exact F boundary. It fits one median vertical offset from in-F vertices with local mesh
heights from -5 to 15 m. This removes the unknown difference between the ODM local height and
the DEM datum. The fitted offsets are 29.916 m for the 188-shot mesh and 29.943 m for the
reused 191-shot mesh.

| In-F comparison after offset | 188-shot mesh | Reused 191-shot mesh |
| ---------------------------- | ------------: | -------------------: |
| Compared vertices            |       169,835 |              164,892 |
| Median mesh minus DEM        |      -0.003 m |             -0.033 m |
| First percentile             |      -4.005 m |            -14.307 m |
| Minimum                      |     -17.025 m |            -69.263 m |
| Vertices with mesh z < -20 m |             0 |                  773 |

The first to 99th percentiles of the DEM heights at the 773 low reused-mesh vertices are 36.0
and 41.3 m. After the fitted offset, their mesh heights are a median 43.3 m below the DEM. The
first to 99th percentiles of that gap span 26.7 to 69.2 m. The bounded 188-shot mesh has no
equivalent low region. Its first-percentile residual is about -4.0 m across F. The comparison
independently supports a large western defect in the reused terrain surface.

The 3DEP export is bare earth and has 3 m output sampling. ODM's mesh can include vines and
other scene surfaces. The source acquisition date and the July 24 ground state are not proven
equal, and the fitted offset does not establish absolute elevation accuracy. These limits do
not explain a localized drop of tens of meters in only the reused mesh. Keep the 191-shot trial
out of publication. The 188-shot trial also remains held for its central smear, empty rows,
west-edge gaps, and dropped cameras. Do not select either orthophoto as the F replacement.

The
[DEM comparison archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july24-f-ground-height-20260925/evidence.tgz)
has SHA-256 `2b982c711c327df65d3734f4c8e62290b497060cc6d12d71e1a139efa430bd1f`. It contains the
saved DEM, service response, F comparison script, results, and a service identify response. S3
readback matched the local archive.
