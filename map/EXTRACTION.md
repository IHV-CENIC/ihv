# Metadata Extraction Pipeline

This document describes the current extraction side of the map ingestion pipeline. The
implementation is intentionally split between what is already running locally and what is still
planned for the production S3/PostGIS/pgSTAC path.

## Current status

The extraction pipeline is partially implemented. It can inventory unsorted and sorted S3
objects, capture file-level metadata, record which external extractors are required for each
file type, parse bounded GPS sidecar text, optionally sample embedded media GPS with ExifTool,
optionally record bounded ExifTool, ffprobe, GDAL, and Rasterio output for locally mounted
objects, link parsed I360 embedded GPS summaries to the `metadata/I360_EMBEDDED.csv` field
catalog, and pass parsed GPS points into block assignment when KML boundaries are configured.
The Dagster runtime image now packages ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio for live
cluster runs. Embedded-GPS extraction invokes the packaged PATH-resolved `exiftool` command;
there is no map-specific environment override. Ready intake candidates can be rewritten into
the canonical `IHV/SORTED/BLOCKS/...` layout for approval planning, and ready organized reports
can produce non-destructive derivative-generation plans. Ready report sets can also be
explicitly registered through the local catalog or live PostGIS/pgSTAC store, then
report-driven publish decisions can either make registered datasets visible or keep them
catalog-only with an audit event. Dagster now exposes that report chain through
`map_ingestion_production_pipeline_job`. The pipeline does not execute the full media extractor
stack across every raw media asset by default or upload processed outputs by itself.
`map_sorted_extractor_job` provides an explicit selected-set path for full-media metadata
extraction without a FUSE mount: it excludes nested `derivatives/` outputs, gives each bounded
worker one source object in temporary storage, removes it after extraction, and records bounded
tool output. This selected batch path carries an extractor-only Kubernetes resource profile
rather than inheriting the generic report-job cap: `throughput` requests 16 CPU and 32 GiB for
16 workers, and the pod releases that allocation immediately after the run completes. In
Dagster, the production job exposes each report step as a numbered stage asset so operators can
see the sequence before and after a run. `dagster_production_workflow` owns sequential
execution for the standalone report-chain helper; `dagster_production_results` separately
shapes the already-materialized stage outputs used by the final asset without invoking report
builders.

As of 2026-08-12, the checked-in definitions assemble 10 explicit named jobs, 20 assets, 3
schedules, and 1 sensor. `dagster_asset_jobs` owns the ordered jobs, `dagster_schedules` owns
nightly and guarded direct-ODM policy, and `dagster_defs` composes those direct owners. The
latest scheduled sorted-media report contains 78,848 objects across 130 sets, but records 0
extractor outputs because the scheduled path is requirement/report-first rather than a full
external-tool execution over every object.

## What runs today

- `map.ingestion.unsorted_intake_options` owns the unsorted source defaults and immutable
  discovery, extraction, cache, and report settings without importing the S3 workflow.
- `map.ingestion.unsorted_intake.build_unsorted_media_intake_report` scans
  `IHV_UPLOAD/_unsorted/`, groups candidate upload sets, and records per-file metadata.
- `map.ingestion.unsorted_intake_metadata.file_record` captures object key, URI, size, ETag,
  last-modified time, filename-derived hints, media role, and extraction requirements.
- `map.ingestion.unsorted_intake_set_record_files` owns per-set file construction plus deferred
  extractor and I360 enrichment, then selects sidecar-first or bounded embedded-GPS handling.
- `map.ingestion.unsorted_embedded_gps_records` owns eligible file selection and canonical
  extracted, oversized, and sidecar-satisfied metadata. `map.ingestion.unsorted_embedded_gps`
  owns typed extraction limits, cache coordination, and single/batch loader dispatch without
  forwarding that record policy.
- `map.ingestion.unsorted_intake_set_record_analysis` owns derived capture, classification,
  altitude, spatial, split, and sorting evidence; `..._set_records` assembles those direct
  payloads into the stable report envelope.
- `map.ingestion.extractor_requirements.extraction_requirements` enumerates the planned
  toolchain for each file type:
  - `exiftool` for image and container metadata.
  - `ffmpeg` / `ffprobe` for video streams and timing.
  - `gdalinfo` for raster spatial metadata.
  - `rasterio` for Python-side raster inspection.
  - `sidecar_parser` for GPS-bearing text sidecars.
- `map.ingestion.extractor_recording_config` owns immutable recording options, S3 materializer
  typing, and normalized config construction without importing materialization effects.
