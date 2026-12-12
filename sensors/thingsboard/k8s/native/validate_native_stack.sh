#!/usr/bin/env bash
# Purpose: Validate the isolated native ThingsBoard stack without changing production routing.
# Usage: ./sensors/thingsboard/k8s/native/validate_native_stack.sh [--status]
# Side effects: None. The script only reads cluster state.
# Exit: 1 when any workload is not ready.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly script_dir
repo_root="$(cd -- "${script_dir}/../../../.." && pwd)"
readonly repo_root
python="${repo_root}/.venv/bin/python"
if [[ ! -x "${python}" ]]; then
  python="python3"
fi
readonly python
namespace="nrp-thingsboard"
cluster_json=$(kubectl -n "$namespace" get cluster.postgresql.cnpg.io thingsboard-native-postgres -o json)
jq -e '.status.phase == "Cluster in healthy state" and .status.readyInstances == 3' <<<"$cluster_json" >/dev/null

primary_pod=$(
  kubectl -n "$namespace" get pods -l cnpg.io/cluster=thingsboard-native-postgres -o json |
    jq -r '.items[] | select(.metadata.labels.role == "primary" or .metadata.labels["cnpg.io/instanceRole"] == "primary") | .metadata.name' |
    head -n 1
)
sync_replicas=$(kubectl -n "$namespace" exec "$primary_pod" -c postgres -- \
  psql -X -U postgres -d postgres -At -c "SELECT count(*) FROM pg_stat_replication WHERE sync_state IN ('sync', 'quorum');")
if [[ "$sync_replicas" -lt 1 ]]; then
  echo "PostgreSQL has no synchronous replica" >&2
  exit 1
fi

kafka_json=$(kubectl -n "$namespace" get statefulset thingsboard-native-kafka -o json)
jq -e '(.status.readyReplicas // 0) == .spec.replicas' <<<"$kafka_json" >/dev/null

for statefulset in thingsboard-native-zookeeper thingsboard-native-valkey-v3; do
  kubectl -n "$namespace" rollout status "statefulset/$statefulset" --timeout=2m
done
for deployment in core rule-engine js http mqtt coap web-ui gateway; do
  kubectl -n "$namespace" rollout status "deployment/thingsboard-native-$deployment" --timeout=2m
done

quorum_status=$(kubectl -n "$namespace" exec thingsboard-native-kafka-0 -- \
  env KAFKA_HEAP_OPTS="-Xms64m -Xmx256m" \
  /opt/bitnami/kafka/bin/kafka-metadata-quorum.sh --bootstrap-server 127.0.0.1:9092 describe --status)
printf '%s\n' "$quorum_status"
grep -q 'LeaderId:' <<<"$quorum_status"
for voter_id in 0 1 2; do
  grep -q "\"id\": $voter_id" <<<"$quorum_status"
done

PYTHONPATH="${repo_root}" "${python}" -m \
  sensors.thingsboard.kafka.topic_durability --verify

gateway_pod=$(
  kubectl -n "$namespace" get pods -l app=thingsboard-native-gateway -o json |
    jq -er '[.items[] | select(.metadata.deletionTimestamp == null) |
      select(any(.status.conditions[]?; .type == "Ready" and .status == "True"))][0].metadata.name'
)
# Read the whole reply first. With pipefail, an early grep -q exit can fail the producer.
grep -qx ok <<<"$(kubectl -n "$namespace" exec "$gateway_pod" -- wget -qO- http://127.0.0.1:8080/gateway-health)"
kubectl -n "$namespace" exec "$gateway_pod" -- wget -qO /dev/null http://127.0.0.1:8080/

pod_json=$(kubectl -n "$namespace" get pods -l app.kubernetes.io/part-of=thingsboard-native -o json)
kafka_uid=$(jq -er '.metadata.uid' <<<"$kafka_json")
kafka_revisions=$(
  kubectl -n "$namespace" get controllerrevisions -l app=thingsboard-native-kafka -o json |
    jq -c --arg uid "$kafka_uid" '
      [ .items[]
        | select(any(.metadata.ownerReferences[]?;
                     .kind == "StatefulSet" and .controller == true and .uid == $uid))
        | {key: .metadata.name,
           value: ([.data.spec.template.spec.containers[]? | select(.name == "kafka")
                    | .resources][0])}
      ] | from_entries
    '
)
jq -e --arg kafka_uid "$kafka_uid" --argjson kafka_revisions "$kafka_revisions" \
  -f "$script_dir/pod_qos.jq" <<<"$pod_json" >/dev/null
jq -e '
  all(
    .items[].status.containerStatuses[]?;
    (.restartCount == 0) or
    (
      .ready == true and
      .lastState.terminated.finishedAt != null and
      (.lastState.terminated.reason // "") != "OOMKilled" and
      (
        ((.lastState.terminated.finishedAt // "1970-01-01T00:00:00Z") | fromdateiso8601) <
        (now - 900)
      )
    )
  )
' <<<"$pod_json" >/dev/null

printf 'native ThingsBoard validation passed: postgres_ready=3 synchronous_replicas=%s qos=bounded gateway=healthy\n' "$sync_replicas"
