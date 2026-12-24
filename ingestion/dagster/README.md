# Dagster ingestion

**[Open Dagster reports](https://ihv-dagster-webdav.nrp-nautilus.io/)** ·
[Map operations](../../map/README.md#quick-access). Report access requires project credentials.
The Dagster webserver is an internal cluster service.

Dagster coordinates media intake, metadata extraction, source review, and approved processing.
Keep sorting rules in [SORTING.md](../../map/SORTING.md), processing gates in
[ODM_QUALITY.md](../../map/ODM_QUALITY.md), and service architecture in
[the ingestion architecture](../ARCHITECTURE.md).

## Folders

| Folder            | Contents                                                                                                                                                                                                                                 |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `config/`         | Run-config defaults and schemas: artifact roots, the media environment, operational settings, run and step-pod config, and the shared asset schema.                                                                                      |
| `jobs/`           | The asset jobs, the schedules, and the Kubernetes executor.                                                                                                                                                                              |
| `reports/`        | Report writers and coordination, the per-set parallel report workflows, report previews, stage metadata and outputs, and asset payload helpers.                                                                                          |
| `production/`     | The eight-stage production pipeline: assets, config, stage schemas, results, the summary asset, and guidance.                                                                                                                            |
| `sorted/`         | Sorted-media metadata, extractor, ODM, mismatch-correction, and registration assets, with their defaults.                                                                                                                                |
| `unsorted/`       | Unsorted-media intake and its defaults.                                                                                                                                                                                                  |
| `standalone/`     | The standalone sorted-media, validation, and cluster-smoke assets.                                                                                                                                                                       |
| `review/`         | Operator review actions, the review assets and schemas, and the approval probe.                                                                                                                                                          |
| `splat/`          | The 3DGS discovery assets and their sensors.                                                                                                                                                                                             |
| `direct_odm/`     | The capacity-driven direct ODM batch asset and its config, and the hourly orthophoto review backfill.                                                                                                                                    |
| `upload_watcher/` | The upload watcher sensor, its settings, snapshots, cursor state, and queue scaling.                                                                                                                                                     |
| `health/`         | The run-pod and application health checks. The operations image runs them from `/map-health`.                                                                                                                                            |
| root              | `dagster_defs`, the code location that `dagster.yaml` loads, and `dagster_report_queue`, the run coordinator that it names. Live config names both, so they keep their paths. `runtime_database_role` sets up the Dagster database role. |

The tests mirror these folders below `tests/ingestion/dagster/`. `make test-dagster` runs them
in the `map/.venv` environment.

## Configuration and storage

The webserver, daemon, and new runs use `map-dagster-runtime-credentials`. This Secret belongs
to `ihv_dagster_runtime`, a password-backed role without server administrator privileges. Keep
`map-postgis-credentials` for operator initialization and its other existing consumers.

Initialize the runtime role before applying the service manifest:

```bash
bash ingestion/deploy/dagster/scripts/configure_runtime_database.sh
```

`DAGSTER_NAMESPACE` selects another project namespace. `IHV_PYTHON` selects our Python
environment with PyYAML. The default uses the repository's `.venv`. The bounded Job generates
or preserves its password inside Kubernetes. It owns Dagster storage and map catalog objects,
and uses the pgSTAC ingestion role. It cannot read authentication or private field-capture
tables. Future database migrations must preserve that separation. See
[ADMIN.md](../../ADMIN.md).

The upload watcher reads only `worker_jobs` and `stt_jobs` through
`ihv_runtime_api.media_queue_counts()`. We install this fixed aggregate under a dedicated owner
without login rights and with access to only the four required queue columns. It lives in a
schema that the runtime cannot change. Public execution is denied. Private field-capture table
access remains denied. The function uses a fixed search path and qualified table names.

The pinned operations image provides the database bootstrap and queue-count code. The webserver
and daemon copy the queue-count module at startup. Publish a new operations image and update
the manifest pins after a source change. Run the normal database bootstrap before a fresh
service deployment.

- [Service manifest](../deploy/dagster/k8s/dagster.yaml) defines the webserver, daemon,
  instance configuration, and run launcher. It names the image by digest in the run launcher
  `job_image` and in both Deployments, for `kubectl diff` and `kubectl apply`. No build context
  holds it, so a digest edit rebuilds no image.
- [Report service](../deploy/dagster/k8s/dagster-pvc-webdav.yaml) exposes retained files
  through authenticated WebDAV.
- [Regional artifact copies](../../storage/regional-s3-artifacts.md) describe independent
  copies of S3 compute logs and approval archives.

PostgreSQL holds run history, event records, sensor cursors, and queue state. Service scratch
storage is disposable. S3 compute logs use
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs/`. Retained reports and approval
files use the report service. A service scratch directory does not establish access to a
worker's approval file.

Production database audits, backfills, and reconciliation use bounded Kubernetes Jobs. The
desktop QGIS tunnel is documented in [QGIS.md](../../map/QGIS.md).

## Implementation owners

- [Job definitions](jobs/asset_jobs.py) compose the ingestion jobs.
- [Parallel report workflows](reports/parallel_report_sets.py) bind each report's
  configuration, discovery and extraction policy once. Sorted metadata and unsorted intake keep
  separate adapters. Both persist partial reports before publishing optional gallery entries.
- [Kubernetes executor](jobs/k8s_executor.py) defines worker execution.
- [S3 artifact access](../storage/s3_report_artifacts.py) handles durable artifact reads and
  writes.
- [Approval probe](review/approval_probe.py) checks the configured approval-file access path.

## Task evidence

Keep rollout notes and execution results in
[task records](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/README.md).
The
[startup isolation record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-startup-isolation.md)
preserves the rollout evidence and its limits. It does not replace the maintained
configuration.

## Run-pod health checks

The run-pod health CronJob replaces a still-active prior check at the next ten-minute tick.
Each pod receives its controller-assigned Job name through the Downward API. The checker
rejects a run more than four minutes old before Kubernetes access. It then trusts a projected
service-account token for at most five minutes. The schedule cutoff precedes the Job's
five-minute active deadline.

This two-part gate handles newly issued tokens whose already-terminating pod binding has been
revoked. A delayed pod cannot block later checks or misreport its credentials as an RBAC
regression.

`health/check_run_pods.sh` owns preflight, service-account kubeconfig setup, bounded Kubernetes
reads, and temporary JSON payloads. It invokes three colocated Python owners:

- `health/run_pod_freshness.py` classifies scheduled runs and projected tokens through one
  shared CLI dispatch lifecycle.
- `health/run_pod_health.py` evaluates pure pod/event evidence. After the Pending grace period,
  it reports an assigned run Pod that has no Warning event.
- `health/run_pod_health_cli.py` loads payloads and produces deterministic process diagnostics.

The operations image contains all four files under `/map-health`.
