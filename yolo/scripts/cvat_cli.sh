#!/usr/bin/env bash
set -euo pipefail

# Purpose: Run a CVAT CLI command with the namespace-held IHV access token.
# Usage: yolo/scripts/cvat_cli.sh task ls [--json]
# Requires: kubectl access to the target namespace and cvat-cli==2.69.0 in .venv.
# Environment: NAMESPACE and CVAT_CLI_SECRET select credentials; CVAT_ORGANIZATION selects the
# workspace (empty selects personal); CVAT_SERVER_HOST and CVAT_CLI_BIN override the defaults.
# Side effects: Reads the token Secret and runs the requested CVAT API command; never writes it.
# Exit: Propagates kubectl and cvat-cli failures, including an unavailable Secret or API error.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
SECRET_NAME="${CVAT_CLI_SECRET:-cvat-cli-access}"
SERVER_HOST="${CVAT_SERVER_HOST:-}"
ORGANIZATION="${CVAT_ORGANIZATION:-IHVCENIC}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CVAT_CLI_BIN="${CVAT_CLI_BIN:-${REPO_ROOT}/.venv/bin/cvat-cli}"

secret_value() {
  local key="$1"
  kubectl -n "${NAMESPACE}" get secret "${SECRET_NAME}" \
    -o "jsonpath={.data.${key}}" |
    python3 -c 'import base64, sys; print(base64.b64decode(sys.stdin.read()).decode(), end="")'
}

if [[ ! -x "${CVAT_CLI_BIN}" ]]; then
  echo "CVAT CLI is not installed at ${CVAT_CLI_BIN}" >&2
  echo "Install the pinned client with: .venv/bin/python -m pip install cvat-cli==2.69.0" >&2
  exit 1
fi

CVAT_ACCESS_TOKEN="$(secret_value access-token)"
if [[ -z "${SERVER_HOST}" ]]; then
  SERVER_HOST="https://$(secret_value server-host)"
fi
if [[ -z "${CVAT_ACCESS_TOKEN}" || -z "${SERVER_HOST}" ]]; then
  echo "CVAT CLI Secret ${SECRET_NAME} is missing required values" >&2
  exit 1
fi

export CVAT_ACCESS_TOKEN
organization_args=()
if [[ -n "${ORGANIZATION}" ]]; then
  organization_args=(--organization "${ORGANIZATION}")
fi

exec "${CVAT_CLI_BIN}" --server-host "${SERVER_HOST}" "${organization_args[@]}" "$@"
