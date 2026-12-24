# S3-Backed Kubernetes Failure Logging Implementation

## Summary

This failure logging infrastructure serves Kubernetes CronJobs and Jobs. It captures diagnostic
information when a job fails, uploads it to S3 under a structured naming convention, and sends
SMTP alerts when the optional alert Secret is mounted. The checked-in wrappers are split by
image family so Bash/kubectl, Python-only, and rclone-based jobs each use the smallest runtime
surface that can capture and upload diagnostics.

The SMTP helper now stores per-workload alert state and sends failure email only on an
OK/unknown-to-failing transition. Wrapper success paths also call the helper so state can move
back to OK; set `SEND_RECOVERY_ALERTS=1` when a workload should send a recovery email on that
failing-to-OK transition. The default `file` backend requires `FAILURE_ALERT_STATE_FILE` to
point at a persistent writable mount for cross-run dedupe; its default `/tmp` path is
pod-local. Python-wrapped CronJobs can instead select the `kubernetes-annotation` backend and
give alerts a stable `ALERT_RESOURCE_*` identity while retaining the concrete `RESOURCE_*`
target for diagnostic capture.

## Components

### 1. Wrapper Script: `k8s/failure_logging/wrap_k8s_job_with_logging.sh`

A reusable wrapper script that:

- Resolves the current Job through one bounded lookup or retains the supplied pod target
- Runs the actual job command
- Captures exit status
- Collects kubectl diagnostics for that target
- Uploads failure bundle to S3
- Invokes the shared SMTP alert helper when alert configuration is available
- Exits with original command's exit code

The Bash wrapper directly sources `job_failure_logging_common.sh`; that paired helper is a
required entry in the failure runtime image, so a partial mount now fails during startup
instead of reaching an undefined job-resolution function later. The common helper owns the
paired `persist_k8s_failure_logs.sh` path, so all Bash callers use the colocated persistence
entrypoint rather than accepting a helper-path override. Pod-owner discovery is a single
fail-soft kubectl request bounded by `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`; a failed or
unavailable API falls back to the supplied pod target. The wrapper gives each command a unique
portable stderr file and removes it on exit after alert composition.

The kubectl capture of a Deployment or StatefulSet target needs these reads in the Job's Role:

- `get`, `list`, and `watch` on the target kind
- `list` on its ReplicaSets or ControllerRevisions
- `get` and `list` on Pods, and `get` on `pods/log`
- `list` on events

Without them, the bundle holds `Forbidden` lines instead of the Pod state and logs.
`tests/k8s/failure_logging/test_restart_sender_capture_roles.py` requires these reads for each
restart sender that uses this wrapper.

**Usage:**

```bash
/k8s/failure_logging/wrap_k8s_job_with_logging.sh sh -lc 'your-command-here'
```

Python-only jobs use `k8s/failure_logging/run_with_python_failure_logging.py` with
`k8s.failure_logging.persist_k8s_failure_logs`,
`k8s.failure_logging.failure_log_upload_settings`, and
`k8s.failure_logging.failure_log_upload`, which capture through the Kubernetes API, resolve
destination and prefix policy, and upload with direct path-style SigV4 requests. Rclone/sync
jobs use `k8s/failure_logging/run_with_rclone_failure_logging.sh`, which mirrors command output
and uploads with the container's existing `rclone` binary. All wrapper families share the same
failure reason, object-prefix slug rules, and optional SMTP alert helper. In a workload, they
resolve the target namespace from the Downward-API `POD_NAMESPACE`; manual operator runs may
set `K8S_NAMESPACE` instead. The former generic `NAMESPACE` alias is not supported.

When the Pod receives `SIGTERM`, for example at a Job deadline, the rclone wrapper sends
`SIGTERM` to the command. It waits up to `FAILURE_LOG_TERM_GRACE_SECONDS` (default 10 seconds,
at most 5 digits) for the command to stop. If the command still runs, the wrapper sends
`SIGKILL`. It gives the output readers 2 more seconds, uploads the captured log, and exits with
status 143, or 130 after `SIGINT`. It ignores later signals, so it uploads and alerts one time.

