#!/usr/bin/env bash
set -euo pipefail

# Build and push one protected field-capture image inside Kubernetes. The build context is staged
# in S3 and Kaniko runs on a native Linux node, so this workflow never depends on a local Docker
# daemon, laptop CPU architecture, or local registry credentials.
#
# Usage:
#   eval "$(FIELD_CAPTURE_COMPONENT=api TAG=20260718-field-capture bash map/scripts/build_field_capture_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=stt TAG=20260718-field-capture bash map/scripts/build_field_capture_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=auth TAG=20260718-field-capture bash map/scripts/build_field_capture_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=sensor TAG=20260820-sensor bash map/scripts/build_field_capture_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=sensor-reconciliation TAG=20260821-reconciliation bash map/scripts/build_field_capture_image_in_k8s.sh)"
#
# Components:
#   api (default)  map/k8s/Dockerfile.field-capture; also emits the worker image export.
#   stt            map/k8s/Dockerfile.field-capture-stt.
#   auth           map/k8s/Dockerfile.better-auth.
#   sensor         map/k8s/Dockerfile.sensor-ingestion.
#   collectors     dashboard/k8s/Dockerfile.collectors.
#   operations     scripts/k8s/Dockerfile.operations.
#   failure-runtime scripts/k8s/Dockerfile.failure-runtime.
#   influx-runtime dashboard/influxdb/runtime/Dockerfile.python.
#   influx-restore dashboard/influxdb/runtime/Dockerfile.restore.
#   sensor-reconciliation
#                  dashboard/chirpstack/Dockerfile.reconciliation.

# Bash reads long-running scripts incrementally. Freeze this invocation before waiting on Jobs.
if [[ "${IHV_IMAGE_BUILD_SNAPSHOT:-}" != "${BASH_SOURCE[0]}" ]]; then
    build_snapshot="$(mktemp)"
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
# shellcheck source=../../splat/scripts/manifest_rendering.sh
source "${root}/splat/scripts/manifest_rendering.sh"
# shellcheck source=../../scripts/k8s_runtime_images.sh
source "${root}/scripts/k8s_runtime_images.sh"
# shellcheck disable=SC1091
source "${root}/scripts/k8s_image_build_common.sh"

: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"
: "${IMAGE_PUBLISH_PARALLEL_COPIES:=1}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd git
k8s_image_require_cmd python3
k8s_image_require_cmd tar

case "${FIELD_CAPTURE_COMPONENT}" in
api)
    dockerfile_name="Dockerfile.field-capture"
    dockerfile_relative_path="map/k8s/${dockerfile_name}"
    image_name="ihv-map-field-capture"
    export_name="MAP_FIELD_CAPTURE_IMAGE"
    ;;
stt)
    dockerfile_name="Dockerfile.field-capture-stt"
    dockerfile_relative_path="map/k8s/${dockerfile_name}"
    image_name="ihv-map-field-capture-stt"
    export_name="MAP_FIELD_CAPTURE_STT_IMAGE"
    ;;
auth)
    dockerfile_name="Dockerfile.better-auth"
    dockerfile_relative_path="map/k8s/${dockerfile_name}"
    image_name="ihv-map-better-auth"
    export_name="MAP_BETTER_AUTH_IMAGE"
    ;;
sensor)
    dockerfile_name="Dockerfile.sensor-ingestion"
    dockerfile_relative_path="map/k8s/${dockerfile_name}"
    image_name="ihv-map-sensor-ingestion"
    export_name="MAP_SENSOR_INGESTION_IMAGE"
    ;;
failure-runtime)
    dockerfile_name="Dockerfile.failure-runtime"
    dockerfile_relative_path="scripts/k8s/${dockerfile_name}"
    image_name="ihv-failure-runtime"
    export_name="FAILURE_RUNTIME_IMAGE"
    ;;
influx-runtime|influx-restore)
    dockerfile_name="Dockerfile.python"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "influx-restore" ]]; then
        dockerfile_name="Dockerfile.restore"
    fi
    dockerfile_relative_path="dashboard/influxdb/runtime/${dockerfile_name}"
    image_name="ihv-${FIELD_CAPTURE_COMPONENT}"
    export_name="INFLUX_RUNTIME_IMAGE"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "influx-restore" ]]; then
        export_name="INFLUX_RESTORE_IMAGE"
    fi
    sources_file="dashboard/influxdb/runtime/image-sources.txt"
    ;;
operations)
    dockerfile_name="Dockerfile.operations"
    dockerfile_relative_path="scripts/k8s/${dockerfile_name}"
    image_name="ihv-operations"
    export_name="IHV_OPERATIONS_IMAGE"
    sources_file="scripts/k8s/operations-sources.txt"
    ;;
