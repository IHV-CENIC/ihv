# Reach of the DJI roll fault, December 21

Question: before we port the DJI roll fix and the triangulation setting into the production
direct ODM path, do other sets need them? The fault and the fix are in the
[August 7 trial record](../aug7-full-source-trial-1220/README.md#cause-odm-double-counts-the-dji-gimbal-roll).

Result: every M3M set carries the flipped priors, but no incremental run uses them in a way
that changes its output. Production runs only incremental SfM. So no published or queued set
needs the port or a rerun. The fix matters only for triangulation runs, and only the August 7 B
North and July 24 Ca–Cc trials use triangulation.

## Where ODM 3.6.2 reads the priors

The read-only Pod `odm-source-read-1221` ran the pinned ODM 3.6.2 image. In its OpenSfM source,
the OPK prior has two consumers:

- `reconstruction_helpers.reconstruction_from_metadata` sets the start pose of each shot. Only
  triangulation (`reconstruct_from_prior`) calls it.
- `pairs_selection.get_gps_opk_point` moves the point of each image along its viewing direction
  before pair selection. Pair selection runs for both algorithms.

ODM also reads a sensor pose for the sun-sensor correction, but that pose comes from the DLS
tags, and the correction runs only with `--radiometric-calibration camera+sun`. Production uses
`camera`.

The OpenSfM config of two production-path trials, `trial-big2-grouped-full-1220` and
`trial-july3-bnorth-rgb-full-1220-v2`, has `matching_graph_rounds: 50`,
`matching_gps_neighbors: 0`, and `reconstruction_algorithm: incremental`. So production pairs
come from `match_candidates_by_graph`, which keeps only the horizontal position of each point.

## Which sets carry the fault

[roll_scan.py](roll_scan.py) read each ODM metadata cache (`images.json`) on both scratch
claims from the reader Pod `aug7-ortho-review-1221`. It counts the DJI shots that the trial
patch changes: ODM pitch under 10° (nadir) and roll over 90°.

- 93 of 100 caches have flipped shots. All of them are M3M sets, multispectral and RGB, from 23
  capture days between February 8 and September 25, 2026.
- In each of them 38% to 54% of the nadir shots are flipped. These are the return legs.
- The 7 clean caches are the 6 patched August 7 and July 24 trials and one RGB trial,
  `odm-odm-metadata-rgb-trial-20260924`, with 0 of 665.

## Pair selection with stored and corrected priors

[pair_check.py](pair_check.py) ran in the ODM 3.6.2 image in the read-only Pod
`dji-roll-pair-check-1221`. For each of the 79 distinct caches without the patch, it took the
images of the match band. Then it called OpenSfM's own `match_candidates_by_graph` with 50
rounds three times: with the stored priors, with corrected priors, and with corrected priors
and another random seed. A corrected prior turns the shot back by 180° about the camera y axis:
omega ∓ 180°, −phi, and 180° − kappa.

| Measure                                          | Result                       |
| ------------------------------------------------ | ---------------------------- |
| Caches                                           | 79, 37,362 images            |
| Flipped images                                   | 17,740                       |
| Same pair altitude, stored and corrected         | 79 of 79                     |
| Same candidate pairs, stored and corrected       | 79 of 79                     |
| Shared pairs between two seeds, corrected priors | 83.6% to 91.1%, median 88.6% |

A flipped nadir prior points straight up, and a correct one points straight down. Pair
selection divides the viewing direction by its vertical part, so both give the same horizontal
offset. The stored priors therefore give the same pairs, and the normal seed noise is larger
than any effect of the fault.

## Decision for the production port

The port stays as the map TODO item describes it: an option for triangulation runs only, with
tests. It does not need a rollout to other sets, and it waits for our decisions on August 7 B
North and July 24 Ca–Cc. A new set that fragments under incremental SfM and needs triangulation
would need the roll fix too, because every M3M set has the fault.

Local files (untracked): `roll-scan.json`, `pair-check.json`, `pair-check-inputs.txt`, and the
Pod YAML files. We deleted both Pods after the copies.
