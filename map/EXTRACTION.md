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
catalog, and pass parsed GPS points into block assignment through a typed PostGIS snapshot.
Current boundary reads accept `postgis://gis/map_catalog_boundaries`. KML/KMZ archive import
and export use their separate parser functions. The Dagster runtime image now packages
ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio for live cluster runs. Embedded-GPS extraction
invokes the packaged PATH-resolved `exiftool` command. There is no map-specific environment
override. Ready intake candidates can be rewritten into the canonical `IHV/SORTED/BLOCKS/...`
layout for approval planning, and ready organized reports can produce non-destructive
derivative-generation plans. Ready report sets can also be explicitly registered through the
local catalog or live PostGIS/pgSTAC store, then report-driven publish decisions can either
make registered datasets visible or keep them catalog-only with an audit event. Dagster now
exposes that report chain through `map_ingestion_production_pipeline_job`. The pipeline does
not execute the full media extractor stack across every raw media asset by default or upload
processed outputs by itself. `map_sorted_extractor_job` provides an explicit selected-set path
for full-media metadata extraction without a FUSE mount: it excludes nested `derivatives/`
outputs, gives each bounded worker one source object in temporary storage, removes it after
extraction, and records bounded tool output. This selected batch path carries an extractor-only
Kubernetes resource profile rather than inheriting the generic report-job cap: `throughput`
requests 16 CPU and 32 GiB for 16 workers, and the pod releases that allocation immediately
after the run completes. In Dagster, the production job exposes each report step as a numbered
stage asset so we can see the sequence before and after a run. `dagster_production_results`
shapes the already-materialized stage outputs used by the final asset without invoking report
builders.

The checked-in definitions assemble 10 explicit named jobs, 20 assets, 3 schedules, and 2
sensors. Module `dagster_asset_jobs` owns the ordered jobs. Module `dagster_schedules` owns
nightly and guarded direct-ODM policy. The sensors admit queued media reports and watch unified
uploads. Module `dagster_defs` composes those direct owners. A scheduled sorted-media report
records 0 extractor outputs. The scheduled path is requirement/report-first, not a full
external-tool execution over every object.

## What runs today

- `ingestion.media.media_report_content_options` owns read-only content settings shared by
  sorted cache, unsorted cache, and unsorted record option views. Each view retains its
  additional fields; cache signatures and extraction behavior remain with their existing
  owners.
- `ingestion.intake.unsorted_intake_options` owns the unsorted source defaults and immutable
  discovery, extraction, cache, and report settings without importing the S3 workflow.
- `ingestion.intake.unsorted_intake.build_unsorted_media_intake_report` scans
  `IHV_UPLOAD/_unsorted/`, groups candidate upload sets, and records per-file metadata.
- `ingestion.intake.unsorted_intake_metadata.file_record` captures object key, URI, size, ETag,
  last-modified time, filename-derived hints, media role, and extraction requirements.
- `ingestion.intake.unsorted_intake_set_record_files` owns per-set file construction plus
  deferred extractor and I360 enrichment, then selects sidecar-first or bounded embedded-GPS
  handling.
- `ingestion.intake.unsorted_embedded_gps_records` owns eligible file selection and canonical
  extracted, oversized, and sidecar-satisfied metadata.
  `ingestion.intake.unsorted_embedded_gps` owns typed extraction limits, cache coordination,
  and single/batch loader dispatch without forwarding that record policy.
- `ingestion.intake.unsorted_intake_set_record_analysis` owns derived capture, classification,
  altitude, spatial, split, and sorting evidence. `..._set_records` assembles those direct
  payloads into the stable report envelope.
- `ingestion.media.extractor.requirements.extraction_requirements` enumerates the planned
  toolchain for each file type:
  - `exiftool` for image and container metadata.
  - `ffmpeg` / `ffprobe` for video streams and timing.
  - `gdalinfo` for raster spatial metadata.
  - `rasterio` for Python-side raster inspection.
  - `sidecar_parser` for GPS-bearing text sidecars.
- `ingestion.media.extractor.recording_config` owns immutable recording options, shared runner,
  Rasterio-reader and S3-materializer types, and normalized config construction.
