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
- `k8s_runtime_images.sh`: owns immutable defaults for third-party images and the repo-owned
  archive publisher reused by short-lived Kubernetes operator checks and rendered image-build
  jobs; callers can override them explicitly for controlled tests.
- `install_exiftool.sh`: installs one checksum-verified upstream ExifTool source release for
  service-image builds; the Dagster and unsorted-media sorter images share this owner.
- `install_aws_cli.sh`: installs one checksum-verified AWS CLI v2 archive for the active Linux
  architecture; the Dagster and unsorted-media sorter images share this owner.
- `install_rclone.sh`: installs one checksum-verified upstream rclone binary for the active
  Linux architecture instead of relying on lagging distribution packages.
- GIS and KMZ entrypoints live under `GIS/kmz/` and `GIS/scripts/`; see `GIS/README.md` for the
  current commands.
- Dashboard entrypoints live under `dashboard/thingsboard/`, `dashboard/influxdb/`, and
  `GIS/scripts/`; see `dashboard/README.md` for current commands.
- `persist_k8s_failure_logs.sh`: captures one pod/job/deployment/statefulset triage bundle and
  uploads it to `s3://ihv-cenic/_logs/<resource-type>/<namespace>/<name>/<timestamp>/`. Its
  Bash implementation delegates Kubernetes capture, optional Secret credential lookup, and AWS
  CLI upload to helper files included with the mounted ConfigMap. Its Python helpers run as
  `scripts.*` modules from that mounted package.
- `failure_logging_asset_paths.sh`: owns the exact shared failure-logging package inventory
  used by ConfigMap generation and by service-image build contexts that execute those Python
  modules.
- `scripts.environment`: parses shared raw boolean, integer, float, comma-separated,
  positive-integer, and integer-list values plus environment-selected bounded integers,
  normalized/exact required text, and positive numbers. Exact-value consumers share
  missing-value validation without changing secret, DSN, hash, or username bytes; bounded
  readers preserve caller-specific exception types. List consumers share trimming, empty-item
  removal, default selection, and optional stable de-duplication. Positive numeric readers
  retain strict conversion and bounds by default, while explicit blank-as-missing and
  invalid-as-default policies preserve the operational callers that deliberately restore safe
  maintained defaults. MCP configuration and map runtimes import this repository owner
  directly, and their isolated images stage the dependency under the same package path.
- `scripts.file_hashes`: streams file SHA-256 calculation for I360 source-attachment identity
  and YOLO26 checkpoint provenance/runtime validation. Both domains import the same lowercase
  hexadecimal digest owner, and the Dagster, I360 MediaSDK, and YOLO26 shim image paths stage
  that dependency directly.
- `scripts.geographic_distance`: calculates unit-selected WGS84 Haversine distances shared by
  Weather.gov station ranking, sorter nearest-block and seam analysis, and map footprint
  segmentation. It preserves the established mean-Earth kilometre and sorter metre radius
  conventions while every caller supplies latitude before longitude explicitly; the mounted
  Weather.gov collector stages this dependency directly.
- `scripts.numeric_values`: preserves native non-boolean finite integers/floats without
  coercion, normalizes finite floats with optional inclusive bounds and finite exact integers,
  provides invalid-as-default and loose non-negative built-in integer coercion, clamps
  non-positive integer counts to zero, calculates guarded one-decimal percentages, and handles
  positive integer limits where zero or negatives mean unbounded. PurpleAir, Weather.gov,
  ChirpStack replay, fleet recovery, UgCS routes, sorter/map GPS coordinates and persisted
  assignment versions, map altitude and I360 counts, sensor-history reconstruction, direct-ODM
  inventory, split and spatial reports, MCP indexers, and Dagster set limits share these
  mechanics while retaining source conversion, physical bounds, resource tiers, parser/config
  schemas, report shapes, and diagnostics. The PurpleAir and Weather.gov ConfigMaps plus
  local-archive, MCP, Dagster, sorter, and sensor-ingestion images stage this direct dependency
  under the same package path.
- `scripts.summary_values`: counts values after exact string coercion, returns lexical key
  order, and formats caller-selected singular/plural count labels. Map-ingestion reports,
  fleet-backfill measurement summaries, GDD source evidence, and KSTS field coverage share the
  count owner; sorter range lines and map review-table summaries also share unit selection
  while retaining their distinct number-grouping and report schemas. The Dagster image stages
  this direct dependency under the same package path.
