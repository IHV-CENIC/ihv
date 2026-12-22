#!/usr/bin/env bash
# Purpose: Apply one database object from the stage file, then wait until it is healthy again.
# Usage: apply_database.sh STAGE_YAML KIND NAMESPACE NAME OUT_DIR
#   KIND is Cluster (CloudNativePG) or postgresql (Zalando).
# Side effects: kubectl apply of that object only. The restart follows from its Pod template.
# Exit: Nonzero when the apply fails, or when the object is not healthy within 20 minutes.
set -euo pipefail
stage=$1 kind=$2 ns=$3 name=$4 out=$5
object="$out/db-$name.yaml"
python3 - "$stage" "$kind" "$ns" "$name" "$object" <<'PY'
import sys, yaml
stage, kind, ns, name, out = sys.argv[1:]
docs = [d for d in yaml.safe_load_all(open(stage)) if d]
match = [d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name
         and d["metadata"]["namespace"] == ns]
assert len(match) == 1, f"{kind} {ns}/{name}: {len(match)} matches"
open(out, "w").write(yaml.safe_dump(match[0], sort_keys=False))
PY
if [ "$kind" = Cluster ]; then
  resource=clusters.postgresql.cnpg.io
  selector="cnpg.io/cluster=$name"
else
  resource=postgresql
  selector="cluster-name=$name"
fi
kubectl diff -f "$object" > "$out/db-$name.diff" || [ $? -eq 1 ]
start=$(date -u +%FT%TZ)
echo "$start apply $kind $ns/$name"
kubectl apply -f "$object"
sleep 20
deadline=$(( $(date -u +%s) + 1200 ))
while :; do
  if [ "$kind" = Cluster ]; then
    state=$(kubectl get "$resource" "$name" -n "$ns" \
      -o jsonpath='{.status.phase}|{.status.readyInstances}|{.spec.instances}')
    phase=${state%%|*} rest=${state#*|}
    ready=${rest%%|*} want=${rest#*|}
    healthy=$([ "$phase" = "Cluster in healthy state" ] && [ "$ready" = "$want" ] && echo 1 || echo 0)
  else
    phase=$(kubectl get "$resource" "$name" -n "$ns" -o jsonpath='{.status.PostgresClusterStatus}')
    healthy=$([ "$phase" = Running ] && echo 1 || echo 0)
  fi
  pods=$(kubectl get pods -n "$ns" -l "$selector" \
    -o jsonpath='{range .items[*]}{.metadata.name},{.status.startTime},{.status.containerStatuses[0].ready},{.spec.nodeName} {end}')
  fresh=1
  for pod in $pods; do
    IFS=, read -r _ started ready_pod _ <<<"$pod"
    if [[ "$started" < "$start" ]] || [ "$ready_pod" != true ]; then fresh=0; fi
  done
  if [ "$healthy" = 1 ] && [ "$fresh" = 1 ]; then
    echo "$(date -u +%FT%TZ) healthy $kind $ns/$name: $phase; $pods"
    exit 0
  fi
  if [ "$(date -u +%s)" -ge "$deadline" ]; then
    echo "$(date -u +%FT%TZ) NOT HEALTHY $kind $ns/$name: $phase; $pods"
    exit 1
  fi
  sleep 15
done
