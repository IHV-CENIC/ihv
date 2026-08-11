#!/usr/bin/env bash

# Purpose: Synchronize one Kubernetes Secret into a target namespace without server metadata.
# Usage: Source after kubectl_runtime.sh.
# Environment: The active kubectl context or in-cluster service account selects source access.
# Inputs/outputs: Reads a named source Secret and streams its sanitized YAML to the target.
# Side effects: Creates or updates the target-namespace Secret when namespaces differ.
# Exit behavior: Returns 2 for invalid arguments, unavailable kubectl/configuration, or a missing
#   source Secret; propagates kubectl and sed failures from the copy pipeline.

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
		# kubectl context or the synthesized in-cluster namespace from the runtime owner.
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
