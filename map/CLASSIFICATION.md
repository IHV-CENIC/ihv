# Classification and Cataloging Pipeline

This document describes the current classification and cataloging side of the map ingestion
pipeline.

## Current status

The pipeline is implemented locally and has opt-in live PostGIS/pgSTAC writers. It can classify
sorted media sets, generate sorting candidates for unsorted uploads, assign blocks from parsed
sidecar or embedded GPS points and typed PostGIS polygons, derive report-local capture path and
footprint geometry, register datasets into the local or live catalog store, and emit STAC
snapshots. Structured review queues plus approval/rollback action paths are implemented; the
remaining gaps are broad default extractor execution, complete multi-block media splitting, and
a richer user-facing review surface.

## Current classification rules

The classification logic is intentionally coarse and source-driven:

- `i360_row_video` is selected when the source is `i360` or the set contains `.insv` / `.lrv`
  files.
- `derived_3d_asset` is selected when the set contains 3D asset extensions such as `.ply`,
  `.las`, `.laz`, `.splat`, or `.ksplat`, or when a sorted set path looks like a COLMAP
  `sparse/*` model folder with `.bin`, `.db`, or `.ini` model files.
- `drone_multispectral` is selected when the set looks like `m3m` multispectral capture data
  and includes raster files plus multispectral filename tokens.
- `drone_rgb_video` is selected for video suffixes such as `.mp4`, `.m4v`, `.mov`, and DJI
  `.lrf` low-resolution video files. The source remains `iphone` for iPhone exports.
- `drone_rgb_image` is selected for image and raster suffixes such as `.arw`, `.dng`, `.heic`,
  `.heif`, `.hif`, `.jpg`, `.jpeg`, `.png`, `.tif`, and `.tiff`. Sony A7CR `.ARW`/`.HIF` pairs
  are retained as one capture and classified under the normalized `a7cr` source.
- An iPhone video whose path or filename contains `timelapse`, `time-lapse`, or `time lapse` is
  assigned `modality: timelapse`; other iPhone videos use `modality: video` and iPhone stills
  use `modality: rgb`.

Confidence is expressed as `high`, `medium`, or `needs_review`. Unknown or low-trust cases
carry review reasons forward so they can be routed into the review queue.

## How unsorted intake uses the classifier

- `map.ingestion.unsorted_intake_grouping.group_path` groups objects into logical upload sets.
  I360 captures use their video capture token, Mini files with DJI timestamp/index names use
  that capture token inside a DCIM folder, and M3M/DCIM fallbacks still use the camera folder
  when no explicit DJI set folder is present.
- `map.ingestion.unsorted_intake_sets.build_set_records` owns grouped iteration and bounded
  embedded-GPS budgets. Its direct `unsorted_intake_set_records` owner constructs each
  reviewable set record, inferring capture dates from folders, filename metadata, embedded
  camera metadata, or S3 last-modified time.
- `map.ingestion.spatial_boundary_source` loads typed current geometry directly from PostGIS,
  and `map.ingestion.spatial_assignment` intersects parsed sidecar or embedded GPS points with
  those polygons. It delegates drone containment decisions to `spatial_footprint_assignment`
  and ordinary or single-block point-vote decisions to `spatial_point_assignment`.
- `map.ingestion.spatial_capture_geometry` turns bounded GPS samples into GeoJSON point or
  `LineString` capture geometry, bounds, and derived footprints.
- `map.ingestion.spatial_record_candidates` projects that geometry and assignment evidence into
  stable dataset-facing spatial records.
- `map.ingestion.unsorted_sorting_candidate.build_sorting_candidate` constructs the proposed
  sorted destination prefix and marks sets as `ready` or `needs_review`.
- `map.ingestion.unsorted_intake.build_unsorted_media_intake_report` writes those candidates
  into the unsorted intake report.

The current intake report is designed to help operators decide what would be copied into the
canonical sorted layout before any destructive action happens.

