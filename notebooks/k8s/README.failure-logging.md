# Kubernetes Failure Logging Infrastructure

This directory contains image-based workload manifests for capturing and uploading Kubernetes
job/pod/deployment/statefulset failure logs to S3.

## Overview

A failed Kubernetes CronJob or Job needs diagnostic information for troubleshooting, such as
`kubectl describe` and `kubectl logs` output. This infrastructure captures that information and
uploads it to `s3://ihv-cenic/_logs/` under a structured naming convention:

```text
s3://ihv-cenic/_logs/<resource-type>/<namespace>/<resource-name>/<timestamp>/
```

The wrappers are split by image family, because the stock `kubectl`,
`python:3.15.3-alpine3.25`, and `rclone/rclone:1.76.1` images cannot all execute the same
helper stack:

- Bash-capable restart jobs use `wrap_k8s_job_with_logging.sh` with the pinned `alpine/k8s`
  helper image
- Python jobs use `run_with_python_failure_logging.py` plus
  `k8s.failure_logging.persist_k8s_failure_logs`
- Rclone/shell sync jobs use `run_with_rclone_failure_logging.sh`

## Runtime and validation surface

The checked-in restart manifests share `alpine/k8s:1.34.9`, whose Bash, kubectl, Python, AWS
CLI, curl, and jq surface serves every restart workload. Restart CronJobs request and limit
`500m` CPU / `512Mi` memory so diagnostic capture can complete while satisfying the cluster
request/limit ratio policy.

The apply helper lives at `k8s/failure_logging/apply_restart_failure_logging_manifests.sh`,
with the restart validation manifest at
`notebooks/k8s/failure-log-validation-restart.job.yaml`. The reusable validation RBAC and the
Python/rclone validation Jobs live at `notebooks/k8s/failure-log-validation.rbac.yaml` and
`notebooks/k8s/failure-log-validation-python-rclone/`.

SMTP alerts are transition-based. The wrappers report both failing and successful child
commands to `k8s.alerting.send_failure_alert`. The helper sends a failure email only when the
stored workload state moves from OK/unknown to failing. Repeated failing runs update the state
backend but do not resend mail. Set `SEND_RECOVERY_ALERTS=1` when a workload should also send a
recovery email on failing-to-OK transitions. The default `file` backend needs a persistent
writable mount for cross-pod dedupe. Python-wrapped CronJobs may instead select
`kubernetes-annotation`, pass a stable CronJob through `ALERT_RESOURCE_*`, and grant that pod
`get`/`patch` access to the named CronJob while leaving `RESOURCE_*` tied to diagnostic
capture.

## Components

### Runtime image: `ihv-failure-runtime`

The image holds the failure-logging scripts and modules below `/opt/ihv-runtime`. An
`install-runtime-scripts` init container copies them into an `emptyDir` volume. The workload
containers mount that volume read-only at `/scripts` and set `PYTHONPATH=/scripts`.
[failure_logging_asset_paths.sh](../../k8s/failure_logging/failure_logging_asset_paths.sh)
lists the repo-relative assets that make up the shared failure-logging package. The package
contains these files:

- `failure_logging_path_common.sh` - Shared failure-log paths, reasons, alerts, and command
  check
- `k8s_failure_log_capture.sh` - Bash kubectl capture helpers for jobs, pods, and controllers
- `failure_log_k8s_credentials.sh` - Optional Kubernetes Secret lookup for missing S3
  credentials
- `k8s/runtime/k8s_secret_values.sh` - Shared Bash reader that the credential lookup uses for
  each Secret value
- `failure_log_aws_upload.sh` - AWS CLI uploader for one captured bundle
- `persist_k8s_failure_logs.sh` - CLI coordinator for Bash capture, credentials, and upload
- `k8s.failure_logging.failure_log_upload_settings` - Python-native S3 environment, credential,
  and canonical object-prefix policy
- `k8s.failure_logging.failure_log_upload` - Python-native direct path-style SigV4 upload
  transport
- `k8s.runtime.k8s_service_account` - In-cluster authentication and read-only Kubernetes API
  transport
- `k8s.failure_logging.k8s_failure_bundle_artifacts` - Stable JSON/text and per-Pod
  container-log artifacts
- `k8s.failure_logging.k8s_failure_capture` - typed Job/controller selection,
  dependent-resource capture, and shared selected-Pod traversal
- `k8s.failure_logging.persist_k8s_failure_logs` - Python-native capture CLI and S3 uploader
  for Python jobs
- `k8s.alerting.state` - JSON state persistence for workload alert transitions
- `k8s.alerting.state_kubernetes` - In-cluster CronJob annotation state backend
- `k8s.alerting.state_runtime` - Selects the local file or Kubernetes annotation state store.
  Both stores have the same `load` and `write` methods
