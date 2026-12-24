#!/usr/bin/env bash
# Purpose: Publish the node exclusion registry to the ConfigMap that running Pods read.
# Usage: k8s/nodes/publish_node_exclusions.sh
# Inputs: Current kubectl context; k8s/config/cluster-node-exclusions.json, its targets, and the
#   two tools that read them, as HEAD holds them. The uncommitted edit of another session stays
#   out, and a working file that differs from HEAD gets a warning.
# Side effects: Applies ConfigMap ihv-node-exclusions in each namespace below. It holds the
#   registry and the index of its live consumers, which the weekly drift report reads. Kubelet
#   replaces the mounted files in about a minute, and the next Job placement reads them.
# Exit: Nonzero when the registry is not valid, a manifest does not match it, or a hostname
#   list matches no profile. Also nonzero when an archive reaches 16 KiB, the limit of our
#   ConfigMap file mounts.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# The namespaces whose Pods mount ConfigMap ihv-node-exclusions.
namespaces=(ihv-cenic nrp-thingsboard)
work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT
registry=k8s/config/cluster-node-exclusions.json
tools=(k8s/nodes/cluster_node_exclusions.py k8s/nodes/live_drift.py)
# Copy from HEAD the registry, the manifests that it renders, and the two tools that read them.
# Each tool reads the registry and the manifests below its own checkout, so the check and the
# index read this copy, with the code of HEAD.
targets_text=$(git -C "$repo_root" show "HEAD:${registry}" |
	python3 -c 'import json, sys; print("\n".join(json.load(sys.stdin)["targets"]))')
targets=()
while IFS= read -r target; do targets+=("$target"); done <<<"$targets_text"
tree="${work_dir}/tree"
mkdir "$tree"
git -C "$repo_root" archive HEAD -- "$registry" "${targets[@]}" "${tools[@]}" | tar -x -C "$tree"
if ! git -C "$repo_root" diff --quiet HEAD -- "$registry" "${targets[@]}" "${tools[@]}"; then
	echo "Warning: the working registry, a manifest that it renders, or one of its tools" \
		"differs from HEAD. We publish HEAD." >&2
fi
archive="${work_dir}/cluster-node-exclusions.json.gz"
gzip -n -c "${tree}/${registry}" > "$archive"
# Read the archive as a Pod reads it. The check also fails when a manifest does not match.
python3 "${tree}/k8s/nodes/cluster_node_exclusions.py" check --manifest "$archive"
consumers="${work_dir}/cluster-node-consumers.json.gz"
# The index module imports the k8s package, so it runs from the top of the copy.
(cd "$tree" && python3 -m k8s.nodes.live_drift index) | gzip -n -c > "$consumers"
for file in "$archive" "$consumers"; do
	size=$(wc -c < "$file")
	if (( size >= 16384 )); then
		echo "${file##*/} has ${size} bytes. Our ConfigMap file mounts stay below 16 KiB." >&2
		exit 1
	fi
done
for namespace in "${namespaces[@]}"; do
	kubectl -n "$namespace" create configmap ihv-node-exclusions \
		--from-file="$archive" --from-file="$consumers" \
		--dry-run=client -o yaml | kubectl apply -f -
done
