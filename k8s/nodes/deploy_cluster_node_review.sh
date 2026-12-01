#!/usr/bin/env bash
# Purpose: Reconcile the node review registry and weekly CronJob.
# Usage: k8s/nodes/deploy_cluster_node_review.sh
# Inputs: Current kubectl context; checked-in node registry and review script.
# Side effects: Applies the review ConfigMap, CronJob, and reliability rules in nrp-thingsboard.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 "${repo_root}/k8s/nodes/cluster_node_exclusions.py" check
registry_dir=$(mktemp -d)
trap 'rm -rf "$registry_dir"' EXIT
gzip -n -c "${repo_root}/k8s/config/cluster-node-exclusions.json" > "${registry_dir}/cluster-node-exclusions.json.gz"
kubectl -n nrp-thingsboard create configmap ihv-cluster-node-review-registry-gzip \
	--from-file="${registry_dir}/cluster-node-exclusions.json.gz" \
	--dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f "${repo_root}/k8s/monitoring/cluster-node-review.yaml"
alert_rules="${repo_root}/k8s/monitoring/ihv-cronjob-alerts.yaml"
rule_diff_status=0
kubectl diff -f "$alert_rules" || rule_diff_status=$?
case "$rule_diff_status" in
	0) ;;
	1) kubectl apply -f "$alert_rules" ;;
	*) exit "$rule_diff_status" ;;
esac
