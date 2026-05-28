#!/usr/bin/env bash

# Shared shell helpers used across the splat operator scripts.
#
# These functions centralize the behaviors that need to stay consistent across submit, verify,
# cleanup, and storage helpers, especially the bounded Kubernetes naming scheme introduced once
# real scene/run identifiers grew too long for Job names. They also own the fallback kubectl
# bootstrap path used inside notebook or Job containers that do not start with a usable
# kubeconfig on disk.

SPLAT_SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SPLAT_ROOT="$(cd "${SPLAT_SCRIPTS_DIR}/.." && pwd)"

# sanitize_k8s_name converts an arbitrary string into a Kubernetes-compatible-ish token.
# It lowercases and replaces invalid characters with '-'.
# Args:
#   $1: raw name
sanitize_k8s_name() {
	printf '%s' "$1" |
		tr '[:upper:]' '[:lower:]' |
		tr -c 'a-z0-9-' '-' |
		sed -e 's/^[-]\+//' -e 's/[-]\+$//'
}

# compact_k8s_token truncates a token to a max length and appends a checksum suffix if needed.
# Args:
#   $1: raw token
#   $2: max length
compact_k8s_token() {
	local raw="${1:-}"
	local max_len="${2:-0}"
	local token hash keep_len

	token="$(sanitize_k8s_name "$raw")"
	if [[ -z "$token" ]]; then
		echo "x"
		return 0
	fi
	if [[ "$max_len" -le 0 ]]; then
		echo "$token"
		return 0
	fi
	if [[ "${#token}" -le "$max_len" ]]; then
		echo "$token"
		return 0
	fi

	hash="$(printf '%s' "$token" | cksum | awk '{print $1}')"
	hash="${hash:0:8}"
	# Preserve a short checksum suffix when truncating so distinct long identifiers do not
	# collapse to the same Kubernetes token after sanitization.
	keep_len=$((max_len - ${#hash} - 1))
	if [[ "$keep_len" -lt 1 ]]; then
		keep_len=1
	fi
	token="${token:0:${keep_len}}"
	token="${token%-}"
	echo "${token}-${hash}"
}

# normalize_s3_prefix strips accidental leading slashes and enforces one trailing slash.
# Args:
#   $1: raw S3 prefix
normalize_s3_prefix() {
	local prefix="${1:-}"

	while [[ "${prefix}" == /* ]]; do
		prefix="${prefix#/}"
	done
	while [[ "${prefix}" == */ ]]; do
		prefix="${prefix%/}"
	done

	if [[ -n "${prefix}" ]]; then
		printf '%s/\n' "${prefix}"
	fi
}

# assign_k8s_scene_run_tokens creates bounded scene/run tokens that fit all job-name prefixes.
# It exports K8S_SCENE_TOKEN and K8S_RUN_TOKEN for reuse by submit/verify/cleanup helpers.
# Args:
#   $1: scene id
#   $2: run id
assign_k8s_scene_run_tokens() {
	local scene_id="$1"
	local run_id="$2"
	local pair_budget=49
	local min_scene_len=12
	local run_limit=20
	local max_run_len

	max_run_len=$((pair_budget - min_scene_len))
	if [[ "$run_limit" -gt "$max_run_len" ]]; then
		run_limit="$max_run_len"
	fi

	# Reserve a minimum scene budget first so extremely long run IDs do not consume the full name
	# budget and make every scene collapse to the same short prefix.
	K8S_RUN_TOKEN="$(compact_k8s_token "$run_id" "$run_limit")"
	K8S_SCENE_TOKEN="$(compact_k8s_token "$scene_id" "$((pair_budget - ${#K8S_RUN_TOKEN}))")"
	export K8S_SCENE_TOKEN K8S_RUN_TOKEN
}

# make_k8s_job_name composes a Kubernetes-safe Job name for a scene/run pair.
# Args:
#   $1: job prefix without trailing dash
#   $2: scene id
#   $3: run id
make_k8s_job_name() {
	local prefix="$1"
	local scene_id="$2"
	local run_id="$3"

	assign_k8s_scene_run_tokens "$scene_id" "$run_id"
	echo "${prefix}-${K8S_SCENE_TOKEN}-${K8S_RUN_TOKEN}"
}

# require validates that an environment variable is set and non-empty.
# Args:
#   $1: env var name
require() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		echo "Missing required env var: ${name}" >&2
		exit 2
	fi
}

# load_scene_config loads scene defaults exactly once.
# It is safe for callers to invoke this unconditionally near the top of a script.
load_scene_config() {
	if [[ -z "${SCENE_CONFIG_LOADED:-}" ]]; then
		# shellcheck source=./scene_env.sh
		source "${SPLAT_SCRIPTS_DIR}/scene_env.sh"
	fi
}

# load_storage_config loads storage defaults exactly once.
load_storage_config() {
	if [[ -z "${STORAGE_CONFIG_LOADED:-}" ]]; then
		# shellcheck source=./storage_env.sh
		source "${SPLAT_SCRIPTS_DIR}/storage_env.sh"
	fi
}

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
	# Without the service-account token bundle and service host, there is no safe fallback config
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

# escape_sed_replacement escapes replacement text for sed ``s|||`` expressions.
# Args:
#   $1: replacement text
escape_sed_replacement() {
	printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'
}

# render_placeholder_template substitutes ``__NAME__`` placeholders in a template file.
# Args:
#   $1: template file path
#   remaining args: alternating placeholder name and replacement value
render_placeholder_template() {
	local src="$1"
	shift

	if (( $# % 2 != 0 )); then
		echo "render_placeholder_template: expected placeholder/value pairs" >&2
		return 2
	fi

	local sed_args=()
	local key value escaped_value
	while (( $# > 0 )); do
		key="$1"
		value="$2"
		shift 2
		escaped_value="$(escape_sed_replacement "$value")"
		sed_args+=(-e "s|__${key}__|${escaped_value}|g")
	done

	sed "${sed_args[@]}" "$src"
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

# wait_for_k8s_job_completion waits for a Job via the shared helper, with an optional fallback.
# Args:
#   $1: job name
#   $2: namespace
#   $3: wait mode (required|fallback|skip)
wait_for_k8s_job_completion() {
	local job_name="$1"
	local namespace="$2"
	local wait_mode="${3:-required}"
	local wait_helper="${SPLAT_SCRIPTS_DIR}/wait_job.sh"
	# Prefer the splat-local wait helper, but fall back to the repo-level Job waiter so shared
	# scripts can still run when only one copy is present in a given image or checkout.
	if [[ ! -x "${wait_helper}" ]]; then
		wait_helper="${SPLAT_ROOT}/../scripts/wait_job.sh"
	fi

	case "$wait_mode" in
		required)
			"${wait_helper}" "$job_name" "$namespace"
			;;
		fallback)
			if [[ -x "${wait_helper}" ]]; then
				"${wait_helper}" "$job_name" "$namespace"
			else
				kubectl -n "${namespace}" wait --for=condition=complete --timeout=60s "job/${job_name}" || true
			fi
			;;
		skip)
			return 0
			;;
		*)
			echo "wait_for_k8s_job_completion: unsupported wait mode '${wait_mode}'" >&2
			return 2
			;;
	esac
}

# apply_staged_k8s_manifest applies an already-rendered manifest file in one namespace.
# Args:
#   $1: rendered manifest path
#   $2: namespace
apply_staged_k8s_manifest() {
	local manifest_path="$1"
	local namespace="$2"

	# This helper assumes rendering already happened, so every caller applies the exact staged file
	# it just inspected or wrote rather than re-deriving placeholders during apply.
	kubectl -n "$namespace" apply -f "${manifest_path}"
}

# run_staged_k8s_job applies an already-rendered Job manifest and optionally waits.
# Args:
#   $1: rendered manifest path
#   $2: namespace
#   $3: job name
#   $4: wait mode (required|fallback|skip)
run_staged_k8s_job() {
	local manifest_path="$1"
	local namespace="$2"
	local job_name="$3"
	local wait_mode="${4:-required}"

	# Keep apply and wait coupled here so wrapper scripts can share one path for direct submits,
	# optional waits, and render-only fallbacks that bypass this helper entirely.
	apply_staged_k8s_manifest "${manifest_path}" "${namespace}" || return $?
	wait_for_k8s_job_completion "$job_name" "$namespace" "$wait_mode" || return $?
}

# run_rendered_k8s_job renders a template into a temporary manifest, applies it, and waits.
# Args:
#   $1: template file path
#   $2: rendered manifest file name
#   $3: namespace
#   $4: job name
#   $5: wait mode (required|fallback|skip)
#   remaining args: alternating placeholder name and replacement value
run_rendered_k8s_job() {
	local template_path="$1"
	local manifest_name="$2"
	local namespace="$3"
	local job_name="$4"
	local wait_mode="$5"
	shift 5

	local tmpdir manifest_path exit_code=0
	tmpdir="$(mktemp -d)"
	manifest_path="${tmpdir}/${manifest_name}"

	# Keep the render/apply path two-phase so callers can preserve the render failure separately
	# from apply/wait failures while still cleaning up the temporary manifest directory.
	if render_placeholder_template "$template_path" "$@" >"${manifest_path}"; then
		run_staged_k8s_job "${manifest_path}" "$namespace" "$job_name" "$wait_mode" || exit_code=$?
	else
		exit_code=$?
	fi

	rm -rf "$tmpdir"
	return "$exit_code"
}
