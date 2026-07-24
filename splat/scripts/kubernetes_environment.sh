#!/usr/bin/env bash

# Purpose: Bootstrap kubectl, in-cluster authentication, Secret sync, and submit RBAC for splat.
# Usage: Source after scene_identity.sh so require() is available to storage Job preparation.
# Environment: KUBECTL_*, KUBERNETES_SERVICE*, and S3_SECRET_NAME configure runtime access.
# Notes: This file owns Kubernetes environment state; manifest rendering stays in common_manifest_jobs.sh.

# ensure_kubectl_binary makes kubectl available on PATH, downloading a local copy when the
# notebook image or shell environment did not bake it in.
# It is safe to call repeatedly.
ensure_kubectl_binary() {
	local kubectl_path kubectl_version kubectl_arch install_dir install_path download_url

	kubectl_path="$(type -P kubectl 2>/dev/null || true)"
	if [[ -n "${kubectl_path}" ]]; then
		return 0
	fi

	kubectl_version="${KUBECTL_VERSION:-v1.31.0}"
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

# ensure_secret_in_namespace copies a Secret from source namespace to target namespace when needed.
# Args:
#   $1: secret name
#   $2: target namespace
#   $3: source namespace (optional; defaults to current kubectl namespace)
ensure_secret_in_namespace() {
	local secret_name="$1"
	local target_namespace="$2"
	local source_namespace="${3:-}"

	if [[ -z "${secret_name}" || -z "${target_namespace}" ]]; then
		echo "ensure_secret_in_namespace: missing secret name or target namespace" >&2
		return 2
	fi

	if ! ensure_kubectl_binary; then
		echo "kubectl not found; cannot copy secret ${secret_name} from ${source_namespace:-unknown} to ${target_namespace}." >&2
		return 2
	fi

	if [[ -z "${source_namespace}" ]]; then
		# Resolve the source namespace late so callers can omit it and still inherit either the live
		# kubectl context or the synthesized in-cluster namespace from the shared helpers above.
		source_namespace="$(current_kubectl_namespace)"
	fi

	# Nothing to copy when both namespaces are the same; callers can treat this helper as an
	# idempotent "ensure present" operation regardless of namespace layout.
	if [[ "${source_namespace}" == "${target_namespace}" ]]; then
		return 0
	fi

	if ! ensure_kubectl_incluster_config; then
		echo "kubectl is not configured; cannot copy secret ${secret_name} from ${source_namespace} to ${target_namespace}." >&2
		return 2
	fi

	# Fail before streaming YAML when the source Secret is absent so callers get a direct message
	# instead of a later `kubectl apply` error against an empty manifest.
	if ! kubectl -n "${source_namespace}" get secret "${secret_name}" >/dev/null 2>&1; then
		echo "Missing secret '${secret_name}' in source namespace '${source_namespace}'." >&2
		return 2
	fi

	echo "Syncing secret '${secret_name}' from namespace '${source_namespace}' to '${target_namespace}'..." >&2
	# Strip server-assigned metadata before apply so the copied Secret can be recreated cleanly in
	# the target namespace even when it originated from a different cluster object version.
	kubectl -n "${source_namespace}" get secret "${secret_name}" -o yaml |
		sed -E \
			-e "s/^  namespace: .*/  namespace: ${target_namespace}/" \
			-e '/^  creationTimestamp: /d' \
			-e '/^  resourceVersion: /d' \
			-e '/^  uid: /d' \
			-e '/^  selfLink: /d' \
			-e '/^  managedFields:/,/^  [^ ]/d' |
		kubectl -n "${target_namespace}" apply -f - >/dev/null
}

# ensure_kubectl_auth_can_i checks whether kubectl auth allows one verb/resource pair.
# Args:
#   $1: verb
#   $2: resource
#   $3: namespace
#   $4: failure message to print when access is missing
ensure_kubectl_auth_can_i() {
	local verb="$1"
	local resource="$2"
	local namespace="$3"
	local failure_message="$4"
	local can_i

	can_i="$(kubectl auth can-i "$verb" "$resource" -n "$namespace" 2>/dev/null || true)"
	if [[ "$can_i" != "yes" ]]; then
		echo "$failure_message" >&2
		echo "  missing: kubectl auth can-i ${verb} ${resource} -n ${namespace}" >&2
		return 1
	fi
}

# ensure_nerfstudio_submit_permissions verifies the RBAC needed by submit_nerfstudio_job.sh.
# It fails fast with a profile/restart hint when the notebook pod is still running under the
# default JupyterHub service account.
ensure_nerfstudio_submit_permissions() {
	local namespace="$1"
	local secret_source_namespace="${2:-$namespace}"
	local failure_message="ERROR: Nerfstudio notebook permissions are missing. Stop the current JupyterHub server, respawn the Nerfstudio profile, and make sure notebooks/config.yaml and k8s/rbac/nerfstudio-notebook-access.yaml have been applied."
	local check verb resource check_namespace

	for check in \
		"get configmaps ${namespace}" \
		"create configmaps ${namespace}" \
		"patch configmaps ${namespace}" \
		"update configmaps ${namespace}" \
		"create jobs ${namespace}" \
		"delete jobs ${namespace}" \
		"get pods ${namespace}" \
		"get pods/log ${namespace}"
	do
		read -r verb resource check_namespace <<<"${check}"
		ensure_kubectl_auth_can_i "$verb" "$resource" "$check_namespace" "$failure_message" || return 1
	done

	# Secret-copy permissions are only needed when the submitter's source namespace differs from
	# the runtime namespace that will receive synchronized registry or S3 credentials.
	if [[ "$secret_source_namespace" != "$namespace" ]]; then
		for check in \
			"get secrets ${secret_source_namespace}" \
			"create secrets ${namespace}" \
			"patch secrets ${namespace}" \
			"update secrets ${namespace}"
		do
			read -r verb resource check_namespace <<<"${check}"
			ensure_kubectl_auth_can_i "$verb" "$resource" "$check_namespace" "$failure_message" || return 1
		done
	fi
}

# prepare_incluster_storage_job applies the shared bootstrap for in-cluster storage Job scripts.
# Args:
#   remaining args: required environment-variable names beyond K8S_NAMESPACE
prepare_incluster_storage_job() {
	local required_name

	# Keep the shared storage bootstrap opinionated about the default S3 Secret while still letting
	# callers override the source namespace when credentials live outside the runtime namespace.
	: "${S3_SECRET_NAME:=s3-credentials}"
	: "${SECRET_SOURCE_NAMESPACE:=$(current_kubectl_namespace)}"

	require K8S_NAMESPACE
	for required_name in "$@"; do
		require "$required_name"
	done

	# Best-effort kubeconfig bootstrap first so Secret sync can succeed from notebook or Job
	# containers that start without an existing kubectl context.
	ensure_kubectl_incluster_config >/dev/null 2>&1 || true
	ensure_secret_in_namespace "${S3_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"
	# Return the concrete run ID to the caller so later manifest rendering and object-storage paths
	# all derive from the same bootstrap-time identifier.
	printf '%s\n' "${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"
}
