#!/usr/bin/env bash

# Purpose: Capture Kubernetes resource diagnostics into a caller-provided failure-log bundle.
# Usage: Source from a Bash entrypoint, then call failure_log_capture_resource_bundle.
# Inputs: A bundle path, namespace, supported resource type/name, and log tail length.
# Notes: Requires kubectl and failure_logging_path_common.sh to be sourced first.

failure_log_capture_command() {
    local output_path="$1"
    shift
    {
        printf '$'
        for arg in "$@"; do
            printf ' %q' "$arg"
        done
        printf '\n'
        "$@"
    } >"${output_path}" 2>&1 || true
}

failure_log_write_metadata() {
    local output_path="$1"
    local resource_type="$2"
    local resource_name="$3"
    local namespace="$4"
    local reason="$5"
    local timestamp="$6"
    local bucket="$7"
    local prefix="$8"

    cat >"${output_path}" <<EOF
resource_type=${resource_type}
resource_name=${resource_name}
namespace=${namespace}
reason=${reason}
timestamp=${timestamp}
bucket=${bucket}
prefix=${prefix}
EOF
}

failure_log_capture_pod_artifacts() {
    local bundle_dir="$1"
    local namespace="$2"
    local pod_name="$3"
    local tail_lines="$4"
    local base_name

    base_name="$(failure_log_slugify_path_component "${pod_name}")"
    failure_log_capture_command "${bundle_dir}/${base_name}-describe.txt" \
        kubectl -n "${namespace}" describe "pod/${pod_name}"
    failure_log_capture_command "${bundle_dir}/${base_name}-logs.txt" \
        kubectl -n "${namespace}" logs "pod/${pod_name}" --all-containers --timestamps --tail="${tail_lines}"
    failure_log_capture_command "${bundle_dir}/${base_name}-previous-logs.txt" \
        kubectl -n "${namespace}" logs "pod/${pod_name}" --all-containers --previous --timestamps --tail="${tail_lines}"
}

failure_log_capture_pod_list() {
    local namespace="$1"
    local selector="$2"

    kubectl -n "${namespace}" get pods -l "${selector}" \
        -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' 2>/dev/null || true
}

failure_log_selector_for_resource() {
    local namespace="$1"
    local resource_type="$2"
    local resource_name="$3"

    # shellcheck disable=SC2016 # Kubernetes go-template variables are expanded by kubectl.
    kubectl -n "${namespace}" get "${resource_type}/${resource_name}" \
        -o go-template='{{range $k,$v := .spec.selector.matchLabels}}{{printf "%s=%s," $k $v}}{{end}}' \
        2>/dev/null || true
}

failure_log_capture_selector_bundle() {
    local bundle_dir="$1"
    local namespace="$2"
    local selector="$3"
    local tail_lines="$4"
    local related_resource="$5"
    local related_output="$6"
    local pod_names pod_name

    selector="${selector%,}"
    if [[ -z "${selector}" ]]; then
        return 0
    fi
    if [[ -n "${related_resource}" && -n "${related_output}" ]]; then
        failure_log_capture_command "${bundle_dir}/${related_output}" \
            kubectl -n "${namespace}" get "${related_resource}" -l "${selector}" -o wide
    fi
    failure_log_capture_command "${bundle_dir}/pods.txt" \
        kubectl -n "${namespace}" get pods -l "${selector}" -o wide
    pod_names="$(failure_log_capture_pod_list "${namespace}" "${selector}")"
    while IFS= read -r pod_name; do
        if [[ -n "${pod_name}" ]]; then
            failure_log_capture_pod_artifacts "${bundle_dir}" "${namespace}" "${pod_name}" "${tail_lines}"
        fi
    done <<<"${pod_names}"
}

failure_log_capture_job_bundle() {
    local bundle_dir="$1"
    local namespace="$2"
    local resource_name="$3"
    local tail_lines="$4"
    local pod_names pod_name

    failure_log_capture_command "${bundle_dir}/job-describe.txt" \
        kubectl -n "${namespace}" describe "job/${resource_name}"
    failure_log_capture_command "${bundle_dir}/pods.txt" \
        kubectl -n "${namespace}" get pods -l "job-name=${resource_name}" -o wide
    failure_log_capture_command "${bundle_dir}/job-logs.txt" \
        kubectl -n "${namespace}" logs -l "job-name=${resource_name}" --all-containers --timestamps --tail="${tail_lines}"
    pod_names="$(failure_log_capture_pod_list "${namespace}" "job-name=${resource_name}")"
    while IFS= read -r pod_name; do
        if [[ -n "${pod_name}" ]]; then
            failure_log_capture_pod_artifacts "${bundle_dir}" "${namespace}" "${pod_name}" "${tail_lines}"
        fi
    done <<<"${pod_names}"
}

failure_log_capture_controller_bundle() {
    local bundle_dir="$1"
    local namespace="$2"
    local resource_type="$3"
    local resource_name="$4"
    local tail_lines="$5"
    local related_resource="$6"
    local related_output="$7"
    local selector

    failure_log_capture_command "${bundle_dir}/${resource_type}-describe.txt" \
        kubectl -n "${namespace}" describe "${resource_type}/${resource_name}"
    failure_log_capture_command "${bundle_dir}/rollout-status.txt" \
        kubectl -n "${namespace}" rollout status "${resource_type}/${resource_name}" --timeout=1s
    selector="$(failure_log_selector_for_resource "${namespace}" "${resource_type}" "${resource_name}")"
    failure_log_capture_selector_bundle \
        "${bundle_dir}" \
        "${namespace}" \
        "${selector}" \
        "${tail_lines}" \
        "${related_resource}" \
        "${related_output}"
}

failure_log_capture_resource_bundle() {
    local bundle_dir="$1"
    local namespace="$2"
    local resource_type="$3"
    local resource_name="$4"
    local tail_lines="$5"

    case "${resource_type}" in
        job)
            failure_log_capture_job_bundle "${bundle_dir}" "${namespace}" "${resource_name}" "${tail_lines}"
            ;;
        pod)
            failure_log_capture_pod_artifacts "${bundle_dir}" "${namespace}" "${resource_name}" "${tail_lines}"
            ;;
        deployment)
            failure_log_capture_controller_bundle \
                "${bundle_dir}" "${namespace}" deployment "${resource_name}" "${tail_lines}" rs replicasets.txt
            ;;
        statefulset)
            failure_log_capture_controller_bundle \
                "${bundle_dir}" "${namespace}" statefulset "${resource_name}" "${tail_lines}" \
                controllerrevisions controllerrevisions.txt
            ;;
        esac
}
