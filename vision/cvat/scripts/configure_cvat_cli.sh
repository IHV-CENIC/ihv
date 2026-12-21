#!/usr/bin/env bash
set -euo pipefail
set +x
umask 077

# Purpose: Create or refresh the namespace Secret used by the authenticated CVAT CLI wrapper.
# Usage: vision/cvat/scripts/configure_cvat_cli.sh
# Requires: kubectl access to the CVAT backend Pod and an active owner account in CVAT.
# Environment: NAMESPACE, CVAT_CLI_SECRET, CVAT_CLI_OWNER, CVAT_CLI_TOKEN_NAME, and
# CVAT_SERVER_HOST override the ihv-cenic defaults.
# Side effects: Revokes the previous dedicated access token and replaces the Kubernetes Secret.
# Exit: Fails without updating the Secret if CVAT returns a malformed token or the backend is absent.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
SECRET_NAME="${CVAT_CLI_SECRET:-cvat-cli-access}"
OWNER_USERNAME="${CVAT_CLI_OWNER:-ordingj}"
TOKEN_NAME="${CVAT_CLI_TOKEN_NAME:-ihv-cvat-cli}"
SERVER_HOST="${CVAT_SERVER_HOST:-cvat-ihv-cenic.nrp-nautilus.io}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
mkdir -p "${REPO_ROOT}/tmp"
SECRET_DIR="$(mktemp -d "${REPO_ROOT}/tmp/cvat-cli.XXXXXX")"
trap 'rm -rf "${SECRET_DIR}"' EXIT

BACKEND_POD="$(
  kubectl -n "${NAMESPACE}" get pod \
    -l app.kubernetes.io/instance=cvat,tier=backend,component=server \
    -o jsonpath='{.items[0].metadata.name}'
)"

if [[ -z "${BACKEND_POD}" ]]; then
  echo "No CVAT backend server pod found in namespace ${NAMESPACE}" >&2
  exit 1
fi

token_code='import os; from django.contrib.auth import get_user_model; from cvat.apps.access_tokens.models import AccessToken; u=get_user_model().objects.get(username=os.environ["CVAT_CLI_OWNER"]); n=os.environ["CVAT_CLI_TOKEN_NAME"]; AccessToken.objects.filter(owner=u,name=n,revoked=False).update(revoked=True); _,raw=AccessToken.objects.create_key(name=n,owner=u,read_only=False); print(raw)'

CVAT_ACCESS_TOKEN="$(
  kubectl -n "${NAMESPACE}" exec "${BACKEND_POD}" -c cvat-backend -- env \
    CVAT_CLI_OWNER="${OWNER_USERNAME}" CVAT_CLI_TOKEN_NAME="${TOKEN_NAME}" sh -ceu \
    "cd /home/django && python manage.py shell -c '${token_code}'" | tail -n 1
)"
if [[ ! "${CVAT_ACCESS_TOKEN}" =~ ^[A-Za-z0-9]{8}\.[A-Za-z0-9]{32}$ ]]; then
  echo "CVAT did not return a valid access token; Secret was not updated" >&2
  exit 1
fi

printf '%s' "${CVAT_ACCESS_TOKEN}" >"${SECRET_DIR}/access-token"
unset CVAT_ACCESS_TOKEN
kubectl -n "${NAMESPACE}" create secret generic "${SECRET_NAME}" \
  --from-file=access-token="${SECRET_DIR}/access-token" \
  --from-literal=server-host="${SERVER_HOST}" \
  --dry-run=client -o yaml | kubectl apply -f -
