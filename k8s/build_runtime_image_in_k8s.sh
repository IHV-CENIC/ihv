#!/usr/bin/env bash
set -euo pipefail

# Build and push one runtime image inside Kubernetes. The build context is staged
# in S3 and Kaniko runs on a native Linux node, so this workflow never depends on a local Docker
# daemon, laptop CPU architecture, or local registry credentials.
#
# Usage:
#   eval "$(FIELD_CAPTURE_COMPONENT=api TAG=20260718-field-capture bash k8s/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=stt TAG=20260718-field-capture bash k8s/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=auth TAG=20260718-field-capture bash k8s/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=sensor TAG=20260820-sensor bash k8s/build_runtime_image_in_k8s.sh)"
#   eval "$(FIELD_CAPTURE_COMPONENT=sensor-reconciliation TAG=20260821-reconciliation bash k8s/build_runtime_image_in_k8s.sh)"
#
# Set BUILD_CONTEXT_OUTPUT to a new archive path to prepare the context without upload
# or publication. The destination must not exist.
#
# Components:
#   api (default)  map/k8s/Dockerfile.field-capture; also emits the worker image export.
#   stt            map/k8s/Dockerfile.field-capture-stt.
#   auth           map/k8s/Dockerfile.better-auth.
#   sensor         ingestion/sensors/k8s/Dockerfile.sensor-ingestion.
#   sensor-notebook notebooks/Dockerfile.sensor-jupyterhub.
#   collectors     sensors/k8s/Dockerfile.collectors.
#   operations     k8s/images/Dockerfile.operations.
#   alert-audit-backup storage/recovery/Dockerfile.alert-audit-backup.
#   failure-runtime k8s/images/Dockerfile.failure-runtime.
#   influx-runtime sensors/influxdb/runtime/Dockerfile.python.
#   influx-restore sensors/influxdb/runtime/Dockerfile.restore.
#   postgres-tls   map/k8s/Dockerfile.postgres-tls.
#   cvat-postgres  yolo/k8s/Dockerfile.postgres-replica.
#   sensor-reconciliation
#                  sensors/chirpstack/Dockerfile.reconciliation.

# Bash reads long-running scripts incrementally. Freeze this invocation before waiting on Jobs.
if [[ "${IHV_IMAGE_BUILD_SNAPSHOT:-}" != "${BASH_SOURCE[0]}" ]]; then
    build_snapshot="$(mktemp)"
    trap 'rm -f "${build_snapshot}"' EXIT
    cp "${BASH_SOURCE[0]}" "${build_snapshot}"
    IHV_IMAGE_BUILD_SNAPSHOT="${build_snapshot}" \
    IHV_IMAGE_BUILD_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" \
        bash "${build_snapshot}" "$@"
    exit 0
fi

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${IHV_IMAGE_BUILD_ROOT:-$(cd "${here}/.." && pwd)}"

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
source "${root}/k8s/k8s_runtime_images.sh"
# shellcheck disable=SC1091
source "${root}/k8s/k8s_image_build_common.sh"

: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"
: "${IMAGE_PUBLISH_PARALLEL_COPIES:=1}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd git
k8s_image_require_cmd python3
k8s_image_require_cmd tar

case "${FIELD_CAPTURE_COMPONENT}" in
cvat-postgres)
    dockerfile_name="Dockerfile.postgres-replica"
    dockerfile_relative_path="yolo/k8s/${dockerfile_name}"
    image_name="ihv-cvat-postgres"
    export_name="CVAT_POSTGRES_REPLICA_IMAGE"
    sources_file="yolo/k8s/postgres-replica-sources.list"
    ;;
postgres-tls)
    dockerfile_name="Dockerfile.postgres-tls"
    dockerfile_relative_path="map/k8s/${dockerfile_name}"
    image_name="ihv-map-postgres-tls"
    export_name="MAP_POSTGRES_TLS_IMAGE"
    sources_file="map/k8s/postgres-tls-sources.list"
    ;;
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
    dockerfile_relative_path="ingestion/sensors/k8s/${dockerfile_name}"
    image_name="ihv-map-sensor-ingestion"
    export_name="MAP_SENSOR_INGESTION_IMAGE"
    ;;
