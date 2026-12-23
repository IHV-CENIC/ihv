# Catalog quality work, December 22

On December 22 we asked for five things after the
[catalog pose survey](../catalog-heading-survey-1221/README.md):

1. Rerun and replace the 14 oblique maps with broken or drifting poses, and hold them until
   then.
2. Check every published map for bent rows and holes, and correct what we can.
3. Move the 6 unsorted sets that are ready.
4. Review the 69 unsorted sets that need a block decision.
5. Review the sorted tree for sets that we should split or combine to cover whole blocks.

Times are Pacific.

## Holds on the oblique maps

[hold_maps.py](hold_maps.py) copies the three holds that already existed (March 3 G+N, March 25
F, and the July 27 combined Big map). The catalog record gets `processing_state: needs_review`.
The STAC item loses its assets, so the map draws no raster, and gets `ihv:quality_hold`,
`ihv:processing_state`, and `ihv:quality_hold_reason`. The COG in S3 does not change.

[holds.tsv](holds.tsv) names the 14 maps and the reason of each, from the survey counts. The
dry run passed for all 14. The write started at 07:47. Every record and item read back as
written, and the public STAC search returns the items with no asset
([holds-write.jsonl](holds-write.jsonl)). Each line of that file keeps the record and item from
before the hold, and `hold_maps.py restore` puts them back.

Ce 2025-12-16 `_005` also has an alternate map, `odm_orthophoto.legacy-cd.cog.tif`. The survey
did not measure it, because no camera model sits beside it. It stays published, and the row
sweep checks it.

## I360 moves

The 6 ready sets are row videos from October 16 and 17, each with one block: B North, P, F, Ca,
Cc, and Cb. Nothing else reads them from the upload area. `operator_review_actions_job` with
the six set IDs approved ran a dry run (`883913da`, 07:44), then the move (`8cf8790b`, 07:46 to
07:57). It moved 14 objects, 188,208,870,127 bytes, with no failure.

The bucket keeps versions and has no expiry rule, so each moved original stays as an earlier
version behind a delete marker. Each destination has the size of its original. The ETags differ
only in the part count of the multipart copy ([check](i360-moves-verify.txt)). The run also
wrote the alignment script for the backup Mac,
`align_local_sorted_to_s3_moves-20261222T154651Z-002.sh`.

## Row and hole sweep

[sweep.py](sweep.py) reads one vegetation band of each public map at 10 cm. It measures the row
direction in 30 m tiles that lie at least 90% in one block, and reports for each block the RMS,
95th percentile, and maximum deviation from that block's mean direction. It also counts holes
that valid pixels enclose. [blocks.geojson](blocks.geojson) holds the 39 block outlines from
PostGIS.

The July 3 Ca-Cc map, our clean control, gave an RMS of 0.95° in Ca, 0.57° in Cb, and 1.19° in
Cc. The sweep covers the 144 public maps with an asset ([maps.jsonl](maps.jsonl)) and the two
archived maps that we replaced on December 22, as known bad cases
([maps-sweep.jsonl](maps-sweep.jsonl)).

The first run, in the read-only Pod [sweep-pod.yaml](sweep-pod.yaml), did not finish. The Pod
command was a sleep of 5.8 hours, and NRP limits a bare Pod to 6 hours. The Pod ended at 13:50
PT with the sweep still running, and its output was in an `emptyDir`, so we lost it. The Job
`catalog-quality-sweep-1222-r2` then landed on `nautilus-it-gpu06.fullerton.edu`, a node on our
core-services exclusion list. That node could not finish a TLS handshake with the S3 endpoint,
and its first 8 maps failed after 26 minutes. We deleted that Job. The Job
`catalog-quality-sweep-1222-r3` (generator `sweep_job.py`) started at 14:48 PT with the
core-services exclusions, a 20-second network check before the sweep, and a 12-hour deadline.
It prints each result line to its log, and a waiter saves the log every 2 minutes to
`sweep-r3.log`. It also logs the start and run time of each map and sets GDAL HTTP timeouts, so
a stalled read fails instead of holding a worker.

