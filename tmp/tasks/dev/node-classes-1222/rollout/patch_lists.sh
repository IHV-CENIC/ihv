#!/usr/bin/env bash
# Purpose: Set the hostname lists of one live object to the published registry, then wait.
# Usage: patch_lists.sh NAMESPACE KIND/NAME PUBLISHED_DIR OUT_DIR
# Side effects: One JSON patch of the object from k8s.nodes.current_exclusions. Its test
#   operations make the API server refuse the patch when a list changed after the read.
set -euo pipefail
ns=$1 target=$2 published=$3 out=$4
name=$(tr / _ <<<"$target")
kubectl get "$target" -n "$ns" -o json > "$out/$name.before.json"
.venv/bin/python -m k8s.nodes.current_exclusions \
  --registry "$published/cluster-node-exclusions.json.gz" \
  --consumers "$published/cluster-node-consumers.json.gz" \
  < "$out/$name.before.json" > "$out/$name.ops.json"
echo "$(date -u +%FT%TZ) patch $ns/$target"
kubectl patch "$target" -n "$ns" --type=json --patch-file "$out/$name.ops.json"
kubectl rollout status "$target" -n "$ns" --timeout=900s
echo "$(date -u +%FT%TZ) done $ns/$target"
