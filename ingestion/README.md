# Ingestion

Keep media intake, classification, sorting, spatial assignment, and review workflows here.
Dagster orchestration lives in `dagster/`. The ODM pipeline lives in `odm/`: survey-area
discovery, sorted-set ODM planning and publication, and direct ODM batches. It uses the shared
registration and planning code in `workflows/`. Neither `workflows/` nor `sorting/` imports it.
Sensor HTTP intake lives in `sensors/`. The map application and its frontend remain in `map/`
at the repository root.

See [the ingestion architecture](ARCHITECTURE.md) for processing stages, durable state,
orchestration, and the boundary with Map catalog and serving services.

## Unsorted Media Sorter

The sorter implementation and behavior notes live in [sorter/README.md](sorter/README.md). The
common manual cluster launch from the repo root is:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash ingestion/deploy/scripts/trigger_sort_unsorted_job.sh
```

The launcher expects the Job template to mount the `ihv-data-cephfs` PVC. It reads unsorted
media from the configured CephFS path.

## Embedded GPS scans

Image reads reuse an S3 client within each extraction process. Failed or empty header reads
retain the full-object fallback. `MAP_EMBEDDED_GPS_IMAGE_RANGE_BYTES` still controls the header
byte limit. Full-image reads stream to disk through the same client. Video transfers still use
`MAP_AWS_CLI`.

Large metadata scans extract at most 64 uncached objects per batch. Each completed batch saves
its per-object cache entries before the next batch starts. A retry reuses those entries when
source identity and extraction settings match. The final report is published only after all
required sets complete.

## Survey-area partition review

`capture.area_partitions.plan_capture_area_partitions` drafts separate products for survey
areas from complete multispectral image families. Provide physical `CaptureSource` records,
ordered `CaptureFamily` records, and named route polygons. Sources must share one Pacific
capture date and processing profile. The planner preserves original source keys and the
optional RGB image. Each eligible family has one Green, Red, RedEdge, and NIR image.

The report retains every family and its source order. A unique camera-center match proposes
area membership. Missing positions, shared edges, overlapping areas, and incomplete families
remain in the review queue. Original folders remain physical source records.

All proposed products require review. Camera centers cannot establish image coverage, source
compatibility, mission completion, or restart history. Contiguous assignment runs show capture
order without declaring mission attempts. Review partial captures, continuations, and repeated
attempts before selecting processing inputs. Check image footprints and edge context before
excluding outside-center families. An edge image can support adjacent products after review.

The planner performs no source reads, launches, catalog writes, or source moves. Its digest
binds the report, including source keys and boundary geometry. It does not verify source bytes.
Native metadata, source identity, geometry, valid coverage, and publication checks still apply.

For the initial recovery queue, prioritize consecutive same-day captures with clear union
coverage. Measure `area(union(scan footprints) intersect target) / area(target)`. Count each
overlapping area once. Two scans with 50% and 45% coverage have only 50% combined coverage if
the second scan lies wholly inside the first.

Select groups with strictly more than 95% estimated union coverage of at least one vineyard
block. Exactly 95% does not pass. Retain individual, union, overlap, and missing-area measures.
Keep reviewed scan segments separate before the union. A qualifying block does not establish
complete coverage of its Big route. Check native raster geometry and valid coverage before
publication.

Reconcile every report member with a fresh source inventory before confirming matches. Keep
missing source locations, sparse GPS, and conflicting evidence held for review. Report GPS
supports geographic association. Native source identity, image families, scan selection, and
final raster coverage require separate checks. MRK checks apply to M3M captures. Other sources
need their own native GPS evidence.

## Exact whole-family processing

A direct-ODM entry can supply a reviewed `source_family_selection`. It binds each selected
image to its physical source inventory, original key, size, ETag, capture UUID, band, and
native header digest. Every family must contain its RGB image and all four spectral bands. The
selection retains RGB as evidence. Processing uses only the four spectral images.

New grouped approvals require loaded native-header evidence with the exact canonical selection
digest. Each member records its complete `source_native_image_count`. Header review covers that
whole physical inventory, including unselected images. A mixed-view source remains ineligible.
The downloader stages only listed spectral basenames. Native metadata preflight checks the full
downloaded bytes against reviewed single-part ETags and compares parsed UUIDs and bands. The
processor requires that completed selection review and the normal source-byte, cache, family,
orientation, RTK, and geometry checks. Legacy folder downloads retain their existing behavior.

For a successful local ODM run, the uploader copies and verifies the completed orthomosaic and
available review reports before transferring the rest of the workspace. The
`odm-priority-artifacts.sha256` receipt records those files. A later bulk transfer failure can
leave the verified deliverables available for recovery. Job success still requires verification
of the whole workspace, excluding original source images. A failed processor retains its
checkpoint destination and failure status. These transfers do not replace publication checks.

Local ODM Jobs stream uploader stdout and stderr to the existing evidence claim at
`local-process-logs/<job-name>/local-upload.log`. The same directory retains
`local-upload.exit` for the uploader and `local-upload-capture.exit` for diagnostic capture.
Log or receipt failures make the container fail and preserve an existing upload failure. An
unavailable diagnostic directory prevents transfer. These files survive local workspace
cleanup. An abrupt container or node failure can leave only a partial log and no final exit
receipt. Retain the Pod termination state as well.

The local uploader uses rclone's bounded copy retries. It allows three copy attempts and five
low-level retries, with 15 seconds between copy attempts. Connections have a 10-second timeout.
Inactive transfers have a 60-second timeout. Each repeated copy skips files that already match.
Full downloaded-byte verification still runs before cleanup.

Rclone does not apply its high-level retry loop to `check`. The uploader retries verification
only for rclone exit status 5, which identifies a temporary error. It allows three verification
attempts, with delays of 15 and 30 seconds. The durable log records the stage, attempt, exit
status and retry delay. Other statuses stop immediately. A content mismatch, missing file,
permission failure or unknown error must remain visible. Exhausted retries retain the workspace
and fail the Job. Recovery stays inside the uploader and does not restart ODM. An abrupt node
or Pod loss can remove the local workspace and requires separate artifact recovery.

Source folders remain separate physical records.

## Plan versioned Big-area products

`ingestion.odm.survey.area_planning.build_survey_area_plan` prepares one Big product from
qualified same-day image families. Supply physical source identities, complete native-header
summaries, a boundary snapshot digest and a processing revision. At least one physical field
must have strictly above 95% measured union coverage. Individual percentages cannot replace
that union.

The planner uses the existing family and native approval gates for one or several captures.
Each source, selection, boundary or processing change creates a separate product ID and object
prefix. A repeated discovery of identical inputs retains the same version. Physical source
identities remain in the product lineage. Persist the plan and write `header_review_json` as
exact UTF-8 bytes at its digest-named URI. Keep its byte encoding and omit an added newline.
The serialized direct-ODM tick also calls
`ingestion.odm.survey.area_pipeline.advance_survey_areas`. Activation requires
`<report_root>/survey-area-policy.json`. Use `schema_version: 1`, `enabled: true`,
`approved_by`, `bucket: ihv-cenic` and `processing_revision: v1`. An optional `seed_prefixes`
list starts historical discovery at known physical captures. Delimiter-based scans also
discover later captures under the sorted and unsorted M3M roots.

An optional `launch_exclusions` list records reviewed leading exposure families. Each entry
requires the exact physical `prefix` with its trailing slash, the full `inventory_sha256`, and
the ordered `capture_uuids` of the leading families. The worker applies an entry only after
native qualification. It holds a source when the selected physical copy, inventory or leading
sequence differs. The exclusion changes the area discovery input and keeps the full native
report and physical source registration. The discovery journal records each applied entry.
Native approval counts the complete five-image families. When a review verifies companion
JPEGs, its approval evidence also records the full header count and the excluded JPEG proofs.

An optional `source_selections` list records a reviewed choice of captures for one date and Big
area. Each entry has `capture_date`, `area_name` such as `Big 2/Still boundary`, `sources` and
`use`. `sources` binds every qualified capture of that date by its physical `prefix` and full
`inventory_sha256`. `use` names the captures whose visits to that area form the group.
Discovery skips the other qualified captures for that area, so a transit pass outside `use`
does not break the group. An unqualified capture still breaks it. The area and survey-group
gates still apply. If the qualified captures of the date differ from `sources`, discovery holds
that date and area with `reviewed_source_selection_mismatch`. The discovery journal records
each applied entry.

Source inventories must remain unchanged for two hours. Native checks resume in bounded batches
across ticks. A pending capture holds its date until qualification finishes. Incomplete,
conflicting or incompatible captures remain held. Clear contiguous contributions can proceed on
other dates. The worker counts geometric overlap once and selects whole image families.
Repeated area visits remain held for attempt review. The clear-case policy also holds pairs
when at least 80% of the smaller route contribution overlaps. This screen identifies ambiguity.
It does not classify an abort or restart.

Contribution search stays in `survey/area_discovery`. `survey/group_evaluation` owns temporal
checks, measured group qualification, native selection construction and ranking. Both preserve
the existing candidate dictionaries used by planning and admission. `survey/review_records`
validates the reviewed launch exclusions and source selections in the policy file.

Each multipart source retains its own conditional part metadata. The clear-case path supports
one or two upload parts. Larger layouts remain held for review. Native preflight reconstructs
each full-file digest before processing.

The source loop has a two-minute review budget and a 16-source cap. One rotating priority slot
alternates between unfinished multipart layouts and unfinished companion captures. A companion
must have a stable inventory, a started native review and a qualified capture on the same date.
Each priority turn has up to 30 seconds. Unused priority time remains available to ordinary
reviews. Requests already in flight can finish beyond the review budget. Retry delays,
inventory stability and processing holds remain in force.

The separate `survey-areas/state.json` journal preserves admissions and execution progress.
Digest-bound admission files remain immutable. Existing physical source records are reused.
Missing physical sources receive separate records before processing. Each new product uses the
ordinary download, ODM, retry, geometry and publication owners. A new survey must pass the
existing 90% valid-pixel screen for at least one declared physical field. The screen was 99%
until December 23, 2026. A partial route keeps its partial label. Completion also requires the
exact public STAC item and a visible map tile. Survey admission and recovery publication use
`ingestion.odm.direct.publication_readback.published_map_readback` for the same bounded catalog
and tile checks. Previous products and their objects remain available. Map controls show each
new survey revision. Activation and historical backfill results are tracked in the Map TODO.

## Publish verified recovery COGs

The existing serialized direct-ODM batch also advances approved recovery journals under
`<report_root>/recovery-publications/*.json`. The batch must have submission enabled. Its
ordinary approval manifest and schedule remain the entry point. A recovery journal preserves
completed processing and resumes publication without submitting another ODM Job.

A journal uses `schema_version: 1`, `kind: verified_odm_recovery_publications`, a nonempty
`approved_by`, and a `products` list. Each product declares its dataset ID, relative
`plan_path` and `plan_sha256`. Keep each immutable plan inside the journal directory. Each plan
must contain one orthomosaic product with physical-source lineage. The `sources` mapping
supplies `cog` and `stats` objects with exact S3 URI, ETag, byte count and verified file
SHA-256. Native `qualification` must declare `status: passed`, `native_bytes_bound: true`,
`geometry_passed: true` and `coverage_passed: true`.

The recovery owner records per-product promotion parts, input bindings, phase and retry state
in `executions`. It preserves completed parts after interruption and reconciles a lost copy
completion response. A copy yields between parts after two minutes. Later ticks resume it.
Transport failures retain their checkpoints, with at most five failed attempts. Independent
products continue while another product waits.

Publication uses the existing server-ordered lease queue for each destination. The Ceph
endpoint ignores the multipart create-only condition. Every recovery publication writer must
use the leased promotion owner. The serialized scheduler can resume its stable lease ticket
after a crash. An unrelated existing destination blocks promotion. Source objects remain
unchanged.

After promotion, the existing owner verifies geometry, valid coverage and the public COG. It
registers the separate area product with its original physical sources. Recovery completion
also requires an independent STAC readback and a visible map tile. Job success or catalog
registration alone leaves publication unfinished.

## Retry a direct-ODM processor

`odm/direct/retry_batch.py`: requeues one explicitly selected failed direct-ODM processor. The
requeue uses a fresh Job name, preserved failed-job evidence, and a durable batch-manifest
audit. CephFS retries use the retained workspace; node-local retries download sources again.
The workspace upload copies a claim workspace and keeps it. Only the cleanup Job of a completed
entry removes it, after a check of the upload
([cleanup](../map/SCALEODM.md#claim-workspace-cleanup)). A staged entry
(`workspace_mode: cephfs_staged`) retries only its failed stage Job, on the kept workspace.
When that Job ended with an OOM kill, exit code 137, the retry asks for half more memory for
the stage, up to its cap, and keeps the new value in `odm_stage_memory_gib`. Each later Job of
the stage takes the larger of that value and the fit of the stage. The Dagster job
`map_direct_odm_retry_job`, in `dagster/direct_odm/rerun_jobs.py`, runs it. That job can also
give the entry the recipe choices of `RECIPE_CHOICE_FIELDS` in `odm/direct/pose_recipe.py`
before the retry, such as the check record of a review stop. The command line is
`./.venv/bin/python -m ingestion.odm.direct.retry_batch`. For a legacy failed entry, run the
same command with `--preflight-only` and a new `--retry-token`. This submits a low-resource
orientation metadata Job while the entry remains failed. Review the successful Job and its
orientation report before using the same token for the processor retry. Node-local entries use
a fresh download in the preflight Job and save the review and cache under a token-specific path
on the shared scratch claim. A later retry downloads the sources again and checks their bytes
against that cache. After a node eviction, use a new token and `--exclude-node HOSTNAME` with
`--preflight-only` to keep the replacement metadata Job off that node. The audit records the
exclusion.

For a failed node-local metadata stage, `direct/prepared_metadata_retry` can queue an
explicitly approved replacement for the survey scheduler. The approval binds the successful
metadata Job UID, retry token, immutable source inputs and reviewed processor body. The caller
must persist the entry and product state under the existing journal writer guard. Queue
approval performs a server dry-run and creates no processor. The scheduler admits queued
retries before ordinary ready work, under the same three-processor limit and existing quality
holds.

The retry owner records submission intent before creating the processor. It can recover a lost
response only when its recorded intent and observed Job configuration match the approval. It
retains the actual UID. If submission intent exists but the Job is absent, admission stops for
reconciliation. It does not repeat an uncertain creation. Controller IDs and the provider
creator annotation can differ between dry-run and creation. The owner retains the actual
creator separately and checks every other admitted configuration field. Ordinary metadata
identity checks and the immediate retry command remain unchanged.

`direct/preflight_retries` owns preflight submissions that preserve approval bytes.
`direct/batch_retries` owns processor submission and approval mutation.
`direct/batch_diagnostics` owns isolated diagnostic submission with unchanged approval bytes.
All three use `direct/retry_policy` for exact manifest selection, failed-stage identity, retry
history, and label formatting. Its `open_failed_entry_action` applies the same opening checks
to each action: a failed entry, a retry token and reason, and a token that no processor retry
used. Its `operator_audit_path` gives each action audit one name rule under
`direct-odm-batch/<kind>/`.

## Rerun a published direct-ODM set

The Dagster jobs `map_direct_odm_rerun_job` and `map_direct_odm_promote_job`, in
`dagster/direct_odm/rerun_jobs.py`, run a published set again beside its map.
`add_rerun_requests` in `odm/direct/batch_reruns.py` adds a new entry `<id>-<token>` with a
fresh approval, for each request. `current_rerun_source` in `odm/direct/rerun_sources.py` reads
the current sorted folder of the set from its catalog source record, the set record at that
folder from the metadata report, and the one published ODM map of the set, with its
`-alternate` map, from the catalog. So an entry of the legacy tree reruns from `IHV/SORTED/`,
and a map that keeps an older ID is still found. A request with `map_id` reruns a map of
several sets: `current_group_rerun_source` reads each of its sets that way, and keeps a set
record of the group in `group_set_record`, as no report lists the group.
`odm/direct/batch_entry.py` plans the entry from that record. `odm/direct/entry_outputs.py`
then names the rerun product after that map and sends its outputs below
`derivatives/odm-<token>/` of the published set, from `odm_run_prefix` in
`storage/media_storage_paths.py`. The product registers with `stac_listed: false`.
`odm/direct/rerun_promotion.py` holds the one promotion path. After a clean review, the batch
tick promotes an entry with `auto_promote: true` while `MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED` is
true. The promote job promotes one entry after our review. A promotion lists the rerun and
leaves each earlier record of the set unlisted, kept, and marked `superseded_by`. Each earlier
STAC item first gets an archive copy in `<collection>-superseded` from `archive_item`, with the
helpers of `catalog/stac/archive.py`. `set_dataset_listing` in `workflows/pipeline.py` then
makes each change, and the backend removes an unlisted live item only when its archive copy
exists. A rerun meets the COG coverage review against its `published_map`
(`odm/direct/cog_coverage_review.py`). `requeue_publications` in
`odm/direct/publication_requeue.py`, through `map_direct_odm_requeue_publication_job`, sends
entries that the coverage review failed back to `awaiting_public_cog`, so the next tick
registers their finished COGs. The batch job and the rerun, promote, and requeue jobs carry the
run tag `map/direct-odm-manifest` from `dagster/direct_odm/run_tags.py`, and the run
coordinator admits one such run at a time. The command
`python -m ingestion.odm.direct.rerun_batch` is a fallback for a recovery. See
[Rerun a published set](../map/SCALEODM.md#rerun-a-published-set).

## Sensor schema deployment

The sensor API and Influx backfill check existing columns without schema changes. Their checks
use bounded database waits. Initialize a new destination before starting either process.

`map/scripts/deploy_map_stack.sh` runs a Job from
`deploy/sensors/k8s/sensor-schema-migration.yaml` before applying the sensor Deployment. The
Job and API use the same pinned image. A failed Job stops deployment and remains available for
inspection. The Job has an eleven-minute deadline and no automatic retry.

The migration holds one session advisory lock. Another migration fails before it can acquire
table locks. DDL commits before statistics refresh starts. DDL statements have a thirty-second
limit and a one-second lock wait. Statistics refresh has a five-minute limit. The migration
always closes its connection to release the advisory lock.

If statistics refresh fails, the schema changes remain committed. Inspect the failed Job before
running a replacement. A retry reapplies the additive schema and refreshes statistics. API Pods
only run `ingestion.sensors.check_schema` during startup. They do not run DDL or `ANALYZE`.

The migration Job now derives its database session name from its Pod UID. The operator-side
`k8s.migrations.sensor_migration_abort` monitor checks committed ingestion writes during a
migration. A failed write suspends the identified Job with UID and resource-version checks,
terminates only that Pod's sessions in the selected database, and verifies process exit and
write recovery. The Job stays suspended for inspection. Observation timeout alone does not
restart or replace it. Callers must retain the created Job and Pod identities and use the same
target database for session termination and the write probe. The monitor rejects unrecorded
Pods owned by the Job before cancellation or completion. Callbacks must set connection,
request, and query deadlines.

The isolated cluster abort rehearsal passed. An injected table lock caused an HTTP 500. The
monitor suspended the Job, stopped its tagged database session, and verified committed recovery
writes. The first recovery write took 156 ms. Both production API replicas stayed ready with an
unchanged deployment during that rehearsal. Deployment-runner integration and production
rollout are now verified. Evidence:
`/tmp/ihv-sensor-migration-abort-20260915/cluster-v2/verified.json`.

The deployment command now calls `k8s.migrations.sensor_migration_deploy`. Set
`MAP_SENSOR_MIGRATION_JOURNAL` to a new persistent directory for each deployment. Reuse that
directory after an observation timeout. The runner retains Job and Pod identities and never
creates another migration for an existing journal. If a creation response is uncertain, inspect
the saved request and cluster resources before continuing.

The runner uses a temporary Pod with the candidate sensor image and the migration database
settings. Credentials stay in the cluster. Before migration, it sends an authenticated event to
the live API and verifies the committed row in the target database. During migration, a failed
probe invokes the tested cancellation guard. The runner removes its controller Pod after
success and retains the migration Job for inspection.

For a first installation, set `MAP_SENSOR_MIGRATION_BOOTSTRAP=true`. Both the sensor Deployment
and Service must be absent. This mode verifies a direct database write after migration, before
creating the API. The runner passed both reviews and isolated cluster checks for bootstrap,
cancellation, and resumption after a forced local observation timeout. The production migration
and API rollout completed. Both API replicas use read-only startup checks. The verification
event is visible in West, East, and Pacific. Each synthetic event uses type `migration_probe`.
Its UUID is retained in the journal for audit or later cleanup. The runner confirms controller
deletion before success. The `--api-name` CLI option selects an isolated API for cluster
rehearsals.

Production evidence: `/tmp/ihv-sensor-production-runner-20260915/rollout-verified.json`. The
full gate passed 3,934 main tests and 144 Dagster tests. All isolated rehearsal resources are
removed.

## Implementation contracts

The [architecture guide](ARCHITECTURE.md) describes the workflow. These details locate its
implementation contracts. They do not establish deployment or source qualification.

`contracts/` is the lowest ingestion layer. It holds the serialized report contracts
(`report_sets.py`, `sorting_candidates.py`, and `sorted_media_scan_contracts.py`), the
cross-set relation and lineage-marker contracts (`set_relation_candidates.py` and
`set_lineage.py`), the media file role and kind contract (`metadata_file_contracts.py`), the
filename date and order rules (`filename_metadata.py`), the capture-source labels
(`source_normalization.py`), and the record validation contracts. Every other ingestion package
can import it, and it imports no other ingestion package.
`tests/ingestion/test_leaf_package_import_direction.py` guards that direction.

`media/` holds the set inspection parts that sorted reports and unsorted intake share: the
`SetRecordOptions` settings record in `media_set_record_options.py` and the sidecar GPS decoder
in `gps_evidence/sidecar.py`. `intake/` imports `media/`, and `media/` never imports `intake/`.
Inside `media/`, `capture/` plans capture coverage, galleries, date scope, and camera time
calibration. `extractor/` records full-media extractor outputs. `gps_evidence/` reads GPS that
media files carry, embedded or in sidecars, and summarizes it. The I360 stitch and media SDK
modules stay at the top of `media/`, because the I360 media SDK image runs some of them by
module path.

`spatial/` holds boundary geometry and block assignment. `blocks/` maps GPS points to named
blocks, `gis_reference/` projects retained KMZ archives, `assignment/` assigns GPS evidence to
a block, `footprints/` builds capture footprints and boundary-fit evidence, and `capture/`
scopes boundaries to the capture type and relates time-adjacent sets. The KML boundary loader,
point normalization, and boundary labels stay at the top of `spatial/`, because most of the
subfolders use them. The intake step that runs block assignment again on an unsorted report is
`intake/spatial_classifier.py`. The report payload helpers that rebuild the review queue are in
`review/report_update_helpers.py`. So `spatial/` imports neither `intake/` nor `media/`, and
`media/` never imports `review/`. The block lookup, block-hit summary, and nearest-block
distance modules are in `spatial/blocks/`, so the sorter imports them from there and `spatial/`
never imports `sorter/`. Report registration, `workflows/stac_registrar.py`, calls the workflow
`register_dataset` step, so it is in `workflows/` and `catalog/` never imports `workflows/`.
The sorted set layout parser is `storage/sorted_paths.py`, so intake, media, and sorting read
it from storage, and neither `media/` nor `storage/` imports `sorting/`. The live PostGIS
boundary readers, `catalog/live/postgis_reference.py` and
`catalog/live/spatial_boundary_source.py`, query the catalog tables, so they are in `catalog/`
and `spatial/` never imports `catalog/`. Unsorted intake owns set quality flags, single-block
source grouping, split candidates, and the filter that skips sources a review action already
copied, and `contracts/split_candidate_policy.py` holds the split thresholds that review also
reads. Sorting builds on intake, so `intake/` never imports `sorting/`.
`tests/ingestion/test_package_direction.py` guards these directions.

Inside `intake/`, `unsorted/` builds the unsorted intake report: the inventory, capture
grouping, set records, embedded GPS, the per-set report cache, and the filter for sources that
a review action already copied. `report.py` is its entry point. `split_candidates/` finds sets
whose GPS crosses blocks and builds their review sections. The set classifiers, the quality
flags, the glasses and I360 time matching, and single-block source grouping stay at the top of
`intake/`.

Inside `review/`, `actions/` runs the operator review actions: requests, guarded copies and S3
mutations, rollback reports, split sets, and local alignment. `workflow.py` is its entry point.
`table/` builds the operator review table with its rows, cells, and summary. The review queue,
the decision parsers for form values and the review sheet, and the report update helpers stay
at the top of `review/`.

`sorting/` groups its modules by concept. `mismatch/` builds the sorted-media tag-mismatch
reports and runs the approved corrections. `metadata_report/` builds the full sorted-media
metadata report and keeps its per-set cache. `set_validation/` groups sorted sets and builds
their review findings. `approval/` builds the approval and rollback manifests for sorting
candidates. The modules that register sorted media, extract selected sets, plan reviewed
splits, and resolve combination lineage stay at the top of `sorting/`.

`catalog/` groups its modules by backend. `live/` holds the PostGIS and pgSTAC catalog,
`local/` holds the filesystem catalog, and `stac/` holds the STAC model that both use.
`catalog_backends.py` picks the backend, and it is the only root module that imports `live/` or
`local/`. Both audit owners take their change-source label from `change_source.py`.
`tests/ingestion/catalog/test_package_direction.py` guards these directions.

`odm/` groups its modules in three layers. `survey/` plans and qualifies the Big survey areas
and starts direct batches for them. `direct/` runs the direct-ODM batches: approval, transfer
and processor Jobs, retries, orthophoto recovery, and COG publication. `sorted/` holds the
sorted-ODM product contracts, planning, publication checks, and catalog registration, plus the
RTK summary that the batches and the Dagster gate read. Each layer imports only the layers
below it. `runner.py` advances the batches, the recovery publications, and the survey areas in
one tick. `area_names.py` holds the Big route names that `survey/` and `direct/` share.
`tests/ingestion/odm/test_package_direction.py` guards these directions.

`odm/image/` holds the edits of our ODM layer image `ihv-odm`, which
`deploy/odm/k8s/Dockerfile.odm-layer` builds on ODM 3.6.2. The
[image notes](odm/image/README.md) describe the DJI heading and OPK frame fixes, the OpenSfM
config lines from the Job environment, and the camera rotation prior. No module imports this
folder, and no production Job uses the image yet.

### Configuration and orchestration

`common.config.environment` is the direct owner for generic process-environment normalization
shared by Dagster configuration, guarded S3 clients, Field Capture, and sensor ingestion.
Boolean and general integer readers retain strict run-config behavior. Bounded readers preserve
each service's public configuration exception, and the positive-integer reader can deliberately
restore maintained client defaults for malformed timeout, retry, and connection-pool overrides.
Comma-separated process lists and exact required database credentials use the same repository
owner without normalizing password bytes. The sorted-media configuration owner retains only its
domain-specific `MAP_INGESTION_STORE_ROOT` default. There is no map-wide, ingestion-specific,
Dagster-specific, or per-runtime environment facade. Dagster, Field Capture, sensor-ingestion,
and sorter images stage `common.config.environment` directly.

`common.s3.client` is the direct boto3 construction owner shared by Field Capture and
ingestion. Field Capture keeps its own environment, credential, timeout, and retry policy.
`ingestion.storage.s3_clients` holds the policy of each kind of ingestion S3 traffic as a named
profile:

- `DEFAULT_PROFILE`: review actions, Dagster report and upload state, capture galleries,
  direct-ODM reads, and survey sources. The report lock and survey sources derive tighter
  profiles from it.
- `MEDIA_READ_PROFILE`: image and INSV reads for embedded GPS extraction.
- `GPS_CACHE_PROFILE`: embedded-GPS cache reads and writes, with the
  `MAP_EMBEDDED_GPS_CACHE_S3_*` overrides.

`s3_runtime` resolves the endpoint and region of a profile. `s3_client` also keeps one client
per runtime in each thread. The report lock, survey sources, and INSV reader build their own
client from `s3_runtime`, and the INSV reader closes its client after each object. Both Field
Capture images and the Dagster image stage `common.s3.client` explicitly. Consumer modules do
not construct botocore configuration or boto3 clients themselves.

Dagster materialization previews also follow direct ownership. The sorted and unsorted media
inventory assets share `dagster/reports/media_report_previews.py`. Sorted catalog registration
uses `dagster/sorted/registration_preview.py`, and the consolidated no-write validation asset
uses `dagster/standalone/validation_preview.py`. Five asset/job modules import only the
renderer for their own materialization.

Dagster media configuration follows direct workflow ownership too.
`dagster/config/media_environment.py` translates the embedded-GPS fields and constants
genuinely shared across media workflows, while `dagster/sorted/media_defaults.py` and
`dagster/unsorted/media_defaults.py` own their independent source, report, catalog, and
extractor settings.

`dagster/config/schema.py` owns both default-to-Dagster-field projection and runtime
configuration precedence shared by production, standalone, direct-ODM, selected-set, and
parallel report assets. Source defaults are copied first, Dagster op config replaces them
second, and only explicit durable values propagated by a later stage may override both. The
production context owner now retains only upstream-output and registration projection. It is
not a second config merge surface.

Dagster execution definitions use the same direct composition boundary.
`dagster/jobs/asset_jobs.py` constructs the ten explicit named asset jobs in stable display
order, while `dagster/jobs/schedules.py` owns the two nightly report schedules plus approval
and active-run guards for the direct-ODM schedule. `dagster_defs.py` composes those owners with
the unified upload-watcher sensor.

The root `requirements-dagster.txt` file owns the exact Dagster, Kubernetes, Postgres, and
webserver package versions for both the dedicated local definitions environment and the next
runtime image build. The build-context script includes that file, and the Dockerfile installs
it before running `pip check` and direct import smoke checks. It does not carry independent
Dagster pins. The general environment remains separate for ChirpStack's newer Protobuf runtime.
The root validation gate runs every test module below `tests/ingestion/dagster/` in that
isolated environment. General pytest discovery excludes that folder, so dependency separation
does not create skipped or duplicate coverage.

Production result ownership is direct as well. `dagster/production/results.py` owns the typed
materialized-stage contract and pure final summary/path shaping used by the stage-eight asset.

### Spatial and metadata ownership

`spatial/footprints/capture_geometry.py` owns bounded GPS-to-GeoJSON point/path construction,
derived footprints, and assignment-ready point extraction. Capture, live-boundary, and
public-COG adapters serialize their distinct records while reusing the GeoJSON-ordered
coordinate-bounds primitive from `common.values.planar_polygon`. `spatial_record_candidates.py`
separately owns stable spatial asset IDs and projection of capture geometry plus block evidence
into dataset-facing records. Intake analysis, regrouping, extracted-metadata assembly, and
spatial reclassification import those direct owners.

`gps_evidence/summary.py` owns source-neutral file-level parsed state and one typed
sidecar/embedded set-evidence projection that reuses a source-record selection for report
summaries, ordered points, and altitude provenance. `gps_evidence/embedded.py` retains complete
bounded point-list serialization, while `gps_evidence/sidecar.py` retains format-specific
parsing and its separate 500-point sampling policy.

`single_block_source_grouping_policy.py` owns shared readiness/source/block eligibility, stable
group identity and lineage schema, merged spatial-assignment policy, and one typed projection
selector for the exact sorted or unsorted group path and `grouped_for` label.
`single_block_source_grouping.py` owns the distinct unsorted and sorted record projections and
selects that shared identity policy directly. The redundant former sorted grouping module and
projection-specific identity functions are absent rather than retained as forwarding surfaces.

`geojson_polygon_geometry` is the direct PostGIS GeoJSON decoder shared by live boundary
consumers and explicit archive exporters. It validates coordinate pairs once, preserves full
polygon ring groups for KMZ rendering, projects exterior rings for block lookup, recurses
through GeometryCollections, and rejects unsupported geometry types instead of silently
dropping a boundary.

Spatial evidence follows direct production owners within that sequence.
`spatial_boundary_source` and `postgis_reference` load typed current rows directly into
separate physical-vineyard-block and UgCS-mission-envelope namespaces. Names never establish
the category. `spatial_kml` retains the same explicit taxonomy only for KML/KMZ archive import
and parser tests. Direct files and KMZ member streams share one ElementTree parse and
malformed-document boundary. `ingestion.spatial.footprints.points` selects safe contiguous GPS
segments using the repository unit-selected Haversine owner also consumed by sorter geometry.
`ingestion.spatial.footprints.geometry` constructs and serializes their convex rings while
preserving typed field/route evidence for disconnected-segment retention.
`ingestion.spatial.footprints.boundary_geometry` measures explicitly typed boundary coverage
and field adjacency, and `ingestion.spatial.footprints.boundary_fit` composes
category-separated schema-version-three results into the stable report and best-match policy.
Spatial-record assembly imports footprint geometry directly rather than routing it through the
fit-report owner.

Local embedded GPS extraction owns its requested ExifTool fields and CSV normalization in
`gps_evidence.embedded_local`. Its single-file and batch APIs retain subprocess injection.
`ingestion/gps/` owns the shared ExifTool and sidecar text parsers, coordinate validation,
point sampling, and altitude values and summaries (`altitude_samples.py` and
`altitude_summaries.py`). Like `contracts/`, it imports no other ingestion package, and the
same test guards it.

### Artifacts, commands, and processing owners

`dagster/reports/stage_outputs.py` owns the detached report-path and summary projection shared
by production and standalone materializations, specialized sorted report assets, parallel
report merges, and file-backed report reconstruction without importing Dagster.
`dagster/reports/stage_metadata.py` owns the common path, summary, and preview metadata shared
by production, standalone, sorted-parallel, and unsorted-parallel materializations. Parallel
merge owners retain their specialized metadata and full report outputs.
`storage/report_artifacts.py` owns local/S3 location normalization, stable local JSON
persistence, remote dispatch, and best-effort optional-cache behavior.
`storage/s3_report_artifacts.py` owns S3 JSON transfer, same-parent batch downloads, final
report publication, endpoint selection, and bounded AWS CLI retries. Review-action,
mismatch-correction, and parallel report publishers import that transport directly instead of
routing publication through the generic IO owner. File-backed ingestion report, approval,
manifest, and summary consumers use repository-wide `common.io.json_helpers.load_json_object`,
so every local workflow rejects a non-object document at the same boundary before applying
report-specific policy. Its non-copying `mapping_or_empty` adapter owns tolerant nested-object
traversal for ingestion reports, all five Dagster previews, sensor-event projection, reviewed
split planning, capture grouping, and local-archive Compose state. Those callers retain their
report text, event identity, split-policy, and service-health decisions. Review-action report
and split-set mutation also reuse the owner's JSON-round-trip object clone rather than
retaining map-only cloning or mapping surfaces. The Dagster and sensor images plus the failure
runtime image and local-archive bundle stage this direct dependency. Repository-wide
`common.s3.cli` owns AWS executable/endpoint selection, captured text and byte execution,
object-shaped JSON validation, and paginated raw-object listing shared by map, GIS, sorter, and
storage workflows. Sorted sidecar loading retains maximum-size and decode policy while reusing
that byte runner. Sorted-mismatch corrections pass their bounded CLI timeout options through
the listing owner while retaining local mutation and verification policy. Map scanner and
intake owners retain source-specific placeholder filtering, while `s3_media_objects.py` owns
the normalized object and listing contracts shared by sorted and unsorted ingestion.

The map-ingestion CLI keeps process composition separate from command-family details.
`cli_parser.py` preserves the stable global flags and command order while composing parser
builders from the direct dataset, catalog-report, reference, sorted-media, unsorted-intake,
intake-workflow, and derivative command owners. `cli_report_parser.py` owns parser creation
plus the required input-report path shared by eight prepared-report commands. Their direct
command owners retain all command-specific options and ordering. `cli_dataset_commands.py` owns
dataset lifecycle and catalog search, while `cli_catalog_report_commands.py` owns sorted
ingestion plus report-driven registration and publication. The reference owner keeps live-only
boundary, sensor, and complete GIS archive loaders separate from dataset catalog operations.
`cli_sorted_media_commands.py` owns S3 scan and metadata-report acquisition.
`cli_unsorted_intake_commands.py` owns unsorted report acquisition.
`cli_intake_workflow_commands.py` owns transformations of prepared intake reports. All seven
owners provide thin request adapters consumed by `cli_commands.py` in its established early,
live-source, catalog, and post-catalog phases. `cli_output.py` owns the shared full-payload
versus summary-only JSON result policy. The thin `cli.py` process owner delegates canonical
sorted pretty JSON stdout rendering to `common.io.json_helpers` while retaining parser dispatch
and exit policy. `media_inspection_options.py` owns the embedded-GPS, cache, and extractor
fields shared by the sorted and unsorted report contracts, along with their common CLI
registration and Dagster/namespace translation.

Direct-ODM and I360 one-container transfer stages share a 12-hour Job assembly through
`kubernetes_rclone_container.py`. Source-download owners retain their own workspace lifecycle,
cache policy, include patterns, required source type, names, labels, resources, paths, PVCs,
validation, and scheduling. Shared transfer mechanics do not authorize a workspace reset. The
multi-container full-resolution COG stage continues to compose the generic manifest owner
directly.

Shared Kubernetes batch mechanics have direct owners: `kubernetes_job_identity.py` owns bounded
names, slugs, and stage labels. `kubernetes_job_manifest.py` owns the generic `batch/v1`
envelope, resource requirements, and volume-mount fragments. `kubernetes_rclone_container.py`
owns the rclone image, secret, generated configuration volume/mount, S3 bootstrap contract,
filtered source-download lifecycle, and default low-resource profile shared by I360 publish,
direct-ODM workspace upload, and full-resolution COG publication containers. Download owners
retain their source-type filters and larger stage-specific reservations. Each source download
writes an rclone progress line each minute and one at its end. `kubectl_batch_api.py` adapts
`common.io.kubectl` Job reads and creates to the minimal Batch read/create interface. It maps
NotFound, AlreadyExists, and other command failures to status values. The ODM retry and
diagnostic commands use it. `odm/direct/batch_job_support.py` owns the direct-ODM namespace,
scratch-PVC contract, node placement, and processor/retry names. Each stage Job avoids the
nodes in the `dagster-runs` exclusion profile and prefers `us-west`. There one reader read the
West CephFS scratch claim four times faster than in `us-east`.
`odm/direct/batch_process_job.py` owns the high-resource ODM processor manifest, while
`odm/direct/batch_transfer_jobs.py` owns one stage-parameterized name and Job surface for
low-resource source download and workspace publication. `odm/direct/batch_context.py` owns the
read-only batch context and `DirectOdmTransition`, the one transition type that every state
owner and the recovery journals advance. `odm/direct/batch_transitions.py` owns queued,
source-download, and ODM processor advancement. `odm/direct/batch_publication.py` owns the
later workspace-upload and COG state registry plus observation policy.
`odm/direct/batch_kubernetes.py` owns create/delete/observe transport, typed persisted-stage
Job identity resolution, canonical namespace fallback, and identity persistence shared by
ordinary transitions, publication, and retries. Retry replacement probes retain direct
observation of the rendered replacement identity before it becomes durable.
`odm/direct/batch_publication_retries.py` owns bounded automatic publication retry policy,
deletion, and replacement decisions, while `odm/direct/batch_registration.py` owns public COG
evidence persistence and catalog registration. `odm/sorted/publication.py` owns the shared HTTP
reachability, range-read, TiTiler metadata, and GDAL spatial-evidence policy used by that state
machine and selected-set registration. `odm/direct/batch_process_scripts.py` owns the ordinary
full-workspace processor invocation and dispatches explicitly selected recovery strategies.
`odm/direct/gdal_preflight.py` owns the GDAL capability check shared by every processor path.
`odm/direct/source_reads.py` reads the source images with eight parallel readers in the two
hash passes of the metadata and local ODM stages. It also writes their progress lines.
`odm/direct/orthophoto_recovery.py` validates measured settings and selects the approved
strategy. `odm/direct/orthophoto_sequential.py` renders one aligned band at a time.
`odm/direct/orthophoto_tiled.py` owns OBJ mesh partitioning plus tiled band rendering.
`odm/direct/orthophoto_bands.py` owns what both strategies share: the band table, the
`odm_orthophoto` command and its GeoTIFF options, and the four-band assembly and check.
`odm/direct/fullres_cog_jobs.py` owns the later orthophoto download, GDAL conversion, and
verified COG upload. I360 source download and verified publication share one
stage-parameterized name and Job owner in `i360_stitch_transfer_jobs.py` while retaining their
distinct containers and labels. The GPU-scheduled Media SDK stage belongs to
`i360_stitch_process_job.py`. `i360_stitch_job_support.py` owns only their shared derivative
validation, workspace, PVC, and naming contracts. `i360_stitch_runner.py` owns complete
manifest construction and serial execution with private selection, summaries, and validated Job
records. It invokes source transfer, processing, and publication in order after admission.
`derivative_planning.py` owns complete derivative reports with private source facts, product
rules, and I360 processing contracts. `i360_media_sdk_adapter.py` owns complete CLI admission,
environment defaults, source probing, private sizing and model policy, command construction,
and execution. Its stitch vocabulary drives both parser choices and SDK names.
`i360_metadata_attachment_contracts.py` owns typed source/stabilization inputs, schema markers,
source validation, and telemetry summaries. `i360_metadata_attachment_encoder.py` owns
deterministic gzip+base64 payload construction, while `i360_metadata_attachment_decoder.py`
owns attachment integrity checks and exact XMP readback parity. `i360_metadata_attachment.py`
retains command orchestration while using the repository file-digest and JSON document owners.
The generated processor imports the decoder directly, and the MediaSDK image packages every
direct dependency, including `common.io.file_hashes` and `common.io.json_helpers`. The
generated processor script emits only options consumed by this active contract. Derivative
reports retain set eligibility, source identity, report metadata, events, and summaries.
`common.values.text_values` owns surrounding and internal whitespace collapse shared by GIS,
dashboard, and map sensor/reference adapters. Present optional conversion, optional stripped
text, strict nonempty provider strings, and first-seen stripped-text deduplication shared by
catalog, S3 inventory, spatial, metadata, review/publish, and upload-watcher adapters.
Lowercase ASCII alphanumeric keys shared by GPS headers, altitude tags/labels, and
capture-source alias matching, and false-like report text, lowercase ASCII identifier slugs,
and Markdown report-cell escaping shared by map dataset identity, lineage, split-planning, and
mismatch artifacts. Map and sorter callers retain placeholder, field-selection, format-parsing,
source-classification, fallback, stable-ID length, and report policy.
`common.values.summary_values` owns string coercion, counting, and lexical key order shared by
map report summaries and dashboard evidence. The Dagster image stages that direct dependency.
`common.values.numeric_values` owns finite-float, exact-integer, invalid-as-default, loose
non-negative, zero-clamping positive, and guarded one-decimal percentage normalization shared
by bounded sensor-history reconstruction, dashboard source adapters, altitude and I360 count
projections, sorter persisted assignment versions, direct-ODM inventory facts, split planning,
mismatch artifacts, and spatial analysis. Those consumers retain raw conversion diagnostics,
resource tiers, report decisions, refresh policy, and unavailable-total rendering. The Dagster,
sensor-ingestion, and sorter images stage the direct owner.

`storage/object_grouping.py` owns relative-parent normalization, key grouping, and the newest
modified time shared by sorted reports, scanners, sorted-set validation, and unsorted grouping.
`filename_metadata.py` owns capture-token parsing, date/timestamp rendering, and stable
report-file ordering for scanners, review tables, and split-candidate planning.
`report_sets.py` owns normalized report source, set, path, and explicit-or-derived filename
accessors. Combination and duplicate-lineage reconciliation share that filename projection. It
also owns the capture source resolved across extracted, path, and sorting-candidate projections
and the set reference that names cross-set candidate members, so route continuation, set
relation, and quality-flag detection read one identity rule. `metadata_report_files.py` owns
common scanned-file records and one parent/stem/extension lookup primitive shared by the
explicit media-to-sidecar and sidecar-to-media relationships. `sorted_split_candidate_plan.py`
owns the private typed media/sidecar inventory, capture-point grouping, section-path
resolution, assignment-gap evidence, route and combination safety gates, status selection,
lineage markers, and the stable review plan. `sorting/metadata_report/merge.py` owns partial
file/set deduplication and the ordered cross-set spatial, combination, grouping, sibling-split,
and duplicate-lineage reconciliation pipeline. It owns the final source envelope and private
aggregate file/set summaries. Separate lazy views retain files and set records from one-shot
partial iterables.

## I360 operator stages

Run these helpers from the repository root. The
[architecture](ARCHITECTURE.md#execution-recovery-and-failure-boundaries) describes the stage
and workspace boundaries.

Build the I360 MediaSDK processor image separately when applying generated panorama stitch
Jobs:

```bash
eval "$(TAG=i360-mediasdk bash map/scripts/build_i360_media_sdk_image_in_k8s.sh)"
```

The `i360-stitch-jobs --apply` operator path creates source download, MediaSDK processing, and
publication Jobs serially. Each stage shares a batch-isolated CephFS workspace, but only the
middle stage reserves a GPU. `kubectl create` rejects an already-used batch instead of reusing
a completed Job. An optional `--transfer-node` host pin applies only to the two CephFS transfer
stages when a worker has a transient volume-mount failure. `--scratch-claim` may select one
existing alternate RWX claim for all three stages during a storage-volume recovery. It never
mixes transfer and GPU workspaces.