### Sweep results

The r3 Job ended at 16:27 PT on December 22 with all 146 maps read and no errors
([sweep.jsonl](sweep.jsonl)). Blocks differ: the typical row RMS runs from 0.2° in blocks 1 and
2 to 2.2° in block I, whose rows change direction. So [flag_sweep.py](flag_sweep.py) judges
each block against its own history over the maps where it has at least 5 tiles. A block is bent
when its RMS exceeds twice its typical RMS and its typical RMS plus 1°. It is turned when its
mean direction differs from the block median by more than 2.5 times its typical spread and
2.5°. A map has a hole flag when an enclosed hole exceeds 10 m². Both replaced maps fail these
rules in different ways. The old Cd 2025-12-13 map has straight rows (RMS 0.78°) but turns Cd
by 3.3°. The old Ca-Cc 2026-08-07 map bends Ca (2.75° against a typical 0.69°), turns it by
−3.5°, and has a 1,038 m² hole.

61 of the 144 public maps fail at least one rule ([sweep-flags.jsonl](sweep-flags.jsonl)): 103
turned blocks, 58 bent blocks, and 11 maps with a hole over 10 m². 34 maps fail badly, with a
block turned more than 5°, an RMS over 3°, or a hole over 100 m². They are 20 set maps and 14
Big route maps, most from May 27 to August 17, 2026. The list also holds the three H5
2025-08-27 maps, the E 2025-12-13 alternate, the Pix4D map of June 1 (P7 turned −18.6°, a 1,455
m² hole), and the C High PG boundary map of August 17 (a 1,722 m² hole). Within one map the
turn often changes sign from block to block (Big 1 on May 27: B North +5.8°, Cf −3.6°, block 2
−2.6°), so these maps are warped, not turned as a whole.

To check one flag by eye, we read an 80 × 50 m patch of block E at full detail from Big 3 June
22 (turned +6.6°) and from the clean Big 3 July 20 map. With the structure tensor, the June 22
rows run at −2.8°, and the four quarters of the patch range from −5.9° to +3.9° (coherence
0.30). The July 20 rows run at −12.5°, with quarters from −13.3° to −9.9° (coherence 0.60). The
June 22 rows look wavy, and its tree line sits about 2 to 3 m off. The spectral peak of
`preview_row_bearing.py` gave the same frequency bin for both patches, so it cannot tell maps
this close apart.

Limits: the Big 2026-07-27 joint map was on hold when we built `maps.jsonl`, so the sweep did
not read it. Block I turns too much from map to map (typical spread 8.3°) for a turn flag. The
rules take their baselines from these same maps, so a block that is bad in most maps would set
a bad baseline.

## Oblique trials

The generator in [../catalog-pose-trial-1221](../catalog-pose-trial-1221/gen_catalog_trial.py)
now has one entry for each oblique set. Three small sets qualify the recipe on oblique captures
first: H5 2025-12-16 `_010` and Cd 2025-12-17 `_015` at −60°, and H2 2025-08-28 `_003` at −45°.
They started at 08:01 in us-west with the compact profile and run their dense stages whatever
the gate says.

All three failed. The gate measured only the image-top heading and the axis tilt, and an
oblique camera can turn about its image x-axis and keep both values. So the gate counted few
bad cameras. We added a whole-rotation test to
[pose_gate.py](../../../../ingestion/odm/image/pose_gate.py): a camera is also bad when its
whole rotation is more than 20° from the tag attitude.

| Set                  | Cameras | Over 20°, old gate | Over 20°, whole rotation | Median whole rotation |
| -------------------- | ------: | -----------------: | -----------------------: | --------------------: |
| Cd 2025-12-17 `_015` |      56 |                 10 |                       48 |                 34.4° |
| H5 2025-12-16 `_010` |      59 |                 22 |                       52 |                 27.0° |
| H2 2025-08-28 `_003` |      78 |                  1 |                       61 |                 39.3° |

