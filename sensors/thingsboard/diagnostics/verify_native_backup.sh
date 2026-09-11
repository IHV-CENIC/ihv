#!/usr/bin/env bash
# Verify one native ThingsBoard logical backup through a fresh read-only PVC mount.

set -euo pipefail

readonly kube_context="${KUBE_CONTEXT:-nrp-ordingj}"
readonly namespace="${NAMESPACE:-nrp-thingsboard}"
readonly backup_name="${1:-}"
if [[ ! "$backup_name" =~ ^thingsboard-[0-9]{8}T[0-9]{6}Z\.dump$ ]]; then
  echo "usage: $0 thingsboard-YYYYMMDDTHHMMSSZ.dump" >&2
  exit 2
fi

verify_job="thingsboard-native-backup-verify-$(date -u +%H%M%S)"
readonly verify_job
cleanup() {
  kubectl --context "$kube_context" -n "$namespace" delete job "$verify_job" \
    --ignore-not-found --wait=false >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

kubectl --context "$kube_context" -n "$namespace" apply -f - <<EOF
apiVersion: batch/v1
kind: Job
metadata:
  name: $verify_job
  labels:
    app: thingsboard-native-backup-verify
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 600
  template:
    metadata:
      labels:
        app: thingsboard-native-backup-verify
    spec:
      restartPolicy: Never
      securityContext:
        runAsUser: 0
        runAsGroup: 0
      containers:
        - name: verify
          image: postgres:16.9@sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f
          imagePullPolicy: IfNotPresent
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
            readOnlyRootFilesystem: true
          command: ["sh", "-ec"]
          args:
            - |
              cd /backup
              sha256sum -c '$backup_name.sha256'
              archive_entries=\$(pg_restore --list '$backup_name' | wc -l)
              test "\$archive_entries" -gt 0
              printf 'archive_entries=%s\n' "\$archive_entries"
              sha256sum '$backup_name'
              stat -c 'bytes=%s modified=%y' '$backup_name'
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
              ephemeral-storage: 128Mi
            limits:
              cpu: 250m
              memory: 256Mi
              ephemeral-storage: 128Mi
          volumeMounts:
            - name: backups
              mountPath: /backup
              readOnly: true
      volumes:
        - name: backups
          persistentVolumeClaim:
            claimName: thingsboard-native-backups
            readOnly: true
EOF

for ((attempt = 1; attempt <= 120; attempt++)); do
  job_json=$(kubectl --context "$kube_context" -n "$namespace" get job "$verify_job" -o json)
  if [[ "$(jq -r '.status.succeeded // 0' <<<"$job_json")" == 1 ]]; then
    kubectl --context "$kube_context" -n "$namespace" logs job/"$verify_job"
    exit 0
  fi
  if [[ "$(jq -r '.status.failed // 0' <<<"$job_json")" != 0 ]]; then
    kubectl --context "$kube_context" -n "$namespace" logs job/"$verify_job" >&2 || true
    exit 1
  fi
  sleep 5
done

echo "backup verification did not finish within 10 minutes" >&2
exit 1