The wrapper must be the container's main process, because Kubernetes sends `SIGTERM` only to
that process. The grace, the 2 seconds, the upload, and the alert must fit in the Pod's
`terminationGracePeriodSeconds` (default 30 seconds). The wrapper stops an upload that runs
longer than `FAILURE_LOG_UPLOAD_LIMIT_SECONDS` (default 30 seconds, at most 5 digits) and
prints a warning. The wrapper starts the command in the background, so the command starts with
`SIGINT` and `SIGQUIT` ignored. Stop it with `SIGTERM`. After the first signal, the upload and
the alert start with `SIGTERM` and `SIGINT` ignored.

The Python wrapper uses the same limits. It runs the command in its own process group, forwards
the first `SIGTERM` or `SIGINT` to the command unless it is ignored, and keeps the command's
own exit status. It kills the process group if the command still runs after
`FAILURE_LOG_TERM_GRACE_SECONDS`. After a signal, if a child keeps the output open for 2
seconds after the command exits, the wrapper kills the group and waits 2 more seconds for the
output readers. A child that left the group can still hold a pipe. That stream then keeps the
output read so far, or nothing with `PERSIST_LOG_MAX_BYTES`. A forwarded `SIGINT` reaches the
command but not its children.

After a signal the wrapper persists the log even if the command exits 0, and
`wrapped-command.env` records `received_signal`. A later signal does not stop the persistence.
The grace, up to 4 seconds for the output, and the persistence must fit in
`terminationGracePeriodSeconds`. Set `PERSIST_HELPER_TIMEOUT_SECONDS` to limit the persistence.

Both wrappers upload with `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. By default the
command also gets these keys. Set `FAILURE_LOG_HIDE_S3_KEYS=1` when the command uses no S3. The
wrapper then removes the two keys from the command's environment only. A process with the same
user can still read the wrapper's environment. The flag prevents accidental use of the keys,
but it does not isolate them.

### 2. Runtime image

The native builder stages the files from `k8s/failure_logging/failure_logging_asset_paths.sh`.
The list does not follow imports. When a module gets a new first-party import, add that file to
the list. `tests/k8s/failure_logging/test_failure_runtime_inventory.py` fails and names the
missing file. Build the `failure-runtime` component after changing a file on that list. Pin the
published digest in the workload. The image provides the same package to development and
production.

### 3. Documentation

The operator guide for this infrastructure. It covers the components, usage examples, the
environment variable reference, the required Secrets, and troubleshooting.

## Covered CronJobs

These CronJobs include failure logging:

1. **storage/k8s/s3-to-cephfs-cronjob.yaml** - Nightly S3 to CephFS sync
2. **notebooks/k8s/jhub-hub-restart.yaml** - Bi-daily JupyterHub hub restart
3. **ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml** - Nightly media sorting job
4. **ingestion/deploy/dagster/k8s/dagster-restart.yaml** - Bi-daily Dagster webserver/daemon
   restart
5. **map/k8s/stac-api-restart.yaml** - Bi-daily STAC API restart

## S3 Log Structure

Failure logs are uploaded to:

```text
s3://ihv-cenic/_logs/<resource-type>/<namespace>/<resource-name>/<timestamp>/
```

Each failure bundle includes:

- resource-specific `*-describe.txt` outputs
- `rollout-status.txt` for deployment/statefulset targets
- `pods.txt` plus current and previous logs for each init and regular container in `*-logs.txt`
  and `*-previous-logs.txt` files
- `metadata.txt` - Resource metadata and failure context

## Environment Variables

| Variable                                  | Default                                 | Description                                     |
| ----------------------------------------- | --------------------------------------- | ----------------------------------------------- |
| `PERSIST_FAILURE_LOGS`                    | `1`                                     | Set to `0` to disable                           |
| `SEND_FAILURE_ALERTS`                     | `1`                                     | Set to `0` to disable SMTP alerts               |
| `FAILURE_ALERT_NOTIFICATIONS_ENABLED`     | `1`                                     | Set to `0` to update state without sending SMTP |
| `SEND_RECOVERY_ALERTS`                    | `0`                                     | Set to `1` for recovery mail                    |
| `FAILURE_ALERT_STATE_BACKEND`             | `file`                                  | `file` or `kubernetes-annotation`               |
| `FAILURE_ALERT_STATE_FILE`                | `/tmp/ihv-k8s-failure-alert-state.json` | JSON alert-dedupe state file                    |
| `FAILURE_ALERT_AUDIT_REQUIRED`            | `0`                                     | Fail before SMTP when audit is not configured   |
| `FAILURE_ALERT_AUDIT_URL`                 | unset                                   | Authenticated alert-delivery event endpoint     |
| `FAILURE_ALERT_AUDIT_TOKEN`               | unset                                   | Bearer token for the delivery event archive     |
| `FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS`     | `5`                                     | Per-attempt audit HTTP timeout                  |
| `FAILURE_ALERT_AUDIT_ATTEMPTS`            | `2`                                     | Prepared and accepted write attempt count       |
| `FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS` | `1`                                     | Delay between audit attempts                    |
| `LOG_S3_BUCKET`                           | `ihv-cenic`                             | S3 bucket                                       |
| `LOG_S3_PREFIX`                           | `_logs`                                 | S3 prefix                                       |
| `LOG_S3_ENDPOINT_URL`                     | `https://s3-west.nrp-nautilus.io`       | Map from the S3 Secret key                      |
| `RESOURCE_TYPE`                           | `job`/`pod`                             | Target resource type                            |
| `RESOURCE_NAME`                           | (derived from pod)                      | Target resource name                            |
| `ALERT_RESOURCE_TYPE`                     | `RESOURCE_TYPE`                         | Python-wrapper alert identity                   |
| `ALERT_RESOURCE_NAME`                     | `RESOURCE_NAME`                         | Stable Python-wrapper alert name                |
| `ALERT_RESOURCE_NAMESPACE`                | capture namespace                       | Alert identity namespace                        |
| `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`      | `5s`                                    | Pod-owner lookup timeout                        |
| `KUBECTL_RETRY_ATTEMPTS`                  | `6`                                     | Direct kubectl attempt limit                    |
| `KUBECTL_RETRY_DELAY_SECONDS`             | `10`                                    | Seconds between kubectl attempts                |
| `KUBECTL_REQUEST_TIMEOUT`                 | `30s`                                   | Direct kubectl attempt timeout                  |