sensor-notebook)
    dockerfile_name="Dockerfile.sensor-jupyterhub"
    dockerfile_relative_path="notebooks/${dockerfile_name}"
    image_name="ihv-sensor-jupyterhub"
    export_name="SENSOR_NOTEBOOK_IMAGE"
    sources_file="notebooks/sensor-image-sources.list"
    ;;
failure-runtime)
    dockerfile_name="Dockerfile.failure-runtime"
    dockerfile_relative_path="k8s/images/${dockerfile_name}"
    image_name="ihv-failure-runtime"
    export_name="FAILURE_RUNTIME_IMAGE"
    ;;
s3-mirror)
    dockerfile_name="Dockerfile.s3-mirror"
    dockerfile_relative_path="storage/k8s/${dockerfile_name}"
    image_name="ihv-s3-mirror"
    export_name="S3_MIRROR_IMAGE"
    sources_file="storage/k8s/s3-mirror-sources.list"
    ;;
influx-runtime|influx-restore)
    dockerfile_name="Dockerfile.python"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "influx-restore" ]]; then
        dockerfile_name="Dockerfile.restore"
    fi
    dockerfile_relative_path="sensors/influxdb/runtime/${dockerfile_name}"
    image_name="ihv-${FIELD_CAPTURE_COMPONENT}"
    export_name="INFLUX_RUNTIME_IMAGE"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "influx-restore" ]]; then
        export_name="INFLUX_RESTORE_IMAGE"
    fi
    sources_file="sensors/influxdb/runtime/image-sources.list"
    ;;
operations)
    dockerfile_name="Dockerfile.operations"
    dockerfile_relative_path="k8s/images/${dockerfile_name}"
    image_name="ihv-operations"
    export_name="IHV_OPERATIONS_IMAGE"
    sources_file="k8s/images/operations-sources.list"
    ;;
collectors)
    dockerfile_name="Dockerfile.collectors"
    dockerfile_relative_path="sensors/k8s/${dockerfile_name}"
    image_name="ihv-environmental-collectors"
    export_name="ENVIRONMENTAL_COLLECTORS_IMAGE"
    sources_file="sensors/k8s/collector-sources.list"
    ;;
alert-audit-backup)
    dockerfile_name="Dockerfile.alert-audit-backup"
    dockerfile_relative_path="storage/recovery/${dockerfile_name}"
    image_name="ihv-alert-audit-backup"
    export_name="ALERT_AUDIT_BACKUP_IMAGE"
    sources_file="storage/recovery/alert-audit-backup-sources.list"
    ;;
sensor-reconciliation)
    dockerfile_name="Dockerfile.reconciliation"
    dockerfile_relative_path="sensors/chirpstack/${dockerfile_name}"
    image_name="ihv-sensor-store-reconciliation"
    export_name="SENSOR_STORE_RECONCILIATION_IMAGE"
    ;;
