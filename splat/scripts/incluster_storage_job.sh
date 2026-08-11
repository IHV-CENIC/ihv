#!/usr/bin/env bash

# Purpose: Prepare common namespace, credential, and run-ID state for in-cluster storage Jobs.
# Usage: Source after scene_identity.sh, kubectl_runtime.sh, and kubernetes_secret_sync.sh.
# Environment: K8S_NAMESPACE, S3_SECRET_NAME, SECRET_SOURCE_NAMESPACE, and RUN_ID select state.
# Inputs/outputs: Accepts additional required environment-variable names and prints one run ID.
# Side effects: Best-effort bootstraps in-cluster kubectl and synchronizes the configured S3 Secret.
# Exit behavior: Propagates required-value and Secret synchronization failures; returns 0 after
#   printing the caller-supplied or timestamp-derived run ID.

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
