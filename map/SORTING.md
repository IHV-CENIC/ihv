# Current Dagster Sorting Workflow

This document describes the sorting behavior implemented under `map/ingestion/`. It is a
current-state operator guide for the Dagster unsorted-intake and sorted-media validation paths.
It explains how one S3 upload becomes a proposed block match, why a set remains in review, and
which later job is allowed to copy or move objects.

The sorting workflow is report-first and approval-gated. The intake and production jobs inspect
objects and write JSON, CSV, and Markdown artifacts. They do not copy, tag, move, or delete S3
objects. `operator_review_actions_job` is the separate guarded write path, and it requires an
explicit operator decision before copy/tagging.

The deployed schedules are nightly inventory/report refreshes: sorted-media metadata runs at
`03:00 UTC` and the unsorted review table runs at `04:00 UTC`. No event-driven S3 notification
watcher is currently deployed.

## Entry points

There are four related Dagster surfaces:

1. `operator_review_table_job` is the primary unsorted review run. It discovers each unsorted
   set as a dynamic output, extracts that set in its own step pod, merges the partial reports,
   and materializes the operator review table.
2. `map_ingestion_production_pipeline_job` runs the numbered report chain. Stages 1 through 3
   build the intake, spatial assignment, and canonical destination reports. Later stages plan
   derivatives, locate storage, register ready records, and apply catalog publish decisions.
3. `standalone_sorted_media_metadata_report_job` scans source capture sets in the existing
   sorted tree (generated `/derivatives/` subtrees are excluded), runs the same current intake
   set assembly used by the unsorted report, repeats the metadata/GPS matching against the
   path's block, and emits mismatch and split findings for operator review.
4. `operator_review_actions_job` consumes approved unsorted decisions and can execute guarded
   copy/tagging. `operator_sorted_mismatch_corrections_job` is the corresponding approved
   correction path for already-sorted prefixes.

The normal unsorted source is:

```text
s3://ihv-cenic/IHV_UPLOAD/_unsorted/
```

The boundary source in the cluster is the checked-in/current KMZ mounted at
`/var/lib/map-ingestion/gis/IHV-current.kmz`. The intake candidate prefix defaults to
`IHV/SORTED/BLOCKS`; the asset-organization stage rewrites ready candidates to the canonical
`IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/` layout before approval planning.

## The decision sequence

For every unsorted upload, the workflow performs these steps in order.

### 1. Inventory and discard placeholders

The S3 scanner lists objects below the configured unsorted prefix. Empty keys and known ignored
placeholder names are discarded. Each remaining object keeps its bucket, key, relative path,
size, `LastModified`, and ETag. A configured processed-copy report can also exclude objects
already accounted for by a previous sorted copy.

The scanner does not infer a block from the S3 prefix. At this point the path is only evidence
for grouping and source detection.

### 2. Group objects into logical capture sets

`unsorted_intake_paths.group_path` determines the set key from the relative object path:

- `i360` objects are grouped by the `VID_YYYYMMDD_HHMMSS_XX_NNN` capture token or canonical
  `LRV_YYYYMMDD_HHMMSS_01_NNN.lrv` proxy name. The two-digit video camera token is not part of
  the set key, so the resulting group is based on date, time, and sequence. A suffix-preserving
  LRV filename is rejected instead of being treated as a compatible proxy.
- `mini` objects use a `DJI_YYYYMMDDHHMMSS[_NNN]` key when the file extension participates in
  Mini grouping: `.jpg`, `.jpeg`, `.lrf`, `.mp4`, or `.srt`. If no key is available, a `DCIM`
  child folder is used when present.
- `m3m` objects use the first DJI capture-folder match in the path and otherwise fall back to a
  `DCIM` child folder or the parent path.
- Other paths use their parent directory. The first path segment is normalized to the source
  token `i360`, `m3m`, `mini`, or `unknown`.

The group is the unit of classification, date inference, GPS matching, review, and eventual
approval. I360 starts as one capture-token group so each video receives its own GPS evidence.
Once ready, adjacent I360 videos that have the same canonical field block and capture date are
merged into one action set when their filename timestamps are at most 15 minutes apart. That
action set has one review/approval/move identity and one sorted destination, while retaining
all member source files and the original member paths as audit evidence.