- `k8s.alerting.threads` - Email thread rules: one subject for each alert incident, or one
  generic subject for warnings
- `k8s.alerting.notification` - Transition selection and SMTP message composition
- `k8s.alerting.smtp` - SMTP configuration, security, authentication, and delivery
- `k8s.alerting.delivery` - Audited send ordering that makes an accepted delivery recoverable
  after a crash
- `k8s.alerting.send_failure_alert` - Shared SMTP failure-alert sender used by wrapper
  entrypoints and coordinator for the direct state runtime, notification, delivery, and
  transport owners
- `job_failure_logging_common.sh` - Shared target-resolution functions, a single bounded and
  fail-soft pod-owner lookup, and the colocated Bash persistence entrypoint
- `run_kubectl_with_retry.sh` - Bounded direct-kubectl retries with a fresh projected token on
  every in-cluster attempt
- `wrap_k8s_job_with_logging.sh` - Bash wrapper entrypoint for restart jobs. Direct kubectl
  children use the retry helper, final alerts include a uniquely captured child stderr file,
  and exit cleanup removes that file
- `run_with_python_failure_logging.py` - Python wrapper entrypoint for Python jobs
- `run_with_rclone_failure_logging.sh` - Shell wrapper entrypoint for rclone/sync jobs

### Bash Wrapper: `k8s/failure_logging/wrap_k8s_job_with_logging.sh`

A wrapper that can be used as the container entrypoint for restart jobs. It:

1. Resolves the target job/deployment/statefulset through one bounded lookup, or falls back to
   the current pod when the API is unavailable
2. Runs the actual job command, retrying direct kubectl operations with refreshed credentials
3. Captures kubectl describe/logs output for that target
4. Uploads the bundle to S3
5. Sends an SMTP alert when the optional alert Secret is mounted
6. Exits with the exit code of the original command

## Usage

Every option needs `install-runtime-scripts` as the first init container and the
`scripts-volume` `emptyDir` volume. Mount that volume read-only at `/scripts` and set
`PYTHONPATH=/scripts` in the workload container. Option 1 shows this Pod wiring.

### Option 1: Restart Jobs on the `alpine/k8s` Image

Add the `install-runtime-scripts` init container and the wrapper command to our CronJob Pod.
Copy the init container from a current manifest, such as
`ingestion/deploy/dagster/k8s/dagster-restart.yaml`. That copy keeps the image digest, security
context, and resources.

```yaml
initContainers:
  - name: install-runtime-scripts
    image: gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:<digest>
    command: ["/bin/sh", "-ec"]
    args: ["cp -R /opt/ihv-runtime/. /runtime/"]
    volumeMounts:
      - name: scripts-volume
        mountPath: /runtime
containers:
  - name: my-job
    image: my-image
    command: ["/scripts/k8s/failure_logging/wrap_k8s_job_with_logging.sh", "sh", "-lc"]
    args:
      - |
        # Your actual job command here
        python /app/my_script.py
    volumeMounts:
      - name: scripts-volume
        mountPath: /scripts
        readOnly: true
    env:
      - name: PYTHONPATH
        value: "/scripts"
      - name: PERSIST_FAILURE_LOGS
        value: "1"
      - name: LOG_S3_BUCKET
        value: "ihv-cenic"
      - name: LOG_S3_PREFIX
        value: "_logs"
      - name: LOG_S3_ENDPOINT_URL
        valueFrom:
          secretKeyRef:
            name: s3-credentials
            key: S3_ENDPOINT_URL
      - name: POD_NAME
        valueFrom:
          fieldRef:
            fieldPath: metadata.name
      - name: POD_NAMESPACE
        valueFrom:
          fieldRef:
            fieldPath: metadata.namespace
      - name: RESOURCE_TYPE
        value: "deployment" # Optional override for deployment/statefulset restart jobs
      - name: RESOURCE_NAME
        value: "my-deployment"
    envFrom:
      - secretRef:
          name: s3-credentials # Supplies AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY
      - secretRef:
          name: jhub-hub-restart-email
          optional: true
    resources:
      requests:
        cpu: "500m"
        memory: "512Mi"
      limits:
        cpu: "500m"
        memory: "512Mi"
volumes:
  - name: scripts-volume
    emptyDir: {}
```

### Option 2: Python Jobs via the Python Wrapper

Use the Python wrapper in images like `python:3.15.3-alpine3.25`. These images can talk to the
Kubernetes API directly but do not carry `kubectl` or the AWS CLI:

```yaml
containers:
  - name: safe-restart
    image: python:3.15.3-alpine3.25
    command:
      [
        "python",
        "-m",
        "k8s.failure_logging.run_with_python_failure_logging",
        "--",
        "python",
        "-u",
        "-c",
      ]
    env:
      - name: PERSIST_FAILURE_LOGS
        value: "1"
      - name: LOG_S3_BUCKET
        value: "ihv-cenic"
      - name: LOG_S3_PREFIX
        value: "_logs"
      - name: RESOURCE_TYPE
        value: "statefulset"
      - name: RESOURCE_NAME
        value: "qdrant"
    envFrom:
      - secretRef:
          name: s3-credentials
      - secretRef:
          name: jhub-hub-restart-email
          optional: true
```

### Option 3: Rclone/Sync Jobs via the Shell Wrapper

Use the rclone wrapper in shell-driven sync/sorter jobs that already carry `sh` and `rclone`:

```yaml
containers:
  - name: sync
    image: rclone/rclone:1.76.1
    command: ["/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh", "sh", "-lc"]
```

### Option 4: Call the Persist Script Directly

In our job error handler:

```bash
/scripts/k8s/failure_logging/persist_k8s_failure_logs.sh statefulset my-statefulset ihv-cenic --reason "Processing failed" --tail 2000
```

## Environment Variables

| Variable                              | Default                                 | Description                                     |
| ------------------------------------- | --------------------------------------- | ----------------------------------------------- |
| `PERSIST_FAILURE_LOGS`                | `1`                                     | Set to `0` to disable failure log capture       |
| `SEND_FAILURE_ALERTS`                 | `1`                                     | Set to `0` to disable SMTP alerts               |
| `FAILURE_ALERT_NOTIFICATIONS_ENABLED` | `1`                                     | Set to `0` to persist state without SMTP        |
| `SEND_RECOVERY_ALERTS`                | `0`                                     | Set to `1` to send failing-to-OK mail           |
| `FAILURE_ALERT_STATE_BACKEND`         | `file`                                  | `file` or `kubernetes-annotation`               |
| `FAILURE_ALERT_STATE_FILE`            | `/tmp/ihv-k8s-failure-alert-state.json` | JSON state used for alert dedupe                |
| `LOG_S3_BUCKET`                       | `ihv-cenic`                             | S3 bucket for log storage                       |
| `LOG_S3_PREFIX`                       | `_logs`                                 | Prefix path within the bucket                   |
| `LOG_S3_ENDPOINT_URL`                 | `https://s3-west.nrp-nautilus.io`       | Failure-log endpoint. Map Secret key explicitly |
| `RESOURCE_TYPE`                       | `job` or `pod`                          | Target resource type override                   |
| `RESOURCE_NAME`                       | (derived from the pod when possible)    | Target resource name override                   |
| `ALERT_RESOURCE_TYPE`                 | `RESOURCE_TYPE`                         | Python-wrapper stable alert resource type       |
| `ALERT_RESOURCE_NAME`                 | `RESOURCE_NAME`                         | Python-wrapper stable alert resource name       |
| `ALERT_RESOURCE_NAMESPACE`            | capture namespace                       | Python-wrapper alert namespace                  |
| `POD_NAME`                            | (from `metadata.name`)                  | Lets the wrapper resolve the current Job        |
| `POD_NAMESPACE`                       | (from `metadata.namespace`)             | Namespace override for the capture target       |
| `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`  | `5s`                                    | Single pod-owner lookup timeout                 |
| `KUBECTL_RETRY_ATTEMPTS`              | `6`                                     | Direct kubectl attempt limit                    |
| `KUBECTL_RETRY_DELAY_SECONDS`         | `10`                                    | Seconds between kubectl attempts                |
| `KUBECTL_REQUEST_TIMEOUT`             | `30s`                                   | Per-attempt direct-kubectl timeout              |

## Required Secrets

The job needs access to S3 credentials. Supply them through a Kubernetes Secret:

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

Map the Secret `S3_ENDPOINT_URL` key explicitly to `LOG_S3_ENDPOINT_URL` for every failure-log
wrapper. Credentials may still be supplied through `envFrom`. Generic S3 settings are not
failure-log configuration fallbacks.

Wrapper-based CronJobs also read the optional `jhub-hub-restart-email` Secret for SMTP failure
alerts. The live Gmail-backed secret is built from local `.env` values without committing
credentials:

| Secret key       | Value source or literal                  |
| ---------------- | ---------------------------------------- |
| `SMTP_HOST`      | `smtp.gmail.com`                         |
| `SMTP_PORT`      | `587`                                    |
| `SMTP_SECURITY`  | `starttls`                               |
| `SMTP_USERNAME`  | `.env` `GMAIL_USER`                      |
| `SMTP_PASSWORD`  | `.env` `GMAIL_PASS`                      |
| `SMTP_FROM`      | `.env` `GMAIL_USER`                      |
| `ALERT_EMAIL_TO` | `.env` `ALERT_RCPT` comma-separated list |

