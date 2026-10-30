# Ingestion

Keep media intake, classification, sorting, spatial assignment, and review workflows here.
Dagster orchestration lives in `dagster/`. Sensor HTTP intake lives in `sensors/`. The map
application and its frontend remain in `map/` at the repository root.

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
bash ingestion/trigger_sort_unsorted_job.sh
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

`capture_area_partitions.plan_capture_area_partitions` drafts separate products for survey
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

`metadata_match_projection.project_metadata_matches` reads matching summaries from complete
sorted or unsorted metadata reports. It supports the maintained writer's two-space JSON format.
It retains all set records, source paths, grouping members, GPS geometry, and matching
summaries. It skips heavy per-image fields. Retained values have an 8 MiB default limit.

The reader checks retained values and record framing. It does not validate omitted JSON values.
Callers must verify the report identity, transport length, and declared set count. An S3
section read must preserve the complete primary set array and its enclosing report suffix.
Retain its object identity and exact byte range. A projection of a current report object does
not prove that its source inventory is current.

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

`survey_area_planning.build_survey_area_plan` prepares one Big product from qualified same-day
image families. Supply physical source identities, complete native-header summaries, a boundary
snapshot digest and a processing revision. At least one physical field must have strictly above
95% measured union coverage. Individual percentages cannot replace that union.

The planner uses the existing family and native approval gates for one or several captures.
Each source, selection, boundary or processing change creates a separate product ID and object
prefix. A repeated discovery of identical inputs retains the same version. Physical source
identities remain in the product lineage. Persist the plan and write `header_review_json` as
exact UTF-8 bytes at its digest-named URI. Keep its byte encoding and omit an added newline.
The serialized direct-ODM tick also calls `survey_area_pipeline.advance_survey_areas`.
Activation requires `<report_root>/survey-area-policy.json`. Use `schema_version: 1`,
`enabled: true`, `approved_by`, `bucket: ihv-cenic` and `processing_revision: v1`. An optional
`seed_prefixes` list starts historical discovery at known physical captures. Delimiter-based
scans also discover later captures under the sorted and unsorted M3M roots.

Source inventories must remain unchanged for two hours. Native checks resume in bounded batches
across ticks. A pending capture holds its date until qualification finishes. Incomplete,
conflicting or incompatible captures remain held. Clear contiguous contributions can proceed on
other dates. The worker counts geometric overlap once and selects whole image families.
Repeated area visits remain held for attempt review. The clear-case policy also holds pairs
when at least 80% of the smaller route contribution overlaps. This screen identifies ambiguity.
It does not classify an abort or restart. Each multipart source retains its own conditional
part metadata. The clear-case path supports one or two upload parts. Larger layouts remain held
for review. Native preflight reconstructs each full-file digest before processing.

The separate `survey-areas/state.json` journal preserves admissions and execution progress.
Digest-bound admission files remain immutable. Existing physical source records are reused.
Missing physical sources receive separate records before processing. Each new product uses the
ordinary download, ODM, retry, geometry and publication owners. A new survey must pass the
existing 99% valid-pixel screen for at least one declared physical field. A partial route keeps
its partial label. Completion also requires the exact public STAC item and a visible map tile.
Previous products and their objects remain available. Map controls show each new survey
revision. Activation and historical backfill results are tracked in the Map TODO.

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

`retry_direct_odm_batch.py`: requeues one explicitly selected failed direct-ODM processor. The
requeue uses a fresh Job name, preserved failed-job evidence, and a durable batch-manifest
audit. CephFS retries use the retained workspace; node-local retries download sources again.
Run it with `PYTHONPATH=mcp/src ./.venv/bin/python -m ingestion.retry_direct_odm_batch`. For a
legacy failed entry, run the same command with `--preflight-only` and a new `--retry-token`.
This submits a low-resource orientation metadata Job while the entry remains failed. Review the
successful Job and its orientation report before using the same token for the processor retry.
Node-local entries use a fresh download in the preflight Job and save the review and cache
under a token-specific path on the shared scratch claim. A later retry downloads the sources
again and checks their bytes against that cache. After a node eviction, use a new token and
`--exclude-node HOSTNAME` with `--preflight-only` to keep the replacement metadata Job off that
node. The audit records the exclusion.

`direct_odm_preflight_retries` owns preflight submissions that preserve approval bytes.
`direct_odm_batch_retries` owns processor submission and approval mutation.
`direct_odm_batch_diagnostics` owns isolated diagnostic submission with unchanged approval
bytes. All three use `direct_odm_retry_policy` for exact manifest selection, failed-stage
identity, retry history, and label formatting.

## Sensor schema deployment

The sensor API and Influx backfill check existing columns without schema changes. Their checks
use bounded database waits. Initialize a new destination before starting either process.

`map/scripts/deploy_map_stack.sh` runs a Job from `sensors/k8s/sensor-schema-migration.yaml`
before applying the sensor Deployment. The Job and API use the same pinned image. A failed Job
stops deployment and remains available for inspection. The Job has an eleven-minute deadline
and no automatic retry.

The migration holds one session advisory lock. Another migration fails before it can acquire
table locks. DDL commits before statistics refresh starts. DDL statements have a thirty-second
limit and a one-second lock wait. Statistics refresh has a five-minute limit. The migration
always closes its connection to release the advisory lock.

If statistics refresh fails, the schema changes remain committed. Inspect the failed Job before
running a replacement. A retry reapplies the additive schema and refreshes statistics. API Pods
only run `ingestion.sensors.check_schema` during startup. They do not run DDL or `ANALYZE`.

The migration Job now derives its database session name from its Pod UID. The operator-side
`k8s.sensor_migration_abort` monitor checks committed ingestion writes during a migration. A
failed write suspends the identified Job with UID and resource-version checks, terminates only
that Pod's sessions in the selected database, and verifies process exit and write recovery. The
Job stays suspended for inspection. Observation timeout alone does not restart or replace it.
Callers must retain the created Job and Pod identities and use the same target database for
session termination and the write probe. The monitor rejects unrecorded Pods owned by the Job
before cancellation or completion. Callbacks must set connection, request, and query deadlines.

The isolated cluster abort rehearsal passed. An injected table lock caused an HTTP 500. The
monitor suspended the Job, stopped its tagged database session, and verified committed recovery
writes. The first recovery write took 156 ms. Both production API replicas stayed ready with an
unchanged deployment during that rehearsal. Deployment-runner integration and production
rollout are now verified. Evidence:
`/tmp/ihv-sensor-migration-abort-20260915/cluster-v2/verified.json`.

The deployment command now calls `k8s.sensor_migration_deploy`. Set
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
