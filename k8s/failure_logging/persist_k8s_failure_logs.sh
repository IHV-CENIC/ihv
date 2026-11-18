#!/usr/bin/env bash
set -euo pipefail

# Purpose: Coordinate failure-log capture and upload for one Kubernetes resource.
# Usage: k8s/failure_logging/persist_k8s_failure_logs.sh <job|pod|deployment|statefulset> <name> [namespace] [--reason <text>] [--tail <lines>]
# Environment: LOG_S3_* controls S3 upload; PERSIST_LOAD_K8S_SECRET can load missing credentials.
# Notes: Capture, credential lookup, and AWS upload implementation live in direct sourced owners.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=k8s/failure_logging/failure_logging_path_common.sh
source "${script_dir}/failure_logging_path_common.sh"
# shellcheck source=k8s/failure_logging/k8s_failure_log_capture.sh
source "${script_dir}/k8s_failure_log_capture.sh"
# shellcheck source=k8s/failure_logging/failure_log_k8s_credentials.sh
source "${script_dir}/failure_log_k8s_credentials.sh"
# shellcheck source=k8s/failure_logging/failure_log_aws_upload.sh
source "${script_dir}/failure_log_aws_upload.sh"

usage() {
    echo "Usage: $0 <job|pod|deployment|statefulset> <resource-name> [namespace] [--reason <text>] [--tail <lines>]" >&2
    echo "Defaults: namespace=\${K8S_NAMESPACE:-ihv-cenic}, tail=2000, bucket=\${LOG_S3_BUCKET:-ihv-cenic}" >&2
}

resource_type="${1:-}"
resource_name="${2:-}"
namespace="${3:-${K8S_NAMESPACE:-ihv-cenic}}"
shift_count=0
if [[ -n "${resource_type}" ]]; then
    shift_count=$((shift_count + 1))
fi
if [[ -n "${resource_name}" ]]; then
    shift_count=$((shift_count + 1))
fi
if [[ -n "${3:-}" ]]; then
    shift_count=$((shift_count + 1))
fi
shift "${shift_count}" || true

reason='resource triage capture'
tail_lines='2000'
while [[ $# -gt 0 ]]; do
    case "$1" in
        --reason)
            reason="$2"
            shift 2
            ;;
        --tail)
            tail_lines="$2"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage
            exit 2
            ;;
    esac
done

if [[ -z "${resource_type}" || -z "${resource_name}" ]]; then
    usage
    exit 2
fi

case "${resource_type}" in
    job|pod|deployment|statefulset)
        ;;
    *)
        echo "Unsupported resource type: ${resource_type}" >&2
        usage
        exit 2
        ;;
esac

failure_log_require_command kubectl
failure_log_load_k8s_s3_credentials "${namespace}"

bucket="${LOG_S3_BUCKET:-ihv-cenic}"
prefix="$(failure_log_normalize_prefix "${LOG_S3_PREFIX:-_logs}")"
endpoint_url="${LOG_S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"
if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
    echo "WARNING: S3 credentials not set and could not be loaded from k8s secret; upload will fail." >&2
    echo "  Ensure kubectl is configured for namespace '${namespace}' or set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY." >&2
fi
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
safe_type="$(failure_log_slugify_path_component "${resource_type}")"
safe_namespace="$(failure_log_slugify_path_component "${namespace}")"
safe_name="$(failure_log_slugify_path_component "${resource_name}")"
s3_key_prefix="$(failure_log_object_prefix "${prefix}" "${resource_type}" "${namespace}" "${resource_name}" "${timestamp}")"
s3_uri="s3://${bucket}/${s3_key_prefix}/"

bundle_root="${LOG_CAPTURE_DIR:-}"
cleanup_bundle='1'
if [[ -n "${bundle_root}" ]]; then
    mkdir -p "${bundle_root}"
    bundle_dir="${bundle_root%/}/${safe_type}-${safe_namespace}-${safe_name}-${timestamp}"
    mkdir -p "${bundle_dir}"
    cleanup_bundle='0'
else
    bundle_dir="$(mktemp -d "${TMPDIR:-/tmp}/ihv-k8s-logs.XXXXXX")"
fi
trap 'if [[ "${cleanup_bundle}" == "1" ]]; then rm -rf "${bundle_dir}"; fi' EXIT

failure_log_write_metadata \
    "${bundle_dir}/metadata.txt" \
    "${resource_type}" \
    "${resource_name}" \
    "${namespace}" \
    "${reason}" \
    "${timestamp}" \
    "${bucket}" \
    "${prefix}"
failure_log_capture_resource_bundle \
    "${bundle_dir}" \
    "${namespace}" \
    "${resource_type}" \
    "${resource_name}" \
    "${tail_lines}"

if failure_log_upload_bundle "${bundle_dir}" "${s3_uri}" "${endpoint_url}"; then
    echo "Persisted failure logs to ${s3_uri}" >&2
    exit 0
fi

cleanup_bundle='0'
echo "WARNING: failed to upload failure logs; local bundle kept at ${bundle_dir}" >&2
exit 1