### 3. Record file evidence

Each file record includes its extension, media/sidecar role, media kind, filename date/time
tokens, multispectral band token, camera suffix, S3 metadata, and required extractor tools.
When enabled, the report can also include bounded ExifTool, ffprobe, GDAL, and Rasterio output.

GPS evidence is collected from two possible sources:

1. Parseable text sidecars are `.csv`, `.gpx`, `.mrk`, and `.srt`. `.nav` and `.obs` are
   recognized GPS-sidecar extensions but are not currently parsed into points by the sidecar
   GPS parser.
2. Embedded GPS can be sampled from video, `.dng`, `.jpg`, `.jpeg`, `.tif`, and `.tiff` media
   through the ExifTool-backed loader. It is bounded by the configured file, byte, point, and
   set limits and is cached by S3 object identity.

For the normal review configuration, embedded extraction is attempted only when the set has no
parsed sidecar points. `MAP_UNSORTED_EXTRACT_EMBEDDED_GPS_WITH_SIDECARS=true` opts into
extracting both. Spatial assignment combines available sidecar and embedded points;
split-candidate sectioning uses sidecar evidence when any sidecar points exist and otherwise
uses embedded evidence.

### 4. Infer the capture date

The date used in a destination is selected from these sources, in order:

1. A `YYYY-MM-DD`, `YYYY_MM_DD`, or `YYYY-MM-DD`-like dated path segment.
2. A filename date token matching `YYYYMMDD`, using the first normalized date in sorted order.
3. The date portion of the latest S3 `LastModified` value.

If none is available, the candidate uses `_unknown_date` and receives a review reason. A date
inferred from S3 modification time is recorded as such in `extracted_metadata` so an operator
can distinguish it from capture metadata.

### 5. Classify the source and media

`classify_media_signals` evaluates the source token, sampled names, and observed suffixes in
this order:

1. `i360` source or `.insv`/`.lrv` content becomes `i360_row_video` / `i360` with `high`
   confidence.
2. `.ply`, `.las`, `.laz`, `.splat`, or `.ksplat`, or a `sparse` path containing `.bin`, `.db`,
   or `.ini`, becomes `derived_3d_asset` / `3d` with `high` confidence.
3. An `m3m` source with `.tif`/`.tiff` data and `_MS_`, `_NIR`, `_RE`, or `multispectral` name
   evidence becomes `drone_multispectral` / `multispectral` with `high` confidence.
4. Video suffixes `.lrf`, `.m4v`, `.mp4`, or `.mov` become `drone_rgb_video` / `video`. iPhone
   paths or filenames with `timelapse`, `time-lapse`, or `time lapse` become `drone_rgb_video`
   / `timelapse`.
5. Image or raster suffixes `.jpg`, `.jpeg`, `.heic`, `.heif`, `.png`, `.dng`, `.tif`, or
   `.tiff` become `drone_rgb_image` / `rgb`.

For unsorted intake, RGB image/video results are `medium` confidence for the known `iphone`,
`m3m`, and `mini` source tokens. Device-labelled folders such as `iphone16` normalize to the
`iphone` source. The same suffixes under an unknown source receive `needs_review`.
Classification reasons are carried into the sorting candidate and review queue. Classification
does not by itself select a block.

## How GPS points become a block match

### 6. Build the source-specific spatial context

Before point-in-polygon matching, the workflow creates a `SpatialCaptureContext` containing the
source, asset class, modality, and set-level altitude summary. That context filters the loaded
KML/KMZ polygons:

- I360 keeps field-block polygons only. All route-boundary polygons, including Big-number
  routes, are excluded before matching.
- M3M and Mini keep field blocks and non-Big route boundaries. Big-number route boundaries are
  removed unless the capture passes the M3M multispectral altitude gate below.
- Other or unknown sources also lose Big-number route boundaries. A non-Big route boundary can
  remain as evidence for those sources, but a route boundary is never a canonical automated
  sorting block.

