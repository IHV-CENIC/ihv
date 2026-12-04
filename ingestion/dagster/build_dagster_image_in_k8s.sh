#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build and push the map Dagster runtime image from inside Kubernetes.
#
# This is the canonical image-build path for the live map Dagster webserver, daemon, and
# K8sRunLauncher run pods. It avoids relying on a local Docker daemon or laptop registry
# credentials: the local shell prepares a tiny Docker context, uploads that archive to the
# cluster-visible S3 bucket, then renders and runs the shared Kaniko + publisher build Job.
#
# What this script builds:
#   - Image: ${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}
#   - Dockerfile: ingestion/dagster/k8s/Dockerfile.dagster
#   - Context contents: the Dockerfile, canonical Dagster requirements, every checked-in
#     Python package, and immutable fixture consumed by the webserver, daemon, and run pods
#   - Runtime payload: OS/package dependencies, map ingestion, shared helpers, sorter/GIS
#     packages, and fixtures in one immutable image
#
# End-to-end flow:
#   1. Validate local prerequisites and checked-in template/helper paths.
#   2. Sanitize TAG for registry use and derive a Kubernetes-safe build Job name.
#   3. Create a temporary tarball containing the minimal Docker build context.
#   4. Upload that tarball to s3://${S3_CONTEXT_BUCKET}/${S3_CONTEXT_KEY_PREFIX}/...
#      with splat/scripts/upload_buildctx_from_archive.sh. The upload helper defaults to
#      BUILD_CONTEXT_UPLOAD_MODE=auto, which first tries local aws CLI credentials loaded from
#      the Kubernetes S3 Secret, then falls back to the historical upload-buildctx Job.
#   5. Render splat/k8s/jobs/build-train-image.job.yaml as a Kaniko build plus archive-publisher
#      Job. Kaniko writes an image tarball to an emptyDir, and the shared publisher pushes it to
#      GitLab using the registry dockerconfig Secret.
#   6. Apply the build Job, wait for completion, resolve the registry digest, and print shell
#      exports for the immutable image, mutable audit tag, and build Job name.
#
# Required cluster state:
#   - kubectl points at a context with access to K8S_NAMESPACE.
#   - REGISTRY_SECRET_NAME exists in K8S_NAMESPACE and can push to REGISTRY_REPO.
#   - S3_SECRET_NAME exists in K8S_NAMESPACE and can write to S3_CONTEXT_BUCKET.
#   - The namespace can run the shared Kaniko/skopeo build Job template.
#
# Required local commands:
#   - kubectl
#   - python3
#   - aws is optional when BUILD_CONTEXT_UPLOAD_MODE=auto, but required for
#     BUILD_CONTEXT_UPLOAD_MODE=local.
#
# Usage:
#   TAG=20260622-sorted-set-pods-ps bash ingestion/dagster/build_dagster_image_in_k8s.sh
#
# Useful verification after a successful run:
#   eval "$(TAG=20260622-sorted-set-pods-ps bash ingestion/dagster/build_dagster_image_in_k8s.sh)"
#   kubectl -n ihv-cenic get job "$MAP_DAGSTER_BUILD_JOB"
#   ./.venv/bin/python -m k8s.dev.gitlab_registry_v2_probe \
#     --registry-repo ihv-cenic1/ihv/ihv-map-dagster \
#     --tag "${MAP_DAGSTER_IMAGE##*:}" \
#     --layer-limit 0
#
# Set BUILD_CONTEXT_OUTPUT to a new path to export the context without upload or publication.
#
# Optional environment:
#   K8S_NAMESPACE            Namespace for build/upload Jobs (default: ihv-cenic).
#   REGISTRY_REPO            Registry repo prefix
#                             (default: gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv).
#   IMAGE_NAME               Image name under REGISTRY_REPO (default: ihv-map-dagster).
#   TAG                      Published image tag (default: yyyymmdd-hhmmss).
#   REGISTRY_SECRET_NAME     Docker config Secret for Kaniko + publisher auth
#                             (default: gitlab-registry-push).
#   S3_SECRET_NAME           Secret used by the build-context upload path
#                             (default: s3-credentials).
#   S3_CONTEXT_BUCKET        Bucket for temporary build-context tarballs
#                             (default: ihv-cenic).
#   S3_CONTEXT_KEY_PREFIX    S3 key prefix for uploaded build-context tarballs
#                             (default: buildctx).
#   BUILD_CONTEXT_UPLOAD_MODE Passed through to the upload helper: auto, local, or k8s
#                             (default from helper: auto).
#   LOCAL_S3_ENDPOINT_URL    Public endpoint used by the upload helper when a Secret points at
#                             an in-cluster RGW service.
#   KANIKO_REGISTRY_MIRROR   Registry mirror passed to Kaniko (default: mirror.gcr.io).
#   KANIKO_IMAGE_DOWNLOAD_RETRY
#                             Kaniko base-image download retry count (default: 3).
#   IMAGE_ARCHIVE_PUBLISHER_IMAGE
#                             Immutable repo-owned image used by the push step.
# Outputs:
#   - Writes build progress to stderr through kubectl/helper output.
#   - Prints `export MAP_DAGSTER_IMAGE=...` and `export MAP_DAGSTER_BUILD_JOB=...` to stdout.
#     Use `eval "$(...)"` only when you intentionally want those variables in the caller.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=ihv-map-dagster}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
: "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"

