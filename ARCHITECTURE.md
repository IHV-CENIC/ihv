# IHV architecture

## Ownership

Project folders own their runtime code, manifests, and maintained guides. `dev/` owns shared
development tools. `k8s/` owns shared Kubernetes tools and build contracts. `tmp/tasks/`
retains task records and cited evidence. See [the repository guide](README.md) for project
entry points. The Map application has [its own architecture guide](map/ARCHITECTURE.md).

## Streaming sensor export files

`sensors/influxdb/sensor_export_files.py` owns staged CSV, JSON, and bounded Excel streams. A
private writer binds format handles, workbook rollover, and the completed-row count. The
publisher in `sensor_export.py` retains query retries, reservation, temporary staging,
progress, and atomic directory publication. Frame exports keep their existing exclusive writes.

## Review-action artifacts

`ingestion/review_actions.py` owns complete review-action artifacts. Private normalized review
decisions bind candidate amendment and metadata. Report loading, stable amended names, and
ordered persistence share this owner. Decision parsers, pure amendment, alignment artifacts,
guarded copy requests, and guarded rollback requests remain separate.

## Block-GDD dashboard content

`sensors/dashboard/thingsboard/block_gdd_dashboard_widgets.py` owns complete charts, guide, and
layout cells. Its private chart builder binds one template across overview, block, and
reference curves. Source resolution, reusable cumulative series, cloning, season policy, and
export replacement remain separate adapters. Chart stages have no public interface.

## Per-object extractor recording

`ingestion/extractor_object_recording.py` owns complete input admission, supported commands,
Rasterio inspection, bounded output decoding, and normalized per-object outcomes. Private local
execution binds the selected path and real settings. Recording config owns shared callback
types. The single-implementation protocol and partial local executor are removed. S3
acquisition, concurrent attachment, and pure report summaries retain their adapters.

## Sorted mismatch planning

`ingestion/sorted_mismatch_plan_builder.py` owns complete move, split-object, and combination
marker planning. Private split sessions bind validated source evidence to child routing,
lineage markers, source retention, and summary counts. Shared object identity, generated-text
collision checks, duplicate-retirement verification, and authenticated execution retain their
owners. Complete plans preserve source listing and final operation order.

## Review-table artifacts

`ingestion/review_table.py` owns complete Markdown, CSV, editable decision CSV, and JSON
publication. Private saved decisions bind exact-key ignore filtering and sheet regeneration.
Markdown rendering stays private to the writer. Row construction, summaries, shared count
formatting, and cell escaping retain their direct owners. Existing decisions, stale ignore
rows, write order, and compact Dagster previews keep their contracts.

## ThingsBoard block synchronization

`sensors/thingsboard/sync_thingsboard_device_blocks.py` owns complete identity projection,
exact target admission, GIS mapping, and private planned previews. Each plan binds updates and
unmatched names to stable rendering. The execution adapter owns typed updates, ordered
attribute cleanup and writes, and conditional entity metadata updates. Retain stale cleanup
until a live fleet sweep proves the predecessor keys absent.

## I360 timing calibration

`GIS/field_capture/i360_calibration.py` owns complete timing calibration with private
classified evidence and bound report construction. Manual timings, acreage exclusions, block
overrides, summaries, and planner output share this owner. Report and ffprobe duration readers
retain their direct source adapters.

## Hybrid search ranking

`HybridSearch` in `mcp/src/ihv/retrieval_search.py` owns complete cached search with private
score normalization, fusion, parent deduplication, and reranking. Reranking uses the bound
settings and embedder. Candidate acquisition, BM25 refresh, payload normalization, filtering,
and parent-aware fetch retain their direct owners. The single-caller ranking stage and its
repeated request contract are removed.

## InfluxDB variable inventories

`sensors/influxdb/influxdb_variables.py` owns complete measurement/tag inventories and command
admission. A private tag-schema window binds authenticated context, bucket, and range. The
requested tag selects key or value queries. System tags are excluded before value queries. Flux
transport, annotated CSV parsing, authentication, Markdown rendering, and shared inventory
command output retain their owners.

## KMZ normalization and placemark roles

