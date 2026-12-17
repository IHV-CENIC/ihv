# Workload request-floor audit, September 17, 2026

## Result and scope

The tenant inventory contains 92 Deployment, StatefulSet, and CronJob templates in `ihv-cenic`
and `nrp-thingsboard`. Neither namespace returned a DaemonSet. Fifty-one templates are below at
least one default request floor. Forty-one meet both floors. Four of the 51 schedules are
suspended. Suspension does not remove their configuration gap.

This is an audit of live controller templates, not completed Jobs or every possible dynamic
Pod. Notebook profiles, Dagster run configurations, and one-off Job manifests need a separate
source audit. No resource changes or rollouts were made during this audit. Lower requests
remain open for repair.

The policy requires 1 CPU and 2 GiB RAM by default, with a documented workload reason for lower
requests. Repository searches found no documented exception for these 51 templates. This audit
grants none. Low observed use alone does not justify an exception. Keep larger allocations when
workloads need them.

The [September 9 sizing record](2026-09-09-resource-sizing.md) explains the older JupyterHub
reduction using sampled demand. That earlier sizing decision does not document an exception to
the current request-floor policy.

The previous inventory had 52 entries. The archive dead-man checker now meets both floors. The
other 51 entries remain. Its earlier resource repair is recorded in the
[September 16 health review](2026-09-16-health-and-alert-review.md).

## Method and evidence

The capture directory is `/tmp/ihv-request-floor-audit-20260917T052029Z/`. `workloads.json`
records container requests, limits, init containers, owners, and workload status. `pods.json`
records admitted Pod resources. Namespace LimitRange and ResourceQuota captures are also
present. A second live read confirmed identical resource declarations in all 92 templates. The
tables below preserve the audit totals without requiring the temporary captures.

