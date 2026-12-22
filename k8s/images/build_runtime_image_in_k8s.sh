#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build and push one runtime image inside Kubernetes. The build context is staged
# in S3 and Kaniko runs on a native Linux node, so this workflow never depends on a local Docker
# daemon, laptop CPU architecture, or local registry credentials.
#
# Usage:
#   eval "$(FIELD_CAPTURE_COMPONENT=api TAG=20260718-field-capture bash k8s/images/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=stt TAG=20260718-field-capture bash k8s/images/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=auth TAG=20260718-field-capture bash k8s/images/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=sensor TAG=20260820-sensor bash k8s/images/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=sensor-reconciliation TAG=20260821-reconciliation bash k8s/images/build_runtime_image_in_k8s.sh)"
#
# Set BUILD_CONTEXT_OUTPUT to a new archive path to prepare the context without upload
# or publication. The destination must not exist.
#
# Components:
#   api (default)  map/k8s/Dockerfile.field-capture; also emits the worker image export.
#   stt            map/k8s/Dockerfile.field-capture-stt.
#   auth           map/k8s/Dockerfile.better-auth.
#   sensor         ingestion/sensors/k8s/Dockerfile.sensor-ingestion.
#   sensor-notebook notebooks/images/Dockerfile.sensor-jupyterhub.
#   yolo-notebook  notebooks/images/Dockerfile.yolo-jupyterhub.
#   sam3-notebook  notebooks/images/Dockerfile.sam3-jupyterhub.
#   nerfstudio-notebook
#                  notebooks/images/Dockerfile.nerfstudio-jupyterhub.
#   collectors     sensors/k8s/Dockerfile.collectors.
#   operations     k8s/images/Dockerfile.operations.
#   alert-audit-backup storage/recovery/protection/Dockerfile.alert-audit-backup.
#   alert-audit-postgres k8s/monitoring/Dockerfile.alert-audit-postgres.
#   failure-runtime k8s/images/Dockerfile.failure-runtime.
#   influx-runtime sensors/influxdb/runtime/Dockerfile.python.
#   influx-public-api sensors/influxdb/public_api/Dockerfile.
#   influx-restore sensors/influxdb/runtime/Dockerfile.restore.
#   timescaledb-spilo sensors/influxdb/runtime/Dockerfile.timescaledb-spilo.
#   gitlab-runner k8s/ci/Dockerfile.gitlab-runner.
#   postgres-tls   map/k8s/Dockerfile.postgres-tls.
#   map-postgis    map/k8s/Dockerfile.postgis-archive.
#   cvat-postgres  vision/cvat/k8s/Dockerfile.postgres-replica.
#   wal-g          storage/recovery/walg/Dockerfile.wal-g.
#   sensor-reconciliation
#                  sensors/reconciliation/k8s/Dockerfile.reconciliation.
#
# Build inputs: the context holds the Dockerfile plus each file and folder in the source list of
# the component. The sources column of k8s/images/native-image-catalog.tsv gives that list.
# A component without a list stages only its Dockerfile. The auth component keeps its own
# staging. The failure-runtime, alert-audit-backup, and s3-mirror components also get the
# failure-logging assets that k8s/failure_logging/failure_logging_asset_paths.sh lists.

# Bash reads long-running scripts incrementally. Freeze this invocation before waiting on Jobs.
if [[ "${IHV_IMAGE_BUILD_SNAPSHOT:-}" != "${BASH_SOURCE[0]}" ]]; then
    build_project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    mkdir -p "${build_project_root}/tmp"
    build_snapshot="$(mktemp "${build_project_root}/tmp/runtime-build.XXXXXX")"
    trap 'rm -f "${build_snapshot}"' EXIT
    cp "${BASH_SOURCE[0]}" "${build_snapshot}"
    IHV_IMAGE_BUILD_SNAPSHOT="${build_snapshot}" \
    IHV_IMAGE_BUILD_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" \
        bash "${build_snapshot}" "$@"
    exit 0
fi

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${IHV_IMAGE_BUILD_ROOT:-$(cd "${here}/../.." && pwd)}"

