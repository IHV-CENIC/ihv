#!/usr/bin/env bash
set -euo pipefail

# Build the local development variants of the splat container images.
#
# This helper is still useful for quick local iteration, but the in-cluster Kaniko flow in
# `splat/images/build_images_in_k8s.sh` is the canonical path used for the recent validated
# Nautilus runs.
#
# Required:
#   REGISTRY_REPO (e.g. registry.example.com/myteam)
# Optional:
#   TAG (default: ns-<nerfstudio_ref_short> if detectable, else latest)
#   PUSH (default: 0)
#   REGISTRY_USERNAME / REGISTRY_PASSWORD (if set, perform docker login before push)
#   SPLAT_REGISTRY_HOST / SPLAT_REGISTRY_REPO / SPLAT_REGISTRY_USERNAME /
#   SPLAT_REGISTRY_PASSWORD (fallbacks used by GitHub Actions)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

REGISTRY_REPO="${REGISTRY_REPO:-${SPLAT_REGISTRY_REPO:-}}"

if [[ -z "${REGISTRY_REPO:-}" ]]; then
	echo "Missing REGISTRY_REPO (e.g. registry.example.com/myteam)" >&2
	exit 2
fi

tag="${TAG:-latest}"
push="${PUSH:-0}"

# sanitize_docker_tag converts an arbitrary string into a Docker tag-safe string.
# Args:
#   $1: raw tag
sanitize_docker_tag() {
	# Docker tags must match [A-Za-z0-9_][A-Za-z0-9_.-]{0,127}
	# We keep this lightweight: replace common separators and drop other invalid chars.
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	echo "$raw" | tr -cd 'A-Za-z0-9_.-'
}

if [[ -z "${TAG:-}" ]]; then
	# If caller didn't specify TAG, try to embed the Nerfstudio ref in the tag for traceability.
	nerfstudio_ref="${NERFSTUDIO_GIT_REF:-}"
	if [[ -z "$nerfstudio_ref" ]]; then
		nerfstudio_ref="$(grep -E '^ARG NERFSTUDIO_GIT_REF=' "${root}/images/splat-trainer/Dockerfile" | head -n 1 | cut -d= -f2- || true)"
	fi
	if [[ -n "$nerfstudio_ref" ]]; then
		nerfstudio_ref_short="${nerfstudio_ref:0:12}"
		tag="$(sanitize_docker_tag "ns-${nerfstudio_ref_short}")"
	fi
fi

colmap_image="${REGISTRY_REPO}/colmap-runner:${tag}"
train_base_image="${REGISTRY_REPO}/splat-trainer-base:${tag}"
train_image="${REGISTRY_REPO}/splat-trainer:${tag}"
registry_host="${SPLAT_REGISTRY_HOST:-${REGISTRY_REPO%%/*}}"
registry_username="${REGISTRY_USERNAME:-${SPLAT_REGISTRY_USERNAME:-}}"
registry_password="${REGISTRY_PASSWORD:-${SPLAT_REGISTRY_PASSWORD:-}}"

# Build context is `splat/` so Dockerfiles can COPY `configs/`.
docker build -t "$colmap_image" -f "${root}/images/colmap-runner/Dockerfile" "${root}"

train_base_build_args=()
if [[ -n "${NERFSTUDIO_GIT_REF:-}" ]]; then
	train_base_build_args+=(--build-arg "NERFSTUDIO_GIT_REF=${NERFSTUDIO_GIT_REF}")
fi
if [[ -n "${TORCH_CUDA_INDEX_URL:-}" ]]; then
	train_base_build_args+=(--build-arg "TORCH_CUDA_INDEX_URL=${TORCH_CUDA_INDEX_URL}")
fi

if [[ ${#train_base_build_args[@]} -gt 0 ]]; then
	docker build -t "$train_base_image" "${train_base_build_args[@]}" -f "${root}/images/splat-trainer/Dockerfile" "${root}/images/splat-trainer"
else
	docker build -t "$train_base_image" -f "${root}/images/splat-trainer/Dockerfile" "${root}/images/splat-trainer"
fi

docker build -t "$train_image" --build-arg "BASE_TRAIN_IMAGE=${train_base_image}" -f "${root}/images/splat-trainer/Dockerfile.patch" "${root}/images/splat-trainer"

echo "Built:" >&2
echo "  ${colmap_image}" >&2
echo "  ${train_base_image}" >&2
echo "  ${train_image}" >&2

if [[ "$push" == "1" ]]; then
	if [[ -n "${registry_username}" || -n "${registry_password}" ]]; then
		if [[ -z "${registry_username}" || -z "${registry_password}" ]]; then
			echo "Set both REGISTRY_USERNAME and REGISTRY_PASSWORD (or SPLAT_REGISTRY_USERNAME and SPLAT_REGISTRY_PASSWORD) to enable registry login" >&2
			exit 2
		fi
		printf '%s' "${registry_password}" | docker login "${registry_host}" -u "${registry_username}" --password-stdin
	fi
	docker push "$colmap_image"
	docker push "$train_base_image"
	docker push "$train_image"
	echo "Pushed." >&2
fi