Big-number routes are labels matching `Big <number>... boundary`. They are eligible only when
all of the following are true:

- the source is exactly `m3m`;
- classification identifies `drone_multispectral` or modality `multispectral`;
- the set-level average altitude is strictly greater than `50.0 m`; and
- altitude provenance is exclusively relative-height evidence or exclusively ellipsoid-height
  evidence.

`rel_alt`/`RelativeAltitude` satisfies the relative-height branch. Current M3M MRK route data
often exposes `Ellh`, which satisfies the ellipsoid fallback. `HMSL`, `GPSAltitude`,
`AbsoluteAltitude`, generic altitude, and mixed reference summaries do not unlock Big routes.
I360 altitude is intentionally not used for this gate.

### 7. Count polygon intersections

Invalid coordinates and `(0, 0)` placeholders are removed. If no valid points exist, boundaries
are missing, or the source-specific filter leaves no applicable polygons, assignment is
`needs_review`.

For the remaining points, the matcher counts every polygon hit. A small combined tail of `H2`,
`H4`, and `I` hits is treated as launch/landing context when it is below `1%` of valid points
and another block remains. Those counts are retained in `ignored_block_counts` for
auditability. A single-block set is not suppressed by this rule.

The assignment branches are:

- one retained winning block: `gps_polygon_intersection`; `high` confidence when no valid
  points are unmatched, otherwise `medium`;
- an I360 video with multiple retained field blocks but one block holding a strict majority of
  all valid GPS points: `i360_majority_gps_polygon_intersection`, with that block as the sole
  `high` or `medium` assignment;
- tied top block counts: `tied_gps_block_counts`, `needs_review`;
- more than one retained block: `multi_block_gps_intersection`, `needs_review`;
- no polygon hit: `nearest_block_review`, `needs_review`, with a nearest-block suggestion when
  available;
- a weak route-boundary best fit: `weak_route_boundary_fit`, `needs_review`.

The best-fit payload is explanatory evidence, not a destination override. It prefers a field
block when its coverage is at least `75%`; otherwise a route boundary can be reported when its
coverage is at least `75%`. A weak fit is retained for operator context and is never promoted
to an automatic sorting block.

### 8. Decide whether a sorting candidate is ready

`candidate_block_id_for_assignment` returns a block only when assignment confidence is `high`
or `medium`. It then rejects any route-boundary label and any weak route-boundary best fit. A
field block plus a reliable capture date and classification with no review reasons produces a
`sorting_candidate.status` of `ready`.

Otherwise the candidate is `needs_review`. Its destination is still rendered using placeholders
so the report is actionable:

```text
IHV/SORTED/BLOCKS/<block-or-_review>/<date-or-_unknown_date>/<source>/<set>/
```

The later asset-organization stage rewrites only ready candidates to the canonical layout:

```text
IHV/SORTED/BLOCKS/<field-block>/<YYYY-MM-DD>/<source>/<set>/
```

No candidate status means that S3 writes are authorized. Approval is a separate gate.

## Source-specific outcomes

| Source               | What it can match automatically                                                                                       | What forces review                                                                                                   | Split behavior                                                                   |
| -------------------- | --------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| I360                 | One field block, including a strict majority of all valid GPS points, with high/medium confidence and a reliable date | No GPS, a tied/no-majority field result, any route boundary, missing date, or classification issue                   | Never creates split candidates or split review rows                              |
| M3M multispectral    | One field block; eligible Big-route evidence is reported but not used as a canonical block                            | Big-route-only result, weak/multiple field evidence, failed altitude gate, missing date/GPS, or classification issue | May create a field-block split candidate when ordered evidence passes all limits |
| M3M RGB/video        | One field block with medium/high assignment                                                                           | Big routes are filtered; non-Big route matches and mixed blocks remain review evidence                               | May create a field-block split candidate when the ordered evidence qualifies     |
| Mini RGB/image/video | One field block with medium/high assignment                                                                           | Big routes are filtered; non-Big route matches and mixed blocks remain review evidence                               | May create a field-block split candidate when the ordered evidence qualifies     |
| Unknown/other        | Only a field-block match with no remaining candidate reasons can be marked ready by the current payload logic         | Unknown-source review category, unsupported classification, missing date/GPS, route evidence, or ambiguous blocks    | Generic split policy applies when all evidence gates pass; I360 remains excluded |

