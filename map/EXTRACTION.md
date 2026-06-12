# Metadata Extraction Pipeline

This document describes the current extraction side of the map ingestion pipeline. The
implementation is intentionally split between what is already running locally and what is still
planned for the production S3/PostGIS/pgSTAC path.

## Current status

The extraction pipeline is partially implemented. It can inventory unsorted and sorted S3
objects, capture file-level metadata, record which external extractors are required for each
file type, parse bounded GPS sidecar text, optionally sample embedded media GPS with ExifTool,
and pass parsed GPS points into block assignment when KML boundaries are configured. The
Dagster runtime image now packages ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio for live
cluster runs. It does not yet execute the full media extractor stack across every raw media
asset by default or write live spatial catalog records.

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
- `map.ingestion.spatial_geometry` derives dataset-facing GeoJSON capture paths, point
  geometry, bbox footprints, and local spatial-record candidates from the same bounded GPS
  samples.
- `map.ingestion.metadata_report.build_sorted_media_metadata_report` scans sorted S3 media and
  records object-level metadata, parsed path fields, and sidecar pairings.
- `map/k8s/Dockerfile.dagster` packages the cluster runtime tools used by extractor-capable
  Dagster jobs.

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
- Capture geometry derived from bounded GPS samples, including `capture_path`, `footprint`, and
  `spatial_record_candidates` payloads in the unsorted intake report.
- First-class `review_queue` records for unresolved timestamp, GPS, source-type, and block
  assignment decisions.
- Approval and rollback manifests generated from the report by
  `map.ingestion.sorting_approval`; these manifests are inert and do not copy, tag, move, or
  delete S3 objects.
- Fresh sorted-media metadata reports that do not depend on standalone sorter output, including
  set-level validation findings for sorted groups whose path metadata or classification
  confidence still need review.

## What is still pending

- Running the full extractor stack over every full media file by default in normal scheduled
  runs.
- Live execution of approved copy/tagging decisions after operator review.

## Related implementation files

- [map/ingestion/unsorted_intake.py](ingestion/unsorted_intake.py)
- [map/ingestion/unsorted_intake_metadata.py](ingestion/unsorted_intake_metadata.py)
- [map/ingestion/metadata_report.py](ingestion/metadata_report.py)
- [map/ingestion/spatial_geometry.py](ingestion/spatial_geometry.py)
- [map/ingestion/sorting_approval.py](ingestion/sorting_approval.py)
- [map/ingestion/dagster_defs.py](ingestion/dagster_defs.py)
- [map/ingestion/cli.py](ingestion/cli.py)
