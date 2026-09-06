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
is [sort_unsorted_media_by_block.py](sort_unsorted_media_by_block.py). Run it from the
repository root as
`PYTHONPATH=mcp/src ./.venv/bin/python -m scripts.ihv_sorter.sort_unsorted_media_by_block`;
direct file execution is not supported.

## What It Does

The sorter scans an unsorted media tree, groups related files into capture sets, resolves block
assignments from GPS and live PostGIS data, and writes:

- `SORTED_<date>.txt` - human-readable routing report
- `unsorted_media_report.json` - persistent snapshot and diff state
- `unsorted_media_progress.json` - in-flight heartbeat payload for long cluster runs

Set boundaries are source-specific: I360 captures are one video per set, M3M captures use the
immediate child folder, and Mini captures use the leading DJI timestamp/index token on matching
`.mp4`, `.lrf`, and still-image filenames. That Mini rule lets one shared subfolder produce
multiple logical video sets while keeping each media file paired with its per-file `.srt`,
`.csv`, or `.gpx` sidecar during GPS assignment. Mini media must use that DJI filename
contract; the sorter rejects non-DJI Mini media instead of silently falling back to folder or
per-video grouping.

`dji_capture_keys.py` owns the shared DJI filename parser and Mini suffix allowlist. Map intake
imports that sorter owner directly, so both paths apply the same grouping rule without staging
a map-ingestion compatibility module in the sorter Job ConfigMap.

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
six-hour limit. Both templates load the 39 `vineyard_block` geometries from the live
`gis.map_catalog_boundaries` PostGIS table and do not download KMZ boundary archives.
Kubernetes allows one replacement pod for a failed attempt. Embedded ExifTool GPS extraction is
bounded by the `SORTER_EXIFTOOL_TIMEOUT_SECONDS` setting (900 seconds in the templates), and
segmented I360 `.insv` files resolve their capture-level `.lrv` proxy before reading the large
source video; the reduced proxy is read directly on CephFS, and expanded ExifTool reads request
only GPS tags instead of dumping the full Insta360 telemetry atom.

Before the sorter runs, it queries only `vineyard_block` rows directly from the live PostGIS
`gis.map_catalog_boundaries` table. The source and type filter are fixed and cannot be replaced
with a KMZ argument. `scripts.ihv_sorter.postgis_boundaries` remains an explicit export utility
for archive/interchange work and is not part of the sorter runtime.

## Insta360 Timed Metadata and Accelerometer Extraction

An Insta360 `.insv` file stores its timed telemetry in the QuickTime `inst` trailer/atom. It is
not a separate accelerometer file. A normal ExifTool read may report that the `inst` atom is
too large and recommend `ExtractEmbedded`; ExifTool's `-ee` option is the `ExtractEmbedded`
option that expands this timed metadata.

The expanded records can contain `Time Code`, `Accelerometer`, `Angular Velocity`, and GPS
fields. `Accelerometer` is a repeated three-number vector (normally expressed in `g` by
ExifTool); this repository does not infer camera-axis orientation or convert it to a world
coordinate frame. The checked-in samples also show ExifTool's minor warning that Insta360
accelerometer data is huge and only the first 20,000 records are processed.

Run these commands from the pod or another environment that already has the media mounted. They
write metadata output only; they must not copy an `.insv` or `.lrv` file to a laptop or local
scratch directory. Replace the output path with an approved remote/pod destination:

```bash
media=/cephfs/path/to/VID_20260107_120100_00_023.insv

# Header and ordinary QuickTime metadata; this intentionally does not expand the inst trailer.
exiftool -G3 -s -a -u "$media"

# Full human-readable timed-metadata diagnostic dump. This can be very large and slow.
exiftool -ee -G3 -s -a -u "$media" \
  > /approved/remote-output/VID_20260107_120100_00_023.exiftool.embedded.txt

# Focused IMU extraction, retaining one readable record stream per timed document.
exiftool -ee -G3 -s -a -u \
  -TimeCode -Accelerometer -AngularVelocity "$media" \
  > /approved/remote-output/VID_20260107_120100_00_023.insta360-imu.txt

# Machine-oriented rows. The vector fields remain space-separated within each row.
exiftool -ee \
  -p '$TimeCode,$Accelerometer,$AngularVelocity,$GPSDateTime,$GPSLatitude,$GPSLongitude' \
  "$media" > /approved/remote-output/VID_20260107_120100_00_023.insta360-telemetry.csv
```

