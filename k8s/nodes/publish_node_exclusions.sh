#!/usr/bin/env bash
# Purpose: Publish the committed registry and its consumer index to two dedicated claims.
# Usage: k8s/nodes/publish_node_exclusions.sh [--export NEW_FOLDER]
# Inputs: One revision of the registry, target manifests, reader image and publisher.
# Side effects: A bounded writer Pod per namespace, or only local files for --export.
# Exit: Nonzero on validation, publication or cleanup failure. Inspect the receipts in tmp.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"
python="$repo_root/.venv/bin/python"
if [[ ! -x "$python" ]]; then
	python=python3
fi
namespaces=(ihv-cenic nrp-thingsboard)
revision=$(git rev-parse --verify HEAD)
registry=k8s/config/cluster-node-exclusions.json
tools=(k8s/nodes/cluster_node_exclusions.py k8s/nodes/live_drift.py)
if [[ $# -eq 2 && $1 == --export ]]; then
	mkdir "$2"
	out=$(cd "$2" && pwd)
elif [[ $# -eq 0 ]]; then
	: "${NRP_CONTEXT:?Set the reviewed context}"
	mkdir -p tmp/tasks/dev/node-publish
	out=$(mktemp -d "$repo_root/tmp/tasks/dev/node-publish/XXXXXXXX")
	tools+=(k8s/nodes/{publish_registry,registry_files,region_rules}.py
		k8s/jobs/{reader_pod,job_evidence}.py
		common/io/{cluster_access,kubectl,nrp_preflight,redaction,subprocess_helpers}.py
		ingestion/odm/direct/batch_transfer_jobs.py)
else
	echo "usage: $0 [--export NEW_FOLDER]" >&2
	exit 2
fi
echo "Registry $revision. Evidence: $out"
tree=$(mktemp -d "$out/tree.XXXXXXXX")
trap 'rm -rf "$tree"' EXIT
targets_text=$(git show "$revision:$registry" |
	"$python" -c 'import json, sys; print("\n".join(json.load(sys.stdin)["targets"]))')
targets=()
while IFS= read -r target; do targets+=("$target"); done <<< "$targets_text"
inputs=("$registry" "${targets[@]}" "${tools[@]}")
git archive "$revision" -- "${inputs[@]}" | tar -x -C "$tree"
if ! git diff --quiet "$revision" -- "${inputs[@]}"; then
	echo "Warning: a registry input differs from HEAD. We publish HEAD." >&2
fi
cd "$tree"
export PYTHONPATH="$tree"
unset IHV_NODE_EXCLUSIONS_PATH
archive="$out/cluster-node-exclusions.json.gz"
gzip -n -c "$registry" > "$archive"
"$python" -m k8s.nodes.cluster_node_exclusions check --manifest "$archive"
"$python" -m k8s.nodes.live_drift index | gzip -n -c > "$out/cluster-node-consumers.json.gz"
if [[ $# -eq 0 ]]; then
	"$python" -m k8s.nodes.publish_registry "$out" "${namespaces[@]}"
fi