## Required Secrets

Jobs need access to S3 credentials via a Kubernetes Secret:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: s3-credentials
  namespace: ihv-cenic
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: your-access-key
  AWS_SECRET_ACCESS_KEY: your-secret-key
  S3_ENDPOINT_URL: https://s3-west.nrp-nautilus.io
```

Jobs that should send SMTP alerts also mount `jhub-hub-restart-email` with `optional: true`.
That Secret supplies `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`,
`SMTP_PASSWORD`, `SMTP_FROM`, `ALERT_EMAIL_TO`, and the migration-time
`FAILURE_ALERT_NOTIFICATIONS_ENABLED` switch. Setting the switch to `0` differs from
`SEND_FAILURE_ALERTS=0`: wrappers still invoke the transition owner and persist state, but no
legacy email is sent.

The two enabled notification owners also require `FAILURE_ALERT_AUDIT_URL` and
`FAILURE_ALERT_AUDIT_TOKEN`. The shared sender refuses every SMTP delivery when that audit
transport is absent, even if a future owner enables notifications without setting the explicit
required flag. It writes a UUID-keyed `prepared` event before SMTP and updates that same
durable PostgreSQL row to `smtp-accepted` afterward. Accepted updates remain in the
transition-state outbox until the archive confirms them. Audit payloads retain message
identity, routing, subject, and transition metadata without credentials or message bodies.

The ThingsBoard/InfluxDB Prometheus bridge uses the shared failure runtime image in
`nrp-thingsboard` and mirrors those SMTP values into `ihv-prometheus-email-smtp`. Its logical
`prometheus-alert` identities use `--state-owner-*` arguments so each alert series retains
independent transition state on the single `ihv-prometheus-alert-email` CronJob annotation.
`prometheus_alert_contract.py` owns pure series identity, filtering, severity routing,
prior-state selection, and operator reasons. It selects only critical series for immediate
messages. `prometheus_alert_scope.py` reads the alert scope once for each run as one
`AlertScope` value. `prometheus_alert_query.py` owns the scoped PromQL/rule transport, parsing,
annotation enrichment, and bounded retries. `prometheus_alert_email_bridge.py` retains SMTP,
outage, and CLI orchestration. `prometheus_alert_poll_state.py` keeps the consecutive-failure
and recovery-confirmation counts. `prometheus_alert_digest.py` and
`k8s/alerting/send_digest.py` send the other series in one audited digest every four hours.
`prometheus_alert_history.py` reads the alert history for that digest. The failure runtime
image includes all of these owners.

The Prometheus bridge, Mac external cluster monitor, and local archive watchdog route their
explicit delivery-test commands through `send_delivery_validation_pair` in
`k8s/alerting/monitor.py`. That owner forces a temporary file state backend, enables the
intentional failure and recovery notifications, and restores the prior environment afterward,
so validation cannot touch production transition state or inherit steady-state notification
suppression.

Failure-log wrappers map the `s3-credentials` Secret's `S3_ENDPOINT_URL` key directly to
`LOG_S3_ENDPOINT_URL`; they do not inherit the generic S3 endpoint setting as a fallback.

## Deployment Steps

1. Get the `failure-runtime` image receipt from [GitLab CI](README.md#review-image-pipeline).
   Set `FAILURE_RUNTIME_IMAGE` to the receipt's `immutable_image`.

2. Update every shared runtime image reference with the published image reference. Every
   managed consumer, including each failure-alert sender, uses one digest. Before the update,
   qualify the new digest with probe Pods that send no message:

   ```bash
   python3 -m k8s.failure_logging.qualify_runtime run --image "$FAILURE_RUNTIME_IMAGE" \
     --out tmp/tasks/<task>/qualify-runtime
   ```

   The command runs the Python and rclone wrappers of the new image around a probe that waits
   for TERM. It deletes each probe as a Job deadline does, and reads each failure bundle back
   from S3. Then it runs two copies of committed consumers with the new image: the Bash wrapper
   Job `failure-log-validation-restart`, whose command fails with 29, and the CronJob
   `ihv-failed-job-archive`. The Bash copy keeps its sender on with each channel off, and its
   bundle must hold `metadata.txt`, `job-logs.txt`, and `pods.txt`. The command deletes the
   Bash copy after its checks, before `KubeJobFailed` fires. It exits 0 when each sender and
   consumer passes, and `summary.json` lists each failed check. Only an image built since
   December 24 holds the probe command. `--validate-delivery` keeps the channels of the Bash
   Job, so its failure sends a real email and Slack message. Use it only on request. Then set
   `QUALIFIED_RUNTIME_IMAGE` in `tests/k8s/images/test_failure_runtime_images.py` to the new
   digest. The MCP repository pins its two restart senders and its test digest separately.

   ```bash
   python3 -m dev.tools.image_pins update "$FAILURE_RUNTIME_IMAGE"
   ```

   Add `--dry-run` to list each change without writing files. The command changes only the
   image values, so volume names, init order, comments, and formatting stay. It rejects an
   image without a full digest and exits 1 when no reference matches.
   `tests/k8s/images/test_failure_runtime_images.py` counts the references, so a missed
   consumer fails the suite.

   Commit the update, and then apply the affected workload manifests from that commit:

   ```bash
   python3 -m k8s.images.apply_image_pin "$FAILURE_RUNTIME_IMAGE"
   python3 -m k8s.images.apply_image_pin "$FAILURE_RUNTIME_IMAGE" --apply
   ```

   The first command only reports. Each CronJob and Deployment gets one `kubectl diff`. The
   command applies an object only when the diff shows the new image, the `generation` counter,
   and the `nrp.ai/username` last-writer annotation and nothing else. It holds each other
   object and shows its other changed lines. Add `--allow REGEX` for a changed line that the
   commit also makes, such as a new subject label. A StatefulSet is held without a diff, and
   Jobs and templates are skipped. `--repo ../mcp` does the same for the MCP repository. The
   sorter CronJob comes from a template, so set its image with `kubectl set image`.

   To stage the rollout, apply one CronJob first and watch its first scheduled run of the new
   image. Then apply the rest. Pick a CronJob that runs within the 48-hour timeout of the
   watch:

   ```bash
   python3 -m k8s.images.apply_image_pin "$FAILURE_RUNTIME_IMAGE" --apply \
     --only ihv-cenic/NAME --applied stage-1.json &&
     caffeinate -i python3 -m k8s.jobs.watch_first_runs --applied stage-1.json --out stage-1 &&
     python3 -m k8s.images.apply_image_pin "$FAILURE_RUNTIME_IMAGE" --apply \
       --applied stage-2.json
   ```

   `--only` skips each other object as `later`. The watch skips a run whose Pod template does
   not name the new image. It saves the logs and events of each first run. It exits 0 only when
   a run succeeded and none failed, so a failed first stage stops the chain.

   This init container copies the package to an `emptyDir` volume before other init containers
   and application containers start. Application mounts stay read-only. To migrate an existing
   source volume, remove its `configMap` field when we set `emptyDir`. The sorter patch
   includes `configMap: null` for this transition.

3. Check the init container logs and a completed workload. Compare the installed source hash
   with the repository file. Remove the old source ConfigMaps only after all active Pods have
   stopped using them. Keep a workload and ConfigMap export for rollback.

The image contains the files from `failure_logging_asset_paths` and the archive deadman. Image
builds compile the Python files and check their imports.

## Monitoring

### Pair runtime and archive settings

A sender runtime update needs both archive settings in the sender container. Reference
`SENSOR_INGESTION_TOKEN` from `map-sensor-ingestion-runtime` in `ihv-cenic`. Use
`ihv-chirpstack-archive-deadman-token` in `nrp-thingsboard`. Keep each notification switch,
transition annotation and pending outbox unchanged during a runtime update.

The sorter stages the complete alert package from the shared runtime. Its wrapper starts in
`/scripts` with `PYTHONPATH=/scripts`, so alert imports select that package. The child command
adds `/work/repo` for sorter application imports. Copying only the rclone wrapper does not
update the sender package baked into the sorter image.

The local archive watchdog uses its existing heartbeat credential for the public archive
endpoint. Its deployer keeps routine SMTP notifications disabled. The external monitor has its
own archive configuration. Audit installed code and settings before updating either host
installation. Qualify the Prometheus owner separately from shell wrappers.

Use isolated failure and recovery controls before a production rollout. Verify SMTP acceptance
and archive readback for both transitions. Check accepted-outbox retry without another SMTP
send. Local fixture results do not establish production SMTP or archive availability.

### Email threads

Each alert identity keeps its messages in one email conversation. `k8s/alerting/threads.py`
holds the rules, and `k8s/alerting/delivery.py` applies them.

- A subject has no status word. It starts with labels: the severity, `[IHV]`, and the source,
  such as `[CRITICAL][IHV][Prometheus]`. `ALERT_EMAIL_SUBJECT_PREFIX` sets the labels after the
  severity, and its default is `[IHV][<namespace>]`. A readable title from
  `k8s/alerting/titles.py` follows, such as `Job - Demo Job` for `job/demo-job`. A Prometheus
  series keeps its label values exact in parentheses, but not its UIDs.
- The first body line gives the status in words, for example
  `Failed with exit code 7: Job - Demo Job` or `Recovered: Job - Demo Job`. The `Target` line
  keeps the exact `job/demo-job`.
- A critical alert opens a thread with a subject unique to its first message. The subject ends
  with that time, for example `[CRITICAL][IHV][ihv-cenic] Job - Demo Job [Dec 22 13:05 PST]`.
  Two incidents never share a subject. An open incident keeps its stored subject after a sender
  changes the subject format.
- A recovery, and a failure less than 24 hours after a recovery, use the same subject. They
  reply to the last message with `In-Reply-To` and `References`.
- A failure 24 hours or more after the last recovery opens a new thread.
- A warning message keeps one generic subject, and each message continues the same thread. The
  Prometheus warning digest uses the subject `[WARNING][IHV][Prometheus] Alert Digest`. Its
  first body line gives the window time and the series count. When the generic subject changes,
  the next warning opens a new thread with the new subject.
- The notification text of a Slack post gives the same labels and title, without the time, and
  then the first body line, such as `Failed: CronJob - Example`.

All transition messages are critical. The digest sets the `warning` severity on its
`AlertMessageContext`. The thread is stored in the `thread` field of the transition record: the
subject and the first and last Message-ID. A status update keeps the field. A record without a
thread, such as one written before this change, opens a new thread.

### Dashboard webhook alerts

Set `FAILURE_ALERT_WEBHOOK_URL` to an HTTPS endpoint that accepts JSON with a 2xx response. Set
`FAILURE_ALERT_WEBHOOK_TOKEN` when the receiver requires a bearer token.
`FAILURE_ALERT_WEBHOOK_TIMEOUT_SECONDS` defaults to 5 and accepts values from 1 through 30.
Redirects are rejected. Payloads contain workload identity, status, notification kind, UTC
observation time, reason, exit code, and pod name. They omit captured stderr and credentials.

The webhook keeps separate transition state under the existing persistent state backend. SMTP
configuration and `FAILURE_ALERT_NOTIFICATIONS_ENABLED` control only email delivery.
`SEND_RECOVERY_ALERTS` controls recovery delivery for both channels. The wrapper switch
`SEND_FAILURE_ALERTS=0` disables the sender and thus both channels.

A failed webhook request leaves its last accepted state unchanged. A later observation can
retry while that transition still applies. Transport errors do not stop SMTP delivery. Delivery
can repeat after an ambiguous response or a failed state write. The receiver must tolerate
duplicates. Webhook delivery does not use the SMTP audit archive.

### Slack alerts

Set `SLACK_WEBHOOK_URL` through the `ihv-failure-slack` Kubernetes Secret in each workload
namespace. The incoming webhook fixes the destination workspace and channel. `SLACK_WORKSPACE`
and `SLACK_ALERT_CHANNEL` are informational labels. They do not change Slack routing. The
shared runtime sends failure and recovery messages as Slack blocks, which
`k8s.alerting.slack_blocks` lays out. A failure has a header with the status, the exit code,
and the title. A context line gives the severity, the Pacific time, the target, and the Pod.
The reason follows as plain text, so Slack reads no mention or markup in it. The last block
gives the JSON details of the alert, such as the labels of a Prometheus alert, one line for
each key. A recovery is one bold status line and a context line. It does not send captured log
bodies or generic webhook bearer tokens. Slack keeps separate transition state from SMTP and
the generic webhook. Failed sends remain eligible for retry at the next observation.
`SEND_RECOVERY_ALERTS` controls recovery messages.

#### Slack threads

An incoming webhook does not return the `ts` of its post, so it cannot start a thread. Slack
threads need a Slack app bot token with the `chat:write` scope. The scopes
`chat:write.customize` and `reactions:write` are optional:

1. Create a Slack app in the workspace, and give its bot the `chat:write` scope. Add the two
   optional scopes for the sender names and the thread marks below.
2. Install the app, and invite it to the alert channel.
3. Add the bot token as `SLACK_BOT_TOKEN` to the `ihv-failure-slack` Secret in `ihv-cenic` and
   `nrp-thingsboard`.
4. Set `SLACK_ALERT_CHANNEL` in the same Secret to the channel ID or name.

When `SLACK_BOT_TOKEN` is set, the sender posts through `chat.postMessage` to
`SLACK_ALERT_CHANNEL`. `SLACK_WEBHOOK_URL` stays the switch: a blank value keeps Slack off,
also with a bot token, so the probe copies stay silent. Each alert identity then keeps one
Slack thread with the rules of "Email threads". The first post starts the thread, and the Slack
channel record keeps its `ts`. A failure or a digest that continues a thread also shows in the
channel (`reply_broadcast`), as a new email brings its conversation back to the top of the
inbox. A recovery stays in the thread. A refused post prints the Slack error name, such as
`not_in_channel`, and the next observation sends it again. A bot token without
`SLACK_ALERT_CHANNEL` posts nothing and prints a warning.

Each bot post has a sender name from the subject labels, such as `IHV Prometheus` for
`[IHV][Prometheus]`, and an icon for its kind: `:rotating_light:` for a critical failure,
`:warning:` for a warning failure, `:white_check_mark:` for a recovery, and `:clipboard:` for a
digest. This needs `chat:write.customize`. A recovery also adds the `:white_check_mark:`
reaction to the first post of its thread, so the channel view shows which alerts are done. A
new failure in the same thread removes that reaction. This needs `reactions:write`. The
reaction uses the channel ID from the answer of Slack, so it also works when
`SLACK_ALERT_CHANNEL` is a `#name`. A reaction that fails prints one warning with the Slack
error name, such as `missing_scope`, and does not send the recovery again.