The review queue is intentionally more conservative than the candidate status: it records an
`unknown_source_type` item whenever the extracted source is unknown or classification is
`needs_review`. The queue does not perform the final S3 write; the operator approval manifest
is the final authorization check.

## Split-candidate rules

Split detection is a review aid for a genuinely mixed set. It does not copy or delete files by
itself. The detector runs only when the assignment is a tied or multi-block review, boundaries
and ordered GPS evidence are available, and the source is not canonical I360.

The ordered field-section rules are:

1. Match each ordered point against applicable polygons, preferring a field block over an
   overlapping route boundary for section labeling.
2. Exclude route-boundary points from split sections, but retain their counts as report
   evidence.
3. Treat small `H2`, `H4`, or `I` runs as shared context using the split policy's minimum of
   three points or `2%` of candidate points. Shared context is duplicated with each approved
   split rather than becoming its own section.
4. Require at least two field blocks, at least two points per block, and at least two ordered
   contiguous sections.
5. Reject a dominant-field pattern when one block is strictly above `95%` of the total evidence
   and all remaining field-block spillover is strictly below `5%`.
6. Reject revisits when repeated-section points exceed `25%` of candidate points. Exactly `25%`
   is allowed.
7. Reject more than three ordered sections. Three is the maximum actionable split count.

I360 is rejected before sectioning, and the review-table renderer repeats the I360,
route-best-fit, dominant-field, and maximum-three-section guards so stale cached payloads
cannot leak old split rows into the operator table. A split row is still a review row: it
requires an operator `split` decision naming the target blocks.

## Review and write gates

The unsorted review table exposes one base row per set and, when the split rules pass, one row
per ordered section. Review categories include:

- `missing_timestamp`
- `missing_gps`
- `block_assignment_pending`
- `ambiguous_block_assignment`
- `unknown_source_type`

An operator can approve one block, reject a set, set a reviewed block, or choose `split` with a
comma- or newline-separated list of blocks. The action job then builds an approval manifest and
rollback manifest. Copy/tagging requires:

1. an explicit approved decision;
2. source keys and ETags that still match the report;
3. destinations that are absent or pass the guarded existing-destination check; and
4. both copy/tagging trigger and execution settings enabled.

Normal copy/tagging keeps the source object, verifies the destination copy, and records the
operation. Split approval creates one destination per reviewed field block and duplicates
shared sidecars into each destination. Rollback deletes destination copies only after
source-object and ETag preflight checks.

## Existing sorted-tree validation

The sorted-media metadata job applies the same GPS evidence and source-specific polygon filters
to the existing `IHV/SORTED/BLOCKS` tree. It additionally parses the path as
`<block>/<date>/<source>/<set>` and compares the path block with the GPS assignment:

- a different field block produces a `spatial_discrepancy` finding;
- a route-boundary assignment or route-boundary suggestion does not by itself produce a move
  finding, because routes are not canonical blocks;
- a split candidate produces a `split_candidate` finding and takes precedence over a spatial
  discrepancy for that set;
- sorted siblings with the same capture date, source, and set name can suppress a duplicate
  split finding when their existing path blocks already cover every split block.

The mismatch CSV/Markdown artifacts are review inputs.
`operator_sorted_mismatch_corrections_job` only moves or deletes sorted objects when explicitly
executed from an approved correction plan; its dry-run mode remains the default. After the job
finishes, it publishes `sorted-media-mismatch-apply-report.json` to the configured Dagster S3
report root so the backup-machine pre-upload reconcile can pull the apply report directly.

## Code ownership map

The behavior in this document is distributed across these focused owners:

- `dagster_unsorted_intake_parallel.py` — dynamic unsorted review job and report artifacts.
- `dagster_schema.py` — direct default/type-to-Dagster-Field conversion shared by specialized
  asset decorators without changing their local configuration keys.
