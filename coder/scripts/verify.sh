#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENV_FILE="${CODER_ENV_FILE:-${REPO_ROOT}/.env}"
ACCESS_URL="https://ihv-cenic-coder.nrp-nautilus.io"

read_env_value() {
	local key="$1"
	awk -v key="${key}" '
		index($0, key "=") == 1 {
			value = substr($0, length(key) + 2)
			gsub(/\r$/, "", value)
			print value
			exit
		}
	' "${ENV_FILE}"
}

for command_name in awk curl jq mktemp; do
	if ! command -v "${command_name}" >/dev/null 2>&1; then
		echo "Missing required command: ${command_name}" >&2
		exit 1
	fi
done

if [[ ! -f "${ENV_FILE}" ]]; then
	echo "Missing environment file: ${ENV_FILE}" >&2
	exit 1
fi

coder_user="$(read_env_value CODER_USER)"
coder_email="$(read_env_value CODER_EMAIL)"
coder_password="$(read_env_value CODER_PASS)"
if [[ -z "${coder_user}" || -z "${coder_email}" || -z "${coder_password}" ]]; then
	echo "CODER_USER, CODER_EMAIL, and CODER_PASS must be set in ${ENV_FILE}." >&2
	exit 1
fi

verify_dir="$(mktemp -d)"
trap 'rm -rf "${verify_dir}"' EXIT
curl -fsS "${ACCESS_URL}/healthz" >/dev/null
curl -fsS "${ACCESS_URL}/api/v2/users/authmethods" >"${verify_dir}/authmethods.json"
jq -e '.password.enabled == true' "${verify_dir}/authmethods.json" >/dev/null

jq -n \
	--arg email "${coder_email}" \
	--arg password "${coder_password}" \
	'{email: $email, password: $password}' >"${verify_dir}/login.json"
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