- `map.ingestion.extractor_object_recording` owns mounted/S3-temporary input selection and
  normalized per-object outcomes.
- `map.ingestion.extractor_recording` owns concurrent attachment of extractor records to report
  file collections.
- `map.ingestion.extractor_execution_contracts` owns injectable runner, Rasterio-reader, and
  execution-config typing without importing command or output-normalization policy.
- `map.ingestion.extractor_execution` owns supported local commands, bounded stdout/stderr or
  Rasterio metadata normalization.
- `map.ingestion.extractor_output_summary` owns pure per-report status and tool aggregation
  without importing local execution policy.
- `map.ingestion.unsorted_intake_metadata._sidecar_gps_metadata` loads bounded sidecar text and
  summarizes GPS points plus DJI altitude samples when parsing is enabled.
- `map.ingestion.altitude_samples` owns finite-value coercion, source tags, and
  altitude-reference classification; `map.ingestion.altitude_summaries` owns report-facing and
  weighted set-level aggregation. Sidecar, ExifTool, embedded-GPS, and spatial consumers import
  their direct owner.
- `map.ingestion.embedded_gps` can localize bounded media samples and parse ExifTool
  latitude/longitude and altitude output when embedded GPS sampling is explicitly enabled.
- `map.ingestion.i360_embedded_metadata` links I360 sets with parsed embedded GPS points to the
  GPS telemetry rows in `metadata/I360_EMBEDDED.csv`.
- `map.ingestion.spatial_assignment` consumes parsed sidecar or embedded GPS points and KML
  block polygons, collects shared point/footprint evidence, and delegates stable decisions to
  `map.ingestion.spatial_footprint_assignment` or `map.ingestion.spatial_point_assignment`.
  `map.ingestion.spatial_assignment_contract` owns the immutable decision and optional-field
  report serialization; `map.ingestion.spatial_assignment_payload` owns review, block, and
  route-boundary decision builders without re-exporting the contract.
- `map.ingestion.spatial_footprint_points` separates implausible GPS jumps and short
  launch/landing endpoints before hull construction. `map.ingestion.spatial_footprint_geometry`
  owns segmented convex rings and their GeoJSON serialization, while
  `map.ingestion.spatial_boundary_geometry` owns polygon coverage and field adjacency.
  `map.ingestion.spatial_boundary_fit` composes that evidence into the stable fit report, and
  `map.ingestion.spatial_capture_geometry` retains the raw capture path and derived footprint.
  `map.ingestion.spatial_record_candidates` separately projects that evidence into local
  dataset-facing records.
- `map.ingestion.split_candidates` derives ordered route sections and independently checks each
  section footprint. `map.ingestion.sorted_split_media_assignment` inventories media and
  sidecars, groups capture points, resolves direct and paired section evidence, and reports
  unassigned, ambiguous, or empty destinations. `map.ingestion.sorted_split_candidate_plan`
  applies route and combination safety gates, duplicates complete sidecars, and emits plaintext
  split-lineage marker plans.
- `map.ingestion.spatial_classifier` can re-run block and route assignment against an existing
  unsorted intake report when `capture_geometry` already exists.
- `map.ingestion.asset_organizer` rewrites ready sorting candidates from an intake report into
  `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/` destinations for approval planning.
- `map.ingestion.derivative_planning` builds planned COG, NDVI COG, thumbnail, frame-sample,
  proxy-video, panorama, and OpenDroneMap product jobs for ready organized sets, while
  `map.ingestion.derivative_generator` owns JSON report loading and writing.
- `map.ingestion.kubernetes_job_identity` owns bounded names, slugs, and stage labels;
  `map.ingestion.kubernetes_job_manifest` owns the shared `batch/v1` Job envelope, resource
  requirements, and volume mounts; and `map.ingestion.kubernetes_rclone_container` owns the
  transfer image, secret, S3 bootstrap, generated configuration volume, and common 12-hour
  one-container transfer Job assembly. Direct-ODM and I360 transfer renderers share that
  assembly while retaining pipeline-specific names, labels, containers, resource-profile
  choices, PVC contracts, validation, and scheduling. The multi-container full-resolution COG
  Job continues to use the generic manifest owner directly.
