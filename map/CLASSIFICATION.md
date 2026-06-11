# Classification and Cataloging Pipeline

This document describes the current classification and cataloging side of the map ingestion
pipeline.

## Current status

The pipeline is partially implemented locally. It can classify sorted media sets, generate
sorting candidates for unsorted uploads, assign blocks from parsed sidecar or embedded GPS
points and KML block polygons, register datasets into the local catalog store, and emit local
STAC snapshots. Route/footprint derivation, live pgSTAC/PostGIS writers, and a human review
workflow are still pending.

## Current classification rules

The classification logic is intentionally coarse and source-driven:

- `i360_row_video` is selected when the source is `i360` or the set contains `.insv` / `.lrv`
  files.
- `derived_3d_asset` is selected when the set contains 3D asset extensions such as `.ply`,
  `.las`, `.laz`, `.splat`, or `.ksplat`, or when a sorted set path looks like a COLMAP
  `sparse/*` model folder with `.bin`, `.db`, or `.ini` model files.
- `drone_multispectral` is selected when the set looks like `m3m` multispectral capture data
  and includes raster files plus multispectral filename tokens.
- `drone_rgb_video` is selected for video suffixes such as `.mp4`, `.mov`, and DJI `.lrf`
  low-resolution video files.
- `drone_rgb_image` is selected for image and raster suffixes such as `.jpg`, `.jpeg`, `.dng`,
  `.tif`, and `.tiff`.

Confidence is expressed as `high`, `medium`, or `needs_review`. Unknown or low-trust cases
carry review reasons forward so they can be routed into the review queue.

## How unsorted intake uses the classifier

- `map.ingestion.unsorted_intake_sets._group_path` groups objects into logical upload sets.
- `map.ingestion.unsorted_intake_sets._capture_date` infers a capture date from folder names,
  filename metadata, or S3 last-modified time.
- `map.ingestion.spatial_assignment` can load KML block polygons and intersect parsed sidecar
  or embedded GPS points with those polygons when `block_kml_dir` is configured.
- `map.ingestion.unsorted_intake_sets._sorting_candidate` constructs the proposed sorted
  destination prefix and marks sets as `ready` or `needs_review`.
- `map.ingestion.unsorted_intake.build_unsorted_media_intake_report` writes those candidates
  into the unsorted intake report.

The current intake report is designed to help operators decide what would be copied into the
canonical sorted layout before any destructive action happens.

## Review queue records

Unsorted intake now emits a top-level `review_queue` array alongside the per-set records. Each
review item has a stable `review_id`, `status`, `priority`, `categories`, `reasons`,
`suggested_actions`, the proposed sorting destination, and evidence such as capture-date source,
GPS sidecar summary, extensions, required tools, and sample keys.

The current queue categories are:

- `missing_timestamp`: no reliable capture date has been extracted.
- `missing_gps`: no GPS sidecar points were parsed for the set.
- `block_assignment_pending`: block assignment still requires GPS/GIS classification or manual
  input.
- `ambiguous_block_assignment`: block evidence is tied, multi-block, or otherwise ambiguous.
- `unknown_source_type`: source platform or asset class cannot be classified confidently.

## How sorted registration uses the classifier

- `map.ingestion.classifier.classify_sorted_media_set` classifies a sorted media set from the
  parsed sorted path and sampled object names.
- `map.ingestion.pipeline.register_sorted_media_scan` applies that classification, builds
  dataset metadata, validates the record, and writes the local catalog and STAC snapshot.
- `map.ingestion.store.CatalogStore` persists the local JSON dataset catalog, assets, products,
  review queue, event log, and audit trail.

## What is still pending

- Unbounded embedded-media GPS extraction across every source file by default.
- Route and footprint derivation beyond sidecar point-to-block assignment.
- Multi-block splits and confidence scoring from real spatial intersection.
- A user-facing review queue workflow that consumes the structured JSON queue records.
- Writes to live pgSTAC and PostGIS services.
- Copy/tagging into the production sorted S3 layout.

## Related implementation files

- [map/ingestion/classifier.py](ingestion/classifier.py)
- [map/ingestion/unsorted_intake_sets.py](ingestion/unsorted_intake_sets.py)
- [map/ingestion/pipeline.py](ingestion/pipeline.py)
- [map/ingestion/store.py](ingestion/store.py)
- [map/ingestion/dagster_defs.py](ingestion/dagster_defs.py)
