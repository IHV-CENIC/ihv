#!/usr/bin/env bash
set -euo pipefail

# Build and push the map Dagster runtime image from inside Kubernetes.
#
# This is the canonical image-build path for the live map Dagster webserver, daemon, and
# K8sRunLauncher run pods. It avoids relying on a local Docker daemon or laptop registry
# credentials: the local shell prepares a tiny Docker context, uploads that archive to the
# cluster-visible S3 bucket, then renders and runs the shared Kaniko + publisher build Job.
#
# What this script builds:
#   - Image: ${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}
#   - Dockerfile: map/k8s/Dockerfile.dagster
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
#   TAG=20260622-sorted-set-pods-ps bash map/scripts/build_dagster_image_in_k8s.sh
#
# Useful verification after a successful run:
#   eval "$(TAG=20260622-sorted-set-pods-ps bash map/scripts/build_dagster_image_in_k8s.sh)"
#   kubectl -n ihv-cenic get job "$MAP_DAGSTER_BUILD_JOB"
#   PYTHONPATH=mcp/src ./.venv/bin/python -m scripts.dev.gitlab_registry_v2_probe \
#     --registry-repo ihv-cenic1/ihv/ihv-map-dagster \
#     --tag "${MAP_DAGSTER_IMAGE##*:}" \
#     --layer-limit 0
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

dockerfile_path="${root}/map/k8s/Dockerfile.dagster"
dagster_requirements_path="${root}/requirements-dagster.txt"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
manifest_rendering_sh="${root}/splat/scripts/manifest_rendering.sh"
image_build_common_sh="${root}/scripts/k8s_image_build_common.sh"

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
# shellcheck source=../../scripts/k8s_runtime_images.sh
source "${root}/scripts/k8s_runtime_images.sh"
# shellcheck source=../../scripts/k8s_image_build_common.sh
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
[[ -x "${root}/scripts/wait_job.sh" ]] || {
    echo "Missing wait helper: ${root}/scripts/wait_job.sh" >&2
    exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
if [[ -z "${TAG}" ]]; then
    echo "Resolved empty tag after sanitization." >&2
    exit 2
fi

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

mkdir -p \
    "${tmpdir}/context/GIS" \
    "${tmpdir}/context/map/k8s" \
    "${tmpdir}/context/map/fixtures" \
    "${tmpdir}/context/map" \
    "${tmpdir}/context/mcp/src" \
    "${tmpdir}/context/scripts" \
    "${tmpdir}/context/storage/scripts"
cp "${dockerfile_path}" "${tmpdir}/context/map/k8s/Dockerfile.dagster"
cp "${dagster_requirements_path}" "${tmpdir}/context/requirements-dagster.txt"
cp "${root}/map/postgres_json.py" "${tmpdir}/context/map/postgres_json.py"
cp "${root}/map/s3_client.py" "${tmpdir}/context/map/s3_client.py"
cp -R "${root}/map/ingestion" "${tmpdir}/context/map/ingestion"
cp -R "${root}/map/fixtures/datasets" "${tmpdir}/context/map/fixtures/datasets"
cp -R "${root}/mcp/src/ihv" "${tmpdir}/context/mcp/src/ihv"
cp "${root}/scripts/__init__.py" "${tmpdir}/context/scripts/__init__.py"
cp "${root}/scripts/environment.py" "${tmpdir}/context/scripts/environment.py"
cp "${root}/scripts/file_hashes.py" "${tmpdir}/context/scripts/file_hashes.py"
cp "${root}/scripts/geographic_distance.py" \
    "${tmpdir}/context/scripts/geographic_distance.py"
cp "${root}/scripts/install_aws_cli.sh" "${tmpdir}/context/scripts/install_aws_cli.sh"
cp "${root}/scripts/install_exiftool.sh" "${tmpdir}/context/scripts/install_exiftool.sh"
cp "${root}/scripts/json_helpers.py" "${tmpdir}/context/scripts/json_helpers.py"
cp "${root}/scripts/k8s_service_account.py" "${tmpdir}/context/scripts/k8s_service_account.py"
cp "${root}/scripts/incluster_runtime.py" "${tmpdir}/context/scripts/incluster_runtime.py"
cp "${root}/scripts/nextcloud_temp_files.py" \
    "${tmpdir}/context/scripts/nextcloud_temp_files.py"
cp "${root}/scripts/numeric_values.py" "${tmpdir}/context/scripts/numeric_values.py"
cp "${root}/scripts/s3_cli.py" "${tmpdir}/context/scripts/s3_cli.py"
cp "${root}/scripts/s3_object_metadata.py" "${tmpdir}/context/scripts/s3_object_metadata.py"
cp "${root}/scripts/s3_uri.py" "${tmpdir}/context/scripts/s3_uri.py"
cp "${root}/scripts/summary_values.py" "${tmpdir}/context/scripts/summary_values.py"
cp "${root}/scripts/text_values.py" "${tmpdir}/context/scripts/text_values.py"
cp "${root}/scripts/time_helpers.py" "${tmpdir}/context/scripts/time_helpers.py"
cp "${root}/map/k8s/sitecustomize.py" "${tmpdir}/context/map/k8s/sitecustomize.py"
cp -R "${root}/scripts/ihv_sorter" "${tmpdir}/context/scripts/ihv_sorter"
cp "${root}/storage/__init__.py" "${tmpdir}/context/storage/__init__.py"
cp "${root}/storage/scripts/__init__.py" \
    "${tmpdir}/context/storage/scripts/__init__.py"
cp "${root}/storage/scripts/s3_operation_lock.py" \
    "${tmpdir}/context/storage/scripts/s3_operation_lock.py"
cp "${root}/storage/scripts/s3_operation_lock_stores.py" \
    "${tmpdir}/context/storage/scripts/s3_operation_lock_stores.py"
cp -R "${root}/GIS/scripts" "${tmpdir}/context/GIS/scripts"
cp -R "${root}/GIS/kmz" "${tmpdir}/context/GIS/kmz"
find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
find "${tmpdir}/context" -type f -name '*.pyc' -delete
tar -czf "${tmpdir}/map-dagster-context.tgz" -C "${tmpdir}/context" .

ARCHIVE_PATH="${tmpdir}/map-dagster-context.tgz" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${root}/splat/scripts/upload_buildctx_from_archive.sh"

job_yaml="${tmpdir}/build-map-dagster.yaml"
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
GIT_SSH_ENV_BLOCK="" \
GIT_SSH_VOLUME_BLOCK="" \
GIT_SSH_VOLUME_MOUNT_BLOCK="" \
KANIKO_BUILD_ARGS_BLOCK="" \
render_kaniko_job_template \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/map/k8s/Dockerfile.dagster" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
WAIT_TIMEOUT=60m "${root}/scripts/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

registry_repo="${REGISTRY_REPO#*/}"
probe_output="$(
    PYTHONPATH="${root}:${root}/mcp/src${PYTHONPATH:+:${PYTHONPATH}}" python3 -m scripts.dev.gitlab_registry_v2_probe \
        --registry-host "${REGISTRY_REPO%%/*}" \
        --registry-repo "${registry_repo}/${IMAGE_NAME}" \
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

immutable_image="${REGISTRY_REPO}/${IMAGE_NAME}@${image_digest}"
echo "Built and pushed immutable Dagster image: ${immutable_image}" >&2
echo "export MAP_DAGSTER_IMAGE=${immutable_image}"
echo "export MAP_DAGSTER_IMAGE_TAG=${destination_image}"
echo "export MAP_DAGSTER_BUILD_JOB=${job_name}"
