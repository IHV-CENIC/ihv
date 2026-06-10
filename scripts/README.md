# scripts/

Shared operational helpers that are not tied exclusively to the MCP service or the storage
subsystem.

Use this directory for reusable repo-level utilities. Put storage-only helpers in
`storage/scripts/`, MCP indexing helpers in `mcp/scripts/`, and splat-specific helpers in
`splat/scripts/`.

## Main Entry Points

- `trigger_sort_unsorted_job.sh`: launches the in-cluster unsorted-media sorter Job.
- `ihv_sorter/`: Python package that discovers, analyzes, routes, and reports unsorted media.
- `gitlab_push_https.sh`: pushes this repo to the NRP GitLab remote using credentials from
  `.env`.
- `nextcloud_share.py`: Nextcloud share helper.
- `list_nextcloud_share.py`: lists share contents for the configured Nextcloud path.
- `normalize_ihv_kmz.py`: normalizes GIS device placemark names and descriptions, resolves the
  best available block and label fields from the sensor sheet, and applies the shared
  purple-cross style to non-photo, non-block-label point placemarks in IHV KMZ; it also strips
  trailing `.kml` suffixes from imported block container names.
- `add_block_labels_to_kmz.py`: rebuilds the `Block Labels` folder in the canonical vineyard
  KMZ, recomputing interior label positions from block polygons and consuming temporary
  `<Block> Label Here` manual anchors.
- `organize_ihv_kmz_photos.py`: groups direct photo placemarks into per-block photo folders
  inside a KMZ so block documents stay visually organized.
- `reorganize_kmz_presentation.py`: promotes per-block `... Photos` and `... Markers` folders
  into shared top-level KMZ presentation folders and can recolor icon/label styles bright green
  for review exports.
- `generate_device_health_dashboard.py`: generates the fleet-health dashboard export from the
  live template and telemetry inventory.
- `generate_soil_sensors_by_block_dashboard.py`: generates the block-grouped soil-sensor
  dashboard export.
- `generate_soil_matric_co2_by_block_slope_dashboard.py`: generates the block/slope soil,
  matric, and CO2 dashboards.
- `thingsboard_inventory.py`: shared ThingsBoard login and API request helper reused by live
  dashboard and GIS utilities.
- `thingsboard_import_dashboard.py`: imports checked-in ThingsBoard dashboard exports into the
  live tenant with create-or-replace-by-title behavior while preserving server-owned fields.
- `thingsboard_export_dashboard.py`: exports one live ThingsBoard dashboard JSON by dashboard
  ID for baseline capture or post-import verification.
- `replace_thingsboard_dashboard.py`: updates one existing live ThingsBoard dashboard in place,
  even when the checked-in export renames it.
- `compare_thingsboard_dashboard_exports.py`: compares tracked and live dashboard exports only
  on the repo-controlled fields managed by this repository.
- `thingsboard_variables.py`: collects a redacted live inventory of dashboard aliases,
  referenced data keys, widget titles, and cross-dashboard links, and can render the tracked
  `dashboard/thingsboard/VARIABLES` summary.
- `thingsboard_telemetry_keys.py`: inventories live ThingsBoard devices and telemetry keys for
  canonical dashboard/device joins.
- `influxdb_inventory.py`: collects a redacted live inventory of InfluxDB buckets,
  measurements, and fields, including the Basic-auth session bootstrap used when only username
  and password are available.
- `influxdb_variables.py`: collects a redacted live inventory of InfluxDB measurement tag keys
  and values and can render the tracked `dashboard/influxdb/VARIABLES` summary.
- `generate_device_block_map.py`: builds `dashboard/device_block_map.json` from GIS sensor
  assignments plus live ThingsBoard metadata.
- `sync_thingsboard_device_blocks.py`: previews or applies block, slope, label, and canonical
  coordinate updates back into ThingsBoard device metadata, while clearing stale removed
  pre-canonical block/coordinate keys before each write.
- `enrich_sensor_sheet.py`: refreshes `GIS/IHV Sensors.csv` with workbook IDs, live ThingsBoard
  coordinates, KMZ coordinate provenance, and inferred block fixes.
- `persist_k8s_failure_logs.sh`: captures one pod/job/deployment/statefulset triage bundle and
  uploads it to `s3://ihv-cenic/_logs/<resource-type>/<namespace>/<name>/<timestamp>/`.
- `build_restart_tools_image_in_k8s.sh`: builds and pushes the restart-tools image inside the
  cluster from `k8s/Dockerfile.restart-tools`, using the shared Kaniko+skopeo Job template and
  the in-cluster S3 build-context upload path.