Production alert containers load this Secret through an optional `envFrom` reference. Keep the
webhook URL out of tracked manifests. Build and deploy the shared runtime after source changes.
The 2026-09-08 release configured 15 production CronJobs in `ihv-cenic` and `nrp-thingsboard`.
An isolated cluster Job verified HTTP 200 responses for failure and recovery, plus duplicate
suppression. Existing recovery settings remain in effect. Jobs without `SEND_RECOVERY_ALERTS=1`
send failures only.

### Retention preview and failure rates

Run the maintenance command with the existing `LOG_S3_*` and AWS credential settings:

```bash
python -m k8s.failure_logging.failure_log_maintenance --retention-days 90 \
  --output-dir tmp/failure-log-report
```

For a workstation, use the public `LOG_S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io`. The
cluster Secret can contain a hostname that resolves only inside Kubernetes.

Open `tmp/failure-log-report/index.html` to view captured failure bundles per day. The command
also writes `metrics.json`, `lifecycle-before.json`, and `lifecycle-plan.json`. The default
rate window is seven days. Use `--window-days` to change it. Multiple artifacts from one
capture count as one bundle. Missing uploads and expired bundles are absent. This rate is not
the percentage of failed runs. Successful runs have no bundle. The report is a snapshot. Run
the command again to refresh it.