A gimbal holds roll near 0°, but the image x-axis of most reconstructed cameras sat 20° to 30°
off level. So the reconstructions were wrong, not the tags. The Cd `_015` set is a 30 × 35 m
waypoint mission in which the drone turned about 60° between shots.

Two more Cd `_015` trials held the cameras with a 0.5° prior, one of them with the lens model
fixed. The cameras ended further from the prior, a median of 40.3° and 38.9°. A tighter prior
that pushes cameras further away pointed at the prior itself. The reconstructed camera of shot
`0016` was exactly the transpose of its tag rotation.

The cause is a sign in `_anchor_to_shot` of
[ihv_rotation_prior.py](../../../../ingestion/odm/image/ihv_rotation_prior.py). The OpenSfM
bundle adjuster keeps each pose as a camera-to-world rotation (`CAM_TO_WORLD` in
`bundle/data/pose.h`), and the relative rotation residual is `log(Rij Ri^T Rj)`. Our term
assumed world-to-camera, so it held each camera at the transpose of its prior. A nadir rotation
equals its transpose, so the nadir trials and the published Cd and Ca-Cc reruns were held
correctly. An oblique rotation does not equal its transpose.

The build self-test now has a shot with no image data and a −60° prior. In a Pod of the current
image, the old module failed it at 57.9° and the fixed module passed at 0.000°. The other six
checks passed with both. We stopped the two 0.5° trials. Their logs are in
[../catalog-pose-trial-1221](../catalog-pose-trial-1221/).

Pipeline 99475 published the fixed image `ihv-odm@sha256:0da96a9c…` at 08:53 and passed lint,
build, test, and titiler-cases. Its build log shows all seven self-test checks pass. The Cd
`_015` qualifier ran again with the 2° prior on that image, from 08:53 to 09:09.

| Cd 2025-12-17 `_015`          |  Old image | Fixed image |
| ----------------------------- | ---------: | ----------: |
| Cameras over 20° from the tag |   48 of 56 |     0 of 56 |
| Median whole rotation         |      34.4° |        1.3° |
| Largest whole rotation        |      60.2° |        2.5° |
| Median image x-axis elevation | 20° to 30° |        0.5° |
| Sparse points                 |     12,363 |      14,461 |
| Pose gate bad cameras         |         10 |           0 |

The fixed orthophoto covers 374 m² at 2.6 mm per pixel, so the set flew at about 5 m. The held
map covered 402 m², so the footprints of the held maps give a fair size estimate.

For the five Cd 2025-12-17 sets we decided to run each set alone, then one combined run that we
choose on the measured footprints for the most coverage with the least overlap. On the held
maps, `_011`/`_012` (65% overlap) and `_012`/`_013` (47% overlap, `_013` adds 15%) break the
20% and 50% rule. `_015` overlaps `_014` by 23% and adds 2%, and it flew much lower.

Wave 1 started at 09:46 on the fixed image: Cd `_011`, `_012`, `_013`, and `_014`, and H5
`_010` and H2 `_003` again. Wave 2 runs the other seven sets: E `_001` and `_002`, Ce `_005`
and `_006`, H4 2025-12-16 `_007` and `_008`, and H4 2026-01-07 `_001`.

Wave 1 results on the fixed image. We score each set in the Pod
([obl_score_pod.py](../catalog-pose-trial-1221/obl_score_pod.py)) because the reconstructions
are too large to stream out.

| Set                  | Cameras in model | Over 20° | Median whole rotation | Largest | Median roll |
| -------------------- | ---------------: | -------: | --------------------: | ------: | ----------: |
| H2 2025-08-28 `_003` |        82 of 107 |        0 |                  1.4° |    3.1° |       -0.1° |
| H5 2025-12-16 `_010` |               59 |        0 |                  1.2° |    2.2° |        0.1° |
| Cd 2025-12-17 `_011` |              212 |        0 |                  1.3° |    4.0° |        0.5° |
| Cd 2025-12-17 `_012` |              626 |        0 |                  1.8° |    6.3° |        0.6° |
| Cd 2025-12-17 `_013` |              612 |        0 |                  2.7° |    8.3° |        0.4° |
| Cd 2025-12-17 `_014` |              531 |        0 |                  1.7° |    4.1° |        0.8° |