collectors)
    dockerfile_name="Dockerfile.collectors"
    dockerfile_relative_path="dashboard/k8s/${dockerfile_name}"
    image_name="ihv-environmental-collectors"
    export_name="ENVIRONMENTAL_COLLECTORS_IMAGE"
    sources_file="dashboard/k8s/collector-sources.txt"
    ;;
sensor-reconciliation)
    dockerfile_name="Dockerfile.reconciliation"
    dockerfile_relative_path="dashboard/chirpstack/${dockerfile_name}"
    image_name="ihv-sensor-store-reconciliation"
    export_name="SENSOR_STORE_RECONCILIATION_IMAGE"
    ;;
*)
    echo "FIELD_CAPTURE_COMPONENT must be api, stt, auth, sensor, collectors, operations, failure-runtime, influx-runtime, influx-restore, or sensor-reconciliation, got: ${FIELD_CAPTURE_COMPONENT}" >&2
    exit 2
    ;;
esac

dockerfile_path="${root}/${dockerfile_relative_path}"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
[[ -f "${dockerfile_path}" ]] || { echo "Missing ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing ${template_path}" >&2; exit 2; }
[[ -f "${root}/splat/scripts/upload_buildctx_from_archive.sh" ]] || {
    echo "Missing ${root}/splat/scripts/upload_buildctx_from_archive.sh" >&2
    exit 2
}
[[ -x "${root}/scripts/wait_job.sh" ]] || {
    echo "Missing ${root}/scripts/wait_job.sh" >&2
    exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || { echo "Resolved empty registry tag." >&2; exit 2; }

destination_image="${REGISTRY_REPO}/${image_name}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${image_name}-${TAG}-$(date +%H%M%S)")"
job_name="${job_name:0:63}"
job_name="${job_name%-}"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${image_name}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT
mkdir -p "${tmpdir}/context/$(dirname "${dockerfile_relative_path}")" \
    "${tmpdir}/context/map"
cp "${dockerfile_path}" "${tmpdir}/context/${dockerfile_relative_path}"
if [[ "${FIELD_CAPTURE_COMPONENT}" == "auth" ]]; then
    cp -R "${root}/map/better_auth" "${tmpdir}/context/map/better_auth"
    rm -rf "${tmpdir}/context/map/better_auth/node_modules"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" ]]; then
    # shellcheck source=../../scripts/failure_logging_asset_paths.sh
    source "${root}/scripts/failure_logging_asset_paths.sh"
    while IFS= read -r source_relative_path; do
        mkdir -p "${tmpdir}/context/$(dirname "${source_relative_path}")"
        cp "${root}/${source_relative_path}" "${tmpdir}/context/${source_relative_path}"
    done < <(failure_logging_asset_paths)
    cp "${root}/scripts/chirpstack_archive_deadman.py" "${tmpdir}/context/scripts/"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "collectors" || "${FIELD_CAPTURE_COMPONENT}" == "operations" || "${FIELD_CAPTURE_COMPONENT}" == influx-* ]]; then
    while IFS= read -r source_relative_path; do
        mkdir -p "${tmpdir}/context/$(dirname "${source_relative_path}")"
        cp "${root}/${source_relative_path}" "${tmpdir}/context/${source_relative_path}"
    done < "${root}/${sources_file}"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "sensor" ]]; then
    mkdir -p "${tmpdir}/context/dashboard/influxdb" "${tmpdir}/context/scripts"
    cp "${root}/dashboard/http_transport.py" \
        "${tmpdir}/context/dashboard/http_transport.py"
    cp "${root}/dashboard/influxdb/query_transport.py" \
        "${tmpdir}/context/dashboard/influxdb/query_transport.py"
    cp "${root}/dashboard/influxdb/sensor_notebook.py" \
        "${tmpdir}/context/dashboard/influxdb/sensor_notebook.py"
    cp "${root}/dashboard/influxdb/sensor_notebook_sources.py" \
        "${tmpdir}/context/dashboard/influxdb/sensor_notebook_sources.py"
    cp "${root}/map/__init__.py" "${tmpdir}/context/map/__init__.py"
    cp "${root}/map/postgres_json.py" "${tmpdir}/context/map/postgres_json.py"
    cp "${root}/map/postgres_runtime.py" "${tmpdir}/context/map/postgres_runtime.py"
    cp -R "${root}/map/sensor_ingestion" "${tmpdir}/context/map/sensor_ingestion"
    cp "${root}/scripts/__init__.py" "${tmpdir}/context/scripts/__init__.py"
    cp "${root}/scripts/environment.py" "${tmpdir}/context/scripts/environment.py"
    cp "${root}/scripts/json_helpers.py" "${tmpdir}/context/scripts/json_helpers.py"
    cp "${root}/scripts/numeric_values.py" "${tmpdir}/context/scripts/numeric_values.py"
    cp "${root}/scripts/time_helpers.py" "${tmpdir}/context/scripts/time_helpers.py"
    cp "${root}/scripts/incluster_runtime.py" \
        "${tmpdir}/context/scripts/incluster_runtime.py"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "sensor-reconciliation" ]]; then
    for package in dashboard map scripts; do
        while IFS= read -r source_relative_path; do
            source_path="${root}/${source_relative_path}"
            [[ -f "${source_path}" ]] || continue
            relative_path="${source_relative_path}"
            mkdir -p "${tmpdir}/context/$(dirname "${relative_path}")"
            cp "${source_path}" "${tmpdir}/context/${relative_path}"
        done < <(
            git -C "${root}" ls-files -co --exclude-standard -- \
                ":(glob)${package}/**/*.py"
        )
    done
    mkdir -p "${tmpdir}/context/dashboard/chirpstack/reconciliation"
    cp "${root}/dashboard/chirpstack/reconciliation/sensor-store-parity.json" \
        "${tmpdir}/context/dashboard/chirpstack/reconciliation/sensor-store-parity.json"
    # The private workstation copy is 0600. Normalize only the disposable build-context copy:
    # Kaniko's tar snapshotter otherwise preserves the host UID/mode despite COPY --chown.
    chmod 0644 \
        "${tmpdir}/context/dashboard/chirpstack/reconciliation/sensor-store-parity.json"
