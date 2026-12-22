#!/usr/bin/env bash
# Repeat the December 19 alert and service health checks on December 22. Run from the repository root.
set -u
A=tmp/tasks/dev/alert-audit-1219/recheck-1222-1625
date -u +%FT%TZ > $A/run-at.txt
P=$(kubectl -n ihv-cenic get pods --field-selector=status.phase=Running -o name | grep map-sensor-ingestion | head -1)
echo "=== firing"; kubectl -n ihv-cenic exec -i $P -c api -- python3 - < tmp/tasks/dev/alert-audit-1219/queries/firing.py > $A/firing.out 2>&1; cat $A/firing.out
echo "=== unhealthy"
{ for ns in ihv-cenic nrp-thingsboard; do echo "== $ns pods not Running/Succeeded or restarting"; kubectl -n $ns get pods --no-headers | awk '$3!="Running" && $3!="Completed" || $4+0>0 {print $1,$2,$3,$4,$5,$6,$7}'; echo "== $ns workloads not ready"; kubectl -n $ns get deploy,statefulset -o json | jq -r '.items[] | select((.spec.replicas // 0) > 0 and ((.status.readyReplicas // 0) < .spec.replicas or (.status.updatedReplicas // 0) < .spec.replicas)) | "\(.kind) \(.metadata.name) ready=\(.status.readyReplicas // 0)/\(.spec.replicas) updated=\(.status.updatedReplicas // 0)"'; done; } > $A/unhealthy.txt 2>&1; cat $A/unhealthy.txt
echo "=== cronjobs"
for ns in ihv-cenic nrp-thingsboard; do kubectl -n $ns get cronjobs -o json | jq -r --arg ns $ns '.items[] | select(.spec.suspend != true) | [$ns, .metadata.name, .spec.schedule, (.status.lastScheduleTime // "-"), (.status.lastSuccessfulTime // "-")] | @tsv'; done > $A/cronjobs.tsv; echo "active $(wc -l < $A/cronjobs.tsv)"; awk -F'\t' '$5=="-" || $5 < $4 {print}' $A/cronjobs.tsv
echo "=== failed jobs"; (cd $A && bash failed_detail.sh > failed-summary.txt 2>&1); cat $A/failed-summary.txt
echo "=== endpoints"
while read -r h; do printf "%-55s %s\n" "$h" "$(curl -s -o /dev/null -m 20 -w '%{http_code} %{time_total}s' https://$h/)"; done < $A/hosts.txt > $A/endpoints.txt
printf "%-55s %s\n" "map-ihv-cenic.nrp-nautilus.io/splats/" "$(curl -s -o /dev/null -m 20 -w '%{http_code} %{time_total}s' https://map-ihv-cenic.nrp-nautilus.io/splats/)" >> $A/endpoints.txt; cat $A/endpoints.txt
echo "=== kafka"
B=/opt/bitnami/kafka/bin; kubectl -n nrp-thingsboard exec thingsboard-native-kafka-2 -- bash -c "export KAFKA_HEAP_OPTS='-Xmx256m -Xms64m'; echo URP \$($B/kafka-topics.sh --bootstrap-server localhost:9092 --describe --under-replicated-partitions | grep -c 'Partition:'); echo UMI \$($B/kafka-topics.sh --bootstrap-server localhost:9092 --describe --under-min-isr-partitions | grep -c 'Partition:'); $B/kafka-topics.sh --bootstrap-server localhost:9092 --describe | grep -o 'Leader: [0-9]*' | sort | uniq -c; $B/kafka-metadata-quorum.sh --bootstrap-server localhost:9092 describe --status | grep -E 'LeaderId|LeaderEpoch|HighWatermark|MaxFollowerLag'" 2>&1 | grep -v '^Defaulted' > $A/kafka.txt; cat $A/kafka.txt
echo "=== databases"
{ echo "== zalando"; for ns in ihv-cenic nrp-thingsboard; do kubectl -n $ns get postgresql -o json 2>/dev/null | jq -r --arg ns $ns '.items[] | "\($ns) \(.metadata.name) \(.status.PostgresClusterStatus // "-") inst=\(.spec.numberOfInstances)"'; done; echo "== cnpg"; for ns in ihv-cenic nrp-thingsboard; do kubectl -n $ns get clusters.postgresql.cnpg.io -o json 2>/dev/null | jq -r --arg ns $ns '.items[] | "\($ns) \(.metadata.name) phase=\(.status.phase // "-") ready=\(.status.readyInstances // 0)/\(.spec.instances) hib=\(.metadata.annotations["cnpg.io/hibernation"] // "off")"'; done; } > $A/databases.txt; cat $A/databases.txt
echo "=== watchdogs"
kubectl -n ihv-cenic exec -i $P -c api -- python3 - > $A/watchdogs.txt 2>&1 <<'EOF'
import json, os, urllib.request
tok = os.environ.get("SENSOR_INGESTION_TOKEN", "")
for w in ("chirpstack-archive", "chirpstack-archive-backup"):
    req = urllib.request.Request(f"http://127.0.0.1:8080/chirpstack-integration/watchdog-heartbeat?watchdog_id={w}", headers={"Authorization": f"Bearer {tok}"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=15))
        det = d.get("details", d)
        print(w, {k: det.get(k) for k in ("status", "healthy", "failedChecks", "observedAt", "ageSeconds")} if isinstance(det, dict) else str(d)[:300])
    except Exception as e:
        print(w, "ERR", type(e).__name__, str(e)[:200])
EOF
cat $A/watchdogs.txt
