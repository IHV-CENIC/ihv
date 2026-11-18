# S3-Backed Kubernetes Failure Logging Implementation

## Summary

This failure logging infrastructure serves Kubernetes CronJobs and Jobs. It captures diagnostic
information when a job fails, uploads it to S3 under a structured naming convention, and sends
SMTP alerts when the optional alert Secret is mounted. The checked-in wrappers are split by
image family so Bash/kubectl, Python-only, and rclone-based jobs each use the smallest runtime
surface that can capture and upload diagnostics.

The SMTP helper now stores per-workload alert state and sends failure email only on an
OK/unknown-to-failing transition. Wrapper success paths also call the helper so state can move
back to OK; set `SEND_RECOVERY_ALERTS=1` when a workload should send a recovery email on that
failing-to-OK transition. The default `file` backend requires `FAILURE_ALERT_STATE_FILE` to
point at a persistent writable mount for cross-run dedupe; its default `/tmp` path is
pod-local. Python-wrapped CronJobs can instead select the `kubernetes-annotation` backend and
give alerts a stable `ALERT_RESOURCE_*` identity while retaining the concrete `RESOURCE_*`
target for diagnostic capture.

## Components

### 1. Wrapper Script: `k8s/failure_logging/wrap_k8s_job_with_logging.sh`

A reusable wrapper script that:

- Resolves the current Job through one bounded lookup or retains the supplied pod target
- Runs the actual job command
- Captures exit status
- Collects kubectl diagnostics for that target
- Uploads failure bundle to S3
- Invokes the shared SMTP alert helper when alert configuration is available
- Exits with original command's exit code

The Bash wrapper directly sources `job_failure_logging_common.sh`; that paired helper is a
required entry in the failure runtime image, so a partial mount now fails during startup
instead of reaching an undefined job-resolution function later. The common helper owns the
paired `persist_k8s_failure_logs.sh` path, so all Bash callers use the colocated persistence
entrypoint rather than accepting a helper-path override. Pod-owner discovery is a single
fail-soft kubectl request bounded by `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`; a failed or
unavailable API falls back to the supplied pod target. The wrapper gives each command a unique
portable stderr file and removes it on exit after alert composition.

**Usage:**

```bash
/k8s/failure_logging/wrap_k8s_job_with_logging.sh sh -lc 'your-command-here'
```

Python-only jobs use `k8s/failure_logging/run_with_python_failure_logging.py` with
`k8s.failure_logging.persist_k8s_failure_logs`,
`k8s.failure_logging.failure_log_upload_settings`, and
`k8s.failure_logging.failure_log_upload`, which capture through the Kubernetes API, resolve
destination and prefix policy, and upload with direct path-style SigV4 requests. Rclone/sync
jobs use `k8s/failure_logging/run_with_rclone_failure_logging.sh`, which mirrors command output
and uploads with the container's existing `rclone` binary. All wrapper families share the same
failure reason, object-prefix slug rules, and optional SMTP alert helper. In a workload, they
resolve the target namespace from the Downward-API `POD_NAMESPACE`; manual operator runs may
set `K8S_NAMESPACE` instead. The former generic `NAMESPACE` alias is not supported.

### 2. Development ConfigMap Generator: `k8s/failure_logging/generate_failure_logging_configmap.sh`

For development and tests, generates the `k8s-failure-logging-scripts` ConfigMap containing:

- `failure_logging_path_common.sh` - Shared failure-log paths, reasons, alerts, and command
  check
- `k8s_failure_log_capture.sh` - Bash kubectl artifact capture for supported resource types
- `failure_log_k8s_credentials.sh` - Optional Kubernetes Secret S3 credential lookup
- `failure_log_aws_upload.sh` - AWS CLI S3 bundle upload with path-style endpoint settings
- `persist_k8s_failure_logs.sh` - CLI coordinator for Bash capture, credentials, and upload
- `k8s.failure_logging.failure_log_upload_settings` - Python-native S3 environment, credential,
  and canonical object-prefix policy
- `k8s.failure_logging.failure_log_upload` - Python-native direct path-style SigV4 upload
  transport
