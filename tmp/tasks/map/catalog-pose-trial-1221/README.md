# Catalog pose regeneration trials, December 21

With our approval on December 21, we test the August 7 recipe on two sets from group A of the
[catalog pose survey](../catalog-heading-survey-1221/README.md) before any production run.

| Trial         | Set                                           | Survey                                  |
| ------------- | --------------------------------------------- | --------------------------------------- |
| `cd1217-012`  | BLOCKS/Cd/2025-12-17/m3m/DJI_202512171218_012 | oblique −60°, 112 of 550 G cameras bad  |
| `h2-0829-006` | BLOCKS/H2/2025-08-29/M3M/DJI_202508291500_006 | nadir, 43 of 159 G cameras bad, −22.75° |

## Recipe

`gen_catalog_trial.py` writes one Job for each trial (`trial-cd1217-012-pose-1221`,
`trial-h2-0829-006-pose-1221`):

1. An init container copies the four multispectral bands of the sorted source folder with the
   production `m3m_four_band` patterns (`*_MS_*.TIF`), and checks the count: 2,560 and 772.
2. In the `ihv-odm` layer image (`sha256:6ddc637e…`), ODM runs to the end of the opensfm stage
   with the options of the production process script and `--sfm-algorithm triangulation`.
   `IHV_OPENSFM_CONFIG` adds `triangulation_min_ray_angle: 3.0`,
   `triangulation_threshold: 0.06`, and `ihv_rotation_prior_sd_degrees: 2`.
3. `pose_gate.py` measures each G camera as the survey did, and also the start pose from the
   OPK. Gate: no camera more than 20° off in heading (from the set median) or tilt (from the
   tag), 95% of headings within 3° of the set median, and 95% of the G images kept.
4. If the gate passes, the production process script runs with the same options. It resumes at
   openmvs and runs its geometry guard. The Job fails if ODM rewrites the sparse files.
5. An evidence container copies logs and gate records to
   `IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/<job>/` every five minutes, then the
   orthophoto and the reconstruction.

The production profile rule gives `cd1217-012` the full profile (32 CPU, 320 GiB) and
`h2-0829-006` the balanced profile (16 CPU, 192 GiB).

The published sets used the RGB images as well. Current production selects the four bands only,
so a regenerated set would hold four bands, as the 2026 sets do.

H2 2025-08-29 names 22 of its shots `…_MS_G.TIF`, without the UgCS `_pointN` end. The August 7
pattern `*_MS_G_*.TIF` misses them, so the trial uses the production pattern.

## Placement

The first `cd1217-012` Pod went to us-east and the first σ 0.5° Pod went to us-central. Both
read the West claim across the country and loaded the dataset at a fraction of the West rate.
We saved their logs (`*-first-*.log`) and deleted the two Jobs. The `-w` variants require
us-west or us-mountain. Production direct ODM Jobs only prefer us-west, so a busy West region
can send them to a far region in the same way.

The two first workspaces stay on the West claim until we approve their removal:
`trial-cd1217-012-pose-1221` (26 GB of images) and `trial-h2-0829-006-pose-1221-s05`.

## H2 2025-08-29 result

The H2 trial fails. Its map has straight rows, but the rows run about 25° off their true
direction, because the DJI heading tags of this flight are about 22° off.

### Gate

The σ 2° trial (us-mountain) ran the sparse stages in 1,534 s and gave one component with 192
of the 193 G images. No camera is more than 20° off, and the tilt gap is 0.68° at the median
and below 2° for all cameras. Only 55% of the headings are within 3° of the set median (p10
−4.89°, p90 +4.97°), so the gate failed with code 90 (`h2-pose-gate.json`, `h2-process.log`).
The σ 0.5° trial (`-s05w`, calit2) gave 59% and also failed (`h2-s05w-pose-gate.json`).

The published map has 59 jumps of more than 5° between consecutive cameras. The trial has 2,
and its median step is 1.0°. `cross_lines.py` splits the cameras by flight line direction. The
flight is a cross grid over a 27 m plot, and the N–S and E–W lines alternate in time. The N and
S legs sit +2.4° and +3.0° from the tags, and the E and W legs −3.2° and −2.9°. 681 N–S to E–W
image pairs carry 57,424 feature matches.

### Map