*)
    echo "FIELD_CAPTURE_COMPONENT must be api, stt, auth, sensor, sensor-notebook, collectors, operations, failure-runtime, s3-mirror, influx-runtime, influx-restore, postgres-tls, cvat-postgres, alert-audit-backup, or sensor-reconciliation, got: ${FIELD_CAPTURE_COMPONENT}" >&2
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
[[ -x "${root}/k8s/wait_job.sh" ]] || {
    echo "Missing ${root}/k8s/wait_job.sh" >&2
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

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT
mkdir -p "${tmpdir}/context/$(dirname "${dockerfile_relative_path}")" \
    "${tmpdir}/context/map"
cp "${dockerfile_path}" "${tmpdir}/context/${dockerfile_relative_path}"
if [[ "${FIELD_CAPTURE_COMPONENT}" == "auth" ]]; then
    cp -R "${root}/map/better_auth" "${tmpdir}/context/map/better_auth"
    rm -rf "${tmpdir}/context/map/better_auth/node_modules"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" || -n "${sources_file:-}" ]]; then
    source_list="${tmpdir}/sources.txt"
    if [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" ]]; then
        # shellcheck source=failure_logging_asset_paths.sh
        source "${root}/k8s/failure_logging_asset_paths.sh"
        failure_logging_asset_paths >"${source_list}"
        echo "sensors/chirpstack/chirpstack_archive_deadman.py" >>"${source_list}"
    else
        cp "${root}/${sources_file}" "${source_list}"
    fi
    while IFS= read -r source_relative_path; do
        mkdir -p "${tmpdir}/context/$(dirname "${source_relative_path}")"
        cp "${root}/${source_relative_path}" "${tmpdir}/context/${source_relative_path}"
    done <"${source_list}"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "sensor" ]]; then
    mkdir -p "${tmpdir}/context/sensors/influxdb" "${tmpdir}/context/common" "${tmpdir}/context/k8s" "${tmpdir}/context/ingestion"
    cp "${root}/sensors/http_transport.py" \
        "${tmpdir}/context/sensors/http_transport.py"
    cp "${root}/sensors/influxdb/query_transport.py" \
        "${tmpdir}/context/sensors/influxdb/query_transport.py"
    cp "${root}/sensors/influxdb/sensor_notebook.py" \
        "${tmpdir}/context/sensors/influxdb/sensor_notebook.py"
    cp "${root}/sensors/influxdb/sensor_notebook_sources.py" \
        "${tmpdir}/context/sensors/influxdb/sensor_notebook_sources.py"
    cp "${root}/map/__init__.py" "${tmpdir}/context/map/__init__.py"
    cp "${root}/map/postgres_json.py" "${tmpdir}/context/map/postgres_json.py"
    cp "${root}/map/postgres_runtime.py" "${tmpdir}/context/map/postgres_runtime.py"
    cp -R "${root}/ingestion/sensors/." "${tmpdir}/context/ingestion/sensors/"
    cp "${root}/common/__init__.py" "${tmpdir}/context/common/__init__.py"
    cp "${root}/common/environment.py" "${tmpdir}/context/common/environment.py"
    cp "${root}/common/json_helpers.py" "${tmpdir}/context/common/json_helpers.py"
    cp "${root}/common/numeric_values.py" "${tmpdir}/context/common/numeric_values.py"
    cp "${root}/common/time_helpers.py" "${tmpdir}/context/common/time_helpers.py"
    cp "${root}/k8s/incluster_runtime.py" \
        "${tmpdir}/context/k8s/incluster_runtime.py"
elif [[ "${FIELD_CAPTURE_COMPONENT}" == "sensor-reconciliation" ]]; then
    mkdir -p "${tmpdir}/context/ingestion"
    cp "${root}/ingestion/boundary_aliases.json" "${tmpdir}/context/ingestion/boundary_aliases.json"
    for package in sensors map common k8s ingestion; do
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
    mkdir -p "${tmpdir}/context/sensors/chirpstack/reconciliation"
    cp "${root}/sensors/chirpstack/reconciliation/sensor-store-parity.json" \
        "${tmpdir}/context/sensors/chirpstack/reconciliation/sensor-store-parity.json"
    # Normalize the disposable build-context copy to a stable mode:
    # Kaniko's tar snapshotter otherwise preserves the host UID/mode despite COPY --chown.
    chmod 0644 \
        "${tmpdir}/context/sensors/chirpstack/reconciliation/sensor-store-parity.json"
else
    mkdir -p "${tmpdir}/context/common" "${tmpdir}/context/k8s" "${tmpdir}/context/ingestion"
    cp "${root}/map/__init__.py" "${tmpdir}/context/map/__init__.py"
    cp "${root}/map/postgres_json.py" "${tmpdir}/context/map/postgres_json.py"
    cp "${root}/map/postgres_runtime.py" "${tmpdir}/context/map/postgres_runtime.py"
    cp "${root}/map/s3_client.py" "${tmpdir}/context/map/s3_client.py"
    cp -R "${root}/map/field_capture" "${tmpdir}/context/map/field_capture"
    cp "${root}/common/__init__.py" "${tmpdir}/context/common/__init__.py"
    cp "${root}/common/environment.py" "${tmpdir}/context/common/environment.py"
fi
find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +

archive_path="${tmpdir}/${image_name}-context.tgz"
COPYFILE_DISABLE=1 tar --exclude='._*' -czf "${archive_path}" -C "${tmpdir}/context" .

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
    "${root}/k8s/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}")"

immutable_image="${REGISTRY_REPO}/${image_name}@${image_digest}"
echo "Built and pushed immutable runtime image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
if [[ "${FIELD_CAPTURE_COMPONENT}" == "api" ]]; then
    echo "export MAP_FIELD_CAPTURE_WORKER_IMAGE=${immutable_image}"
fi
echo "export MAP_FIELD_CAPTURE_BUILD_JOB=${job_name}"
