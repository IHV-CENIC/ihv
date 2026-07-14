# scripts/ihv_sorter/

Python package for routing unsorted field media into vineyard-block destinations and producing
human-readable plus machine-readable scan reports.

This is the standalone sorter path for operational unsorted-media runs. Keep it operational
while the enhanced map ingestion workflow is being built, but put new map-domain parsing,
sorting, classification, GPS/GIS assignment, and review rules under `map.ingestion`. As those
modules mature, this sorter should call the map-owned APIs or be retired in favor of the
Dagster-backed map workflow.

The cluster entrypoint remains
[../trigger_sort_unsorted_job.sh](../trigger_sort_unsorted_job.sh). The Python CLI entrypoint
is [sort_unsorted_media_by_block.py](sort_unsorted_media_by_block.py).

## What It Does

The sorter scans an unsorted media tree, groups related files into capture sets, resolves block
assignments from GPS/KML data, and writes:

- `SORTED_<date>.txt` - human-readable routing report
- `unsorted_media_report.json` - persistent snapshot and diff state
- `unsorted_media_progress.json` - in-flight heartbeat payload for long cluster runs

Set boundaries are source-specific: I360 captures are one video per set, M3M captures use the
immediate child folder, and Mini captures use the leading DJI timestamp/index token on matching
`.mp4`, `.lrf`, and still-image filenames. That Mini rule lets one shared subfolder produce
multiple logical video sets while keeping each media file paired with its per-file `.srt`,
`.csv`, or `.gpx` sidecar during GPS assignment.

In cluster runs, the Job reads media directly from the `ihv-data-cephfs` PVC and uploads report
artifacts to the configured S3 output prefix. When a previous `unsorted_media_report.json` is
available, unchanged successful set records are reused in the new report instead of re-running
GPS/date extraction. New sets, changed sets, and sets that previously failed are processed
normally.

## Cluster Run

