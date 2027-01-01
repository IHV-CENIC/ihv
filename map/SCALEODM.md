# Canonical ODM processing and ScaleODM reference

The direct GPU OpenDroneMap (ODM) Jobs are the canonical production path for map orthomosaics
and downstream vegetation-index products. That path completed the selected H4, Ca, and F M3M
datasets through full-resolution COG publication, STAC registration, and TiTiler verification.

The separate ScaleODM API/Argo deployment remains only as historical operational evidence. It
is not a map-ingestion integration or production route. The repository no longer exposes a
ScaleODM HTTP client, submission CLI, or Dagster submission stage. Do not change its Helm
release, RBAC, or Secrets from this repository unless an explicit future decision reopens that
work. The API must remain private because the upstream service has no authentication.

## Paused ScaleODM state

This project uses the existing ScaleODM 0.2.0 deployment in the `scaleodm` namespace. Do not
target `ihv-cenic` for this workload. The service remains a ClusterIP. Run its operator check
inside Kubernetes:

```bash
kubectl -n scaleodm run scaleodm-info-check --rm -i --restart=Never \
  --image=curlimages/curl:8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13 \
  -- http://scaleodm:31100/info
```

The upstream NRP deployment contract is tracked at
<https://gitlab.nrp-nautilus.io/nrp/scaleodm/> and mirrored in
`map/k8s/scaleodm-values.scaleodm-existing-argo.yaml`. It reuses the existing Argo controller
and namespace-local external DB/S3 credentials. The published `0.7.2` chart consumes the
prepared `scaleodm-secrets` runtime Secret. The currently running `0.2.0` API continues to
consume the legacy Secret names.

The namespace uses `scaleodm-s3-creds` for worker credentials and the in-cluster Ceph endpoint.
Keep credential values out of reports and source control. The checked-in
`scaleodm-workflowtaskresults-rbac.yaml` records the missing minimum Argo executor permission.
Do not apply it as part of normal map work. Endpoint and region configuration remain
deployment-owned. Current map jobs do not submit tasks or accept `MAP_SCALEODM_S3_*` overrides.

The ScaleODM API path remains paused for three reasons:

- Its `argo-odm` service account cannot create or patch `workflowtaskresults`.
- Its worker S3 credentials previously failed with `InvalidAccessKeyId`.
- Its 0.2.0 workflow builder cannot express the GPU scheduling contract of the direct path.

A ScaleODM Helm-release owner must correct and verify those upstream concerns before anyone
considers a new API task. Preserve this evidence for later. Do not work around it by copying
credentials or modifying Helm-managed resources from this repository.

## Canonical direct ODM path

The Job of `map/k8s/scaleodm-direct-odm-job/` runs the full-quality GPU ODM processor directly
in the `scaleodm` namespace. It downloads the selected sorted prefix with an explicit Ceph S3
endpoint and uploads products below that prefix's `derivatives/odm/` directory. It bypasses the
ScaleODM API/Argo wrapper, so it does not create a ScaleODM task record.

The direct Job requests `nvidia.com/gpu: 1` and selects nodes with
`feature.node.kubernetes.io/pci-10de.present=true`. It uses the official
`opendronemap/odm:3.6.2-gpu` image and passes `--feature-type sift`. The cluster must have the
NVIDIA device plugin installed. The current ScaleODM 0.2.0 workflow builder still hardcodes
`node-type: cpu` and does not expose a GPU resource limit, so changing only
`SCALEODM_ODM_IMAGE` would not enable CUDA for API-created workflows.

### Direct CPU processor recovery

The `ihv-cenic` size-tiered CPU direct-ODM processor is separate from the GPU reference Job
above. It pins the `ihv-odm` image, ODM 3.6.2 with our patches and pose scripts, by digest
instead of using a floating `latest` tag. It preflights `gdalbuildvrt`, `gdal_translate`, and
`gdalinfo` before it reserves time for a costly render. This detects toolchain drift before
mesh rendering finishes.

New node-local CPU processor manifests stream logs to the shared scratch claim at
`local-process-logs/<job-name>/local-process.log`. Use that file to diagnose a failed Job whose
Pod or local checkpoint is gone. A processor Job built before this change has no such log.

### Staged CPU processor

