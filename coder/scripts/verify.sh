#!/usr/bin/env bash
set -euo pipefail
set +x
umask 077

# Purpose: Verify public Coder health, configured-email login, and owner authorization.
# Usage: coder/scripts/verify.sh
# Environment: CODER_ENV_FILE selects the ignored file containing CODER_USER, CODER_EMAIL, and
#   CODER_PASS.
# Inputs/outputs: Reads local credentials and public Coder API responses, then prints one success
#   summary without exposing the password or session token.
# Side effects: Creates temporary request/response files, opens a test session, and revokes it.
# Exit behavior: Fails for missing prerequisites/settings, public API errors, unexpected login
#   status, or an identity/owner-role mismatch.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

# shellcheck source=./coder_runtime.sh
source "${SCRIPT_DIR}/coder_runtime.sh"

ENV_FILE="${CODER_ENV_FILE:-${REPO_ROOT}/.env}"
ACCESS_URL="https://ihv-cenic-coder.nrp-nautilus.io"

for command_name in awk curl jq mktemp; do
	coder_require_command "${command_name}"
done

coder_require_env_file "${ENV_FILE}"

coder_user="$(coder_read_env_value "${ENV_FILE}" CODER_USER)"
coder_email="$(coder_read_env_value "${ENV_FILE}" CODER_EMAIL)"
coder_password="$(coder_read_env_value "${ENV_FILE}" CODER_PASS)"
if [[ -z "${coder_user}" || -z "${coder_email}" || -z "${coder_password}" ]]; then
	echo "CODER_USER, CODER_EMAIL, and CODER_PASS must be set in ${ENV_FILE}." >&2
	exit 1
fi

mkdir -p "${REPO_ROOT}/tmp"
verify_dir="$(mktemp -d "${REPO_ROOT}/tmp/coder-verify.XXXXXX")"
trap 'rm -rf "${verify_dir}"' EXIT
curl -fsS "${ACCESS_URL}/healthz" >/dev/null
curl -fsS "${ACCESS_URL}/api/v2/users/authmethods" >"${verify_dir}/authmethods.json"
jq -e '.password.enabled == true' "${verify_dir}/authmethods.json" >/dev/null

coder_write_credentials_json "${verify_dir}/login.json" "${coder_email}" "${coder_password}"
login_status="$(
	curl -sS -o "${verify_dir}/login-response.json" -w '%{http_code}' \
		-H 'Content-Type: application/json' \
		--data-binary "@${verify_dir}/login.json" \
		"${ACCESS_URL}/api/v2/users/login"
)"
if [[ "${login_status}" != "201" ]]; then
	echo "Coder password login returned HTTP ${login_status}; expected 201." >&2
	exit 1
fi

session_token="$(jq -er '.session_token' "${verify_dir}/login-response.json")"
printf 'Coder-Session-Token: %s\n' "${session_token}" >"${verify_dir}/session-header.txt"
curl -fsS -H "@${verify_dir}/session-header.txt" \
	"${ACCESS_URL}/api/v2/users/me" >"${verify_dir}/me.json"
jq -e --arg username "${coder_user}" --arg email "${coder_email}" \
	'.username == $username and .email == $email and any(.roles[]; .name == "owner")' \
	"${verify_dir}/me.json" >/dev/null
curl -fsS -X POST -H "@${verify_dir}/session-header.txt" \
	"${ACCESS_URL}/api/v2/users/logout" >/dev/null

echo "OK: public health, configured-email password login, and owner role verified; test session revoked."
