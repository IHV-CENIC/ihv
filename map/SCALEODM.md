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

`map/k8s/scaleodm-direct-odm-job.yaml` runs the full-quality GPU ODM processor directly in the
`scaleodm` namespace. It downloads the selected sorted prefix with an explicit Ceph S3 endpoint
and uploads products below that prefix's `derivatives/odm/` directory. It bypasses the ScaleODM
API/Argo wrapper, so it does not create a ScaleODM task record.

The direct Job requests `nvidia.com/gpu: 1` and selects nodes with
`feature.node.kubernetes.io/pci-10de.present=true`. It uses the official
`opendronemap/odm:3.6.2-gpu` image and passes `--feature-type sift`. The cluster must have the
NVIDIA device plugin installed. The current ScaleODM 0.2.0 workflow builder still hardcodes
`node-type: cpu` and does not expose a GPU resource limit, so changing only
`SCALEODM_ODM_IMAGE` would not enable CUDA for API-created workflows.

### Direct CPU processor recovery

The `ihv-cenic` size-tiered CPU direct-ODM processor is separate from the GPU reference Job
above. It pins `docker.io/opendronemap/odm:3.6.2` instead of using a floating `latest` tag and
preflights `gdalbuildvrt`, `gdal_translate`, and `gdalinfo` before it reserves time for a
costly render. This detects toolchain drift before mesh rendering finishes.

New node-local CPU processor manifests stream logs to the shared scratch claim at
`local-process-logs/<job-name>/local-process.log`. Use that file to diagnose a failed Job whose
Pod or local checkpoint is gone. A processor Job built before this change has no such log.

When the previous Pod and checkpoint are gone, run a private diagnostic only after its matching
metadata preflight succeeds. The diagnostic owner keeps the approval entry failed and sends
processor output to
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/direct-odm-diagnostics/` under its own Job
name. It never writes to the source set's public derivative prefix.

```bash
PYTHONPATH=mcp/src ./.venv/bin/python -m ingestion.diagnose_direct_odm_batch \
  --manifest <reviewed-approval-snapshot> \
  --report-root <audit-directory> \
  --dataset-id <failed-dataset-id> \
  --retry-token <successful-metadata-preflight-token> \
  --reason <diagnostic-purpose>
```

Review the terminal Job, its shared log, and its private output before choosing a retry. An
ordinary processor failure uploads a private checkpoint; abrupt Pod loss can leave only the
shared log. Keep the reviewed approval snapshot and submission audit with the result.

After an operator establishes a concrete processor-only remedy, use the durable targeted retry
owner. Do not clone a Job by hand. The retry owner requires the exact failed dataset, a unique
retry token, and the observed cause. It creates a distinct Job and retains the logs from the
failed Job. It reuses the existing CephFS workspace. It records both the replacement and audit
in the approval manifest/report directory:

```bash
PYTHONPATH=mcp/src ./.venv/bin/python -m ingestion.retry_direct_odm_batch \
  --manifest ~/mnt/map-dagster-reports/direct-odm-batch-approval.json \
  --report-root ~/mnt/map-dagster-reports \
  --dataset-id <failed-dataset-id> \
  --retry-token <unique-remedy-token> \
  --reason <observed-cause-and-remedy>
```

This is intentionally not an automatic direct-ODM retry: expensive processors must have an
operator-selected root cause and remedy. The normal batch tick observes the replacement Job and
then advances it to workspace upload, COG publication, and registration after success.
`direct_odm_batch_entry` owns terminal-state handling plus deterministic plan persistence.
`direct_odm_batch_context` owns the shared read-only context fields. Retry and registration
retain narrow views; ordinary and publication states use their combined execution view.
`direct_odm_batch_transitions` owns the typed transition view plus queued, source-download, and
ODM processor advancement. `direct_odm_batch_publication` consumes that structural contract
while owning the later workspace-upload and COG state registry plus observation policy.
`direct_odm_batch_kubernetes` resolves persisted stage identity, deterministic legacy
fallbacks, canonical namespaces, and normalized Job state for those submitted-state handlers.
Bounded automatic publication retries belong to `direct_odm_batch_publication_retries`. Their
rendered replacement probes remain direct until the new identity is durable. Public COG
evidence persistence and catalog registration belong to `direct_odm_batch_registration`. Shared
HTTP range, TiTiler, and spatial COG evidence comes directly from `sorted_odm_publication`.

## Map report flow

`derivative-plan` continues to be report-only. It records the products expected from an
approved execution path without contacting ScaleODM:

```bash
./.venv/bin/python -m ingestion.cli derivative-plan \
  --report organized-report.json --output derivative-report.json
```

Historic reports may contain a ScaleODM request payload or task UUID. Those records remain
audit data, but there is no current command that replays or submits them.

### Selected sorted-set Dagster flow

`map_sorted_odm_pipeline_job` runs the corresponding two-stage flow for exactly one
already-sorted M3M RGB or multispectral set.

The code keeps the boundaries explicit: `sorted_odm_contracts` owns ready-M3M validation plus
deterministic source/derived IDs and COG payloads. `sorted_odm_planning` selects a set and
assembles the report. `sorted_odm_publication` verifies public COGs and recovers spatial
metadata. `sorted_odm_registration` writes verified catalog records. Dagster defaults import
the public object-store origin directly from the contract owner rather than through the
planner.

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