The bash and rclone wrapper entrypoints invoke the alert helper with `python3` or `python` when
one is available in the container image. Images without a Python runtime still upload failure
bundles and log that SMTP alerting was skipped.

During the Prometheus dual-run migration, the shared Secret sets
`FAILURE_ALERT_NOTIFICATIONS_ENABLED=0`. This preserves wrapper execution, S3 diagnostics, and
transition state while preventing duplicate legacy email. The Prometheus bridge and external
cluster monitor explicitly enable their independent notification paths.

For file-backed CronJob-to-CronJob dedupe, set `FAILURE_ALERT_STATE_FILE` to a persistent
writable mount shared by that workload family. The default `/tmp` state file only dedupes
repeated helper calls inside one pod lifetime. For a Python-wrapped CronJob that should not
depend on a PVC, set `FAILURE_ALERT_STATE_BACKEND=kubernetes-annotation`, set
`ALERT_RESOURCE_TYPE=cronjob` plus the stable name, and grant resource-named `get`/`patch` RBAC
for that CronJob.

Python 3.13 and newer enable OpenSSL strict-X.509 validation by default. The shared
`k8s_service_account.py` helper keeps CA and hostname validation enabled while disabling only
that strict flag for the Nautilus service-account CA, whose legacy certificate has no Authority
Key Identifier. Python-wrapped jobs that call the Kubernetes API should import this helper
instead of constructing their own TLS context.

All wrapper families use the same object-prefix shape:
`<prefix>/<resource-type>/<namespace>/<resource-name>/<timestamp>`. The shared shell helper and
the Python upload helper both trim leading/trailing prefix slashes, replace unsupported
resource path characters with `-`, and use `unknown` for empty segments.

Production workloads use the pinned failure runtime image. See the
[image deployment steps](../../k8s/FAILURE_LOGGING_IMPLEMENTATION.md#deployment-steps).

## Restart-Family Rollout Helper

Apply the pinned upstream runtime and run the controlled failure validation:

```bash
bash k8s/failure_logging/apply_restart_failure_logging_manifests.sh
```

That reapplies the restart-family manifests and recreates the controlled restart validation Job
from `notebooks/k8s/failure-log-validation-restart.job.yaml`, after first applying the shared
validation RBAC from `notebooks/k8s/failure-log-validation.rbac.yaml`. Set
`RUN_VALIDATION_JOB=0` when we only want to reapply the manifests without recreating the
validation Job. The helper applies each manifest as `HEAD` holds it, with
`k8s/dev/apply_committed.py`, so a working edit goes live only after its commit.

The reusable Python/rclone validation Jobs are checked in at
`notebooks/k8s/failure-log-validation-python-rclone/`. The folder holds the Jobs and the script
of the Python Job. Apply the folder as `HEAD` holds it, so the script ConfigMap gets its hash:

```bash
python3 -m k8s.dev.apply_committed apply notebooks/k8s/failure-log-validation.rbac.yaml \
  notebooks/k8s/failure-log-validation-python-rclone
```

## Viewing Failure Logs

Use the check script:

```bash
bash k8s/failure_logging/check_failure_logs_s3.sh
```

Or directly with AWS CLI:

```bash
aws --endpoint-url https://s3-west.nrp-nautilus.io s3 ls s3://ihv-cenic/_logs/
```

## Examples

- `storage/k8s/s3-to-cephfs-cronjob.yaml` - Nightly S3 to CephFS sync job via the rclone
  wrapper
- `../mcp/k8s/qdrant.yaml` - Qdrant safe restart via the Python wrapper
- `notebooks/k8s/jhub-hub-restart.yaml` - Bi-daily JupyterHub hub restart via the Python
  wrapper
- `storage/k8s/cephfs-webdav-restart.yaml` - Restart-tools image using the bash wrapper

## Troubleshooting

### No logs appearing in S3

1. Check that `PERSIST_FAILURE_LOGS=1` in the job environment
2. Verify S3 credentials are correctly loaded from the secret
3. Check the job stderr output for upload errors
4. Run `k8s/failure_logging/check_failure_logs_s3.sh` to verify S3 connectivity

### Runtime scripts not found

Check that the `install-runtime-scripts` init container completed and that the workload
container mounts `scripts-volume` at `/scripts`:

```bash
kubectl -n ihv-cenic describe pod <pod-name>
```

### Permission denied on script execution

The image build makes every `k8s/**/*.sh` file executable. The `install-runtime-scripts` init
container keeps those modes when it copies the files. A script without an executable bit came
from an older image. Pin the current `ihv-failure-runtime` digest.