`GIS/kmz/normalize_ihv_kmz.py` owns complete normalization with private container, name, style,
description, and device-presence mutations. `kmz_placemark_roles.py` binds independent device
and style eligibility before mutation. Sensor/block and sensor-label exports share that
classification, including devices with protected block-label styles. Shared text sanitation,
description fields, geometry, command handling, and atomic archive I/O retain their owners.

## Device/block mapping

`GIS/scripts/generate_device_block_map.py` owns complete live-device projection, GIS row
resolution, preferred-record selection, and map indexes. Attribute names take precedence over
device-info names. It retains source request order, identity exclusions, sorted duplicate
precedence, and shared resolved fields. Authenticated queries, coordinate parsing, identity and
text policy, and sensor-sheet command handling retain their direct owners.

## Embedded metadata catalogs

`ingestion/sorter/build_i360_embedded_table.py` owns complete i360 field catalogs from sampled
ExifTool dumps. Private field records bind occurrence counts, first nonempty samples, and group
evidence through row projection. Category, format, scope, and descriptions stay private.
Description lookup is reused across rows. The command preserves its pipe-delimited schema and
the checked-in catalog bytes.

## Successful sorter set reports

`ingestion/sorter/set_reports.py` owns complete successful-set records with private block-mix
decisions, destinations, and file/point chunks. It preserves assignment order, unknown-block
review, percentages, waypoint policy, and positions. Shared defaults and failure records,
nearest-block display, range compression, GPS seam analysis, and reuse retain their owners.

## Registry-v2 probe evidence

`k8s/dev/gitlab_registry_v2_probe.py` owns complete authenticated acquisition and private probe
evidence with bound rendering. It prints challenge, manifest, and bounded blob traces after
acquisition completes. Native image publishing shares its real token and manifest readers.
Secret loading, challenge parsing, and header redaction keep their existing owners.

## KMZ block-label updates

`GIS/kmz/add_block_labels_to_kmz.py` owns complete block-label updates with private placement,
label records, styles, and rendering. Point and line records select their own style. Manual
anchors, label ordering, stacked offsets, and guide-line geometry keep their existing policy.
Shared polygon math, interior search, coordinate parsing, CLI handling, and atomic archive I/O
retain their direct owners.

## ThingsBoard variable inventories

`sensors/thingsboard/thingsboard_variables.py` owns complete inventory collection with private
dashboard redaction and fleet aggregation. Alias names are resolved before global values are
normalized. Shared recursive configuration traversal, data-key bucket policy, Markdown output,
authentication, and HTTP readers retain their direct owners. Tests use complete collection with
isolated source adapters.

## Fleet-backfill execution

`sensors/influxdb/fleet_backfill_execution.py` owns complete source planning, guarded writes,
verification, and credential-free reports. Matched-source iteration shares the existing open
connection context. It retains target order, full-history windows, and replay policy, then
closes ThingsBoard before writing to Influx. Source queries, typed packet projection, point
correlation, reconciliation reads, and transport retain their real adapters.

## Cluster-audit reports

`k8s/dev/audit_cluster.py` owns complete command admission, resource queries, private time and
status projection, and report tables. Its frozen row record retains display values and stale
classification. The command uses shared timestamp parsing and subprocess adapters. Tests cross
the complete command with isolated kubectl responses.

## Capture gallery publication

`ingestion/capture_gallery.py` owns report admission, private GPS/date projection, deferred
inventories, and complete publication. It renders content-addressed images before reconciling
the manifest under the existing database lock. Replacement watermarks stay inside that
transaction. Plot rendering, boundary lookup, and storage retain their real adapters.

## Field-capture schedule inputs

`GIS/field_capture/analyze_drone_schedule_inputs.py` owns complete schedule inputs with private
drone calibration, block ranking, effort estimates, tier totals, and cadence scenarios.
Single-use record calculations share their caller context. Sensor CSV, live PostGIS, and i360
calibration evidence retain their source adapters. The command writes the same JSON cache.

## PurpleAir comparison reports

`sensors/purpleair/atmos41_comparison.py` owns complete reports with private exact alignment,
local-hour selection, statistics, and siting assessments. Corrected summaries supply both the
reported results and assessments. The shared series decoder retains its format and numeric
contracts for command and report callers. Clock and error evaluation keep their order.