- `metadata_report.py` — sorted-report adapter that feeds existing sorted paths through the
  current unsorted intake set builder before path-specific validation.
- `dagster_production_assets.py` — ordered production stages.
- `unsorted_intake_paths.py` — grouping, source, date, and placeholder destination fields.
- `unsorted_intake_metadata.py` and `classifier.py` — file evidence and classification.
- `i360_timestamp_adjacency.py` — canonical 15-minute, date/block-partitioned timestamp
  clustering shared by I360 report owners; it does not parse records or assign action
  identities.
- `unsorted_i360_segment_evidence.py` and `unsorted_i360_segment_grouping.py` — ready-capture
  path normalization, adaptation to the shared timestamp policy, and unsorted action-set
  assembly.
- `unsorted_intake_sets.py` and `sorted_metadata_report_assembly.py` — current-intake set
  assembly plus embedded-GPS cache-status preservation for sorted reports.
- `unsorted_embedded_gps_cache.py` — shared cache identity, local JSON persistence, and
  reusable bounded direct-S3 GET/PUT transport for sorted and unsorted extraction.
- `sorted_metadata_report_adaptation.py` — sorted-path, sidecar, and coordinate adaptation for
  sorted reports.
- `sorted_i360_validation_grouping.py` — sorted validation-row adaptation to the shared
  timestamp policy plus sorted-only action evidence and file-parent rewrites.
- `metadata_set_validation.py` and `metadata_set_validation_findings.py` — sorted-set grouping
  and classification plus path, classifier, split, and spatial review-finding policy.
- `spatial_capture_context.py` and `spatial_route_boundaries.py` — source-specific polygon
  scope.
- `spatial_assignment.py` and `spatial_best_fit.py` — point counts, confidence, and
  suggestions.
- `unsorted_sorting_candidate.py` and `sorting_candidates.py` — ready/review status and
  payload.
- `split_candidate_evidence.py` and `split_candidate_analysis.py` — ordered GPS/capture
  evidence plus preferred-boundary matching, route/context filtering, and policy selection.
- `split_candidate_sections.py`, `split_candidates.py`, and `split_candidate_policy.py` —
  contiguous section details, report eligibility/payload assembly, and tunable thresholds.
- `filename_metadata.py` — capture-token parsing, date/timestamp rendering, and stable
  report-file ordering shared by sorted and unsorted scans, review tables, and split planning.
- `value_helpers.py` — direct mapping, false-like text, and non-negative integer normalization
  shared by sorted metadata merging, I360 grouping, split planning, and mismatch artifacts.
- `sorted_media_tag_mismatch_rows.py` and `sorted_media_tag_mismatch_values.py` — flattened
  sorted-path mismatch rows plus domain-specific percentage, block-count, and split-section
  formatting.
- `sorted_mismatch_contracts.py`, `sorted_mismatch_plan_builder.py`, and
  `sorted_mismatch_plan_split.py` — shared S3 identity contracts, ordinary move planning, and
  approved split-candidate object routing.
- `sorted_mismatch_s3.py` and `sorted_mismatch_corrections.py` — approval-gated S3 execution
  and report assembly for those plans.
- `review_queue.py`, `review_table_base_rows.py`, and `review_table_rows.py` — operator-facing
  review routing, base evidence cells, and duplicate/sort/count row orchestration.
- `review_table_split_rows.py` — split-row eligibility, identity, and destination decisions.
- `review_table_split_cells.py` — split-candidate review-table columns, blank cells, and
  section evidence serialization.
- `review_decisions.py`, `review_sheet_decisions.py`, and `review_action_inputs.py` — direct
  form normalization, typed editable-sheet action policy, and workflow-input merging.
- `asset_organizer.py` and `sorting_approval.py` — canonical destinations and approval
  manifests.
- `review_action_execution_reports.py`, `review_action_copy_move.py`,
  `review_action_python_s3.py`, and `review_action_s3_config.py` — the sole guarded boto3
  operator-action S3 write path, client configuration, and operation reports.

When behavior changes, update this document together with the owning module's tests and
`map/TODO.md`.
