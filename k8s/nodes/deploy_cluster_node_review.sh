#!/usr/bin/env bash
# Purpose: Publish the node exclusion registry, and reconcile the weekly review CronJob.
# Usage: k8s/nodes/deploy_cluster_node_review.sh
# Inputs: Current kubectl context; checked-in node registry and review script.
# Side effects: Publishes the registry (see publish_node_exclusions.sh), and applies the
#   review CronJob, the placement and coverage alerts, and the reliability rules in
#   nrp-thingsboard.
# Exit: Nonzero when the publish fails, or when kubectl fails to diff or apply a manifest.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${NRP_CONTEXT:?Set the reviewed context}"
cd "$repo_root"
revision=$(git rev-parse --verify HEAD)
review=k8s/monitoring/cluster-node-review.yaml
placement=k8s/monitoring/cluster-node-placement-alerts.yaml
coverage=k8s/monitoring/cluster-node-coverage-alerts.yaml
alerts=k8s/monitoring/ihv-cronjob-alerts.yaml
mkdir -p "$repo_root/tmp"
work=$(mktemp -d "$repo_root/tmp/node-review.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
cluster=(kubectl --context "$NRP_CONTEXT" --request-timeout=45s)
for path in "$review" "$placement" "$coverage" "$alerts"; do
	git show "$revision:$path" > "$work/${path##*/}"
	"${cluster[@]}" create --dry-run=client -f "$work/${path##*/}" -o json |
		python3 -m common.io.nrp_preflight
	"${cluster[@]}" apply --dry-run=server --warnings-as-errors -f "$work/${path##*/}"
done
[[ $(git rev-parse HEAD) == "$revision" ]]
"$repo_root/k8s/nodes/publish_node_exclusions.sh"
"${cluster[@]}" apply -f "$work/${review##*/}"
"${cluster[@]}" apply -f "$work/${placement##*/}"
"${cluster[@]}" apply -f "$work/${coverage##*/}"
rule_diff_status=0
"${cluster[@]}" diff -f "$work/${alerts##*/}" || rule_diff_status=$?
case "$rule_diff_status" in
0) ;;
1) "${cluster[@]}" apply -f "$work/${alerts##*/}" ;;
*) exit "$rule_diff_status" ;;
esac
