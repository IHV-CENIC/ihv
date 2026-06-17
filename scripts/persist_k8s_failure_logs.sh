#!/usr/bin/env bash
set -euo pipefail

# Capture Kubernetes failure triage output for one resource and upload it to Ceph S3.
#
# Usage:
#   scripts/persist_k8s_failure_logs.sh <job|pod|deployment> <resource-name> [namespace] \
#     [--reason <text>] [--tail <lines>]
#
# Environment:
#   LOG_S3_BUCKET        Destination bucket (default: ihv-cenic).
#   LOG_S3_PREFIX        Destination prefix inside the bucket (default: _logs).
#   LOG_S3_ENDPOINT_URL  Optional S3 endpoint override.
#   S3_ENDPOINT_URL      Fallback endpoint when LOG_S3_ENDPOINT_URL is unset.
#   LOG_CAPTURE_DIR          Optional parent directory for local capture bundles.
#   PERSIST_LOAD_K8S_SECRET  Auto-load S3 credentials from the cluster Secret when absent
#                            (default: 1; set to 0 to disable).
#   PERSIST_K8S_SECRET_NAME  k8s Secret name holding AWS credentials (default: s3-credentials).
#
# The uploaded object layout is:
#   s3://<bucket>/<prefix>/<resource-type>/<namespace>/<name>/<timestamp>/...
#
# This preserves the requested structured naming convention and keeps the raw `kubectl describe`
# and `kubectl logs` outputs together with one metadata file for later debugging.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=./failure_logging_path_common.sh
source "${script_dir}/failure_logging_path_common.sh"

usage() {
	echo "Usage: $0 <job|pod|deployment|statefulset> <resource-name> [namespace] [--reason <text>] [--tail <lines>]" >&2
	echo "Defaults: namespace=\${K8S_NAMESPACE:-ihv-cenic}, tail=2000, bucket=\${LOG_S3_BUCKET:-ihv-cenic}" >&2
}

require_cmd() {
	local name="$1"
	if ! command -v "$name" >/dev/null 2>&1; then
		echo "Missing required command: ${name}" >&2
		return 1
	fi
}

capture_command() {
	local output_path="$1"
	shift
	{
		printf '$'
		for arg in "$@"; do
			printf ' %q' "$arg"
		done
		printf '\n'
		"$@"
	} >"${output_path}" 2>&1 || true
}

write_metadata() {
	local output_path="$1"
	cat >"${output_path}" <<EOF
resource_type=${resource_type}
resource_name=${resource_name}
namespace=${namespace}
reason=${reason}
timestamp=${timestamp}
bucket=${bucket}
prefix=${prefix}
EOF
}

capture_pod_artifacts() {
	local pod_name="$1"
	local base_name
    base_name="$(failure_log_slugify_path_component "${pod_name}")"
	capture_command "${bundle_dir}/${base_name}-describe.txt" \
		kubectl -n "${namespace}" describe "pod/${pod_name}"
	capture_command "${bundle_dir}/${base_name}-logs.txt" \
		kubectl -n "${namespace}" logs "pod/${pod_name}" --all-containers --timestamps --tail="${tail_lines}"
	capture_command "${bundle_dir}/${base_name}-previous-logs.txt" \
		kubectl -n "${namespace}" logs "pod/${pod_name}" --all-containers --previous --timestamps --tail="${tail_lines}"
}

capture_pod_list() {
	local selector="$1"
	kubectl -n "${namespace}" get pods -l "${selector}" \
		-o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' 2>/dev/null || true
}

selector_for_resource() {
	local resource_kind="$1"
	kubectl -n "${namespace}" get "${resource_kind}/${resource_name}" \
		-o go-template='{{range $k,$v := .spec.selector.matchLabels}}{{printf "%s=%s," $k $v}}{{end}}' \
		2>/dev/null || true
}