else
    mkdir -p "${tmpdir}/context/scripts"
    cp "${root}/map/__init__.py" "${tmpdir}/context/map/__init__.py"
    cp "${root}/map/postgres_json.py" "${tmpdir}/context/map/postgres_json.py"
    cp "${root}/map/postgres_runtime.py" "${tmpdir}/context/map/postgres_runtime.py"
    cp "${root}/map/s3_client.py" "${tmpdir}/context/map/s3_client.py"
    cp -R "${root}/map/field_capture" "${tmpdir}/context/map/field_capture"
    cp "${root}/scripts/__init__.py" "${tmpdir}/context/scripts/__init__.py"
    cp "${root}/scripts/environment.py" "${tmpdir}/context/scripts/environment.py"
fi
find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +

archive_path="${tmpdir}/${image_name}-context.tgz"
COPYFILE_DISABLE=1 tar --exclude='._*' -czf "${archive_path}" -C "${tmpdir}/context" .

ARCHIVE_PATH="${archive_path}" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${root}/splat/scripts/upload_buildctx_from_archive.sh"

job_yaml="${tmpdir}/build-${image_name}.yaml"
KANIKO_CONTEXT="/workspace" \
IMAGE_TAR_PATH="/image-tar/${job_name}/image.tar" \
IMAGE_TAR_VOLUME_BLOCK=$'        - name: image-tar\n          emptyDir: {}' \
REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
GIT_CLONE_URL="" \
GIT_CLONE_REF="" \
GIT_AUTH_ENV_BLOCK="" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR}" \
KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY}" \
IMAGE_ARCHIVE_PUBLISHER_IMAGE="${IMAGE_ARCHIVE_PUBLISHER_IMAGE}" \
IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES}" \
GIT_SSH_ENV_BLOCK="" \
GIT_SSH_VOLUME_BLOCK="" \
GIT_SSH_VOLUME_MOUNT_BLOCK="" \
KANIKO_BUILD_ARGS_BLOCK="" \
render_kaniko_job_template \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/${dockerfile_relative_path}" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
# CUDA images can spend more than the shared 20-minute default serializing and publishing their
# archive even after dependency installation succeeds.
WAIT_TIMEOUT="${WAIT_TIMEOUT:-2h}" \
    "${root}/scripts/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

registry_repo="${REGISTRY_REPO#*/}"
probe_output="$(
    PYTHONPATH="${root}:${root}/mcp/src${PYTHONPATH:+:${PYTHONPATH}}" python3 -m scripts.dev.gitlab_registry_v2_probe \
        --registry-host "${REGISTRY_REPO%%/*}" \
        --registry-repo "${registry_repo}/${image_name}" \
        --tag "${TAG}" \
        --secret-namespace "${K8S_NAMESPACE}" \
        --secret-name "${REGISTRY_SECRET_NAME}" \
        --layer-limit 0
)"
image_digest="$(awk '$1 == "MANIFEST_GET" && $3 ~ /^sha256:[0-9a-f]+$/ && length($3) == 71 { print $3; exit }' <<<"${probe_output}")"
if [[ -z "${image_digest}" ]]; then
    echo "Registry probe did not return a manifest digest for ${destination_image}." >&2
    echo "${probe_output}" >&2
    exit 1
fi

immutable_image="${REGISTRY_REPO}/${image_name}@${image_digest}"
echo "Built and pushed immutable field-capture image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
if [[ "${FIELD_CAPTURE_COMPONENT}" == "api" ]]; then
    echo "export MAP_FIELD_CAPTURE_WORKER_IMAGE=${immutable_image}"
fi
echo "export MAP_FIELD_CAPTURE_BUILD_JOB=${job_name}"
