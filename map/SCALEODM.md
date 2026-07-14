# ScaleODM integration

ScaleODM is the internal Kubernetes service for the map pipeline's
OpenDroneMap derivative jobs. It accepts S3 prefixes, schedules ODM workflows
through Argo, and writes the results back to the requested S3 prefix. The API
must remain private: the upstream service does not provide authentication.

## Cluster deployment

The checked-in NRP values use the published `0.7.2` chart in this project's
`ihv-cenic` namespace, with a namespace-local Argo controller and Ceph RBD
workspace volumes. This avoids reusing the existing ScaleODM installation or
its namespaced controller:

```bash
helm upgrade --install scaleodm oci://ghcr.io/hotosm/charts/scaleodm \
  --namespace ihv-cenic --version 0.7.2 \
  --values map/k8s/scaleodm-values.ihv-cenic.yaml
```

Create or migrate the single runtime Secret in the `ihv-cenic` namespace before
upgrading. Do not commit its values:

```bash
kubectl create secret generic scaleodm-secrets --namespace ihv-cenic \
  --from-literal=SCALEODM_DATABASE_URL='postgresql://...' \
  --from-literal=AWS_S3_ENDPOINT='https://...' \
  --from-literal=AWS_ACCESS_KEY_ID='...' \
  --from-literal=AWS_SECRET_ACCESS_KEY='...' \
  --from-literal=AWS_DEFAULT_REGION='us-east-1'
```

The service remains a ClusterIP. For a local operator check, use a loopback
port-forward rather than exposing the API:

```bash
kubectl port-forward -n ihv-cenic svc/scaleodm 31100:31100
curl http://127.0.0.1:31100/info
```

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
./.venv/bin/python -m map.ingestion.cli scaleodm-submit \
  --report derivative-report.json --output scaleodm-submission.json \
  --apply
```

The output report records the ScaleODM task UUID and request payload. Reusing
that report is idempotent: jobs with a recorded UUID are not submitted again.
The API URL, S3 paths, and task options are retained as audit data; credentials
never enter the report.

For RGB jobs the adapter requests `fast-orthophoto`. For multispectral jobs it
requests ODM `radiometric-calibration=camera`, producing a calibrated
multiband orthophoto suitable for downstream index work. ODM itself does not
calculate NDVI; the existing `ndvi-cog` GDAL derivative remains a separate
planned product sourced from the multispectral output.