## Approval gate before copy/tagging

`ready` means the extraction and classification evidence is sufficient to propose a sorted
destination. It does not mean the set is approved for S3 writes. The operator approval step is
handled by `map.ingestion.sorting_approval` and the `sorting-approval-plan` CLI command, which
builds two inert JSON artifacts from the unsorted-intake report:

- an approval manifest listing ready candidates, exact source objects, proposed destination
  objects, preflight checks, and an `approval.status` that defaults to `pending`;
- a rollback manifest for explicitly approved candidates that deletes destination copies only
  and keeps the original unsorted source objects intact.

The production copy/tagging command consumes the approval manifest, rejects non-approved
candidates, verifies source keys and ETags against the report, and refuses existing
destinations. The review-actions Dagster job can also execute the rollback manifest as an
explicit rollback request; rollback verifies the original source object and ETag, verifies the
destination copy exists, and deletes destination copies only.

For mixed-block captures, operators can keep the set together by assigning one reviewed block,
or use a split review action with multiple block IDs. Split actions generate one ready
candidate per reviewed block and duplicate the same source objects, including sidecars, into
each block-specific destination.

## Review queue records

Unsorted intake now emits a top-level `review_queue` array alongside the per-set records. Each
review item has a stable `review_id`, `status`, `priority`, `categories`, `reasons`,
`suggested_actions`, the proposed sorting destination, and evidence such as capture-date
source, GPS sidecar summary, extensions, required tools, and sample keys.

The current queue categories are:

- `missing_timestamp`: no reliable capture date has been extracted.
- `missing_gps`: no GPS sidecar or embedded media points were parsed for the set.
- `block_assignment_pending`: block assignment still requires GPS/GIS classification or manual
  input.
- `ambiguous_block_assignment`: block evidence is tied, multi-block, or otherwise ambiguous.
- `unknown_source_type`: source platform or asset class cannot be classified confidently.

## How sorted registration uses the classifier

- `map.ingestion.classifier.classify_sorted_media_set` classifies a sorted media set from the
  parsed sorted path and sampled object names.
- `map.ingestion.sorted_media_registration.register_sorted_media_scan` applies that
  classification, builds dataset metadata, validates the record, and writes to the configured
  catalog backend.
- `map.ingestion.store.CatalogStore` persists the local JSON dataset catalog, assets, products,
  review queue, event log, and audit trail.
- `map.ingestion.live_catalog.LiveCatalogStore` is the opt-in live backend for PostGIS/pgSTAC.
  It writes dataset/spatial rows to `gis.map_catalog_datasets`, pgSTAC collections/items,
  review rows, and matching append-only audit rows.

## What is still pending

- Unbounded embedded-media GPS extraction across every source file by default.
- Unbounded route and footprint geometry extraction for every media set by default.
- Confidence scoring refinements from real spatial intersection.
- A richer user-facing review UI beyond editable review-table decisions and action manifests.
- Broad unattended copy/tagging and derivative execution across every source type.

## Related implementation files

- [map/ingestion/classifier.py](ingestion/classifier.py)
- [map/ingestion/unsorted_intake_sets.py](ingestion/unsorted_intake_sets.py)
- [map/ingestion/unsorted_sorting_candidate.py](ingestion/unsorted_sorting_candidate.py)
- [map/ingestion/spatial_capture_geometry.py](ingestion/spatial_capture_geometry.py)
- [map/ingestion/spatial_record_candidates.py](ingestion/spatial_record_candidates.py)
- [map/ingestion/sorting_approval.py](ingestion/sorting_approval.py)
- [map/ingestion/pipeline.py](ingestion/pipeline.py)
- [map/ingestion/catalog_backends.py](ingestion/catalog_backends.py)
- [map/ingestion/store.py](ingestion/store.py)
- [map/ingestion/dagster_defs.py](ingestion/dagster_defs.py)