- `map.ingestion.direct_odm_batch_job_support` owns the direct-ODM namespace, shared scratch
  PVC, and bounded names. `map.ingestion.direct_odm_batch_process_job` owns the high-resource
  ODM processor, while `map.ingestion.direct_odm_batch_transfer_jobs` owns low-resource source
  download and workspace publication. Lifecycle and retry owners consume those stages directly;
  the retired aggregate Job renderer is not a compatibility surface.
- `map.ingestion.i360_stitch_transfer_jobs` owns raw-source download and verified
  stitched-output publication, while `map.ingestion.i360_stitch_process_job` owns the
  GPU-scheduled Media SDK stage. `map.ingestion.i360_stitch_job_support` owns only their shared
  derivative validation, batch workspace identity, PVC contract, and bounded names.
  `map.ingestion.i360_stitch_manifest` composes those direct owners in stage order, and
  `map.ingestion.i360_stitch_execution_plan` validates the rendered Job metadata, groups
  datasets, and produces typed three-stage execution plans. `map.ingestion.i360_stitch_runner`
  consumes those plans to create and wait for Jobs serially so the GPU allocation does not idle
  during transfers. The runtime does not re-export planning APIs, and the retired aggregate
  `i360_stitch_jobs` module is not a compatibility surface.
- `map.ingestion.i360_stitch_process_scripts` owns the processor script contract for the
  `ihv-i360-media-sdk-stitch` adapter. `map.ingestion.i360_media_sdk_command` owns typed, pure
  output sizing, model selection, codec/bitrate validation, and Desktop MediaSDK command
  assembly. `map.ingestion.i360_media_sdk_adapter` retains environment defaults, source
  probing, subprocess execution, and CLI behavior without forwarding that policy.
  `map.ingestion.i360_metadata_attachment_contracts` owns typed inputs, schema markers, source
  validation, and telemetry summaries; direct encoder and decoder modules own deterministic
  payload construction and complete integrity/readback validation, respectively.
  `map.ingestion.i360_metadata_attachment` retains build and verify command orchestration while
  consuming the repository file-digest and JSON document owners. The generated script imports
  the decoder directly, and the processor image packages every direct dependency, including
  `scripts.file_hashes` and `scripts.json_helpers`. The script emits only options consumed by
  this active contract. Together they wrap Insta360's Desktop MediaSDK C++ APIs for `.insv` to
  2:1 MP4 export, flow-state stabilization, AI stitching, H.265 encoding, and source-bitrate
  preservation. Processor Jobs select MediaSDK's software codec path because Nautilus' isolated
  GPU device contract does not expose NVENC video capabilities; the GPU remains reserved for
  MediaSDK stitching and rendering. The script groups common dual-lens `_00_`/`_10_` raw tracks
  as one MediaSDK segment; ffmpeg is only used for concat-copying multiple stitched segments.
  ExifTool 13.59 expands every source's Insta360 trailer, the processor packages the complete
  JSON as deterministic gzip+base64, and ExifTool embeds that verifiable attachment into the
  final MP4's XMP description. GPS, accelerometer, gyroscope, and other source fields are
  retained when present; validation compares an MP4 readback with the attachment before
  publication. The processor image also wires MediaSDK's public `SetStabDataOutputPath` API to
  each segment and includes any native stabilization payload it emits in the same attachment.
  MediaSDK 3.1.1 emitted no separate payload for the live proof, so the complete attached raw
  motion trailer remains authoritative; the public Linux API does not expose Studio's private
  metadata writer.
- `map.ingestion.storage_locations` writes a non-destructive manifest of raw source objects,
  sorted-copy destinations, and planned processed-output locations.
- `map.ingestion.stac_dataset_metadata` owns dataset readiness, required identity, and base
  source metadata; `map.ingestion.stac_dataset_enrichment` owns optional geometry, spatial,
  I360, derivative-job, and vegetation-index fields; and `map.ingestion.stac_registrar` owns
  catalog writes, skip reporting, and local STAC or live pgSTAC registration.
- `map.ingestion.stac_query` owns the normalized STAC-style query contract and query payload;
  `map.ingestion.stac_collections` owns collection definitions and stable IDs;
  `map.ingestion.stac_items` owns dataset item/asset serialization; and `map.ingestion.stac`
  owns local FeatureCollection assembly and dataset-record matching.
