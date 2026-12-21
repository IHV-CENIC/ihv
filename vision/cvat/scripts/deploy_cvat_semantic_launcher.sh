#!/usr/bin/env bash
set -euo pipefail

# Deploy the pinned launcher and its profile. The profile ConfigMap holds only the prompts and
# labels. The worker code ships in the launcher image.
namespace="${NAMESPACE:-ihv-cenic}"
launcher_image="${CVAT_SEMANTIC_LAUNCHER_IMAGE:-}"
cvat_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
manifest="${cvat_dir}/k8s/cvat-semantic-launcher.yaml"

if [[ -n "${launcher_image}" && ! "${launcher_image}" =~ ^[a-zA-Z0-9._:/-]+@sha256:[a-f0-9]{64}$ ]]; then
  echo 'Use a digest-pinned image for CVAT_SEMANTIC_LAUNCHER_IMAGE.' >&2
  exit 2
fi
rendered_manifest="${manifest}"
if [[ -n "${launcher_image}" ]]; then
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
                env:
                  - name: SEMANTIC_LAUNCHER_IMAGE
                    value: ${launcher_image}
                image: ${launcher_image}
EOF
  rendered_manifest="${render_dir}/rendered.yaml"
  kubectl kustomize "${render_dir}" > "${rendered_manifest}"
fi
kubectl -n "${namespace}" create configmap semantic-launcher-data \
  --from-file="prompts.json=${cvat_dir}/config/vineyard-semantic-launcher.prompts.json" \
  --from-file="labels.json=${cvat_dir}/config/vineyard-semantic-v2.cvat-labels.json" \
  --dry-run=client -o yaml | kubectl -n "${namespace}" apply -f -
kubectl -n "${namespace}" apply -f "${rendered_manifest}"
