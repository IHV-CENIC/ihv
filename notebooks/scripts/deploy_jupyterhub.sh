#!/usr/bin/env bash
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VALUES="${SCRIPT_DIR}/../k8s/config.yaml"
NAMESPACE="${NAMESPACE:-ihv-cenic}"
CHART="jupyterhub/jupyterhub"
CHART_VERSION="4.5.0"
JUPYTERHUB_SCRIPTS_IMAGE="${JUPYTERHUB_SCRIPTS_IMAGE:-gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:5cb177484e4b1c2d1ba28131a43461c4d25f434243b75a6691631350278a5efd}"

CHART_WORKDIR="$(mktemp -d)"
trap 'rm -rf "${CHART_WORKDIR}"' EXIT
helm pull "${CHART}" --version "${CHART_VERSION}" --untar --untardir "${CHART_WORKDIR}"
CHART="${CHART_WORKDIR}/jupyterhub"
python3 "${SCRIPT_DIR}/prepare_jupyterhub_chart.py" "${CHART}" "${JUPYTERHUB_SCRIPTS_IMAGE}"

helm upgrade --cleanup-on-fail --install jhub "${CHART}" \
  --namespace "${NAMESPACE}" --version "${CHART_VERSION}" --values "${VALUES}" "$@"