Cd `_012` ended at 13:08 PT after 3.0 hours. The previews of H5 and all four Cd sets show whole
rows. H2 `_003` smears because it flew close at −45°, although its poses are good.

Wave 2 started at 14:31 PT on the same fixed image: E 2025-12-13 `_001` and `_002`, Ce
2025-12-16 `_005` and `_006`, H4 2025-12-16 `_007` and `_008`, and H4 2026-01-07 `_001`. We
made its Job files from the committed repo at HEAD, so the uncommitted ODM edits in the shared
working tree are not in them. They differ from wave 1 only in the newer node exclusions and in
the moved pose gate, which now always exits 0 and records `gate_pass`. E `_002` and H4 `_008`
use the balanced profile, as the large Cd sets did.

To choose the combined Cd run, the Job `cd-footprints-1222` read the five fixed orthophotos on
the 1 m grid of the held-map footprints (`cd_footprints.py`). They have no overviews (2.3 to
2.7 mm per pixel), so the Job read all of each file. The fixed maps overlap far less than the
held maps did, because the bad poses had spread the held maps out:

| Set    | Fixed area | Held area | Share of block Cd |
| ------ | ---------: | --------: | ----------------: |
| `_011` |   1,684 m² |  1,756 m² |             11.8% |
| `_012` |   4,520 m² |  7,061 m² |             33.8% |
| `_013` |   4,274 m² |  5,213 m² |             30.2% |
| `_014` |   3,700 m² |  3,697 m² |             24.4% |
| `_015` |     371 m² |    402 m² |              2.3% |

The pairs overlap as follows: `_011`/`_012` 451 m² (27% of `_011`), `_012`/`_013` 7%, `_013`/
`_014` 4%, and `_014`/`_015` 23% of `_015`. All five cover 94.9% of block Cd with 6.8% of their
area doubled. `_011` to `_014` cover 93.3% with 6.4% doubled. `_015` adds 7.7% new area to
`_014` and overlaps it by 23%, so by our rule it stays apart. The combined run
`trial-obl-cd-251217-combined-pose-1222-fix` started at 14:59 PT with `_011` to `_014` (8,252
files, 2,063 shots) on the full profile, as the Big joint run did.

That run stopped at 15:22 PT on nautilus-it-cpu09 before ODM started. Its fetch lost four
`_013` downloads with "Max Retries Exceeded", and the Job allows no second Pod. The four
per-set runs fetched the same folders without trouble. The generator now tries each folder sync
up to three times and lets a trial avoid named nodes. The rerun
`trial-obl-cd-251217-combined-pose-1222-fix-r2` differs from the first Job only in its fetch
script and in cpu09 on its avoid list. It was queued at 15:24 PT and waits for a West node with
32 CPU and 320 GiB free. The first run left its partial download (`_011`, `_012`, and part of
`_013`, up to about 61 GB) in `/workspace/trial-obl-cd-251217-combined-pose-1222-fix` on the
claim `map-direct-odm-scratch-west-v1`. The generator stops on an existing folder, so the rerun
uses a new name. The partial folder stays until we approve its removal.

At 16:25 PT we moved the rerun to the balanced profile (16 CPU, 192 GiB), which changes only
resources and `--max-concurrency`. The balanced trials used about 5 GiB in their dense stage.
The rerun then stopped at once at its own space check: the scratch claim had 149 GiB free,
under the 300 GiB it needs.

### Scratch archive

