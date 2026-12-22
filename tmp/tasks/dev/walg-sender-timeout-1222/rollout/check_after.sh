#!/usr/bin/env bash
# Wait for the first archive checks after the rollout, then save their result.
until [ "$(date -u +%s)" -ge "$(date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$1" +%s)" ]; do sleep 20; done
for ns in ihv-cenic nrp-thingsboard; do
  for j in $(kubectl --context nautilus -n "$ns" get jobs -o name | grep -E 'walg-check'); do
    created=$(kubectl --context nautilus -n "$ns" get "$j" -o jsonpath='{.metadata.creationTimestamp}')
    [[ "$created" > "$2" ]] || continue
    kubectl --context nautilus -n "$ns" wait --for=condition=complete "$j" --timeout=300s >/dev/null 2>&1
    echo "$ns ${j#job.batch/} created=$created $(kubectl --context nautilus -n "$ns" get "$j" -o jsonpath='{range .status.conditions[*]}{.type}={.status} {end}')"
  done
done