- `scripts.text_values`: collapses surrounding and internal whitespace for GIS inventory, KMZ,
  dashboard attribute, and map sensor/reference values; converts present optional values with
  or without stripping; rejects non-string optional provider text; and deduplicates stripped
  text in first-seen order for map review/publish selection. It also owns lowercase ASCII
  alphanumeric matching keys, false-like report text, lowercase hyphenated identifier slugs,
  false-like-aware Markdown report-cell escaping, and sorted unique non-empty strings. GPS CSV
  headers, map altitude tags and sidecar labels, capture-source aliases, dataset IDs, lineage,
  mismatch artifacts, ThingsBoard variable aggregation, and UgCS summary cells share those
  primitives. Catalog queries, S3 inventory, spatial and metadata adapters, and upload-watcher
  snapshot/cursor owners import the applicable primitive directly. Domain owners retain
  placeholder, EUI, fix-label, stable-ID length, source-classification, fallback, traversal,
  joining, and report policy; Dagster and sorter images stage this direct dependency under the
  same package path.
- `scripts.failure_log_upload_settings` and `scripts.failure_log_upload`: resolve the
  Python-native destination, credentials, and canonical object prefix separately from direct
  path-style SigV4 upload transport.
- `scripts.k8s_service_account`, `scripts.k8s_failure_bundle_artifacts`, and
  `scripts.k8s_failure_capture`: own authenticated Kubernetes API transport, per-Pod log
  materialization, and workload traversal respectively. Failure capture and annotation-backed
  alert state reuse the service-account client for JSON/text GET and merge-PATCH requests while
  retaining their own endpoint discovery and error policy. Job, Deployment, and StatefulSet
  capture select one typed workload policy and share the same selected-Pod traversal; direct
  Pod capture retains its narrower path. Their generated ConfigMap also stages
  `scripts.json_helpers`, which owns stable JSON artifacts and decoded-value validation. The
  service-account owner also builds the shared Python 3.13+ TLS context for the cluster's
  legacy CA and installs an optional urllib3 adapter scoped to that CA path, without weakening
  verification for unrelated HTTPS clients.
- `scripts.k8s_failure_alert_state`, `scripts.k8s_failure_alert_state_runtime`,
  `scripts.k8s_failure_alert_notification`, `scripts.k8s_failure_alert_smtp`,
  `scripts.k8s_failure_alert_audit`, `scripts.k8s_failure_alert_delivery`, and
  `scripts.send_k8s_failure_alert`: persist transition-aware workload state, select its local
  or Kubernetes backend, compose notifications, run SMTP delivery, retain the
  prepared/SMTP-accepted delivery audit, own the audited send ordering that survives a crash
  mid-delivery, and orchestrate optional wrapper alerts through separate direct owners. Python
  monitors submit one typed `AlertTransition` request directly, while shell callers retain the
  stable command-line adapter. Local monitors also share file-backed state/recovery environment
  setup. The local archive watchdog, external cluster monitor, cluster archive dead-man, and
  Prometheus bridge firing-series alerts reuse the sender-owned temporary formatted-JSON
  diagnostic lifecycle. The local archive watchdog, external cluster monitor, and Prometheus
  bridge also share delivery-validation parsing and the isolated intentional failure/recovery
  lifecycle while retaining their established flag spelling, help text, identities, reasons,
  diagnostics, and exit-code policy. Validation temporarily selects file-backed state and
  enables both messages, then restores the caller environment; ordinary monitor notification
  policy remains unchanged. The sender can keep a logical alert identity distinct from the
  stable Kubernetes annotation owner. `scripts.prometheus_alert_contract` owns stable series
  identity, IHV namespace/team selection, prior firing-state reads, and operator reasons;
  `scripts.prometheus_alert_query` owns scoped PromQL/rule reads, parsing, enrichment, and
  bounded retries; `scripts.prometheus_alert_email_bridge` retains SMTP, consecutive-failure
  and recovery-confirmation state, outage, and CLI orchestration for per-series deduplication
  on one CronJob.