- `ingestion.media.extractor.object_recording` owns complete per-object input admission,
  commands, Rasterio reads, bounded output decoding, and normalized outcomes. Private execution
  binds the selected local input and actual settings. S3 acquisition retains its concrete
  adapter.
- `ingestion.media.extractor.recording` owns concurrent attachment of extractor records to
  report file collections.
- `ingestion.media.extractor.output_summary` owns pure per-report status and tool aggregation
  without importing local execution policy.
- `ingestion.media.gps_evidence.sidecar.sidecar_gps_metadata` loads bounded sidecar text and
  summarizes GPS points plus DJI altitude samples when parsing is enabled.
- Sidecar parsers drop `(0, 0)` missing-GPS markers before point counts, samples, and spatial
  assignment. They keep valid points before or after a dropout. A set with no usable sidecar,
  embedded, or inferred points enters `missing_gps` review and has no block candidate. A dated
  `NO_GPS` source move still needs the normal review and approval.
- `ingestion.gps.altitude_samples` owns finite-value coercion, source tags, and
  altitude-reference classification. `ingestion.gps.altitude_summaries` owns report-facing and
  weighted set-level aggregation. Sidecar, ExifTool, embedded-GPS, and spatial consumers import
  their direct owner.
- `ingestion.media.gps_evidence.embedded` can localize bounded media samples and parse ExifTool
  latitude/longitude and altitude output when embedded GPS sampling is explicitly enabled.
- `ingestion.media.i360_embedded_metadata` links I360 sets with parsed embedded GPS points to
  the GPS telemetry rows in `metadata/I360_EMBEDDED.csv`.
- `ingestion.intake.glasses_i360_matching` can locate GPS-less glasses media from timestamped
  I360 samples collected in the report or supplied by `i360_reference_report_path`. A track
  must span the capture instant, and its nearest sample must be within 60 seconds. Native GPS
  stays authoritative. Same-track distance ties choose the earlier sample; conflicting equally
  close positions across tracks or at one timestamp remain unresolved. Each match keeps the
  source key, ETag, sample time, distance in seconds and method in file provenance. When every
  native point of a file is more than 150 m from its time-matched I360 sample, the file keeps
  its native GPS and records the sample in `i360_gps_conflict`. Its set then needs review.
- Intake analysis excludes nested folders that explicitly name another capture date from all
  three GPS summaries. Direct files and unmarked child folders remain; the complete file
  inventory stays intact. This scope does not validate every file's capture timestamp.
- Inferred coordinates contribute to spatial assignment and capture geometry. Reports keep
  `inferred_gps_summary` and the `i360_timestamp_match` geometry source label. Matches supply
  coordinates without altitude. Non-I360 set altitude prefers sidecar evidence, then embedded
  evidence; I360 sets omit this set-level altitude selection.
- `ingestion.spatial.spatial_assignment` consumes sidecar, embedded, or inferred GPS points and
  typed block polygons. It binds shared point/footprint evidence to private containment and
  point-vote decisions, with review fallthrough in the complete assignment owner.
  `ingestion.spatial.spatial_assignment_contract` owns the immutable decision and
  optional-field report serialization. `ingestion.spatial.spatial_assignment_payload` owns
  review, block, and route-boundary decision builders without re-exporting the contract.
- `ingestion.spatial.spatial_footprint_points` separates implausible GPS jumps and short
  launch/landing endpoints before hull construction.
  `ingestion.spatial.spatial_footprint_geometry` owns segmented convex rings and their GeoJSON
  serialization, while `ingestion.spatial.spatial_boundary_geometry` owns polygon coverage and
  field adjacency. `ingestion.spatial.spatial_boundary_fit` composes that evidence into the
  stable fit report, and `ingestion.spatial.spatial_capture_geometry` retains the raw capture
  path and derived footprint. `ingestion.spatial.spatial_record_candidates` separately projects
  that evidence into local dataset-facing records.
- `ingestion.intake.split_candidates` derives ordered route sections and independently checks
  each section footprint. `ingestion.sorted_split_media_assignment` inventories media and
  sidecars, groups capture points, resolves direct and paired section evidence, and reports
  unassigned, ambiguous, or empty destinations. `ingestion.sorting.sorted_split_candidate_plan`
  applies route and combination safety gates, duplicates complete sidecars, and emits plaintext
  split-lineage marker plans.
