#!/usr/bin/env bash
# Purpose: Reconcile the node review registry, script, and weekly CronJob.
# Usage: k8s/nodes/deploy_cluster_node_review.sh
# Inputs: Current kubectl context; checked-in node registry and review script.
# Side effects: Applies the review ConfigMap, CronJob, and reliability rules in nrp-thingsboard.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 "${repo_root}/k8s/nodes/cluster_node_exclusions.py" check
kubectl -n nrp-thingsboard create configmap ihv-cluster-node-review \
	--from-file="${repo_root}/k8s/config/cluster-node-exclusions.json" \
	--from-file="${repo_root}/k8s/nodes/cluster_node_exclusions.py" \
	--dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f "${repo_root}/k8s/monitoring/cluster-node-review.yaml"
kubectl apply -f "${repo_root}/k8s/monitoring/ihv-cronjob-alerts.yaml"