- `apply_restart_failure_logging_manifests.sh`: reapplies the restart-family failure-logging
  manifests and recreates the controlled restart validation Job, optionally rendering an
  override restart-tools image into the manifests when `RESTART_TOOLS_IMAGE` or `TAG` is set.
- `check_job.sh`: checks or waits on a Kubernetes Job, prints pod/log triage output, and now
  persists failed-wait and failed-inspection bundles through `persist_k8s_failure_logs.sh`.
- `wait_job.sh`: shared Kubernetes Job wait helper reused by splat submit/build flows; failed
  waits now persist the same S3-backed triage bundles used by manual operators.
- `push_image_from_pod.sh`: relays a built `/workspace/image.tar` from a source pod into a push
  job.
- `retry_k8s_job.py`: recreates a Kubernetes Job from a previous manifest/spec.

Developer-only diagnostics live under `scripts/dev/`.

Use `python3 scripts/dev/check_emojis.py` to scan repo-owned text files for stray emoji
characters. The helper ignores `CHANGELOG.md` by default so the historical entry documenting
removed emoji characters does not produce a false positive, and it accepts repeatable
`--ignore-path` globs for narrower sweeps.

Use `python3 scripts/dev/audit_cluster.py --namespace ihv-cenic --threshold-days 3` to list
pods, jobs, deployments, cronjobs, and statefulsets with computed UTC age plus an `OLD` marker
for resources older than the configured threshold.

Use
`bash scripts/persist_k8s_failure_logs.sh statefulset map-postgis ihv-cenic --reason "rollout failed"`
to capture an on-demand pod/job/deployment/statefulset triage bundle and upload it to the
shared `s3://ihv-cenic/_logs/` prefix when AWS/S3 credentials are available in the local shell.

For restart-family rollouts, the common operator flow is:

```bash
TAG=20260603-k8s1 bash scripts/build_restart_tools_image_in_k8s.sh
RESTART_TOOLS_IMAGE=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-k8s-restart-tools:20260603-k8s1 \
  bash scripts/apply_restart_failure_logging_manifests.sh
```

The build helper prints `export RESTART_TOOLS_IMAGE=...` on success so the apply step can reuse
the exact published image. The shared validation RBAC and reusable validation manifests live at
`notebooks/k8s/failure-log-validation.rbac.yaml`,
`notebooks/k8s/failure-log-validation-python-rclone.jobs.yaml`, and
`notebooks/k8s/failure-log-validation-restart.job.yaml`.
Restart-tools CronJobs should request and limit at least `500m` CPU / `512Mi` memory; the
image carries Debian, `awscli`, `kubectl`, and the failure-log wrapper, and lower limits have
OOMKilled the wrapper before diagnostics could upload.

## Unsorted Media Sorter

The sorter implementation and behavior notes live in
[ihv_sorter/README.md](ihv_sorter/README.md). The common manual cluster launch from the repo
root is:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash scripts/trigger_sort_unsorted_job.sh
```

The launcher expects the `ihv-data-cephfs` PVC to be mounted by the Job template and reads
unsorted media from the configured CephFS path.

## GitLab HTTPS Push Helper

Use `gitlab_push_https.sh` when this repo needs to be pushed to the NRP GitLab project over
HTTPS with a personal access token from `.env`.

```bash
# Create .env with GITLAB_URL, GITLAB_USER, and GITLAB_TOKEN.

VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh
BRANCH=<branch> bash scripts/gitlab_push_https.sh
```

The expected project user is `ihv-cenic1`, so the remote resolves to:

```text
https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git
```

If helper verification succeeds but plain Git or VS Code still reports that the project cannot
be found, refresh the saved macOS Keychain credential for `gitlab.nrp-nautilus.io` and reload
VS Code's Git extension.

For registry-specific diagnostics, use:

```bash
python3 scripts/dev/gitlab_registry_diagnose.py \
  --project-path <group>/<repo> \
  --registry-repo <group>/<repo>/<image> \
  --tag <tag>
```

Use
`python3 scripts/dev/gitlab_registry_v2_probe.py --registry-repo <group>/<repo>/<image> --tag <tag>`
when you need the live Bearer-token exchange, manifest fetch, and blob redirect/header trace
from the `gitlab-registry-push` Secret rather than the higher-level GitLab API metadata check.

## Maintenance Notes

- Keep reusable command behavior documented here at the entrypoint level.
- Keep detailed parser, option, and control-flow notes in each script's docstring or
  top-of-file usage comment.
- Add tests under `tests/` for shared helpers or behavior that is used by more than one
  workflow.
