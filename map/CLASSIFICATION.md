# Classification and Cataloging Pipeline

This document describes the current classification and cataloging side of the map ingestion
pipeline.

## Current status

The pipeline is partially implemented locally. It can classify sorted media sets, generate
sorting candidates for unsorted uploads, register datasets into the local catalog store, and
emit local STAC snapshots. The GIS-backed block and route assignment path, live pgSTAC/PostGIS
writers, and human review workflow are still pending.

## Current classification rules

The classification logic is intentionally coarse and source-driven:

- `i360_row_video` is selected when the source is `i360` or the set contains `.insv` / `.lrv`
  files.
- `derived_3d_asset` is selected when the set contains 3D asset extensions such as `.ply`,
  `.las`, `.laz`, `.splat`, or `.ksplat`.
- `drone_multispectral` is selected when the set looks like `m3m` multispectral capture data
  and includes raster files plus multispectral filename tokens.
- `drone_rgb_video` is selected for video suffixes such as `.mp4` and `.mov`.
- `drone_rgb_image` is selected for image and raster suffixes such as `.jpg`, `.jpeg`, `.dng`,
  `.tif`, and `.tiff`.

Confidence is expressed as `high`, `medium`, or `needs_review`. Unknown or low-trust cases
carry review reasons forward so they can be routed into the review queue.

## How unsorted intake uses the classifier

- `map.ingestion.unsorted_intake_sets._group_path` groups objects into logical upload sets.
- `map.ingestion.unsorted_intake_sets._capture_date` infers a capture date from folder names,
  filename metadata, or S3 last-modified time.
- `map.ingestion.unsorted_intake_sets._sorting_candidate` constructs the proposed sorted
  destination prefix and marks sets as `ready` or `needs_review`.
- `map.ingestion.unsorted_intake.build_unsorted_media_intake_report` writes those candidates
  into the unsorted intake report.

The current intake report is designed to help operators decide what would be copied into the
canonical sorted layout before any destructive action happens.

## How sorted registration uses the classifier

- `map.ingestion.classifier.classify_sorted_media_set` classifies a sorted media set from the
  parsed sorted path and sampled object names.
- `map.ingestion.pipeline.register_sorted_media_scan` applies that classification, builds
  dataset metadata, validates the record, and writes the local catalog and STAC snapshot.
- `map.ingestion.store.CatalogStore` persists the local JSON dataset catalog, assets, products,
  review queue, event log, and audit trail.

## What is still pending

- GPS/GIS-based block and route assignment.
- Multi-block splits and confidence scoring from real spatial intersection.
- A user-facing review queue workflow instead of JSON records only.
- Writes to live pgSTAC and PostGIS services.
- Copy/tagging into the production sorted S3 layout.

## Related implementation files

- [map/ingestion/classifier.py](ingestion/classifier.py)
- [map/ingestion/unsorted_intake_sets.py](ingestion/unsorted_intake_sets.py)
- [map/ingestion/pipeline.py](ingestion/pipeline.py)
- [map/ingestion/store.py](ingestion/store.py)
- [map/ingestion/dagster_defs.py](ingestion/dagster_defs.py)
