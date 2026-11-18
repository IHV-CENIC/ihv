#!/usr/bin/env bash

# Purpose: Validate the Kubernetes RBAC required by the standalone Nerfstudio submit flow.
# Usage: Source after kubectl_runtime.sh and call ensure_kubectl_binary before validation.
# Environment: The active kubectl identity and requested runtime/source namespaces select checks.
# Inputs/outputs: Queries kubectl auth for required resource verbs and prints actionable failures.
# Side effects: Performs read-only Kubernetes authorization reviews.
# Exit behavior: Returns 1 when any required permission is absent and 0 when every check passes.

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
	local failure_message="ERROR: Nerfstudio notebook permissions are missing. Stop the current JupyterHub server, respawn the Nerfstudio profile, and make sure notebooks/k8s/config.yaml and k8s/rbac/nerfstudio-notebook-access.yaml have been applied."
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