- `wrap_k8s_job_with_logging.sh`, `run_with_python_failure_logging.py`, and
  `run_with_rclone_failure_logging.sh`: wrapper entrypoints for Bash/kubectl, Python-only, and
  rclone/sync jobs that need S3-backed diagnostics plus optional SMTP alerts on nonzero exit.
  During the Prometheus dual-run migration, `FAILURE_ALERT_NOTIFICATIONS_ENABLED=0` keeps
  transition state and diagnostics active while suppressing legacy SMTP delivery; the
  Prometheus bridge explicitly enables delivery. The Bash wrapper routes a direct `kubectl`
  child through `run_kubectl_with_retry.sh`, which refreshes the projected in-cluster
  credential before each bounded retry, and includes the child's uniquely captured stderr in
  any final failure email before removing that temporary file on exit. The Bash wrapper,
  `check_job.sh`, and `wait_job.sh` use the colocated persistence coordinator through
  `job_failure_logging_common.sh`; its pod-owner discovery is one fail-soft lookup bounded by
  `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`, and the helper is not configurable as a separate path.
- `apply_restart_failure_logging_manifests.sh`: reapplies the restart-family failure-logging
  manifests on the shared `alpine/k8s` runtime and recreates the controlled restart validation
  Job.
- `check_job.sh`: checks or waits on a Kubernetes Job, loads scene defaults from the direct
  `splat/scripts/scene_identity.sh` owner, prints pod/log triage output, and persists
  failed-wait and failed-inspection bundles through `persist_k8s_failure_logs.sh`.
- `wait_job.sh`: shared Kubernetes Job wait helper reused by splat submit/build flows; failed
  waits now persist the same S3-backed triage bundles used by manual operators.
- `push_image_from_pod.sh`: relays a built `/workspace/image.tar` from a source pod into a push
  job, then uses `wait_job.sh` for its bounded completion and failure diagnostics. Set
  `SOURCE_IMAGE_REFERENCE` when retagging an archive whose embedded source reference differs
  from `DESTINATION_IMAGE`.
- `k8s/publish_image_archive.sh`, `k8s/publish_image_directory_chunks.sh`, and
  `k8s/Dockerfile.image-archive-publisher`: own the retrying Docker-archive publication
  contract used by MCP, map, Splat, CVAT, and notebook image builds. Archives below 2 GiB
  retain the direct Skopeo path; larger archives are converted once to Skopeo's directory
  transport and uploaded through ordered 64 MiB Distribution API chunks so a large layer cannot
  exceed the registry's request-duration ceiling. The immutable default image pin is owned by
  `splat/scripts/manifest_rendering.sh`.
- `kubectl_job_commands.py`: owns captured Job reads and stdin-based JSON creates shared by
  local retry workflows while leaving response and failure policy with each caller.
- `retry_k8s_job.py`: recreates a Kubernetes Job from a previous manifest/spec; run it as
  `PYTHONPATH=mcp/src python3 -m scripts.retry_k8s_job` from the repo root.
- `retry_direct_odm_batch.py`: requeues one explicitly selected failed direct-ODM processor
  with a fresh Job name, preserved failed-job evidence, its retained CephFS workspace, and a
  durable batch-manifest audit. Run it with
  `PYTHONPATH=mcp/src ./.venv/bin/python -m scripts.retry_direct_odm_batch`.