- `ingestion.intake.spatial_classifier` can re-run block and route assignment against an
  existing unsorted intake report when `capture_geometry` already exists.
- `ingestion.intake.asset_organizer` rewrites ready sorting candidates from an intake report
  into `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/` destinations for approval planning.
- `ingestion.workflows.derivative_planning` builds planned COG, NDVI COG, thumbnail,
  frame-sample, proxy-video, panorama, and OpenDroneMap product jobs for ready organized sets.
  It owns complete file and in-memory reports with private source facts and product rules.
- `ingestion.kubernetes.kubernetes_job_identity` owns bounded names, slugs, and stage labels.
  `ingestion.kubernetes.kubernetes_job_manifest` owns the shared `batch/v1` Job envelope,
  resource requirements, and volume mounts, and
  `ingestion.kubernetes.kubernetes_rclone_container` owns the transfer image, secret, S3
  bootstrap, generated configuration volume, and common 12-hour one-container transfer Job
  assembly. Direct-ODM and I360 transfer renderers share that assembly while retaining
  pipeline-specific names, labels, containers, resource-profile choices, PVC contracts,
  validation, and scheduling. The multi-container full-resolution COG Job continues to use the
  generic manifest owner directly.
- `ingestion.odm.direct_odm_batch_job_support` owns the direct-ODM namespace, shared scratch
  PVC, and bounded names. `ingestion.odm.direct_odm_batch_process_job` owns the high-resource
  ODM processor, while `ingestion.odm.direct_odm_batch_transfer_jobs` owns low-resource source
  download and workspace publication. Lifecycle and retry owners consume those stages directly.
- `ingestion.media.i360_stitch_transfer_jobs` owns raw-source download and verified
  stitched-output publication, while `ingestion.media.i360_stitch_process_job` owns the
  GPU-scheduled Media SDK stage. `ingestion.media.i360_stitch_job_support` owns only their
  shared derivative validation, batch workspace identity, PVC contract, and bounded names.
  `ingestion.media.i360_stitch_runner` owns complete manifest construction and serial execution
  with private selection, summaries, and validated Job records. It admits every dataset before
  submission, then creates and waits for source download, stitching, and publication in order.
- `ingestion.media.i360_stitch_process_scripts` owns the processor script contract for the
  `ihv-i360-media-sdk-stitch` adapter. `ingestion.media.i360_media_sdk_adapter` owns complete
  admission, environment defaults, probing, private sizing and model policy, command
  construction, and execution. One stitch vocabulary drives parser choices and SDK names.
  `ingestion.media.i360_metadata_attachment_contracts` owns typed inputs, schema markers,
  source validation, and telemetry summaries. Direct encoder and decoder modules own
  deterministic payload construction and complete integrity/readback validation, respectively.
  `ingestion.media.i360_metadata_attachment` retains build and verify command orchestration
  while consuming the repository file-digest and JSON document owners. The generated script
  imports the decoder directly, and the processor image packages every direct dependency,
  including `common.io.file_hashes` and `common.io.json_helpers`. The script emits only options
  consumed by this active contract. Together they wrap Insta360's Desktop MediaSDK C++ APIs for
  `.insv` to 2:1 MP4 export, flow-state stabilization, AI stitching, H.265 encoding, and
  source-bitrate preservation. Processor Jobs select MediaSDK's software codec path because
  Nautilus' isolated GPU device contract does not expose NVENC video capabilities. The GPU
  remains reserved for MediaSDK stitching and rendering. The script groups common dual-lens
  `_00_`/`_10_` raw tracks as one MediaSDK segment. Ffmpeg is only used for concat-copying
  multiple stitched segments. ExifTool 13.59 expands every source's Insta360 trailer, the
  processor packages the complete JSON as deterministic gzip+base64, and ExifTool embeds that
  verifiable attachment into the final MP4's XMP description. GPS, accelerometer, gyroscope,
  and other source fields are retained when present. Validation compares an MP4 readback with
  the attachment before publication. The processor image also wires MediaSDK's public
  `SetStabDataOutputPath` API to each segment and includes any native stabilization payload it
  emits in the same attachment. MediaSDK 3.1.1 emitted no separate payload for the live proof,
  so the complete attached raw motion trailer remains authoritative. The public Linux API does
  not expose Studio's private metadata writer.
