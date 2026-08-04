#!/usr/bin/env bash
set -euo pipefail

# Purpose: Run one kubectl operation with bounded retries and refreshed in-cluster credentials.
# Usage: run_kubectl_with_retry.sh <kubectl-arguments...>
# Environment: KUBECTL_RETRY_ATTEMPTS, KUBECTL_RETRY_DELAY_SECONDS, and
#              KUBECTL_REQUEST_TIMEOUT bound the retry loop. KUBERNETES_SERVICE_* and
#              KUBERNETES_SERVICEACCOUNT_DIR select the projected in-cluster credential.
# Exit: The kubectl status after the final attempt, or 2 for invalid configuration/usage.

attempts="${KUBECTL_RETRY_ATTEMPTS:-6}"
retry_delay_seconds="${KUBECTL_RETRY_DELAY_SECONDS:-10}"
request_timeout="${KUBECTL_REQUEST_TIMEOUT:-30s}"
service_account_dir="${KUBERNETES_SERVICEACCOUNT_DIR:-/var/run/secrets/kubernetes.io/serviceaccount}"
kubeconfig_dir=""

if [[ $# -eq 0 ]]; then
    echo "Usage: $0 <kubectl-arguments...>" >&2
    exit 2
fi
if ! [[ "${attempts}" =~ ^[1-9][0-9]*$ ]]; then
    echo "KUBECTL_RETRY_ATTEMPTS must be a positive integer: ${attempts}" >&2
    exit 2
fi
if ! [[ "${retry_delay_seconds}" =~ ^[0-9]+$ ]]; then
    echo "KUBECTL_RETRY_DELAY_SECONDS must be a non-negative integer: ${retry_delay_seconds}" >&2
    exit 2
fi

trap 'if [[ -n "${kubeconfig_dir}" ]]; then rm -rf "${kubeconfig_dir}"; fi' EXIT

configure_incluster_credentials() {
    if [[ -z "${KUBERNETES_SERVICE_HOST:-}" ]]; then
        return 0
    fi

    token_path="${service_account_dir}/token"
    ca_path="${service_account_dir}/ca.crt"
    namespace_path="${service_account_dir}/namespace"
    if [[ ! -r "${token_path}" || ! -r "${ca_path}" ]]; then
        echo "kubectl retry: service-account token or CA is unreadable under ${service_account_dir}" >&2
        return 1
    fi

    if [[ -z "${kubeconfig_dir}" ]]; then
        kubeconfig_dir="$(mktemp -d "${TMPDIR:-/tmp}/ihv-kubectl-retry.XXXXXX")"
        export KUBECONFIG="${kubeconfig_dir}/config"
    fi
    kube_host="${KUBERNETES_SERVICE_HOST}"
    kube_port="${KUBERNETES_SERVICE_PORT_HTTPS:-${KUBERNETES_SERVICE_PORT:-443}}"
    kube_namespace="${POD_NAMESPACE:-${K8S_NAMESPACE:-default}}"
    if [[ -r "${namespace_path}" ]]; then
        kube_namespace="$(<"${namespace_path}")"
    fi

    kubectl config set-cluster ihv-incluster \
        --server="https://${kube_host}:${kube_port}" \
        --certificate-authority="${ca_path}" \
        --embed-certs=true >/dev/null
    kubectl config set-credentials ihv-incluster \
        --token="$(<"${token_path}")" >/dev/null
    kubectl config set-context ihv-incluster \
        --cluster=ihv-incluster \
        --user=ihv-incluster \
        --namespace="${kube_namespace}" >/dev/null
    kubectl config use-context ihv-incluster >/dev/null
}

status=1
for ((attempt = 1; attempt <= attempts; attempt += 1)); do
    if configure_incluster_credentials; then
        if kubectl --request-timeout="${request_timeout}" "$@"; then
            exit 0
        else
            status=$?
        fi
    else
        status=$?
    fi
    if ((attempt < attempts)); then
        echo "kubectl attempt ${attempt}/${attempts} failed; refreshing credentials and retrying" >&2
        sleep "${retry_delay_seconds}"
    fi
done

exit "${status}"
