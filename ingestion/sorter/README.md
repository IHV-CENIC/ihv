# ingestion/sorter/

Python package for routing unsorted field media into vineyard-block destinations and producing
human-readable plus machine-readable scan reports.

This is the standalone sorter path for operational unsorted-media runs. Keep it operational
while the enhanced map ingestion workflow grows. Put new map-domain parsing, sorting,
classification, GPS/GIS assignment, and review rules under `ingestion`. As those modules
mature, this sorter should call the map-owned APIs. The alternative is to retire it in favor of
the Dagster-backed map workflow.

The cluster entrypoint remains
[../trigger_sort_unsorted_job.sh](../deploy/scripts/trigger_sort_unsorted_job.sh). The Python
CLI entrypoint is [sort_unsorted_media_by_block.py](sort_unsorted_media_by_block.py). Run it
from the repository root as
`./.venv/bin/python -m ingestion.sorter.sort_unsorted_media_by_block`. Direct file execution is
not supported.

## What It Does

The sorter scans an unsorted media tree and groups related files into capture sets. It resolves
block assignments from GPS and live PostGIS data, then writes:

- `SORTED_<date>.txt`: human-readable routing report
- `unsorted_media_report.json`: persistent snapshot and diff state
- `unsorted_media_progress.json`: in-flight heartbeat payload for long cluster runs

Set boundaries are source-specific:

- I360 captures are one video per set.
- M3M captures use the immediate child folder.
- Mini captures use the leading DJI timestamp/index token on matching `.mp4`, `.lrf`, and
  still-image filenames.

That Mini rule lets one shared subfolder produce multiple logical video sets. Each media file
stays paired with its per-file `.srt`, `.csv`, or `.gpx` sidecar during GPS assignment. Mini
media must use that DJI filename contract. The sorter rejects non-DJI Mini media instead of
silently falling back to folder or per-video grouping.

`dji_capture_keys.py` owns the shared DJI filename parser and Mini suffix allowlist. Map intake
imports that sorter owner directly. Both paths therefore apply the same grouping rule, and the
sorter Job ConfigMap stages no map-ingestion compatibility module.

In cluster runs, the Job reads media directly from the `ihv-data-cephfs` PVC. It uploads report
artifacts to the configured S3 output prefix. When a previous `unsorted_media_report.json` is
available, the new report reuses unchanged successful set records instead of re-running
GPS/date extraction. The sorter processes new sets, changed sets, and sets that previously
failed as normal.

## Cluster Run

