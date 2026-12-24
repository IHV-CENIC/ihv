#!/usr/bin/env bash

# Purpose: List the repo-relative assets that make up the shared failure-logging package.
# Usage: Source this file and call failure_logging_asset_paths.
# Output: Writes one repository-relative path per line.
# Side effects: None.

failure_alert_asset_paths() {
	cat <<'EOF'
common/config/__init__.py
common/config/environment.py
common/io/json_helpers.py
common/io/prometheus.py
common/values/time_helpers.py
k8s/runtime/k8s_service_account.py
k8s/alerting/audit.py
k8s/alerting/state.py
k8s/alerting/state_kubernetes.py
k8s/alerting/state_runtime.py
k8s/alerting/smtp.py
k8s/alerting/threads.py
k8s/alerting/titles.py
k8s/alerting/notification.py
k8s/alerting/delivery.py
k8s/alerting/slack_blocks.py
k8s/alerting/webhook.py
k8s/alerting/send_failure_alert.py
k8s/alerting/monitor.py
k8s/alerting/send_digest.py
k8s/failure_logging/failure_log_upload_settings.py
k8s/failure_logging/failure_log_upload.py
k8s/failure_logging/k8s_failure_bundle_artifacts.py
k8s/failure_logging/k8s_failure_capture.py
k8s/monitoring/monitor_checks.py
k8s/monitoring/prometheus_alert_scope.py
k8s/monitoring/prometheus_alert_contract.py
k8s/monitoring/prometheus_alert_poll_state.py
k8s/monitoring/prometheus_alert_query.py
k8s/monitoring/prometheus_alert_history.py
k8s/monitoring/prometheus_alert_email_bridge.py
k8s/monitoring/prometheus_alert_digest.py
k8s/monitoring/prometheus_failure_targets.py
k8s/monitoring/prometheus_failure_archive.py
k8s/monitoring/prometheus_failure_capture.py
k8s/monitoring/prometheus_terminal_job_alerts.py
EOF
}

failure_logging_asset_paths() {
	cat <<'EOF'
common/io/json_helpers.py
k8s/failure_logging/failure_logging_path_common.sh
k8s/failure_logging/k8s_failure_log_capture.sh
k8s/runtime/k8s_secret_values.sh
k8s/failure_logging/failure_log_k8s_credentials.sh
k8s/failure_logging/failure_log_aws_upload.sh
k8s/failure_logging/persist_k8s_failure_logs.sh
k8s/failure_logging/failure_log_python_commands.py
k8s/failure_logging/persist_k8s_failure_logs.py
EOF
	failure_alert_asset_paths | sed '/common\/io\/json_helpers.py/d'
	cat <<'EOF'
k8s/failure_logging/job_failure_logging_common.sh
k8s/jobs/run_kubectl_with_retry.sh
k8s/failure_logging/wrap_k8s_job_with_logging.sh
k8s/failure_logging/run_with_python_failure_logging.py
k8s/failure_logging/run_with_rclone_failure_logging.sh
EOF
}
