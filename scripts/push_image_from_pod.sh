#!/usr/bin/env bash
set -euo pipefail

# Relay a completed in-cluster image tarball into a separate skopeo-only push job.
#
# This is the recovery path for builds that produced `/workspace/image.tar` successfully but
# stalled in the original registry push step. The tarball stays in-cluster: the relay init
# container streams it from the source pod over `kubectl exec`, then the relay `skopeo` step
# pushes the requested destination tag.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=../splat/scripts/common.sh
source "${root}/splat/scripts/common.sh"

require K8S_NAMESPACE
require SOURCE_POD
require DESTINATION_IMAGE

: "${SOURCE_NAMESPACE:=${K8S_NAMESPACE}}"
: "${SOURCE_IMAGE_TAR_PATH:=/workspace/image.tar}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${KUBECTL_IMAGE:=bitnami/kubectl:latest}"
: "${SKOPEO_IMAGE:=quay.io/skopeo/stable:v1.21.0}"
: "${SKOPEO_COMMAND_TIMEOUT:=30m}"
: "${SKOPEO_IDLE_TIMEOUT_SECONDS:=180}"
: "${WAIT_FOR_COMPLETION:=1}"
: "${POD_ACTIVE_DEADLINE_SECONDS:=14400}"
: "${SOURCE_WAIT_TIMEOUT_SECONDS:=7200}"
: "${SOURCE_TAR_FETCH_RETRIES:=5}"
: "${POD_WAIT_TIMEOUT_SECONDS:=14400}"
: "${PUSH_JOB_RETRIES:=3}"
: "${PUSH_JOB_RETRY_DELAY_SECONDS:=15}"
: "${WAIT_JOB_HELPER:=${root}/scripts/wait_job.sh}"
: "${SECRET_SOURCE_NAMESPACE:=$(current_kubectl_namespace)}"

wait_job_helper="${WAIT_JOB_HELPER}"

if [[ -z "${SOURCE_CONTAINER+x}" ]]; then
	# The build pods in this workflow normally push from the skopeo sidecar, so keep that as the
	# implicit source container unless the caller needs a different producer.
	SOURCE_CONTAINER="skopeo-push"
fi