`trial-h2-0829-006-pose-1221-dense` ran the dense stages on the σ 2° sparse result: exit 0 in
2,143 s, sparse files unchanged, geometry guard passed (`h2-dense-process.log`).
`compare_onto.py` renders the trial map, the published map, and the clean 2026-07-20 `_004` map
onto one 2 cm grid (`look/h2cmp/h2-montage.jpg`, 12 m crops in `h2-crop*.jpg`).

- The published map and the 2026-07-20 control both have north–south rows.
- The trial rows are straighter than the published rows, but they run about 25° off
  north–south.

The published reconstruction sits a median 22.0° from the trial (p10 −30.3°, p90 −18.6°), the
survey median of −22.75°. Both reconstructions keep the camera centres on GPS (1.0 m and 1.2 m
RMS, no turn), and both fit their images (0.41 px and 0.98 px). On a 27 m plot with metre-level
GPS, the images and GPS do not fix the heading of the block. The start poses and the prior come
from the tags, so the trial took the tag heading. The published incremental run had no tag
input and found the true heading. The tags of this flight are thus about 22° off.

### Tag offsets in the run list

The survey median of reconstructed minus tag heading is −1° to −1.5° on clean sets. Seven sets
of the 19-set list sit further away:

| Set                       | Survey median |
| ------------------------- | ------------: |
| H2 2025-08-29 `_006`      |       −22.75° |
| Ce 2025-12-16 `_005`      |       −11.30° |
| H2 2025-08-29 `_005`      |       −11.03° |
| Ce 2025-12-16 `_006`      |        −7.94° |
| H4 2025-12-16 `_008`      |        −6.98° |
| Big-1 to Big-4 2026-07-27 |        −5.70° |
| Cd 2025-12-17 `_013`      |        −4.30° |

The recipe starts from the tags and holds the cameras to them, so it would turn these maps. The
other 12 sets, `cd1217-012` among them (−2.15°), are within 1° of the clean offset.

### RTK and declination

`rtk_scan.py` reads the DJI XMP of 12 G images in each of the 152 published sets
(`rtk_scan.jsonl`, `rtk_offsets.txt`). Six of the seven offset sets have an RTK fixed flag (50)
with 1.5 cm to 2.3 cm position error. H2 2025-08-29 `_006` has flag 16 (no RTK) with about 1.5
m. The Big 2026-07-27 mission has no sorted G images under its published name. RTK on the M3M
gives position only, so the heading comes from the compass and IMU with or without a fix.

The magnetic declination at the sites is +13.1° east (WMM, computed offline from the tag
coordinates). Tags in magnetic heading would sit +13° from the reconstruction on every set. The
clean sets sit at −1.3°, and the offset sets at −3° to −23°, which is the other sign and not
constant. Two flights of one aircraft on one day differ: H2 2025-08-29 `_005` at −11.0° and
`_006` at −22.75°. The tags are true heading with a compass bias that changes from flight to
flight.

### Tag decoding

`xmp_dump.py` dumps every XMP and EXIF field of three G images in each of ten sets
(`xmp_dump.json`). The offset sets and the clean sets come from one aircraft (serial ending
`0DMP06`), one camera, and one firmware (`11.09.03.02`, XMP version 1.6). The gimbal yaw and
the flight yaw agree, and the gimbal roll 180° shots give the flight yaw back after the 180°
turn in offset and clean sets alike. We decode the tags the same way on all sets, and 140 sets
agree with their maps. The tag is the yaw that the aircraft estimated.

### Drift within a flight

`consistency.py` fits reconstructed minus tag heading against capture time (`consistency.txt`).
The clean sets are flat: they start at −1.4° to −0.8° and drift by 0.07°/min or less, with 0.3°
to 0.8° RMS about the line. The offset sets drift:

| Set (start, length)                  |  Start |    End |       Rate |  RMS |
| ------------------------------------ | -----: | -----: | ---------: | ---: |
| Ce 2025-12-16 `_005` (11:36, 26 min) |  −0.1° | −22.2° | −0.85°/min | 1.1° |
| Ce 2025-12-16 `_006` (12:10, 11 min) |  −1.6° | −15.2° | −1.23°/min | 1.0° |
| H2 2025-08-29 `_005` (14:47, 4 min)  |  −7.4° | −13.8° | −1.47°/min | 2.2° |
| H2 2025-08-29 `_006` (15:08, 12 min) | −17.6° | −27.4° | −0.80°/min | 3.2° |
| H2 `_006` offset trial               | −16.4° | −28.9° | −1.00°/min | 1.3° |

