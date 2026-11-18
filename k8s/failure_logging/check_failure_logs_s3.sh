#!/usr/bin/env bash
set -euo pipefail

# Diagnostic helper: list S3 failure log bundles in s3://<bucket>/<prefix>/.
#
# Auto-loads S3 credentials from the k8s Secret when not already in the environment
# (same mechanism used by persist_k8s_failure_logs.sh).
#
# Usage:
#   k8s/failure_logging/check_failure_logs_s3.sh [--bucket <name>] [--prefix <prefix>] \
#     [--namespace <ns>] [--secret <name>]
#
# Environment:
#   LOG_S3_BUCKET            Bucket to inspect (default: ihv-cenic).
#   LOG_S3_PREFIX            Prefix to list (default: _logs).
#   LOG_S3_ENDPOINT_URL      S3 endpoint override (auto-loaded from the Secret when absent).
#   AWS_ACCESS_KEY_ID        S3 access key (auto-loaded from k8s Secret when absent).
#   AWS_SECRET_ACCESS_KEY    S3 secret key (auto-loaded from k8s Secret when absent).
#   K8S_NAMESPACE            Namespace used for k8s Secret lookup (default: ihv-cenic).
#   PERSIST_K8S_SECRET_NAME  Secret name to read credentials from (default: s3-credentials).

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=k8s/failure_logging/failure_log_k8s_credentials.sh
source "${script_dir}/failure_log_k8s_credentials.sh"

bucket="${LOG_S3_BUCKET:-ihv-cenic}"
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

export PERSIST_K8S_SECRET_NAME="${secret_name}"
if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" || -z "${LOG_S3_ENDPOINT_URL:-}" ]]; then
	echo "Loading S3 credentials from k8s Secret '${secret_name}' (ns: ${namespace}) ..." >&2
fi
failure_log_load_k8s_s3_credentials "${namespace}"

endpoint_url="${LOG_S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"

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
	echo "     (This is the most likely cause - see persist_k8s_failure_logs.sh CHANGELOG.)" >&2
	echo "  3. k8s/jobs/check_job.sh / k8s/jobs/wait_job.sh was not run against the failed job." >&2
	exit 0
fi

echo "${aws_output}"
echo ""
file_count="$(echo "${aws_output}" | wc -l | tr -d ' ')"
echo "Total: ${file_count} file(s) found."
