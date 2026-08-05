#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODER_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${CODER_DIR}/.." && pwd)"

NAMESPACE="${CODER_NAMESPACE:-ihv-cenic-coder}"
ENV_FILE="${CODER_ENV_FILE:-${REPO_ROOT}/.env}"
CHART_VERSION="2.33.11"
ACCESS_URL="https://ihv-cenic-coder.nrp-nautilus.io"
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

require_command() {
	if ! command -v "$1" >/dev/null 2>&1; then
		echo "Missing required command: $1" >&2
		exit 1
	fi
}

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

write_env_value() {
	local key="$1"
	local value="$2"
	local env_tmp
	env_tmp="$(mktemp "${ENV_FILE}.XXXXXX")"
	chmod 600 "${env_tmp}"
	awk -v key="${key}" -v value="${value}" '
		BEGIN { found = 0 }
		index($0, key "=") == 1 {
			print key "=" value
			found = 1
			next
		}
		{ print }
		END {
			if (!found) {
				print key "=" value
			}
		}
	' "${ENV_FILE}" >"${env_tmp}"
	mv "${env_tmp}" "${ENV_FILE}"
}

wait_for_postgres() {
	local status
	local _
	for _ in $(seq 1 180); do
		status="$(
			kubectl get postgresql coder-postgres -n "${NAMESPACE}" \
				-o jsonpath='{.status.PostgresClusterStatus}' 2>/dev/null || true
		)"
		if [[ "${status}" == "Running" ]]; then
			return 0
		fi
		sleep 5
	done
	echo "PostgreSQL did not reach Running within fifteen minutes." >&2
	return 1
}

check_wildcard_ready() {
	if ! kubectl get secret ssl-key -n "${NAMESPACE}" >/dev/null 2>&1; then
		echo "Wildcard deployment requires the NRP-provisioned ssl-key Secret." >&2
		return 1
	fi
	kubectl apply --dry-run=server -n "${NAMESPACE}" -f - >/dev/null <<EOF
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: coder-wildcard-policy-check
spec:
  ingressClassName: haproxy
  rules:
    - host: '*.ihv-cenic-coder.nrp-nautilus.io'
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: coder
                port:
                  number: 80
  tls:
    - hosts:
        - '*.ihv-cenic-coder.nrp-nautilus.io'
      secretName: ssl-key
EOF
}

wait_for_public_health() {
	local _
	for _ in $(seq 1 12); do
		if curl -fsS "${ACCESS_URL}/healthz" >/dev/null; then
			return 0
		fi
		sleep 5
	done
	echo "Coder is running in Kubernetes, but ${ACCESS_URL}/healthz is not reachable yet." >&2
	return 1
}

wait_for_coder_rollout() {
	local _
	for _ in $(seq 1 15); do
		if kubectl rollout status deployment/coder -n "${NAMESPACE}" --timeout=60s; then
			return 0
		fi
	done
	echo "Coder did not complete its rollout within fifteen minutes." >&2
	return 1
}

for command_name in awk base64 curl helm kubectl mktemp openssl python3; do
	require_command "${command_name}"
done

if [[ ! -f "${ENV_FILE}" ]]; then
	echo "Missing environment file: ${ENV_FILE}" >&2
	exit 1
fi

coder_user="$(read_env_value CODER_USER)"
coder_email="$(read_env_value CODER_EMAIL)"
coder_password="$(read_env_value CODER_PASS)"
if [[ -z "${coder_user}" || -z "${coder_email}" ]]; then
	echo "CODER_USER and CODER_EMAIL must be set in ${ENV_FILE}." >&2
	exit 1
fi

if [[ -z "${coder_password}" ]]; then
	coder_password="$(openssl rand -hex 24)"
	write_env_value CODER_PASS "${coder_password}"
	echo "Generated CODER_PASS and stored it in the local .env file."
fi
chmod 600 "${ENV_FILE}"

if [[ "$(kubectl auth can-i create deployments -n "${NAMESPACE}")" != "yes" ]]; then
	echo "The active Kubernetes identity cannot deploy into ${NAMESPACE}." >&2
	exit 1
fi
if [[ "${USE_WILDCARD}" == true ]]; then
	check_wildcard_ready
fi

kubectl apply -f "${CODER_DIR}/k8s/postgres.yaml"
wait_for_postgres

db_password="$(
	kubectl get secret "${POSTGRES_SECRET}" -n "${NAMESPACE}" \
		-o jsonpath='{.data.password}' | base64 --decode
)"
db_password_encoded="$(
	printf '%s' "${db_password}" |
		python3 -c 'import sys; from urllib.parse import quote; print(quote(sys.stdin.read(), safe=""))'
)"
db_url="postgres://coder:${db_password_encoded}@coder-postgres.${NAMESPACE}.svc.cluster.local:5432/coder?sslmode=require"

secret_dir="$(mktemp -d)"
trap 'rm -rf "${secret_dir}"' EXIT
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
helm "${helm_args[@]}"
if [[ "${release_exists}" == true && "${secret_changed}" == true ]]; then
	kubectl rollout restart deployment/coder -n "${NAMESPACE}"
fi
wait_for_coder_rollout

if ! kubectl get job coder-bootstrap-admin -n "${NAMESPACE}" >/dev/null 2>&1; then
	printf 'CODER_USERNAME=%s\n' "${coder_user}" >"${secret_dir}/admin.env"
	printf 'CODER_PASSWORD=%s\n' "${coder_password}" >>"${secret_dir}/admin.env"
	printf 'CODER_EMAIL=%s\n' "${coder_email}" >>"${secret_dir}/admin.env"
	kubectl create secret generic coder-bootstrap-admin -n "${NAMESPACE}" \
		--from-env-file="${secret_dir}/admin.env" \
		--dry-run=client -o yaml | kubectl apply -f -
	kubectl apply -f "${CODER_DIR}/k8s/bootstrap-admin.job.yaml"
fi

if ! kubectl wait --for=condition=complete job/coder-bootstrap-admin \
	-n "${NAMESPACE}" --timeout=60s; then
	echo "Coder admin bootstrap did not complete; inspect job/coder-bootstrap-admin." >&2
	exit 1
fi
kubectl delete secret coder-bootstrap-admin -n "${NAMESPACE}" --ignore-not-found

wait_for_public_health
echo "Coder is ready at ${ACCESS_URL} for the CODER_USER account."
