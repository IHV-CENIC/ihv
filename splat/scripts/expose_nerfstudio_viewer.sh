#!/usr/bin/env bash
set -euo pipefail

# Expose a running standalone Nerfstudio viewer through a local port-forward.
#
# Usage:
#   ./splat/scripts/expose_nerfstudio_viewer.sh <job-name>
#
# This is the post-submit helper for standalone viewer Jobs. It creates a ClusterIP Service that
# points at the existing viewer pod without changing the Job itself. Nerfstudio's viewer has no
# application-level authentication, so it is deliberately not published through an ingress.
#
# Required:
#   K8S_NAMESPACE (default: ihv-cenic)
#   JOB_NAME or first CLI arg
# Optional:
#   VIEWER_PORT (default: 7007)
#   LOCAL_VIEWER_PORT (default: 7007)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./scene_identity.sh
source "${here}/scene_identity.sh"
# shellcheck source=../../k8s/runtime/kubectl_runtime.sh
source "${here}/../../k8s/runtime/kubectl_runtime.sh"
# shellcheck source=../../k8s/jobs/manifest_rendering.sh
source "${here}/../../k8s/jobs/manifest_rendering.sh"
# shellcheck source=../../k8s/jobs/kubernetes_manifest_jobs.sh
source "${here}/../../k8s/jobs/kubernetes_manifest_jobs.sh"
ensure_kubectl_binary
# shellcheck source=./load_yaml_env.sh
source "${here}/load_yaml_env.sh"
load_yaml_env "${SPLAT_STANDALONE_CONFIG_PATH:-}"
load_yaml_env "${root}/configs/viewer_exposure.yaml"


# Resolve the target Job once from CLI or env so later validation and manifest rendering use the
# same viewer workload identifier.
JOB_NAME="${1:-${JOB_NAME:-}}"
if [[ -z "${JOB_NAME}" ]]; then
	echo "Usage: ${0##*/} <job-name>" >&2
	exit 2
fi

# Resolve the owner UID so Kubernetes removes the Service when the Job is deleted.
job_uid="$(kubectl -n "${K8S_NAMESPACE}" get job "${JOB_NAME}" -o jsonpath='{.metadata.uid}')"
if [[ -z "${job_uid}" ]]; then
	echo "No Job UID found for '${JOB_NAME}' in namespace '${K8S_NAMESPACE}'." >&2
	exit 2
fi

# An empty successful list does not establish that a running viewer exists.
running_pods="$(kubectl -n "${K8S_NAMESPACE}" get pod -l "job-name=${JOB_NAME}" --field-selector=status.phase=Running -o name)"
if [[ -z "${running_pods}" ]]; then
	echo "No pod found for job '${JOB_NAME}' in namespace '${K8S_NAMESPACE}'." >&2
	exit 2
fi

# Compact the job name before using it in the Service name so long run IDs remain valid.
job_token="$(compact_k8s_token "${JOB_NAME}" 32)"
resource_name="$(sanitize_k8s_name "nerfstudio-viewer-${job_token}")"
template_path="${root}/k8s/networking/nerfstudio-viewer.yaml"

# Render every runtime-specific value into the shared Service template before applying it.
apply_rendered_k8s_manifest \
	"${template_path}" \
	"${K8S_NAMESPACE}" \
	RESOURCE_NAME "${resource_name}" \
	K8S_NAMESPACE "${K8S_NAMESPACE}" \
	JOB_NAME "${JOB_NAME}" \
	JOB_UID "${job_uid}" \
	VIEWER_PORT "${VIEWER_PORT}"

echo "Viewer resource name: ${resource_name}" >&2
echo "Local access: kubectl -n ${K8S_NAMESPACE} port-forward service/${resource_name} ${LOCAL_VIEWER_PORT}:${VIEWER_PORT}" >&2
echo "Cleanup: kubectl -n ${K8S_NAMESPACE} delete service/${resource_name}" >&2
