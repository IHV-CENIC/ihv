# Kubernetes Failure Logging Infrastructure

This directory contains the ConfigMap and related manifests for capturing and uploading
Kubernetes job/pod/deployment failure logs to S3.

## Overview

When a Kubernetes CronJob or Job fails, it's important to capture diagnostic information
(kubectl describe, kubectl logs, etc.) for troubleshooting. This infrastructure automatically
captures that information and uploads it to `s3://ihv-cenic/_logs/` with a structured naming
convention:

```
s3://ihv-cenic/_logs/<resource-type>/<namespace>/<resource-name>/<timestamp>/
```

## Components

### ConfigMap: `k8s-failure-logging-scripts`

Contains the scripts needed for failure log capture:

- `persist_k8s_failure_logs.sh` - Main script to capture and upload failure diagnostics
- `job_failure_logging_common.sh` - Shared helper functions

### Wrapper Script: `scripts/wrap_k8s_job_with_logging.sh`

A wrapper that can be sourced in CronJob containers to automatically capture failures. It:

1. Runs the actual job command
2. On failure, captures kubectl describe/logs output
3. Uploads the bundle to S3
4. Exits with the original command's exit code

## Usage

### Option 1: Source the Wrapper in Your CronJob

Add this to your CronJob container's command:

```yaml
containers:
  - name: my-job
    image: my-image
    command: ["sh", "-lc"]
    args:
      - |
        if [[ -f /scripts/wrap_k8s_job_with_logging.sh ]]; then
          export JOB_NAME="my-cronjob-name"
          export RESOURCE_TYPE="cronjob"
          source /scripts/wrap_k8s_job_with_logging.sh || true
        fi

        # Your actual job command here
        python /app/my_script.py
    volumeMounts:
      - name: scripts-volume
        mountPath: /scripts
        readOnly: true
    env:
      - name: PERSIST_FAILURE_LOGS
        value: "1"
      - name: LOG_S3_BUCKET
        value: "ihv-cenic"
      - name: LOG_S3_PREFIX
        value: "_logs"
    envFrom:
      - secretRef:
          name: s3-credentials # Must contain AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, S3_ENDPOINT_URL
volumes:
  - name: scripts-volume
    configMap:
      name: k8s-failure-logging-scripts
      defaultMode: 493 # 0755 in decimal
```

### Option 2: Call the Persist Script Directly

In your job's error handler:

```bash
/scripts/persist_k8s_failure_logs.sh job my-job-name ihv-cenic --reason "Processing failed" --tail 2000
```

## Environment Variables

| Variable               | Default                           | Description                                   |
| ---------------------- | --------------------------------- | --------------------------------------------- |
| `PERSIST_FAILURE_LOGS` | `1`                               | Set to `0` to disable failure log capture     |
| `LOG_S3_BUCKET`        | `ihv-cenic`                       | S3 bucket for log storage                     |
| `LOG_S3_PREFIX`        | `_logs`                           | Prefix path within the bucket                 |
| `LOG_S3_ENDPOINT_URL`  | (from secret)                     | S3 endpoint URL override                      |
| `S3_ENDPOINT_URL`      | `https://s3-west.nrp-nautilus.io` | Fallback S3 endpoint                          |
| `JOB_NAME`             | (from POD_NAME)                   | Name of the job for log path                  |
| `RESOURCE_TYPE`        | `job`                             | Kubernetes resource type (job/pod/deployment) |
| `NAMESPACE`            | `ihv-cenic`                       | Kubernetes namespace                          |

## Required Secrets

The job needs access to S3 credentials. These should be provided via a Kubernetes Secret:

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

The secret is mounted via `envFrom` in the CronJob spec.

## Applying the ConfigMap

```bash
kubectl -n ihv-cenic apply -f notebooks/k8s/k8s-failure-logging-scripts.configmap.yaml
```

## Viewing Failure Logs

Use the provided check script:

```bash
bash scripts/check_failure_logs_s3.sh
```

Or directly with AWS CLI:

```bash
aws --endpoint-url https://s3-west.nrp-nautilus.io s3 ls s3://ihv-cenic/_logs/
```

## Examples

- `storage/k8s/s3-to-cephfs-cronjob.yaml` - Nightly S3 to CephFS sync job
- `notebooks/k8s/jhub-hub-restart.yaml` - Bi-daily JupyterHub hub restart job

## Troubleshooting

### No logs appearing in S3

1. Check that `PERSIST_FAILURE_LOGS=1` in the job environment
2. Verify S3 credentials are correctly loaded from the secret
3. Check the job's stderr output for upload errors
4. Run `scripts/check_failure_logs_s3.sh` to verify S3 connectivity

### ConfigMap not found

Ensure the ConfigMap is applied to the correct namespace:

```bash
kubectl -n ihv-cenic get configmap k8s-failure-logging-scripts
```

### Permission denied on script execution

The ConfigMap volume must have `defaultMode: 493` (0755 in octal) to make scripts executable.
