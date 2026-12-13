# Classification and Cataloging Pipeline

This document describes the current classification and cataloging side of the map ingestion
pipeline.

## Current status

The local pipeline has opt-in live PostGIS/pgSTAC writers. It classifies sorted media sets and
generates sorting candidates for unsorted uploads. It assigns blocks from parsed sidecar or
embedded GPS points and typed PostGIS polygons. It derives report-local capture path and
footprint geometry. It registers datasets in the local or live catalog store and emits STAC
snapshots.

The pipeline also has structured review queues and approval/rollback action paths. Remaining
gaps are broad default extractor execution, complete multi-block media splitting, and a richer
user-facing review surface.

## Current classification rules

The classifier applies coarse rules based on the source:

- The classifier selects `i360_row_video` when the source is `i360` or the set contains `.insv`
  / `.lrv` files.
- The classifier selects `derived_3d_asset` when the set contains 3D asset extensions such as
  `.ply`, `.las`, `.laz`, `.splat`, or `.ksplat`. It also selects this class for a sorted set
  path resembling a COLMAP `sparse/*` model folder with `.bin`, `.db`, or `.ini` model files.
- The classifier selects `drone_multispectral` when the set looks like `m3m` multispectral
  capture data and includes raster files plus multispectral filename tokens.
- The classifier selects `drone_rgb_video` for video suffixes such as `.mp4`, `.m4v`, `.mov`,
  and DJI `.lrf` low-resolution video files. The source remains `iphone` for iPhone exports.
- The classifier selects `drone_rgb_image` for image and raster suffixes such as `.arw`,
  `.dng`, `.heic`, `.heif`, `.hif`, `.jpg`, `.jpeg`, `.png`, `.tif`, and `.tiff`. It keeps Sony
  A7CR `.ARW`/`.HIF` pairs as one capture under the normalized `a7cr` source.
- For an iPhone video with `timelapse`, `time-lapse`, or `time lapse` in its path or filename,
  the classifier assigns `modality: timelapse`. Other iPhone videos use `modality: video`.
  iPhone stills use `modality: rgb`.

The classifier reports confidence as `high`, `medium`, or `needs_review`. Unknown or low-trust
cases carry review reasons forward for routing into the review queue.

## How unsorted intake uses the classifier

- `ingestion.intake.unsorted_intake_grouping.group_path` groups objects into logical upload
  sets. I360 captures use their video capture token. Mini files require a supported DJI
  timestamp/index filename and use its capture token under the parent folder. M3M/DCIM
  fallbacks still use the camera folder when no explicit DJI set folder is present.
- `ingestion.intake.unsorted_intake_sets.build_set_records` owns grouped iteration and bounded
  embedded-GPS budgets. Its direct `unsorted_intake_set_records` owner constructs each
  reviewable set record, inferring capture dates from folders, filename metadata, embedded
  camera metadata, or S3 last-modified time.
- `ingestion.catalog.live.spatial_boundary_source` loads typed current geometry directly from
  PostGIS, and `ingestion.spatial.spatial_assignment` intersects parsed sidecar or embedded GPS
  points with those polygons. It binds shared evidence privately across drone containment and
  ordinary or single-block point-vote decisions.
- `ingestion.spatial.spatial_capture_geometry` turns bounded GPS samples into GeoJSON point or
  `LineString` capture geometry, bounds, and derived footprints.
- `ingestion.spatial.spatial_record_candidates` projects that geometry and assignment evidence
  into stable dataset-facing spatial records.
- `ingestion.intake.unsorted_sorting_candidate.build_sorting_candidate` constructs the proposed
  sorted destination prefix and marks sets as `ready` or `needs_review`.
- `ingestion.intake.unsorted_intake.build_unsorted_media_intake_report` returns those
  candidates in the unsorted intake report.

The intake report helps us decide what to copy into the canonical sorted layout before any
destructive action happens.

## Approval gate before copy/tagging

`ready` means the extraction and classification evidence is sufficient to propose a sorted
destination. It does not approve S3 writes. `ingestion.sorting.approval.manifests` and the
`sorting-approval-plan` CLI command handle operator approval. The command builds two inert JSON
artifacts from the unsorted-intake report:

