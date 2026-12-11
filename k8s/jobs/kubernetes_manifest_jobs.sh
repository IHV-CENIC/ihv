#!/usr/bin/env bash

# Purpose: Apply staged or rendered Kubernetes manifests and manage ConfigMap and Job lifecycles.
# Usage: Source from any checkout script. Source manifest_rendering.sh first for rendered paths.
# Environment: PERSIST_FAILURE_LOGS=0 makes the archive-rejection apply mode a plain apply.
# Inputs/outputs: Reads manifest/template paths and writes Kubernetes resources through kubectl.
# Side effects: Creates or updates ConfigMaps/resources, deletes prior Jobs, and may wait for Job
#   completion.
# Exit behavior: Propagates rendering, kubectl, and required-wait failures; explicit skip waits
#   return successfully.
# Notes: Placeholder and Kaniko text generation belongs to manifest_rendering.sh. The library
#   finds wait_job.sh beside itself and the failure archive wrapper in its own checkout.

_IHV_KUBERNETES_MANIFEST_JOBS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# wait_for_k8s_job_completion waits for a Job via the shared helper.
# Args:
#   $1: job name
#   $2: namespace
#   $3: wait mode (required|skip)
wait_for_k8s_job_completion() {
	local job_name="$1"
	local namespace="$2"
	local wait_mode="${3:-required}"
	local wait_helper="${_IHV_KUBERNETES_MANIFEST_JOBS_DIR}/wait_job.sh"

	case "$wait_mode" in
		required)
			"${wait_helper}" "$job_name" "$namespace"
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

# apply_rendered_k8s_manifest renders a template to a temporary manifest, applies it, and cleans up.
# Args:
#   $1: template file path
#   $2: namespace
#   remaining args: alternating placeholder name and replacement value
apply_rendered_k8s_manifest() {
	local template_path="$1"
	local namespace="$2"
	shift 2

	local tmpdir manifest_path exit_code=0
	tmpdir="$(mktemp -d)"
	manifest_path="${tmpdir}/$(basename "${template_path}")"

	if render_placeholder_template "$template_path" "$@" >"${manifest_path}"; then
		apply_staged_k8s_manifest "${manifest_path}" "$namespace" || exit_code=$?
	else
		exit_code=$?
	fi

	rm -rf "$tmpdir"
	return "$exit_code"
}

# apply_file_configmap creates or updates one ConfigMap from caller-provided file arguments.
# Server-side apply avoids copying binary file payloads into kubectl's last-applied annotation,
# which has a 256 KiB limit below Kubernetes' ConfigMap object-size limit.
# Args:
#   $1: namespace
#   $2: ConfigMap name
#   remaining args: `kubectl create configmap` file flags such as `--from-file=...`
apply_file_configmap() {
	local namespace="$1"
	local configmap_name="$2"
	shift 2

	kubectl -n "$namespace" create configmap "$configmap_name" "$@" \
		--dry-run=client -o yaml | \
		kubectl -n "$namespace" apply --server-side --force-conflicts -f - >/dev/null
}

# create_rendered_k8s_manifest creates a rendered resource and rejects existing names.
# Args: template path, namespace, then alternating placeholder names and values.
create_rendered_k8s_manifest() {
	local template_path="$1"
	local namespace="$2"
	shift 2

	render_placeholder_template "$template_path" "$@" | kubectl -n "$namespace" create -f -
}

# delete_k8s_job_if_present removes one Job if it already exists.
# Args:
#   $1: namespace
#   $2: job name
delete_k8s_job_if_present() {
	local namespace="$1"
	local job_name="$2"

	kubectl -n "$namespace" delete job "$job_name" --ignore-not-found >/dev/null
}

# run_staged_k8s_job applies an already-rendered Job manifest and optionally waits.
# Args:
#   $1: rendered manifest path
#   $2: namespace
#   $3: job name
#   $4: wait mode (required|skip)
#   $5: apply mode (plain|archive-rejection, default plain). archive-rejection keeps the
#       output of a failed apply under the Job's failure-log prefix, because a rejected
#       apply leaves no Job for the regular collector to read. PERSIST_FAILURE_LOGS=0 or an
#       unusable archive runtime makes it a plain apply.
# Returns: 2 for an unknown apply mode, otherwise the apply or wait status.
run_staged_k8s_job() {
	local manifest_path="$1"
	local namespace="$2"
	local job_name="$3"
	local wait_mode="${4:-required}"
	local apply_mode="${5:-plain}"
	local repo_root="${_IHV_KUBERNETES_MANIFEST_JOBS_DIR}/../.." archive_python=""
	local archive_pythonpath="${repo_root}${PYTHONPATH:+:${PYTHONPATH}}"

	case "$apply_mode" in
		plain) ;;
		archive-rejection)
			if [[ "${PERSIST_FAILURE_LOGS:-1}" != "0" ]]; then
				if [[ -x "${repo_root}/.venv/bin/python" ]]; then
					archive_python="${repo_root}/.venv/bin/python"
				else
					archive_python="$(command -v python3 || true)"
				fi
				# Check archive setup before apply so no fallback can repeat a submitted request.
				if [[ -z "$archive_python" ]] || ! PYTHONPATH="$archive_pythonpath" "$archive_python" -c '
import tempfile
from k8s.failure_logging import run_with_python_failure_logging

with tempfile.TemporaryDirectory():
    pass
' >/dev/null 2>&1; then
					echo "The Job rejection archive is unavailable." >&2
					archive_python=""
				fi
			fi
			;;
		*)
			echo "Unknown apply mode for ${job_name}: ${apply_mode}" >&2
			return 2
			;;
	esac

	if [[ -n "$archive_python" ]]; then
		PYTHONPATH="$archive_pythonpath" \
			POD_NAMESPACE="$namespace" RESOURCE_TYPE=job RESOURCE_NAME="$job_name" \
			PERSIST_COMMAND_LOGS_ONLY=1 SEND_FAILURE_ALERTS=0 \
			PERSIST_LOG_MAX_BYTES=65536 PERSIST_HELPER_TIMEOUT_SECONDS=15 \
			PERSIST_LOG_REDACT_ENV="${PERSIST_LOG_REDACT_ENV:+${PERSIST_LOG_REDACT_ENV},}AWS_ACCESS_KEY_ID,AWS_SECRET_ACCESS_KEY,AWS_SESSION_TOKEN" \
			"$archive_python" -m k8s.failure_logging.run_with_python_failure_logging -- \
			kubectl -n "$namespace" apply -f "$manifest_path" || return $?
	else
		apply_staged_k8s_manifest "$manifest_path" "$namespace" || return $?
	fi
	wait_for_k8s_job_completion "$job_name" "$namespace" "$wait_mode" || return $?
}

# run_rendered_k8s_job renders a template into a temporary manifest, applies it, and waits.
# Args:
#   $1: template file path
#   $2: rendered manifest file name
#   $3: namespace
#   $4: job name
#   $5: wait mode (required|skip)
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