- `map.ingestion.live_catalog_dataset_queries` owns validated dataset reads;
  `map.ingestion.live_catalog_dataset_writes` owns audited dataset, geometry, and review
  upserts; `map.ingestion.live_catalog_related_record_queries` owns live asset/product reads;
  and `map.ingestion.live_catalog_related_record_writes` owns their audited upserts.
  `map.ingestion.live_catalog_sql_params` owns pure JSON/GeoJSON and SQL-parameter
  serialization; `map.ingestion.live_catalog_record_queries` owns current-record reads;
  `map.ingestion.live_catalog_audit` owns shared audit writes; and
  `map.ingestion.live_catalog_spatial` owns boundary/sensor persistence and taxonomy repair.
- `map.ingestion.publish_service` applies registration-report publish decisions, either
  promoting selected datasets to `published` or recording catalog-only audit events while
  preserving current dataset state.
- `map.ingestion.sorted_media_registration` scans, classifies, de-duplicates, and
  batch-registers sorted S3 media sets; `map.ingestion.pipeline` remains the dataset lifecycle
  owner.
- `map.ingestion.dagster_defs.map_ingestion_production_pipeline_job` materializes the ordered
  report chain as numbered Dagster assets: unsorted intake, spatial classification, asset
  organization, derivative planning, storage locations, STAC registration, publish decision,
  and final summary.
- `map.ingestion.sorted_metadata_report_inventory` owns sorted S3 source normalization,
  scannable-object filtering, derivative exclusion, bounded extractor-media selection, and
  independently processable set discovery for full reports, selected-set extraction, and
  Dagster fan-out.
- `map.ingestion.metadata_report.build_sorted_media_metadata_report` owns the full-inventory
  sorted-report entrypoint; `sorted_metadata_report_fanout` owns per-set discovery, cache
  routing, construction, and merging; `sorted_metadata_report_builder` owns shared
  object-to-envelope assembly. `metadata_file_contracts` owns extensions, sidecar-loader
  typing, and file role/kind policy; `metadata_report_files` owns extractor-backed file records
  and sidecar relation payloads.
- `map.ingestion.metadata_set_validation` groups sorted files, classifies each set, and builds
  validation summary counts.
- `map.ingestion.metadata_set_validation_findings` compares sorted paths with classifier,
  split, and spatial evidence to produce the set's review findings.
- `map.ingestion.sorted_metadata_report_assembly` reuses current unsorted-intake set assembly
  for sorted reports and preserves embedded-GPS cache status before validation runs.
- `map.ingestion.sorted_metadata_report_adaptation` adds sorted-path metadata, sidecar links,
  sidecar content evidence, and coordinate summaries to those set records.
- `map/k8s/Dockerfile.dagster` packages the cluster runtime tools, product Python packages, and
  immutable fixtures used by extractor-capable Dagster jobs; run pods do not overlay source
  from ConfigMaps.
- `map/k8s/Dockerfile.i360-media-sdk` and `map/scripts/build_i360_media_sdk_image_in_k8s.sh`
  package the Linux Insta360 MediaSDK runtime, compile the packaged sample stitcher, and
  publish the immutable processor image used by generated I360 stitching Jobs.

## Inputs the extractor already uses

- S3 object metadata: key, size, last modified time, and ETag.
- Filename hints: date tokens, multispectral band tokens, and camera-style suffixes.
- Sorted or unsorted path structure when present.
- Optional sidecar text for GPS and timing hints.
- Optional local/mounted object files under `extractor_local_root` when extractor output
  recording is explicitly enabled.

## Outputs the extractor already emits

- File-level metadata records in the unsorted intake report.
- Per-set extraction requirement summaries.
- Optional per-file `extractor_outputs` records and per-report/set extractor-output summaries
  when `record_extractor_outputs` is enabled.
- GPS sidecar summaries for review planning.
- Sidecar and embedded-GPS block assignment evidence when those extractors and the boundary
  source are configured.
- Capture geometry derived from bounded GPS samples, including `capture_path`, `footprint`, and
  `spatial_record_candidates` payloads in the unsorted intake report.
- I360 embedded metadata catalog links for captures whose embedded GPS points were parsed.
- Standalone spatial-classification reports with refreshed sorting candidates, review queues,
  assignment confidence summaries, and `route_id` values for capture paths.
- Asset-organization reports with canonical `IHV/SORTED/BLOCKS/...` destination prefixes and
  per-report organization summaries for ready candidates.
- Derivative-generation reports with `derivative_jobs`, per-set derivative metadata,
  vegetation-index product links for multispectral source sets, product type counts, and
  required processor counts. I360 panorama derivatives also record expected `stabilized.mp4`
  and validation sidecar outputs plus the MediaSDK execution contract.
- Storage-location reports with raw source URIs, sorted-copy destination keys, and processed
  output prefixes for planned derivative jobs.
