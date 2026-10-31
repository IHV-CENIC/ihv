#!/usr/bin/env bash
set -euo pipefail
set +x
umask 077

# Purpose: Reconcile the IHV Coder PostgreSQL, Helm release, database Secret, and initial owner.
# Usage: coder/scripts/deploy.sh [--wildcard]
# Environment: CODER_NAMESPACE and CODER_ENV_FILE select the namespace and ignored credential
#   file; the wildcard mode requires the NRP-provisioned ssl-key Secret and admission exception.
# Inputs/outputs: Reads Coder identity settings and checked-in manifests/values, then reports the
#   ready public URL.
# Side effects: May update the ignored credential file, reconcile PostgreSQL, its connection
#   Secret, Helm, and the Coder Deployment, and create the initial owner through Coder's API.
# Exit behavior: Fails for invalid arguments, missing prerequisites, denied admission, or bounded
#   database, rollout, initial-owner, and public-health failures.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODER_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${CODER_DIR}/.." && pwd)"

# shellcheck source=./coder_runtime.sh
source "${SCRIPT_DIR}/coder_runtime.sh"
# shellcheck source=./coder_deploy_readiness.sh
source "${SCRIPT_DIR}/coder_deploy_readiness.sh"

NAMESPACE="${CODER_NAMESPACE:-ihv-cenic-coder}"
ENV_FILE="${CODER_ENV_FILE:-${REPO_ROOT}/.env}"
CHART_VERSION="2.35.4"
ACCESS_URL="https://ihv-cenic-coder.nrp-nautilus.io"
WILDCARD_HOST="*.ihv-cenic-coder.nrp-nautilus.io"
POSTGRES_SECRET="coder.coder-postgres.credentials.postgresql.acid.zalan.do"
USE_WILDCARD=false

usage() {
	cat <<'EOF'
Usage: coder/scripts/deploy.sh [--wildcard]

Deploy Coder to ihv-cenic-coder. The optional wildcard overlay requires the NRP wildcard
ingress exception and an ssl-key Secret supplied for the Coder root and wildcard hostnames.
EOF
}

case "${1:-}" in
"") ;;
--wildcard) USE_WILDCARD=true ;;
-h | --help)
	usage
	exit 0
	;;
*)
	usage >&2
	exit 2
	;;
esac

for command_name in awk base64 curl helm jq kubectl mktemp openssl python3; do
	coder_require_command "${command_name}"
done

coder_require_env_file "${ENV_FILE}"

coder_user="$(coder_read_env_value "${ENV_FILE}" CODER_USER)"
coder_email="$(coder_read_env_value "${ENV_FILE}" CODER_EMAIL)"
coder_password="$(coder_read_env_value "${ENV_FILE}" CODER_PASS)"
if [[ -z "${coder_user}" || -z "${coder_email}" ]]; then
	echo "CODER_USER and CODER_EMAIL must be set in ${ENV_FILE}." >&2
	exit 1
fi

if [[ -z "${coder_password}" ]]; then
	coder_password="$(openssl rand -hex 24)"
	coder_write_env_value "${ENV_FILE}" CODER_PASS "${coder_password}"
	echo "Generated CODER_PASS and stored it in the local .env file."
fi
chmod 600 "${ENV_FILE}"

if [[ "$(kubectl auth can-i create deployments -n "${NAMESPACE}")" != "yes" ]]; then
	echo "The active Kubernetes identity cannot deploy into ${NAMESPACE}." >&2
	exit 1
fi
if [[ "${USE_WILDCARD}" == true ]]; then
	coder_check_wildcard_ready "${NAMESPACE}" "${WILDCARD_HOST}" ssl-key
fi

kubectl apply -f "${CODER_DIR}/k8s/postgres.yaml"
coder_wait_for_postgres "${NAMESPACE}"

db_password="$(
	kubectl get secret "${POSTGRES_SECRET}" -n "${NAMESPACE}" \
		-o jsonpath='{.data.password}' | base64 --decode
)"
db_password_encoded="$(
	printf '%s' "${db_password}" |
		python3 -c 'import sys; from urllib.parse import quote; print(quote(sys.stdin.read(), safe=""))'
)"
db_url="postgres://coder:${db_password_encoded}@coder-postgres.${NAMESPACE}.svc.cluster.local:5432/coder?sslmode=require"

