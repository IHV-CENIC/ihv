#!/usr/bin/env bash
set -euo pipefail

# Purpose: Check Dagster run-launcher pods for scheduling and image-pull failures.
# Usage: ./ingestion/dagster/check_dagster_run_pods.sh
# Environment: MAP_DAGSTER_RUN_POD_* values select pods and bound retries, pending age,
#              request timeouts, scheduled-run age, projected-token age, and analyzer paths;
#              POD_NAMESPACE selects the namespace.
# Inputs: Reads pod and Warning-event JSON through kubectl and the mounted service-account token.
# Outputs: Prints a healthy summary or issue list for the shared failure-logging wrapper.
# Exit: 0 when healthy or intentionally skipped as obsolete, 1 for health/API failures,
#       and 2 for invalid numeric configuration.

namespace="${POD_NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}"
selector="${MAP_DAGSTER_RUN_POD_SELECTOR:-app=map-dagster-run}"
field_selector="${MAP_DAGSTER_RUN_POD_FIELD_SELECTOR:-status.phase!=Succeeded,status.phase!=Failed}"
max_pending_seconds="${MAP_DAGSTER_RUN_POD_MAX_PENDING_SECONDS:-900}"
kubectl_request_timeout="${MAP_DAGSTER_RUN_POD_KUBECTL_REQUEST_TIMEOUT:-30s}"
kubectl_attempts="${MAP_DAGSTER_RUN_POD_KUBECTL_ATTEMPTS:-3}"
kubectl_retry_delay_seconds="${MAP_DAGSTER_RUN_POD_KUBECTL_RETRY_DELAY_SECONDS:-2}"
scheduled_job_max_age_seconds="${MAP_DAGSTER_RUN_POD_SCHEDULE_MAX_AGE_SECONDS:-600}"
scheduled_job_name="${MAP_DAGSTER_RUN_POD_JOB_NAME:-${POD_NAME:-}}"
projected_token_max_age_seconds="${MAP_DAGSTER_RUN_POD_TOKEN_MAX_AGE_SECONDS:-300}"
now_epoch="${MAP_DAGSTER_RUN_POD_HEALTH_NOW_EPOCH:-}"
python_bin="${PYTHON:-python3}"
check_timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
health_analyzer="${MAP_DAGSTER_RUN_POD_HEALTH_ANALYZER:-${script_dir}/dagster_run_pod_health_cli.py}"
freshness_analyzer="${MAP_DAGSTER_RUN_POD_FRESHNESS_ANALYZER:-${script_dir}/dagster_run_pod_freshness.py}"
application_analyzer="${MAP_DAGSTER_APPLICATION_HEALTH_ANALYZER:-${script_dir}/dagster_application_health.py}"

tmp_json="$(mktemp "${TMPDIR:-/tmp}/dagster-run-pods.json.XXXXXX")"
tmp_events_json="$(mktemp "${TMPDIR:-/tmp}/dagster-run-events.json.XXXXXX")"
kubectl_stderr="$(mktemp "${TMPDIR:-/tmp}/dagster-run-pods.stderr.XXXXXX")"
trap 'rm -f "${tmp_json}" "${tmp_events_json}" "${kubectl_stderr}"' EXIT

projected_token_state() {
    "${python_bin}" "${freshness_analyzer}" \
        token-state \
        "${token_path}" \
        "${projected_token_max_age_seconds}" \
        "${now_epoch}"
}

scheduled_job_state() {
    "${python_bin}" "${freshness_analyzer}" \
        schedule-state \
        "${scheduled_job_name}" \
        "${scheduled_job_max_age_seconds}" \
        "${now_epoch}"
}

