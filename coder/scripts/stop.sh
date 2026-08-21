#!/usr/bin/env bash
set -euo pipefail

# Purpose: Remove the Coder Deployment object that triggers Nautilus age-based warnings.
# Usage: coder/scripts/stop.sh
# Environment: CODER_NAMESPACE selects the namespace; it defaults to ihv-cenic-coder.
# Inputs/outputs: Prints the retained PostgreSQL StatefulSet readiness after deletion.
# Side effects: Deletes only deployment/coder; PostgreSQL and all PVCs remain intact.
# Exit behavior: Fails if kubectl is missing, deletion does not converge, or PostgreSQL is absent.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Resolved relative to this script at runtime.
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/coder_runtime.sh"

NAMESPACE="${NAMESPACE:-ihv-cenic-coder}"

coder_require_command kubectl

kubectl -n "${NAMESPACE}" delete deployment coder --ignore-not-found --wait=true
if kubectl -n "${NAMESPACE}" get deployment coder >/dev/null 2>&1; then
  printf 'Coder Deployment still exists in namespace %s\n' "${NAMESPACE}" >&2
  exit 1
fi

kubectl -n "${NAMESPACE}" get statefulset coder-postgres \
  -o 'custom-columns=NAME:.metadata.name,READY:.status.readyReplicas,REPLICAS:.spec.replicas'
printf 'Coder is stopped; PostgreSQL and its persistent volumes were retained.\n'