- an approval manifest listing ready candidates, exact source objects, proposed destination
  objects, preflight checks, and an `approval.status` that defaults to `pending`.
- a rollback manifest for explicitly approved candidates that deletes destination copies only
  and keeps the original unsorted source objects intact.

The production copy/tagging command consumes the approval manifest, rejects non-approved
candidates and verifies source keys and ETags against the report. It rejects conflicting
destinations and reuses destinations that meet the approved copy-matching policy.
`ingestion.review.review_action_s3_destinations` owns matching rules, including explicit
size-only reuse for duplicate-source moves. The review-actions Dagster job can also execute the
rollback manifest as an explicit rollback request. Rollback verifies the original source object
and ETag. It verifies that the destination copy exists and deletes destination copies only.

For mixed-block captures, we can keep the set together by assigning one reviewed block, or use
a split review action with multiple block IDs. Split actions generate one ready candidate per
reviewed block and duplicate the same source objects, including sidecars, into each
block-specific destination.

## Review queue records

Unsorted intake now emits a top-level `review_queue` array alongside the per-set records. Each
review item has a stable `review_id`, `status`, `priority`, `categories`, `reasons`,
`suggested_actions`, the proposed sorting destination, and evidence such as capture-date
source, GPS sidecar summary, extensions, required tools, and sample keys.

The current queue categories are:

- `missing_timestamp`: extraction found no reliable capture date.
- `missing_gps`: parsing found no GPS sidecar or embedded media points for the set.
- `block_assignment_pending`: block assignment still requires GPS/GIS classification or manual
  input.
- `ambiguous_block_assignment`: block evidence has a tie, spans multiple blocks, or is
  otherwise ambiguous.
- `unknown_source_type`: the classifier cannot confidently identify the source platform or
  asset class.

## How sorted registration uses the classifier

- `ingestion.intake.classifier.classify_sorted_media_set` classifies a sorted media set from
  the parsed sorted path and sampled object names.
- `ingestion.sorting.sorted_media_registration.register_sorted_media_scan` applies that
  classification, builds dataset metadata, validates the record, and writes to the configured
  catalog backend.
- `ingestion.catalog.local.store.CatalogStore` binds local dataset queries and writes,
  related-record queries and writes, STAC persistence and audit history under one filesystem
  root.
- `ingestion.catalog.live.catalog.LiveCatalogStore` binds the corresponding PostGIS/pgSTAC
  owners to one connection and schema. Dataset writes use `gis.map_catalog_datasets`. Separate
  owners persist spatial rows, pgSTAC collections/items, review rows and append-only audit
  rows.

## What is still pending

- Unbounded embedded-media GPS extraction across every source file by default.
- Unbounded route and footprint geometry extraction for every media set by default.
- Confidence scoring refinements from real spatial intersection.
- A richer user-facing review UI beyond editable review-table decisions and action manifests.
- Broad unattended copy/tagging and derivative execution across every source type.

## Related implementation files

- [ingestion/intake/classifier.py](../ingestion/intake/classifier.py)
- [ingestion/intake/unsorted_intake_sets.py](../ingestion/intake/unsorted_intake_sets.py)
- [ingestion/intake/unsorted_sorting_candidate.py](../ingestion/intake/unsorted_sorting_candidate.py)
- [ingestion/spatial/spatial_capture_geometry.py](../ingestion/spatial/spatial_capture_geometry.py)
- [ingestion/spatial/spatial_record_candidates.py](../ingestion/spatial/spatial_record_candidates.py)
- [ingestion/sorting/approval/manifests.py](../ingestion/sorting/approval/manifests.py)
- [ingestion/workflows/pipeline.py](../ingestion/workflows/pipeline.py)
- [ingestion/catalog/catalog_backends.py](../ingestion/catalog/catalog_backends.py)
- [ingestion/catalog/local/store.py](../ingestion/catalog/local/store.py)
- [ingestion/dagster/dagster_defs.py](../ingestion/dagster/dagster_defs.py)