- `k8s.runtime.k8s_service_account` - Shared in-cluster authentication, TLS, and JSON/text
  Kubernetes API transport for failure capture and annotation-backed alert state
- `k8s.failure_logging.k8s_failure_bundle_artifacts` - Stable JSON/text and per-Pod log bundle
  artifacts
- `k8s.failure_logging.k8s_failure_capture` - typed Python Job/controller selection,
  dependent-resource capture, and shared selected-Pod traversal
- `k8s.failure_logging.persist_k8s_failure_logs` - Python-native capture CLI and S3 upload
  coordinator
- `k8s.failure_logging.k8s_failure_alert_state` - JSON state persistence and workload
  transition identity
- `k8s.failure_logging.k8s_failure_alert_state_kubernetes` - In-cluster CronJob annotation
  state backend
- `k8s.failure_logging.k8s_failure_alert_state_runtime` - Explicit local-versus-Kubernetes
  backend selection and persistence dispatch
- `k8s.failure_logging.k8s_failure_alert_notification` - Explicit transition selection, reason
  policy, captured-stderr rendering, and email composition
- `k8s.failure_logging.k8s_failure_alert_smtp` - SMTP configuration, security, authentication,
  and delivery
- `k8s.failure_logging.k8s_failure_alert_delivery` - audited send ordering: prepared record,
  SMTP acceptance, persisted transition status, and acknowledgement
- `k8s.failure_logging.send_k8s_failure_alert` - typed Python transition requests, the stable
  shell CLI, environment admission, state-backend routing, transition policy, and terminal
  diagnostics
- `job_failure_logging_common.sh` - Shared helper functions
- `wrap_k8s_job_with_logging.sh` - Wrapper entrypoint used directly by CronJobs
- `run_with_python_failure_logging.py` - Wrapper entrypoint for Python-only jobs
- `run_with_rclone_failure_logging.sh` - Wrapper entrypoint for rclone/sync jobs

**Usage:**

```bash
# Generate only
bash k8s/failure_logging/generate_failure_logging_configmap.sh

# Apply to a development namespace
bash k8s/failure_logging/generate_failure_logging_configmap.sh --apply --namespace <dev-namespace>
```

### 3. ConfigMap Manifest: `notebooks/k8s/k8s-failure-logging-scripts.configmap.yaml`

Development-only manifest. Production workloads get these files from the pinned failure runtime
image through an init container and an `emptyDir` volume.

### 4. Documentation: `notebooks/k8s/README.failure-logging.md`

The operator guide for this infrastructure. It covers the components, usage examples, the
environment variable reference, the required Secrets, and troubleshooting.

## Covered CronJobs

These CronJobs include failure logging:

1. **storage/k8s/s3-to-cephfs-cronjob.yaml** - Nightly S3 to CephFS sync
2. **notebooks/k8s/jhub-hub-restart.yaml** - Bi-daily JupyterHub hub restart
3. **ingestion/sorter/k8s/sort-unsorted-cronjob.yaml** - Nightly media sorting job
4. **ingestion/dagster/k8s/dagster-restart.yaml** - Bi-daily Dagster webserver/daemon restart
5. **map/k8s/stac-api-restart.yaml** - Bi-daily STAC API restart
6. **map/k8s/postgis-restart.yaml** - Bi-daily PostGIS restart

## S3 Log Structure

Failure logs are uploaded to:

```text
s3://ihv-cenic/_logs/<resource-type>/<namespace>/<resource-name>/<timestamp>/
```

Each failure bundle includes:

- resource-specific `*-describe.txt` outputs
- `rollout-status.txt` for deployment/statefulset targets
- `pods.txt` plus current and previous logs for each init and regular container in `*-logs.txt`
  and `*-previous-logs.txt` files
- `metadata.txt` - Resource metadata and failure context

## Environment Variables

