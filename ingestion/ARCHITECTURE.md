# Ingestion architecture

Ingestion turns field-media inventories into reviewed organization plans, processing products,
and catalog registrations. It owns processing and orchestration. The
[Map architecture](../map/ARCHITECTURE.md) owns catalog storage, serving, authentication, and
application design. The [project architecture](../ARCHITECTURE.md) describes their system
context.

This guide describes checked-in contracts. It does not establish that a particular Job, image,
source set, or recovery attempt is qualified. Commands and detailed implementation notes live
in [the ingestion guide](README.md), [the Dagster guide](dagster/README.md), and
[the sorter guide](sorter/README.md).

## System and component boundaries

```mermaid
flowchart LR
    Sources[S3 and CephFS source inventories] --> Reports[Metadata and spatial reports]
    Reports --> Review[Human review and explicit approval]
    Review --> Organize[Guarded organization]
    Review --> Compute[Dagster and processing Jobs]
    Organize --> Sorted[Canonical sorted media]
    Compute --> Products[Verified S3 products]
    Products --> Registration[Catalog registration adapter]
    Registration --> Map[Map catalog and serving]
    Reports --> Artifacts[Retained reports and evidence]
```

Reviewed coverage uses `capture/coverage_sources.py` to verify S3 inventories and sidecar
footprints against one checked boundary snapshot. `capture/coverage_review.py` owns the
read-only SQL snapshot, area measurements and same-day group decisions.

A report is evidence for a decision. It is not authority to copy, remove, process, or publish
source objects. S3 retains durable media. CephFS supplies shared intake and working space. The
[storage guide](../storage/README.md) owns transfer and replica behavior.

| Boundary           | Ingestion responsibility                                                                 | Other owner                                                                              |
| ------------------ | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| Source acquisition | Discover sets, bind source identities, and inspect bounded metadata.                     | Storage owns uploads, mounts, mirrors, and backup policy.                                |
| Spatial evidence   | Read typed current boundaries and calculate assignments, coverage, and review decisions. | Map/PostGIS owns canonical spatial records and GIS archive storage.                      |
| Orchestration      | Evaluate triggers, apply approval guards, retain run state, and launch processing Jobs.  | Kubernetes supplies scheduling and storage infrastructure.                               |
| Publication        | Verify products and submit explicit spatial/STAC registration writes.                    | Map owns database schemas, catalog queries, TiTiler, and public application behavior.    |
| Scout media queue  | Observe durable queue demand, scale workers, and process queued media and transcription. | Map owns private records, authorization, durable queue/API state, and result visibility. |
| Sensor HTTP intake | A separate receiver lives in `ingestion/sensors/`. It is outside the media workflow.     | [Sensor architecture](../sensors/ARCHITECTURE.md) owns its telemetry contract.           |

## Durable state and identity

| State                                      | Durable owner                                      | Meaning                                                                             |
| ------------------------------------------ | -------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Physical source objects                    | S3 source prefixes                                 | Original keys, sizes, ETags, and native evidence bind an admitted source.           |
| Canonical organized media                  | `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/` | Approved organization with source lineage.                                          |
| Reports, decisions, and approvals          | Dagster report storage and configured S3 artifacts | Inputs to review, guarded execution, and recovery.                                  |
| Runs, events, and sensor cursors           | Dagster PostgreSQL                                 | Orchestration progress survives disposable service scratch space.                   |
| Compute logs and intermediate report parts | `IHV_UPLOAD/_dagster_artifacts/map-ingestion/`     | Durable diagnostics, caches, and resumable report assembly.                         |
| Processor workspace                        | The selected CephFS scratch claim                  | Stage-specific recovery input. A workspace alone is not a published product.        |
| Public raster products                     | `IHV/PUBLISHED/{BLOCKS,UGCS}/...`                  | Verified delivery objects that still require registration and visibility decisions. |
| Catalog records                            | Map PostGIS/pgSTAC                                 | Ingestion writes through catalog adapters. Map owns storage and read contracts.     |

