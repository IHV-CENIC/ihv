#!/usr/bin/env bash
set -euo pipefail

# usage prints brief CLI usage to stderr.
usage() {
  echo "Usage: $0 <job-name> [namespace]" >&2
  echo "Exit codes: 0=succeeded, 1=running, 2=failed, 3=not-found" >&2
}

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-default}}"

if [[ -z "${job_name}" ]]; then
  usage
  exit 2
fi

if ! kubectl -n "${namespace}" get "job/${job_name}" >/dev/null 2>&1; then
  echo "Job not found: ${job_name} (ns=${namespace})" >&2
  exit 3
fi

succeeded="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
failed="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
active="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

succeeded="${succeeded:-0}"
failed="${failed:-0}"
active="${active:-0}"

echo "job/${job_name} ns=${namespace} succeeded=${succeeded} failed=${failed} active=${active}"

echo "--- pods ---"
kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o wide || true

pod_name="$(kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
if [[ -n "${pod_name}" ]]; then
  echo "--- pod describe (tail) ---"
  kubectl -n "${namespace}" describe "pod/${pod_name}" | tail -n 60 || true
  echo "--- logs (tail; all containers) ---"
  kubectl -n "${namespace}" logs "pod/${pod_name}" --all-containers --tail=120 || true
fi

if [[ "${failed}" -ge 1 ]]; then
  exit 2
fi

if [[ "${succeeded}" -ge 1 ]]; then
  exit 0
fi

exit 1
