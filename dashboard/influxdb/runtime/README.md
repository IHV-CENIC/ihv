# InfluxDB runtime images

This directory owns five programs recovered from the live `nrp-thingsboard` namespace on
2026-09-07. `recovery-provenance.json` records the original ConfigMap names and source hashes.
The recovered Python code preserves the deployed behavior. Changes only format the code and add
two list annotations. The restore script retains its original bytes.

`Dockerfile.python` contains the bridge, metadata snapshot, standby reconciliation, and
watchdog programs. It pins the observed Python image and installed dependencies.
`Dockerfile.restore` contains the restore drill and pins its existing InfluxDB version.
`image-sources.txt` supplies the shared cluster builder with the required files.

## Build

Run from the repository root:

```bash
FIELD_CAPTURE_COMPONENT=influx-runtime bash map/scripts/build_field_capture_image_in_k8s.sh
FIELD_CAPTURE_COMPONENT=influx-restore bash map/scripts/build_field_capture_image_in_k8s.sh
```

Set the four Python workload manifests to the emitted `INFLUX_RUNTIME_IMAGE` digest. Set the
restore-drill manifest to the emitted `INFLUX_RESTORE_IMAGE` digest. Run
`python -m pytest tests/test_influx_runtime_images.py` before deployment.

## Deploy

The manifests use existing Secrets, backup PVCs, and the `influx-watchdog` service account.
They retain the recovered schedules, environment, resource limits, and storage paths. The
bridge uses `Recreate` to prevent two writers from running during a rollout. This causes a
short bridge pause. The stored watermark lets the new Pod resume its work.

Save the current workload manifests before deployment. Verify each new image before deleting
its source ConfigMap. Run the restore drill against read-only backup mounts and temporary local
database files. Run the standby reconciler with `DRY_RUN=true` for its first check. Call
watchdog checks without its reporting functions when testing without sending alerts.

Apply the manifests individually:

```bash
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-metadata-snapshot.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-restore-drill.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-standby-reconcile.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-watchdog.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-timescaledb-bridge.yaml
```

Verify the bridge logs and stored watermark after rollout. Verify successful Jobs for the other
programs. Remove each old source ConfigMap only after all active Pods have stopped using it.
For rollback, restore the saved source ConfigMaps before applying the saved workload manifests.
