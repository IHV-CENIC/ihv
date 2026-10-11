# Analysis notebook read rerun recovery

The first read completed. It counted 40,334,361 source rows and saved 18,547,037 selected rows.
A second execution used the same output filename. The helper rejected that write because the
file existed.

Updated the notebook source and generated file. They reuse a dataset only when its receipt
shows a completed read. The source, selection, run directory, dataset object, and working file
must match. Other reads use a fresh filename when the default file exists. A file alone does
not prove completion. The helper still rejects writes to existing files.

Checked the live receipt against the source stat, current selection, and Parquet row count.
Restored cache state without reading the CSV again. Updated and saved the live Hub notebook.
Ran cell 8. It showed the reuse message, row counts, receipt, inventory, and sample rows. Its
execution count was 7. The kernel was idle. Cell 10 remained for the user to run. The source
CSV stayed unchanged.

Validation: 26 focused tests passed in `tests/test_sensor_csv_analysis.py` and
`tests/test_sensor_notebook_generation.py`. Ruff passed. The rerun test checks cache reuse,
changed selections, missing working files, and changed source stats. It also checks that
partial files are preserved.

The saved Hub notebook and local source were updated. This repair did not restart the kernel or
deploy an image. The image template stayed unchanged.

Evidence: `sensor-analysis-rerun-2026-10-10/recovery.json`, `verified-output.json`, and
`restored-notebook.jpg`.
