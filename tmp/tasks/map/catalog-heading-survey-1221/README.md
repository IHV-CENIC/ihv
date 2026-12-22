# Catalog camera pose survey, December 21

We checked the camera poses of every published ODM set against the DJI tags of its source
images. The question: which catalog orthophotos have bent or warped rows like August 7 v3, and
need a new run. The survey only reads S3. It changes nothing.

## Result

| Group           | Sets | Meaning                                                             |
| --------------- | ---- | ------------------------------------------------------------------- |
| A broken poses  | 15   | 5% or more of the cameras point more than 20° away from their tags  |
| B heading drift | 3    | Under 90% of the headings are within 5° of the set median           |
| C minor         | 50   | A few bad cameras (at most 2.5%), or a noisy reference              |
| D clean         | 84   | Over 95% of the headings within 3° of the set median, no bad camera |

The August 7 OPK frame fault did not cause any of these. That fault changes only the start
poses of triangulation, and every catalog set came from incremental SfM. Groups A and B are a
different failure: incremental SfM lost the orientation of part of the cameras. In the worst
sets, the reconstruction points some cameras at the horizon or at the sky, while the tags say
−60°.

### Group A: broken poses

| Bad | Share | Within 5° |  Tilt | Set                                                                             |
| --: | ----: | --------: | ----: | ------------------------------------------------------------------------------- |
|  84 | 49.4% |     0.512 |  −60° | BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007                                   |
|  55 | 49.1% |     0.589 |  −60° | BLOCKS/E/2025-12-13/m3m/DJI_202512131430_001                                    |
|  24 | 43.6% |     0.564 |  −60° | BLOCKS/H5/2025-12-16/m3m/DJI_202512161645_010                                   |
|  18 | 40.0% |     0.556 |  −45° | BLOCKS/H2/2025-08-28/M3M/DJI_202508281444_003                                   |
|  43 | 27.0% |     0.679 | nadir | BLOCKS/H2/2025-08-29/M3M/DJI_202508291500_006                                   |
|  13 | 26.5% |     0.694 |  −60° | BLOCKS/Cd/2025-12-17/m3m/DJI_202512171409_015                                   |
|  37 | 25.5% |     0.621 |  −60° | BLOCKS/Cd/2025-12-17/m3m/DJI_202512171148_011                                   |
|  77 | 22.9% |     0.763 |  −60° | BLOCKS/H4/2025-12-16/m3m/DJI_202512161357_008                                   |
| 410 | 21.3% |     0.802 | nadir | UGCS/Big-1+Big-2+Big-3+Big-4/2026-07-27/m3m/mission-2026-07-27-…-still-boundary |
| 112 | 20.4% |     0.753 |  −60° | BLOCKS/Cd/2025-12-17/m3m/DJI_202512171218_012                                   |
|  85 | 19.0% |     0.781 |  −60° | BLOCKS/Cd/2025-12-17/m3m/DJI_202512171325_014                                   |
|  78 | 18.5% |     0.800 |  −60° | BLOCKS/E/2025-12-13/m3m/DJI_202512131502_002                                    |
|  84 | 17.6% |     0.780 |  −60° | BLOCKS/Cd/2025-12-17/m3m/DJI_202512171252_013                                   |
|  40 |  6.6% |     0.934 | nadir | BLOCKS/Cd/2025-12-13/m3m/mission-2025-12-13-cd-contribution-repair              |
|  14 |  5.4% |     0.946 |  −45° | BLOCKS/H4/2026-01-07/m3m/DJI_202601071353_001                                   |

Twelve of the 25 oblique sets are in group A. Most of them are December 2025 multispectral
flights at −60°. Of the other 13 oblique sets, 9 are clean: the February and March 2026 sets at
−65°, H4 and H5 2026-01-08 at −60°, and H5 2025-12-16 `_009`. The two Ce 2025-12-16 sets are in
group B, and two −45° sets are in group C with no bad camera. Three of the 127 nadir sets are
in group A.