No folder on the claim was older than two months (the oldest last changed on November 14), so a
two-month cutoff would free nothing. CephFS does not keep reliable access times, so we read
each folder's recursive change time. On December 22 we chose to archive and remove two sets:
the five trial folders we published on December 21 and 22 (748 GiB) and the 50 folders with no
change after November 22 (395 GiB, mostly November Splat work), listed in
[scratch-archive-candidates.txt](scratch-archive-candidates.txt). The failed combined partial
stays. The Job `scratch-archive-west-1222` ([generator](scratch_archive_job.py)) started at
16:37 PT on cph-dgx-node2. For each folder it copies every file to
`s3://ihv-cenic/_backups/odm-scratch-west-1222/<folder>/`, checks names, sizes, and the object
count, and removes the folder only when that check passes and nothing in it changed after our
16:25 PT listing. A waiter saves its log to `scratch-archive.log`.

| Wave 2 set           | Cameras in model | Over 20° | Median whole rotation | Largest | Median roll |
| -------------------- | ---------------: | -------: | --------------------: | ------: | ----------: |
| E 2025-12-13 `_001`  |       178 of 220 |        0 |                  0.3° |    4.4° |        0.0° |
| H4 2025-12-16 `_007` |       171 of 171 |        0 |                  0.8° |    2.9° |       −0.1° |
| Ce 2025-12-16 `_006` |       114 of 114 |        0 |                  7.8° |   17.0° |        0.1° |
| Ce 2025-12-16 `_005` |       258 of 264 |       13 |                 11.1° |   21.1° |        0.1° |
| H4 2026-01-07 `_001` |       260 of 260 |        0 |                  0.9° |    3.4° |        0.2° |
| E 2025-12-13 `_002`  |       545 of 565 |        0 |                  0.9° |    2.3° |        0.0° |

E `_001` ended at 14:59 PT after 28 minutes. Its preview shows straight, whole rows, but a
ragged outline with one detached piece.

H4 2025-12-16 `_007` ended at 15:29 PT after 58 minutes, 39 of them in the dense stages. Its
preview shows straight, whole rows over the full block, with one smeared patch over the trees
and building at the southern bend.

Ce 2025-12-16 `_006` ended at 15:31 PT after 60 minutes. It placed every shot, but 40 of them
turn more than 10° from their tags. Its preview shows straight, whole rows with a ragged west
edge. To tell a turned model from wrong tags, we compared the row direction of each trial
preview ([preview_row_bearing.py](preview_row_bearing.py), the strongest peak of the 2-D
spectrum) with the median row bearing of the clean published maps of the same block in the
first 46 maps of the sweep (RMS under 1.5°, at least 5 tiles):

| Trial preview        | Trial rows | Block reference |   Reference maps |
| -------------------- | ---------: | --------------: | ---------------: |
| Ce 2025-12-16 `_006` |      29.0° |      28.4° (Ce) |   8, 26.9°–29.5° |
| Ce 2025-12-16 `_005` |      29.6° |      28.4° (Ce) |                  |
| Cd 2025-12-17 `_011` |      29.5° |      29.0° (Cd) |   8, 27.7°–29.5° |
| Cd 2025-12-17 `_012` |      29.4° |      29.0° (Cd) |                  |
| Cd 2025-12-17 `_013` |      29.1° |      29.0° (Cd) |                  |
| Cd 2025-12-17 `_014` |      28.7° |      29.0° (Cd) |                  |
| E 2025-12-13 `_001`  |     −13.9° |      −12.5° (E) | 2, −13.4°–−11.6° |
| E 2025-12-13 `_002`  |     −13.3° |      −12.5° (E) |                  |

So the Ce `_006` model sits on the ground the right way, and its tags are off, probably from
crab in the wind. The H4 and H5 previews read exactly 0.0°, near their block references (H5
−2.1°, no clean H4 map yet). A peak at exactly zero can come from the coarse frequency grid of
a small preview. The H2 peak sits 87 px apart, too wide for rows. So we do not count those
three as checked. The tiled structure tensor of `row_angle.py` scatters by 13° to 39° RMS on
these 1,400 px previews, so it does not replace the spectrum here.