- STAC-registration reports with registered dataset IDs, skipped-set reasons, and catalog
  writes through the selected local or live store.
- Publish-service reports with selected dataset counts, published IDs, catalog-only IDs, and
  skipped dataset reasons.
- First-class `review_queue` records for unresolved timestamp, GPS, source-type, and block
  assignment decisions.
- Approval and rollback payloads composed by `map.ingestion.sorting_approval`, with report
  loading and manifest writes owned by `sorting_approval_workflow`;
  `sorting_approval_candidates` owns forward candidate and copy plans, while
  `sorting_rollback_operations` owns approved-candidate selection and guarded destination
  deletes. These manifests are inert and do not copy, tag, move, or delete S3 objects.
- Fresh sorted-media metadata reports that do not depend on standalone sorter output, including
  set-level validation findings for sorted groups whose path metadata or classification
  confidence still need review.
- Sorted I360, iPhone, phone, and glasses validation rows grouped into exactly one action
  record per canonical source, capture date, and field block. Grouped file rows retain the same
  virtual parent and original membership evidence; folder boundaries and timestamp gaps do not
  define these sets.

## What is still pending

- Running the full extractor stack over every full media file by default in normal scheduled
  runs. Use `map_sorted_extractor_job` for an explicitly selected set with
  `apply_extraction=true`; it remains opt-in, defaults to no selected set, and applies the
  configured per-file input limit before downloading from S3.
- Live execution of approved copy/tagging decisions after operator review.
- Automatic state advancement for planned derivative jobs with GDAL, ffmpeg, I360 stitching, or
  OpenDroneMap. I360 stitching has an explicit operator-controlled `--apply` runner that waits
  for each stage, but it is not yet a durable scheduler-owned workflow.

## Related implementation files