The error grows smoothly from image to image. Ce `_005` starts at the clean value, and Ce
`_006` starts there again after the next takeoff. H2 `_006` starts near where `_005` ended 17
minutes before. This is a yaw estimate that drifts like an uncorrected gyro and resets at
power-up. A heading term (sin h, cos h, sin 2h, cos 2h) adds little once the drift is in the
fit, so the earlier leg pattern of the H2 trial was this drift.

A single offset per set cannot follow a 10° to 22° ramp. The reconstructions find the ramp from
the images (the offset trial shows it with 1.3° RMS), so the start poses and the prior need
only the right mean heading. RTK fixed positions give that mean on most offset sets. H2 `_006`
has no fix and needs it from a clean map of the block.

### When the drift occurs

`drift_timeline.py` fits the drift of all 151 surveyed sets with time-named images, in capture
order (`drift_timeline.txt`). A set changes by more than 3° on these dates:

| Date       | Sets                                           | Change         |
| ---------- | ---------------------------------------------- | -------------- |
| 2025-08-29 | H2 `_005` (14:46), `_006` (15:08)              | −6.4°, −9.8°   |
| 2025-12-16 | Ce `_005` (11:35), `_006` (12:09)              | −22.1°, −13.6° |
| 2025-12-17 | Cd `_013` (12:56)                              | −3.2°          |
| 2026-08-07 | Ca-Cc `_001` (11:44), from −4.4° back to −0.6° | +3.8°          |

The flights of 2025-08-27, 08-28, and 10-02 are flat. On 2025-12-16, H5 `_009` (16:14) is flat
after the drifting Ce flights of the morning. The H4 `_007` and `_008` flights between them,
and several Cd flights of 12-17, have broken published poses, so their fit says nothing. From
2026-01-07 on, every set is flat (0.21°/min at most) except Ca-Cc 2026-08-07 `_001`, which
starts 4.4° off and returns to the normal value. That pattern is an early heading error that
the aircraft corrects, not a drift away. The image tags record no compass calibration.

### Row measures

`row_angle.py` measures the row direction (gradient structure tensor) and the row spacing
(spectrum peak) in 6 m tiles of the 2 cm renders (`row_angle.txt`). The `look/h2wide/` renders
cover the published `_006` extent.

| Map                          | Row direction | Tile RMS | Row spacing |
| ---------------------------- | ------------: | -------: | ----------: |
| 2026-07-20 `_004` (control)  |         −0.5° |     3.5° |     1.948 m |
| 2026-07-20 `_006` (control)  |         −0.9° |     1.5° |     1.950 m |
| 2026-07-22 `_007` (control)  |         +0.2° |     2.8° |     1.950 m |
| 2025-08-29 `_006` published  |         +3.0° |     6.4° |     1.948 m |
| 2025-08-29 `_006` σ 2° trial |        +27.5° |     5.0° |      1.99 m |

The trial map is turned about 28° and stretched about 2% across the rows. Inside that, its rows
are as straight as the published rows and less smeared. The published map is itself turned
about 3.5°, so the true tag offset of this flight is nearer −26° than −22.75°.

### Offset trial

`trial-h2-0829-006-pose-1221-off` tests a correction without a new image. ODM stops after the
dataset stage. `heading_offset.py` turns each heading in `images.json` by the survey median
(−22.75°), recomputes the OPK with the layer `compute_opk`, and keeps the tag database as
`images.tags.json`. The opensfm and dense stages then run as before, after the gate whatever
its result, so the map shows whether the corrected tags give north–south rows.

The sparse stages took 545 s, and all 772 photos took the offset. The cameras end a median
−23.66° from the tags, 0.9° past the prior, with the same spread as before (56% within 3° of
the median). The dense stages took 950 s and ended with exit 0, sparse files unchanged
(`h2-off-process.log`, `h2-off-pose-gate.json`).

`look/h2off/h2-montage.jpg` sets the offset map beside the published map, the σ 2° map, and the
RTK-fixed 2026-07-20 `_006` control (`row_angle_off.txt`):

| Map                         | Row direction | Tile RMS | Row spacing |
| --------------------------- | ------------: | -------: | ----------: |
| 2026-07-20 `_006` (control) |         −0.9° |     1.5° |     1.950 m |
| Published                   |         +3.0° |     6.4° |     1.948 m |
| Offset −22.75°              |         +3.5° |     3.1° |     1.949 m |
| σ 2°, no offset             |        +26.6° |     5.5° |     1.978 m |