Run from the repository root:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash scripts/trigger_sort_unsorted_job.sh
```

The launcher uses:

- Job template: `mcp/k8s/sort-unsorted-job.yaml`
- CronJob template: `mcp/k8s/sort-unsorted-cronjob.yaml`
- CronJob installer: `mcp/scripts/install_sort_unsorted_cronjob.sh`
- sorter image: `mcp/Dockerfile.sort-unsorted`

To install the nightly CronJob with the default namespace and output prefix:

```bash
bash mcp/scripts/install_sort_unsorted_cronjob.sh
```

The CronJob runs at 01:00 Pacific time and follows daylight-saving changes through Kubernetes
`timeZone: America/Los_Angeles`. Nightly runs use the same 10-hour active deadline as the
one-shot Job so larger unsorted backlogs can finish instead of being killed at the previous
six-hour limit. Both templates retry the KMZ download up to five times, remove partial files
between attempts, and validate `doc.kml` plus ZIP CRCs before parsing. Kubernetes also allows one
replacement pod for a failed attempt. Embedded ExifTool GPS extraction is bounded by the
`SORTER_EXIFTOOL_TIMEOUT_SECONDS` setting (900 seconds in the templates), and segmented I360
`.insv` files resolve their capture-level `.lrv` proxy before reading the large source video.

## Sorter Image

Build a local sorter image with:

```bash
docker build -f mcp/Dockerfile.sort-unsorted -t ihv-sort-unsorted:latest .
```

Then pass the tag when launching a Job or installing the CronJob:

```bash
SORTER_IMAGE=ihv-sort-unsorted:latest bash scripts/trigger_sort_unsorted_job.sh
```

The image installs a current `Image::ExifTool` from CPAN. The in-cluster launcher exports
`PYTHONPATH=/work/repo` so the injected scripts can import `scripts.ihv_sorter`.

## Routing Inputs

- Unsorted media root: `CEPHFS_SOURCE_PATH`, defaulting to `IHV_UPLOAD/_unsorted`
- Block geometry: newest `IHV*.kmz` object under `S3_KMZ_PREFIX`, defaulting to
  `IHV_UPLOAD/GIS/IHV`
- Previous report state: `unsorted_media_report.json` under `S3_OUTPUT_PREFIX`

Without an explicit unsorted-root override, local runs first probe
`~/mnt/ihv-cenic/IHV_UPLOAD/_unsorted`, then the repo-local
`splat/s3-mount/ihv-cenic/IHV_UPLOAD/_unsorted` mount.

Local CLI runs resolve `exiftool` from `--exiftool` or the ambient `PATH`. If neither is
available, the sorter keeps running in sidecar-only mode instead of probing machine-specific
install paths.

When reading from S3 paths, the sorter stages one media file and sidecars at a time in local
scratch space and removes those staged copies after analysis.

## Report Behavior

Each set entry includes:

- destination block
- assigned-block counts and percentages
- set-created date
- routing notes for ties, strong `UNKNOWN` results, or missing known block hits
- start and end GPS positions when available
- M3M waypoint-1 status for M3M folder sets
- GPS seam hints when a folder set spans non-adjacent block regions

Set-created dates prefer filename-derived dates, then S3 `LastModified` in S3 mode or local
mtime in filesystem mode, then cached or freshly extracted embedded capture metadata. When no
stronger date evidence exists, the sorter uses the requested report date. Date conflicts larger
than one day are included in the text and JSON reports.

When a folder set has a sidecar GPS track, the sorter aligns that track across every media file
in the folder. If `--force-sidecar-and-metadata` is enabled, sampled embedded metadata still
runs as an overlay and can replace the sidecar-derived block for sampled files. For individual
media files, a per-file `.srt`, `.csv`, or `.gpx` sidecar is treated as the authoritative GPS
source; embedded metadata extraction is used only when no per-file sidecar points are
available. Video sidecars with many rows but only one unique coordinate are still used as GPS
evidence because stationary recordings are valid, but the report records a warning for review.
When GPS points fall outside every block polygon, the set remains routed to `UNKNOWN` and the
text report tags the outside evidence with the nearest block and distance, for example
`I (4m)`.

The `Changes since last scan` section stays count-focused for added, changed, and deleted
entries. Detail lines are reserved for meaningful scan discrepancies such as date conflicts.

## Package Structure

- `sort_unsorted_media_by_block.py` - CLI entrypoint
- `runtime.py` - CLI parsing, source normalization, and runtime setup
- `orchestration_discovery.py`, `orchestration_run_setup.py`, `orchestration_gps_settings.py`,
  `orchestration_inventory.py`, `orchestration_initial_outputs.py`,
  `orchestration_final_outputs.py`, `orchestration_set_processing.py`,
  `orchestration_set_fresh.py`, and `orchestration_set_results.py` - discovery helpers,
  run setup, GPS settings, inventory prep, initial/final output emission, per-set processing flow,
  result appends, and progress tracking
- `scan_discovery.py`, `scan_discovery_media.py`, `scan_inventory.py`, and
  `scan_inventory_reports.py` - media discovery, inventory snapshots, and inventory report
  payloads
- `gps_*`, `kml_blocks.py`, `kml_distance.py`, and `kmz_source.py` - geometry, GPS parsing,
  and block assignment
- `set_date_*.py` modules - set-date candidate collection, metadata cache bookkeeping,
  metadata resolution, and final date-provenance records
- `set_report_*.py` and `set_reuse*.py` modules - set-level report records and unchanged-set
  reuse policy
- `reporting*.py` and `report_section_*.py` - text/JSON report assembly, paths, output writes,
  and focused plaintext report-section renderers
- `build_i360_embedded_table.py` - one-off embedded-metadata field summarizer for sampled i360
  dumps that regenerates `metadata/I360_EMBEDDED.csv`
- `models.py` - shared dataclasses and report models

Recent docstring passes expanded the `set_*` helpers so the date-candidate collection/cache flow
and non-adjacent block seam analysis can be understood from module/function docs without treating
this README as the only reference. The same pass now documents the i360 metadata-summary script
as a small helper pipeline instead of one long module-scope scan. It also expands the shared
sorter dataclass contracts in `models.py`, so record fields are documented where discovery,
reporting, and runtime layers exchange them. The same set-date slice now documents the
`SetDateInfo` record in `set_date_resolution.py`, so the final date provenance payload is
described at the type boundary instead of only where it is assembled.

Keep detailed option semantics in module and function docstrings rather than expanding this
README into an API reference.

## Tests

Focused coverage lives in:

- `tests/test_gps_seam_detection.py`
- `tests/test_gps_exiftool.py`
- `tests/test_gps_sidecar.py`
- `tests/test_sorter_reporting_failures.py`
- `tests/test_sorter_reporting_payload.py`
- `tests/test_sorter_reporting_paths.py`
- `tests/test_sorter_reporting_records.py`
- `tests/test_sorter_reporting_rendering.py`
- `tests/test_sorter_runtime.py`

Run the focused suite with:

```bash
./.venv/bin/python -m pytest tests/test_gps_seam_detection.py \
  tests/test_gps_exiftool.py \
  tests/test_gps_sidecar.py \
  tests/test_sorter_reporting_failures.py \
  tests/test_sorter_reporting_payload.py \
  tests/test_sorter_reporting_paths.py \
  tests/test_sorter_reporting_records.py \
  tests/test_sorter_reporting_rendering.py \
  tests/test_sorter_runtime.py
```