| Variable                                  | Default                                 | Description                                     |
| ----------------------------------------- | --------------------------------------- | ----------------------------------------------- |
| `PERSIST_FAILURE_LOGS`                    | `1`                                     | Set to `0` to disable                           |
| `SEND_FAILURE_ALERTS`                     | `1`                                     | Set to `0` to disable SMTP alerts               |
| `FAILURE_ALERT_NOTIFICATIONS_ENABLED`     | `1`                                     | Set to `0` to update state without sending SMTP |
| `SEND_RECOVERY_ALERTS`                    | `0`                                     | Set to `1` for recovery mail                    |
| `FAILURE_ALERT_STATE_BACKEND`             | `file`                                  | `file` or `kubernetes-annotation`               |
| `FAILURE_ALERT_STATE_FILE`                | `/tmp/ihv-k8s-failure-alert-state.json` | JSON alert-dedupe state file                    |
| `FAILURE_ALERT_AUDIT_REQUIRED`            | `0`                                     | Fail before SMTP when audit is not configured   |
| `FAILURE_ALERT_AUDIT_URL`                 | unset                                   | Authenticated alert-delivery event endpoint     |
| `FAILURE_ALERT_AUDIT_TOKEN`               | unset                                   | Bearer token for the delivery event archive     |
| `FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS`     | `5`                                     | Per-attempt audit HTTP timeout                  |
| `FAILURE_ALERT_AUDIT_ATTEMPTS`            | `2`                                     | Prepared and accepted write attempt count       |
| `FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS` | `1`                                     | Delay between audit attempts                    |
| `LOG_S3_BUCKET`                           | `ihv-cenic`                             | S3 bucket                                       |
| `LOG_S3_PREFIX`                           | `_logs`                                 | S3 prefix                                       |
| `LOG_S3_ENDPOINT_URL`                     | `https://s3-west.nrp-nautilus.io`       | Map from the S3 Secret key                      |
| `RESOURCE_TYPE`                           | `job`/`pod`                             | Target resource type                            |
| `RESOURCE_NAME`                           | (derived from pod)                      | Target resource name                            |
| `ALERT_RESOURCE_TYPE`                     | `RESOURCE_TYPE`                         | Python-wrapper alert identity                   |
| `ALERT_RESOURCE_NAME`                     | `RESOURCE_NAME`                         | Stable Python-wrapper alert name                |
| `ALERT_RESOURCE_NAMESPACE`                | capture namespace                       | Alert identity namespace                        |
| `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`      | `5s`                                    | Pod-owner lookup timeout                        |
| `KUBECTL_RETRY_ATTEMPTS`                  | `6`                                     | Direct kubectl attempt limit                    |
| `KUBECTL_RETRY_DELAY_SECONDS`             | `10`                                    | Seconds between kubectl attempts                |
| `KUBECTL_REQUEST_TIMEOUT`                 | `30s`                                   | Direct kubectl attempt timeout                  |

## Required Secrets

Jobs need access to S3 credentials via a Kubernetes Secret:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: s3-credentials
  namespace: ihv-cenic
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: your-access-key
  AWS_SECRET_ACCESS_KEY: your-secret-key
  S3_ENDPOINT_URL: https://s3-west.nrp-nautilus.io