Run from the repository root:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash ingestion/deploy/scripts/trigger_sort_unsorted_job.sh
```

The launcher uses:

- Job template: `ingestion/deploy/sorter/k8s/sort-unsorted-job.yaml`
- CronJob template: `ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml`
- CronJob installer: `ingestion/deploy/sorter/scripts/install_sort_unsorted_cronjob.sh`
- sorter image: `ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted`

To install the nightly CronJob with the default namespace and output prefix:

```bash
bash ingestion/deploy/sorter/scripts/install_sort_unsorted_cronjob.sh
```

The CronJob runs at 01:00 Pacific time and follows daylight-saving changes through Kubernetes
`timeZone: America/Los_Angeles`. Nightly runs use the same 10-hour active deadline as the
one-shot Job. Larger unsorted backlogs can therefore finish, where the previous six-hour limit
killed them. Both templates load the 39 `vineyard_block` geometries from the live
`gis.map_catalog_boundaries` PostGIS table and do not download KMZ boundary archives.
Kubernetes allows one replacement pod for a failed attempt.

The second init container copies only the repaired rclone failure wrapper from a pinned image.
It leaves the primary logging runtime and notification helpers unchanged. The wrapper keeps its
private credential file outside the uploaded diagnostic directory and removes it after either
upload outcome. This security repair does not migrate alert-delivery archive settings.

The `SORTER_EXIFTOOL_TIMEOUT_SECONDS` setting bounds embedded ExifTool GPS extraction at 900
seconds in the templates. Segmented I360 `.insv` files resolve their capture-level `.lrv` proxy
before they read the large source video. The sorter reads the reduced proxy directly on CephFS.
Expanded ExifTool reads request only GPS tags instead of the full Insta360 telemetry atom.

Before the sorter runs, it queries only `vineyard_block` rows directly from the live PostGIS
`gis.map_catalog_boundaries` table. The source and type filter stay fixed, and no KMZ argument
can replace them. The `ingestion.spatial.postgis_boundaries` module remains an explicit export
utility for archive/interchange work. It is not part of the sorter runtime.

## Insta360 Timed Metadata and Accelerometer Extraction

An Insta360 `.insv` file stores its timed telemetry in the QuickTime `inst` trailer/atom. It is
not a separate accelerometer file. A normal ExifTool read may report that the `inst` atom is
too large. That message recommends `ExtractEmbedded`. The ExifTool `-ee` option is that
`ExtractEmbedded` option, and it expands this timed metadata.

The expanded records can contain `Time Code`, `Accelerometer`, `Angular Velocity`, and GPS
fields. `Accelerometer` is a repeated three-number vector (normally expressed in `g` by
ExifTool). This repository does not infer camera-axis orientation or convert it to a world
coordinate frame. The checked-in samples also show an ExifTool minor warning. That warning says
Insta360 accelerometer data is huge and that ExifTool processes only the first 20,000 records.

Run these commands from the pod or another environment that already has the media mounted. They
write metadata output only. They must not copy an `.insv` or `.lrv` file to a laptop or local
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

With `-ee`, ExifTool evaluates `-p` once for each embedded/timed document. The final command is
therefore the useful starting point for a time-aligned telemetry export. Empty fields are
expected when a timed record does not contain GPS data. The
[`metadata/I360_EMBEDDED.csv`](../../metadata/I360_EMBEDDED.csv) catalog holds the raw field
names and sample values. The two checked-in full sample dumps live under
[`gis/field_capture/metadata_dumps/`](../../gis/field_capture/metadata_dumps/).

The nightly sorter intentionally does not extract the accelerometer atom. Its bounded GPS pass
is equivalent to:

```bash
exiftool -ee -n -GPSLatitude -GPSLongitude \
  -p '$GPSLatitude,$GPSLongitude' "$media"
```

The expanded GPS fallback requests only `GPSLatitude` and `GPSLongitude`. It does not request
the full telemetry stream. For a network-mounted `.insv`, the sorter prefers the matching
capture-level `.lrv` sibling for this GPS-only pass. It reads that proxy directly on CephFS.

An IMU extraction should use the source `.insv`. Use the proxy only after we verify the desired
fields in it. The `SORTER_EXIFTOOL_TIMEOUT_SECONDS` setting bounds each pass at 900 seconds in
the cluster templates.

Do not replace `-ee` with `-fast2` when we investigate the trailer. Fast mode can stop before
metadata that sits after the QuickTime media data. The `-ee3` option scans an entire H.264
stream and is not the normal choice for the Insta360 `inst` trailer. The `-m` option only
suppresses minor warnings. It does not make an unfiltered accelerometer dump small or safe for
a nightly run.

To regenerate the summarized field catalog from the checked-in dumps:

```bash
./.venv/bin/python ingestion/media/build_i360_embedded_table.py
```

That command updates `metadata/I360_EMBEDDED.csv`. It does not extract media. It does not
replace the raw timed-metadata output that a full telemetry archive needs.

For ExifTool option semantics, see the official
[application documentation](https://exiftool.org/exiftool_pod.html). The
[QuickTime tag reference](https://exiftool.org/TagNames/QuickTime.html) covers the tag names.

## Sorter Image

Build and push the sorter image only in Kubernetes:

```bash
eval "$(IMAGE_NAME=ihv-sort-unsorted TAG=sorter-<tag> \
  DOCKERFILE=ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted bash k8s/images/build_support_image_in_k8s.sh)"
