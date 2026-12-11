#!/usr/bin/env bash

# Purpose: Provide kubectl installation, namespace discovery, and in-cluster authentication.
# Usage: Source before any Kubernetes-facing helper from a checkout script.
# Environment: KUBECTL_VERSION, KUBECTL_INSTALL_DIR, KUBERNETES_SERVICE*,
#   KUBERNETES_SERVICEACCOUNT_DIR, XDG_CACHE_HOME, HOME, and KUBECONFIG select runtime state.
# Inputs/outputs: Reads the active context or projected service-account bundle and exports PATH
#   or KUBECONFIG when local runtime state must be created.
# Side effects: May download kubectl and write a private cached in-cluster kubeconfig.
# Exit behavior: Functions return 2 for unsupported architecture, 1 for unavailable runtime
#   dependencies/configuration, and 0 when kubectl is ready or a namespace fallback is emitted.

# ensure_kubectl_binary makes kubectl available on PATH, downloading a local copy when the
# notebook image or shell environment did not bake it in.
# It is safe to call repeatedly.
ensure_kubectl_binary() {
	local kubectl_path kubectl_version kubectl_arch install_dir install_path download_url

	kubectl_path="$(type -P kubectl 2>/dev/null || true)"
	if [[ -n "${kubectl_path}" ]]; then
		return 0
	fi

	kubectl_version="${KUBECTL_VERSION:-v1.34.10}"
	case "$(uname -m)" in
		x86_64|amd64)
			kubectl_arch="amd64"
			;;
		aarch64|arm64)
			kubectl_arch="arm64"
			;;
		*)
			echo "ensure_kubectl_binary: unsupported architecture '$(uname -m)'" >&2
			return 2
			;;
	esac

	install_dir="${KUBECTL_INSTALL_DIR:-${XDG_CACHE_HOME:-${HOME}/.cache}/ihv/bin}"
	install_path="${install_dir}/kubectl"
	if [[ -x "${install_path}" ]]; then
		PATH="${install_dir}:${PATH}"
		export PATH
		return 0
	fi

	mkdir -p "${install_dir}"

	if ! command -v curl >/dev/null 2>&1; then
		if command -v python >/dev/null 2>&1; then
			download_url="https://dl.k8s.io/release/${kubectl_version}/bin/linux/${kubectl_arch}/kubectl"
			if ! python - "${install_path}" "${download_url}" <<'PY'
import pathlib
import sys
import urllib.request

target = pathlib.Path(sys.argv[1])
url = sys.argv[2]
with urllib.request.urlopen(url) as response:
    target.write_bytes(response.read())
PY
			then
				rm -f "${install_path}"
				echo "ensure_kubectl_binary: failed to download kubectl ${kubectl_version} for ${kubectl_arch}" >&2
				return 1
			fi
		else
			echo "ensure_kubectl_binary: curl or python not found; cannot download kubectl" >&2
			return 1
		fi
	else
		if ! curl -fsSL -o "${install_path}" "https://dl.k8s.io/release/${kubectl_version}/bin/linux/${kubectl_arch}/kubectl"; then
			rm -f "${install_path}"
			echo "ensure_kubectl_binary: failed to download kubectl ${kubectl_version} for ${kubectl_arch}" >&2
			return 1
		fi
	fi
	chmod 0755 "${install_path}"
	PATH="${install_dir}:${PATH}"
	export PATH
}

# current_kubectl_namespace returns the namespace from the active kubectl context.
# Falls back to "default" if the context has no namespace configured.
current_kubectl_namespace() {
	local serviceaccount_dir namespace
	serviceaccount_dir="${KUBERNETES_SERVICEACCOUNT_DIR:-/var/run/secrets/kubernetes.io/serviceaccount}"
	if [[ -r "${serviceaccount_dir}/namespace" ]]; then
		namespace="$(<"${serviceaccount_dir}/namespace")"
		if [[ -n "${namespace}" ]]; then
			echo "${namespace}"
			return 0
		fi
	fi

	if ! type -P kubectl >/dev/null 2>&1; then
		echo "default"
		return 0
	fi

	ensure_kubectl_incluster_config >/dev/null 2>&1 || true
	namespace="$(kubectl config view --minify --output 'jsonpath={..namespace}' 2>/dev/null || true)"
	if [[ -n "${namespace}" ]]; then
		echo "${namespace}"
		return 0
	fi

	echo "default"
}

# ensure_kubectl_incluster_config writes a kubeconfig from the in-cluster service account when
# kubectl has no usable context yet.
ensure_kubectl_incluster_config() {
	if ! ensure_kubectl_binary; then
		return 1
	fi

	# Reuse any existing usable context first; the in-cluster bootstrap is only for notebook or
	# Job environments that start without a working kubeconfig.
	if kubectl config current-context >/dev/null 2>&1; then
		return 0
	fi

	local serviceaccount_dir token_path ca_path ns_path host port namespace kubeconfig_dir kubeconfig_path
	serviceaccount_dir="${KUBERNETES_SERVICEACCOUNT_DIR:-/var/run/secrets/kubernetes.io/serviceaccount}"
	token_path="${serviceaccount_dir}/token"
	ca_path="${serviceaccount_dir}/ca.crt"
	ns_path="${serviceaccount_dir}/namespace"
	host="${KUBERNETES_SERVICE_HOST:-}"
	port="${KUBERNETES_SERVICE_PORT:-443}"
	# Without the service-account token bundle and service host, there is no safe bootstrap config
	# to synthesize for kubectl.
	if [[ ! -r "${token_path}" || ! -r "${ca_path}" || -z "${host}" ]]; then
		return 1
	fi

	# Default to the cluster's `default` namespace when the service-account bundle omits a more
	# specific namespace file.
	namespace="default"
	if [[ -r "${ns_path}" ]]; then
		namespace="$(<"${ns_path}")"
		if [[ -z "${namespace}" ]]; then
			namespace="default"
		fi
	fi

	kubeconfig_dir="${XDG_CACHE_HOME:-${HOME}/.cache}/ihv"
	kubeconfig_path="${kubeconfig_dir}/kubectl-incluster.config"
	mkdir -p "${kubeconfig_dir}"

	# Materialize a small private kubeconfig in the cache dir so later kubectl calls in the same
	# shell can reuse the in-cluster service account without re-deriving the context each time.
	kubectl config set-cluster ihv-incluster \
		--server="https://${host}:${port}" \
		--certificate-authority="${ca_path}" \
		--embed-certs=true \
		--kubeconfig "${kubeconfig_path}" >/dev/null
	kubectl config set-credentials ihv-incluster \
		--token="$(<"${token_path}")" \
		--kubeconfig "${kubeconfig_path}" >/dev/null
	kubectl config set-context ihv-incluster \
		--cluster=ihv-incluster \
		--user=ihv-incluster \
		--namespace="${namespace}" \
		--kubeconfig "${kubeconfig_path}" >/dev/null
	kubectl config use-context ihv-incluster --kubeconfig "${kubeconfig_path}" >/dev/null
	export KUBECONFIG="${kubeconfig_path}"
	kubectl config current-context >/dev/null 2>&1
}
