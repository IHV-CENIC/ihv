#!/usr/bin/env bash
# Purpose: Send one labeled SMTP failure and recovery pair through the live email bridge.
# Usage: ./k8s/monitoring/validate_prometheus_email_delivery.sh
# Environment: NAMESPACE selects the target namespace and defaults to nrp-thingsboard.
#   RUNTIME_IMAGE, an ihv-failure-runtime reference with its digest, replaces the runtime of
#   the init container, to qualify a new runtime before the rollout.
# Side effects: Creates one time-stamped Job from the bridge CronJob, which then removes itself.
# Exit: 1 when the validation Job does not complete, and 2 for a bad RUNTIME_IMAGE.

set -euo pipefail

readonly NAMESPACE="${NAMESPACE:-nrp-thingsboard}"
readonly RUNTIME_IMAGE="${RUNTIME_IMAGE:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR
readonly RUNTIME_PATTERN='^[^@[:space:]]+/ihv-failure-runtime@sha256:[0-9a-f]{64}$'
if [[ -n "${RUNTIME_IMAGE}" && ! "${RUNTIME_IMAGE}" =~ ${RUNTIME_PATTERN} ]]; then
    echo "RUNTIME_IMAGE needs REGISTRY/ihv-failure-runtime@sha256:<64 hex>." >&2
    exit 2
fi
readonly CRONJOB="ihv-prometheus-alert-email"
VALIDATION_JOB="ihv-prometheus-email-validation-$(date -u +%Y%m%d%H%M%S)"
readonly VALIDATION_JOB

kubectl -n "${NAMESPACE}" create job "${VALIDATION_JOB}" \
    --from="cronjob/${CRONJOB}" \
    --dry-run=client \
    -o json | \
    jq --arg runtime "${RUNTIME_IMAGE}" -f "${SCRIPT_DIR}/email_validation_job.jq" | \
    kubectl create -f -

if ! kubectl -n "${NAMESPACE}" wait \
    --for=condition=complete \
    --timeout=120s \
    "job/${VALIDATION_JOB}"; then
    kubectl -n "${NAMESPACE}" logs "job/${VALIDATION_JOB}" --all-containers=true || true
    exit 1
fi
if ! kubectl -n "${NAMESPACE}" logs \
    "job/${VALIDATION_JOB}" \
    --all-containers=true; then
    echo "Validation completed; finished-pod logs were unavailable from the kubelet." >&2
fi