- `ingestion.storage.storage_locations` writes a non-destructive manifest of raw source
  objects, sorted-copy destinations, and planned processed-output locations.
- `ingestion.workflows.stac_registrar` owns complete report registration with private
  readiness, required identity, optional geometry and telemetry evidence, and derivative
  grouping. Catalog writers remain persistence adapters for local STAC and live pgSTAC
  registration.
- `ingestion.catalog.stac_query` owns the normalized STAC-style query contract and query
  payload. `ingestion.catalog.stac_collections` owns collection definitions and stable IDs.
  `ingestion.catalog.stac_items` owns dataset item/asset serialization, and
  `ingestion.catalog.stac` owns local FeatureCollection assembly and dataset-record matching.
- `ingestion.catalog.live_catalog_dataset_queries` owns validated dataset reads.
  `ingestion.catalog.live_catalog_dataset_writes` owns audited dataset, geometry, and review
  upserts. `ingestion.catalog.live_catalog_related_record_queries` owns live asset/product
  reads. And `ingestion.catalog.live_catalog_related_record_writes` owns their audited upserts.
  `ingestion.catalog.live_catalog_sql_params` owns pure JSON/GeoJSON and SQL-parameter
  serialization. `ingestion.catalog.live_catalog_record_queries` reads the record that an
  audited write replaces. `ingestion.catalog.live_catalog_audit` owns shared audit writes.
  `ingestion.catalog.live_catalog_spatial` owns boundary/sensor persistence and taxonomy
  repair.
- `ingestion.workflows.publish_service` applies registration-report publish decisions, either
  promoting selected datasets to `published` or recording catalog-only audit events while
  preserving current dataset state.
- `ingestion.sorting.sorted_media_registration` scans, classifies, de-duplicates, and
  batch-registers sorted S3 media sets. `ingestion.workflows.pipeline` remains the dataset
  lifecycle owner.
- `ingestion.dagster.dagster_asset_jobs` constructs the named
  `map_ingestion_production_pipeline_job`. Use
  `load_definitions().get_repository_def().get_job("map_ingestion_production_pipeline_job")`
  from `ingestion.dagster.dagster_defs` to retrieve it. It materializes the ordered report
  chain as numbered Dagster assets: unsorted intake, spatial classification, asset
  organization, derivative planning, storage locations, STAC registration, publish decision,
  and final summary.
- `ingestion.sorting.metadata_report.inventory` owns sorted S3 source normalization,
  scannable-object filtering, derivative exclusion, bounded extractor-media selection, and
  independently processable set discovery for full reports, selected-set extraction, and
  Dagster fan-out.
- `ingestion.sorting.metadata_report.report.build_sorted_media_metadata_report` owns the
  full-inventory sorted-report entrypoint. `sorted_metadata_report_fanout` owns per-set
  discovery, cache routing, construction, and merging. `sorted_metadata_report_assembly` owns
  shared object-to-envelope assembly. `metadata_file_contracts` owns extensions, sidecar-loader
  typing, and file role/kind policy. `metadata_report_files` owns extractor-backed file records
  and sidecar relation payloads.
- `ingestion.sorting.metadata_report.set_cache.SortedSetReportCache` binds source, inventory,
  options, and boundary revision across per-set lookup and publication. Each operation reads
  the current referenced inputs; shared optional local/S3 JSON transport keeps its best-effort
  contract.
- `ingestion.sorting.set_validation.records` groups sorted files, classifies each set, and
  builds validation summary counts.
- `ingestion.sorting.set_validation.findings` compares sorted paths with classifier, split, and
  spatial evidence to produce the set's review findings.
- `ingestion.sorting.metadata_report.assembly` reuses current unsorted-intake set assembly for
  sorted reports and preserves embedded-GPS cache status before validation runs. It also adds
  sorted-path metadata, sidecar links, sidecar content evidence, and coordinate summaries to
  those set records.