The offset map has continuous rows at half the wobble of the published map, and the published
smear in the centre is gone. The stretch of the σ 2° map is gone too. The rows still run 4.4°
off the control, the turn of the published map behind the survey median.
`trial-h2-0829-006-pose-1221-off27` adds the measured 4.4° (offset −27.15°).

The −27.15° trial ended with exit 0 (sparse 676 s, dense 1,592 s, sparse files unchanged, logs
`h2-off27-process.log`, `h2-off27-pose-gate.json`). Its rows run at −0.8°, against −0.9° on the
control, with 1.948 m spacing (`look/h2off27/h2-montage.jpg`, `row_angle_off27.txt`). Ten of
the eleven tiles sit within 7° of the mean. The lower-left tile reads −16.4° with 1.24 m
spacing, a soft area at the edge of the image cover. The cameras end a median −27.94° from the
tags and ramp from −20.8° to −33.3° over the 12.6 min flight, at −0.99°/min with 1.3° RMS.

H2 2025-08-29 `_006` thus needs a mean offset of about −27°, measured against a clean map. The
images give the ramp.

## Ca-Cc 2026-08-07 on the map

Step 4 of the proposal. `look_cog.py` reads the public COG overviews and writes a whole-set
image and 40 m crops in color infrared. The published Ca-Cc 2026-08-07 `_001` map has holes,
smeared patches, and rows that break and shift at the image seams. The July 3 map of the same
area has straight rows that continue. So Ca-Cc 2026-08-07 `_001` joins the run list, which now
holds 19 sets.

## Nadir scope

On December 21 we limited the regeneration to nadir sets, because we do not make orthophotos
from oblique captures. The oblique Cd 2025-12-17 `_012` trial (`-w`) never left Pending (no
node had 32 CPU and 320 GiB in us-west or us-mountain), and we deleted the Job before it made a
workspace. The 12 oblique group A sets and the two oblique Ce group B sets leave the run list.
The catalog keeps their published maps.

Five nadir sets remain:

| Set                               | Shots | Bad | RTK   | Tags                       | Clean twin                    |
| --------------------------------- | ----: | --: | ----- | -------------------------- | ----------------------------- |
| H2 2025-08-29 `_006`              |   159 |  43 | no    | drift −17.6° to −27.4°     | none                          |
| H2 2025-08-29 `_005`              |    57 |   2 | fixed | drift −7.4° to −13.8°      | none                          |
| Ca-Cc 2026-08-07 `_001`           |   431 |  11 | no    | −4.4° back to −0.6°        | none                          |
| Big-1 to Big-4 2026-07-27, joint  | 1,927 | 410 | –     | flat in the per-block maps | four clean per-block products |
| Cd 2025-12-13 contribution repair |   602 |  40 | –     | flat in the `images` map   | `Cd/2025-12-13/m3m/images`    |

The two joint products came from local ODM runs in September 2026. Their images are in several
sorted folders (`Big-1+Big-2`, `Big-2+Big-3`, `Big-3+Big-4` for the Big mission), and the trial
generator reads one folder. On September 26 we kept them beside their separate products. The
separate products use the same images and are clean (group D), so a new joint run adds only a
seamless map. Their tags are flat, so they need the recipe without an offset.

Ca-Cc 2026-08-17 `_006` (group C, 3 of 395 cameras bad) has filled holes and a smeared edge on
the map (`look/cacc0817-crop0.jpg`), but its rows continue. The July 3 control has the same
kind of hole. The poses do not explain these holes, so this set stays out.

### H2 2025-08-29 `_005` offset trial

`trial-h2-0829-005-pose-1221-off` (compact profile, us-west) turns all 312 photos by the survey
median, −11.03°. This set is RTK fixed (1.5 cm), so its published map holds the true mean
heading on a 20 × 24 m plot.

The gate shows no bad camera, a tilt within 1.3° of the tags, and 75 of 78 G images kept
(`h2-005-off-pose-gate.json`). It fails the spread test: 81% of the headings are within 3° of
the median. The cameras ramp from −7.9° to −17.6° over the 8.1 min flight at −1.19°/min with
1.2° RMS about the line. The published map has 2.2° RMS. The `_006` trial ramp starts at
−20.8°, where this one ends.

The spread test of the gate is wrong for a set whose tags drift, because the images move each
camera away from the median to its true heading. For drifting sets the gate must test the RMS
about a time line instead.