- `scripts.json_helpers`: canonical decoded JSON validation, tolerant non-copying mapping
  adaptation, object-shaped cloning/readers, and writers for reusable Python workflows. Its
  strict object/list validator centralizes container shape checks for ThingsBoard transport and
  templates, InfluxDB responses, and PurpleAir source/history readers; its tolerant mapping
  adapter centralizes empty malformed-value fallback for map reports and previews, sensor-event
  projection, reviewed split planning, capture grouping, and local-archive Compose state. Its
  decoded-text validator centralizes string typing and trimming for Influx token rotation,
  PurpleAir source fields, and ThingsBoard dashboard titles. Callers retain their exact domain
  diagnostics. ChirpStack resume/comparison and map review-action workflows use its
  JSON-round-trip clone before caller-owned mutation. Map and sensor ingestion plus dashboard,
  GIS, sorter, and storage report/source readers use its object validator directly instead of
  decoding files independently. Standalone mounted scripts and custom lock/atomic-state formats
  retain their colocated readers. Canonically formatted GIS, dashboard, map, sorter,
  failure-bundle, storage, and YOLO artifact writers use its newline-terminated serializer,
  with two-space indentation by default plus explicit compact JSON, readable Unicode, and
  stable-key options. The static map GeoJSON exporters select compact mode while retaining
  caller-owned key order. Dashboard, InfluxDB, and map-ingestion commands use its canonical
  report emitter to keep pretty stdout byte-for-byte aligned with optional durable artifacts.
  The report emitter keeps stable lexical key ordering by default, while ThingsBoard backfill
  and provisioning, Weather.gov, and PurpleAir operational commands explicitly retain their
  established insertion order; callers also select whether missing artifact parents are
  created. Sensor-ingestion backfill and merge plus InfluxDB operator-read rotation emit their
  sorted artifact and stdout from one call, while long-running sensor windows retain separate
  flushed progress records. Local-archive install and cutover plus the existing-parent
  ThingsBoard reporters retain that path requirement while sharing the emitter. ChirpStack
  runtime audits, integration synchronization, ATMOS backfill, ThingsBoard public-transport
  auditing, and Milesight reliability, profile, status, and history operations also share its
  report-command runner for expected-error diagnostics and emit ordering while retaining their
  collection, handled exception types, dry-run or mutation policy, artifact paths, and exit
  decisions. The shared atomic object writer uses a unique same-directory temporary file, so
  concurrent direct-ODM lifecycle and PurpleAir cache/report writes cannot share a replace
  target; PurpleAir history commands call that owner directly rather than importing a
  persistence facade from the backfill CLI. Optional directory and file modes let the Mac
  archive watchdog keep observation state owner-only, while local failure-alert state reuses
  the same writer under its fail-soft policy.
- `scripts.time_helpers`: canonical current-UTC rendering in `Z` and explicit `+00:00` forms
  with caller-selected precision, timezone-qualified UTC window and operation-lock parsing,
  exact nanosecond event identity, strict Unix-millisecond conversion, and persisted
  filesystem-mtime projection shared by dashboard, ChirpStack, storage, map-ingestion, MCP
  indexing, sorter inventory, YOLO provenance, and cluster-audit workflows.
  `format_file_mtime_utc` preserves the indexed/inventoried `+00:00` representation;
  `format_aware_rfc3339` supplies timezone-preserving report and query rendering, and
  `format_unix_timestamp_ms` supplies direct Influx query/report and UgCS CSV boundaries while
  allowing each consumer to select millisecond, whole-second, or retained automatic precision.
  Strict aware parsing and Unix-millisecond conversion are also shared by PurpleAir and
  Weather.gov collection, local-archive watchdog and cutover validation, runtime evidence,
  recovery, and transfer-confirmation readers while their source syntax, bounds, fail-closed
  behavior, and diagnostic policies remain local. PurpleAir, Weather.gov, and MCP runtime
  packaging stage this dependency under the same package path. `utc_now_iso` directly supplies
  full-precision reports and caller-selected whole-second catalog, retry, and alert events;
  `utc_now_compact` supplies filename-safe failure-log, map-alignment, archive,
  ThingsBoard-backup, and pre-upload reconciliation identities. Standalone ConfigMap commands
  retain colocated rendering when the shared package is not staged; multi-format SigV4 signing
  remains with its direct owner.
- `scripts.s3_cli`, `scripts.s3_uri`, and `scripts.s3_object_metadata`: canonical AWS CLI
  command/JSON/paginated raw-listing transport, S3 URI classification/construction/parsing,
  ETag normalization, and Finder/repository-placeholder filtering shared by map ingestion, GIS,
  the sorter, and storage reconciliation. Raw listing does not hide placeholders; each workflow
  applies the shared metadata predicate at its own inventory boundary. Callers with bounded AWS
  runtime policy can pass global CLI options without restoring local pagination or URI
  rendering.

Developer-only diagnostics live under `scripts/dev/`.

Use `python3 -m scripts.dev.audit_python_maintainability` to rank large Python modules by
direct import fan-in and report exact duplicate bodies, same-name similarity candidates, and
one-call forwarding wrappers across tracked first-party source. Tests and vendored or scratch
trees are excluded by default; pass `--include-tests` when test helpers are also in scope.

