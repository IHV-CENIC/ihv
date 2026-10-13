#!/usr/bin/env bash
set -euo pipefail

# Purpose: Stop the Coder application and database while retaining their storage.
# Usage: coder/scripts/stop.sh
# Environment: NAMESPACE selects the namespace; it defaults to ihv-cenic-coder.
# Inputs/outputs: Prints the stopped PostgreSQL StatefulSet after convergence.
# Side effects: Removes deployment/coder and scales its PostgreSQL owner to zero.
# Exit behavior: Fails if shutdown does not converge or any database claim changes.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Resolved relative to this script at runtime.
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/coder_runtime.sh"

NAMESPACE="${NAMESPACE:-ihv-cenic-coder}"

coder_require_command kubectl
coder_require_command jq

claims_before=$(kubectl -n "${NAMESPACE}" get pvc -l cluster-name=coder-postgres -o json |
  jq -cS '[.items[] | {name: .metadata.name, uid: .metadata.uid, volume: .spec.volumeName}] | sort_by(.name)')

kubectl -n "${NAMESPACE}" delete deployment coder --ignore-not-found --wait=true --timeout=45s
if kubectl -n "${NAMESPACE}" get deployment coder >/dev/null 2>&1; then
  printf 'Coder Deployment still exists in namespace %s\n' "${NAMESPACE}" >&2
  exit 1
fi

kubectl -n "${NAMESPACE}" wait --for=delete pod \
  -l app.kubernetes.io/name=coder --timeout=45s

# Change the operator's desired state so reconciliation keeps the database stopped.
kubectl -n "${NAMESPACE}" patch postgresql coder-postgres --type=merge \
  -p '{"spec":{"numberOfInstances":0}}'
kubectl -n "${NAMESPACE}" wait --for=jsonpath='{.spec.replicas}'=0 \
  statefulset/coder-postgres --timeout=45s
kubectl -n "${NAMESPACE}" wait --for=delete pod \
  -l cluster-name=coder-postgres --timeout=45s
claims_after=$(kubectl -n "${NAMESPACE}" get pvc -l cluster-name=coder-postgres -o json |
  jq -cS '[.items[] | {name: .metadata.name, uid: .metadata.uid, volume: .spec.volumeName}] | sort_by(.name)')
if [[ "${claims_before}" != "${claims_after}" ]]; then
  printf 'Coder PostgreSQL claims changed during shutdown.\n' >&2
  exit 1
fi

kubectl -n "${NAMESPACE}" get statefulset coder-postgres \
  -o 'custom-columns=NAME:.metadata.name,READY:.status.readyReplicas,REPLICAS:.spec.replicas'
printf 'Coder and PostgreSQL are stopped. Persistent volumes were retained.\n'
