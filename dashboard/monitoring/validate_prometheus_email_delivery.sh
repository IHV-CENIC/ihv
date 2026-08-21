#!/usr/bin/env bash
# Send a clearly labeled SMTP failure/recovery pair through the live Prometheus email bridge.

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
