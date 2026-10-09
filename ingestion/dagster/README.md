# Dagster ingestion

**[Open Dagster reports](https://ihv-dagster-webdav.nrp-nautilus.io/)** ·
[Map operations](../../map/README.md#quick-access). Report access requires project credentials.
The Dagster webserver is an internal cluster service.

Dagster coordinates media intake, metadata extraction, source review, and approved processing.
Keep sorting rules in [SORTING.md](../../map/SORTING.md), processing gates in
[ODM_QUALITY.md](../../map/ODM_QUALITY.md), and service architecture in
[ARCHITECTURE.md](../../map/ARCHITECTURE.md).

## Configuration and storage

- [Service manifest](k8s/dagster.yaml) defines the webserver, daemon, instance configuration,
  and run launcher.
- [Report service](k8s/dagster-pvc-webdav.yaml) exposes retained files through authenticated
  WebDAV.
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

- [Job definitions](dagster_asset_jobs.py) compose the ingestion jobs.
- [Kubernetes executor](dagster_k8s_executor.py) defines worker execution.
- [S3 artifact access](dagster_artifact_s3.py) handles durable artifact reads and writes.
- [Approval probe](dagster_approval_probe.py) checks the configured approval-file access path.

## Task evidence

Keep rollout notes and execution results in [task records](../../tmp/tasks/README.md). The
[startup isolation record](../../tmp/tasks/storage/dagster-startup-isolation.md) preserves the
rollout evidence and its limits. It does not replace the maintained configuration.