```

Jobs that should send SMTP alerts also mount `jhub-hub-restart-email` with `optional: true`.
That Secret supplies `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`,
`SMTP_PASSWORD`, `SMTP_FROM`, `ALERT_EMAIL_TO`, and the migration-time
`FAILURE_ALERT_NOTIFICATIONS_ENABLED` switch. Setting the switch to `0` differs from
`SEND_FAILURE_ALERTS=0`: wrappers still invoke the transition owner and persist state, but no
legacy email is sent.

The two enabled notification owners also require `FAILURE_ALERT_AUDIT_URL` and
`FAILURE_ALERT_AUDIT_TOKEN`. The shared sender refuses every SMTP delivery when that audit
transport is absent, even if a future owner enables notifications without setting the explicit
required flag. It writes a UUID-keyed `prepared` event before SMTP and updates that same
durable PostgreSQL row to `smtp-accepted` afterward. Accepted updates remain in the
transition-state outbox until the archive confirms them. Audit payloads retain message
identity, routing, subject, and transition metadata without credentials or message bodies.

The ThingsBoard/InfluxDB Prometheus bridge uses the shared failure runtime image in
`nrp-thingsboard` and mirrors those SMTP values into `ihv-prometheus-email-smtp`. Its logical
`prometheus-alert` identities use `--state-owner-*` arguments so each alert series retains
independent transition state on the single `ihv-prometheus-alert-email` CronJob annotation.
`prometheus_alert_contract.py` owns pure series identity, filtering, prior-state selection, and
operator reasons; `prometheus_alert_query.py` owns scoped PromQL/rule transport, parsing,
annotation enrichment, and bounded retries; `prometheus_alert_email_bridge.py` retains SMTP,
consecutive-failure state, outage, and CLI orchestration. The failure runtime image includes
all three owners.

The Prometheus bridge, Mac external cluster monitor, and local archive watchdog route their
explicit delivery-test commands through `send_delivery_validation_pair`. That owner forces a
temporary file state backend, enables the intentional failure and recovery notifications, and
restores the prior environment afterward, so validation cannot touch production transition
state or inherit steady-state notification suppression.

Failure-log wrappers map the `s3-credentials` Secret's `S3_ENDPOINT_URL` key directly to
`LOG_S3_ENDPOINT_URL`; they do not inherit the generic S3 endpoint setting as a fallback.

## Deployment Steps

1. Build the shared image in the cluster:

   ```bash
   FIELD_CAPTURE_COMPONENT=failure-runtime TAG=<release-tag> bash k8s/images/build_runtime_image_in_k8s.sh
   ```

2. Update all 21 shared runtime image references with the published image reference:

   ```bash
   python3 -m k8s.images.update_failure_runtime_image "$FAILURE_RUNTIME_IMAGE"
   ```

   Add `--check` to verify a release without writing files. The command preserves volume names,
   init order, comments, and formatting. It rejects invalid digests and incomplete inventories.
   The builder prints the `FAILURE_RUNTIME_IMAGE` export after publishing the image.

   Apply the affected workload manifests. This init container copies the package to an
   `emptyDir` volume before other init containers and application containers start. Application
   mounts stay read-only. To migrate an existing source volume, remove its `configMap` field
   when we set `emptyDir`. The sorter patch includes `configMap: null` for this transition.

3. Check the init container logs and a completed workload. Compare the installed source hash
   with the repository file. Remove the old source ConfigMaps only after all active Pods have
   stopped using them. Keep a workload and ConfigMap export for rollback.

The image contains the files from `failure_logging_asset_paths` and the archive deadman. Image
builds compile the Python files and check their imports. The ConfigMap generator remains
available for development and tests; production deployment does not require it.

## Monitoring

### Pair runtime and archive settings

A sender runtime update needs both archive settings in the sender container. Reference
`SENSOR_INGESTION_TOKEN` from `map-sensor-ingestion-runtime` in `ihv-cenic`. Use
`ihv-chirpstack-archive-deadman-token` in `nrp-thingsboard`. Keep each notification switch,
transition annotation and pending outbox unchanged during a runtime update.

The sorter stages the complete alert package from the shared runtime. Its wrapper starts in
`/scripts` with `PYTHONPATH=/scripts`, so alert imports select that package. The child command
adds `/work/repo` for sorter application imports. Copying only the rclone wrapper does not
update the sender package baked into the sorter image.

The local archive watchdog uses its existing heartbeat credential for the public archive
endpoint. Its deployer keeps routine SMTP notifications disabled. The external monitor has its
own archive configuration. Audit installed code and settings before updating either host
installation. Qualify the Prometheus owner separately from shell wrappers.

Use isolated failure and recovery controls before a production rollout. Verify SMTP acceptance
and archive readback for both transitions. Check accepted-outbox retry without another SMTP
send. Local fixture results do not establish production SMTP or archive availability.

### Dashboard webhook alerts

Set `FAILURE_ALERT_WEBHOOK_URL` to an HTTPS endpoint that accepts JSON with a 2xx response. Set
`FAILURE_ALERT_WEBHOOK_TOKEN` when the receiver requires a bearer token.
`FAILURE_ALERT_WEBHOOK_TIMEOUT_SECONDS` defaults to 5 and accepts values from 1 through 30.
Redirects are rejected. Payloads contain workload identity, status, notification kind, UTC
observation time, reason, exit code, and pod name. They omit captured stderr and credentials.

The webhook keeps separate transition state under the existing persistent state backend. SMTP
configuration and `FAILURE_ALERT_NOTIFICATIONS_ENABLED` control only email delivery.
`SEND_RECOVERY_ALERTS` controls recovery delivery for both channels. The wrapper switch
`SEND_FAILURE_ALERTS=0` disables the sender and thus both channels.

A failed webhook request leaves its last accepted state unchanged. A later observation can
retry while that transition still applies. Transport errors do not stop SMTP delivery. Delivery
can repeat after an ambiguous response or a failed state write. The receiver must tolerate
duplicates. Webhook delivery does not use the SMTP audit archive.

### Slack alerts

Set `SLACK_WEBHOOK_URL` through the `ihv-failure-slack` Kubernetes Secret in each workload
namespace. The incoming webhook fixes the destination workspace and channel. `SLACK_WORKSPACE`
and `SLACK_ALERT_CHANNEL` are informational labels. They do not change Slack routing. The
shared runtime sends plain-text failure and recovery messages with resource, pod, time, reason,
and exit code. It does not send captured log bodies or generic webhook bearer tokens. Slack
keeps separate transition state from SMTP and the generic webhook. Failed sends remain eligible
for retry at the next observation. `SEND_RECOVERY_ALERTS` controls recovery messages.

Production alert containers load this Secret through an optional `envFrom` reference. Keep the
webhook URL out of tracked manifests. Build and deploy the shared runtime after source changes.
The 2026-09-08 release configured 15 production CronJobs in `ihv-cenic` and `nrp-thingsboard`.
An isolated cluster Job verified HTTP 200 responses for failure and recovery, plus duplicate
suppression. Existing recovery settings remain in effect. Jobs without `SEND_RECOVERY_ALERTS=1`
send failures only.

### Retention preview and failure rates

Run the maintenance command with the existing `LOG_S3_*` and AWS credential settings:

```bash
python -m k8s.failure_logging.failure_log_maintenance --retention-days 90 \
  --output-dir tmp/failure-log-report
