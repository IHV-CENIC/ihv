# Retired diagnostic scripts, 2026-12-10

Each of these scripts made one finished change or check. No other incident record describes
them. Commit `4c176d03` holds each one. Most of them read inputs from `tmp/` folders that are
no longer kept.

## Slack failure alerts

The [changelog](../../../CHANGELOG.md) records the Slack failure and recovery alerts on
September 8. `k8s/diagnostics/slack/deploy.py` moved the existing CronJobs that use the failure
runtime to the image with Slack delivery. It changed only their image and Slack references.
`k8s/diagnostics/slack/validate.py` ran a Slack-only pair of alert transitions in a disposable
Job with its own state. It imported a module that no longer exists.

## Failure-logging runtime image

`k8s/diagnostics/logging_runtime/inventory.py` listed the workloads that mounted the
`k8s-failure-logging-scripts` and `ihv-prometheus-alert-email-scripts` ConfigMaps.
`prepare_live.py` and `apply_live.py` moved those CronJobs to the `ihv-failure-runtime` image.
They also ran six `failure-image-check-` smoke Jobs and saved the logs. Then
`remove_configmaps.py` removed seven code ConfigMaps. It stopped if a live workload still
mounted one. It saved a copy of each one in `tmp/task-logging-runtime/`, and those copies are
no longer kept:

- `k8s-failure-logging-scripts` in `ihv-cenic`
- `ihv-prometheus-alert-email-scripts`, `influx-bridge-script`, `influx-metadata-snapshot`,
  `influx-restore-drill`, `influx-standby-reconcile`, and `influx-watchdog` in
  `nrp-thingsboard`

Images now ship code, and ConfigMaps hold parameters only.

## RAK sensor credential

`k8s/diagnostics/promtool/rotate-inactive-rak.py` replaced the ThingsBoard credential of the
undeployed RAK12027 seismic sensor. It required that no consumer used that device, and it did
not change the producer configuration.

## Failure-logging checks

`k8s/diagnostics/failure_logging/preview_live.py` ran the retention preview of
`k8s.failure_logging.failure_log_maintenance` with the namespace S3 credentials. The
[failure-logging guide](../../FAILURE_LOGGING_IMPLEMENTATION.md) documents that command.
`k8s/diagnostics/failure_logging/smoke_https.py` sent alert transitions to a local HTTPS
receiver. `tests/k8s/failure_logging/test_failure_alert_webhook.py` covers webhook delivery.
