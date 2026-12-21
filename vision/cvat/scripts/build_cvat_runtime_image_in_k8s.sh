#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build and push one CVAT runtime image from a minimal, checkout-owned context.
#
# Usage:
#   CVAT_COMPONENT=server TAG=20260813-runtime bash vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=sam3 TAG=20260813-runtime bash vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=yolo26 TAG=20260813-runtime bash vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=gateway TAG=20260813-runtime bash vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=semantic-frontend TAG=20260926 bash vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=semantic-launcher TAG=20260926 bash vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh
#
# Build inputs: the context holds the Dockerfile plus each file and folder that the component's
# source list names. The sources column of k8s/images/native-image-catalog.tsv gives that list.
# The semantic-frontend context also gets the pinned upstream CVAT source, which
# vision/cvat/ui/prepare_source.py downloads.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../../.." && pwd)"

# shellcheck source=../../../k8s/jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"
# shellcheck source=../../../k8s/images/k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=../../../k8s/images/k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

: "${CVAT_COMPONENT:=server}"

component_spec="$(k8s_image_component_spec "${root}/k8s/images/native-image-catalog.tsv" cvat "${CVAT_COMPONENT}")" || {
    echo "Unknown CVAT_COMPONENT: ${CVAT_COMPONENT}" >&2
    exit 2
}
IFS=$'\t' read -r dockerfile_relative_path image_name export_name component_sources_file kaniko_memory \
    <<<"${component_spec}"

dockerfile_path="${root}/${dockerfile_relative_path}"
[[ -f "${dockerfile_path}" ]] || { echo "Missing ${dockerfile_path}" >&2; exit 2; }

# Stage the Dockerfile and the component's sources in $2/context, then pack them into $1.
write_cvat_context() {
    local archive="$1" context="$2/context"
    [[ -f "${root}/${component_sources_file}" ]] || {
        echo "Missing source list for ${CVAT_COMPONENT}: ${component_sources_file} (native-image-catalog.tsv)" >&2
        exit 2
    }
    mkdir -p "${context}/${dockerfile_relative_path%/*}"
    cp "${dockerfile_path}" "${context}/${dockerfile_relative_path}"

    if [[ "${CVAT_COMPONENT}" == "semantic-frontend" ]]; then
        python3 "${root}/vision/cvat/ui/prepare_source.py" "${context}/cvat-source"
    fi
    k8s_image_stage_source_list "${root}" "${context}" "${root}/${component_sources_file}"
    k8s_image_pack_context "${context}" "${archive}"
}

k8s_image_build_prepare "${image_name}" write_cvat_context

# Wait as long as the Job's own deadline. A large image can still be publishing after an
# hour, and the wait returns early when the Job fails.
WAIT_TIMEOUT="${WAIT_TIMEOUT:-${IMAGE_BUILD_DEADLINE_SECONDS:-14400}s}" \
    k8s_image_build_publish "${root}" "${dockerfile_relative_path}" "${kaniko_memory}"

echo "Built and pushed immutable CVAT image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
echo "export ${export_name}_TAG=${destination_image}"
echo "export CVAT_BUILD_JOB=${job_name}"