```

For a workstation, use the public `LOG_S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io`. The
cluster Secret can contain a hostname that resolves only inside Kubernetes.

Open `tmp/failure-log-report/index.html` to view captured failure bundles per day. The command
also writes `metrics.json`, `lifecycle-before.json`, and `lifecycle-plan.json`. The default
rate window is seven days. Use `--window-days` to change it. Multiple artifacts from one
capture count as one bundle. Missing uploads and expired bundles are absent. This rate is not
the percentage of failed runs. Successful runs have no bundle. The report is a snapshot. Run
the command again to refresh it.

The default command reads S3 and writes local files. It does not change retention. Review
`lifecycle-plan.json` before adding `--apply-retention` to the command. The apply option
replaces only the owned rule in the fetched policy and verifies the result. Other rules remain,
including overlapping rules. Do not edit the bucket policy concurrently.

The owned rule expires current objects under `_logs/` after the selected number of days. It
also expires noncurrent versions after they spend that many days as noncurrent versions. It
does not remove delete markers. The endpoint must support S3 lifecycle configuration. S3
performs expiration asynchronously, including for existing objects already past the limit. See
the
[S3 lifecycle contract](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutBucketLifecycleConfiguration.html).

Production keeps failure-log bundles indefinitely, as selected on 2026-09-08. Do not apply an
expiration policy. The live bucket had no lifecycle rules on that date. Its 390 current bundles
used 9,794,381 bytes. The median bundle used about 24 KB and the largest used about 44 KB. The
90-day command above is a preview example, not an approved production retention period.

To check for failure logs:

```bash
# Using the helper script
bash k8s/failure_logging/check_failure_logs_s3.sh

# Using AWS CLI directly
aws --endpoint-url https://s3-west.nrp-nautilus.io s3 ls s3://ihv-cenic/_logs/
```

## Benefits

1. **Automated Diagnostics**: No manual intervention needed to capture failure information
2. **Centralized Storage**: All failure logs in one S3 location with consistent structure
3. **Historical Record**: Timestamped logs enable trend analysis
4. **Debugging Efficiency**: Complete kubectl output available for troubleshooting
5. **Configurable**: Can be disabled per-job via environment variable
6. **Reusable**: Wrapper script works with any CronJob/Job