- `ingestion/dagster/k8s/Dockerfile.dagster` packages the cluster runtime tools, product Python
  packages, and immutable fixtures used by extractor-capable Dagster jobs. Run pods do not
  overlay source from ConfigMaps.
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
- Approval and rollback payloads composed by `ingestion.sorting.approval.manifests`, with
  report loading and manifest writes owned by `sorting_approval_workflow`.
  `sorting_approval_candidates` owns forward candidate and copy plans, while
  `sorting_rollback_operations` owns approved-candidate selection and guarded destination
  deletes. These manifests are inert and do not copy, tag, move, or delete S3 objects.
- Fresh sorted-media metadata reports that do not depend on standalone sorter output, including
  set-level validation findings for sorted groups whose path metadata or classification
  confidence still need review.
- Sorted I360, iPhone, phone, and glasses validation rows grouped into exactly one action
  record per canonical source, capture date, and field block. Grouped file rows retain the same
  virtual parent and original membership evidence. Folder boundaries and timestamp gaps do not
  define these sets.

## What is still pending

- Running the full extractor stack over every full media file by default in normal scheduled
  runs. Use `map_sorted_extractor_job` for an explicitly selected set with
  `apply_extraction=true`. It remains opt-in, defaults to no selected set, and applies the
  configured per-file input limit before downloading from S3.
- Live execution of approved copy/tagging decisions after operator review.
- Automatic state advancement for planned derivative jobs with GDAL, ffmpeg, I360 stitching, or
  OpenDroneMap. I360 stitching has an explicit operator-controlled `--apply` runner that waits
  for each stage, but it is not yet a durable scheduler-owned workflow.

## Related implementation files

