#!/usr/bin/env bash
set -euo pipefail

# Apply the restart-family failure-logging manifests and optionally recreate the restart
# validation Job.
#
# Usage:
#   RESTART_TOOLS_IMAGE=gitlab-registry...:20260603-k8s1 \
#     bash scripts/apply_restart_failure_logging_manifests.sh
#
# Optional environment:
#   K8S_NAMESPACE            Target namespace for all applies (default: ihv-cenic)
#   REGISTRY_REPO            Registry repo prefix used when TAG is supplied
#   IMAGE_NAME               Restart-tools image name used when TAG is supplied
#   TAG                      Convenience override for RESTART_TOOLS_IMAGE
#   RESTART_TOOLS_IMAGE      Explicit image reference to render into the manifests
#   RUN_VALIDATION_JOB       Set to 0 to skip deleting/recreating the validation Job
#   VALIDATION_MANIFEST_PATH Override path to the restart validation manifest

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=ihv-k8s-restart-tools}"
: "${RUN_VALIDATION_JOB:=1}"
: "${VALIDATION_RBAC_MANIFEST_PATH:=${root}/notebooks/k8s/failure-log-validation.rbac.yaml}"
: "${VALIDATION_MANIFEST_PATH:=${root}/notebooks/k8s/failure-log-validation-restart.job.yaml}"

manifest_paths=(
	"storage/k8s/cephfs-webdav-restart.yaml"
	"notebooks/k8s/jhub-proxy-restart.yaml"
	"map/k8s/dagster-restart.yaml"
	"map/k8s/postgis-restart.yaml"
	"map/k8s/stac-api-restart.yaml"
	"mcp/k8s/mcp.yaml"
	"mcp/k8s/mcp-gpu.yaml"
)

require_cmd() {
	local name="$1"
	if ! command -v "${name}" >/dev/null 2>&1; then
		echo "Missing required command: ${name}" >&2
		exit 2
	fi
}

sanitize_tag() {
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	printf '%s\n' "${raw}" | tr -cd 'A-Za-z0-9_.-'
}

resolve_restart_tools_image() {
	if [[ -n "${RESTART_TOOLS_IMAGE:-}" ]]; then
		printf '%s\n' "${RESTART_TOOLS_IMAGE}"
		return 0
	fi
	if [[ -n "${TAG:-}" ]]; then
		printf '%s\n' "${REGISTRY_REPO}/${IMAGE_NAME}:$(sanitize_tag "${TAG}")"
		return 0
	fi
	printf '\n'
}

render_manifest() {
	local src_path="$1"
	local dst_path="$2"
	local restart_tools_image="$3"
	if [[ -z "${restart_tools_image}" ]]; then
		cp "${src_path}" "${dst_path}"
		return 0
	fi
	RESTART_TOOLS_IMAGE="${restart_tools_image}" python3 - "${src_path}" "${dst_path}" <<'PY'
import os
import re
import sys

src_path, dst_path = sys.argv[1:]
text = open(src_path, "r", encoding="utf-8").read()
pattern = re.compile(r"[^\s\"']*ihv-k8s-restart-tools:[^\s\"']+")
updated, replacements = pattern.subn(os.environ["RESTART_TOOLS_IMAGE"], text)
if replacements == 0:
    raise SystemExit(f"No restart-tools image reference found in {src_path}")
with open(dst_path, "w", encoding="utf-8") as handle:
    handle.write(updated)
PY
}

restart_tools_image="$(resolve_restart_tools_image)"
tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

require_cmd kubectl
require_cmd python3
[[ -f "${VALIDATION_RBAC_MANIFEST_PATH}" ]] || {
	echo "Missing validation RBAC manifest: ${VALIDATION_RBAC_MANIFEST_PATH}" >&2
	exit 2
}
[[ -f "${VALIDATION_MANIFEST_PATH}" ]] || {
	echo "Missing validation manifest: ${VALIDATION_MANIFEST_PATH}" >&2
	exit 2
}

for manifest_path in "${manifest_paths[@]}"; do
	src_path="${root}/${manifest_path}"
	[[ -f "${src_path}" ]] || {
		echo "Missing manifest: ${src_path}" >&2
		exit 2
	}
	rendered_path="${tmpdir}/$(basename "${manifest_path}")"
	render_manifest "${src_path}" "${rendered_path}" "${restart_tools_image}"
	kubectl -n "${K8S_NAMESPACE}" apply -f "${rendered_path}"
done

if [[ "${RUN_VALIDATION_JOB}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply -f "${VALIDATION_RBAC_MANIFEST_PATH}"
	rendered_validation_manifest="${tmpdir}/$(basename "${VALIDATION_MANIFEST_PATH}")"
	render_manifest "${VALIDATION_MANIFEST_PATH}" "${rendered_validation_manifest}" "${restart_tools_image}"
	kubectl -n "${K8S_NAMESPACE}" delete job failure-log-validation-restart --ignore-not-found=true
	kubectl -n "${K8S_NAMESPACE}" apply -f "${rendered_validation_manifest}"
fi