An approved multispectral entry with `workspace_mode: cephfs_staged` runs its processor as four
Jobs on the West scratch claim, one after another: `sparse` (dataset, opensfm, and the pose
recipe), `depthmaps` (the OpenMVS depth maps), `dense` (their fusion, odm_filterpoints, and the
geometry guard), and `products` (odm_meshing to the report). The split of the depth maps from
their fusion is the `IHV_OPENMVS_PHASE` edit of the `ihv-odm` image
([edits](../ingestion/odm/image/README.md#edits)). The `depthmaps` and `dense` Jobs stop at
once on an image without it. Each Job reserves only the CPU and memory of its own stage. The
memory is a continuous function of the processed file count: a line over the measured peaks of
that stage, held at a plateau for `sparse` and `depthmaps` and under a flatter second line for
`products`, plus 20%, rounded up to 4 GiB, and kept between a floor and a cap
(`direct_odm_stage_profile` in `ingestion/odm/direct/batch_profiles.py`). The batch tick
submits the next stage when a stage Job succeeds. `execution.odm_stage` names the current
stage. A failed stage keeps the workspace, and the targeted retry below runs that stage again.
A stage Job that ends with an OOM kill keeps exit code 137 in its Failed condition, through a
Pod failure policy, and its retry asks for half more memory, up to the cap of the stage. The
sparse Job writes the reflectance factor file before ODM undistorts the photos and checks its
stamp after ODM. Each later Job reads the undistorted images, so it checks the factor file and
the stamp before ODM and stops with exit 93 when they do not match. The measurements and the
design are in `tmp/tasks/map/odm-stage-split-1223/README.md`.

With the pose recipe, the sparse Job runs every pass and the pose gate, both triangulation
passes of an oblique set included, and then writes `odm_sfm_algorithm`. The later Jobs read
that file and need no heading check. The source checks of each Job need the photo list from
before the heading turn, so the Job first puts `images.tags.json` back as `images.json`. A
later Job keeps the turned list as `images.turned.json` meanwhile and gives it back to ODM
after the home-shot step.

`MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE` in the run launcher of
`ingestion/deploy/dagster/k8s/dagster.yaml` sets the mode of each new multispectral approval
whose set record names none. Its value is `node_local`, the default, or `cephfs_staged`. RGB
sets stay `node_local`. An entry that is already approved keeps its mode. We set
`cephfs_staged` after a staged trial passes through Dagster.

### Claim workspace cleanup

The workspace upload of a claim entry (`cephfs` or `cephfs_staged`) copies the outputs to S3
and keeps the folder on the claim. A run whose publication fails can resume there. When the
entry reaches `completed`, with a verified public COG and one catalog record, the batch tick
submits a cleanup Job, `map-cleanup-<dataset>`, with 1 CPU and 2 GiB on the West claim. The Job
removes only `/workspace/odm-<dataset slug>`. It refuses a symbolic link, a path that resolves
elsewhere, and a path that is not a folder, with exit code 4. It then runs a read-only
`rclone check --one-way --size-only` of each file that the upload copies against the upload
prefix. A file that S3 lacks or holds at another size, or a folder with no output file, keeps
the folder with exit code 3 and sets `workspace_upload_mismatch` on the execution. The Job
never writes to or deletes from S3.

`execution.workspace_cleanup` records the steps. After a removal it holds the folder, its bytes
and files, the count of checked files, and the time, from the termination message of the Job. A
failure without exit code 3 or 4 tries again, up to three Jobs. `keep_workspace: true` on an
entry keeps its folder, also when we set it after the entry is complete and before the Job
starts. A failed or unfinished entry keeps its workspace for a resume. Node-local entries have
no claim workspace.

### Retry a failed processor

When the previous Pod and checkpoint are gone, run a private diagnostic only after its matching
metadata preflight succeeds. The diagnostic owner keeps the approval entry failed and sends
processor output to
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/direct-odm-diagnostics/` under its own Job
name. It never writes to the source set's public derivative prefix.

```bash
./.venv/bin/python -m ingestion.odm.direct.diagnose_batch \
  --manifest <reviewed-approval-snapshot> \
  --report-root <audit-directory> \
  --dataset-id <failed-dataset-id> \
  --retry-token <successful-metadata-preflight-token> \
  --reason <diagnostic-purpose>
```

Review the terminal Job, its shared log, and its private output before choosing a retry. An
ordinary processor failure uploads a private checkpoint; abrupt Pod loss can leave only the
shared log. Keep the reviewed approval snapshot and submission audit with the result.

After we establish a concrete processor-only remedy, use the durable targeted retry owner. Do
not clone a Job by hand. The retry owner requires the exact failed dataset, a unique retry
token, and the observed cause. It creates a distinct Job and retains the logs from the failed
Job. It reuses the existing CephFS workspace. It records both the replacement and audit in the
approval manifest/report directory:

```bash
./.venv/bin/python -m ingestion.odm.direct.retry_batch \
  --manifest ~/mnt/map-dagster-reports/direct-odm-batch-approval.json \
  --report-root ~/mnt/map-dagster-reports \
  --dataset-id <failed-dataset-id> \
  --retry-token <unique-remedy-token> \
  --reason <observed-cause-and-remedy>
```

The Dagster job `map_direct_odm_retry_job` runs the same retry owner, and we launch retries
with it. Its config takes `dataset_id`, `retry_token`, and `reason`. It also takes the recipe
choices `heading_offset`, `reviewed_heading_check`, and `accept_heading_scatter`, which the
entry takes before the retry. The retry history and the audit record them. After a review stop
of the heading check, `reviewed_heading_check` names the check record that the stop left in the
workspace: `odm_heading_check.json` or `odm_heading_check_triangulation.json`. The sparse retry
then gives each flight the offset of that record with no new measurement, and runs the
triangulation pass and the pose gate. A workspace without that record stops the retry before
any change.

```yaml
ops:
  retry_direct_odm_entry:
    config:
      dataset_id: <failed-dataset-id>
      retry_token: <unique-remedy-token>
      reason: <observed-cause-and-remedy>
      reviewed_heading_check: odm_heading_check_triangulation.json
      accept_heading_scatter: true
```

This is intentionally not an automatic direct-ODM retry: expensive processors must have a root
cause and remedy that we select. The normal batch tick observes the replacement Job and then
advances it to workspace upload, COG publication, and registration after success.
`direct/batch_entry` owns terminal-state handling plus deterministic plan persistence.
`direct/batch_context` owns the read-only batch context and `DirectOdmTransition`, the one
transition type that every state owner advances. `direct/batch_transitions` owns queued,
source-download, and ODM processor advancement. `direct/batch_publication` owns the later
workspace-upload and COG state registry plus observation policy. `direct/batch_kubernetes`
resolves persisted stage identity, deterministic legacy fallbacks, canonical namespaces, and
normalized Job state for those submitted-state handlers. Bounded automatic publication retries
belong to `direct/batch_publication_retries`. Their rendered replacement probes remain direct
until the new identity is durable. Public COG evidence persistence and catalog registration
belong to `direct/batch_registration`. Shared HTTP range, TiTiler, and spatial COG evidence
comes directly from `sorted/publication`.

### Rerun a published set

The rerun owner runs a published set again with the current recipe. The new map goes beside the
published one, and the public record changes only after its review. We launch two Dagster jobs
for this, so each rerun goes through the same production path as the batch. The command line
stays as a fallback for a recovery. Nothing in this path deletes an object or sends an S3
delete.

`map_direct_odm_rerun_job` adds one rerun entry for each request of its run config. Each
request names `dataset_id`, `run_token`, and `reason`. The entry has the ID
`<source-dataset-id>-<token>`, a fresh approval, and a queued execution. The batch tick then
runs it like any entry. Its Jobs take new names from the new ID.

The job reads the set where it is now, not where its old entry read it. The catalog source
record of `dataset_id` names the current folder of the set. The job finds that record by its
ID, or by the folder of the old entry, such as a December 12 entry below
`IHV_UPLOAD/_sorted_data/BLOCKS/`. The folder must be one folder below `IHV/SORTED/`. The
metadata report then gives the set record at that folder: its file count, size, class, and
review state. So the rerun downloads and checks the files that are in the folder now. The entry
keeps the capture identity of the source record, and it takes the fields of a new approval. It
copies no field of the old entry, such as a count, a recovery strategy, or a memory setting.
`workspace_mode` takes the default of a new approval, `node_local` for a multispectral set. A
multispectral set takes the four-band selection with the count of its band TIFFs in the
report's file rows, so each RGB JPG stays at the source
([capture eligibility](ODM_QUALITY.md#capture-eligibility)).

The rerun also needs one published ODM map of the set in the catalog: a `derived-odm-` record
with `derived_from` equal to the source and no `odm_run`. Its COG must answer. The entry keeps
that map in `published_map`. A map can keep an older ID than the one that the current plan
gives the set. The Ca+Cb+Cc set of May 29 is one, with the map `derived-odm-202605291431-007`.
A source can also have an alternate map, `<map-id>-alternate`, such as the map of E 2025-12-13
`_001` in the folder that ends in " E". Maps with the same sources share one run, our decision
of December 23. So the rerun replaces the map and its alternate, and the entry lists the
alternate in `published_map.alternate_maps`. The rerun outputs go below
`derivatives/odm-<token>/` of the published folder of the set: the COG, the ODM project, and
the checkpoints. Its product has the ID `<published-map-id>-<token>` and registers unlisted, so
the map keeps the published record.

A request names `map_id` in place of `dataset_id` to rerun a map of several sets, such as the
Cd 2025-12-17 map of four flights. The job reads each set of the map's `derived_from` in the
sorted folder that holds it now, as above, and the entry downloads each set into one ODM run. A
set that is not in a sorted folder stops the request. So a set below `IHV_UPLOAD/_unsorted/` is
sorted first. The sets must have one capture date and the four-band selection. No report lists
the group, so the entry keeps a set record of it in `group_set_record`, and the batch tick
plans the entry from that record. The group takes the block or route of the map. The entry has
the ID `<source_set_id of the map>-<token>`. It writes below `derivatives/odm-<token>/` of the
map's published folder. Each other map with the same sets, such as the second Big 2 map of
2026-05-27, goes in `published_map.alternate_maps`, and the promotion supersedes it too.

A request may also set `pose_recipe`, `keep_workspace`, `allow_oblique`, `heading_offset`,
`accept_heading_scatter`, `metadata_report`, `workspace_mode`, `odm_mesh_size`,
`reuse_workspace_of`, and `auto_promote`. `allow_oblique` admits a set with photos more than 10
degrees off nadir. An entry admits them by default since December 24, and
`allow_oblique: false` holds them. `heading_offset` replaces the measured heading offset of the
pose recipe. `accept_heading_scatter` passes the scatter tests of the pose recipe for a rerun
whose map we review first, so it refuses `auto_promote`. `workspace_mode` takes `node_local` or
`cephfs_staged`. A staged trial can run beside a plain rerun of the same set under another
token, without `auto_promote`.

`odm_mesh_size` sets the vertex count of the ODM 2.5D mesh. An entry without it gets 1,000,000
vertices, five times the ODM default of 200,000. In five sets the finer mesh never covered less
ground and was a little better at the worst spots. Its products stage took up to 2.2 times as
long with the same memory. `reuse_workspace_of` names a completed run of the same set, such as
an earlier rerun. The rerun then starts at the products stage from the workspace that the run
uploaded, and keeps its poses, its dense cloud, and its panel factors. It takes the pose
choices of that run and runs as `cephfs_staged` stage Jobs. Its download Job fetches the
photos, then copies the upload back without the orthophoto, the textures, and the depth maps.
It rewrites the old workspace path in `opensfm/image_list.txt`, and checks the files that the
products stage reads. The batch tick skips the metadata Job, because the restored workspace
holds the metadata records of that run. The rerun refuses a run that is not completed, a run of
another set, a run with an older metadata preflight, a set whose photo fields changed since the
run, and a request that also sets a pose choice or `node_local`. So a mesh comparison changes
only the mesh:

```yaml
- dataset_id: <source-dataset-id>
  run_token: <token>
  reason: <why-we-rerun>
  odm_mesh_size: 200000
  reuse_workspace_of: <dataset-id-of-a-completed-run>
```

The job config takes `metadata_report`, `store_kind`, and `store_root` too. They default to the
report of the batch, `/var/lib/map-ingestion/reports/sorted-media-metadata-report.json`, and
the live catalog.

```yaml
ops:
  add_direct_odm_reruns:
    config:
      approved_by: <name>
      requests:
        - dataset_id: <source-dataset-id>
          run_token: <token>
          reason: <why-we-rerun>
          auto_promote: true
```

The job refuses a request for an entry that is still in flight, a used ID or output folder, a
rerun of a rerun, or a bad field. The source entry must be completed or failed, or missing. It
also refuses a set with no sorted folder now, a set split over more folders, a set with no
record or more records in the report, a set that the report does not show ready, a joint set,
and a set with no published map or a second map that is not its alternate. A refused request
leaves the manifest as it was, and the other requests still go in. The run then fails, so we
see it. Its metadata lists each added entry, and each refusal with its reason. The audit goes
to `direct-odm-batch/rerun-audits/` and keeps the source record and the published map record.

The batch job, the rerun job, and the promote job all write the approval manifest. Each carries
the run tag `map/direct-odm-manifest`, and `tag_concurrency_limits` in the Dagster instance
settings admits one run with that tag at a time. The others wait in the queue. Each manifest
write is still atomic. The rerun and promote jobs also refuse to write while another tagged run
has started.

When a rerun entry with `auto_promote: true` is completed, the batch tick reads the quality
review `odm_orthophoto.quality-review.json` beside its COG. A `clean` review promotes the
rerun. A `flagged` review holds the entry as `held_flagged_review`, and an `error` review holds
it as `held_review_error`. A missing review, a review that does not read, or a COG that does
not answer yet waits for a later tick. A failure during the promotion marks the entry `failed`,
and we retry it with the promote job. The entry keeps the state in `promotion` and its evidence
in `promotion_evidence`, and the tick report lists it under `promotions`. The tick promotes
only while `MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED` is `true` in the run Pods. It is `true` since
December 24, after the map frontend that leaves out superseded items went live. While it is
off, the tick reports `auto_promote_disabled` and changes nothing. A rerun without
`auto_promote` waits for the promote job.

`map_direct_odm_promote_job` promotes one rerun after our review, such as a held entry. A
`flagged` review needs `accept_flagged: true`, and an `error` review stops it. The job records
the promotion on the entry, and it refuses an entry that is already promoted.

```yaml
ops:
  promote_direct_odm_rerun:
    config:
      dataset_id: <source-dataset-id>-<token>
      reason: <review-result>
      accept_flagged: true
```

A promotion lists the rerun record and marks it `supersedes`. The published record, its
alternate maps, and each other rerun of the set stay in the catalog, unlisted and marked
`superseded_by`. Their COGs stay in S3. Their STAC items move to the archive collection
`<collection>-superseded`, such as `ihv-derived-rasters-superseded`, with `superseded_by` and
`superseded_at`. The promotion first writes each archive copy and reads it back. Only then does
it switch the listings and remove the live items, and the catalog audit keeps each removed
item. A failed archive copy stops it before any listing changes. The map leaves out each item
with `superseded_by`, so the map frontend with that filter must be live before our first
promotion. The orthophoto review takes no unlisted map, and no rerun that we have not promoted,
as a reference.

A rerun meets the COG coverage review against the map that it replaces. The review measures the
old COG with the same code, grid, and boundaries, and each boundary needs the old fraction less
5% of it, or the floor of 90% when that is lower. So a rerun of a set that maps part of its
block passes at its old coverage, and a broken run at half of it still fails. When the review
cannot measure the old map, because it has no validity mask or no pixel area, the old map is
broken. Then the rerun replaces it with any coverage of each boundary (our decision of December
24). A first product keeps the floor. The report records both fractions. See
[the coverage screen](ODM_QUALITY.md#validation-and-limits).

`map_direct_odm_requeue_publication_job` sends entries that the coverage review failed back to
registration after we change the review. It sets each named entry from `failed` to
`awaiting_public_cog` when its coverage review report failed with the same reason. The next
batch tick then reads the public COG, the geometry, and the coverage again, and registers the
map. No ODM, upload, or COG Job runs again, and no object is deleted. The job refuses an entry
that failed for another reason, and fails the run when it refuses one.

```yaml
ops:
  requeue_direct_odm_publications:
    config:
      approved_by: <name>
      reason: <why>
      dataset_ids:
        - <source-dataset-id>-<token>
```

#### Command line fallback

`python -m ingestion.odm.direct.rerun_batch` does the same steps without Dagster, for a
recovery. Run it where the report claim, the S3 keys, Dagster, and the catalog settings are,
such as a copy of the Dagster run Pod. `add` takes the request fields as flags, such as
`--allow-oblique`, `--heading-offset DEG`, `--workspace-mode`, and `--auto-promote`.
`--odm-stage-memory-gib STAGE=GIB`, once for each stage, raises the memory of a stage Job. It
needs `--metadata-report`, and both commands take `--store-kind` and `--store-root` of the
catalog. It refuses while a tagged manifest run is queued or active. It checks again after its
atomic write and exits 3 when a run started meanwhile. Then we check the entry after that run
ends.

```bash
python -m ingestion.odm.direct.rerun_batch add \
  --manifest /var/lib/map-ingestion/reports/direct-odm-batch-approval.json \
  --report-root /var/lib/map-ingestion/reports \
  --metadata-report /var/lib/map-ingestion/reports/sorted-media-metadata-report.json \
  --dataset-id <source-dataset-id> \
  --run-token <token> \
  --approved-by <name> \
  --reason <why-we-rerun>
```

`promote` takes `--accept-flagged` for a flagged review, and `--dry-run` prints the changes
only. It leaves the manifest as it is, so the entry does not record the promotion. We promote
an entry with `auto_promote` through the promote job instead.

```bash
python -m ingestion.odm.direct.rerun_batch promote \
  --manifest /var/lib/map-ingestion/reports/direct-odm-batch-approval.json \
  --report-root /var/lib/map-ingestion/reports \
  --dataset-id <source-dataset-id>-<token> \
  --reason <review-result>
```

## Map report flow

`derivative-plan` continues to be report-only. It records the products expected from an
approved execution path without contacting ScaleODM:

```bash
./.venv/bin/python -m ingestion.commands.cli derivative-plan \
  --report organized-report.json --output derivative-report.json
```

Historic reports may contain a ScaleODM request payload or task UUID. Those records remain
audit data, but there is no current command that replays or submits them.

### Selected sorted-set Dagster flow

`map_sorted_odm_pipeline_job` runs the corresponding two-stage flow for exactly one
already-sorted M3M RGB or multispectral set.

The code keeps the boundaries explicit: `sorted/contracts` owns ready-M3M validation plus
deterministic source/derived IDs and COG payloads. `sorted/planning` selects a set and
assembles the report. `sorted/publication` verifies public COGs and recovers spatial metadata.
`sorted/registration` writes verified catalog records. Dagster defaults import the public
object-store origin directly from the contract owner rather than through the planner.

1. `map_sorted_odm_01_plan` reads the current sorted-media metadata report, requires an
   explicit `selected_set_id` (a relative set path or source dataset ID), and writes the ODM
   request plus the expected raw orthophoto and published COG locations.
2. `map_sorted_odm_02_stac_registration` consumes that canonical plan, registers the source
   set, and probes the expected public COG URL before it registers the derived raster. It
   reports a missing COG as `published_cog_not_found`, never as a map-visible product.

The job defaults to no selected set and a report-local catalog. Select a set through
`MAP_SORTED_ODM_SET_ID` or the stage-one run config. Direct ODM execution remains an explicit
operator-led Kubernetes Job. After its COG is public, set the stage-two `store_kind=live` for a
live STAC write. The output COG is still required first.

The canonical direct Job uses calibrated multispectral processing with
`radiometric-calibration=camera`. `MAP_SCALEODM_ORTHOPHOTO_RESOLUTION` remains the established
environment name for the direct processor. Its default `0.1` keeps source imagery at full size.
The ODM GSD cap selects the physical output resolution. ODM itself does not calculate NDVI. The
existing `ndvi-cog` GDAL derivative remains a separate planned product sourced from the
multispectral output.

TiTiler can also calculate display-only vegetation indices directly from the published COG with
`expression`, `rescale`, and `colormap_name`. The selected M3M product reports bands 1/2/3/4 as
Red/Green/NIR/RedEdge. For example, NDVI is `(b3-b1)/(b3+b1)` and NDRE is `(b3-b4)/(b3+b4)`.
This keeps the five-band source COG unchanged. Pre-generated index COGs are still appropriate
when analysis, offline access, or predictable large-scale performance requires a stored index.