### Group B: heading drift

| Within 3° | Within 5° | Set median |  Tilt | Set                                           |
| --------: | --------: | ---------: | ----: | --------------------------------------------- |
|     0.667 |     0.842 |     −11.0° | nadir | BLOCKS/H2/2025-08-29/M3M/DJI_202508291436_005 |
|     0.234 |     0.373 |     −11.3° |  −60° | BLOCKS/Ce/2025-12-16/m3m/DJI_202512161124_005 |
|     0.412 |     0.754 |      −7.9° |  −60° | BLOCKS/Ce/2025-12-16/m3m/DJI_202512161206_006 |

These cameras keep their tilt but turn by 3° to 20°. A turn that changes along a flight line
bends the rows.

### Group C: minor

- 29 sets are UGCS missions whose sources are not under `IHV/SORTED`. Their reference is the
  ODM `images.json` flight yaw. On the July 3 control its 95th percentile gap to the gimbal tag
  is 6.5°. None has a bad camera. We read them as clean.
- `UGCS/Ca-Cc/2026-08-07/m3m/DJI_202608071139_001` has 11 bad cameras (2.5%) and only 78% of
  its headings within 3°. It is the one group C set to look at on the map.
- The other 20 sets have 1 to 8 bad cameras each, mostly at line ends.

The full table is [ranked.txt](ranked.txt). [ranked.jsonl](ranked.jsonl) has one record per
set.

## Method

1. [sets.txt](sets.txt) lists the 152 published sets with both `opensfm/reconstruction.json`
   and an orthophoto. The two Cd 2025-12-13 sets `DJI_…_003` and `_004` have only an
   orthophoto, so the survey skips them.
2. [survey4.py](survey4.py) reads each reconstruction and takes the shots of one band (G for
   multispectral sets). For each shot it computes the compass heading of the image top and the
   elevation of the optical axis.
3. It reads the DJI tags from the first bytes of each source image under `IHV/SORTED`. The true
   heading is `GimbalYawDegree`, plus 180° when `GimbalRollDegree` is near 180°. The true
   elevation is `GimbalPitchDegree`.
4. When fewer than half of the sources are found, the reference is the `images.json` yaw and
   pitch.
5. [classify.py](classify.py) measures the heading spread around each set's own median, because
   clean sets also show a steady offset of about −1° to −1.5°. A steady offset does not bend
   rows. A camera is bad when its heading is more than 20° from the median or its elevation is
   more than 20° from the tag.

The survey ran in the West Pod `catalog-heading-survey-1221` ([YAML](survey-pod.yaml)) with 32
read threads. The pitch pass took about 30 minutes. `survey.jsonl`, `survey2.jsonl`, and
`survey3.jsonl` are the earlier heading-only passes. [probe_flips.py](probe_flips.py) printed
the tags and reconstructed axes of the cameras that sat about 180° off on two oblique sets. On
H4 2025-12-16 `_008` it showed cameras with tag pitch −60° that the reconstruction points at
−7°, −90°, and +57°.

## Proposed regeneration

We bring this list to review before any production run.

1. Trial two group A sets with the August 7 recipe: the `ihv-odm` layer image, triangulation
   from gimbal-tag start poses, and the 2° heading prior. One oblique set
   (`Cd/2025-12-17/…_012`) and one nadir set (`H2/2025-08-29/…_006`).
2. Gate each trial on the survey measures: no bad camera, and 95% of headings within 3° of the
   median. Then check the rows on the review page against the published orthophoto.
3. If both pass, run the 18 group A and B sets in production with the same recipe.
4. Look at `Ca-Cc/2026-08-07/…_001` on the map. Add it to the run only if its rows bend.

The trial recipe sets its heading prior only. The oblique trial shows whether gimbal-tag start
poses also hold the tilt.
