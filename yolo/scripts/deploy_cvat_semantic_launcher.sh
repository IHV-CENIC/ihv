#!/usr/bin/env bash
set -euo pipefail

# Use the current manifest by default. A published image can first run with the
# legacy profile before switching the launcher to its data-only profile.
namespace="${NAMESPACE:-ihv-cenic}"
source_mode="${CVAT_SEMANTIC_WORKER_SOURCE:-configmap}"
launcher_image="${CVAT_SEMANTIC_LAUNCHER_IMAGE:-}"
yolo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
manifest="${yolo_dir}/k8s/cvat-semantic-launcher.yaml"
profile_name=semantic-launcher-profile
profile_files=(
  --from-file="prompts.json=${yolo_dir}/config/vineyard-semantic-launcher.prompts.json"
  --from-file="labels.json=${yolo_dir}/config/vineyard-semantic-v2.cvat-labels.json"
)

case "${source_mode}" in
  configmap)
    profile_files+=(--from-file="worker.py=${yolo_dir}/scripts/sam3_dense_semantic_i360_p.py")
    ;;
  launcher-image)
    profile_name=semantic-launcher-data
    if [[ -z "${launcher_image}" ]]; then
      echo 'Set CVAT_SEMANTIC_LAUNCHER_IMAGE before using the image-owned worker.' >&2
      exit 2
    fi
    ;;
  *)
    echo 'Set CVAT_SEMANTIC_WORKER_SOURCE to configmap or launcher-image.' >&2
    exit 2
    ;;
esac

if [[ -n "${launcher_image}" && ! "${launcher_image}" =~ ^[a-zA-Z0-9._:/-]+@sha256:[a-f0-9]{64}$ ]]; then
  echo 'Use a digest-pinned image for CVAT_SEMANTIC_LAUNCHER_IMAGE.' >&2
  exit 2
fi
if [[ -z "${launcher_image}" ]]; then
  rendered_manifest="${manifest}"
else
  render_dir="$(mktemp -d)"
  trap 'rm -rf "${render_dir}"' EXIT
  cp "${manifest}" "${render_dir}/launcher.yaml"
  cat >"${render_dir}/kustomization.yaml" <<EOF
resources:
  - launcher.yaml
patches:
  - target:
      kind: Deployment
      name: cvat-semantic-launcher
    patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata:
        name: cvat-semantic-launcher
      spec:
        template:
          spec:
            containers:
              - name: web
                image: ${launcher_image}
                env:
                  - name: SEMANTIC_LAUNCHER_IMAGE
                    value: ${launcher_image}
                  - name: SEMANTIC_WORKER_SOURCE
                    value: ${source_mode}
            volumes:
              - name: profile
                configMap:
                  name: ${profile_name}
EOF
  rendered_manifest="${render_dir}/rendered.yaml"
  kubectl kustomize "${render_dir}" > "${rendered_manifest}"
fi
kubectl -n "${namespace}" create configmap "${profile_name}" "${profile_files[@]}" \
  --dry-run=client -o yaml | kubectl -n "${namespace}" apply -f -
kubectl -n "${namespace}" apply -f "${rendered_manifest}"
