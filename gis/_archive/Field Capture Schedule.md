# Field Capture Schedule

This schedule uses the current GIS assets in the repo to turn block priority, sensor placement,
and acreage into repeatable drone-flight and i360-recording plans.

## Inputs

- Sensor blocks come from [IHV Sensors.csv](../data/IHV%20Sensors.csv).
- Block acreage and styling come from the current checked-in `IHV*.kmz` export in this folder.
- Estimated flight time is anchored to recent photogrammetry routes over `P` and `Ca`:
  `52 minutes / 10.79 acres`, or about `4.82 minutes per acre`.
- Published estimates keep `P = 21 minutes` and `Ca = 31 minutes` as measured values, then
  scale the remaining blocks from that acreage rate.
- Estimated i360 recording time is currently scaled from a single trusted full-block H4 pass.
- The active calibration is: `H4 = 1.52 acres`, `1.8 miles walked`, `25 minutes/mile`, for a
  total of `45 minutes`, or about `29.61 i360 minutes per acre`.
- The checked-in `H5` videos in [field_capture/metadata_dumps](../field_capture/metadata_dumps)
  are still excluded from calibration because they are GPS-tagged partial clips, not validated
  full-block passes.
- Until more GPS-backed full-block i360 passes are recorded, the H4 walk is the sole metric
  used for estate-wide i360 estimates.
- A `50%` time buffer is included in the planning tables below to account for setup, battery
  swaps, repositioning, and other field overhead.
- `Office` sensor rows are excluded because they are not vineyard blocks. Block `I` has an
  installed sensor, but it is intentionally kept in Tier 3 because it has no grapes and should
  not consume Tier 1 monitoring capacity.

## Priority Rules

1. Tier 1: blocks with installed sensors.
2. Tier 2: 'focus' blocks identified by IHV without sensors (green shading in the KMZ).
3. Tier 3: lower-priority blocks.

## Tier Totals

- Tier 1: 5 blocks, `2.09` drone hours, `3.13` hours with drone buffer, `12.82` i360 hours.
  Weekly core monitoring loop.
- Tier 2: 8 blocks, `3.25` drone hours, `4.88` hours with drone buffer, `19.99` i360 hours. Add
  on top of Tier 1 when capacity allows.
- Tier 3: 26 blocks, `7.67` drone hours, `11.51` hours with drone buffer, `47.14` i360 hours.
  Red-outline and non-bearing blocks.
- All tiers: 39 blocks, `13.02` drone hours, `19.52` hours with drone buffer, `79.96` i360
  hours. Full sweep once.

## Block Estimates

### Tier 1: Sensor Blocks

| Block   | Acres | Drone est. minutes | Minutes w/ 50% buffer | i360 est. minutes | Sensor count | Notes                  |
| ------- | ----: | -----------------: | --------------------: | ----------------: | -----------: | ---------------------- |
| B North |  7.51 |               36.2 |                  54.3 |             222.3 |            4 | Highest sensor density |
| Ca      |  5.97 |               31.0 |                  46.5 |             176.7 |            1 | Measured route time    |
| P       |  4.82 |               21.0 |                  31.5 |             142.7 |            4 | Measured route time    |
| F       |  4.51 |               21.7 |                  32.6 |             133.5 |            4 | Sensor block           |
| Cc      |  3.18 |               15.3 |                  23.0 |              94.1 |            2 | Sensor block           |

Suggested weekly split for the sensor loop:

- Day A: `B North + Ca` = about `1.68 hours` with buffer
- Day B: `P + F + Cc` = about `1.45 hours` with buffer

### Tier 2: 'focus' blocks

| Block | Acres | Drone est. minutes | Minutes w/ 50% buffer | i360 est. minutes |
| ----- | ----: | -----------------: | --------------------: | ----------------: |
| G     | 11.29 |               54.4 |                  81.6 |             334.2 |
| H5    |  7.30 |               35.2 |                  52.8 |             216.1 |
| N     |  4.94 |               23.8 |                  35.7 |             146.2 |
| E     |  4.63 |               22.3 |                  33.5 |             137.1 |
| Cb    |  4.11 |               19.8 |                  29.7 |             121.7 |
| Ce    |  3.77 |               18.2 |                  27.3 |             111.6 |
| Cd    |  2.96 |               14.3 |                  21.5 |              87.6 |
| H4    |  1.52 |                7.3 |                  11.0 |              45.0 |

