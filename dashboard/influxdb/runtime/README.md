# InfluxDB runtime images

This directory owns five programs recovered from the live `nrp-thingsboard` namespace on
2026-09-07. `recovery-provenance.json` records the original ConfigMap names and source hashes.
The provenance hashes describe the recovered source before formatting and compatibility edits.
The Python code adds two list annotations. The watchdog accepts the existing cluster CA on
Python 3.14 by disabling the new strict certificate flag. CA trust and hostname checks remain
enabled. The restore script retains its original bytes.

`Dockerfile.python` contains the bridge, metadata snapshot, standby reconciliation, and
watchdog programs. It uses the repository-approved Python base and pins the observed
application dependencies. `Dockerfile.restore` contains the restore drill and pins InfluxDB
2.7.12 to match the database workloads. `image-sources.txt` supplies the shared cluster builder
with the required files.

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
kubectl -n nrp-thingsboard patch deployment influxdb-timescaledb-bridge \
  --type=strategic --patch-file dashboard/influxdb/runtime/remove-bridge-code-mount.patch.yaml
```

The explicit patch removes the old bridge mount even when another field manager owns it. Verify
the bridge logs and stored watermark after rollout. Verify successful Jobs for the other
programs. Remove each old source ConfigMap only after all active Pods have stopped using it.
For rollback, restore the saved source ConfigMaps before applying the saved workload manifests.
