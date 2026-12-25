#!/usr/bin/env bash
# Purpose: Restart one workload, and set its hostname lists to the published node exclusion
#   registry in the same patch. The restart then applies the current lists.
# Usage: restart_with_current_exclusions.sh KIND/NAME, for example deployment/proxy
# Inputs: POD_NAMESPACE, claim ihv-node-exclusions mounted read-only at /registry, PYTHONPATH
#   with the k8s package, and kubectl, jq and python3 on PATH. Each kubectl call goes through
#   k8s/jobs/run_kubectl_with_retry.sh, as in the failure-logging wrapper.
# Side effects: One JSON patch of the workload: each hostname list that differs from its
#   profile, and the kubectl.kubernetes.io/restartedAt annotation of its Pod template. The
#   patch tests the object's UID and resourceVersion, so the API server refuses it when the
#   object changed after we read it.
# Exit: Nonzero when a read, the list computation, or the patch fails. The workload is then
#   unchanged.
set -euo pipefail

target=${1:?usage: restart_with_current_exclusions.sh KIND/NAME}
namespace=${POD_NAMESPACE:?POD_NAMESPACE is required}
kubectl_retry="$(cd "$(dirname "${BASH_SOURCE[0]}")/../jobs" && pwd)/run_kubectl_with_retry.sh"

state=$("$kubectl_retry" -n "$namespace" get "$target" -o json)
ops=$(python3 -m k8s.nodes.current_exclusions <<<"$state")
patch=$(jq -c --argjson ops "$ops" --arg restarted "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '
  [
    {op: "test", path: "/metadata/uid", value: .metadata.uid},
    {op: "test", path: "/metadata/resourceVersion", value: .metadata.resourceVersion}
  ]
  + $ops
  + [
    {op: "add", path: "/spec/template/metadata/annotations",
     value: ((.spec.template.metadata.annotations // {})
       + {"kubectl.kubernetes.io/restartedAt": $restarted})}
  ]' <<<"$state")
# A retry after a lost response fails the resourceVersion test, so it cannot patch twice.
"$kubectl_retry" -n "$namespace" patch "$target" --type=json -p "$patch"