- [ingestion/intake/unsorted_intake_options.py](../ingestion/intake/unsorted_intake_options.py)
- [ingestion/intake/unsorted_intake.py](../ingestion/intake/unsorted_intake.py)
- [ingestion/intake/unsorted_intake_set_records.py](../ingestion/intake/unsorted_intake_set_records.py)
- [ingestion/intake/unsorted_intake_set_record_files.py](../ingestion/intake/unsorted_intake_set_record_files.py)
- [ingestion/intake/unsorted_intake_set_record_analysis.py](../ingestion/intake/unsorted_intake_set_record_analysis.py)
- [ingestion/media/extractor/requirements.py](../ingestion/media/extractor/requirements.py)
- [ingestion/media/extractor/recording_config.py](../ingestion/media/extractor/recording_config.py)
- [ingestion/media/extractor/object_recording.py](../ingestion/media/extractor/object_recording.py)
- [ingestion/media/extractor/recording.py](../ingestion/media/extractor/recording.py)
- [ingestion/media/extractor/output_summary.py](../ingestion/media/extractor/output_summary.py)
- [ingestion/intake/unsorted_intake_metadata.py](../ingestion/intake/unsorted_intake_metadata.py)
- [ingestion/contracts/metadata_file_contracts.py](../ingestion/contracts/metadata_file_contracts.py)
- [ingestion/media/metadata_report_files.py](../ingestion/media/metadata_report_files.py)
- [ingestion/sorting/metadata_report/report.py](../ingestion/sorting/metadata_report/report.py)
- [ingestion/sorting/metadata_report/fanout.py](../ingestion/sorting/metadata_report/fanout.py)
- [ingestion/sorting/metadata_report/merge.py](../ingestion/sorting/metadata_report/merge.py)
- [ingestion/intake/single_block_source_grouping_policy.py](../ingestion/intake/single_block_source_grouping_policy.py)
- [ingestion/intake/single_block_source_grouping.py](../ingestion/intake/single_block_source_grouping.py)
- [ingestion/spatial/spatial_boundary_fit.py](../ingestion/spatial/spatial_boundary_fit.py)
- [ingestion/spatial/spatial_boundary_geometry.py](../ingestion/spatial/spatial_boundary_geometry.py)
- [ingestion/spatial/spatial_footprint_geometry.py](../ingestion/spatial/spatial_footprint_geometry.py)
- [ingestion/spatial/spatial_set_relations.py](../ingestion/spatial/spatial_set_relations.py)
- [ingestion/sorting/set_validation/records.py](../ingestion/sorting/set_validation/records.py)
- [ingestion/sorting/set_validation/findings.py](../ingestion/sorting/set_validation/findings.py)
- [ingestion/sorting/metadata_report/inventory.py](../ingestion/sorting/metadata_report/inventory.py)
- [ingestion/sorting/metadata_report/assembly.py](../ingestion/sorting/metadata_report/assembly.py)
- [ingestion/intake/asset_organizer.py](../ingestion/intake/asset_organizer.py)
- [ingestion/workflows/derivative_planning.py](../ingestion/workflows/derivative_planning.py)
- [ingestion/odm/direct_odm_batch_job_support.py](../ingestion/odm/direct_odm_batch_job_support.py)
- [ingestion/odm/direct_odm_batch_process_job.py](../ingestion/odm/direct_odm_batch_process_job.py)
- [ingestion/odm/direct_odm_batch_transfer_jobs.py](../ingestion/odm/direct_odm_batch_transfer_jobs.py)
- [ingestion/media/i360_stitch_job_support.py](../ingestion/media/i360_stitch_job_support.py)
- [ingestion/media/i360_stitch_process_job.py](../ingestion/media/i360_stitch_process_job.py)
- [ingestion/media/i360_stitch_transfer_jobs.py](../ingestion/media/i360_stitch_transfer_jobs.py)
- [ingestion/media/i360_stitch_runner.py](../ingestion/media/i360_stitch_runner.py)
- [ingestion/media/i360_stitch_process_scripts.py](../ingestion/media/i360_stitch_process_scripts.py)
- [ingestion/storage/storage_locations.py](../ingestion/storage/storage_locations.py)
- [ingestion/sorting/sorted_media_registration.py](../ingestion/sorting/sorted_media_registration.py)
- [ingestion/catalog/stac_query.py](../ingestion/catalog/stac_query.py)
- [ingestion/catalog/stac_collections.py](../ingestion/catalog/stac_collections.py)
- [ingestion/catalog/stac_items.py](../ingestion/catalog/stac_items.py)
- [ingestion/catalog/stac.py](../ingestion/catalog/stac.py)
- [ingestion/workflows/stac_registrar.py](../ingestion/workflows/stac_registrar.py)
- [ingestion/catalog/live_catalog_sql_params.py](../ingestion/catalog/live_catalog_sql_params.py)
- [ingestion/catalog/live_catalog_record_queries.py](../ingestion/catalog/live_catalog_record_queries.py)
- [ingestion/catalog/live_catalog_audit.py](../ingestion/catalog/live_catalog_audit.py)
- [ingestion/catalog/live_catalog_spatial.py](../ingestion/catalog/live_catalog_spatial.py)
- [ingestion/catalog/live_catalog_related_record_queries.py](../ingestion/catalog/live_catalog_related_record_queries.py)
- [ingestion/catalog/live_catalog_related_record_writes.py](../ingestion/catalog/live_catalog_related_record_writes.py)
- [ingestion/workflows/publish_service.py](../ingestion/workflows/publish_service.py)
- [ingestion/intake/spatial_classifier.py](../ingestion/intake/spatial_classifier.py)
- [ingestion/spatial/spatial_capture_geometry.py](../ingestion/spatial/spatial_capture_geometry.py)
- [ingestion/spatial/spatial_record_candidates.py](../ingestion/spatial/spatial_record_candidates.py)
- [ingestion/sorting/approval/candidates.py](../ingestion/sorting/approval/candidates.py)
- [ingestion/sorting/approval/rollback_operations.py](../ingestion/sorting/approval/rollback_operations.py)
- [ingestion/sorting/approval/manifests.py](../ingestion/sorting/approval/manifests.py)
- [ingestion/sorting/approval/workflow.py](../ingestion/sorting/approval/workflow.py)
- [ingestion/dagster/dagster_asset_jobs.py](../ingestion/dagster/dagster_asset_jobs.py)
- [ingestion/dagster/dagster_schedules.py](../ingestion/dagster/dagster_schedules.py)
- [ingestion/dagster/dagster_defs.py](../ingestion/dagster/dagster_defs.py)
- [ingestion/commands/cli.py](../ingestion/commands/cli.py)