Use `python3 -m scripts.dev.check_emojis` to scan repo-owned text files for stray emoji
characters. `scripts.dev.emoji_scan` owns the immutable scan request/result contract,
filesystem discovery, ignore policy, and text matching; the package command only parses flags
and renders terminal output. The scan ignores `CHANGELOG.md` by default so the historical entry
documenting removed emoji characters does not produce a false positive, and it accepts
repeatable `--ignore-path` globs for narrower sweeps. It exits non-zero when matches are found
and prints root-relative `path:line` locations for each match.

Use
`PYTHONPATH=mcp/src python3 -m scripts.dev.audit_cluster --namespace ihv-cenic --threshold-days 3`
to list pods, jobs, deployments, cronjobs, and statefulsets with computed UTC age plus an `OLD`
marker for resources older than the configured threshold. `scripts.dev.audit_cluster_time`
directly owns RFC 3339 parsing, future-time clamping, UTC display, and human-readable ages;
`scripts.dev.audit_cluster_summary` directly owns resource status projection, stale-row
construction, and table rendering without forwarding the time APIs.

Use `make k8s-resource-ratio-advisory` to report CPU and memory limit/request ratios above the
cluster policy threshold across maintained deployment manifests. Use `make k8s-resource-ratio`
for a strict full-repository gate, or repeat `--manifest-dir` and `--manifest-path` with
`python3 -m scripts.dev.check_k8s_resource_ratio` for a narrower scan. The package command owns
arguments and terminal reporting; `scripts.dev.k8s_resource_ratio` directly owns manifest
discovery, resource-block interpretation, and quantity normalization.

Run `make install-git-hooks` once per clone. Its pre-commit hook strictly checks every staged
YAML manifest, so a new or edited resource block cannot add an out-of-policy ratio.

Use
`bash scripts/persist_k8s_failure_logs.sh statefulset map-postgis ihv-cenic --reason "rollout failed"`
to capture an on-demand pod/job/deployment/statefulset triage bundle and upload it to the
shared `s3://ihv-cenic/_logs/` prefix when AWS/S3 credentials are available in the local shell.

For restart-family rollouts, apply the pinned manifests and run their controlled validation:

```bash
bash scripts/apply_restart_failure_logging_manifests.sh
```

The shared validation RBAC and reusable validation manifests live at
`notebooks/k8s/failure-log-validation.rbac.yaml`,
`notebooks/k8s/failure-log-validation-python-rclone.jobs.yaml`, and
`notebooks/k8s/failure-log-validation-restart.job.yaml`. Restart CronJobs should request and
limit at least `500m` CPU / `512Mi` memory; lower limits have OOMKilled diagnostic capture
before it could upload.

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
PYTHONPATH=mcp/src python3 -m scripts.dev.gitlab_registry_diagnose \
  --project-path <group>/<repo> \
  --registry-repo <group>/<repo>/<image> \
  --tag <tag>
```

The diagnosis command composes two direct transport owners: `gitlab_registry_challenge`
performs the unauthenticated Registry v2 HEAD probe and classifies the GitLab Bearer challenge,
while `gitlab_registry_v4_client` owns quoted project/repository/tag URLs and private-token
metadata lookup. The command owns only arguments, operator guidance, and the combined
line-oriented summary; it does not expose either transport API.

Use
`PYTHONPATH=mcp/src python3 -m scripts.dev.gitlab_registry_v2_probe --registry-repo <group>/<repo>/<image> --tag <tag>`
when you need the live Bearer-token exchange, manifest fetch, and blob redirect/header trace
from the `gitlab-registry-push` Secret rather than the higher-level GitLab API metadata check.
The command owns authenticated acquisition and composes the direct
`gitlab_registry_v2_probe_report` renderer, which owns stable challenge, manifest, and bounded
blob-trace output without exposing credentials.

## Maintenance Notes

- Keep reusable command behavior documented here at the entrypoint level.
- Keep detailed parser, option, and control-flow notes in each script's docstring or
  top-of-file usage comment.
- Add tests under `tests/` for shared helpers or behavior that is used by more than one
  workflow.