```

Then pass the emitted immutable digest when launching a Job or installing the CronJob:

```bash
SORTER_IMAGE="$SUPPORT_IMAGE" \
  bash ingestion/deploy/scripts/trigger_sort_unsorted_job.sh
```

Without `SORTER_IMAGE`, both launchers use `SORT_UNSORTED_DEFAULT_IMAGE` in
[sort_unsorted_common.sh](../deploy/sorter/scripts/sort_unsorted_common.sh). Update that pin
for a release. No build context holds that file, so the pin commit rebuilds no image.

The image installs a current `Image::ExifTool` from CPAN plus `psycopg2-binary` for the PostGIS
boundary query. It packages the sorter plus its shared common, GIS, and map-ingestion imports.
The `PYTHONPATH=/work/repo` value selects those image-owned packages. The Job mounts no source
ConfigMap.

[sort-unsorted-sources.list](../deploy/sorter/k8s/sort-unsorted-sources.list) names each file
that the build context holds. These are the import closure of
`ingestion.sorter.sort_unsorted_media_by_block`, the modules that the Dockerfile build checks
import or find, and each file that a Dockerfile `COPY` line names.
`tests/dev/test_image_source_lists.py` fails when the list differs from that set. When the
sorter imports another module, add its file to the list. A `COPY` line in
`Dockerfile.sort-unsorted` must also copy that path into the image. The builder also adds the
failure-logging Python modules that `k8s/failure_logging/failure_logging_asset_paths.sh` lists.

## Routing Inputs

- Unsorted media root: `CEPHFS_SOURCE_PATH`, defaulting to `IHV_UPLOAD/_unsorted`
- Block geometry: `vineyard_block` rows from `POSTGIS_SCHEMA` in the `map-postgis` service.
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

When it reads from S3 paths, the sorter has a separate local-CLI staging mode. That mode
handles one media file and its sidecars at a time. The mounted-CephFS I360 path described above
does not use it. The sorter reads the canonical capture-level I360 LRV proxy in place and never
copies it to local scratch. Segmented INSV files use that same capture-level proxy name.
Suffix-preserving LRV names are not supported.

Internally, four modules own S3 access:

- `s3_media_localization` owns virtual-path conversion, object-key construction, download
  retries, and temporary staging cleanup.
- `ingestion.sorter.gps.localization` owns only per-file and folder-sidecar point discovery.
  Sorter orchestration, inventory, and GPS media analysis therefore import S3 staging directly,
  and GPS parsing never becomes a compatibility surface.
- `runtime_s3` filters the raw inventory and builds only the sorter input context.

Repository-wide `common.s3.cli` owns AWS executable/endpoint selection, checked JSON decoding,
and paginated raw-object listing.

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

The `reports/gps_seam.py` module owns complete hard block-transition summaries. Boundary
indexes, strongest-pair selection, and evidence projection stay private. Timestamp gaps and GPS
jumps retain independent measurements, winning pairs, report fields, and one-decimal values.
Focused tests cover unknown assignments, ties, missing files, and complete seam payloads.

Set-created dates prefer filename-derived dates. The next source is S3 `LastModified` in S3
mode, or local mtime in filesystem mode. The last source is cached or freshly extracted
embedded capture metadata. When no stronger date evidence exists, the sorter uses the requested
report date. The text and JSON reports include date conflicts larger than one day.

When a folder set has a sidecar GPS track, the sorter aligns that track across every media file
in it. If `--force-sidecar-and-metadata` is enabled, sampled embedded metadata still runs as an
overlay and can replace the sidecar-derived block for sampled files. For individual media
files, a per-file `.srt`, `.csv`, or `.gpx` sidecar is the authoritative GPS source. The sorter
uses embedded metadata extraction only when no per-file sidecar points exist.

Video sidecars with many rows but only one unique coordinate still count as GPS evidence,
because stationary recordings are valid. The report records a warning for review. When GPS
points fall outside every block polygon, the set stays routed to `UNKNOWN`. The text report
then tags the outside evidence with the nearest block and distance, for example `I (4m)`.

The `Changes since last scan` section stays count-focused for added, changed, and deleted
entries. Detail lines cover only meaningful scan discrepancies such as date conflicts.

## Package Structure

The top level holds the run entry point and the modules that more than one stage uses. Four
subpackages hold the stages of one run: `scan/`, `gps/`, `set_dates/`, and `reports/`.

- `sort_unsorted_media_by_block.py`: CLI entrypoint and the steps of one run: run setup and
  path validation, the PostGIS block context, inventory preparation, set discovery, and
  ExifTool/GPS settings

- `sorter_cli.py`: CLI parsing and repository-relative local defaults

- `runtime_s3.py`: sorter-specific S3 inventory filtering and input-context construction

- `set_processing.py`: complete fresh, reused, and failed set execution. Its typed request
  binds one output owner for report appends, counters, and heartbeats

- `set_reuse.py`: unchanged-set reuse. Reused-record timestamps use the repository time owner
  with an explicit offset. Persisted GPS-assignment versions reuse repository invalid-as-zero
  integer coercion, and refresh decisions stay in the sorter

- `models.py`: shared dataclasses and report models. `field_extraction.py`,
  `media_analysis.py`, and `s3_media_localization.py` hold safe payload field access, media
  analysis, and temporary local copies of S3 media for the stages below

- `scan/`: direct filesystem/S3 traversal and shared source filtering/routing/set limits.
  `discovery_local.py` and `discovery_s3.py` traverse one transport each. `discovery_policy.py`
  owns media grouping and source-specific set construction, including Mini timestamp and M3M
  folder sets. `discovery_media.py` supplies shared suffixes and collection.
  `discovery_i360.py` keeps I360 capture grouping and LRV proxy naming. `inventory.py` and
  `inventory_reports.py` own inventory snapshots and inventory report payloads. Filesystem
  snapshots use the repository time owner and retain their persisted `+00:00` mtime
  representation

- `gps/`: `sidecar.py` and `localization.py` find sidecar files on local storage and S3. The
  shared `ingestion/gps/` package validates coordinates and parses CSV, GPX, and SRT. Its GPX
  parser uses the GIS XML local-name helper. `exiftool.py` runs bounded ExifTool commands and
  selects usable tracks. `ingestion/gps/gps_exiftool_parsing.py` parses compact and expanded
  GPS text and samples the resulting points. `assignment.py` and `assignment_sets.py` assign
  one file and one set to a block

- `ingestion/spatial/blocks/polygon_lookup.py` and `ingestion/spatial/blocks/hit_summaries.py`:
  direct polygon containment/bounds and block-hit counting/ranking/report contracts.
  `ingestion/spatial/blocks/distance.py` owns nearest-block traversal. The sorter and map
  spatial assignment share these three modules, so they live in `ingestion/spatial/`. The
  `common.values.geographic_distance` module supplies the shared unit-selected Haversine
  calculation that this traversal and seam analysis use

- `set_dates/`: set-date candidate collection (`candidates.py`), metadata cache bookkeeping
  (`cache.py`), metadata resolution, and final date-provenance records (`resolution.py`). Cache
  updates reuse the repository time owner while retaining their explicit `+00:00` timestamps

- `reports/set_record.py`: complete successful-set records with private block-mix decisions,
  destinations, and file/point chunks. Unknown-block, tie, percentage, waypoint, and position
  policy stay with this complete owner.

- `reports/records.py`, `failures.py`, `nearest.py`, `ranges.py`, and `gps_seam.py`: shared
  record defaults, failure records, nearest-block display, value-range compression, and GPS
  seam analysis

- `reports/run_outputs.py`: report output and progress for one run. Setup binds paths and
  source state once. Startup loads the prior report before text output. This owner constructs
  heartbeats and JSON payloads from run state. Discovery, per-set progress and final writes
  share its lifecycle. `paths.py` resolves report paths and dates. `plaintext.py` and
  `plaintext_chunks.py` render the text report, and `plaintext_file.py` keeps plaintext
  headers, set appends and change summaries. These modules reuse canonical JSON persistence
  directly from `common.io.json_helpers`. Current report and heartbeat timestamps reuse the
  repository time owner

Recent docstring passes expanded the `set_*` helpers. Module and function docs now explain the
date-candidate collection/cache flow and the non-adjacent block seam analysis. This README is
not the only reference.

The i360 catalog builder, `ingestion/media/build_i360_embedded_table.py`, is not part of the
sorter run. It owns scanning, bound observations, complete rows, and CSV writing. Private field
records bind counts, first nonempty samples, and group tie order through row projection.
Category, format, scope, and descriptions stay private, and one description table serves all
rows. The command regenerates `metadata/I360_EMBEDDED.csv`.

ExifTool acquisition owns command construction, track selection, filesystem choice, timeouts,
and subprocess diagnostics. Shared text parsing retains its separate owner.

Compact and expanded text parsing has its own focused regression suite. Parser sampling and
coordinate rejection therefore do not obscure those runtime contracts. The same pass also
expands the shared sorter dataclass contracts in `models.py`. Record fields now carry
documentation where discovery, reporting, and runtime layers exchange them. The same set-date
slice now documents the `SetDateInfo` record in `set_dates/resolution.py`. The final date
provenance payload therefore has a description at the type boundary, not only at its assembly
site.

Keep detailed option semantics in module and function docstrings rather than expanding this
README into an API reference.

## Tests

Focused coverage lives in:

- `tests/ingestion/sorter/reports/test_gps_seam.py`
- `tests/ingestion/sorter/gps/test_exiftool.py`
- `tests/ingestion/gps/test_gps_exiftool_parsing.py`
- `tests/ingestion/sorter/gps/test_sidecar.py`
- `tests/ingestion/sorter/reports/test_failures.py`
- `tests/ingestion/sorter/reports/test_helpers.py`
- `tests/ingestion/sorter/reports/test_payload.py`
- `tests/ingestion/sorter/reports/test_paths.py`
- `tests/ingestion/sorter/reports/test_records.py`
- `tests/ingestion/sorter/reports/test_plaintext.py`
- `tests/ingestion/sorter/test_runtime.py`

Run the focused suite with:

```bash
./.venv/bin/python -m pytest tests/ingestion/sorter/reports/test_gps_seam.py \
  tests/ingestion/sorter/gps/test_exiftool.py \
  tests/ingestion/gps/test_gps_exiftool_parsing.py \
  tests/ingestion/sorter/gps/test_sidecar.py \
  tests/ingestion/sorter/reports/test_failures.py \
  tests/ingestion/sorter/reports/test_helpers.py \
  tests/ingestion/sorter/reports/test_payload.py \
  tests/ingestion/sorter/reports/test_paths.py \
  tests/ingestion/sorter/reports/test_records.py \
  tests/ingestion/sorter/reports/test_plaintext.py \
  tests/ingestion/sorter/test_runtime.py
```

`set_reuse.py` owns previous-report indexes, relevant inventory paths, fingerprints,
comparison, and refresh policy. Older GPS reports retain their sidecar and nearest-block
refresh rules.

`gps/assignment_sets.py` owns set-level sidecar loading, alignment, metadata sampling, and
projection. Per-file block assignment stays in `gps/assignment.py`. Metadata replaces a sidecar
assignment only when it resolves a block or supplies GPS points.
