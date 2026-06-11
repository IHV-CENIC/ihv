# Metadata Extraction Pipeline

This document describes the current extraction side of the map ingestion pipeline. The
implementation is intentionally split between what is already running locally and what is still
planned for the production S3/PostGIS/pgSTAC path.

## Current status

The extraction pipeline is partially implemented. It can inventory unsorted and sorted S3
objects, capture file-level metadata, record which external extractors are required for each
file type, parse bounded GPS sidecar text, optionally sample embedded media GPS with ExifTool,
and pass parsed GPS points into block assignment when KML boundaries are configured. It does
not yet execute the full media extractor stack across every raw media asset by default or write
live spatial catalog records.

## What runs today

- `map.ingestion.unsorted_intake.build_unsorted_media_intake_report` scans
  `IHV_UPLOAD/_unsorted/`, groups candidate upload sets, and records per-file metadata.
- `map.ingestion.unsorted_intake_metadata.file_record` captures object key, URI, size, ETag,
  last-modified time, filename-derived hints, media role, and extraction requirements.
- `map.ingestion.unsorted_intake_metadata._extraction_requirements` enumerates the planned
  toolchain for each file type:
  - `exiftool` for image and container metadata.
  - `ffmpeg` / `ffprobe` for video streams and timing.
  - `gdalinfo` for raster spatial metadata.
  - `rasterio` for Python-side raster inspection.
  - `sidecar_parser` for GPS-bearing text sidecars.
- `map.ingestion.unsorted_intake_metadata._sidecar_gps_metadata` loads bounded sidecar text and
  summarizes GPS points when parsing is enabled.
- `map.ingestion.embedded_gps` can localize bounded media samples and parse ExifTool
  latitude/longitude output when embedded GPS sampling is explicitly enabled.
- `map.ingestion.spatial_assignment` consumes parsed sidecar or embedded GPS points and KML
  block polygons to produce assignment confidence and review evidence.
- `map.ingestion.metadata_report.build_sorted_media_metadata_report` scans sorted S3 media and
  records object-level metadata, parsed path fields, and sidecar pairings.

## Inputs the extractor already uses

- S3 object metadata: key, size, last modified time, and ETag.
- Filename hints: date tokens, multispectral band tokens, and camera-style suffixes.
- Sorted or unsorted path structure when present.
- Optional sidecar text for GPS and timing hints.

## Outputs the extractor already emits

- File-level metadata records in the unsorted intake report.
- Per-set extraction requirement summaries.
- GPS sidecar summaries for review planning.
- Sidecar and embedded-GPS block assignment evidence when those extractors and block KMLs are
  configured.
- First-class `review_queue` records for unresolved timestamp, GPS, source-type, and block
  assignment decisions.
- Fresh sorted-media metadata reports that do not depend on the legacy sorter output.

## What is still pending

- Running external extractor tools over every full media file by default.
- Deriving real capture footprints and capture paths.
- Splitting or approving multi-block captures beyond the current review routing.
- Writing spatial output to live PostGIS tables.
- Writing registered catalog records to live pgSTAC instead of the local JSON store.

## Related implementation files

- [map/ingestion/unsorted_intake.py](ingestion/unsorted_intake.py)
- [map/ingestion/unsorted_intake_metadata.py](ingestion/unsorted_intake_metadata.py)
- [map/ingestion/metadata_report.py](ingestion/metadata_report.py)
- [map/ingestion/dagster_defs.py](ingestion/dagster_defs.py)
- [map/ingestion/cli.py](ingestion/cli.py)
