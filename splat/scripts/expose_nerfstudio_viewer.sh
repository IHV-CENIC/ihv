#!/usr/bin/env bash
set -euo pipefail

# Expose a running standalone Nerfstudio viewer on a dedicated ingress hostname.
#
# Usage:
#   ./splat/scripts/expose_nerfstudio_viewer.sh <job-name>
#
# This is the post-submit helper for standalone viewer Jobs. It creates the service/HTTPRoute/
# ingress objects that point at the existing viewer pod without changing the Job itself.
#
# Required:
#   K8S_NAMESPACE (default: ihv-cenic)
#   JOB_NAME or first CLI arg
# Optional:
#   VIEWER_PORT (default: 7007)
#   VIEWER_GATEWAY_NAME (default: ingress)
#   VIEWER_GATEWAY_NAMESPACE (default: haproxy)
#   VIEWER_HOST_PREFIX (default: nerfstudio-viewer)
#   VIEWER_HOST_SUFFIX (default: nrp-nautilus.io)
#   VIEWER_HOST (override the generated hostname entirely)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./common.sh
source "${here}/common.sh"
ensure_kubectl_binary

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${VIEWER_PORT:=7007}"
: "${VIEWER_GATEWAY_NAME:=ingress}"
: "${VIEWER_GATEWAY_NAMESPACE:=haproxy}"
: "${VIEWER_HOST_PREFIX:=nerfstudio-viewer}"
: "${VIEWER_HOST_SUFFIX:=nrp-nautilus.io}"

# Resolve the target Job once from CLI or env so later validation and manifest rendering use the
# same viewer workload identifier.
JOB_NAME="${1:-${JOB_NAME:-}}"
if [[ -z "${JOB_NAME}" ]]; then
	echo "Usage: ${0##*/} <job-name>" >&2
	exit 2
fi

# This helper only exposes already-running viewer Jobs; if no pod exists yet, fail fast instead
# of creating dangling ingress resources that point nowhere.
if ! kubectl -n "${K8S_NAMESPACE}" get pod -l "job-name=${JOB_NAME}" >/dev/null 2>&1; then
	echo "No pod found for job '${JOB_NAME}' in namespace '${K8S_NAMESPACE}'." >&2
	exit 2
fi

# Compact the job name before using it in hostnames and Kubernetes resource names so long run IDs
# still generate valid ingress/service objects.
job_token="$(compact_k8s_token "${JOB_NAME}" 32)"
resource_name="$(sanitize_k8s_name "${VIEWER_HOST_PREFIX}-${job_token}")"
VIEWER_HOST="${VIEWER_HOST:-${resource_name}.${VIEWER_HOST_SUFFIX}}"
template_path="${root}/k8s/networking/nerfstudio-viewer.yaml"

# Stage the rendered manifest in a temp dir so the checked-in template stays untouched while the
# caller still has something concrete to inspect if `kubectl apply` fails mid-run.
tmpdir="$(mktemp -d)"
manifest_path="${tmpdir}/nerfstudio-viewer.yaml"
cleanup() {
	rm -rf "${tmpdir}"
}
trap cleanup EXIT

# Render every runtime-specific value into the shared networking template before apply so the
# service, route, and ingress objects stay derived from one checked-in manifest shape.
render_placeholder_template \
	"${template_path}" \
	RESOURCE_NAME "${resource_name}" \
	K8S_NAMESPACE "${K8S_NAMESPACE}" \
	JOB_NAME "${JOB_NAME}" \
	VIEWER_PORT "${VIEWER_PORT}" \
	VIEWER_HOST "${VIEWER_HOST}" \
	VIEWER_GATEWAY_NAME "${VIEWER_GATEWAY_NAME}" \
	VIEWER_GATEWAY_NAMESPACE "${VIEWER_GATEWAY_NAMESPACE}" >"${manifest_path}"

# Apply the fully rendered manifest as one unit so the service and ingress resources stay in
# sync with the same job/host values.
kubectl apply -f "${manifest_path}"

echo "Viewer resource name: ${resource_name}" >&2
echo "Viewer URL: https://${VIEWER_HOST}/" >&2
# Emit explicit cleanup commands because these networking resources intentionally outlive the
# one-shot shell process that created them.
echo "Cleanup: kubectl -n ${K8S_NAMESPACE} delete service/${resource_name} ingress/${resource_name} httproute/${resource_name}" >&2