## Sorted metadata reports

`ingestion/sorted_metadata_report_merge.py` owns complete cross-set reconciliation, final
envelopes, and private file/set summaries. Both full and per-set workflows use that operation.
Separate lazy views retain one-shot partials through file admission and set validation.
Grouping, lineage, spatial relations, quality refresh, and sibling suppression keep their
order.

## MediaSDK adapter

`ingestion/i360_media_sdk_adapter.py` owns complete CLI admission, source probing, private
sizing and model policy, SDK command construction, and execution. One stitch vocabulary drives
parser choices and SDK names. Parsed values remove repeated command-stage checks. The image and
native build context package this complete owner directly.

## Local video-frame extraction

`splat/scripts/extract_video_frames.py` owns selection validation, source probing, ffmpeg
commands, progress, and batch exit status. Probe parsing and selection policy stay private.
Multi-source extraction reuses validated settings and adds the source stem to the prefix. The
shared COLMAP context stager carries this complete owner and its CLI and subprocess
dependencies.

## Weather Station widgets

`sensors/dashboard/thingsboard/weather_station_dashboard_widgets.py` owns complete widget
construction with private template validation and payload mutation. Rainfall legend, axes, and
rolling totals share one ordered operation. The immutable series catalog remains separate.
Export preparation and saved-layout preservation stay with the dashboard generator.

## Cumulative-GDD chart series

`CumulativeGddSeries` in `sensors/dashboard/thingsboard/gdd_dashboard_series.py` binds device
identity and curve metadata to complete datasource construction. It clones datasource and
data-key templates, normalizes nested line styling, and preserves chart defaults. Block
overview and detail renderers use that record while retaining their distinct layouts.

## Device-health dashboards

`sensors/thingsboard/thingsboard_device_health_generation.py` owns complete fleet-health
exports. Metric preferences, device selection, colors, widget identities, and layout stay
private. Rendering uses the shared chart-template parts directly. Template traversal and export
replacement retain their common ThingsBoard contracts.

## Spatial assignment evidence

`ingestion/spatial_assignment_payload.py` binds point counts, source, outliers, and footprint
fit in `SpatialAssignmentEvidence`. `ingestion/spatial_assignment.py` binds that evidence to
private point and footprint policy. The complete operation owns selection and review
fallthrough. Policies select identities and reasons through the evidence record's block, route,
and review methods. The existing assignment contract retains stable report serialization.

## Derivative planning

`ingestion/derivative_planning.py` owns complete derivative reports from files or in-memory
reports. Product selection, source facts, and I360 processing contracts stay private to that
owner. CLI and Dagster callers use it directly. Planning preserves product order and copies
source reports before adding derivative evidence.

## Report catalog registration

`ingestion/stac_registrar.py` owns complete registration of prepared reports. Required dataset
identity, optional geometry and telemetry evidence, and derivative grouping stay private to
that owner. The catalog writer remains the persistence adapter. File and in-memory callers
receive the same registration summaries and skipped-set reasons.

## I360 stitch operations

`ingestion/i360_stitch_runner.py` owns manifest construction, file output, and serial
execution. Selection, summaries, and validated Job records stay private. Process and transfer
builders retain concrete Job rendering. Execution validates every dataset before the first
submission, then creates and waits for source download, Media SDK stitching, and publication in
order.

## Unsorted intake reports

`ingestion/unsorted_intake.py` owns full, per-set, and merged reports through private payload
construction. Source grouping, spatial relations, quality flags, summaries, and review queues
share that owner. Merge selects the last record for each path before glasses matching, which
preserves paths. Final projection normalizes and sorts those paths once.

## Local alignment artifacts

`ingestion/review_action_alignment.py` owns approved-move selection, JSON plans, private Bash
rendering, script writes, and executable permissions. It writes the plan before the script and
uses one sequence for the paired paths. Generated scripts keep dry-run defaults, literal paths,
duplicate removal, and conflict reporting.

## Media set inspection

Sorted and unsorted metadata reports configure shared set inspection through
`ingestion/media_set_record_options.py`. Both report settings satisfy one read-only contract.
Callers pass the sorting destination prefix explicitly. Sorted assembly adds path validation
and cache evidence after inspection without constructing an unsorted report configuration.