Sum application-container requests for the steady request. Include any restartable init
sidecars. For scheduling, compare that sum with each sequential init phase, then add Pod
overhead. This follows the Kubernetes descriptions of
[init-container resources](https://kubernetes.io/docs/concepts/workloads/pods/init-containers/#resource-sharing-within-containers)
and
[sidecar resources](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/#resource-sharing-within-containers).
Twenty-six templates have init containers. None has Pod-level resource declarations or
restartable init sidecars. Init accounting changes no floor classification. The email bridge
has a 0.025 CPU steady request and a 0.05 CPU scheduling request. Both remain below the CPU
floor.

All application containers declare both requests. One SAM3 init container omits them. Both
namespaces default omitted container requests to 0.1 CPU and 1 GiB RAM. That default remains
below SAM3's 4 CPU and 24 GiB application request, so its classification is unchanged. Do not
treat init-container capacity as extra capacity for the running application.

## Templates below a floor

CPU values are cores. Memory values are MiB. Values are summed steady requests per Pod, not
limits or replica totals. A schedule marked `suspended` remains suspended. Source paths
identify configuration owners, not permission to apply an entire file without reviewing its
other changes.

### `ihv-cenic`

| Kind        | Workload                           |   CPU | Memory MiB | State      | Configuration owner                                         |
| ----------- | ---------------------------------- | ----: | ---------: | ---------- | ----------------------------------------------------------- |
| Deployment  | `cvat-frontend`                    | 0.500 |       1024 | 1 replica  | `vision/k8s/cvat-values.yaml`                               |
| Deployment  | `cvat-nuclio-controller`           | 0.500 |        512 | 1 replica  | Helm `cvat-nuclio`, maintained values not found             |
| Deployment  | `cvat-nuclio-dashboard`            | 0.500 |        512 | 1 replica  | Helm `cvat-nuclio`, maintained values not found             |
| Deployment  | `cvat-opa`                         | 0.500 |        512 | 1 replica  | `vision/k8s/cvat-values.yaml`                               |
| Deployment  | `cvat-serverless-gateway`          | 0.500 |        512 | 1 replica  | `vision/k8s/cvat-serverless-gateway.yaml`                   |
| Deployment  | `hub`                              |     1 |       1024 | 1 replica  | `notebooks/k8s/config.yaml`                                 |
| Deployment  | `ihv-cephfs-webdav`                | 0.500 |        512 | 1 replica  | `storage/k8s/cephfs-webdav.yaml`                            |
| Deployment  | `ihv-dagster-webdav`               | 0.500 |        512 | 1 replica  | `ingestion/deploy/dagster/k8s/dagster-pvc-webdav.yaml`      |
| Deployment  | `map-better-auth`                  | 0.420 |        448 | 1 replica  | `map/k8s/better-auth.yaml`                                  |
| Deployment  | `map-field-capture-api`            |     1 |       1024 | 1 replica  | `map/k8s/field-capture.yaml`                                |
| Deployment  | `map-frontend`                     | 0.250 |        256 | 1 replica  | `map/k8s/map-frontend.yaml`                                 |
| Deployment  | `map-sensor-ingestion`             |     1 |       1024 | 2 replicas | `ingestion/deploy/sensors/k8s/sensor-ingestion.yaml`        |
| Deployment  | `map-stac-api`                     |     1 |       1024 | 1 replica  | `map/k8s/postgis-pgstac.yaml`                               |
| Deployment  | `proxy`                            |     1 |       1024 | 1 replica  | `notebooks/k8s/config.yaml`                                 |
| StatefulSet | `cvat-redis-master`                | 0.500 |       1024 | 1 replica  | `vision/k8s/cvat-values.yaml`                               |
| CronJob     | `cephfs-webdav-restart`            | 0.500 |        512 | scheduled  | `storage/k8s/cephfs-webdav-restart.yaml`                    |
| CronJob     | `cvat-import-worker-autoscaler`    | 0.050 |         64 | scheduled  | `vision/k8s/cvat-import-worker-autoscaler.yaml`             |
| CronJob     | `cvat-postgres-tls-health`         | 0.100 |        128 | scheduled  | `vision/k8s/cvat-postgres-tls-health.yaml`                  |
| CronJob     | `dagster-webdav-restart`           | 0.500 |        512 | scheduled  | `ingestion/deploy/dagster/k8s/dagster-webdav-restart.yaml`  |
| CronJob     | `ihv-cephfs-free-space-health`     | 0.100 |        128 | scheduled  | `storage/k8s/s3-to-cephfs-cronjob.yaml`                     |
| CronJob     | `ihv-mcp-restart`                  | 0.500 |        512 | scheduled  | `mcp/k8s/mcp-gpu.yaml`                                      |
| CronJob     | `ihv-purpleair-sync`               | 0.025 |         32 | scheduled  | `sensors/purpleair/k8s/purpleair-sync.yaml`                 |
| CronJob     | `ihv-weather-gov-observation-sync` | 0.050 |         64 | scheduled  | `sensors/thingsboard/k8s/weather-gov-observation-sync.yaml` |
| CronJob     | `jhub-hub-restart`                 | 0.200 |        256 | scheduled  | `notebooks/k8s/jhub-hub-restart.yaml`                       |
| CronJob     | `jhub-proxy-restart`               | 0.500 |        512 | scheduled  | `notebooks/k8s/jhub-proxy-restart.yaml`                     |
| CronJob     | `map-dagster-restart`              | 0.500 |        512 | scheduled  | `ingestion/deploy/dagster/k8s/dagster-restart.yaml`         |
| CronJob     | `map-dagster-run-pod-health`       | 0.500 |        768 | scheduled  | `ingestion/deploy/dagster/k8s/dagster.yaml`                 |
| CronJob     | `map-postgis-native-reload-health` | 0.100 |        128 | suspended  | `map/k8s/postgis-tls-health.yaml`                           |
| CronJob     | `map-postgis-restart`              | 0.500 |        512 | suspended  | `map/k8s/postgis-restart.yaml`                              |
| CronJob     | `map-postgis-tls-health`           | 0.100 |        128 | scheduled  | `map/k8s/postgis-tls-health.yaml`                           |
| CronJob     | `map-stac-api-restart`             | 0.500 |        512 | scheduled  | `map/k8s/stac-api-restart.yaml`                             |
| CronJob     | `qdrant-restart`                   | 0.100 |        128 | scheduled  | `mcp/k8s/qdrant.yaml`                                       |

### `nrp-thingsboard`

| Kind        | Workload                             |   CPU | Memory MiB | State      | Configuration owner                                                                                                  |
| ----------- | ------------------------------------ | ----: | ---------: | ---------- | -------------------------------------------------------------------------------------------------------------------- |
| Deployment  | `influx-read-proxy`                  | 0.100 |         64 | 2 replicas | Full Deployment source not found, placement patch in `sensors/influxdb/influx-read-proxy-west.patch.yaml`            |
| Deployment  | `thingsboard-native-coap`            | 0.750 |       1536 | 1 replica  | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-core`            | 0.500 |       3584 | 2 replicas | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-gateway`         | 0.250 |        256 | 2 replicas | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-http`            | 0.750 |       1536 | 2 replicas | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-js`              | 0.500 |       1024 | 1 replica  | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-mqtt`            | 0.750 |       1536 | 2 replicas | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-rule-engine`     | 0.500 |       3584 | 2 replicas | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| Deployment  | `thingsboard-native-web-ui`          | 0.250 |        512 | 2 replicas | `sensors/thingsboard/k8s/native/04-application.yaml`                                                                 |
| StatefulSet | `thingsboard-native-valkey-v2`       | 0.250 |        512 | 1 replica  | `sensors/thingsboard/k8s/native/01-coordination.yaml`                                                                |
| StatefulSet | `thingsboard-native-zookeeper`       | 0.300 |        512 | 3 replicas | `sensors/thingsboard/k8s/native/01-coordination.yaml`                                                                |
| CronJob     | `ihv-cluster-node-review`            | 0.100 |         64 | scheduled  | `k8s/monitoring/cluster-node-review.yaml`                                                                            |
| CronJob     | `ihv-prometheus-alert-email`         | 0.025 |         64 | scheduled  | `k8s/monitoring/prometheus-email-bridge.yaml`                                                                        |
| CronJob     | `influxdb-metadata-snapshot`         | 0.200 |        256 | scheduled  | `sensors/influxdb/influxdb-metadata-snapshot-patch.yaml`, `sensors/influxdb/runtime/influxdb-metadata-snapshot.yaml` |
| CronJob     | `influxdb-metadata-snapshot-central` | 0.200 |        256 | suspended  | `sensors/influxdb/runtime/influxdb-metadata-snapshot-central.yaml`                                                   |
| CronJob     | `influxdb-snapshot-check-central`    | 0.200 |        512 | suspended  | `sensors/influxdb/runtime/influxdb-snapshot-check-central.yaml`                                                      |
| CronJob     | `influxdb-snapshot-check-west`       | 0.200 |        512 | scheduled  | `sensors/influxdb/runtime/influxdb-snapshot-check-west.yaml`                                                         |
| CronJob     | `influxdb-standby-reconcile`         | 0.200 |        256 | scheduled  | `sensors/influxdb/influxdb-standby-reconcile-patch.yaml`, `sensors/influxdb/runtime/influxdb-standby-reconcile.yaml` |
| CronJob     | `influxdb-watchdog`                  | 0.200 |        512 | scheduled  | `sensors/influxdb/influxdb-watchdog-patch.yaml`, `sensors/influxdb/runtime/influxdb-watchdog.yaml`                   |

## Templates meeting both floors

These requests are retained. A larger request is not a request to reduce capacity.

| Namespace         | Workload                             |   CPU | Memory MiB |
| ----------------- | ------------------------------------ | ----: | ---------: |
| `ihv-cenic`       | `cvat-backend-server`                | 1.000 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-annotation`     |     1 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-chunks`         |     1 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-consensus`      |     1 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-export`         |     1 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-import`         |     4 |       8192 |
| `ihv-cenic`       | `cvat-backend-worker-qualityreports` |     1 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-utils`          |     1 |       2048 |
| `ihv-cenic`       | `cvat-backend-worker-webhooks`       |     1 |       2048 |
| `ihv-cenic`       | `cvat-sam3-shim`                     |     4 |      24576 |
| `ihv-cenic`       | `cvat-yolo26-seg-shim`               |     4 |      16384 |
| `ihv-cenic`       | `cvat-yolo26-sem-shim`               |     4 |      16384 |
| `ihv-cenic`       | `ihv-mcp`                            |     1 |       2048 |
| `ihv-cenic`       | `map-dagster-daemon`                 |     1 |       2048 |
| `ihv-cenic`       | `map-dagster-webserver`              |     1 |       2048 |
| `ihv-cenic`       | `map-field-capture-media-worker`     |     1 |       2048 |
| `ihv-cenic`       | `map-field-capture-stt`              |     8 |      49152 |
| `ihv-cenic`       | `map-titiler`                        |     1 |       2048 |
| `ihv-cenic`       | `nodeodm`                            |     4 |      16384 |
| `ihv-cenic`       | `cvat-clickhouse-shard0`             |     1 |       2048 |
| `ihv-cenic`       | `cvat-kvrocks`                       |     1 |       2048 |
| `ihv-cenic`       | `cvat-postgresql`                    | 1.000 |       2048 |
| `ihv-cenic`       | `map-postgis`                        | 1.100 |       4224 |
| `ihv-cenic`       | `qdrant`                             |     1 |       2048 |
| `ihv-cenic`       | `ihv-reference-ingest-nightly`       |     4 |      10240 |
| `ihv-cenic`       | `ihv-s3-to-cephfs-nightly`           | 1.000 |       3328 |
| `ihv-cenic`       | `ihv-sort-unsorted-nightly`          |     7 |      14336 |
| `nrp-thingsboard` | `influxdb-timescaledb-bridge`        |     1 |       2048 |
| `nrp-thingsboard` | `influxdb-standby`                   |     1 |       3072 |
| `nrp-thingsboard` | `nrp-thingsboard-influxdb-influxdb2` |     1 |       2048 |
| `nrp-thingsboard` | `thingsboard-native-kafka`           |     1 |       3072 |
| `nrp-thingsboard` | `thingsboard-timescaledb`            |     1 |      16384 |
| `nrp-thingsboard` | `thingsboard-timescaledb-east`       |     1 |      16384 |
| `nrp-thingsboard` | `thingsboard-timescaledb-pacific`    |     1 |      16384 |
| `nrp-thingsboard` | `thingsboard-ts-handoff-916-west`    |     1 |       2048 |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman`     |     1 |       2048 |
| `nrp-thingsboard` | `influxdb-backup`                    |     2 |       4096 |
| `nrp-thingsboard` | `influxdb-backup-central`            |     2 |       4096 |
| `nrp-thingsboard` | `influxdb-restore-drill`             |     1 |       2048 |
| `nrp-thingsboard` | `influxdb-restore-drill-central`     |     1 |       2048 |
| `nrp-thingsboard` | `thingsboard-native-postgres-backup` |     1 |       2048 |

## Repair requirements

1. Reconcile service requests and limits through their maintained manifests or Helm values.
   Keep the native core and rule-engine memory requests at 3584 MiB or higher. Their CPU
   requests alone are below the floor.
2. Review CPU utilization targets in `sensors/thingsboard/k8s/native/05-autoscaling.yaml` with
   each CPU request change. Their current percentages use the CPU request as the denominator.
   Verify application readiness and telemetry after each rollout.
3. Roll ZooKeeper members one at a time and verify quorum between replacements. Verify Redis
   and Valkey persistence and client connections after their changes.
4. Update scheduled templates without enabling suspended schedules or triggering restart Jobs
   for audit purposes. Keep resource changes separate from pending node-registry edits and
   other unrelated configuration.
5. Recover the maintained values for the separate `cvat-nuclio` Helm release before changing
   its two Deployments. The CVAT values file disables its embedded Nuclio chart and does not
   own that separate release. Establish the full `influx-read-proxy` Deployment source, since
   its maintained placement patch does not define resources.

Resource quotas and LimitRanges do not prove that a replacement Pod can schedule. Verify
placement and service health during each repair. Keep failed rollout evidence and restore
service before continuing.