Ce 2025-12-16 `_005` ended at 15:53 PT after 82 minutes, 56 of them in the dense stages. It
placed 258 of 264 shots. The gate marked 12 of them bad, and 135 turn more than 10° from their
tags, the widest spread of any set so far. Its rows still run at 29.6°, within 1.2° of the
clean Ce maps, so here too the tags are off and the model is not. The preview shows straight,
whole rows over the vineyard and one small gap in the tree line on the north edge.

H4 2026-01-07 `_001` ended at 15:59 PT after 88 minutes, 67 of them in the dense stages. It
placed every shot within 3.4° of its tag. The January vines are bare, so the preview has low
contrast, but its rows run straight north to south (−0.6°) over the same outline as H4
2025-12-16 `_007`.

E 2025-12-13 `_002` ended at 16:23 PT after 112 minutes, 60 of them in the dense stages. It
placed 545 of 565 shots within 2.3° of their tags, and its rows run at −13.3°, inside the range
of the clean E maps. The preview shows straight, whole rows. Long tree shadows from the low
December sun cross its south half, and the west end is dark with a notch at the tree line.

On December 22 we decided on oblique orthophotos. The Cd `_015` result was much better than we
expected. If other oblique sets reach that quality, we can lift the filter that skips oblique
captures and make orthophotos from other drone captures. Each set still needs a quality review
before we publish it.

## Sorting review inputs

[reports/](reports/) holds copies of the nightly reports of December 21 and 22: the unsorted
review table (75 sets, 69 that need review) and the sorted tree findings (134 flagged sets, 32
set relations).

- The survey journal of December 5 reads 24 qualified multispectral sets straight from
  `IHV_UPLOAD/_unsorted/`. 21 of them feed 25 public survey products. A move changes the keys
  that the journal names, so we check how discovery treats a moved source before we move these
  sets.
- The 36 multispectral split candidates of the sorted tree are 25 UGCS Big route sets. Their
  flags are about field blocks, which every Big route crosses. 15 of the 31 sorted Big route
  sets sit in combined route folders.

[sorting-review.md](sorting-review.md) proposes a decision for each set that needs one: 25
unsorted Big route flights, 15 unsorted block flights, 28 videos, 1 I360 set, the 15
combined-route sorted sets, and 8 sorted block sets that may be route flights. 24 of the
unsorted Big route flights feed 39 published maps.

A move of a set that feeds a published map needs new code first. The survey keys each source by
its folder path. A moved set would be qualified again, would come back as a duplicate product,
and would fail registration with "Physical source identity collides with another URI". No code
updates a source path after a move.

## Sorting decisions

We decided each part of the sorting review on December 22. The decisions and the destination of
each row are in [sorting-review.md](sorting-review.md#decisions-of-december-22). In short:

- A move waits for a path-update step for the catalog, the survey journal, the map provenance,
  and the survey policy.
- Big route flights split by camera position into their routes:
  [counts per flight](route-split.json).
- Photo grids over touching blocks go to combined folders. Videos split by segment. Tours go to
  a new `TOURS/` folder.
- Stray images stay with their set but do not count in block or route decisions.

The review pages and their maps are local and not in Git. Each card drew the MRK capture
positions, or the SRT positions of each video segment, over the PostGIS block outlines.

Two decisions changed files on December 22. The recovery copy of the June 26 clips is in the
[recovery record](../june26-untrunc-1220/README.md#copy-to-the-sorted-sets). Three rows of the
live review decision sheet now have the action `ignore`: the two June 26 recovery folders and
the I360 false start `20261017_105523_002`. The sheet is
`/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv` on the
`map-dagster-data-west-v1` volume, which the WebDAV Deployment mounts. We kept the earlier
sheet beside it as `….csv.before-1222` (SHA-256 `1b4ef28d…`). The new sheet has SHA-256
`5c2e62ea…`. The review table job drops rows with `ignore`.
