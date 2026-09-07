# Field Capture Assets

`field_capture/` holds the checked-in planning and validation assets used by
[`../_archive/Field Capture Schedule.md`](../_archive/Field%20Capture%20Schedule.md).

- `analyze_drone_schedule_inputs.py` refreshes `drone_schedule_inputs.json` from the GIS sensor
  sheet, live PostGIS reference data, and optional local i360 calibration reports. Put those
  reports beside the script. Run the refresh from the repository root with
  `python -m GIS.field_capture.analyze_drone_schedule_inputs`. The script composes three direct
  owners and retains source orchestration plus cached-payload persistence.

  - `drone_schedule_inputs_sources.py` owns sensor CSV and KML source loading.
  - `drone_schedule_blocks.py` owns drone calibration and ranked per-block effort.
  - `drone_schedule_cadence.py` owns cumulative tier totals and weekly cadence policy.

- The i360 calibration modules divide into four direct owners and one composition root.

  - `i360_report_sources.py` owns optional sorter-report sections and point-chunk parsing.
  - `i360_duration_sources.py` independently owns ffprobe duration-dump loading.
  - `i360_calibration_observations.py` combines those direct source records with maintained
    manual timings. It classifies acreage-rate, exact-override, and excluded evidence.
  - `i360_calibration_reporting.py` aggregates the classified evidence into the stable
    minutes-per-acre payload.
  - `i360_calibration.py` is only their source-to-policy composition root.

- `IHV_doc.kml` is a historical roundtrip artifact. The planning helper does not read it.

- `drone_schedule_inputs.json` is the cached planning payload for the field-capture notes.

- `metadata_dumps/` stores the checked-in ExifTool and ffprobe samples for the planning helper
  and `scripts/ihv_sorter/build_i360_embedded_table.py`. The sample paths use the repo-relative
  canonical `splat/s3-mount/ihv-cenic/...` naming so derived tables stay machine-agnostic.

- `roundtrip/` stores historical KML roundtrip validation artifacts that previously lived under
  `tmp/`.

## Insta360 Metadata Dumps

The `.exiftool.txt` samples are ordinary header/QuickTime reads and intentionally show the
ExifTool warning that the large Insta360 `inst` trailer requires embedded extraction. The
timed-metadata command in the
[sorter extraction guide](../../scripts/ihv_sorter/README.md#insta360-timed-metadata-and-accelerometer-extraction)
produces the corresponding `.exiftool.embedded.txt` samples:

```bash
exiftool -ee -G3 -s -a -u /mounted/path/to/file.insv \
  > /approved/remote-output/file.exiftool.embedded.txt
```

The command reads the mounted source in place and writes only metadata text. Do not copy the
source `.insv` or its `.lrv` proxy to a local machine. Full expansion is intentionally a
diagnostic and catalog operation. ExifTool may process only the first 20,000 accelerometer
records, and it warns first that the telemetry is huge. Use the focused GPS-only command in the
sorter guide for routing runs.
