#!/usr/bin/env bash

# Launch an ad hoc in-cluster sort job for IHV_UPLOAD/_unsorted.
#
# Usage:
#   ingestion/deploy/scripts/trigger_sort_unsorted_job.sh
#
# This script uses `sorter/k8s/sort-unsorted-job.yaml` to create a one-off Job with the
# requested immutable sorter image, streams logs, and leaves the Job for inspection. The Job reads block
# geometry from PostGIS and publishes the dated text report plus the persistent JSON state
# snapshot under the configured S3 output prefix, making it the manual counterpart to the
# recurring sorter automation.
#
# SORTER_IMAGE defaults to SORT_UNSORTED_DEFAULT_IMAGE in sort_unsorted_common.sh.
# Exit behavior: Exits 2 before any kubectl call when it needs that pin and the pin is not valid.

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=ingestion/deploy/sorter/scripts/sort_unsorted_common.sh
source "${HERE}/../sorter/scripts/sort_unsorted_common.sh"
# shellcheck source=ingestion/deploy/sorter/scripts/sort_unsorted_manifest.sh
source "${HERE}/../sorter/scripts/sort_unsorted_manifest.sh"

sort_unsorted_load_common_env_defaults || exit $?
sort_unsorted_require_cmd kubectl || exit 1
sort_unsorted_resolve_repo_paths "ingestion/deploy/sorter/k8s/sort-unsorted-job.yaml"

stamp="$(date -u +%Y%m%d%H%M%S)"
job_name="ihv-sort-unsorted-${stamp}"
sort_unsorted_build_template_args

echo "Creating Job ${job_name}"
sort_unsorted_apply_rendered_manifest \
	"${NAMESPACE}" \
  "${SORT_UNSORTED_TEMPLATE_PATH}" \
	"JOB_NAME" "${job_name}" \
  "${SORT_UNSORTED_TEMPLATE_ARGS[@]}" || exit 1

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

printf '\nJob status:\n'
kubectl -n "${NAMESPACE}" get job "${job_name}" -o wide

printf '\nCleanup when done reviewing:\n'
echo "  kubectl -n ${NAMESPACE} delete job ${job_name}"