: "${FIELD_CAPTURE_COMPONENT:=api}"
# shellcheck disable=SC1091
# shellcheck source=../jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"
# shellcheck source=k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

k8s_image_require_cmd git

component_spec="$(k8s_image_component_spec "${root}/k8s/images/native-image-catalog.tsv" runtime "${FIELD_CAPTURE_COMPONENT}")" || {
    echo "FIELD_CAPTURE_COMPONENT must be a runtime component in native-image-catalog.tsv, got: ${FIELD_CAPTURE_COMPONENT}" >&2
    exit 2
}
IFS=$'\t' read -r dockerfile_relative_path image_name export_name component_sources_file kaniko_memory \
    <<<"${component_spec}"
if [[ "${component_sources_file}" != "-" ]]; then
    sources_file="${component_sources_file}"
fi

dockerfile_path="${root}/${dockerfile_relative_path}"
[[ -f "${dockerfile_path}" ]] || { echo "Missing ${dockerfile_path}" >&2; exit 2; }

# Stage the Dockerfile and the component's sources in $2/context, then pack them into $1.
write_runtime_context() {
    local archive="$1" scratch="$2" context="$2/context" source_list runtime_context
    mkdir -p "${context}/$(dirname "${dockerfile_relative_path}")"
    cp "${dockerfile_path}" "${context}/${dockerfile_relative_path}"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "auth" ]]; then
        mkdir -p "${context}/map"
        cp -R "${root}/map/better_auth" "${context}/map/better_auth"
        rm -rf "${context}/map/better_auth/node_modules"
        mkdir -p "${context}/dev/install"
        cp "${root}/dev/install/install_npm.sh" "${context}/dev/install/install_npm.sh"
    else
        source_list="${scratch}/sources.txt"
        runtime_context="${context}"
        : >"${source_list}"
        if [[ " failure-runtime alert-audit-backup s3-mirror " == *" ${FIELD_CAPTURE_COMPONENT} "* ]]; then
            # shellcheck source=../failure_logging/failure_logging_asset_paths.sh
            source "${root}/k8s/failure_logging/failure_logging_asset_paths.sh"
            failure_logging_asset_paths >"${scratch}/failure-logging-assets.txt"
            cat "${scratch}/failure-logging-assets.txt" >>"${source_list}"
        fi
        if [[ -n "${sources_file:-}" ]]; then
            cat "${root}/${sources_file}" >>"${source_list}"
        fi
        if [[ "${FIELD_CAPTURE_COMPONENT}" == "alert-audit-backup" ]]; then
            runtime_context="${runtime_context}/runtime"
        fi
        k8s_image_stage_source_list "${root}" "${runtime_context}" "${source_list}"
        if [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" || "${FIELD_CAPTURE_COMPONENT}" == "s3-mirror" ]]; then
            python3 "${root}/k8s/failure_logging/failure_logging_runtime.py" \
                --source-root "${runtime_context}" \
                --asset-list "${scratch}/failure-logging-assets.txt" \
                "${runtime_context}/failure-logging.pyz"
        fi
    fi
    k8s_image_pack_context "${context}" "${archive}"
}

k8s_image_build_prepare "${image_name}" write_runtime_context

# The newer Kaniko RUN snapshotter drops the removals that replace the base-image package
# metadata of the Nerfstudio wrapper, so stale dist-info would reach its published image.
if [[ "${FIELD_CAPTURE_COMPONENT}" == "nerfstudio-notebook" ]]; then
    export IMAGE_BUILD_KANIKO_USE_NEW_RUN=false
fi

# CUDA images can spend more than the shared 20-minute default serializing and publishing their
# archive even after dependency installation succeeds.
WAIT_TIMEOUT="${WAIT_TIMEOUT:-2h}" k8s_image_build_publish "${root}" \
    "${dockerfile_relative_path}" "${kaniko_memory}"

echo "Built and pushed immutable runtime image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
if [[ "${FIELD_CAPTURE_COMPONENT}" == "api" ]]; then
    echo "export MAP_FIELD_CAPTURE_WORKER_IMAGE=${immutable_image}"
fi
echo "export MAP_FIELD_CAPTURE_BUILD_JOB=${job_name}"
