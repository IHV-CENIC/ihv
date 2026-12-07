#!/usr/bin/env bash
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VALUES="${SCRIPT_DIR}/../k8s/config.yaml"
NAMESPACE="${NAMESPACE:-ihv-cenic}"
CHART="jupyterhub/jupyterhub"
CHART_VERSION="4.4.5"
JUPYTERHUB_SCRIPTS_IMAGE="${JUPYTERHUB_SCRIPTS_IMAGE-gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:4b4f458f4e3519746b2c7703150e28e491202a3d58012876819f4cc03dcb9ce5}"

if [[ -n "${JUPYTERHUB_SCRIPTS_IMAGE:-}" ]]; then
  CHART_WORKDIR="$(mktemp -d)"
  trap 'rm -rf "${CHART_WORKDIR}"' EXIT
  helm pull "${CHART}" --version "${CHART_VERSION}" --untar --untardir "${CHART_WORKDIR}"
  CHART="${CHART_WORKDIR}/jupyterhub"
  python3 "${SCRIPT_DIR}/prepare_jupyterhub_chart.py" "${CHART}" "${JUPYTERHUB_SCRIPTS_IMAGE}"
fi

helm upgrade --cleanup-on-fail --install jhub "${CHART}" \
  --namespace "${NAMESPACE}" --version "${CHART_VERSION}" --values "${VALUES}" "$@"
