#!/usr/bin/env bash
set -euo pipefail

# Diagnostic helper: list S3 failure log bundles in s3://<bucket>/<prefix>/.
#
# Auto-loads S3 credentials from the k8s Secret when not already in the environment
# (same mechanism used by persist_k8s_failure_logs.sh).
#
# Usage:
#   scripts/check_failure_logs_s3.sh [--bucket <name>] [--prefix <prefix>] \
#     [--namespace <ns>] [--secret <name>]
#
# Environment:
#   LOG_S3_BUCKET            Bucket to inspect (default: ihv-cenic).
#   LOG_S3_PREFIX            Prefix to list (default: _logs).
#   LOG_S3_ENDPOINT_URL      S3 endpoint override.
#   S3_ENDPOINT_URL          Fallback endpoint.
#   AWS_ACCESS_KEY_ID        S3 access key (auto-loaded from k8s Secret when absent).
#   AWS_SECRET_ACCESS_KEY    S3 secret key (auto-loaded from k8s Secret when absent).
#   K8S_NAMESPACE            Namespace used for k8s Secret lookup (default: ihv-cenic).
#   PERSIST_K8S_SECRET_NAME  Secret name to read credentials from (default: s3-credentials).

bucket="${LOG_S3_BUCKET:-${S3_BUCKET:-ihv-cenic}}"
prefix="${LOG_S3_PREFIX:-_logs}"
prefix="${prefix#/}"
prefix="${prefix%/}"
namespace="${K8S_NAMESPACE:-ihv-cenic}"
secret_name="${PERSIST_K8S_SECRET_NAME:-s3-credentials}"

while [[ $# -gt 0 ]]; do
	case "$1" in
		--bucket)   bucket="$2";    shift 2 ;;
		--prefix)   prefix="$2";    shift 2 ;;
		--namespace) namespace="$2"; shift 2 ;;
		--secret)   secret_name="$2"; shift 2 ;;
		-h|--help)
			echo "Usage: $0 [--bucket <name>] [--prefix <prefix>] [--namespace <ns>] [--secret <name>]" >&2
			exit 0
			;;
		*) echo "Unknown option: $1" >&2; exit 2 ;;
	esac
done

# _b64dec decodes a base64 value, handling GNU and BSD/macOS base64 variants.
_b64dec() {
	local v="$1"
	[[ -z "${v}" ]] && return 0
	if base64 --decode >/dev/null 2>&1 <<<"${v}"; then
		base64 --decode <<<"${v}"
	else
		base64 -D <<<"${v}"
	fi
}

# Load S3 credentials from the k8s Secret when not already in the environment.
if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
	if command -v kubectl >/dev/null 2>&1; then
		echo "Loading S3 credentials from k8s Secret '${secret_name}' (ns: ${namespace}) ..." >&2
		field_val="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_ACCESS_KEY_ID}' 2>/dev/null || true)"
		AWS_ACCESS_KEY_ID="$(_b64dec "${field_val}")"
		export AWS_ACCESS_KEY_ID
		field_val="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_SECRET_ACCESS_KEY}' 2>/dev/null || true)"
		AWS_SECRET_ACCESS_KEY="$(_b64dec "${field_val}")"
		export AWS_SECRET_ACCESS_KEY
		if [[ -z "${S3_ENDPOINT_URL:-}" ]]; then
			field_val="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.S3_ENDPOINT_URL}' 2>/dev/null || true)"
			S3_ENDPOINT_URL="$(_b64dec "${field_val}")"
			export S3_ENDPOINT_URL
		fi
	else
		echo "WARNING: kubectl not found; cannot auto-load credentials." >&2
	fi
else
	echo "Using S3 credentials from environment." >&2
fi

endpoint_url="${LOG_S3_ENDPOINT_URL:-${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}}"

if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
	echo "ERROR: AWS S3 credentials not available." >&2
	echo "  Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or ensure kubectl can reach" >&2
	echo "  the cluster and that Secret '${secret_name}' exists in namespace '${namespace}'." >&2
	echo "  Check: kubectl -n ${namespace} get secret ${secret_name}" >&2
	exit 1
fi

if ! command -v aws >/dev/null 2>&1; then
	echo "ERROR: aws CLI not found. Install the AWS CLI to use this script." >&2
	exit 1
fi

aws_cmd=(aws --endpoint-url "${endpoint_url}")
s3_path="s3://${bucket}/${prefix}/"

echo ""
echo "S3 failure log check"
echo "  path:     ${s3_path}"
echo "  endpoint: ${endpoint_url}"
echo ""

set +e
aws_output="$(
	AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}" \
	AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}" \
	"${aws_cmd[@]}" s3 ls --recursive "${s3_path}" 2>&1
)"
aws_exit=$?
set -e

if [[ ${aws_exit} -ne 0 ]]; then
	echo "ERROR: Failed to list ${s3_path}" >&2
	echo "${aws_output}" >&2
	echo "" >&2
	echo "Possible reasons:" >&2
	echo "  1. No jobs have failed yet, so the prefix does not exist in S3." >&2
	echo "  2. S3 credentials are incorrect or expired." >&2
	echo "  3. Network connectivity issue to ${endpoint_url}." >&2
	exit 1
fi

if [[ -z "${aws_output}" ]]; then
	echo "No failure log files found in ${s3_path}." >&2
	echo "" >&2
	echo "Possible reasons:" >&2
	echo "  1. No job failures have occurred since the logging infrastructure was deployed." >&2
	echo "  2. AWS credentials were absent when a failure occurred so the upload was skipped." >&2
	echo "     (This is the most likely cause — see persist_k8s_failure_logs.sh CHANGELOG.)" >&2
	echo "  3. scripts/check_job.sh / scripts/wait_job.sh was not run against the failed job." >&2
	exit 0
fi

echo "${aws_output}"
echo ""
file_count="$(echo "${aws_output}" | wc -l | tr -d ' ')"
echo "Total: ${file_count} file(s) found."