- [map/ingestion/unsorted_intake_options.py](ingestion/unsorted_intake_options.py)
- [map/ingestion/unsorted_intake.py](ingestion/unsorted_intake.py)
- [map/ingestion/unsorted_intake_set_records.py](ingestion/unsorted_intake_set_records.py)
- [map/ingestion/unsorted_intake_set_record_files.py](ingestion/unsorted_intake_set_record_files.py)
- [map/ingestion/unsorted_intake_set_record_analysis.py](ingestion/unsorted_intake_set_record_analysis.py)
- [map/ingestion/extractor_requirements.py](ingestion/extractor_requirements.py)
- [map/ingestion/extractor_recording_config.py](ingestion/extractor_recording_config.py)
- [map/ingestion/extractor_object_recording.py](ingestion/extractor_object_recording.py)
- [map/ingestion/extractor_recording.py](ingestion/extractor_recording.py)
- [map/ingestion/extractor_execution_contracts.py](ingestion/extractor_execution_contracts.py)
- [map/ingestion/extractor_execution.py](ingestion/extractor_execution.py)
- [map/ingestion/extractor_output_summary.py](ingestion/extractor_output_summary.py)
- [map/ingestion/unsorted_intake_metadata.py](ingestion/unsorted_intake_metadata.py)
- [map/ingestion/metadata_file_contracts.py](ingestion/metadata_file_contracts.py)
- [map/ingestion/metadata_report_files.py](ingestion/metadata_report_files.py)
- [map/ingestion/metadata_report.py](ingestion/metadata_report.py)
- [map/ingestion/sorted_metadata_report_builder.py](ingestion/sorted_metadata_report_builder.py)
- [map/ingestion/sorted_metadata_report_fanout.py](ingestion/sorted_metadata_report_fanout.py)
- [map/ingestion/sorted_metadata_report_payload.py](ingestion/sorted_metadata_report_payload.py)
- [map/ingestion/single_block_source_grouping_policy.py](ingestion/single_block_source_grouping_policy.py)
- [map/ingestion/single_block_source_grouping.py](ingestion/single_block_source_grouping.py)
- [map/ingestion/spatial_boundary_fit.py](ingestion/spatial_boundary_fit.py)
- [map/ingestion/spatial_boundary_geometry.py](ingestion/spatial_boundary_geometry.py)
- [map/ingestion/spatial_footprint_geometry.py](ingestion/spatial_footprint_geometry.py)
- [map/ingestion/spatial_footprint_assignment.py](ingestion/spatial_footprint_assignment.py)
- [map/ingestion/spatial_point_assignment.py](ingestion/spatial_point_assignment.py)
- [map/ingestion/spatial_set_relations.py](ingestion/spatial_set_relations.py)
- [map/ingestion/metadata_set_validation.py](ingestion/metadata_set_validation.py)
- [map/ingestion/metadata_set_validation_findings.py](ingestion/metadata_set_validation_findings.py)
- [map/ingestion/sorted_metadata_report_inventory.py](ingestion/sorted_metadata_report_inventory.py)
- [map/ingestion/sorted_metadata_report_assembly.py](ingestion/sorted_metadata_report_assembly.py)
- [map/ingestion/sorted_metadata_report_adaptation.py](ingestion/sorted_metadata_report_adaptation.py)
- [map/ingestion/asset_organizer.py](ingestion/asset_organizer.py)
- [map/ingestion/derivative_planning.py](ingestion/derivative_planning.py)
- [map/ingestion/derivative_generator.py](ingestion/derivative_generator.py)
- [map/ingestion/direct_odm_batch_job_support.py](ingestion/direct_odm_batch_job_support.py)
- [map/ingestion/direct_odm_batch_process_job.py](ingestion/direct_odm_batch_process_job.py)
- [map/ingestion/direct_odm_batch_transfer_jobs.py](ingestion/direct_odm_batch_transfer_jobs.py)
- [map/ingestion/i360_stitch_manifest.py](ingestion/i360_stitch_manifest.py)
- [map/ingestion/i360_stitch_job_support.py](ingestion/i360_stitch_job_support.py)
- [map/ingestion/i360_stitch_process_job.py](ingestion/i360_stitch_process_job.py)
- [map/ingestion/i360_stitch_transfer_jobs.py](ingestion/i360_stitch_transfer_jobs.py)
- [map/ingestion/i360_stitch_execution_plan.py](ingestion/i360_stitch_execution_plan.py)
- [map/ingestion/i360_stitch_runner.py](ingestion/i360_stitch_runner.py)
- [map/ingestion/i360_stitch_process_scripts.py](ingestion/i360_stitch_process_scripts.py)
- [map/ingestion/storage_locations.py](ingestion/storage_locations.py)
- [map/ingestion/stac_dataset_enrichment.py](ingestion/stac_dataset_enrichment.py)
- [map/ingestion/stac_dataset_metadata.py](ingestion/stac_dataset_metadata.py)
- [map/ingestion/sorted_media_registration.py](ingestion/sorted_media_registration.py)
- [map/ingestion/stac_query.py](ingestion/stac_query.py)
- [map/ingestion/stac_collections.py](ingestion/stac_collections.py)
- [map/ingestion/stac_items.py](ingestion/stac_items.py)
- [map/ingestion/stac.py](ingestion/stac.py)
- [map/ingestion/stac_registrar.py](ingestion/stac_registrar.py)
- [map/ingestion/live_catalog_sql_params.py](ingestion/live_catalog_sql_params.py)
- [map/ingestion/live_catalog_record_queries.py](ingestion/live_catalog_record_queries.py)
- [map/ingestion/live_catalog_audit.py](ingestion/live_catalog_audit.py)
- [map/ingestion/live_catalog_spatial.py](ingestion/live_catalog_spatial.py)
- [map/ingestion/live_catalog_related_record_queries.py](ingestion/live_catalog_related_record_queries.py)
- [map/ingestion/live_catalog_related_record_writes.py](ingestion/live_catalog_related_record_writes.py)
- [map/ingestion/publish_service.py](ingestion/publish_service.py)
- [map/ingestion/spatial_classifier.py](ingestion/spatial_classifier.py)
- [map/ingestion/spatial_capture_geometry.py](ingestion/spatial_capture_geometry.py)
- [map/ingestion/spatial_record_candidates.py](ingestion/spatial_record_candidates.py)
- [map/ingestion/sorting_approval_candidates.py](ingestion/sorting_approval_candidates.py)
- [map/ingestion/sorting_rollback_operations.py](ingestion/sorting_rollback_operations.py)
- [map/ingestion/sorting_approval.py](ingestion/sorting_approval.py)
- [map/ingestion/sorting_approval_workflow.py](ingestion/sorting_approval_workflow.py)
- [map/ingestion/dagster_asset_jobs.py](ingestion/dagster_asset_jobs.py)
- [map/ingestion/dagster_schedules.py](ingestion/dagster_schedules.py)
- [map/ingestion/dagster_defs.py](ingestion/dagster_defs.py)
- [map/ingestion/cli.py](ingestion/cli.py)
