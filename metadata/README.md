# metadata

Reference data and vendor SDK archives for the Iron Horse Vineyard capture hardware.

## Contents

### Embedded metadata tables

- `I360_EMBEDDED.csv`: embedded metadata extracted from Insta360 I360 camera files. The
  [`scripts/ihv_sorter/build_i360_embedded_table.py`](../scripts/ihv_sorter/build_i360_embedded_table.py)
  helper regenerates it from the checked-in `GIS/field_capture/metadata_dumps/` samples and the
  field-planning notes in
  [`GIS/_archive/Field Capture Schedule.md`](../GIS/_archive/Field%20Capture%20Schedule.md).
  The table holds the repeated `Accelerometer`, `Angular Velocity`, `Time Code`, and GPS fields
  of the Insta360 timed `inst` trailer. It is a field catalog with sample values and occurrence
  counts, not a complete telemetry archive. The
  [sorter Insta360 extraction guide](../scripts/ihv_sorter/README.md#insta360-timed-metadata-and-accelerometer-extraction)
  documents the extraction commands and the no-local-media-copy rule. Map ingestion records
  reach this table through `i360_embedded_metadata` when an I360 capture has parsed embedded
  GPS points.

- `influxdb device query.csv`: InfluxDB device inventory query export. Map ingestion uses its
  `device_name` tag values to link `GIS/IHV Sensors.csv` rows to `influx_tags`.

### Vendor SDK archives

This directory keeps these archives for reference and reproducibility. No pipeline script needs
them. They exist so that the documentation pins an SDK version beside the capture data.

- `iOS_v1.9.2/`: iOS 1.9.2 Insta360 camera app IPA and Bluetooth SDK sample project.
- `Linux_CameraSDK-2.1.1_MediaSDK-3.1.1/`: Linux binary distributions for the Insta360 Camera
  SDK (2.1.1) and Media SDK (3.1.1).
- `sdk_demo_1.9.11/`: Android SDK demo APK (1.9.11) and its companion demo source tree.

## Related

- `scripts/ihv_sorter/`: sorting and GPS-assignment pipeline that consumes `I360_EMBEDDED.csv`
- `GIS/`: KML block boundaries and QGIS assets used alongside the metadata tables
