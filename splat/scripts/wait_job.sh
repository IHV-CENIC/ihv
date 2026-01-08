#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 <job-name> [namespace]" >&2
}

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-default}}"

if [[ -z "$job_name" ]]; then
  usage
  exit 2
fi

# Wait up to 48h; adjust as needed per scene.
if ! kubectl -n "$namespace" wait --for=condition=complete --timeout=48h "job/${job_name}"; then
  echo "Job did not complete: ${job_name} (ns=${namespace})" >&2
  echo "--- job describe ---" >&2
  kubectl -n "$namespace" describe "job/${job_name}" >&2 || true
  echo "--- pods ---" >&2
  kubectl -n "$namespace" get pods -l "job-name=${job_name}" -o wide >&2 || true
  echo "--- logs (best effort) ---" >&2
  kubectl -n "$namespace" logs -l "job-name=${job_name}" --all-containers --tail=2000 >&2 || true
  exit 1
fi

# Print logs for convenience.
kubectl -n "$namespace" logs -l "job-name=${job_name}" --all-containers --tail=2000