The dense stages ran in 707 s with exit 0 and sparse files unchanged (sparse 315 s, log
`h2-005-off-process.log`). `look/h2005/h2-montage.jpg` sets the trial beside the published map
and the RTK-fixed 2026-07-20 `_006` control (`row_angle_h2005.txt`):

| Map                         | Row direction | Tile RMS | Row spacing | Valid tiles |
| --------------------------- | ------------: | -------: | ----------: | ----------: |
| 2026-07-20 `_006` (control) |         −0.8° |     1.3° |     1.950 m |          12 |
| Published                   |         +5.3° |     4.4° |     1.637 m |           3 |
| Offset −11.03°              |         +3.6° |     3.5° |     1.950 m |           7 |

The trial rows are continuous at the true spacing. The published map has missing areas and rows
that break at horizontal seams, and its short spacing shows the smear. The trial rows still run
4.4° off the control, the same residual as the first H2 `_006` offset trial. On these small
plots the rows follow the offset nearly one to one, so the images and positions do not set the
block heading. The published map of this RTK-fixed set is turned as well, so a survey median is
not a safe offset source even with RTK.

`trial-h2-0829-005-pose-1221-off15` repeats the run with the measured 4.4° added (−15.43°). It
ended with exit 0 (sparse 641 s, dense 1,661 s, sparse files unchanged, logs
`h2-005-off15-process.log`, `h2-005-off15-pose-gate.json`). On one new grid
(`look/h2005b/h2-montage.jpg`, `row_angle_h2005b.txt`):

| Map                         | Cameras from tags | Row direction | Tile RMS | Valid tiles |
| --------------------------- | ----------------: | ------------: | -------: | ----------: |
| 2026-07-20 `_006` (control) |                   |         −0.7° |     1.1° |          16 |
| Offset −11.03°              |           −11.23° |         +4.9° |     3.7° |           8 |
| Offset −15.43°              |           −14.02° |         +3.3° |     5.6° |           9 |

The cameras turned 2.8° for the 4.4° push, and the rows about 1.6°. The row measure of the
first pass moved 1.3° between the two grids, so on this plot it is good to about 1.5°. In both
passes the camera centres sit on the RTK positions (0.05 m and 0.10 m RMS, no turn). On this
RTK-fixed set the positions hold the block against the 2° prior, so the two-pass offset does
not move the map one to one, as it did on H2 `_006` without RTK. We did not find why the
positions and images put the rows 3° to 5° off. The published incremental run, without a tag
prior, puts them 6° off.

H2 `_005` flew the same 27 m plot as `_006`, 20 minutes earlier. The `_006` offset map
(`off27`) covers 508,878 to 508,908 m east and 4,256,391 to 4,256,419 m north, and the `_005`
maps cover 508,881 to 508,907 m and 4,256,389 to 4,256,414 m. Both `_005` trial maps have
continuous rows at the true spacing, unlike the published map.

### Ca-Cc 2026-08-07 `_001` trial

`trial-cacc-0807-001-pose-1221` runs the recipe without an offset. Its 1,948 files and 18.3 GiB
give the full profile, which found no near node at 20:03 PT. The trial uses the balanced
profile (16 CPU, 192 GiB) in us-mountain.

The first Pod started on a Montana node and stalled on reads from the West claim. In 33 min it
used 0.02 cores and loaded no images. We saved its logs
(`trial-cacc-0807-001-pose-1221-first-process.log`), deleted the Job, and started
`trial-cacc-0807-001-pose-1221-w` in us-west. That run reached the dense stage on
chi-dgx-node04 at 22:00 PT. The first workspace (19 GB of images) stays until the review.

## Time-line gate

A set that drifts in flight fails a gate on the set median, even when the poses are good. The
gate now fits the heading difference (reconstruction minus tag) against capture time from the
`DJI_YYYYMMDDHHMMSS_` name stamp. A second fit drops cameras more than 10° from the first line.
A camera is bad when it is more than 20° from the line, or its tilt is more than 20° off the
tag. The set passes with no bad cameras, at least 95% of cameras within 3° of the line, and at
least 95% of cameras kept. `pose_gate.py` holds the gate, and `gate_rescore.txt` scores the
saved gates both ways:

| Record                   | Within 3° of median | Within 3° of line |   RMS | Old  | New  |
| ------------------------ | ------------------: | ----------------: | ----: | ---- | ---- |
| H2 `_006` σ 2°           |               0.552 |             0.875 | 1.85° | fail | fail |
| H2 `_006` σ 0.5°         |               0.594 |             0.880 | 1.87° | fail | fail |
| H2 `_006` offset −22.75° |               0.557 |             0.969 | 1.26° | fail | pass |
| H2 `_006` offset −27.15° |               0.526 |             0.953 | 1.31° | fail | pass |
| H2 `_005` offset −11.03° |               0.813 |             0.973 | 1.19° | fail | pass |
| H2 `_005` offset −15.43° |               0.827 |             0.933 | 1.60° | fail | fail |

## H2 2025-08-29 `_006` publish

We replaced the published `_006` map with the −27.15° trial map on December 21. No publish path
replaces an occupied key, so [publish_fix.py](publish_fix.py) writes a one-off Job
(`catalog-pose-publish-h2-006-1221`, `publish-h2-006.log`):

1. Copy the published prefix to `_backups/catalog-pose-fix-1221/` and compare the key and size
   lists. The archive holds 1,682 objects and 17,238,502,539 bytes. Its list is
   `_backups/catalog-pose-fix-1221/manifests/`.
2. Build the COG with the production options (DEFLATE, predictor 2, 512 px blocks, average
   overviews). The COG has 4,310,296,077 bytes, 16,967 × 15,710 px, and five bands.
3. Copy the trial outputs (orthophoto, reconstructions, image lists, gate, logs) to
   `derivatives/odm-pose-1221/` under the published prefix.
4. Copy the COG over `odm_orthophoto.cog.tif`, compare the size, and read it back over public
   HTTPS.

The first Pod was evicted at step 2, because the 40 GiB work volume counts against the
container storage limit of 2 GiB. The archive was complete and the published COG was unchanged.
The second Pod used a 40 GiB request and a 48 GiB limit, kept the matching archive, and
finished at 21:52 PT.

`catalog_swap.py` then updated the catalog record and the STAC item in `map-dagster-webserver`.
It measures bbox, geometry, and boundary coverage from the new COG with the production
functions. A dry run on the old COG gave the stored coverage (5.29%) back. The write changed
bbox, geometry, coverage (5.72%), processed date, and processing metadata, and both read-backs
matched (`catalog-swap-h2-006-write.jsonl`).

We restarted `deployment/map-titiler`, because TiTiler caches the file in each process. For
about three minutes after the restart, `/titiler/cog/info` through the frontend gave 504 and
the new Pod logged no request. After that, the same call took 0.4 s and gave the new bounds
(`publish-h2-006-verify.txt`, `stac-item-h2-006-after.json`).

The plot is 29.9 × 27.8 m. The map UI hides a map with both sides under 50 m
(`isTinyOrthomosaicCog`), and we keep both H2 maps hidden.

## H2 2025-08-29 `_005` publish

We chose the −11.03° map, because it passes the time-line gate and has the true row spacing.
The same Job steps replaced the published `_005` map on December 21
(`catalog-pose-publish-h2-005-1221`, `publish-h2-005.log`). The archive holds 736 objects and
10,174,626,381 bytes. The COG has 2,603,256,549 bytes and 12,198 × 12,762 px. The Job finished
at 22:25 PT.

The catalog write raised the H2 coverage from 3.44% to 4.40%
(`catalog-swap-h2-005-write.jsonl`). The new bbox (23.9 × 25.1 m) is smaller than the old
stored bbox (30.6 × 31.1 m), but the old bbox did not come from the old COG, whose outline was
20.0 × 23.9 m. The `_006` record had the same mismatch: a dry run on its old COG gave the old
outline, not the stored bbox. After the TiTiler restart, the first call through the site
returned the new bounds in 0.9 s (`publish-h2-005-verify.txt`, `stac-item-h2-005-after.json`).
The map stays hidden in the map UI.

## Combined products

The Big-1 to Big-4 2026-07-27 product joins three cross-block folders (7,748 four-band files,
1,937 shots). `trial-big-0727-joint-pose-1221` needs the full profile (32 CPU, 320 GiB) in
us-west. It waited about 2 h for a node and reached reconstruction at 00:33 PT on December 22.

### Big 2026-07-27 joint result

The trial finished at 11:45 PT on December 22 with exit code 0. The three flights are
12:04–12:31 (685 shots), 12:38–13:05 (735), and 13:11–13:30 (517).

