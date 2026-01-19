#!/usr/bin/env bash
set -euo pipefail

# usage prints help text to stderr.
usage() {
  echo "Usage: $0 <scene-id> <run-id> [namespace]" >&2
  echo "" >&2
  echo "Verifies an end-to-end splat run by checking K8s Job success and log markers." >&2
  echo "" >&2
  echo "Environment (optional):" >&2
  echo "  K8S_NAMESPACE   default namespace if [namespace] omitted" >&2
  echo "  VERIFY_LOGS=0   skip log marker checks (default: 1)" >&2
  echo "  VERIFY_COLMAP_MATCHING=sequential|exhaustive  check matching mode log" >&2
  echo "  VERIFY_COLMAP_GPU=1  require NVIDIA detection log in COLMAP" >&2
  echo "" >&2
  echo "Exit codes: 0=verified, 1=verification failed, 2=usage" >&2
}

scene_id="${1:-}"
run_id="${2:-}"
namespace="${3:-${K8S_NAMESPACE:-default}}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
  usage
  exit 2
fi

if ! command -v kubectl >/dev/null 2>&1; then
  echo "ERROR: kubectl not found in PATH" >&2
  exit 1
fi

verify_logs="${VERIFY_LOGS:-1}"
verify_colmap_matching="${VERIFY_COLMAP_MATCHING:-}"
verify_colmap_gpu="${VERIFY_COLMAP_GPU:-0}"

# sanitize_k8s_name converts an arbitrary string into a K8s-compatible-ish name.
# It lowercases and replaces invalid characters with '-'.
# Args:
#   $1: raw name
sanitize_k8s_name() {
  # K8s RFC1123-ish: lowercase, alnum + '-', trim leading/trailing '-'
  printf '%s' "$1" |
    tr '[:upper:]' '[:lower:]' |
    tr -c 'a-z0-9-' '-' |
    sed -e 's/^[-]\+//' -e 's/[-]\+$//'
}

scene_k8s="$(sanitize_k8s_name "$scene_id")"
run_k8s="$(sanitize_k8s_name "$run_id")"

# job_exists checks whether a Job exists in the target namespace.
# Args:
#   $1: job name
job_exists() {
  local job="$1"
  kubectl -n "$namespace" get "job/${job}" >/dev/null 2>&1
}

# pick_job_name tries candidate job names and prints the first that exists.
# Args:
#   $@: candidate job names
pick_job_name() {
  # Try candidate names in order; print the first that exists.
  local candidates=("$@")
  local job
  for job in "${candidates[@]}"; do
    if job_exists "$job"; then
      echo "$job"
      return 0
    fi
  done
  return 1
}

# job_status prints a compact status summary for a Job.
# Args:
#   $1: job name
job_status() {
  local job="$1"
  local succeeded failed active
  succeeded="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
  failed="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
  active="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

  succeeded="${succeeded:-0}"
  failed="${failed:-0}"
  active="${active:-0}"

  echo "succeeded=${succeeded} failed=${failed} active=${active}"
}

# require_job_succeeded returns success only if the given Job has succeeded.
# It prints a summary line to stderr to aid debugging.
# Args:
#   $1: job name
require_job_succeeded() {
  local job="$1"
  local succeeded failed active

  succeeded="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
  failed="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
  active="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

  succeeded="${succeeded:-0}"
  failed="${failed:-0}"
  active="${active:-0}"

  echo "job/${job} ns=${namespace} succeeded=${succeeded} failed=${failed} active=${active}" >&2

  if [[ "$failed" -ge 1 ]]; then
    return 1
  fi
  if [[ "$succeeded" -ge 1 ]]; then
    return 0
  fi

  return 1
}

# logs_contain checks whether the recent logs of a Job contain a given string.
# Args:
#   $1: job name
#   $2: needle (grep pattern)
logs_contain() {
  local job="$1"
  local needle="$2"

  kubectl -n "$namespace" logs -l "job-name=${job}" --all-containers --tail=2000 2>/dev/null | grep -q "$needle"
}

failures=0

# scene runner (optional)
runner_job=""
if runner_job="$(pick_job_name "scene-runner-${scene_k8s}-${run_k8s}" "scene-runner-${scene_k8s}-${run_id}")"; then
  if ! require_job_succeeded "$runner_job"; then
    echo "FAIL: scene runner job did not succeed: ${runner_job}" >&2
    failures=$((failures + 1))
  fi
else
  echo "INFO: no scene runner job found (ok if you ran submit_scene.sh)" >&2
fi

# COLMAP (required)
colmap_job=""
if colmap_job="$(pick_job_name "colmap-sfm-${scene_k8s}-${run_k8s}" "colmap-sfm-${scene_k8s}-${run_id}")"; then
  if ! require_job_succeeded "$colmap_job"; then
    echo "FAIL: COLMAP job did not succeed: ${colmap_job}" >&2
    failures=$((failures + 1))
  elif [[ "$verify_logs" == "1" ]]; then
    if ! logs_contain "$colmap_job" "COLMAP stage complete"; then
      echo "FAIL: COLMAP logs missing marker: 'COLMAP stage complete'" >&2
      failures=$((failures + 1))
    fi
    if [[ -n "$verify_colmap_matching" ]]; then
      if ! logs_contain "$colmap_job" "Running COLMAP ${verify_colmap_matching} matching"; then
        echo "FAIL: COLMAP logs missing matching marker: ${verify_colmap_matching}" >&2
        failures=$((failures + 1))
      fi
    fi
    if [[ "$verify_colmap_gpu" == "1" ]]; then
      if ! logs_contain "$colmap_job" "NVIDIA device detected"; then
        echo "FAIL: COLMAP logs missing GPU detection marker" >&2
        failures=$((failures + 1))
      fi
    fi
  fi
else
  echo "FAIL: could not find COLMAP job for scene=${scene_id} run=${run_id}" >&2
  failures=$((failures + 1))
fi

# TRAIN (required)
train_job=""
if train_job="$(pick_job_name "train-3dgs-${scene_k8s}-${run_k8s}" "train-3dgs-${scene_k8s}-${run_id}")"; then
  if ! require_job_succeeded "$train_job"; then
    echo "FAIL: training job did not succeed: ${train_job}" >&2
    failures=$((failures + 1))
  elif [[ "$verify_logs" == "1" ]]; then
    if ! logs_contain "$train_job" "Training stage complete"; then
      echo "FAIL: training logs missing marker: 'Training stage complete'" >&2
      failures=$((failures + 1))
    fi
  fi
else
  echo "FAIL: could not find training job for scene=${scene_id} run=${run_id}" >&2
  failures=$((failures + 1))
fi

# Upload job (optional)
upload_job=""
if upload_job="$(pick_job_name "upload-${scene_k8s}-${run_k8s}" "upload-${scene_k8s}-${run_id}")"; then
  if ! require_job_succeeded "$upload_job"; then
    echo "FAIL: upload job did not succeed: ${upload_job}" >&2
    failures=$((failures + 1))
  fi
fi

if [[ "$failures" -eq 0 ]]; then
  echo "OK: verified splat e2e run scene=${scene_id} run=${run_id} (ns=${namespace})" >&2
  exit 0
fi

echo "NOT OK: ${failures} verification failure(s)" >&2
exit 1
