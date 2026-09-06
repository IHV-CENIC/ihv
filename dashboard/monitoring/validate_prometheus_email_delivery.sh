#!/usr/bin/env bash
# Purpose: Send one labeled SMTP failure and recovery pair through the live email bridge.
# Usage: ./dashboard/monitoring/validate_prometheus_email_delivery.sh
# Environment: NAMESPACE selects the target namespace and defaults to nrp-thingsboard.
# Side effects: Creates one time-stamped Job from the bridge CronJob, which then removes itself.
# Exit: 1 when the validation Job does not complete.

set -euo pipefail

readonly NAMESPACE="${NAMESPACE:-nrp-thingsboard}"
readonly CRONJOB="ihv-prometheus-alert-email"
VALIDATION_JOB="ihv-prometheus-email-validation-$(date -u +%Y%m%d%H%M%S)"
readonly VALIDATION_JOB

kubectl -n "${NAMESPACE}" create job "${VALIDATION_JOB}" \
    --from="cronjob/${CRONJOB}" \
    --dry-run=client \
    -o json | \
    jq '
        del(
            .metadata.ownerReferences,
            .metadata.annotations["cronjob.kubernetes.io/instantiate"]
        )
        | .spec.ttlSecondsAfterFinished = 3600
        | .spec.template.spec.containers[0].args = ["--validate-delivery"]
    ' | \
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
