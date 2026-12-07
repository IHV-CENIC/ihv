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
#   collectors     sensors/k8s/Dockerfile.collectors.
#   operations     k8s/images/Dockerfile.operations.
#   alert-audit-backup storage/recovery/Dockerfile.alert-audit-backup.
#   alert-audit-postgres k8s/monitoring/Dockerfile.alert-audit-postgres.
#   failure-runtime k8s/images/Dockerfile.failure-runtime.
#   influx-runtime sensors/influxdb/runtime/Dockerfile.python.
#   influx-public-api sensors/influxdb/public_api/Dockerfile.
#   influx-restore sensors/influxdb/runtime/Dockerfile.restore.
#   timescaledb-spilo sensors/influxdb/runtime/Dockerfile.timescaledb-spilo.
#   gitlab-runner k8s/ci/Dockerfile.gitlab-runner.
#   postgres-tls   map/k8s/Dockerfile.postgres-tls.
#   map-postgis    map/k8s/Dockerfile.postgis-archive.
#   cvat-postgres  yolo/k8s/Dockerfile.postgres-replica.
#   sensor-reconciliation
#                  sensors/chirpstack/Dockerfile.reconciliation.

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
: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
: "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"
# shellcheck disable=SC1091
# shellcheck source=../splat/scripts/manifest_rendering.sh
source "${root}/splat/scripts/manifest_rendering.sh"
# shellcheck source=k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck disable=SC1091
source "${root}/k8s/images/k8s_image_build_common.sh"

: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"
: "${IMAGE_PUBLISH_PARALLEL_COPIES:=1}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd git
k8s_image_require_cmd python3
k8s_image_require_cmd tar

component_spec="$(k8s_image_component_spec "${root}/k8s/images/native-image-catalog.tsv" runtime "${FIELD_CAPTURE_COMPONENT}")" || {
    echo "FIELD_CAPTURE_COMPONENT must be a runtime component in native-image-catalog.tsv, got: ${FIELD_CAPTURE_COMPONENT}" >&2
    exit 2
}
IFS=$'\t' read -r dockerfile_relative_path image_name export_name component_sources_file <<<"${component_spec}"
if [[ "${component_sources_file}" != "-" ]]; then
    sources_file="${component_sources_file}"
fi

dockerfile_path="${root}/${dockerfile_relative_path}"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
[[ -f "${dockerfile_path}" ]] || { echo "Missing ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing ${template_path}" >&2; exit 2; }
[[ -f "${root}/splat/scripts/upload_buildctx_from_archive.sh" ]] || {
    echo "Missing ${root}/splat/scripts/upload_buildctx_from_archive.sh" >&2
    exit 2
}
[[ -x "${root}/k8s/jobs/wait_job.sh" ]] || {
    echo "Missing ${root}/k8s/jobs/wait_job.sh" >&2
    exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || { echo "Resolved empty registry tag." >&2; exit 2; }

destination_image="${REGISTRY_REPO}/${image_name}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${image_name}-${TAG}-$(date +%H%M%S)")"
job_name="${job_name:0:63}"
job_name="${job_name%-}"
job_name="$(k8s_image_build_job_name "${job_name}")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${image_name}-${TAG}.tgz"

mkdir -p "${root}/tmp"
tmpdir="$(mktemp -d "${root}/tmp/runtime-build-context.XXXXXX")"
trap 'k8s_image_cleanup_context "${tmpdir}"' EXIT
if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
    k8s_image_require_build_context_input
    archive_path="${BUILD_CONTEXT_INPUT}"