Whole-family M3M selection binds exact images to their physical source inventories and native
header evidence. Processing uses the selected spectral bands while retaining RGB as evidence.
Versioned survey-area plans bind source selection, boundary geometry, and processing revision.
See [exact-family admission](README.md#exact-whole-family-processing) and
[versioned products](README.md#plan-versioned-big-area-products).

## Triggers and approval

The ingestion CLI command families declare each parser, handler and catalog requirement once.
`cli_command_registry.py` supplies the same inventory to parser composition and dispatch. Live
reference loaders and I360 execution retain their separate startup paths.

The ordinary map intake path is a scheduled Dagster inventory/report refresh or an intentional
manual run. The current schedules refresh sorted-media metadata at `03:00 UTC` and the unsorted
review table at `04:00 UTC`. A separate ten-minute schedule advances only an explicitly
approved direct-ODM manifest and skips while an earlier batch remains active. There is no
deployed direct S3 event-notification trigger for this workflow.

The separate `map_unified_upload_watcher` Dagster sensor is not an S3 event listener. Its
`ingestion.dagster.upload_watcher.sensor` adapter supplies the daemon runtime, while
`ingestion.dagster.upload_watcher.settings` owns validated environment configuration,
`ingestion.dagster.upload_watcher.snapshot` owns the bounded S3 snapshot,
`ingestion.dagster.upload_watcher.state` owns durable cursor decoding plus pure queue-count and
replica decisions, and `ingestion.dagster.upload_watcher.scaling` owns Postgres queue access
and Kubernetes scale-subresource transport. Snapshot and cursor decoding share strict
optional-string normalization directly from `common.values.text_values` without sharing
provider or state policy. The sensor checks immutable ready markers under `IHV_UPLOAD/_watch/`
every 15 seconds, records the settled starting snapshot without replaying historic uploads, and
starts a catalog-only production pipeline only when a later complete-batch marker appears. It
also scales the private field-capture worker and STT Deployment from the durable media-job
queue. Uploaders must write a ready marker only after the batch is complete.

An intake or report run is safe to launch only when it is configured for report-local catalog
state and no-copy actions. Any production copy, tag, delete, derivative, or live-catalog action
requires the corresponding explicit approval and production settings. No run should infer that
authority merely because data is present in `_unsorted`.

## Processing and publication

Sorted reports, unsorted intake and selected extractor runs share `MediaInspectionReaders` from
`media_set_record_options`. The immutable record binds sidecar, single-file GPS, batch GPS,
extractor and Rasterio readers. Set inspection resolves omitted readers. A supplied single-file
GPS reader suppresses the default batch reader. Supplied batch readers remain independent.
Inventory listing and typed boundary snapshots keep their existing interfaces. The same module
owns `SetRecordOptions`, the immutable settings record that set-record construction reads.

The production asset sequence in `map_ingestion_production_pipeline_job` is:

1. Inventory grouped raw upload sets from `_unsorted`.
2. Parse file paths and metadata. Record the external extractor requirements and bounded output
   for ExifTool, ffmpeg/ffprobe, GDAL, Rasterio, and available GPS sidecars.
3. Classify source, modality, date, and capture-set shape. Segment each drone set's GPS
   sequence at implausible jumps, trim short launch/landing endpoints only when they add no
   unique typed field or route evidence, build a hull per retained segment, and calculate
   smallest-contained block/route evidence directly from canonical typed PostGIS boundaries.
4. Produce a review queue for missing timestamps or GPS, partial or ambiguous footprint fits,
   time-adjacent combination candidates, nonadjacent-block splits, unknown media, conflicting
   evidence, and duplicate cases. I360, phone, and glasses media remains single-block and is
   grouped by source, day, and block only after individual-file assignment.
5. Propose canonical organization and derivative plans without mutating S3 by default. A split
   plan is executable only when each media file maps to one independently verified route
   footprint. Sidecars are duplicated intentionally and lineage markers distinguish those
   copies from true duplicates.
6. After explicit review approval, verify source ETags, copy/tag to the approved canonical
   destination, verify all destinations, and only then remove a complete source group when the
   approved action permits removal.
7. Run selected derivative processors. For approved M3M still-image work, a low-resource source
   transfer Job first materializes the selected set on CephFS. Only then does the size-tiered
   direct ODM processor reserve its CPU and memory. A measured output-grid outlier can opt into
   the 1-TiB per-Pod recovery ceiling. When its verified multispectral meshes align, the
   recovery tiles each mesh and renders every band/tile at the original GSD, mosaics each band,
   then streams them into the same four-band TIFF instead of asking Kubernetes for an
   inadmissible larger single- Pod renderer. `nodeodm-service` is a separate, bounded internal
   API for explicitly submitted small image sets. Its limits belong to the
   [bounded service contract](#bounded-nodeodm-service). It is not a ScaleODM worker and it
   does not replace the direct-ODM Job route. Historical ScaleODM deployment manifests remain
   as operational evidence. Map ingestion owns no API client, CLI, or Dagster submission stage
   for that service. CPU direct-ODM processors pin their GDAL-capable image and preflight the
   renderer's GDAL executables before expensive work. A retry that we select receives a
   distinct Job name and retains both the failed-job evidence and the CephFS workspace.
8. Publish COGs, range-inspect public outputs, validate them through TiTiler, and register
   source and derived items plus spatial geometry in the live catalog.
9. Apply the publish decision. Catalog-only decisions retain registered records without
   exposing a data class in the frontend. Publishing refreshes the STAC items that public map
   search sees.

## Spatial assignment and review

Physical vineyard blocks and UgCS mission envelopes use distinct typed namespaces. Names do not
establish their category. Assignment uses current PostGIS evidence and records ambiguous,
missing, conflicting, or partial coverage for review. Shared geometry validates coordinate
pairs and preserves polygon rings. Unsupported geometry cannot silently remove a boundary.

Disconnected GPS segments retain their separate footprint evidence. Source-neutral metadata
records preserve sidecar versus embedded provenance and altitude evidence. `SetGpsEvidence`
owns the three GPS source summaries, ordered points, direct altitude selection and inferred
geometry labels. Analysis and grouped reports use that same evidence. Single-block sources
share identity and lineage policy while sorted and unsorted projections keep their own records.
[Sorting policy](../map/SORTING.md) owns the source-specific decision rules.

The review-table workflow is the normal human gate. `operator_review_table_job` writes
Markdown, CSV, JSON, and an editable decisions CSV to the Dagster reports PVC. The decision
sheet accepts approval, rejection, block override, or split decisions.
`operator_review_actions_job` consumes those decisions and emits approval, rollback, copy, and
audit reports. It defaults to dry-run behavior and must remain guarded when running against
production media. `sorting.approval.candidates` owns candidate construction plus ordered
approved-status selection shared by manifest summaries, rollback planning, copy requests, and
local alignment. `ingestion.review.actions.copy_requests` owns approved selection, marker
prerequisites and stable report assembly. `ingestion.review.actions.copy_execution` owns typed
source groups, bounded concurrency, destination verification and conditional source deletion.
Partial selections and failed copies keep their source objects.
`ingestion.review.actions.rollback_requests` owns guarded rollback report execution.
`ingestion.review.actions.workflow` binds normalized decisions to amendment and metadata. It
owns complete workflow artifacts, stable amended names, and report persistence order.
General-purpose S3 uses a copy-then-delete move sequence. Bucket versioning makes the deletion
recoverable but does not provide a separate move operation.

## Execution, recovery, and failure boundaries

Direct ODM separates source transfer, high-resource processing, workspace upload, COG
conversion, and registration. Each stage has its own Job identity and persisted transition. A
failed or missing observation does not establish successful processing or publication. Retry
replacement must retain the failed evidence and verify the replacement identity before
persisting it.

The [bounded NodeODM service](#bounded-nodeodm-service) remains distinct from direct ODM and
historical ScaleODM references. Its exact capacity and task-storage limits have one owner
below.

I360 stitching uses serial source download, Media SDK processing, and verified publication.
Only the middle stage reserves a GPU. Stages share one batch-isolated workspace. Native
metadata attachments preserve source identity and exact integrity checks across that boundary.
See [I360 operator stages](README.md#i360-operator-stages).

Recovery publication can resume a verified existing COG without repeating ODM. Its approved
journal binds each product to an immutable plan and advances through ordinary publication
checks. A failed bulk workspace upload does not invalidate a separately verified priority
artifact, but it does not qualify the whole processing Job. Retain the individual result. See
[recovery publication](README.md#publish-verified-recovery-cogs).

| Failure or decision                  | Required boundary                                                                        |
| ------------------------------------ | ---------------------------------------------------------------------------------------- |
| Report or metadata scan succeeds     | Review remains required for mutation and heavy processing.                               |
| Copy completes                       | Verify the entire approved source group before any permitted source deletion.            |
| Processor succeeds                   | Verify workspace transfer, raster quality, public delivery, and registration separately. |
| Catalog-only registration succeeds   | Keep the record outside public imagery discovery until an explicit publish decision.     |
| A retry resumes cached work          | Preserve source checks, Job identity, approval state, and the failed attempt's evidence. |
| Worker or service scratch disappears | Recover from durable state and artifacts, not an assumed completed stage.                |

Raster and source admission rules remain in [ODM quality](../map/ODM_QUALITY.md). Operator
recovery procedures remain in [SCALEODM.md](../map/SCALEODM.md). This guide owns the workflow
structure, not current trial status or resource qualification.

## Bounded NodeODM service

The `nodeodm` Deployment is parked at 0 replicas, our decision of December 29, 2026. No client,
CLI, or Dagster stage submits to it, and its claim `nodeodm-results-pvc` no longer exists.
Direct ODM Jobs are the current route. An apply of the whole manifest would create a new empty
results claim, so apply only the Deployment. The rest of this section describes the service
when it runs.

`map/k8s/nodeodm.yaml` owns the single-replica `nodeodm` Deployment and its existing
`nodeodm-service` Service in `ihv-cenic`. The deployment uses a `Recreate` strategy because its
task-data PVC is `ReadWriteOnce`. A replacement cannot attach the task store concurrently. It
requests and limits 4 CPU and 16 GiB, so the service cannot burst beyond its admitted
reservation. NodeODM enforces one queue slot, a 512-image maximum, four-way ODM concurrency, a
12-hour task runtime, one-day stale-upload cleanup, and one-week completed-task retention.

The retained `nodeodm-images-pvc` is a 50-GiB raw-source archive and is intentionally not
mounted into the API worker. A preloaded directory has no NodeODM task identity or lifecycle
and must not be mistaken for a submit-ready job. API clients submit a task through NodeODM.
NodeODM owns its uploads, task metadata, logs, and results under `/var/www/data` on the
separate 500-GiB `nodeodm-results-pvc`. The Service is ClusterIP-only and exposes no public
Ingress. Its health check is
`GET http://nodeodm-service.ihv-cenic.svc.cluster.local:3000/info`.

ScaleODM is a distinct deployment in the separate `scaleodm` namespace. Its S3-backed,
NodeODM-compatible request shape does not make it a client of this local NodeODM Service. The
map pipeline has no ScaleODM submission surface. Its direct-ODM transfer and processor Jobs
remain the current selected-set execution path, including their size-specific resource profiles
and recovery stages.

## Scout media processing

Map admits uploads, checks the declared object size, and queues jobs in PostGIS. Background
execution begins at that durable queue boundary. The worker and STT source remain physically
under `map/field_capture/`, and their deployment/image helpers remain with Map. This guide owns
the processing design. It does not move executable modules or change the queue schema.

The Dagster daemon checks the queue every sensor tick. Photos need only the media worker. Audio
and video scale both the worker and internal STT Deployment. The STT adapter normalizes input
to 16 kHz mono WAV, splits it into 35-second segments, invokes Canary-Qwen, and returns an
OpenAI-compatible transcription payload to the worker. The adapter is ClusterIP-only and has no
public Ingress. Its current model is English ASR, so callers must not promise reliable results
for other languages. `map/field_capture/stt/audio_preparation.py` owns MIME/size/duration
admission plus ffprobe, ffmpeg, and segment discovery. `map/field_capture/stt/runtime.py`
separately owns configuration, CUDA model lifecycle, and inference, and
`map/field_capture/stt/server.py` composes both behind the internal HTTP contract.

Map retains user-visible capture, playback, visibility, and authorization contracts. The
watcher controls capacity through its narrow scale permission. Completion updates the existing
media job rather than creating a parallel processing queue.

## Runtime packages and deployment boundaries

Dagster webserver, daemon, and run Pods share one built runtime artifact. The canonical
[Dagster requirements](../requirements-dagster.txt) drive local isolated tests and image
builds. The image also packages boto3, psycopg2, Rasterio, native GDAL tools, ExifTool, and
FFmpeg. The [runtime recipe](deploy/dagster/k8s/Dockerfile.dagster) owns exact packaging and
smoke checks. ChirpStack's generated-client dependencies remain in the separate general
development environment.

The code folders hold only what an image runs. The Dockerfiles, source lists, manifests, and
operator scripts of the Dagster and sorter images are in [`deploy/`](deploy/). No source list
names that folder, so a manifest or pin edit does not change an image input hash. The Dagster
build also leaves Markdown out of its context, so a document edit does not rebuild it.
[A contract test](../tests/ingestion/test_deploy_files_outside_build_contexts.py) checks both
contexts.

The run service account can create and observe its configured Jobs and Pods. Only the daemon's
separate account can scale the two configured Scout worker/STT Deployments. That permission
does not extend to the webserver or launched run Pods. Secrets enter through runtime manifests,
not reports, image source, or run configuration.

Shared `common` primitives normalize environment values and artifacts. `common.s3.client`
builds boto3 clients, and `ingestion.storage.s3_clients` gives each kind of ingestion S3
traffic one named profile of timeouts and retries. Ingestion retains source-specific
credentials and mutation policy. Build contexts package direct dependencies under their
canonical import paths. [Implementation contracts](README.md#implementation-contracts) retain
the detailed owner map.

## Related guides

- [Dagster configuration, storage, and operations](dagster/README.md)
- [Ingestion commands and implementation contracts](README.md)
- [Standalone sorter](sorter/README.md)
- [Map schemas and catalog/application architecture](../map/ARCHITECTURE.md)
- [Sorting rules](../map/SORTING.md) and [raster quality gates](../map/ODM_QUALITY.md)

`odm/survey/source_headers.py` owns requested native tags, header validation and image
grouping. `odm/survey/source_qualification.py` binds complete families to MRK positions, clocks
and one local capture day. `odm/survey/area_sources.py` owns conditional S3 reads, multipart
evidence and resumable source checkpoints. Both the reviewer and retained-evidence import call
the same qualification.

Each family needs its RGB image and one image of each band. One exception exists: a last
capture with only its RGB image, as when a flight stops after the RGB shutter, is left out and
named in `excluded_trailing_rgb_images`. A held checkpoint records `rules_version`. When
`QUALIFICATION_RULES_VERSION` rises, a held checkpoint with complete headers is qualified once
more from its stored rows, and no header is read again.

`odm/survey/source_inventory.py` owns approved physical prefixes and native-image inventory
rules. Policy validation and source listing use the same prefix check.
`odm/survey/source_collection.py` owns bounded crawling, stable-upload checks and fair review
turns. The survey pipeline owns catalog registration, admission and product progress.

`odm/direct/retry_jobs.py` owns pure processor and metadata retry rendering. Manual retry,
preflight and prepared admission workflows use that owner without sharing approval mutation.

## Video Gaussian reconstruction

Production derivative planning embeds same-day drone and Insta360 candidates. The
`splat_workflow` Dagster group reads incoming and historical reports, then writes
reconstruction and combination requests. Field membership includes partial-block track
observations. Recording breaks stay visible in proposed Insta360 continuation chains. These
assets plan work. They do not submit GPU Jobs or publish completed splats. The
[video workflow guide](../splat/DAGSTER_VIDEO_WORKFLOW.md) owns request profiles and
qualification gates. The Splat scene workflow owns reconstruction and training execution.
