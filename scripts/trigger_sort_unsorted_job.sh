#!/usr/bin/env bash

# Launch an ad hoc in-cluster sort job for IHV_UPLOAD/_unsorted.
#
# Usage:
#   scripts/trigger_sort_unsorted_job.sh
#
# This script packages the current local sorter script + KML block files into a temporary
# ConfigMap, creates a one-off Job from `mcp/k8s/sort-unsorted-job.yaml`, streams logs, and
# leaves the Job for inspection. The Job publishes the dated text report plus the persistent
# JSON state snapshot under the configured S3 output prefix, making it the manual counterpart to
# the recurring sorter automation.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
S3_BUCKET="${S3_BUCKET:-ihv-cenic}"
CEPHFS_SOURCE_PATH="${CEPHFS_SOURCE_PATH:-IHV_UPLOAD/_unsorted}"
S3_OUTPUT_PREFIX="${S3_OUTPUT_PREFIX:-_test}"
SAMPLE_DENSITY="${SAMPLE_DENSITY:-10}"
FOLDER_DENSITY="${FOLDER_DENSITY:-10}"
NO_EXIFTOOL="${NO_EXIFTOOL:-0}"
SORTER_IMAGE="${SORTER_IMAGE:-ihv-sort-unsorted:latest}"
S3_KMZ_PREFIX="${S3_KMZ_PREFIX:-IHV_UPLOAD/GIS/IHV}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="${REPO_ROOT}/mcp/k8s/sort-unsorted-job.yaml"
SORTER="${REPO_ROOT}/scripts/ihv_sorter/sort_unsorted_media_by_block.py"
SORTER_HELPER_DIR="${REPO_ROOT}/scripts/ihv_sorter"
# shellcheck source=../mcp/scripts/sort_unsorted_common.sh
source "${REPO_ROOT}/mcp/scripts/sort_unsorted_common.sh"

sort_unsorted_validate_inputs "Job" "${TEMPLATE}" "${SORTER}" "${SORTER_HELPER_DIR}" || exit 1

# Use one UTC stamp for both the Job and ConfigMap names so the temporary assets are easy to pair
# during manual cleanup or when inspecting historical one-off runs.
stamp="$(date -u +%Y%m%d%H%M%S)"
job_name="ihv-sort-unsorted-${stamp}"
configmap_name="ihv-sort-unsorted-assets-${stamp}"
rendered_yaml="$(mktemp)"

cleanup_tmp() {
  rm -f "${rendered_yaml}"
}
trap cleanup_tmp EXIT

echo "Creating ConfigMap ${configmap_name} in namespace ${NAMESPACE}"
sort_unsorted_build_configmap_args "${SORTER}" "${SORTER_HELPER_DIR}" || exit 1
configmap_args=("${SORT_UNSORTED_CONFIGMAP_ARGS[@]}")

kubectl -n "${NAMESPACE}" create configmap "${configmap_name}" \
  "${configmap_args[@]}" \
  >/dev/null

sed \
  -e "s/__JOB_NAME__/${job_name}/g" \
  -e "s/__NAMESPACE__/${NAMESPACE}/g" \
  -e "s/__ASSET_CONFIGMAP__/${configmap_name}/g" \
  -e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
  -e "s|__CEPHFS_SOURCE_PATH__|${CEPHFS_SOURCE_PATH}|g" \
  -e "s|__S3_OUTPUT_PREFIX__|${S3_OUTPUT_PREFIX}|g" \
  -e "s|__S3_KMZ_PREFIX__|${S3_KMZ_PREFIX}|g" \
  -e "s|__SORTER_IMAGE__|${SORTER_IMAGE}|g" \
  -e "s|__SAMPLE_DENSITY__|${SAMPLE_DENSITY}|g" \
  -e "s|__FOLDER_DENSITY__|${FOLDER_DENSITY}|g" \
  -e "s|__NO_EXIFTOOL__|${NO_EXIFTOOL}|g" \
  "${TEMPLATE}" > "${rendered_yaml}"

echo "Creating Job ${job_name}"
kubectl apply -f "${rendered_yaml}" >/dev/null

echo "Job submitted: ${job_name}"
echo "Waiting for pod to start..."
for _ in $(seq 1 60); do
	# The Job object appears before its Pod is scheduled, so poll for the first pod name before
	# attempting to stream logs.
  pod_name="$(kubectl -n "${NAMESPACE}" get pods -l job-name="${job_name}" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
  if [[ -n "${pod_name}" ]]; then
    break
  fi
  sleep 2
done

if [[ -z "${pod_name:-}" ]]; then
  echo "Pod did not appear for job ${job_name}" >&2
  exit 2
fi

echo "Streaming logs from pod ${pod_name}"
log_stream_ok=0
for _ in $(seq 1 60); do
  if kubectl -n "${NAMESPACE}" logs -f "${pod_name}" --pod-running-timeout=10m; then
    log_stream_ok=1
    break
  fi

  phase="$(kubectl -n "${NAMESPACE}" get pod "${pod_name}" -o jsonpath='{.status.phase}' 2>/dev/null || true)"
  wait_reason="$(kubectl -n "${NAMESPACE}" get pod "${pod_name}" -o jsonpath='{.status.containerStatuses[0].state.waiting.reason}' 2>/dev/null || true)"

  # Retry only for the common startup states where the pod exists but the container is not yet
  # ready to serve logs. Anything else is treated as a real streaming failure.
  if [[ "${phase}" == "Pending" || "${wait_reason}" == "ContainerCreating" || "${wait_reason}" == "PodInitializing" ]]; then
    echo "Pod not ready for log streaming yet (phase=${phase:-unknown}, reason=${wait_reason:-unknown}); retrying..."
    sleep 2
    continue
  fi

  echo "Failed to stream logs from pod ${pod_name} (phase=${phase:-unknown}, reason=${wait_reason:-unknown})" >&2
  exit 3
done

if [[ "${log_stream_ok}" -ne 1 ]]; then
  echo "Timed out waiting to stream logs from pod ${pod_name}" >&2
  exit 3
fi

echo "\nJob status:"
kubectl -n "${NAMESPACE}" get job "${job_name}" -o wide

echo "\nCleanup when done reviewing:"
echo "  kubectl -n ${NAMESPACE} delete job ${job_name}"
echo "  kubectl -n ${NAMESPACE} delete configmap ${configmap_name}"
