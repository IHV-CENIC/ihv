#!/usr/bin/env bash
# Purpose: Publish the node exclusion registry to the ConfigMap that running Pods read.
# Usage: k8s/nodes/publish_node_exclusions.sh
# Inputs: Current kubectl context; k8s/config/cluster-node-exclusions.json.
# Side effects: Applies ConfigMap ihv-node-exclusions in each namespace below. Kubelet
#   replaces the mounted file in about a minute, and the next Job placement reads it.
# Exit: Nonzero when the registry is not valid or a manifest does not match it. Also
#   nonzero when the archive reaches 16 KiB, the limit of our ConfigMap file mounts.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# The namespaces whose Pods mount ConfigMap ihv-node-exclusions.
namespaces=(ihv-cenic nrp-thingsboard)
work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT
archive="${work_dir}/cluster-node-exclusions.json.gz"
gzip -n -c "${repo_root}/k8s/config/cluster-node-exclusions.json" > "$archive"
# Read the archive as a Pod reads it. The check also fails when a manifest does not match.
python3 "${repo_root}/k8s/nodes/cluster_node_exclusions.py" check --manifest "$archive"
size=$(wc -c < "$archive")
if (( size >= 16384 )); then
	echo "The node exclusion archive has ${size} bytes. Our ConfigMap file mounts stay below 16 KiB." >&2
	exit 1
fi
for namespace in "${namespaces[@]}"; do
	kubectl -n "$namespace" create configmap ihv-node-exclusions \
		--from-file="$archive" \
		--dry-run=client -o yaml | kubectl apply -f -
done