configure_kubectl_incluster() {
    if [[ -z "${KUBERNETES_SERVICE_HOST:-}" ]]; then
        return 0
    fi

    service_account_dir="${KUBERNETES_SERVICEACCOUNT_DIR:-/var/run/secrets/kubernetes.io/serviceaccount}"
    token_path="${service_account_dir}/token"
    ca_path="${service_account_dir}/ca.crt"
    namespace_path="${service_account_dir}/namespace"
    if [[ ! -r "${token_path}" || ! -r "${ca_path}" ]]; then
        echo "Dagster run pod health check at ${check_timestamp}: service account token or CA is not readable under ${service_account_dir}" >&2
        return 1
    fi

    token_state="$(projected_token_state)"
    if [[ "${token_state}" == "expired" || "${token_state}" == "too-old" ]]; then
        echo "Dagster run pod health check at ${check_timestamp}: skipping stale projected service account token (${token_state}); the pod started too late for a trustworthy API check" >&2
        return 75
    fi

    kube_host="${KUBERNETES_SERVICE_HOST:-kubernetes.default.svc}"
    kube_port="${KUBERNETES_SERVICE_PORT_HTTPS:-${KUBERNETES_SERVICE_PORT:-443}}"
    kube_namespace="${namespace}"
    if [[ -r "${namespace_path}" ]]; then
        kube_namespace="$(cat "${namespace_path}")"
    fi

    kubeconfig_dir="${TMPDIR:-/tmp}/map-dagster-kubeconfig"
    mkdir -p "${kubeconfig_dir}"
    export KUBECONFIG="${kubeconfig_dir}/config"

    kubectl config set-cluster map-dagster-incluster \
        --server="https://${kube_host}:${kube_port}" \
        --certificate-authority="${ca_path}" \
        --embed-certs=true >/dev/null
    kubectl config set-credentials map-dagster-incluster \
        --token="$(cat "${token_path}")" >/dev/null
    kubectl config set-context map-dagster-incluster \
        --cluster=map-dagster-incluster \
        --user=map-dagster-incluster \
        --namespace="${kube_namespace}" >/dev/null
    kubectl config use-context map-dagster-incluster >/dev/null
}

if ! [[ "${scheduled_job_max_age_seconds}" =~ ^[1-9][0-9]*$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_SCHEDULE_MAX_AGE_SECONDS must be a positive integer: ${scheduled_job_max_age_seconds}" >&2
    exit 2
fi
if ! [[ "${projected_token_max_age_seconds}" =~ ^[1-9][0-9]*$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_TOKEN_MAX_AGE_SECONDS must be a positive integer: ${projected_token_max_age_seconds}" >&2
    exit 2
fi

schedule_state="$(scheduled_job_state)"
if [[ "${schedule_state}" == "too-old" ]]; then
    echo "Dagster run pod health check at ${check_timestamp}: skipping obsolete scheduled invocation ${scheduled_job_name}; it is more than ${scheduled_job_max_age_seconds} seconds past its CronJob schedule" >&2
    exit 0
fi

if configure_kubectl_incluster; then
    :
else
    configure_status=$?
    if ((configure_status == 75)); then
        exit 0
    fi
    exit 1
fi

if ! [[ "${kubectl_attempts}" =~ ^[1-9][0-9]*$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_KUBECTL_ATTEMPTS must be a positive integer: ${kubectl_attempts}" >&2
    exit 2
fi
if ! [[ "${kubectl_retry_delay_seconds}" =~ ^[0-9]+$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_KUBECTL_RETRY_DELAY_SECONDS must be a non-negative integer: ${kubectl_retry_delay_seconds}" >&2
    exit 2
fi

kubectl_args=(--request-timeout="${kubectl_request_timeout}" -n "${namespace}" get pods -l "${selector}" -o json)
if [[ -n "${field_selector}" ]]; then
    kubectl_args+=(--field-selector "${field_selector}")
fi

status=1
for ((attempt = 1; attempt <= kubectl_attempts; attempt += 1)); do
    if kubectl "${kubectl_args[@]}" >"${tmp_json}" 2>"${kubectl_stderr}"; then
        status=0
        break
    else
        status=$?
    fi
    if ((attempt < kubectl_attempts)); then
        echo "Dagster run pod health check at ${check_timestamp}: kubectl list attempt ${attempt}/${kubectl_attempts} failed; retrying" >&2
        sleep "${kubectl_retry_delay_seconds}"
    fi
done
if ((status != 0)); then
    echo "Dagster run pod health check failed at ${check_timestamp}: kubectl could not list pods in namespace ${namespace}" >&2
    cat "${kubectl_stderr}" >&2
    exit "${status}"
fi

if ! kubectl \
    --request-timeout="${kubectl_request_timeout}" \
    -n "${namespace}" \
    get events \
    --field-selector type=Warning \
    -o json >"${tmp_events_json}" 2>"${kubectl_stderr}"; then
    echo "Dagster run pod health check at ${check_timestamp}: warning events are unavailable; continuing with pod status only" >&2
    cat "${kubectl_stderr}" >&2
    printf '{"items":[]}\n' >"${tmp_events_json}"
fi

"${python_bin}" "${health_analyzer}" \
    "${tmp_json}" \
    "${tmp_events_json}" \
    "${max_pending_seconds}" \
    "${now_epoch}" \
    "${check_timestamp}"


"${python_bin}" "${application_analyzer}" \
    --url "${MAP_DAGSTER_GRAPHQL_URL:-http://map-dagster-webserver:3000/graphql}" \
    --timeout "${MAP_DAGSTER_GRAPHQL_TIMEOUT_SECONDS:-15}" \
    --location "${MAP_DAGSTER_CODE_LOCATION:-map_ingestion}"
