#!/usr/bin/env bash
set -euo pipefail

# usage prints brief CLI usage to stderr.
usage() {
  echo "Usage: $0 <job-name> [namespace]" >&2
}

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-default}}"

if [[ -z "$job_name" ]]; then
  usage
  exit 2
fi

# Some clusters occasionally drop watch streams (e.g., http2 decode errors). To avoid flaky
# `kubectl wait` behavior, poll Job status instead.
timeout_seconds="$((48 * 60 * 60))"
poll_seconds="${WAIT_POLL_SECONDS:-15}"

start_epoch="$(date +%s)"

while true; do
  succeeded="$(kubectl -n "$namespace" get "job/${job_name}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
  failed="$(kubectl -n "$namespace" get "job/${job_name}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
  active="$(kubectl -n "$namespace" get "job/${job_name}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

  succeeded="${succeeded:-0}"
  failed="${failed:-0}"
  active="${active:-0}"

  if [[ "$succeeded" -ge 1 ]]; then
    break
  fi

  if [[ "$failed" -ge 1 ]]; then
    echo "Job failed: ${job_name} (ns=${namespace})" >&2
    echo "--- job describe ---" >&2
    kubectl -n "$namespace" describe "job/${job_name}" >&2 || true
    echo "--- pods ---" >&2
    kubectl -n "$namespace" get pods -l "job-name=${job_name}" -o wide >&2 || true
    echo "--- logs (best effort) ---" >&2
    kubectl -n "$namespace" logs -l "job-name=${job_name}" --all-containers --tail=2000 >&2 || true
    exit 1
  fi

  now_epoch="$(date +%s)"
  if (( now_epoch - start_epoch > timeout_seconds )); then
    echo "Timed out waiting for job: ${job_name} (ns=${namespace})" >&2
    echo "--- job describe ---" >&2
    kubectl -n "$namespace" describe "job/${job_name}" >&2 || true
    echo "--- pods ---" >&2
    kubectl -n "$namespace" get pods -l "job-name=${job_name}" -o wide >&2 || true
    exit 1
  fi

  sleep "$poll_seconds"
done

# Print logs for convenience.
kubectl -n "$namespace" logs -l "job-name=${job_name}" --all-containers --tail=2000
