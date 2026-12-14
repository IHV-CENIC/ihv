#!/usr/bin/env bash
# Purpose: Restore a verified backup into the isolated native stack, migrate it, and stage it.
# Usage: ./sensors/thingsboard/k8s/native/stage_from_backup.sh \
#   /backup/docker/thingsboard-upgrade/YYYYMMDDTHHMMSSZ [--replace|--verify-only]
# Environment: THINGSBOARD_SKIP_RESTORE skips the restore step, and THINGSBOARD_PG_RESTORE_JOBS
#   sets the parallel restore job count.
# Side effects: Restores into the native Postgres cluster, then refreshes Valkey and Kafka.
#   Pass --replace only during an approved refresh, because the target database must
#   otherwise be empty. This does not change production routing.
# Exit: 2 for a bad invocation, 1 for a failed check, and 0 after a successful verify-only run.
set -euo pipefail

namespace="nrp-thingsboard"
backup_dir="${1:-}"
replace=false
verify_only=false
skip_restore=${THINGSBOARD_SKIP_RESTORE:-false}
case "${2:-}" in
  "") ;;
  --replace) replace=true ;;
  --verify-only)
    verify_only=true
    skip_restore=true
    ;;
  *)
    echo "usage: $0 /backup/docker/thingsboard-upgrade/YYYYMMDDTHHMMSSZ [--replace|--verify-only]" >&2
    exit 2
    ;;
esac

if [[ ! "$backup_dir" =~ ^/backup/docker/thingsboard-upgrade/[0-9]{8}T[0-9]{6}Z$ ]]; then
  echo "usage: $0 /backup/docker/thingsboard-upgrade/YYYYMMDDTHHMMSSZ [--replace|--verify-only]" >&2
  exit 2