| Measure        | Value                                 |
| -------------- | ------------------------------------- |
| Model          | 1 component, 1,937 of 1,937 shots     |
| Points         | 2.42 M                                |
| Reprojection   | 0.56 px                               |
| GPS fit        | mean 0.35 m, CE90 0.54 m, LE90 0.18 m |
| Orthophoto     | 4.0 cm, 45,698 × 38,345 px, 14.2 GB   |
| Geometry guard | passed                                |

We cut 80 m crops at full resolution where flights 2 and 3 overlap, where flights 1 and 2
overlap, and inside flight 1 as a control. The rows run through both overlaps with no step or
double row. A faint brightness band in the flight 2 and 3 crop comes from exposure, not from
geometry. The local review page is `aug7-ortho-review-1221/big-0727-joint/`. The published July
27 joint map stayed on hold (decision of December 7) until we chose to publish this result.

#### Rows against the block maps

The four per-block maps of July 27 are clean, so they serve as controls. Reader Pod
`big-joint-look-1222` rendered the trial, the old published joint map, and the four block maps
on the trial grid at 10 cm at 11:59 PT on December 22, before the publish of 12:43 PT.
`row_angle.py` measured each 30 m tile, and `row_compare.py` takes the difference from the
control on the tiles where both maps show rows (spacing 1.5 to 3.5 m) (row-compare.txt
(`look/big0727/row-compare.txt`)):

| Block | Shared tiles | Trial − control     | Old published − control                    |
| ----- | -----------: | ------------------- | ------------------------------------------ |
| Big-1 |          208 | RMS 0.5°, 0 over 5° | RMS 0.7°, 0 over 5°                        |
| Big-2 |          200 | RMS 1.5°, 1 over 5° | median −6.2°, RMS 8.2°, 126 of 155 over 5° |
| Big-3 |           84 | RMS 0.9°, 0 over 5° | median −5.5°, RMS 6.5°, 36 of 64 over 5°   |
| Big-4 |          190 | RMS 0.6°, 0 over 5° | rows in only 4 tiles                       |

The trial covers 1,553 of the 1,567 control tiles, and the old published map covers 1,524. The
old map also covers 492 tiles outside every block, and only 23 of them show rows.
crop-choice.txt (`look/big0727/crop-choice.txt`) lists the tiles where the old map turns its
rows most (46.8° in Big-2, 15.3° in Big-3) and a Big-4 tile where it shows no rows. We stopped
the crop renders at the publish, because a read of the published key then returns the trial.
The 0.5 m overviews of the trial, the old map, and Big-1 to Big-3 are in `look/big0727/`. We
deleted the reader Pod (UID `ca69df69-ac76-4d2c-a057-2311d09aea35`) at 12:45 PT and kept its
spec (`big-look-pod-final.yaml`).

#### Publish

On December 22 we chose to publish the joint trial as it is. A spot near Q looked odd at the
zoom we could reach, likely from compression. The first Job stopped when node `k8s-haosu-12`
went NotReady at 12:52 PT, with production unchanged and 174 of 15,706 objects in the archive.
[publish_fix.py](publish_fix.py) now resumes step 1: an archive may hold only keys of the
source, a copy-only sync fills it, and a full compare checks it. A Pod that a disruption stops
no longer fails the Job. The rerun `catalog-pose-publish-big0727-1221-r2` lost its first Pod
the same way. Its second Pod found all 15,706 objects (223.5 GB), passed the compare, and
replaced the COG (18,997,986,719 bytes, 45,698 × 38,345 px) at 14:31 PT.

We then lifted the hold of December 7 with the hold script's restore mode
(`big0727-unhold.jsonl`, held state in `big0727-held-state.json`) and pointed the record at the
new source. The writes changed the same keys as the other publishes, and both read-backs
matched (`catalog-swap-big0727-write.jsonl`). The coverage review gives 99.99% to 100% of each
Big boundary. After the TiTiler restart at 14:37 PT, the COG info and a zoom 19 tile answered
200 through the site (checks (`publish-big0727-verify.txt`), item
(`stac-item-big0727-after.json`)).

### Cd 2025-12-13 contribution repair

The product joins the `_003` and `_004` folders (2,416 files, the same 604 shots as the clean
`images` product). `trial-cd1213-repair-pose-1221` ran with the balanced profile and no offset,
because the tags of this flight do not drift. It finished at 00:24 PT on December 22 (sparse
3,188 s, dense 6,488 s, process log (`trial-cd1213-repair-pose-1221-process.log`)). All 604
shots are within 3° of the time line (RMS 0.57°), and the median tilt gap is 0.62°. The
published repair map has 40 bad cameras of 602.