With `-ee`, ExifTool evaluates `-p` once for each embedded/timed document, so the final command
is the useful starting point for a time-aligned telemetry export. Empty fields are expected
when a timed record does not contain GPS data. The raw field names and sample values are
cataloged in [`metadata/I360_EMBEDDED.csv`](../../metadata/I360_EMBEDDED.csv), and the two
checked-in full sample dumps are under
[`GIS/field_capture/metadata_dumps/`](../../GIS/field_capture/metadata_dumps/).

The nightly sorter intentionally does not extract the accelerometer atom. Its bounded GPS pass
is equivalent to:

```bash
exiftool -ee -n -GPSLatitude -GPSLongitude \
  -p '$GPSLatitude,$GPSLongitude' "$media"
```

If the expanded GPS fallback is needed, it requests only `GPSLatitude` and `GPSLongitude`; it
does not request the full telemetry stream. For a network-mounted `.insv`, the sorter prefers
the matching capture-level `.lrv` sibling for this GPS-only pass and reads that proxy directly
on CephFS. An IMU extraction should use the source `.insv` unless the desired fields have been
verified in the proxy. `SORTER_EXIFTOOL_TIMEOUT_SECONDS` bounds each pass at 900 seconds in the
cluster templates.

Do not replace `-ee` with `-fast2` when investigating the trailer: fast mode can stop before
metadata stored after the QuickTime media data. `-ee3` is for scanning an entire H.264 stream
and is not the normal choice for the Insta360 `inst` trailer. `-m` only suppresses minor
warnings; it does not make an unfiltered accelerometer dump small or safe for a nightly run.

To regenerate the summarized field catalog from the checked-in dumps:

```bash
./.venv/bin/python scripts/ihv_sorter/build_i360_embedded_table.py
```

That command updates `metadata/I360_EMBEDDED.csv`; it does not extract media and is not a
replacement for preserving the raw timed-metadata output when a full telemetry archive is
needed.