else
    mkdir -p "${tmpdir}/context/$(dirname "${dockerfile_relative_path}")" \
        "${tmpdir}/context/map"
    cp "${dockerfile_path}" "${tmpdir}/context/${dockerfile_relative_path}"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "auth" ]]; then
        cp -R "${root}/map/better_auth" "${tmpdir}/context/map/better_auth"
        rm -rf "${tmpdir}/context/map/better_auth/node_modules"
    elif [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" || -n "${sources_file:-}" ]]; then
        source_list="${tmpdir}/sources.txt"
        runtime_context="${tmpdir}/context"
        : >"${source_list}"
        if [[ " failure-runtime alert-audit-backup s3-mirror " == *" ${FIELD_CAPTURE_COMPONENT} "* ]]; then
            # shellcheck source=failure_logging_asset_paths.sh
            source "${root}/k8s/failure_logging/failure_logging_asset_paths.sh"
            failure_logging_asset_paths >"${tmpdir}/failure-logging-assets.txt"
            cat "${tmpdir}/failure-logging-assets.txt" >>"${source_list}"
        fi
        if [[ -n "${sources_file:-}" ]]; then
            cat "${root}/${sources_file}" >>"${source_list}"
        fi
        if [[ "${FIELD_CAPTURE_COMPONENT}" == "alert-audit-backup" ]]; then
            runtime_context="${runtime_context}/runtime"
        fi
        while IFS= read -r source_relative_path; do
            k8s_image_stage_source_file "${root}" "${runtime_context}" "${source_relative_path}"
        done <"${source_list}"
        if [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" ]]; then
            k8s_image_stage_source_file "${root}" "${runtime_context}" \
                "sensors/chirpstack/chirpstack_archive_deadman.py"
            k8s_image_stage_source_file "${root}" "${runtime_context}" \
                "k8s/failure_logging/archive_failed_jobs.py"
        fi
        if [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" || "${FIELD_CAPTURE_COMPONENT}" == "s3-mirror" ]]; then
            python3 "${root}/k8s/failure_logging/failure_logging_runtime.py" \
                --source-root "${runtime_context}" \
                --asset-list "${tmpdir}/failure-logging-assets.txt" \
                "${runtime_context}/failure-logging.pyz"
        fi
    elif [[ "${FIELD_CAPTURE_COMPONENT}" == "sensor" ]]; then
        mkdir -p "${tmpdir}/context/sensors/influxdb" "${tmpdir}/context/common" "${tmpdir}/context/k8s" "${tmpdir}/context/ingestion"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/transport/http_transport.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/influxdb/query_transport.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/influxdb/sensor_notebook.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/influxdb/sensor_notebook_sources.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postgres_json.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postgres_runtime.py"
        cp -R "${root}/ingestion/sensors/." "${tmpdir}/context/ingestion/sensors/"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/environment.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/json_helpers.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/numeric_values.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/time_helpers.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/runtime/incluster_runtime.py"
    elif [[ "${FIELD_CAPTURE_COMPONENT}" == "sensor-reconciliation" ]]; then
        mkdir -p "${tmpdir}/context/ingestion"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "ingestion/config/boundary_aliases.json"
        for package in sensors map common k8s ingestion; do
            while IFS= read -r source_relative_path; do
                source_path="${root}/${source_relative_path}"
                [[ -f "${source_path}" ]] || continue
                k8s_image_stage_source_file "${root}" "${tmpdir}/context" "${source_relative_path}"
            done < <(
                git -C "${root}" ls-files -co --exclude-standard -- \
                    ":(glob)${package}/**/*.py"
            )
        done
        mkdir -p "${tmpdir}/context/sensors/chirpstack/reconciliation"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/chirpstack/reconciliation/sensor-store-parity.json"
        # Normalize the disposable build-context copy to a stable mode:
        # Kaniko's tar snapshotter otherwise preserves the host UID/mode despite COPY --chown.
        chmod 0644 \
            "${tmpdir}/context/sensors/chirpstack/reconciliation/sensor-store-parity.json"
    else
        mkdir -p "${tmpdir}/context/common" "${tmpdir}/context/k8s" "${tmpdir}/context/ingestion" "${tmpdir}/context/storage"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postgres_json.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postgres_runtime.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_client.py"
        cp -R "${root}/map/field_capture" "${tmpdir}/context/map/field_capture"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/environment.py"
    fi
    find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +

    archive_path="${tmpdir}/${image_name}-context.tgz"
    COPYFILE_DISABLE=1 tar --exclude='._*' --exclude='.DS_Store' -czf "${archive_path}" -C "${tmpdir}/context" .
fi

if [[ -n "${BUILD_CONTEXT_OUTPUT:-}" ]]; then
    k8s_image_export_build_context "${archive_path}" "${BUILD_CONTEXT_OUTPUT}"
    exit 0
fi

ARCHIVE_PATH="${archive_path}" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${root}/splat/scripts/upload_buildctx_from_archive.sh"

job_yaml="${tmpdir}/build-${image_name}.yaml"
S3_CONTEXT_KEY="${s3_context_key}" \
IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES}" \
k8s_image_render_archive_job \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/${dockerfile_relative_path}" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
# CUDA images can spend more than the shared 20-minute default serializing and publishing their
# archive even after dependency installation succeeds.
WAIT_TIMEOUT="${WAIT_TIMEOUT:-2h}" \
    "${root}/k8s/jobs/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}")"

immutable_image="${REGISTRY_REPO}/${image_name}@${image_digest}"
echo "Built and pushed immutable runtime image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
if [[ "${FIELD_CAPTURE_COMPONENT}" == "api" ]]; then
    echo "export MAP_FIELD_CAPTURE_WORKER_IMAGE=${immutable_image}"
fi
echo "export MAP_FIELD_CAPTURE_BUILD_JOB=${job_name}"
