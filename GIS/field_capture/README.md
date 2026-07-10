# Field Capture Assets

`field_capture/` holds the checked-in planning and validation assets used by
[`../Field Capture Schedule.md`](../Field%20Capture%20Schedule.md).

- `analyze_drone_schedule_inputs.py` refreshes `drone_schedule_inputs.json` from the GIS sensor
  sheet, checked-in KMZ/KML data, and any optional local i360 calibration reports placed beside
  the script. Its `drone_schedule_inputs_sources.py` companion owns sensor CSV and KML source
  parsing, while the script keeps calibration and cached-payload assembly.
- `i360_calibration.py` owns the i360 report parsing, ffprobe duration loading, manual
  observation overrides, and minutes-per-acre calibration used by the schedule helper.
- `IHV_doc.kml` is the checked-in KML source used by the planning helper.
- `drone_schedule_inputs.json` is the cached planning payload consumed by the field-capture
  notes.
- `metadata_dumps/` stores the checked-in ExifTool and ffprobe samples used by the planning
  helper and `scripts/ihv_sorter/build_i360_embedded_table.py`; the sample paths are kept on
  the repo-relative canonical `splat/s3-mount/ihv-cenic/...` naming so derived tables stay
  machine-agnostic.
- `roundtrip/` stores KML/CSV roundtrip validation artifacts that were previously buried under
  `tmp/`.