For ExifTool option semantics, see the official
[application documentation](https://exiftool.org/exiftool_pod.html) and
[QuickTime tag reference](https://exiftool.org/TagNames/QuickTime.html).

## Sorter Image

Build and push the sorter image only in Kubernetes:

```bash
eval "$(IMAGE_NAME=ihv-sort-unsorted TAG=sorter-<tag> \
  DOCKERFILE=mcp/Dockerfile.sort-unsorted bash mcp/scripts/build_mcp_image_in_k8s.sh)"
```

Then pass the emitted immutable digest when launching a Job or installing the CronJob:

```bash
SORTER_IMAGE="$MCP_IMAGE" \
  bash scripts/trigger_sort_unsorted_job.sh
```

The image installs a current `Image::ExifTool` from CPAN plus `psycopg2-binary` for the PostGIS
boundary query and packages the sorter plus its shared `ihv`, GIS, and map-ingestion imports.
`PYTHONPATH=/work/repo` selects those image-owned packages; no source ConfigMap is mounted.

## Routing Inputs

- Unsorted media root: `CEPHFS_SOURCE_PATH`, defaulting to `IHV_UPLOAD/_unsorted`
- Block geometry: `vineyard_block` rows from `POSTGIS_SCHEMA` in the `map-postgis` service;
  UgCS route boundaries are deliberately unavailable to sorting
- PostGIS connection: canonical `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`,
  `POSTGRES_USER`, and `POSTGRES_PASSWORD` values from `map-postgis-credentials`
- Previous report state: `unsorted_media_report.json` under `S3_OUTPUT_PREFIX`

Without an explicit unsorted-root override, local runs first probe
`~/mnt/ihv-cenic/IHV_UPLOAD/_unsorted`, then the repo-local
`splat/s3-mount/ihv-cenic/IHV_UPLOAD/_unsorted` mount.

Local CLI runs resolve `exiftool` from `--exiftool` or the ambient `PATH`. If neither is
available, the sorter keeps running in sidecar-only mode instead of probing machine-specific
install paths.

When reading from S3 paths, the sorter has a separate local-CLI staging mode for one media file
and sidecars at a time. That mode is not used by the mounted-CephFS I360 path described above;
the canonical capture-level I360 LRV proxy is read in place and is never copied to local
scratch. Segmented INSV files use that same capture-level proxy name; suffix-preserving LRV
names are not supported.

Internally, `s3_media_localization` owns virtual-path conversion, object-key construction,
download retries, and temporary staging cleanup. `gps_localization` owns only per-file and
folder-sidecar point discovery, so sorter orchestration, inventory, and GPS media analysis
import S3 staging directly without making GPS parsing a compatibility surface. Repository-wide
`scripts.s3_cli` owns AWS executable/endpoint selection, checked JSON decoding, and paginated
raw-object listing. `runtime_s3` filters that inventory and builds only the sorter input
context, while `kmz_source` reuses the raw listing to select the newest matching export.

`temporary_s3_download` owns each staged file until its consumer exits. GPS parsing and media
staging use this same cleanup scope. Media staging releases completed downloads if a later
sidecar download fails, before the consumer starts.

## Report Behavior

Each set entry includes:

- destination block
- assigned-block counts and percentages
- set-created date
- routing notes for ties, strong `UNKNOWN` results, or missing known block hits
- start and end GPS positions when available
- M3M waypoint-1 status for M3M folder sets
- GPS seam hints when a folder set spans non-adjacent block regions

`set_report_seam_analysis.py` applies one typed strongest-pair selection and payload projection
independently to the readable timestamp gaps and GPS jumps around a candidate boundary. Each
evidence kind retains its own measurement callback, winning pair, report field names, and
one-decimal value. `set_report_gps_seam.py` owns only hard block-transition policy and composes
that evidence into the structured seam summary; it does not forward the analysis API. Focused
helper tests separately guard module surfaces, waypoint geometry, position selection,
assignment summaries, warnings, and nearest-block formatting; composed record tests retain the
final set payload behavior.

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
- `sorter_cli.py` - CLI parsing and repository-relative local defaults
- `runtime_s3.py` - sorter-specific S3 inventory filtering and input-context construction
- `orchestration_discovery.py`, `orchestration_run_setup.py`, `orchestration_gps_settings.py`,
  `orchestration_inventory.py`, `orchestration_initial_outputs.py`,
  `orchestration_final_outputs.py`, `orchestration_set_processing.py`,
  `orchestration_set_fresh.py`, and `orchestration_set_results.py` - discovery helpers, run
  setup and path validation, ExifTool/GPS settings, inventory prep, initial/final output
  emission, per-set processing flow, result appends, and progress tracking
- `scan_discovery_local.py`, `scan_discovery_s3.py`, `scan_discovery_policy.py`,
  `scan_discovery_media.py`, `scan_discovery_i360.py`, `scan_discovery_sources.py`,
  `scan_inventory.py`, and `scan_inventory_reports.py` - direct filesystem/S3 traversal, shared
  source filtering/routing/set limits, media grouping, I360 capture grouping/LRV proxy naming,
  direct Mini timestamp and M3M folder set construction, generic set construction, inventory
  snapshots, and inventory report payloads; filesystem snapshots use the repository time owner
  while retaining their persisted `+00:00` mtime representation
- `gps_coordinates.py` and `gps_sidecar_parsing.py` - repository-wide coordinate bounds over
  shared finite-float normalization and CSV/GPX/SRT parsing; GPX parsing reuses the GIS XML
  local-name owner while retaining its format and coordinate policy; `gps_sidecar.py` and
  `gps_localization.py` own local/S3 discovery
- `gps_exiftool.py`, `gps_exiftool_track_policy.py`, and `gps_exiftool_parsing.py` - one
  bounded execution and parser-dispatch path, direct command/result/expanded-track policy, and
  direct compact/expanded GPS text parsing with coordinate validation and bounded downsampling
- `block_polygon_lookup.py` and `block_hit_summaries.py` - direct polygon containment/bounds
  and block-hit counting/ranking/report contracts; `kml_distance.py` owns nearest-block
  traversal while `scripts.geographic_distance` supplies the shared unit-selected Haversine
  calculation used by that traversal and seam analysis
- remaining `gps_*` and `kmz_source.py` - GPS sampling, sidecar handling, block assignment, and
  KMZ source discovery
- `set_date_*.py` modules - set-date candidate collection, metadata cache bookkeeping, metadata
  resolution, and final date-provenance records; cache updates reuse the repository time owner
  while retaining their explicit `+00:00` timestamps
- `set_report_*.py` and `set_reuse*.py` modules - set-level report records and unchanged-set
  reuse policy; reused-record timestamps share that same explicit-offset owner, while persisted
  GPS-assignment versions reuse repository invalid-as-zero integer coercion without moving
  refresh decisions out of the sorter
- `reporting*.py` and `report_section_*.py` - text/JSON report assembly, paths, progress and
  plaintext output writes, and focused report-section renderers; canonical JSON persistence is
  reused directly from `scripts.json_helpers`, while current report and heartbeat timestamps
  reuse the repository time owner
- `embedded_table_field_policy.py` - table-driven category and generic-format inference for
  sampled i360 metadata fields
- `embedded_table_summary.py` and `build_i360_embedded_table.py` - summary-row composition and
  one-off regeneration of `metadata/I360_EMBEDDED.csv`
- `models.py` - shared dataclasses and report models

Recent docstring passes expanded the `set_*` helpers so the date-candidate collection/cache
flow and non-adjacent block seam analysis can be understood from module/function docs without
treating this README as the only reference. The i360 metadata summary composes the direct field
policy rather than forwarding its inference APIs, keeping classification separate from row
assembly and source scanning. ExifTool runtime acquisition likewise composes its direct track
policy without forwarding command or selection APIs, leaving filesystem choice, timeouts, and
subprocess diagnostics in the runtime owner. Compact and expanded text parsing has its own
focused regression suite, so parser sampling and coordinate rejection do not obscure those
runtime contracts. The same pass also expands the shared sorter dataclass contracts in
`models.py`, so record fields are documented where discovery, reporting, and runtime layers
exchange them. The same set-date slice now documents the `SetDateInfo` record in
`set_date_resolution.py`, so the final date provenance payload is described at the type
boundary instead of only where it is assembled.

Keep detailed option semantics in module and function docstrings rather than expanding this
README into an API reference.

## Tests

Focused coverage lives in:

- `tests/test_gps_seam_detection.py`
- `tests/test_gps_exiftool.py`
- `tests/test_gps_exiftool_parsing.py`
- `tests/test_gps_sidecar.py`
- `tests/test_sorter_reporting_failures.py`
- `tests/test_sorter_reporting_helpers.py`
- `tests/test_sorter_reporting_payload.py`
- `tests/test_sorter_reporting_paths.py`
- `tests/test_sorter_reporting_records.py`
- `tests/test_sorter_reporting_rendering.py`
- `tests/test_sorter_runtime.py`

Run the focused suite with:

```bash
./.venv/bin/python -m pytest tests/test_gps_seam_detection.py \
  tests/test_gps_exiftool.py \
  tests/test_gps_exiftool_parsing.py \
  tests/test_gps_sidecar.py \
  tests/test_sorter_reporting_failures.py \
  tests/test_sorter_reporting_helpers.py \
  tests/test_sorter_reporting_payload.py \
  tests/test_sorter_reporting_paths.py \
  tests/test_sorter_reporting_records.py \
  tests/test_sorter_reporting_rendering.py \
  tests/test_sorter_runtime.py
```
