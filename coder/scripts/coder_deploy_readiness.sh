#!/usr/bin/env bash

# Purpose: Enforce Coder deployment admission and bounded readiness policy.
# Usage: Source from deploy.sh after loading coder_runtime.sh.
# Environment: None; callers pass namespace, URL, and retry settings explicitly.
# Inputs/outputs: Reads Kubernetes resource state and the public Coder health endpoint.
# Side effects: Performs a server-side dry run for wildcard admission and bounded sleeps while
#   polling; it does not persist Kubernetes resources.
# Exit behavior: Returns nonzero when admission prerequisites or bounded readiness checks fail.
# Notes: Helm release, Secret, and bootstrap orchestration remains in deploy.sh.

# coder_wait_for_postgres waits for the operator-managed Coder cluster to report Running.
# Args:
#   $1: Kubernetes namespace.
#   $2: Maximum attempts (default: 180).
#   $3: Seconds between attempts (default: 5).
coder_wait_for_postgres() {
	local namespace="$1"
	local max_attempts="${2:-180}"
	local interval_seconds="${3:-5}"
	local attempt status

	for ((attempt = 1; attempt <= max_attempts; attempt++)); do
		status="$(
			kubectl get postgresql coder-postgres -n "${namespace}" \
				-o jsonpath='{.status.PostgresClusterStatus}' 2>/dev/null || true
		)"
		if [[ "${status}" == "Running" ]]; then
			return 0
		fi
		sleep "${interval_seconds}"
	done
	echo "PostgreSQL did not reach Running within fifteen minutes." >&2
	return 1
}

# coder_check_wildcard_ready verifies the TLS Secret and admission policy without persisting.
# Args:
#   $1: Kubernetes namespace.
#   $2: Wildcard hostname.
#   $3: TLS Secret name.
coder_check_wildcard_ready() {
	local namespace="$1"
	local wildcard_host="$2"
	local tls_secret="$3"

	if ! kubectl get secret "${tls_secret}" -n "${namespace}" >/dev/null 2>&1; then
		echo "Wildcard deployment requires the NRP-provisioned ${tls_secret} Secret." >&2
		return 1
	fi
	kubectl apply --dry-run=server -n "${namespace}" -f - >/dev/null <<EOF
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: coder-wildcard-policy-check
spec:
  ingressClassName: haproxy
  rules:
    - host: '${wildcard_host}'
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
        - '${wildcard_host}'
      secretName: ${tls_secret}
EOF
}

# coder_wait_for_public_health waits for the public Coder health endpoint.
# Args:
#   $1: Public Coder base URL.
#   $2: Maximum attempts (default: 12).
#   $3: Seconds between attempts (default: 5).
coder_wait_for_public_health() {
	local access_url="$1"
	local max_attempts="${2:-12}"
	local interval_seconds="${3:-5}"
	local attempt

	for ((attempt = 1; attempt <= max_attempts; attempt++)); do
		if curl -fsS "${access_url}/healthz" >/dev/null; then
			return 0
		fi
		sleep "${interval_seconds}"
	done
	echo "Coder is running in Kubernetes, but ${access_url}/healthz is not reachable yet." >&2
	return 1
}

# coder_wait_for_rollout retries the bounded Coder Deployment rollout check.
# Args:
#   $1: Kubernetes namespace.
#   $2: Maximum attempts (default: 15).
#   $3: Timeout passed to each rollout attempt (default: 60s).
coder_wait_for_rollout() {
	local namespace="$1"
	local max_attempts="${2:-15}"
	local attempt_timeout="${3:-60s}"
	local attempt

	for ((attempt = 1; attempt <= max_attempts; attempt++)); do
		if kubectl rollout status deployment/coder -n "${namespace}" \
			--timeout="${attempt_timeout}"; then
			return 0
		fi
	done
	echo "Coder did not complete its rollout within fifteen minutes." >&2
	return 1
}