## Sidecar GPS reports

`ingestion/unsorted_intake_sidecar_gps.py` owns coordinate and altitude decoding for intake
sidecars. One format policy pairs their parsers. Coverage estimates retain coordinate-only
parsing. Text loading, guards, point sampling, and altitude provenance keep their behavior.

## Sorter source discovery

`ingestion/sorter/scan_discovery_policy.py` owns lazy source filtering, media grouping, set
construction, and shared limits. Local and S3 traversal supply source inventories.
`scan_discovery_media.py` owns supported suffixes and media collection. I360 capture keys and
proxy naming stay with `scan_discovery_i360.py` for discovery and reuse.

## Sorter run output

`ingestion/sorter/run_outputs.py` binds report paths, run state, and progress for one sorter
run. Startup, discovery, per-set updates, and final output share that owner. Final output
writes summary text and JSON before the completed heartbeat. The CLI retains error handling and
temporary-source cleanup.

## Sorter GPS assignment

`ingestion/sorter/gps_assignment_sets.py` owns set-level sidecar loading, alignment, metadata
sampling, projection, and progress. Per-file GPS assignment stays in `gps_assignment.py`.
Sampled metadata replaces sidecar values only when it adds a block or GPS evidence.

## Sorter set reuse

`ingestion/sorter/set_reuse.py` owns previous-report indexes, inventory path lookup,
fingerprints, comparison, and refresh policy. Set execution uses that owner directly. Reuse
retains support for prior reports, sidecars, I360 proxies, and independent copies of reused
records.

## Sorter set dates

`ingestion/sorter/set_date_resolution.py` owns candidate collection, metadata sampling, date
selection, and provenance. `set_date_cache.py` owns inventory filtering, cache keys, and entry
updates. Parsing and ExifTool reads stay in `set_date_candidates.py`.

## Sensor CSV analysis

`sensors/influxdb/sensor_csv_analysis.py` owns source selection, aggregation, comparisons, and
plots. Saved notebooks retain that calculation interface. `sensor_csv_decoding.py` owns row
decoding, exact-key checks, and quality flags. The persistent cache calls the decoder directly.
Notebook receipts hash both owners. The sensor image includes both modules.

## Review image publication

The root `.gitlab-ci.yml` starts publication jobs after default-branch pushes. One GitLab
resource group serializes image builds across pushes. `k8s/native-image-catalog.tsv` owns
runtime and CVAT identities shared by shell builders and review CI.
`dev/image_push_pipeline.py` owns the other image entries, input hashes, tag reuse, and review
receipts. It calls the runtime, Dagster, frontend, MCP, and CVAT builders. Each builder owns
its context selection and native Kubernetes build sequence.

`k8s/k8s_image_build_common.sh` renders the archive-backed manifest shared by runtime, Dagster,
frontend, Media SDK, and CVAT builders. It binds archive paths, credential references, disabled
Git inputs, and publisher settings. Callers retain context staging, upload, deadlines, digest
verification, and image exports.

`dev/image_build_lifecycle.py` owns CI build identity and interruption checks. It records a
native Job name before submission. Cleanup checks the Job UID, captures recent logs, and ends
an unfinished build through its deadline. Admission and cleanup both require terminal Jobs and
no active owned Pods. A failed read blocks another build. The original Job remains.

The planner exports the canonical context before it selects a content tag. It hashes context
paths, bytes, modes, links, builder recipes, native templates, and supported overrides. An
authenticated registry manifest permits reuse of an existing tag. Only a manifest 404 permits a
new build. The builder uploads the context through the AWS CLI and runs the existing Kaniko and
publisher Jobs. The planner then reads the registry digest and writes a receipt for review. It
leaves application deployment to the existing project deployment commands.

The project-owned runner uses two namespace service accounts. Its manager creates CI job Pods.
Those Pods submit native build Jobs with mounted credentials. The builders use the namespace's
existing S3 and registry Secrets. The installed [runner configuration](k8s/ci/README.md) uses
namespace Roles and the protected project registration. See
[setup and catalog limits](dev/README.md#review-image-pipeline) and
[the qualification record](tmp/tasks/dev/image-push-pipeline-2026-10-16/README.md).
