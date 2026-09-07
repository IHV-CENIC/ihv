#!/usr/bin/env bash

# Purpose: List the repo-relative assets that make up the shared failure-logging package.
# Usage: Source this file and call failure_logging_asset_paths.
# Output: Writes one repository-relative path per line.
# Side effects: None.

failure_alert_asset_paths() {
	cat <<'EOF'
scripts/__init__.py
scripts/environment.py
scripts/json_helpers.py
scripts/time_helpers.py
scripts/k8s_service_account.py
scripts/k8s_failure_alert_audit.py
scripts/k8s_failure_alert_state.py
scripts/k8s_failure_alert_state_kubernetes.py
scripts/k8s_failure_alert_state_runtime.py
scripts/k8s_failure_alert_smtp.py
scripts/k8s_failure_alert_notification.py
scripts/k8s_failure_alert_delivery.py
scripts/k8s_failure_alert_webhook.py
scripts/send_k8s_failure_alert.py
scripts/prometheus_alert_contract.py
scripts/prometheus_alert_query.py
scripts/prometheus_alert_email_bridge.py
EOF
}

failure_logging_asset_paths() {
	cat <<'EOF'
scripts/__init__.py
scripts/json_helpers.py
scripts/failure_logging_path_common.sh
scripts/k8s_failure_log_capture.sh
scripts/failure_log_k8s_credentials.sh
scripts/failure_log_aws_upload.sh
scripts/persist_k8s_failure_logs.sh
scripts/failure_log_upload_settings.py
scripts/failure_log_upload.py
scripts/failure_log_python_commands.py
scripts/k8s_failure_bundle_artifacts.py
scripts/k8s_failure_capture.py
scripts/persist_k8s_failure_logs.py
EOF
	failure_alert_asset_paths | sed -e '/scripts\/__init__.py/d' -e '/scripts\/json_helpers.py/d'
	cat <<'EOF'
scripts/job_failure_logging_common.sh
scripts/run_kubectl_with_retry.sh
scripts/wrap_k8s_job_with_logging.sh
scripts/run_with_python_failure_logging.py
scripts/run_with_rclone_failure_logging.sh
EOF
}