if [[ -z "${IMAGE_PUSH_JOB_NAME:-}" ]]; then
	# Derive a bounded, destination-specific Job name so retries and later `kubectl get job` output
	# still point operators back to the image they were trying to relay.
	job_suffix="$(compact_k8s_token "${DESTINATION_IMAGE##*/}-$(date +%Y%m%d-%H%M%S)" 52)"
	IMAGE_PUSH_JOB_NAME="push-image-${job_suffix}"
fi

ensure_secret_in_namespace "${REGISTRY_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

submit_push_job() {
	local job_name="$1"
	local job_yaml="$2"

	# Replace any stale Job from a previous attempt before reapplying the rendered manifest so each
	# retry starts from a clean pod/log set.
	kubectl -n "${K8S_NAMESPACE}" delete job "${job_name}" --ignore-not-found >/dev/null
	kubectl -n "${K8S_NAMESPACE}" wait --for=delete --timeout=60s "job/${job_name}" >/dev/null 2>&1 || true
	apply_staged_k8s_manifest "${job_yaml}" "${K8S_NAMESPACE}"
}

wait_for_push_job_completion() {
	local job_name="$1"
	local namespace="$2"
	local timeout_seconds="$3"

	# Prefer the shared wait helper when it is present so relay jobs report status the same way as
	# other in-cluster maintenance jobs, but keep a local standalone path when that helper is absent.
	if [[ -x "${wait_job_helper}" ]]; then
		"${wait_job_helper}" "${job_name}" "${namespace}"
	else
		wait_for_relay_job "${job_name}" "${namespace}" "${timeout_seconds}"
	fi
}

run_push_job_attempt() {
	local job_name="$1"
	local job_yaml="$2"
	local attempt="$3"
	local total_attempts="$4"

	submit_push_job "${job_name}" "${job_yaml}"

	if [[ "${WAIT_FOR_COMPLETION}" != "1" ]]; then
		return 0
	fi

	if wait_for_push_job_completion "${job_name}" "${K8S_NAMESPACE}" "${POD_WAIT_TIMEOUT_SECONDS}"; then
		return 0
	fi

	if [[ "${attempt}" -lt "${total_attempts}" ]]; then
		# Keep the retry loop in the shell wrapper so transient registry or network failures do not
		# force operators to rerun the whole command manually.
		echo "Push job attempt ${attempt}/${total_attempts} failed; retrying in ${PUSH_JOB_RETRY_DELAY_SECONDS}s..." >&2
		sleep "${PUSH_JOB_RETRY_DELAY_SECONDS}"
		return 1
	fi

	return 1
}

wait_for_relay_job() {
	local job_name="$1"
	local namespace="$2"
	local timeout_seconds="$3"
	local started_at current_time completed failed

	started_at="$(date +%s)"
	while true; do
		completed="$(kubectl -n "${namespace}" get job "${job_name}" -o jsonpath='{.status.conditions[?(@.type=="Complete")].status}' 2>/dev/null || true)"
		failed="$(kubectl -n "${namespace}" get job "${job_name}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
		failed="${failed:-0}"
		if [[ "${failed}" -ge 1 ]]; then
			kubectl -n "${namespace}" describe "job/${job_name}" >&2 || true
			kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o wide >&2 || true
			kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=200 >&2 || true
			return 1
		fi
		if [[ "${completed}" == "True" ]]; then
			return 0
		fi

		current_time="$(date +%s)"
		if (( current_time - started_at >= timeout_seconds )); then
			echo "Timed out waiting for job ${job_name} in namespace ${namespace}" >&2
			return 1
		fi

		sleep 10
	done
}

render_placeholder_template \
	"${root}/splat/k8s/rbac/push-image-from-pod.rbac.yaml" \
	"K8S_NAMESPACE" "${K8S_NAMESPACE}" \
	"SOURCE_NAMESPACE" "${SOURCE_NAMESPACE}" >"${tmpdir}/rbac.yaml"

# Render the relay Job once up front so retries can keep reapplying the same staged manifest
# instead of regenerating slightly different YAML mid-run.
render_placeholder_template \
	"${root}/splat/k8s/jobs/push-image-from-pod.job.yaml" \
	"JOB_NAME" "${IMAGE_PUSH_JOB_NAME}" \
	"POD_ACTIVE_DEADLINE_SECONDS" "${POD_ACTIVE_DEADLINE_SECONDS}" \
	"KUBECTL_IMAGE" "${KUBECTL_IMAGE}" \
	"SKOPEO_IMAGE" "${SKOPEO_IMAGE}" \
	"SKOPEO_COMMAND_TIMEOUT" "${SKOPEO_COMMAND_TIMEOUT}" \
	"SKOPEO_IDLE_TIMEOUT_SECONDS" "${SKOPEO_IDLE_TIMEOUT_SECONDS}" \
	"REGISTRY_SECRET_NAME" "${REGISTRY_SECRET_NAME}" \
	"SOURCE_NAMESPACE" "${SOURCE_NAMESPACE}" \
	"SOURCE_POD" "${SOURCE_POD}" \
	"SOURCE_CONTAINER" "${SOURCE_CONTAINER}" \
	"SOURCE_IMAGE_TAR_PATH" "${SOURCE_IMAGE_TAR_PATH}" \
	"SOURCE_WAIT_TIMEOUT_SECONDS" "${SOURCE_WAIT_TIMEOUT_SECONDS}" \
	"SOURCE_TAR_FETCH_RETRIES" "${SOURCE_TAR_FETCH_RETRIES}" \
	"DESTINATION_IMAGE" "${DESTINATION_IMAGE}" >"${tmpdir}/push-image.job.yaml"

apply_staged_k8s_manifest "${tmpdir}/rbac.yaml" "${K8S_NAMESPACE}"

attempt=1
while true; do
	if run_push_job_attempt "${IMAGE_PUSH_JOB_NAME}" "${tmpdir}/push-image.job.yaml" "${attempt}" "${PUSH_JOB_RETRIES}"; then
		break
	fi

	if [[ "${attempt}" -ge "${PUSH_JOB_RETRIES}" ]]; then
		echo "Push job failed after ${PUSH_JOB_RETRIES} attempts." >&2
		exit 1
	fi

	attempt=$((attempt + 1))
done

if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
	echo "Pushed ${DESTINATION_IMAGE}" >&2
else
	echo "Submitted in-cluster image push relay job." >&2
	echo "Track it with:" >&2
	echo "  kubectl -n ${K8S_NAMESPACE} get job ${IMAGE_PUSH_JOB_NAME}" >&2
	echo "  kubectl -n ${K8S_NAMESPACE} logs -l job-name=${IMAGE_PUSH_JOB_NAME} --all-containers --tail=200" >&2
fi

echo "export PUSH_IMAGE_JOB=${IMAGE_PUSH_JOB_NAME}"
echo "export PUSHED_IMAGE=${DESTINATION_IMAGE}"
