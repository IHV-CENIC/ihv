#!/usr/bin/env bash
# Purpose: Publish the node exclusion registry, and reconcile the weekly review CronJob.
# Usage: k8s/nodes/deploy_cluster_node_review.sh
# Inputs: Current kubectl context; checked-in node registry and review script.
# Side effects: Publishes the registry (see publish_node_exclusions.sh), and applies the
#   review CronJob, the placement alert, and the reliability rules in nrp-thingsboard.
# Exit: Nonzero when the publish fails, or when kubectl fails to diff or apply a manifest.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
"${repo_root}/k8s/nodes/publish_node_exclusions.sh"
kubectl apply -f "${repo_root}/k8s/monitoring/cluster-node-review.yaml"
# The placement alert reads the same registry. Applying it restarts nothing.
kubectl apply -f "${repo_root}/k8s/monitoring/cluster-node-placement-alerts.yaml"
alert_rules="${repo_root}/k8s/monitoring/ihv-cronjob-alerts.yaml"
rule_diff_status=0
kubectl diff -f "$alert_rules" || rule_diff_status=$?
case "$rule_diff_status" in
	0) ;;
	1) kubectl apply -f "$alert_rules" ;;
	*) exit "$rule_diff_status" ;;
esac