mkdir -p "${REPO_ROOT}/tmp"
secret_dir="$(mktemp -d "${REPO_ROOT}/tmp/coder-deploy.XXXXXX")"
bootstrap_pid=""
cleanup() {
	if [[ -n "${bootstrap_pid}" ]]; then
		kill "${bootstrap_pid}" 2>/dev/null || true
		wait "${bootstrap_pid}" 2>/dev/null || true
	fi
	rm -rf "${secret_dir}"
}
trap cleanup EXIT
secret_changed=true
if kubectl get secret coder-db-url -n "${NAMESPACE}" >/dev/null 2>&1; then
	old_db_url="$(
		kubectl get secret coder-db-url -n "${NAMESPACE}" \
			-o jsonpath='{.data.url}' | base64 --decode
	)"
	if [[ "${old_db_url}" == "${db_url}" ]]; then
		secret_changed=false
	fi
fi
printf 'url=%s\n' "${db_url}" >"${secret_dir}/database.env"
kubectl create secret generic coder-db-url -n "${NAMESPACE}" \
	--from-env-file="${secret_dir}/database.env" \
	--dry-run=client -o yaml | kubectl apply -f -

helm repo add coder-v2 https://helm.coder.com/v2 --force-update >/dev/null
release_exists=false
if helm status coder -n "${NAMESPACE}" >/dev/null 2>&1; then
	release_exists=true
fi
helm_args=(
	upgrade --install coder coder-v2/coder
	--namespace "${NAMESPACE}"
	--version "${CHART_VERSION}"
	--values "${CODER_DIR}/values.yaml"
)
if [[ "${USE_WILDCARD}" == true ]]; then
	helm_args+=(--values "${CODER_DIR}/values-wildcard.yaml")
fi
# Keep even a retained ingress from reaching an empty first-owner API. On failure, leave
# this policy and the disabled ingress in place. Authenticated port-forwarding still works.
kubectl -n "${NAMESPACE}" apply -f "${CODER_DIR}/k8s/bootstrap-networkpolicy.yaml"
helm "${helm_args[@]}" --set coder.ingress.enable=false
if [[ "${release_exists}" == true && "${secret_changed}" == true ]]; then
	kubectl rollout restart deployment/coder -n "${NAMESPACE}"
fi
coder_wait_for_rollout "${NAMESPACE}"
kubectl -n "${NAMESPACE}" port-forward --address=127.0.0.1 service/coder 0:80 \
	>"${secret_dir}/port-forward.log" 2>&1 &
bootstrap_pid=$!
bootstrap_port=""
for ((attempt = 1; attempt <= 20; attempt++)); do
	bootstrap_port="$(sed -nE 's/^Forwarding from 127\.0\.0\.1:([0-9]+).*/\1/p' "${secret_dir}/port-forward.log" | head -1)"
	if [[ -n "${bootstrap_port}" ]]; then break; fi
	if ! kill -0 "${bootstrap_pid}" 2>/dev/null; then break; fi
	sleep 1
done
if [[ ! "${bootstrap_port}" =~ ^[0-9]+$ ]]; then
	echo "Coder bootstrap port-forward did not start; public access remains blocked." >&2
	exit 1
fi
BOOTSTRAP_URL="http://127.0.0.1:${bootstrap_port}"
coder_wait_for_public_health "${BOOTSTRAP_URL}"

first_user_status="$(
	curl -sS -o "${secret_dir}/first-user-status.json" -w '%{http_code}' \
		"${BOOTSTRAP_URL}/api/v2/users/first"
)"
case "${first_user_status}" in
200) ;;
404)
	coder_write_credentials_json "${secret_dir}/first-user-create.json" \
		"${coder_email}" "${coder_password}" "${coder_user}"
	create_status="$(
		curl -sS -o "${secret_dir}/first-user-create-response.json" -w '%{http_code}' \
			-H 'Content-Type: application/json' \
			--data-binary "@${secret_dir}/first-user-create.json" \
			"${BOOTSTRAP_URL}/api/v2/users/first"
	)"
	if [[ "${create_status}" != "201" ]]; then
		echo "Coder initial-owner creation returned HTTP ${create_status}; expected 201." >&2
		exit 1
	fi
	;;
*)
	echo "Coder initial-owner check returned HTTP ${first_user_status}; expected 200 or 404." >&2
	exit 1
	;;
esac

# The application is initialized before either public ingress or the network boundary opens.
helm "${helm_args[@]}" --set coder.ingress.enable=true
coder_wait_for_rollout "${NAMESPACE}"
kubectl -n "${NAMESPACE}" delete networkpolicy coder-bootstrap-private
coder_wait_for_public_health "${ACCESS_URL}"
echo "Coder is ready at ${ACCESS_URL} for the CODER_USER account."