The default command reads S3 and writes local files. It does not change retention. Review
`lifecycle-plan.json` before adding `--apply-retention` to the command. The apply option
replaces only the owned rule in the fetched policy and verifies the result. Other rules remain,
including overlapping rules. Do not edit the bucket policy concurrently.

The owned rule expires current objects under `_logs/` after the selected number of days. It
also expires noncurrent versions after they spend that many days as noncurrent versions. It
does not remove delete markers. The endpoint must support S3 lifecycle configuration. S3
performs expiration asynchronously, including for existing objects already past the limit. See
the
[S3 lifecycle contract](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutBucketLifecycleConfiguration.html).

Production keeps failure-log bundles indefinitely, as selected on 2026-09-08. Do not apply an
expiration policy. The live bucket had no lifecycle rules on that date. Its 390 current bundles
used 9,794,381 bytes. The median bundle used about 24 KB and the largest used about 44 KB. The
90-day command above is a preview example, not an approved production retention period.

To check for failure logs:

```bash
# Using the helper script
bash k8s/failure_logging/check_failure_logs_s3.sh

# Using AWS CLI directly
aws --endpoint-url https://s3-west.nrp-nautilus.io s3 ls s3://ihv-cenic/_logs/
```

## Benefits

1. **Automated Diagnostics**: No manual intervention needed to capture failure information
2. **Centralized Storage**: All failure logs in one S3 location with consistent structure
3. **Historical Record**: Timestamped logs enable trend analysis
4. **Debugging Efficiency**: Complete kubectl output available for troubleshooting
5. **Configurable**: Can be disabled per-job via environment variable
6. **Reusable**: Wrapper script works with any CronJob/Job
