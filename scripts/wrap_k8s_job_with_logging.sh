#!/usr/bin/env bash
set -euo pipefail

# Wrapper script for CronJobs to capture and upload failure logs to S3.
#
# This script is designed to be called as the main entrypoint for a CronJob.
# It wraps the actual job command, captures its exit status, and if the job
# fails, it collects kubectl describe/logs output and uploads it to S3.
#
# Usage:
#   wrap_k8s_job_with_logging.sh <actual-command> [args...]
#
# Environment:
#   LOG_S3_BUCKET        Destination bucket (default: ihv-cenic).
#   LOG_S3_PREFIX        Destination prefix (default: _logs).
#   LOG_S3_ENDPOINT_URL  Optional S3 endpoint override.
#   S3_ENDPOINT_URL      Fallback endpoint.
#   PERSIST_FAILURE_LOGS Set to 0 to disable failure log capture.
#   JOB_NAME             Name of the job (default: from POD_NAME or hostname).
#   RESOURCE_TYPE        k8s resource type (default: job).
#   NAMESPACE            k8s namespace (default: from POD_NAMESPACE or ihv-cenic).
#
# The script will:
# 1. Run the provided command
# 2. If it succeeds (exit 0), exit normally
# 3. If it fails, capture kubectl diagnostics and upload to S3
# 4. Exit with the original command's exit code

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Load common helpers
if [[ -f "${SCRIPT_DIR}/job_failure_logging_common.sh" ]]; then
    # shellcheck source=/dev/null
    source "${SCRIPT_DIR}/job_failure_logging_common.sh"
fi

# Defaults
namespace="${POD_NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}"
job_name="${JOB_NAME:-${POD_NAME:-$(hostname)}}"
resource_type="${RESOURCE_TYPE:-job}"
bucket="${LOG_S3_BUCKET:-ihv-cenic}"
prefix="${LOG_S3_PREFIX:-_logs}"
endpoint_url="${LOG_S3_ENDPOINT_URL:-${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}}"
persist_logs="${PERSIST_FAILURE_LOGS:-1}"

# Load S3 credentials if not present
if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
    if command -v kubectl >/dev/null 2>&1; then
        secret_name="${PERSIST_K8S_SECRET_NAME:-s3-credentials}"
        field_val="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_ACCESS_KEY_ID}' 2>/dev/null || true)
        if [[ -n "${field_val}" ]]; then
            AWS_ACCESS_KEY_ID="$(echo "${field_val}" | base64 -D 2>/dev/null || echo "${field_val}" | base64 --decode 2>/dev/null || true)"
            export AWS_ACCESS_KEY_ID
        fi
        field_val="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_SECRET_ACCESS_KEY}' 2>/dev/null || true)"
        if [[ -n "${field_val}" ]]; then
            AWS_SECRET_ACCESS_KEY="$(echo "${field_val}" | base64 -D 2>/dev/null || echo "${field_val}" | base64 --decode 2>/dev/null || true)"
            export AWS_SECRET_ACCESS_KEY
        fi
        if [[ -z "${S3_ENDPOINT_URL:-}" ]]; then
            field_val="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.S3_ENDPOINT_URL}' 2>/dev/null || true)"
            if [[ -n "${field_val}" ]]; then
                S3_ENDPOINT_URL="$(echo "${field_val}" | base64 -D 2>/dev/null || echo "${field_val}" | base64 --decode 2>/dev/null || true)"
                export S3_ENDPOINT_URL
                endpoint_url="${S3_ENDPOINT_URL}"
            fi
        fi
    fi
fi

# Capture command output and exit status
exit_code=0
"$@" || exit_code=$?

if [[ "${exit_code}" -eq 0 ]]; then
    echo "Job completed successfully"
    exit 0
fi

echo "Job failed with exit code ${exit_code}"

if [[ "${persist_logs}" == "0" ]]; then
    echo "Failure log capture disabled (PERSIST_FAILURE_LOGS=0)"
    exit "${exit_code}"
fi

# Capture failure diagnostics
timestamp="$(date -u +%Y%m%d-%H%M%S)"
bundle_dir="$(mktemp -d)"
trap 'rm -rf "${bundle_dir}"' EXIT

echo "Capturing failure diagnostics to ${bundle_dir}"

# Capture kubectl describe
kubectl -n "${namespace}" describe "${resource_type}/${job_name}" >"${bundle_dir}/describe.txt" 2>&1 || true

# Capture pod logs if this is a job
if [[ "${resource_type}" == "job" ]]; then
    kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o wide >"${bundle_dir}/pods.txt" 2>&1 || true
    kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --timestamps --tail=2000 >"${bundle_dir}/logs.txt" 2>&1 || true
fi

# Write metadata
cat >"${bundle_dir}/metadata.txt" <<EOF
resource_type=${resource_type}
resource_name=${job_name}
namespace=${namespace}
exit_code=${exit_code}
timestamp=${timestamp}
command=$*
EOF

# Upload to S3 if aws CLI is available and credentials exist
if command -v aws >/dev/null 2>&1 && [[ -n "${AWS_ACCESS_KEY_ID:-}" && -n "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
    s3_path="s3://${bucket}/${prefix}/${resource_type}/${namespace}/${job_name}/${timestamp}/"
    echo "Uploading failure logs to ${s3_path}"
    aws --endpoint-url "${endpoint_url}" s3 cp --recursive "${bundle_dir}/" "${s3_path}" || {
        echo "WARNING: Failed to upload failure logs to S3" >&2
    }
else
    echo "WARNING: aws CLI not available or credentials missing; failure logs captured locally only" >&2
    echo "Bundle location: ${bundle_dir}" >&2
fi

exit "${exit_code}"