### Tier 3: Lower-Priority Blocks

| Block      | Acres | Drone est. minutes | Minutes w/ 50% buffer | i360 est. minutes |
| ---------- | ----: | -----------------: | --------------------: | ----------------: |
| I          |  7.26 |               35.0 |                  52.5 |             214.9 |
| C1         |  8.36 |               40.3 |                  60.5 |             247.5 |
| L          |  7.71 |               37.2 |                  55.8 |             228.3 |
| P2         |  6.27 |               30.2 |                  45.3 |             185.6 |
| P7         |  5.37 |               25.9 |                  38.9 |             159.0 |
| O          |  5.20 |               25.1 |                  37.7 |             153.9 |
| B South    |  5.15 |               24.8 |                  37.2 |             152.5 |
| P6         |  4.96 |               23.9 |                  35.9 |             146.8 |
| C3         |  4.86 |               23.4 |                  35.1 |             143.9 |
| C8         |  4.35 |               21.0 |                  31.5 |             128.8 |
| C4         |  3.45 |               16.6 |                  24.9 |             102.1 |
| M          |  3.31 |               16.0 |                  24.0 |              98.0 |
| H1         |  2.99 |               14.4 |                  21.6 |              88.5 |
| 1          |  2.94 |               14.2 |                  21.3 |              87.0 |
| Train Barn |  2.67 |               12.9 |                  19.4 |              79.0 |
| H3         |  2.62 |               12.6 |                  18.9 |              77.6 |
| H2         |  2.59 |               12.5 |                  18.8 |              76.7 |
| Q          |  2.51 |               12.1 |                  18.2 |              74.3 |
| 2          |  2.30 |               11.1 |                  16.7 |              68.1 |
| Triangle A |  1.92 |                9.3 |                  14.0 |              56.8 |
| J1         |  1.89 |                9.1 |                  13.7 |              56.0 |
| Cf         |  1.82 |                8.8 |                  13.2 |              53.9 |
| J2         |  1.82 |                8.8 |                  13.2 |              53.9 |
| H6         |  1.57 |                7.6 |                  11.4 |              46.5 |
| C5         |  0.94 |                4.5 |                   6.8 |              27.8 |
| P9         |  0.71 |                3.4 |                   5.1 |              21.0 |

## Cadence Options

These cycle times use the `50%` buffered hours for operational planning.

| Weekly flight capacity | Tier 1 cycle | Tiers 1-2 cycle | Full-estate cycle |
| ---------------------- | -----------: | --------------: | ----------------: |
| 8 hours/week           |   0.39 weeks |      1.00 weeks |        2.44 weeks |
| 12 hours/week          |   0.26 weeks |      0.67 weeks |        1.63 weeks |
| 16 hours/week          |   0.20 weeks |      0.50 weeks |        1.22 weeks |

## i360 Recording Calibration

- The checked-in duration evidence currently consists of two GPS-contained `H5` videos:
  `VID_20260107_120100_00_022.insv` at `30.0` minutes and `VID_20260107_120100_00_023.insv` at
  `17.7` minutes.
- Those `H5` clips are not treated as full-block observations, so they are excluded from any
  acreage comparison or estate-wide scaling.
- `H4` is the current calibration source: `1.8 miles * 25 minutes/mile = 45.0 minutes` across
  `1.52 acres`, which yields about `29.61 minutes per acre`.
- Until more full-block GPS-backed i360 passes are timed, every block estimate in this section
  is scaled from that H4 rate alone.

## i360 Cadence Options

A credible i360 cadence table is available again, but it is driven entirely by the H4 walk rate
and should be treated as provisional until more full-block GPS-backed videos are recorded.

| Weekly recording capacity | Tier 1 cycle | Tiers 1-2 cycle | Full-estate cycle |
| ------------------------- | -----------: | --------------: | ----------------: |
| 8 hours/week              |   1.60 weeks |      4.10 weeks |        9.99 weeks |
| 12 hours/week             |   1.07 weeks |      2.73 weeks |        6.66 weeks |
| 16 hours/week             |   0.80 weeks |      2.05 weeks |        5.00 weeks |

Current defensible i360 planning notes:

