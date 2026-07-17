# ScaleODM integration

ScaleODM is the internal Kubernetes service for the map pipeline's
OpenDroneMap derivative jobs. It accepts S3 prefixes, schedules ODM workflows
through Argo, and writes the results back to the requested S3 prefix. The API
must remain private: the upstream service does not provide authentication.

## Cluster deployment

This project uses the existing ScaleODM 0.2.0 deployment in the `scaleodm`
namespace. Do not target `ihv-cenic` for this workload. The service remains a
ClusterIP; for a local operator check, use a loopback port-forward:

```bash
kubectl port-forward -n scaleodm svc/scaleodm 31100:31100
curl http://127.0.0.1:31100/info
```

The upstream NRP deployment contract is tracked at
<https://gitlab.nrp-nautilus.io/nrp/scaleodm/> and mirrored in
`map/k8s/scaleodm-values.scaleodm-existing-argo.yaml`. It reuses the existing
Argo controller and namespace-local external DB/S3 credentials. The published
`0.7.2` chart consumes the prepared `scaleodm-secrets` runtime Secret; the
currently running `0.2.0` API continues to consume the legacy Secret names.

The namespace uses `scaleodm-s3-creds` for worker credentials and the in-cluster
Ceph endpoint. Keep credential values out of reports and source control. The
Argo workflow executor service account must have the minimum
`workflowtaskresults` create/patch Role before submitting new jobs. An
administrator can apply the checked-in minimal binding with:

```bash
kubectl apply -f map/k8s/scaleodm-workflowtaskresults-rbac.yaml
```

If that Role cannot be granted, `map/k8s/scaleodm-direct-odm-job.yaml` runs
the full-quality GPU ODM processor directly in `scaleodm`. It downloads the
selected sorted prefix with an explicit Ceph S3 endpoint and uploads products
below that prefix's `derivatives/odm/` directory. This fallback avoids the
ScaleODM API/Argo wrapper, so it does not create a ScaleODM task record.

The direct fallback requests `nvidia.com/gpu: 1`, selects nodes with
`feature.node.kubernetes.io/pci-10de.present=true`, uses the official
`opendronemap/odm:gpu` image, and passes `--feature-type sift`; the NVIDIA
device plugin must be installed on the cluster. The current ScaleODM 0.2.0
workflow builder still hardcodes `node-type: cpu` and does not expose a GPU
resource limit, so changing only `SCALEODM_ODM_IMAGE` would not enable CUDA
for API-created workflows. Keep GPU API adoption gated on an upstream workflow
configuration that adds the same image, resource limit, and node scheduling.

## Map report flow

`derivative-plan` continues to be report-only. `scaleodm-submit` is also
report-only unless `--apply` is supplied, and it submits only planned jobs with
`product_name=odm` and `required_tool=opendronemap`:

```bash
./.venv/bin/python -m map.ingestion.cli derivative-plan \
  --report organized-report.json --output derivative-report.json

./.venv/bin/python -m map.ingestion.cli scaleodm-submit \
  --report derivative-report.json --output scaleodm-plan.json

MAP_SCALEODM_URL=http://127.0.0.1:31100 \
MAP_SCALEODM_S3_ENDPOINT=http://rook-ceph-rgw-nautiluss3.rook.svc \
MAP_SCALEODM_ORTHOPHOTO_RESOLUTION=0.1 \
./.venv/bin/python -m map.ingestion.cli scaleodm-submit \
  --report derivative-report.json --output scaleodm-submission.json \
  --apply
```

The output report records the ScaleODM task UUID and request payload. Reusing
that report is idempotent: jobs with a recorded UUID are not submitted again.
The API URL, S3 paths, and task options are retained as audit data; credentials
never enter the report.

### Selected sorted-set Dagster flow

`map_sorted_odm_pipeline_job` provides the corresponding three-stage flow for exactly one
already-sorted M3M RGB or multispectral set:

The code keeps the boundaries explicit: `sorted_odm_contracts` owns ready-M3M
validation plus deterministic source/derived IDs and COG payloads;
`sorted_odm_planning` selects a set and assembles the report;
`sorted_odm_publication` verifies public COGs and recovers spatial metadata; and
`sorted_odm_registration` writes verified catalog records. Dagster defaults import the
public object-store origin directly from the contract owner rather than through the planner.

1. `map_sorted_odm_01_plan` reads the current sorted-media metadata report, requires an explicit
   `selected_set_id` (a relative set path or source dataset ID), and writes the ODM request plus
   the expected raw orthophoto and published COG locations.
2. `map_sorted_odm_02_scaleodm_submission` writes an auditable ScaleODM plan by default. Set
   `apply_scaleodm=true` and provide `scaleodm_url` only when the selected task is approved for
   cluster execution.
3. `map_sorted_odm_03_stac_registration` registers the source set and probes the expected public
   COG URL before it registers the derived raster. A missing COG is reported as
   `published_cog_not_found`, never as a map-visible product.

The job defaults to no selected set, no ScaleODM submission, and a report-local catalog. Select a
set through `MAP_SORTED_ODM_SET_ID` or the stage-one run config. For a live STAC write after COG
publication, set the stage-three `store_kind=live`; the output COG is still required first.

For RGB jobs the adapter requests `fast-orthophoto`. For multispectral jobs it
requests ODM `radiometric-calibration=camera` and the configured
`MAP_SCALEODM_ORTHOPHOTO_RESOLUTION` value, producing a calibrated multiband
orthophoto suitable for downstream index work. The default `0.1` request keeps
source imagery at full size while ODM's GSD cap selects the physical output
resolution; set it to `5` (or another positive value) for a future lower-resolution
run. ODM itself does not
calculate NDVI; the existing `ndvi-cog` GDAL derivative remains a separate
planned product sourced from the multispectral output.

TiTiler can also calculate display-only vegetation indices directly from the published COG with
`expression`, `rescale`, and `colormap_name`; the selected M3M product reports bands 1/2/3/4 as
Red/Green/NIR/RedEdge. For example, NDVI is `(b3-b1)/(b3+b1)` and NDRE is
`(b3-b4)/(b3+b4)`. This keeps the five-band source COG unchanged. Pre-generated index COGs are
still appropriate when an index must be persisted for analysis, offline access, or predictable
large-scale performance.