`compare_onto.py` now renders a source without a NIR band in true color, so the RGB `images`
map can be the control, and `--fine` sets the crop resolution. Row direction from 30 m tiles at
10 cm (`row_angle_cd1213.txt`):

| Map              | Row direction | Tile RMS | Tile deviation max |
| ---------------- | ------------: | -------: | -----------------: |
| `images` control |        +31.0° |     1.6° |               4.7° |
| Published repair |        +29.6° |     4.6° |              13.3° |
| Rerun            |        +30.8° |     2.4° |               6.8° |
| `_003` folder    |        +30.6° |     3.3° |               8.2° |

The spacing measure gives 1.07 m on the color infrared renders and 2.12 m on the RGB control.
The vine rows and the cover crop both show bright in NIR, so the spectrum peaks at half the row
spacing. In three 12 m crops at 1 cm, the published repair map tears into warped triangles, and
the rerun has whole rows that match the control.

The published prefix holds the COG (13,263,780,890 bytes) and the old ODM outputs in
`derivatives/odm/` (4,970 objects, 78.3 GB). The publish Job replaces only the COG.

### Ca-Cc 2026-08-07 `_001` result

`trial-cacc-0807-001-pose-1221-w` finished at 00:38 PT on December 22 (sparse 3,714 s, dense
9,309 s, process log (`trial-cacc-0807-001-pose-1221-w-process.log`)). It keeps 485 of 487
shots, every camera is within 3° of the set median, and the median tilt gap is 0.29°. This Job
ran the median gate, which is the stricter test for a set whose tags do not drift far. Row
direction from 30 m tiles at 10 cm (`row_angle_cacc0807.txt`):

| Map            | Row direction | Tile RMS | Valid tiles | Spacing |
| -------------- | ------------: | -------: | ----------: | ------: |
| July 3 control |        +28.2° |     0.6° |          47 | 2.128 m |
| Published      |        +27.2° |     2.2° |          35 | 2.136 m |
| Rerun          |        +29.4° |     0.7° |          46 | 2.098 m |

The published map has four holes and long smears. The rerun is whole and as even as the
control, but it sits 1.2° off the control and its spacing is 1.4% shorter. The flight has no
RTK. The published prefix holds the COG (21,973,070,162 bytes) and the old ODM outputs, 4,002
objects and 110 GB in all.

## Cd and Ca-Cc publish

On December 22 we approved both replacements, each with an archive of the whole published
prefix. The first two Jobs stopped at step 0 at 07:12 PT, before any copy, because only trials
with a heading offset write `images.tags.json` (Cd (`publish-cd1213-attempt1.log`), Ca-Cc
(`publish-cacc0807-attempt1.log`)). [publish_fix.py](publish_fix.py) now copies that file only
when it exists, lists every missing output in one pass, and gives the Job 4 h for the larger
archives.

| Set                     | Archive                              | COG                                      | Job end  | Coverage before  | Coverage after |
| ----------------------- | ------------------------------------ | ---------------------------------------- | -------- | ---------------- | -------------- |
| Cd 2025-12-13 repair    | 4,971 objects, 91,592,888,548 bytes  | 12,572,989,444 bytes, 31,509 × 42,664 px | 07:44 PT | none             | Cd 99.99%      |
| Ca-Cc 2026-08-07 `_001` | 4,002 objects, 110,075,832,793 bytes | 16,713,588,228 bytes, 37,044 × 47,290 px | 07:54 PT | C High PG 93.87% | 99.89%         |

Logs: `publish-cd1213.log` and `publish-cacc0807.log`. The catalog writes at 07:57 PT changed
the same keys as the H2 writes, and both read-backs matched (Cd
(`catalog-swap-cd1213-write.jsonl`), Ca-Cc (`catalog-swap-cacc0807-write.jsonl`)). After the
TiTiler restart at 07:58 PT, the COG info and a zoom 19 tile of each map answered 200 through
the site (checks (`publish-cd-cacc-verify.txt`), Cd item (`stac-item-cd1213-after.json`), Ca-Cc
item (`stac-item-cacc0807-after.json`)). Both maps show on the map.

## Review page

`review_page.py` writes `../aug7-ortho-review-1221/catalog-fix.html` with the published map,
the trial maps, and a clean control of each set on one grid. We delete no trial workspace until
the review of each set.