- Tier 1 totals about `12.82` recording hours.
- Tiers 1-2 combined total about `32.82` recording hours.
- Full estate totals about `79.96` recording hours.
- `H5` still has partial clips at `30.0` and `17.7` minutes, but they are not used for
  calibration.

## Recommended Schedules

### Lean program: 8 flight-hours/week + 8 i360 capture-hours/week

- Flight plan: Tier 1 every week, with Tier 2 as a near-weekly add-on.
- Buffered drone demand for `Tier 1 + Tier 2` is `8.01 hours/week`, so this is effectively a
  full Tier 1-2 loop but it runs about `1 minute` over the nominal cap.
- i360 plan: `8 hours/week` does not cover Tier 1 weekly; Tier 1 alone needs `12.82 hours`, so
  the sensor-loop capture cadence is about `1.60 weeks`.
- At this pace, Tiers 1-2 i360 coverage turns over in about `4.10 weeks`, and full-estate i360
  coverage turns over in about `9.99 weeks`.

### Standard program: 12 flight-hours/week + 12 i360 capture-hours/week

- Flight plan: Tier 1 and Tier 2 every week, with about `4.0 hours/week` left for Tier 3.
- At that flight capacity, the Tier 3 pool turns over in about `2.9 weeks` while keeping Tiers
  1-2 on a weekly cadence.
- i360 plan: `12 hours/week` nearly covers Tier 1 weekly but falls short by about `0.82 hours`
  (`49 minutes`), so the sensor-loop capture cadence is about `1.07 weeks`.
- At this pace, Tiers 1-2 i360 coverage turns over in about `2.73 weeks`, and full-estate i360
  coverage turns over in about `6.66 weeks`.

### Intensive program: 16 flight-hours/week + 16 i360 capture-hours/week

- Flight plan: Tier 1 and Tier 2 every week, with about `8.0 hours/week` left for Tier 3.
- At that flight capacity, the Tier 3 pool turns over in about `1.4 weeks`; a full-estate drone
  sweep still takes about `1.22 weeks`, so this is not a true weekly full-estate flight plan.
- i360 plan: `16 hours/week` covers Tier 1 weekly and leaves about `3.18 hours/week` for
  Tier 2.
- At this pace, Tiers 1-2 i360 coverage turns over in about `2.05 weeks`, and full-estate i360
  coverage turns over in about `5.00 weeks`.

## Immediate Order of Work

If flights need to start now, use this order:

1. `B North`, `Ca`, `P`, `F`, `Cc`
2. `G`, `H5`, `N`, `E`, `Cb`, `Ce`, `Cd`, `H4`
3. `I`, `C1`, `L`, `P2`, `P7`, `O`, `B South`, `P6`, `C3`, `C8`, `C4`, `M`, `H1`, `1`,
   `Train Barn`, `H3`, `H2`, `Q`, `2`, `Triangle A`, `J1`, `Cf`, `J2`, `H6`, `C5`, `P9`

## Rebuilding the Numbers

The planning analysis helper now lives at
[field_capture/analyze_drone_schedule_inputs.py](../field_capture/analyze_drone_schedule_inputs.py).
Run `python -m gis.field_capture.analyze_drone_schedule_inputs` from the repo root after
updating the GIS sensor CSV or imported PostGIS reference. The command requires the configured
live PostGIS block reference. It writes
[field_capture/drone_schedule_inputs.json](../field_capture/drone_schedule_inputs.json). The
checked-in [field_capture/IHV_doc.kml](../field_capture/IHV_doc.kml) is a historical snapshot;
the helper does not read it. Optional local i360 calibration reports belong beside the helper.
Keep saved metadata samples under
[field_capture/metadata_dumps](../field_capture/metadata_dumps).

The command owns complete schedule inputs with private drone calibration, block ranking,
per-block effort, priority-tier totals, and weekly cadence calculations. Source loading and
i360 calibration evidence retain their format-specific owners.

The helper now refreshes both the drone and i360 planning inputs. For the i360 side, keep any
local sorter reports beside the helper and any saved `*.ffprobe.json` dumps under
[field_capture/metadata_dumps](../field_capture/metadata_dumps) current, but only promote clips
into block estimates after confirming they represent full-block passes rather than partial
traversals; until then, the H4 walk remains the sole calibration metric.