dockerfile_path="${root}/ingestion/dagster/k8s/Dockerfile.dagster"
dagster_requirements_path="${root}/requirements-dagster.txt"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
manifest_rendering_sh="${root}/splat/scripts/manifest_rendering.sh"
image_build_common_sh="${root}/k8s/images/k8s_image_build_common.sh"

if [[ ! -f "${manifest_rendering_sh}" ]]; then
    echo "Missing manifest-rendering helper: ${manifest_rendering_sh}" >&2
    exit 2
fi
if [[ ! -f "${image_build_common_sh}" ]]; then
    echo "Missing image-build helper: ${image_build_common_sh}" >&2
    exit 2
fi

# shellcheck source=../../splat/scripts/manifest_rendering.sh
source "${manifest_rendering_sh}"
# shellcheck source=../../k8s/images/k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=../../k8s/images/k8s_image_build_common.sh
source "${image_build_common_sh}"

: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -f "${dagster_requirements_path}" ]] || {
    echo "Missing Dagster requirements: ${dagster_requirements_path}" >&2
    exit 2
}
[[ -f "${template_path}" ]] || { echo "Missing job template: ${template_path}" >&2; exit 2; }
[[ -f "${root}/splat/scripts/upload_buildctx_from_archive.sh" ]] || {
    echo "Missing upload helper: ${root}/splat/scripts/upload_buildctx_from_archive.sh" >&2
    exit 2
}
[[ -x "${root}/k8s/jobs/wait_job.sh" ]] || {
    echo "Missing wait helper: ${root}/k8s/jobs/wait_job.sh" >&2
    exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
if [[ -z "${TAG}" ]]; then
    echo "Resolved empty tag after sanitization." >&2
    exit 2
fi

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
job_name="$(k8s_image_build_job_name "${job_name}")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
    k8s_image_require_build_context_input
    archive_path="${BUILD_CONTEXT_INPUT}"
else
    archive_path="${tmpdir}/map-dagster-context.tgz"
    mkdir -p \
        "${tmpdir}/context/GIS" \
        "${tmpdir}/context/map/k8s" \
        "${tmpdir}/context/map/fixtures" \
        "${tmpdir}/context/map" \
        "${tmpdir}/context/common" \
        "${tmpdir}/context/dev" \
        "${tmpdir}/context/k8s" \
        "${tmpdir}/context/ingestion/dagster/k8s" \
        "${tmpdir}/context/storage/scripts"
    cp "${dockerfile_path}" "${tmpdir}/context/ingestion/dagster/k8s/Dockerfile.dagster"
    cp "${dagster_requirements_path}" "${tmpdir}/context/requirements-dagster.txt"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postgres_json.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_client.py"
    cp -R "${root}/ingestion/." "${tmpdir}/context/ingestion/"
    cp -R "${root}/map/fixtures/datasets" "${tmpdir}/context/map/fixtures/datasets"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/subprocess_helpers.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/__init__.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/environment.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/file_hashes.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/geographic_distance.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "dev/install/install_aws_cli.sh"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "dev/install/install_exiftool.sh"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/json_helpers.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/nodes/cluster_node_exclusions.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/config/cluster-node-exclusions.json"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/runtime/k8s_service_account.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/runtime/incluster_runtime.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/influxdb/probe_depths.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "sensors/data/probe_depths.json"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/jobs/kubectl_batch_api.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/jobs/kubectl_job_commands.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/diagnostics/nextcloud_temp_files.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/numeric_values.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_cli.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_object_metadata.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_copy_receipt.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_uri.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/verified_s3_promotion.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/summary_values.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/text_values.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/time_helpers.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/__init__.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/scripts/__init__.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/scripts/s3_operation_lock.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/scripts/s3_operation_lock_stores.py"
    cp -R "${root}/GIS/scripts" "${tmpdir}/context/GIS/scripts"
    cp -R "${root}/GIS/kmz" "${tmpdir}/context/GIS/kmz"
    find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "${tmpdir}/context" -type f -name '*.pyc' -delete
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

job_yaml="${tmpdir}/build-map-dagster.yaml"
S3_CONTEXT_KEY="${s3_context_key}" \
k8s_image_render_archive_job \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/ingestion/dagster/k8s/Dockerfile.dagster" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
WAIT_TIMEOUT=60m "${root}/k8s/jobs/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}")"

immutable_image="${REGISTRY_REPO}/${IMAGE_NAME}@${image_digest}"
K8S_NAMESPACE="${K8S_NAMESPACE}" bash "${here}/verify_dagster_image_in_k8s.sh" "${immutable_image}"
echo "Built and pushed immutable Dagster image: ${immutable_image}" >&2
echo "export MAP_DAGSTER_IMAGE=${immutable_image}"
echo "export MAP_DAGSTER_IMAGE_TAG=${destination_image}"
echo "export MAP_DAGSTER_BUILD_JOB=${job_name}"
