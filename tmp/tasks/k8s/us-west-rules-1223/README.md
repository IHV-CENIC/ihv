# Required us-west rules, December 23

Our December 22 rule: a work Pod prefers `us-west`, and requires it only when its work needs
West, such as bulk reads or writes of a West CephFS claim, which run about 4 times slower from
East. On December 11 we moved the persistent services and the CI runner to West, so their
manifests require it. This review lists each manifest that still requires `us-west`, with the
storage class of each claim that its Pod mounts.

## Method

`uswest_scan.py` in the session scratchpad read each tracked YAML file outside `tmp/` and
`tests/`. It listed each Pod template with a required `topology.kubernetes.io/region` term or a
`nodeSelector` of `us-west`, and the claims that the Pod mounts. We read the storage class of
each claim from the cluster at 00:20 UTC on December 23. The CI runner and the Dagster run
launcher keep their rule in Helm values and in a run launcher config, so we added them by hand.

## Result

47 Pod templates require `us-west`. Four classes:

| Class                      | Rows | Rule                                                                    |
| -------------------------- | ---- | ----------------------------------------------------------------------- |
| A: bulk I/O on West CephFS | 18   | keep: the December 22 rule names this need                              |
| B: a West RBD claim        | 8    | keep: the volume is in West, and the Pod cannot mount it elsewhere      |
| C: a service next to West  | 9    | keep for now: the December 11 move put these services beside their data |
| D: work with no West data  | 12   | candidates for a preference, with the CI runner and its job Pods        |

### A: bulk I/O on a West CephFS claim

`ihv-dagster-webdav`, `map-direct-odm-big-sets-20261027-r2`, the Dagster run Pods of the run
launcher, `influxdb-backup`, `influxdb-metadata-snapshot` and its patch,
`influxdb-restore-drill`, `influxdb-snapshot-check-west`, the three `cvat-backend-backup`
CronJobs, `cvat-coordinated-backup-east`, `map-dagster-artifacts-east`, `ihv-data-mirror-east`,
`ihv-data-mirror-pacific`, the two West shared media Jobs, and `cvat-sam3-shim`. Each mounts
`ihv-data-cephfs-west-v1`, `map-dagster-data-west-v1`, `cvat-backend-data-west-v1`, or
`influx-backup`, all `rook-cephfs` in West.

### B: a West RBD claim

The six WAL-G retention CronJobs mount a `rook-ceph-block` scratch claim, and their manifests
say so. `splat-review-comments` and `label-studio` mount `rook-ceph-block` claims too.

### C: services next to West

| Workload                                                                      | Next to                                         |
| ----------------------------------------------------------------------------- | ----------------------------------------------- |
| `map-dagster-daemon`, `map-dagster-webserver`                                 | the Dagster database on the West map writer     |
| `map-stac-api`                                                                | its West database standby, as its manifest says |
| `thingsboard-native-valkey-v3`                                                | ThingsBoard in West                             |
| `label-studio-s3-gateway`                                                     | Label Studio, which mounts a West RBD claim     |
| `cvat-semantic-launcher`, `cvat-serverless-gateway`, and the two YOLO26 shims | CVAT in West                                    |

A preference would let these Pods fail over to another region when West has no room, at the
cost of more latency to their data. Only `map-stac-api` states its reason in its manifest.

### D: work with no West data

| Workload                                                               | Work                                                         |
| ---------------------------------------------------------------------- | ------------------------------------------------------------ |
| the four build Jobs of `build-support-image` and the splat images      | Kaniko builds from an S3 context, and a push to the registry |
| the CI runner manager and its job Pods, in `k8s/ci/runner-values.yaml` | CI jobs, which start the build Jobs                          |
| `influxdb-watchdog`                                                    | a check of InfluxDB through its Service                      |
| `ihv-alert-audit-backup-west`                                          | the West copy of the alert-audit backup, to S3               |
| `regional-s3-artifacts-central`, `regional-s3-artifacts-east`          | S3 copies from West to the other regions                     |
| `qdrant-snapshot-east`                                                 | a Qdrant snapshot through its API, to an East CephFS claim   |
| `cvat-import-worker-autoscaler`, `cvat-postgres-tls-health`            | small API and TLS checks                                     |

`tests/k8s/ci/test_gitlab_runner_helm.py` keeps the runner and three build Jobs in West, from
the December 11 move. A runner change is a runner upgrade, which waits for our approval. Two of
the rows are in `vision/cvat/`, which other sessions change often.

## Proposal

1. Keep classes A and B. Add a one-line reason to each manifest that has none.
2. Change class D to a preference for `us-west`, except the CI runner, whose change waits for
   the next approved runner upgrade. The build Jobs and the test change with it.
3. Keep class C until we decide whether a service may fail over to another region.

Each change of a live CronJob or Deployment needs an apply. So the changes wait for our choice
of rows.