fi

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)
manifest_dir="$repo_dir/sensors/thingsboard/k8s/native"
restore_pod="thingsboard-native-restore"
restore_pod_created=false
source_relative=${backup_dir#/backup/docker/}
source_bundle="/source-backup/$source_relative"
remote_dump=/backup/stage/thingsboard.dump
evidence_dir=/backup/stage/source-evidence

cleanup() {
  if [[ "$restore_pod_created" == true ]]; then
    kubectl -n "$namespace" delete pod "$restore_pod" --ignore-not-found --wait=false >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

wait_for_restore_pod_ready() {
  local attempt
  local pod_json
  local pod_phase
  for ((attempt = 1; attempt <= 120; attempt++)); do
    pod_json=$(kubectl -n "$namespace" get pod "$restore_pod" -o json)
    if [[ "$(jq -r '[.status.containerStatuses[]? | .ready] | any' <<<"$pod_json")" == true ]]; then
      return 0
    fi
    pod_phase=$(jq -r '.status.phase // "Unknown"' <<<"$pod_json")
    if [[ "$pod_phase" == Failed || "$pod_phase" == Succeeded ]]; then
      echo "restore Pod entered terminal phase before becoming ready: $pod_phase" >&2
      return 1
    fi
    sleep 5
  done
  echo "restore Pod did not become ready within 10 minutes" >&2
  return 1
}

wait_for_kafka_broker_ready() {
  local broker_pod=$1
  local attempt
  local pod_json
  for ((attempt = 1; attempt <= 1440; attempt++)); do
    if pod_json=$(kubectl -n "$namespace" get pod "$broker_pod" -o json 2>/dev/null) &&
      [[ "$(jq -r '.status.containerStatuses[0].ready // false' <<<"$pod_json")" == true ]]; then
      return 0
    fi
    sleep 5
  done
  echo "$broker_pod did not become Ready within two hours" >&2
  return 1
}

restart_stale_kafka_brokers() {
  local stateful_json
  local replicas
  local ready_replicas
  local current_revision
  local update_revision
  local ordinal
  local broker_pod
  local pod_revision
  stateful_json=$(kubectl -n "$namespace" get statefulset thingsboard-native-kafka -o json)
  replicas=$(jq -r '.spec.replicas' <<<"$stateful_json")
  ready_replicas=$(jq -r '.status.readyReplicas // 0' <<<"$stateful_json")
  current_revision=$(jq -r '.status.currentRevision // ""' <<<"$stateful_json")
  update_revision=$(jq -r '.status.updateRevision // ""' <<<"$stateful_json")

  if [[ -n "$current_revision" && "$current_revision" != "$update_revision" && "$ready_replicas" != "$replicas" ]]; then
    echo "refusing Kafka refresh without three Ready brokers" >&2
    return 1
  fi

  for ((ordinal = replicas - 1; ordinal >= 0; ordinal--)); do
    broker_pod="thingsboard-native-kafka-$ordinal"
    wait_for_kafka_broker_ready "$broker_pod"
    pod_revision=$(kubectl -n "$namespace" get pod "$broker_pod" -o jsonpath='{.metadata.labels.controller-revision-hash}')
    if [[ "$pod_revision" == "$update_revision" ]]; then
      continue
    fi
    kubectl -n "$namespace" delete pod "$broker_pod" --wait=true --timeout=60s
    wait_for_kafka_broker_ready "$broker_pod"
  done
}

if [[ "$verify_only" != true ]]; then
  kubectl apply -f "$manifest_dir/00-postgres-monitoring.yaml"
  kubectl apply -f "$manifest_dir/00-postgres.yaml"
  kubectl apply -f "$manifest_dir/01-coordination.yaml"
  kubectl apply -f "$manifest_dir/02-kafka.yaml"
  kubectl apply -f "$manifest_dir/03-config.yaml"
  kubectl apply -f "$manifest_dir/07-backup.yaml"
  kubectl -n "$namespace" wait --for=condition=Ready cluster.postgresql.cnpg.io/thingsboard-native-postgres --timeout=20m
  restart_stale_kafka_brokers
  kubectl -n "$namespace" rollout status statefulset/thingsboard-native-zookeeper --timeout=10m
  kubectl -n "$namespace" rollout status statefulset/thingsboard-native-valkey-v3 --timeout=5m

  primary_pod=$(
    kubectl -n "$namespace" get pods -l cnpg.io/cluster=thingsboard-native-postgres -o json |
      jq -r '.items[] | select(.metadata.labels.role == "primary" or .metadata.labels["cnpg.io/instanceRole"] == "primary") | .metadata.name' |
      head -n 1
  )
  if [[ -z "$primary_pod" ]]; then
    echo "CloudNativePG primary Pod was not found" >&2
    exit 1
  fi

  if [[ "$skip_restore" == true ]]; then
    target_table_count=$(kubectl -n "$namespace" exec "$primary_pod" -c postgres -- \
      psql -X -U postgres -d thingsboard -At -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public';")
    if [[ "$target_table_count" == "0" ]]; then
      echo "THINGSBOARD_SKIP_RESTORE requires an already restored target database" >&2
      exit 1
    fi
  elif [[ "$replace" == true ]]; then
    kubectl -n "$namespace" scale deployment \
      thingsboard-native-core thingsboard-native-rule-engine thingsboard-native-js \
      thingsboard-native-http thingsboard-native-mqtt thingsboard-native-coap \
      thingsboard-native-web-ui thingsboard-native-gateway --replicas=0 2>/dev/null || true
    kubectl -n "$namespace" exec "$primary_pod" -c postgres -- psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
      -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'thingsboard' AND pid <> pg_backend_pid();" \
      -c "DROP DATABASE IF EXISTS thingsboard;" \
      -c "CREATE DATABASE thingsboard OWNER thingsboard;"
  else
    target_table_count=$(kubectl -n "$namespace" exec "$primary_pod" -c postgres -- \
      psql -X -U postgres -d thingsboard -At -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public';")
    if [[ "$target_table_count" != "0" ]]; then
      echo "target database is not empty; pass --replace only during an approved refresh" >&2
      exit 1
    fi
  fi
fi

restore_jobs=${THINGSBOARD_PG_RESTORE_JOBS:-2}
if [[ ! "$restore_jobs" =~ ^[1-9][0-9]*$ ]]; then
  echo "THINGSBOARD_PG_RESTORE_JOBS must be a positive integer" >&2
  exit 1
fi
kubectl -n "$namespace" delete pod "$restore_pod" --ignore-not-found --wait=true --timeout=60s >/dev/null
kubectl -n "$namespace" apply -f - <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: $restore_pod
  labels:
    app: $restore_pod
spec:
  tolerations:
    - key: nautilus.io/system
      operator: Equal
      value: storage
      effect: NoSchedule
  restartPolicy: Never
  securityContext:
    runAsUser: 999
    runAsGroup: 999
    fsGroup: 999
  initContainers:
    - name: copy-backup
      image: postgres:16.9@sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f
      imagePullPolicy: IfNotPresent
      command: ["sh", "-ec"]
      args:
        - |
          cd '$source_bundle'
          test -s thingsboard.dump
          grep -qx 'archive_list_verified=true' backup-status.txt
          grep -qx 'target_database_migration_verified=true' upgrade-drill-status.txt
          sha256sum -c SHA256SUMS >/dev/null
          install -d -o 999 -g 999 /backup/stage '$evidence_dir'
          install -m 0600 -o 999 -g 999 SHA256SUMS entity-counts.tsv restored-entity-counts.tsv '$evidence_dir/'
          wc -c < thingsboard.dump >'$evidence_dir/dump-bytes'
          chown 999:999 '$evidence_dir/dump-bytes'
          cp thingsboard.dump '$remote_dump'
          chown 999:999 '$remote_dump'
      securityContext:
        runAsUser: 0
        runAsGroup: 0
      resources:
        requests:
          cpu: 250m
          memory: 256Mi
          ephemeral-storage: 128Mi
        limits:
          cpu: 1
          memory: 512Mi
          ephemeral-storage: 512Mi
      volumeMounts:
        - name: source-backup
          mountPath: /source-backup
          readOnly: true
        - name: backup
          mountPath: /backup
  containers:
    - name: restore
      image: postgres:16.9@sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f
      imagePullPolicy: IfNotPresent
      command: ["sleep", "86400"]
      env:
        - name: PGPASSWORD
          valueFrom:
            secretKeyRef:
              name: thingsboard-native-postgres-app
              key: password
        - name: PGOPTIONS
          value: -c synchronous_commit=off
      resources:
        requests:
          cpu: 500m
          memory: 512Mi
          ephemeral-storage: 256Mi
        limits:
          cpu: 1500m
          memory: 1Gi
          ephemeral-storage: 1Gi
      volumeMounts:
        - name: backup
          mountPath: /backup
  volumes:
    - name: source-backup
      persistentVolumeClaim:
        claimName: thingsboard-dind-docker-backup
        readOnly: true
    - name: backup
      persistentVolumeClaim:
        claimName: thingsboard-native-backups
EOF
restore_pod_created=true
wait_for_restore_pod_ready
expected_dump_sha=$(kubectl -n "$namespace" exec "$restore_pod" -c restore -- \
  awk '$2 == "./thingsboard.dump" {print $1}' "$evidence_dir/SHA256SUMS")
dump_bytes=$(kubectl -n "$namespace" exec "$restore_pod" -c restore -- \
  sh -ec "tr -d '[:space:]' < '$evidence_dir/dump-bytes'")
remote_dump_bytes=$(kubectl -n "$namespace" exec "$restore_pod" -c restore -- stat -c %s "$remote_dump")
if [[ "$remote_dump_bytes" != "$dump_bytes" ]]; then
  echo "in-cluster dump size does not match the verified backup bundle" >&2
  exit 1
fi
remote_dump_sha=$(kubectl -n "$namespace" exec "$restore_pod" -c restore -- \
  sha256sum "$remote_dump" | awk '{print $1}')
if [[ "$remote_dump_sha" != "$expected_dump_sha" ]]; then
  echo "in-cluster dump checksum does not match the verified backup bundle" >&2
  exit 1
fi
if [[ "$skip_restore" != true ]]; then
  kubectl -n "$namespace" exec "$restore_pod" -c restore -- \
    pg_restore --exit-on-error --no-owner --no-privileges --jobs="$restore_jobs" \
    -h thingsboard-native-postgres-rw -p 5432 -U thingsboard -d thingsboard "$remote_dump"
fi
kubectl -n "$namespace" exec "$restore_pod" -c restore -- rm -f "$remote_dump"
if [[ "$verify_only" == true ]]; then
  printf 'Verified source bundle without a legacy runtime Pod: %s\n' "$backup_dir"
  exit 0
fi

count_sql="SELECT 'database_size_bytes',pg_database_size(current_database())
UNION ALL SELECT 'asset_count',count(*) FROM asset
UNION ALL SELECT 'customer_count',count(*) FROM customer
UNION ALL SELECT 'dashboard_count',count(*) FROM dashboard
UNION ALL SELECT 'device_count',count(*) FROM device
UNION ALL SELECT 'rule_chain_count',count(*) FROM rule_chain
UNION ALL SELECT 'tenant_count',count(*) FROM tenant
UNION ALL SELECT 'widget_type_count',count(*) FROM widget_type
UNION ALL SELECT 'tenant_widget_type_count',count(*) FROM widget_type
WHERE tenant_id::text <> '13814000-1dd2-11b2-8080-808080808080';"

source_counts=$(kubectl -n "$namespace" exec "$restore_pod" -c restore -- \
  grep -Ev '^(database_size_bytes|widget_type_count|tenant_widget_type_count)\|' "$evidence_dir/entity-counts.tsv")
restored_counts=$(kubectl -n "$namespace" exec "$primary_pod" -c postgres -- \
  psql -X -v ON_ERROR_STOP=1 -U postgres -d thingsboard -At -F '|' -c "$count_sql" |
  grep -Ev '^(database_size_bytes|widget_type_count|tenant_widget_type_count)\|')
diff -u <(printf '%s\n' "$source_counts") <(printf '%s\n' "$restored_counts")

kubectl -n "$namespace" delete job thingsboard-native-database-migration --ignore-not-found --wait=true
kubectl apply -f "$manifest_dir/06-database-migration-job.yaml"
if ! kubectl -n "$namespace" wait --for=condition=Complete job/thingsboard-native-database-migration --timeout=60m; then
  kubectl -n "$namespace" logs job/thingsboard-native-database-migration --tail=300 >&2 || true
  exit 1
fi
migration_log=$(kubectl -n "$namespace" logs job/thingsboard-native-database-migration)
printf '%s\n' "$migration_log"
grep -q 'Upgrade finished successfully' <<<"$migration_log"

restored_migration_counts=$(kubectl -n "$namespace" exec "$restore_pod" -c restore -- \
  grep -Ev '^(database_size_bytes|widget_type_count)\|' "$evidence_dir/restored-entity-counts.tsv")
migrated_counts=$(kubectl -n "$namespace" exec "$primary_pod" -c postgres -- \
  psql -X -v ON_ERROR_STOP=1 -U postgres -d thingsboard -At -F '|' -c "$count_sql" |
  grep -Ev '^(database_size_bytes|widget_type_count)\|')
diff -u <(printf '%s\n' "$restored_migration_counts") <(printf '%s\n' "$migrated_counts")

# The LoRaWAN freshness query in 00-postgres-monitoring.yaml runs as the exporter role.
# pg_restore --no-privileges drops grants, so we grant its two tables after the migration.
kubectl -n "$namespace" exec "$primary_pod" -c postgres -- \
  psql -X -v ON_ERROR_STOP=1 -U postgres -d thingsboard \
  -c "GRANT SELECT ON public.ts_kv_latest, public.key_dictionary TO cnpg_metrics_exporter;"

kubectl apply -f "$manifest_dir/04-application.yaml"
kubectl apply -f "$manifest_dir/05-autoscaling.yaml"
for deployment in core rule-engine js http mqtt coap web-ui gateway; do
  kubectl -n "$namespace" rollout status "deployment/thingsboard-native-$deployment" --timeout=20m
done

"$manifest_dir/validate_native_stack.sh"