capture_selector_bundle() {
	local selector="$1"
	local related_resource="$2"
	local related_output="$3"
	local pod_names pod_name
	selector="${selector%,}"
	if [[ -z "${selector}" ]]; then
		return 0
	fi
	if [[ -n "${related_resource}" && -n "${related_output}" ]]; then
		capture_command "${bundle_dir}/${related_output}" \
			kubectl -n "${namespace}" get "${related_resource}" -l "${selector}" -o wide
	fi
	capture_command "${bundle_dir}/pods.txt" \
		kubectl -n "${namespace}" get pods -l "${selector}" -o wide
	pod_names="$(capture_pod_list "${selector}")"
	while IFS= read -r pod_name; do
		if [[ -n "${pod_name}" ]]; then
			capture_pod_artifacts "${pod_name}"
		fi
	done <<<"${pod_names}"
}

capture_job_bundle() {
	local pod_names pod_name
	capture_command "${bundle_dir}/job-describe.txt" \
		kubectl -n "${namespace}" describe "job/${resource_name}"
	capture_command "${bundle_dir}/pods.txt" \
		kubectl -n "${namespace}" get pods -l "job-name=${resource_name}" -o wide
	capture_command "${bundle_dir}/job-logs.txt" \
		kubectl -n "${namespace}" logs -l "job-name=${resource_name}" --all-containers --timestamps --tail="${tail_lines}"
	pod_names="$(capture_pod_list "job-name=${resource_name}")"
	while IFS= read -r pod_name; do
		if [[ -n "${pod_name}" ]]; then
			capture_pod_artifacts "${pod_name}"
		fi
	done <<<"${pod_names}"
}

capture_pod_bundle() {
	capture_pod_artifacts "${resource_name}"
}

capture_deployment_bundle() {
	local selector
	capture_command "${bundle_dir}/deployment-describe.txt" \
		kubectl -n "${namespace}" describe "deployment/${resource_name}"
	capture_command "${bundle_dir}/rollout-status.txt" \
		kubectl -n "${namespace}" rollout status "deployment/${resource_name}" --timeout=1s
	selector="$(selector_for_resource deployment)"
	capture_selector_bundle "${selector}" "rs" "replicasets.txt"
}

capture_statefulset_bundle() {
	local selector
	capture_command "${bundle_dir}/statefulset-describe.txt" \
		kubectl -n "${namespace}" describe "statefulset/${resource_name}"
	capture_command "${bundle_dir}/rollout-status.txt" \
		kubectl -n "${namespace}" rollout status "statefulset/${resource_name}" --timeout=1s
	selector="$(selector_for_resource statefulset)"
	capture_selector_bundle "${selector}" "controllerrevisions" "controllerrevisions.txt"
}

# _persist_log_b64_decode decodes a base64 value using whichever flag this platform supports.
# Args:
#   $1: base64-encoded string, or empty.
# Prints:
#   The decoded string.
_persist_log_b64_decode() {
	local v="$1"
	[[ -z "${v}" ]] && return 0
	if base64 --decode >/dev/null 2>&1 <<<"${v}"; then
		base64 --decode <<<"${v}"
	else
		base64 -D <<<"${v}"
	fi
}

