#!/usr/bin/env bash
# Save each failed Job, its Pods and logs, and print one summary line per Job.
set -u
out=failed
for ns in ihv-cenic nrp-thingsboard; do
  kubectl --context nautilus -n "$ns" get jobs -o json | jq -r '.items[] | select(.status.failed != null and .status.failed > 0 and (.status.succeeded // 0) == 0) | .metadata.name' | while read -r job; do
    kubectl --context nautilus -n "$ns" get job "$job" -o yaml > "$out/$ns--$job-job.yaml"
    kubectl --context nautilus -n "$ns" get pods -l "job-name=$job" -o yaml > "$out/$ns--$job-pods.yaml"
    for pod in $(kubectl --context nautilus -n "$ns" get pods -l "job-name=$job" -o jsonpath='{.items[*].metadata.name}'); do
      kubectl --context nautilus -n "$ns" logs "$pod" --all-containers --timestamps > "$out/$ns--$pod.log" 2>&1
    done
    jq -r --arg ns "$ns" '[$ns, .metadata.name, .metadata.uid, .metadata.creationTimestamp, ((.status.conditions // []) | map(select(.type=="Failed")) | .[0] | "\(.reason // "")|\(.message // "")")] | join(" ")' < <(kubectl --context nautilus -n "$ns" get job "$job" -o json)
    kubectl --context nautilus -n "$ns" get pods -l "job-name=$job" -o json | jq -r '.items[] | "   pod \(.metadata.name) node=\(.spec.nodeName // "-") phase=\(.status.phase) " + ([.status.containerStatuses[]? | "\(.name):\(.state | to_entries[0].key)/\(.state | to_entries[0].value.reason // "")/\(.state | to_entries[0].value.exitCode // "")"] | join(","))'
  done
done
