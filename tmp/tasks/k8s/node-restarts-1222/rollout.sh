#!/usr/bin/env bash
# Patch each drifted host list to the registry, one object at a time, and wait until the
# object is healthy before the next. Stop at the first failure, or when the STOP file exists.
set -euo pipefail

dir=tmp/tasks/k8s/node-restarts-1222
host=service-01.nrp.mghpcc.org
k() { kubectl --context nautilus "$@"; }
ts() { date -u +%H:%M:%S; }

wait_cluster() {
    local ns="$1" name="$2" phase ready instances pods_ok
    for _ in $(seq 1 180); do
        phase="$(k -n "${ns}" get cluster.postgresql.cnpg.io "${name}" -o jsonpath='{.status.phase}')"
        ready="$(k -n "${ns}" get cluster.postgresql.cnpg.io "${name}" -o jsonpath='{.status.readyInstances}')"
        instances="$(k -n "${ns}" get cluster.postgresql.cnpg.io "${name}" -o jsonpath='{.spec.instances}')"
        pods_ok="$(k -n "${ns}" get pods -l "cnpg.io/cluster=${name},cnpg.io/podRole=instance" -o json |
            python3 -c '
import json, sys
host = sys.argv[1]
pods = json.load(sys.stdin)["items"]
ok = [p for p in pods
      if host in json.dumps(p["spec"].get("affinity", {}))
      and p["metadata"].get("deletionTimestamp") is None
      and any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))]
print(len(ok))' "${host}")"
        if [[ "${phase}" == "Cluster in healthy state" && "${ready}" == "${instances}" && "${pods_ok}" == "${instances}" ]]; then
            echo "$(ts) ${name}: healthy, ${pods_ok}/${instances} instances carry the new list"
            return 0
        fi
        sleep 10
    done
    echo "$(ts) ${name}: not healthy after 30 min (phase=${phase} ready=${ready} new=${pods_ok})"
    return 1
}

while read -r kind ns name; do
    if [[ -e "${dir}/STOP" ]]; then
        echo "$(ts) STOP file found, stopping before ${kind}/${name}"
        exit 0
    fi
    echo "$(ts) patch ${kind} ${ns}/${name}"
    if [[ "${kind}" == "ConfigMap" ]]; then
        k apply -f "${dir}/patches/ConfigMap-${name}.yaml"
        continue
    fi
    resource="${kind}"
    [[ "${kind}" == "Cluster" ]] && resource=cluster.postgresql.cnpg.io
    k -n "${ns}" patch "${resource}" "${name}" --type=json --patch-file "${dir}/patches/${kind}-${name}.json"
    if [[ "${kind}" == "Cluster" ]]; then
        sleep 20
        wait_cluster "${ns}" "${name}"
    else
        k -n "${ns}" rollout status "${kind,,}/${name}" --timeout=900s
    fi
    echo "$(ts) done ${kind} ${ns}/${name}"
    sleep 20
done <"${dir}/order.txt"
echo "$(ts) all objects patched"