# _load_k8s_s3_creds_if_absent fills missing AWS credential env vars from the cluster Secret.
# Only runs when at least one of AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY is unset and
# PERSIST_LOAD_K8S_SECRET is not 0.
_load_k8s_s3_creds_if_absent() {
	if [[ "${PERSIST_LOAD_K8S_SECRET:-1}" == "0" ]]; then
		return 0
	fi
	if [[ -n "${AWS_ACCESS_KEY_ID:-}" && -n "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
		return 0
	fi
	if ! command -v kubectl >/dev/null 2>&1; then
		return 0
	fi
	local secret_ns secret_name field_val
	secret_ns="${namespace:-${K8S_NAMESPACE:-ihv-cenic}}"
	secret_name="${PERSIST_K8S_SECRET_NAME:-s3-credentials}"
	if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
		field_val="$(kubectl -n "${secret_ns}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_ACCESS_KEY_ID}' 2>/dev/null || true)"
		AWS_ACCESS_KEY_ID="$(_persist_log_b64_decode "${field_val}")"
		export AWS_ACCESS_KEY_ID
	fi
	if [[ -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
		field_val="$(kubectl -n "${secret_ns}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_SECRET_ACCESS_KEY}' 2>/dev/null || true)"
		AWS_SECRET_ACCESS_KEY="$(_persist_log_b64_decode "${field_val}")"
		export AWS_SECRET_ACCESS_KEY
	fi
	if [[ -z "${S3_ENDPOINT_URL:-}" ]]; then
		field_val="$(kubectl -n "${secret_ns}" get secret "${secret_name}" -o 'jsonpath={.data.S3_ENDPOINT_URL}' 2>/dev/null || true)"
		S3_ENDPOINT_URL="$(_persist_log_b64_decode "${field_val}")"
		export S3_ENDPOINT_URL
	fi
}

upload_bundle() {
	local upload_tmp aws_config_file aws_profile cfg_section
	local -a aws_cmd
	require_cmd aws || return 1
	upload_tmp="$(mktemp -d "${TMPDIR:-/tmp}/ihv-k8s-log-upload.XXXXXX")"
	aws_config_file="${upload_tmp}/aws-config"
	aws_profile="${AWS_PROFILE:-}"
	cfg_section='[default]'
	if [[ -n "${aws_profile}" ]]; then
		cfg_section="[profile ${aws_profile}]"
	fi
	{
		echo "${cfg_section}"
		echo 'output = json'
		echo 's3 ='
		echo '    signature_version = s3v4'
		echo '    addressing_style = path'
		if [[ -n "${endpoint_url}" ]]; then
			echo "    endpoint_url = ${endpoint_url}"
		fi
	} >"${aws_config_file}"
	AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}" \
	AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}" \
	AWS_CONFIG_FILE="${aws_config_file}" \
	aws_cmd=(aws)
	if [[ -n "${endpoint_url}" ]]; then
		aws_cmd+=(--endpoint-url "${endpoint_url}")
	fi
	aws_cmd+=(s3 cp --recursive "${bundle_dir}/" "${s3_uri}")
	if AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}" \
		AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}" \
		AWS_CONFIG_FILE="${aws_config_file}" \
		"${aws_cmd[@]}" >/dev/null; then
		rm -rf "${upload_tmp}"
		return 0
	fi
	rm -rf "${upload_tmp}"
	return 1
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

require_cmd kubectl
_load_k8s_s3_creds_if_absent

bucket="${LOG_S3_BUCKET:-${S3_BUCKET:-ihv-cenic}}"
prefix="${LOG_S3_PREFIX:-_logs}"
prefix="${prefix#/}"
prefix="${prefix%/}"
endpoint_url="${LOG_S3_ENDPOINT_URL:-${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}}"
if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
	echo "WARNING: S3 credentials not set and could not be loaded from k8s secret; upload will fail." >&2
	echo "  Ensure kubectl is configured for namespace '${namespace}' or set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY." >&2
fi
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
safe_type="$(failure_log_slugify_path_component "${resource_type}")"
safe_namespace="$(failure_log_slugify_path_component "${namespace}")"
safe_name="$(failure_log_slugify_path_component "${resource_name}")"
s3_uri="s3://${bucket}/${prefix}/${safe_type}/${safe_namespace}/${safe_name}/${timestamp}/"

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

write_metadata "${bundle_dir}/metadata.txt"
case "${resource_type}" in
	job)
		capture_job_bundle
		;;
	pod)
		capture_pod_bundle
		;;
	deployment)
		capture_deployment_bundle
		;;
	statefulset)
		capture_statefulset_bundle
		;;
esac

if upload_bundle; then
	echo "Persisted failure logs to ${s3_uri}" >&2
	exit 0
fi

cleanup_bundle='0'
echo "WARNING: failed to upload failure logs; local bundle kept at ${bundle_dir}" >&2
exit 1
