# Kubernetes operations

Keep shared cluster helpers, runtime images, and monitoring here. Subsystem-specific manifests
live with their owners. See [development tools](../dev/README.md),
[shared Python helpers](../common/README.md), and [ingestion](../ingestion/README.md) for code
outside this directory.

## Cluster access

Use the tenant account for the task. Check the context and namespace before each live step. Set
`NRP_CONTEXT` to the approved kubeconfig context for commands that use
`common.io.cluster_access`. They otherwise pin the current context on first use. For direct
commands, use `kubectl --context "$NRP_CONTEXT"` after setting the variable. For other scripts,
check that their own context matches. Stop if the target changes.

The Job follower, derived Jobs, WAL-G drills, rollout watches, readers, snapshots and audits
check supported requests automatically. `apply_image_pin` checks `get` and `patch` before the
diff or apply. Check other operations separately. These examples ask about one operation
without performing it. Replace the names with the actual targets.

```sh
python3 -m common.io.cluster_access get pods -n NS --name POD --subresource log
python3 -m common.io.cluster_access create pods -n NS --name POD --subresource exec
python3 -m common.io.cluster_access create jobs --group batch -n NS
python3 -m common.io.cluster_access patch deployments --group apps -n NS --name NAME
```

Use `--cluster-scoped` instead of `-n NS` only for a cluster resource within scope. A self
review checks what the caller can do. It does not establish task approval, ownership or
admission. The command prints the decision and a context fingerprint.

- `allowed` (0) permits the operation under the current policy. Stay within the scope of the
  task.
- `denied` (1) stops that operation. Use authorized evidence or report the missing permission.
  Do not switch accounts, change roles or retry a denied request.
- `unknown` (2) leaves access uncertain. Check stderr for invalid input or context errors. An
  automatic check can still send an authorized request to the API for a decision.

The cache separates the context, effective caller, namespace, verb, group, resource, name and
subresource. It retains denials for 15 minutes and grants for 2 minutes. It stores hashes,
decisions and times in `~/.cache/nrp-access`, or the directory in `NRP_ACCESS_CACHE`. Without a
verified identity, decisions stay in the process. Unknown results stay local for 30 seconds.
Use `--refresh` after a role change. Distinguish an access denial from a webhook refusal, quota
limit or timeout.

## Validate a submission

Before creating a Job or reader Pod, check the target, effective identity, work, mounts,
resource requests and approval. The
[NRP rules](https://nrp.ai/documentation/userdocs/start/policies/) apply to routine work too.
Use `python3 -m common.io.nrp_preflight < rendered.json` for a local check of a complete object
or a Kubernetes List. It also takes the objects that `kubectl create --dry-run=client -o json`
prints for a file of several documents. Resolve blockers and review advisories. Keep code in
images or Git and files on storage. Use
[RSS for policy checks](diagnostics/README.md#check-memory-use-against-nrp-policy).

The manual follower renders its CronJob once. The follower, derived Jobs, image checks and
reader Pods send the same JSON to a server dry run and the create. A warning, timeout or
refusal of the dry run stops submission. Only the live create response proves ownership. A new
target, credential or side effect outside the approved scope needs approval. A permission
denial suppresses that operation. An admission refusal cannot teach a role.

For `--from-cronjob`, render the Job with
`kubectl --context "$NRP_CONTEXT" -n "$NS" create job "$JOB" --from="cronjob/$SOURCE" --dry-run=client -o json`.
Keep the render private. Review it and run `python3 -m common.io.nrp_preflight` with the
reviewed JSON on stdin. Set `NRP_REVIEWED_JOB_SHA256` to the printed digest for that launch.
The follower stops if the live template produces a different Job. Review the new render before
trying again. A digest confirms the reviewed content and grants no permissions.

## Main Entry Points

- `k8s_runtime_images.sh`: owns shared defaults for third-party images reused by short-lived
  Kubernetes operator checks and rendered image-build jobs. Callers can override exported
  values. Splat profiles also select the AWS CLI and build-tools images through
  `K8S_AWS_CLI_IMAGE` and `K8S_BUILD_TOOLS_IMAGE`.

- `k8s_image_build_common.sh`: owns the one build flow of the in-cluster image builders.
  `k8s_image_build_prepare` sets the shared defaults and the build identity. Then it makes,
  uses, or exports the context archive. Each builder gives it a function that stages the
  context of that builder. `k8s_image_pack_context` packs a staged context without Python
  bytecode or macOS metadata. `k8s_image_build_publish` uploads the context, applies the Kaniko
  Job, waits for it, and gets the pushed digest. The runtime, Dagster, frontend, I360, and CVAT
  builders use both steps. Each keeps its own wait timeout and image exports. The support
  builder uses only the first step and keeps its own Job template. It builds the sorter image
  and the image of the MCP repository. All six builders get the manifest digest from the
  `k8s.images.gitlab_registry` command and stop when it fails.

- `runtime/k8s_secret_values.sh`: the sourced Bash reader of Kubernetes Secret values.
  `k8s_secret_value` prints one value. kubectl decodes it, so the host needs no `base64` tool.
  `k8s_secret_fill_unset_env` exports each unset variable from the Secret and keeps the values
  that are already set. The failure-log credential loader, the Splat storage environment, the
  build-context upload, and the two CVAT scripts use it. A test stops other tracked shell
  scripts from reading Secret data with a `jsonpath={.data...}` template or calling
  `base64decode`.

- `runtime/kubectl_runtime.sh`: kubectl installation, namespace discovery, and projected
  in-cluster kubeconfig bootstrap. The CI image jobs, storage scripts, image relay,
  build-context upload, and Splat submitters source it.

- `runtime/kubernetes_secret_sync.sh`: cross-namespace Secret validation and metadata-safe
  synchronization.

- `jobs/manifest_rendering.sh`: side-effect-free placeholder and Kaniko Job template rendering.
  Every image builder and the sorter launcher source it.

- `jobs/kubernetes_manifest_jobs.sh`: staged and rendered apply, ConfigMap, delete, and
  Job-wait lifecycle. Rendered paths source `jobs/manifest_rendering.sh` first. The library
  finds `wait_job.sh` beside itself and the failure archive wrapper in its own checkout, so a
  caller needs no Splat setup. The `archive-rejection` apply mode of `run_staged_k8s_job` keeps
  the output of a failed apply under the Job's failure-log prefix. The caller picks the Jobs
  that use it. A test keeps these four shared libraries free of any Splat name.

- `dev/apply_committed.py`: applies each manifest as a commit holds it, never the working file.
  Run `python -m k8s.dev.apply_committed apply [--ref REV] [-n NAMESPACE] PATH...`. Other
  sessions edit files in our checkout, so `kubectl apply -f FILE` can put their uncommitted
  edits live. `show PATH` prints the committed file, for a script that changes it before its
  own apply. A PATH can also be a kustomize folder: the command renders its committed files
  with `kubectl kustomize`, so each ConfigMap of a script gets the hash of the committed
  script, and it refuses a single file of such a folder. `derived_job`, `apply_image_pin`, and
  `verify_image` read a file of a kustomize folder from the render of its folder. Both warn
  when the working file differs from the commit. The module needs only the standard library and
  Python 3.9, so a script can run the file by its path, also with the system Python of macOS.
  `jobs/apply_keeping_suspend.sh`, the restart failure-logging helper, `jobs/derived_job.py`,
  and `images/apply_image_pin.py` read their files through it.
  `nodes/publish_node_exclusions.sh` copies the registry, its targets, and its two tools from
  `HEAD`, and runs them in that copy.

- `images/upload_buildctx_from_archive.sh`: uploads a caller-supplied tarball with the local
  AWS CLI or the `jobs/upload-buildctx.job.yaml` Job. Set `ARCHIVE_PATH` to that tarball. The
  Job receives the tarball on stdin through `kubectl attach` and uploads it only when its
  SHA-256 checksum matches. No ConfigMap holds the tarball. Defaults come from
  `splat/configs/build_context.yaml` and `splat/configs/build_context_archive.yaml`. Set
  `BUILD_CONTEXT_CONFIG_PATH` to a partial YAML profile with an `env` mapping. Exported values
  take precedence over that profile and the checked-in defaults. The Job template needs
  `__S3_SECRET_NAME__`, `__S3_CONTEXT_BUCKET__`, `__S3_CONTEXT_KEY__`, and
  `__BUILD_CONTEXT_SHA256__`.

- `images/verify_image.py`: runs a smoke check of a new image in the Pod of a workload that
  uses it, before the rollout. After the commit of `dev.tools.image_pins update`, run
  `python3 -m k8s.images.verify_image run REF --check JSON --out FOLDER`. `list REF` prints
  each committed CronJob, Job, and Deployment whose Pod names REF. The command copies one with
  `jobs/derived_job.py`: the one that `--consumer NAMESPACE/NAME` names, else the first that
  runs only REF, else the first. Each container with REF runs the check, such as
  `["python3", "-c", "import boto3"]`. Each other container needs `--command CONTAINER=JSON`,
  such as `["true"]`, because it would do the work of the workload. The command refuses an
  empty command, because it keeps the entrypoint of the image. The Job keeps the env, secrets,
  volumes, resources, and placement of the workload. The option `--resources CPU,MEMORY`, such
  as `100m,256Mi`, replaces the CPU and memory of each container for a short check. It sends no
  message, and its deadline is 900 seconds. `render` writes the Job only. No such workload
  names the JupyterHub profile images. Three of them have check Pods in `notebooks/k8s/`.

- `k8s_image_build_resources.sh`: owns CPU and memory defaults for the shared COLMAP and
  trainer build templates. The manifest renderer loads the defaults locally when a selected
  template uses resource variables. Existing exports and Splat profile values take precedence.
  The image pipeline hashes this file and consumed overrides for those templates. See the
  [profile settings](../splat/scripts/README.md#configs).

## Failure Logging Entry Points

- `persist_k8s_failure_logs.sh`: captures one pod/job/deployment/statefulset triage bundle and
  uploads it to `s3://ihv-cenic/_logs/<resource-type>/<namespace>/<name>/<timestamp>/`. Its
  Bash implementation delegates Kubernetes capture, optional Secret credential lookup, and AWS
  CLI upload to helper files included in the failure runtime image. Its Python helpers run as
  `k8s.*` modules from that package.

- `archive_failed_jobs.py`: the failed-Job sweeper. It archives each Job that failed within the
  look-back window, with its Pods, their logs, and its events. For a Job that fails before its
  container starts, the bundle keeps the Job object and its events. Each failure state,
  `FailureTarget` and then `Failed`, gets one `_logs/job/<namespace>/<name>/<condition time>/`
  folder. A run that sees both states archives only the `Failed` state. The sweeper uploads
  `capture-complete.json` last, and later runs skip a state with that marker. It reads
  Kubernetes objects and changes none of them. The failure runtime build stages this module
  directly, so keep it out of the shared inventory. The `ihv-failed-job-archive` CronJob runs
  it every five minutes. See the
  [sweeper notes](monitoring/README.md#failed-job-evidence-sweeper).

- `qualify_runtime.py`: qualifies a new failure runtime image before its rollout. Run
  `python3 -m k8s.failure_logging.qualify_runtime run --image REF --out FOLDER`. For each
  sender, `python` and `rclone`, it makes one probe Pod. The init container copies the scripts
  of REF, and the main container runs the wrapper of the sender around `probe_command.sh`. That
  script prints whether the command sees the S3 keys, then waits for TERM. The command deletes
  each probe with a grace period, as a Job deadline does. Then one reader Pod reads each
  failure bundle back from S3. The sender path is on, and each email and Slack channel is off.
  `FOLDER/summary.json` lists each check, and the command exits 0 when each sender passes. A
  probe or a reader that the NRP webhook refuses gives status 2. The runtime build copies only
  listed files, so `images/failure-runtime-sources.list` lists `probe_command.sh`.

- `failure_logging_asset_paths.sh`: owns the exact shared failure-logging package inventory
  used by the failure runtime and other service-image build contexts that execute those Python
  modules. `failure_alert_asset_paths` is the smaller list for the Mac external monitor and the
  ChirpStack hosts. `tests/k8s/failure_logging/test_failure_runtime_inventory.py` requires each
  list to hold every module that its files import, name, or run.

- `remote_mac_launchagent.sh`: the sourced library for the Mac Studio deployers. It sets the
  SSH and rsync options. It copies the named paths into the remote bundle, together with the
  `failure_alert_asset_paths` package and `install_launchagent.sh`. It then runs that installer
  on the Mac and sends the environment file on SSH standard input.
  `deploy_external_cluster_monitor.sh`, `storage/macos/deploy_mac_watchdog.sh`, and
  `deploy_local_archive.sh` use it. The monitor and watchdog runners use the `upload-venv`
  Python that `storage/macos/install_macos_support.sh` creates, not the macOS Python 3.9.

- `install_launchagent.sh`: runs on the Mac from the synced bundle. It writes the environment
  file with mode 0600 in a 0700 directory and installs the runner and plist. It can run the
  runner once as a preflight. It then reloads the LaunchAgent with `launchctl`. Empty
  environment text or an unknown option stops it before the environment file changes.

- `apply_restart_failure_logging_manifests.sh`: reapplies the restart-family failure-logging
  manifests on the shared `alpine/k8s` runtime and recreates the controlled restart validation
  Job.

- `check_job.sh`: checks or waits on a Kubernetes Job. It loads scene defaults from the direct
  `splat/scripts/scene_identity.sh` owner and prints pod/log triage output. It persists
  failed-wait and failed-inspection bundles through `persist_k8s_failure_logs.sh`.

- `wait_job.sh`: shared Kubernetes Job wait helper reused by splat submit/build flows. It
  watches both terminal conditions within the caller's timeout. A verified `Failed` condition
  ends the success wait. An observer error does not establish Job failure. The helper stops and
  reaps its owned watchers before diagnostics. Failed waits retain the existing S3-backed
  triage path.

- `follow_job.py`: follows one Job to its end and saves its evidence before NRP deletes its
  Pods. Run it as `python -m k8s.jobs.follow_job --job JOB --out tmp/tasks/<area>/<task>/job`
  from the repository root, in the background. It saves the Job, each Pod, the log of each
  container run, the events, and `summary.json`. It appends the new lines of a log when the
  container starts, and each `--log-every` seconds while it runs. It appends them again when
  the container ends, or when Kubernetes deletes its Pod. So a saved log keeps its start after
  the kubelet rotates the log. `job_evidence.py` reads the Job state and writes the evidence
  folder. Each poll updates `summary.json` atomically. Check `phase`, `outcome` and `cleanup`
  separately. An interruption leaves the investigation open. `--job JOB --from-cronjob CRONJOB`
  first makes the Job from the CronJob, as `kubectl create job --from` does, so the approvals
  of a manual run apply. `--cronjob CRONJOB` waits for a scheduled run made at or after
  `--since` (default: 5 seconds before now), and follows it. Read `launch.json` on launch
  failure. Exit 2 also covers usage errors and failed Jobs. Exit 4 means the create is
  uncertain or the Job is unreadable. A Job found after a create timeout can belong to a peer.
  Its observed UID does not prove ownership.

  `follow_job`, `derived_job run` and `watch_first_runs` accept `--expected-duration SECONDS`.
  The initial intervals are two minutes below ten minutes of runtime, three minutes below one
  hour and five minutes otherwise. An unknown runtime starts at two minutes. Unchanged state
  moves the interval up one step. Progress resets it. A small random offset spreads reads. A
  permitted watch on the named Job or CronJob can wake a fresh UID check sooner. If the watch
  fails or permission is uncertain, the follower polls. Use `--no-watch` for adaptive polling
  alone or `--poll SECONDS` for a fixed interval without watches. Log and event reads remain
  due every 300 seconds by default. The timeout still applies.

  An explicit estimate overrides the median of 5 to 20 comparable successful runs observed in
  the last 30 days. The comparison uses the pinned context, verified caller, namespace, owner
  UID or Job name, manual run flag and Job specification. It excludes labels and selectors that
  Kubernetes generates per run. The local `durations.sqlite3` file in `NRP_ACCESS_CACHE`
  (default `~/.cache/nrp-access`) holds only hashes, times and durations. Without a verified
  caller or usable history, the estimate stays unknown. Check `duration_source` and
  `expected_duration_seconds` in the Job summary.

  Use `--investigation-open` to retain the Job for diagnosis. Request approved cleanup with
  `--delete-on-success`. For an existing or scheduled Job, add `--cleanup-uid UID` from the
  approved run. A manual create uses the UID in the API response. Cleanup requires a saved
  summary, matching UID, success, no open investigation, no failed read or Pod and no
  unresolved evidence. A known capture limit alone permits cleanup. Exit 5 means the Job
  succeeded but deletion failed or remains unconfirmed. Check the live UID before any further
  action. Never rerun the Job to repeat cleanup.

  Read `findings`, `capture_limits` and `unresolved`. After a finished or interrupted follow,
  review each gap offline with
  `python -m k8s.jobs.follow_job review FOLDER --finding ID --resolution permanent --reason TEXT`.
  Mark only proven losses permanent. Use `pending` for uncertain gaps or `recovered` for
  evidence found elsewhere. Give `--pod-uid UID` and `--interval TEXT` when known. Use
  `review FOLDER --close --reason TEXT` after all pending findings and diagnosis are complete.
  Use `--open` to reopen. The latest numbered file in `reviews/` holds the current review.
  Review leaves the capture and the cluster unchanged.

  In `summary.json`, `gaps` lists the logs that can miss lines. `mixed` lists the logs that can
  hold lines of the next run, because the Pod status lagged a restart. For a Job that failed,
  or that succeeded with a failed Pod, `bundle` names the S3 bundle folder that the failed-Job
  archive writes below `_logs/job/`, in the two namespaces that the archive reads.

- `watch_first_runs.py`: follows the first scheduled run of the new image for each CronJob
  after a rollout, in one loop. Run
  `python -m k8s.jobs.watch_first_runs --applied FILE --out FOLDER` in the background, under
  `caffeinate -i` on a Mac. `python -m k8s.images.apply_image_pin REF --apply --applied FILE`
  writes FILE with the image, time and context fingerprint of each apply. Every row must match
  the pinned context. If the fingerprint is missing, verify the original cluster separately.
  Set `NRP_CONTEXT` to that target and use `--cronjob NS/NAME --since TIME --image REF` with
  the original values. Stop on a mismatch. A run counts when its Job was made at most 5 seconds
  before that time and its Pod template names the image. Each run gets the evidence of
  `follow_job.py` in `FOLDER/<namespace>/<cronjob>/`, and `FOLDER/summary.json` gives each
  outcome. A suspended CronJob without a run since the apply ends as `suspended`. A CronJob
  whose job template names the image in no container ends as `unpinned` at its first read. Each
  target has a separate deadline for its next read. Only the target due first can open a watch,
  and the wait ends by that deadline. `--timeout` (default: 48 hours) ends each open watch as
  `running`. The exit status is 0 only when a run succeeded and none failed. A staged rollout
  has three steps. Apply the first stage with `apply_image_pin --only NAMESPACE/NAME`. Watch
  it. Apply the rest only when the watch exits 0. Pick a first stage that runs within
  `--timeout`. `--cronjob NAMESPACE/NAME --since TIME [--image REF]` watches without a FILE.

- `derived_job.py`: makes a one-off Job from a committed `CronJob`, `Job`, or `Deployment`, for
  a drill or a health probe. Run
  `python -m k8s.jobs.derived_job render|run --manifest PATH --kind KIND --name NAME --job-name JOB --out FOLDER`.
  It reads the source with `git show` at `--ref` (default: `HEAD`), never from the working
  tree. `--command`, `--append-arg`, `--env`, `--image`, and `--resources C=CPU,MEMORY` change
  one named container. The option `--resources` sets the CPU and memory requests and limits,
  and keeps the other resources. `--image-repo REF` sets each container of the repository of
  REF to REF, and `--node NODE` pins the Pod to a node. `--quiet` blanks the email and Slack
  senders. `--deadline` sets the Job deadline and a Pod deadline 60 seconds earlier. A
  `Deployment` gives a Job with new Pod labels, so its Services and network policies do not
  select the Job. `render` writes `job.json` and `params.json`. `run` sends those bytes and
  follows the Job with `follow_job.py`. It never deletes the Job. `--dry-run` sends the Job
  with `--dry-run=server`. The WAL-G restore drill, `storage/recovery/walg/restore_drill.py`,
  uses it.

- `reader_pod.py`: starts a Pod that sleeps for `--ttl`, so we can read a claim or S3 from
  inside the cluster. Run
  `python -m k8s.jobs.reader_pod start NAME --profile PROFILE --out FOLDER [--claim CLAIM] [--s3]`,
  then `exec NAME --out FOLDER --script FILE`, `fetch NAME --out FOLDER REMOTE LOCAL`, and
  `stop NAME --out FOLDER`. Use the same namespace and original folder for all three commands.
  Each checks the context in `context.json`, the identity in `created.json` and the live reader
  label and UID. The reader also checks its UID inside each execution, including each file
  chunk. A profile (`aws`, `rclone`, `python`, `odm`, or `dagster`) takes its image tag and
  digest from a committed file at `HEAD`. `--s3` adds the read-only keys of
  `s3-readonly-credentials`, and `--s3 write` the keys of `s3-credentials`. The Pod gets the
  node exclusions of the `monitoring` profile and prefers `us-west`. `--require-west` is for
  bulk I/O on a West CephFS claim. A claim mounts read-only unless `--writable` is given.
  `exec` sends the script on standard input and prints redacted output. `fetch` reads 8 MiB
  pieces and checks the SHA-256 before it writes the local file. `stop` saves the last Pod
  state and log, then deletes the Pod with its UID as a precondition. Stop an accepted Pod
  after an interruption or failed start too. An unscheduled Pod never reaches its deadline.
  `--dry-run` sends the Pod through the admission webhooks with `--dry-run=server`.

- `retry_k8s_job.py`: recreates a Kubernetes Job from a previous manifest/spec. Run it as
  `python3 -m k8s.jobs.retry_k8s_job` from the repo root.

### Job wrappers

`wrap_k8s_job_with_logging.sh`, `run_with_python_failure_logging.py`, and
`run_with_rclone_failure_logging.sh` are wrapper entrypoints for Bash/kubectl, Python-only, and
rclone/sync jobs that need S3-backed diagnostics plus optional SMTP alerts on nonzero exit.
During the Prometheus dual-run migration, `FAILURE_ALERT_NOTIFICATIONS_ENABLED=0` keeps
transition state and diagnostics active while suppressing legacy SMTP delivery. The Prometheus
bridge explicitly enables delivery.

The Bash wrapper routes a direct `kubectl` child through `run_kubectl_with_retry.sh`. That
helper refreshes the projected in-cluster credential before each bounded retry. The wrapper
includes the uniquely captured stderr of the child in any final failure email. It removes that
temporary file on exit.

The Bash wrapper, `check_job.sh`, and `wait_job.sh` use the colocated persistence coordinator
through `job_failure_logging_common.sh`. Its pod-owner discovery is one fail-soft lookup
bounded by `FAILURE_LOG_TARGET_REQUEST_TIMEOUT`. The helper is not configurable as a separate
path.

## Python failure helpers

### `k8s.failure_logging.failure_log_upload_settings` and `k8s.failure_logging.failure_log_upload`

They resolve the Python-native destination, credentials, and canonical object prefix separately
from direct path-style SigV4 upload transport. `failure_log_upload` also owns the completion
marker of a failure bundle. `publish_bundle` uploads the bundle and then
`capture-complete.json`, which holds the receipt from `bundle_receipt`. The failed-Job sweeper
and the Prometheus alert capture both publish through it, so the alert capture can reuse a
sweeper bundle.

### Kubernetes failure capture

`k8s.runtime.k8s_service_account`, `k8s.failure_logging.k8s_failure_bundle_artifacts`, and
`k8s.failure_logging.k8s_failure_capture` own authenticated Kubernetes API transport, per-Pod
log materialization, and workload traversal respectively. Failure capture, annotation-backed
alert state, and the CVAT import autoscaler reuse the service-account client for JSON/text GET
and merge-PATCH requests. `KubernetesServiceAccountClient.from_environment` reads the token and
CA from `KUBERNETES_SERVICEACCOUNT_DIR` when it is set. Each caller keeps its own error policy.
Job, Deployment, and StatefulSet capture select one typed workload policy and share the same
selected-Pod traversal. Direct Pod capture retains its narrower path. The failure runtime image
also stages `common.io.json_helpers`, which owns stable JSON artifacts and decoded-value
validation.

The service-account owner also provides a Python 3.13+ TLS context and optional urllib3 adapter
for workloads that trust a legacy CA. The adapter is scoped to the supplied CA path.

### Python SDK certificate qualification

Use standard strict Python Kubernetes SDK settings for local and Dagster Job reads on Nautilus.
In-cluster Dagster reads use the projected CA. Local reads use the CA from their trusted
kubeconfig. Both local environments and both Dagster services verified the current chain and
read live Jobs on November 29. See the
[certificate and SDK checks](../tmp/tasks/map/local-kubernetes-tls-20261129-KfWjA6OO/README.md).

An earlier Nautilus chain lacked key identifiers required by strict X.509 validation. The
CA-scoped adapter supported that chain while preserving trusted-chain and hostname validation.
See the
[historical diagnosis](../tmp/tasks/map/local-kubernetes-tls-20261129-KfWjA6OO/historical-diagnosis.md).

Keep certificate verification enabled. Keep hostname checks enabled. Use native `kubectl` for
guarded mutations until the selected SDK operation has its own qualification.

The SDK qualification covers authenticated Job reads with the installed versions.

### Command logs without Kubernetes capture

The Python command wrapper supports `PERSIST_COMMAND_LOGS_ONLY=1` for workloads without a
Kubernetes token. This mode uploads the captured command output and target metadata without
Kubernetes API capture. The persistence CLI exposes the same mode as `--command-logs-only` and
requires an included bundle with `stdout.log` and `stderr.log`. The default mode retains
Kubernetes resource capture. Callers must keep secrets out of command arguments and output.

## Alert delivery

`k8s/alerting/` sends the failure and recovery alerts. The failure-logging wrappers, the
Prometheus bridge, the external cluster monitor, and the ChirpStack watchdogs all send through
it. It imports only `common/`, `k8s/runtime/`, and its own modules, so each caller can use it
without an import cycle. `tests/k8s/alerting/test_package_direction.py` keeps that direction.

Nine modules own the alert path: `k8s.alerting.state`, `k8s.alerting.state_runtime`,
`k8s.alerting.threads`, `k8s.alerting.notification`, `k8s.alerting.smtp`, `k8s.alerting.audit`,
`k8s.alerting.delivery`, `k8s.alerting.send_failure_alert`, and `k8s.alerting.monitor`.

They persist transition-aware workload state and select its local or Kubernetes backend. They
keep each alert in one email thread, compose notifications, and run SMTP delivery. They retain
the prepared/SMTP-accepted delivery audit and own the audited send ordering that survives a
crash mid-delivery. They orchestrate optional wrapper alerts through separate direct owners.

Python monitors submit one typed `AlertTransition` request directly, while shell callers retain
the stable command-line adapter. Local monitors also share file-backed state/recovery
environment setup. Four monitors reuse the temporary formatted-JSON diagnostic lifecycle in
`k8s.alerting.monitor`, which holds these shared monitor helpers. They are the local archive
watchdog, the external cluster monitor, the cluster archive dead-man, and Prometheus bridge
firing-series alerts.

The local archive watchdog, the external cluster monitor, and the Prometheus bridge share more.
They also share delivery-validation parsing and the isolated intentional failure/recovery
lifecycle. Each retains its established flag spelling, help text, identities, reasons,
diagnostics, and exit-code policy. Validation temporarily selects file-backed state and enables
both messages, then restores the caller environment. Ordinary monitor notification policy
remains unchanged. The sender can keep a logical alert identity distinct from the stable
Kubernetes annotation owner.

The local archive watchdog and the external cluster monitor report independent named checks.
`k8s/monitoring/monitor_checks.py` owns their shared `CheckResult` type. It sends each check as
its own transition, with the check as the JSON details. It also builds their synthetic
delivery-validation checks.

`k8s.alerting.remote_env` builds the alert-delivery environment for the Mac and ChirpStack-host
jobs that `failure_logging/remote_mac_launchagent.sh` deploys. It reads the SMTP Secret and the
sensor-ingestion token Secret with kubectl and adds the shared audit settings. It then adds the
settings of each job and prints shell-quoted lines. A missing key stops the deploy before any
remote change.

### Alert state storage

The Kubernetes annotation backend reads existing JSON state. It stores states larger than 32
KiB as lossless zlib data with a base64 prefix. Small states retain their JSON format. The
reader limits decoded state to 4 MiB. Other annotations remain intact. The email runtime uses
this format to keep its complete transition history within the annotation budget. Use a
compatible reader for rollback. Do not downgrade the reader while compressed state remains.

### Prometheus callers

These modules own the Prometheus path:

- `k8s.monitoring.prometheus_alert_contract` owns stable series identity, IHV namespace/team
  selection, the critical-only severity routing, prior firing-state reads, and operator
  reasons.
- `k8s.monitoring.prometheus_alert_scope` reads the alert scope settings once for each run as
  one `AlertScope` value.
- `k8s.monitoring.prometheus_alert_query` owns the scoped PromQL/rule reads, parsing,
  enrichment, and bounded retries. `common.io.prometheus` sends its requests.
- `k8s.monitoring.prometheus_alert_history` reads the alert history for the warning digest.
- `k8s.monitoring.prometheus_alert_poll_state` keeps the consecutive-failure and
  recovery-confirmation counts in the bridge state.
- `k8s.monitoring.prometheus_alert_email_bridge` retains SMTP, outage, and CLI orchestration
  for per-series deduplication on one CronJob.
- `k8s.monitoring.prometheus_alert_digest` sends the other series in one digest every four
  hours. See [severity routing](monitoring/README.md#severity-routing-and-the-warning-digest).

## Cluster reads

Each read below has a tool. Use it before writing a read script in `tmp/`, and give it an
output path in the task folder. Each module's docstring gives its options.

| Read                                                           | Tool                                                                                                                                             |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| A PromQL query, a query set, or one Prometheus replica         | `python3 -m k8s.diagnostics.prometheus_query`, [guide](diagnostics/README.md)                                                                    |
| Our firing alerts, Job Pods, restarts, or one node             | `python3 -m k8s.diagnostics.prometheus_query --query-set NAME`, with NAME `ihv_firing_alerts`, `job_pods`, `container_restarts`, or `node_state` |
| The health of named rule groups                                | `python3 -m k8s.diagnostics.prometheus_rule_health`                                                                                              |
| Failed and late data-protection Jobs                           | `python3 -m storage.recovery.protection.data_protection_jobs`                                                                                    |
| A Job or a CronJob run, with its logs                          | `python3 -m k8s.jobs.follow_job`                                                                                                                 |
| A claim or S3 from inside the cluster                          | `python3 -m k8s.jobs.reader_pod`                                                                                                                 |
| Our image digests in use                                       | `python3 -m dev.tools.image_pins report`                                                                                                         |
| The consumers of an image in a commit                          | `python3 -m k8s.images.verify_image list REF`                                                                                                    |
| The node exclusion records due by a date                       | `python3 -m k8s.nodes.review_time_rule --due DATE --state`                                                                                       |
| The hostname lists of live consumers against the node registry | `python3 -m k8s.nodes.live_drift`                                                                                                                |
| Old Pods, Jobs, and workloads                                  | `python3 -m k8s.dev.audit_cluster --namespace ihv-cenic`                                                                                         |
| One snapshot of alerts, Pods, Jobs, endpoints, and services    | `python3 -m k8s.dev.health_snapshot --out FOLDER`, which also keeps each failed Job and its logs                                                 |
| The failure bundles of a Job or a CronJob in S3                | `python3 -m k8s.failure_logging.read_bundles`                                                                                                    |

## Cluster diagnostics

Use `python3 -m k8s.dev.audit_cluster --namespace ihv-cenic --threshold-days 3` to list pods,
jobs, deployments, cronjobs, and statefulsets. Each row shows computed UTC age plus an `OLD`
marker for resources at or above the configured threshold. The complete `k8s.dev.audit_cluster`
command owns private timestamp normalization, future-time clamping, status projection,
stale-row construction, and table rendering. Kubectl runs through the shared subprocess
adapter. Source order, errors, and table output stay unchanged.

Use `make k8s-resource-ratio-advisory` to report CPU and memory limit/request ratios above the
cluster policy threshold across maintained deployment manifests. `make k8s-resource-ratio` is
the strict full-repository gate, and `make lint` runs it. Or repeat `--manifest-dir` and
`--manifest-path` with `python3 -m k8s.dev.check_k8s_resource_ratio` for a narrower scan. The
package command owns arguments and terminal reporting. `k8s.dev.k8s_resource_ratio` directly
owns manifest discovery, resource-block interpretation, and quantity normalization.

Run `make install-git-hooks` once per clone. Its pre-commit hook strictly checks every staged
YAML manifest. A commit from a private index with `git commit-tree` skips the hook, so the
strict check in `make lint` and the CI `lint-build` job stops an out-of-policy ratio there.

Use
`bash k8s/failure_logging/persist_k8s_failure_logs.sh statefulset qdrant ihv-cenic --reason "rollout failed"`
to capture an on-demand pod/job/deployment/statefulset triage bundle. It uploads the bundle to
the shared `s3://ihv-cenic/_logs/` prefix when AWS/S3 credentials are available in the local
shell.

Outside the cluster, the shared credential loader maps the West gateway's internal Secret
endpoint to `https://s3-west.nrp-nautilus.io`. In-cluster callers retain the internal endpoint.
An explicit `LOG_S3_ENDPOINT_URL` always takes precedence. Unknown endpoints stay unchanged. A
failed upload retains the local bundle. Reconcile the original native Job after an observer
timeout before repeating preparation.

Python upload errors include the HTTP status and a bounded S3 request ID in one JSON line. The
record excludes credentials, URLs and response bodies. The record uses null for invalid IDs or
IDs that contain its credential values. The helper raises the original HTTP error without
consuming its body.

For restart-family rollouts, apply the pinned manifests and run their controlled validation:

```bash
bash k8s/failure_logging/apply_restart_failure_logging_manifests.sh
```

The shared validation RBAC and reusable validation manifests live at
`notebooks/k8s/failure-log-validation.rbac.yaml`,
`notebooks/k8s/failure-log-validation-python-rclone.jobs.yaml`, and
`notebooks/k8s/failure-log-validation-restart.job.yaml`. Restart CronJobs should request and
limit at least `500m` CPU / `512Mi` memory. Lower limits let the OOM killer stop diagnostic
capture before it could upload.

## Registry diagnostics

For registry-specific diagnostics, use:

```bash
python3 -m k8s.dev.gitlab_registry_diagnose \
  --project-path <group>/<repo> \
  --registry-repo <group>/<repo>/<image> \
  --tag <tag>
```

The diagnosis command composes two transport owners. The `k8s.images.gitlab_registry` module
sends the unauthenticated Registry v2 HEAD probe. The `gitlab_registry_v4_client` module owns
quoted project/repository/tag URLs and private-token metadata lookup. Its `v4_get` returns the
status and body of an HTTP error too, and `check_registry_access` reads the API through it. The
command owns the arguments, the GitLab Bearer challenge classification, operator guidance, and
the combined line-oriented summary.

Use
`python3 -m k8s.dev.gitlab_registry_v2_probe --registry-repo <group>/<repo>/<image> --tag <tag>`
when we need the live Bearer-token exchange, manifest fetch, and blob redirect/header trace.
That probe reads the `gitlab-registry-push` Secret instead of the higher-level GitLab API
metadata check. The command owns the blob traces and the report. It prints stable challenge,
manifest, and bounded blob traces only after acquisition completes. The credential, token, and
manifest requests come from `k8s.images.gitlab_registry`, which native image publishing and the
in-cluster builders also use.

To print only the digest of one tagged image, use
`python3 -m k8s.images.gitlab_registry <host>/<group>/<repo>/<image>:<tag>`. The command exits
with status 1 when the registry has no manifest for that tag or the lookup fails.

## Process and capability node policy

`config/cluster-node-exclusions.json` retains the existing workload profiles and node review
records. Optional `process_policies` add requirements for a named process. Existing profile
exclusions always apply. A process exclusion affects only that process and its listed workload
profiles.

Each process policy has `profiles`, `requirements` and `exclusions` lists. Each requirement
names a `capability` and a Kubernetes node-label `selector`. Each exclusion names a `hostname`
and a `kind`: `fault` for a node fault, `compatibility` for a process limit, or `capacity` for
a resource limit in some phases. Both rule types require a `reason`, `evidence`,
`last_reviewed` and `review_due`. An overdue review reports the rule without releasing its
restriction.

A policy can list its `phases`. A rule with a `phases` list applies only to those phases, and a
rule without one applies to every phase. A `capacity` exclusion must list its phases and give
measured `needs`: `runtime_minutes`, and `gpu_memory_gib` or `host_memory_gib`. So a card that
fails training growth but completes evaluation stays eligible for evaluation. Placement,
discovery and preflight take `--phase`. A caller that names no phase gets every rule.

Capability selectors support `In`, `NotIn`, `Exists`, `DoesNotExist`, `Gt` and `Lt`. They can
express qualified CUDA driver, GPU architecture, storage and network requirements through
published node labels. Missing required labels fail selection. These checks do not probe
hardware or prove that an application runs. Use native qualification before adding a
compatibility rule. The `video-splat-gpu` policy records an observed GPU allocation fault
separately from CPU eligibility. Splat submissions use `--gpu-process` to select this policy
from actual NVIDIA GPU requests or limits, including init containers. Zero-GPU and build stages
retain their own policies. The policy phases are `colmap`, `train` and `evaluation`. Scene
submissions pass their `colmap` or `train` stage as the phase, and COLMAP recovery passes
`colmap`.

Use the shared CLI for all three stages:

```bash
kubectl get nodes -o json > tmp/node-inventory.json
python3 -m k8s.nodes.cluster_node_exclusions discover --process PROCESS < tmp/node-inventory.json
python3 -m k8s.nodes.cluster_node_exclusions preflight --process PROCESS --node HOST < tmp/node-inventory.json
python3 -m k8s.nodes.cluster_node_exclusions constrain --process PROCESS < tmp/worker-job.yaml
```

Replace `PROCESS` with a registered process and `HOST` with its exact hostname. Pass
`--profiles` when the process requires a profile other than `dagster-runs`. Discovery and
preflight use the same selectors that placement adds to every required affinity alternative.
Discovery reports ready, schedulable candidates. Kubernetes still checks taints, free resources
and other Job constraints. Preserve separate runtime and storage checks. Unknown processes and
malformed rules fail closed. Omitting `--process` retains the existing workload policy. These
commands do not submit a Job or change node labels.

## Maintenance Notes

- Keep reusable command behavior documented here at the entrypoint level.
- Keep detailed parser, option, and control-flow notes in each script docstring or top-of-file
  usage comment.
- Add tests under `tests/` for shared helpers or for behavior that more than one workflow uses.

## Export an image build context

Set `BUILD_CONTEXT_OUTPUT` to a new archive path to inspect a build without upload or
publication:

```sh
FIELD_CAPTURE_COMPONENT=sensor BUILD_CONTEXT_OUTPUT=/tmp/sensor-context.tgz \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

The Dagster, support, frontend, I360, and CVAT builders accept the same variable. Each exports
its actual build inputs and refuses to overwrite an existing archive. Use the
[GitLab CI image pipeline](#review-image-pipeline) to publish catalog images.

Set `BUILD_CONTEXT_INPUT` to a readable, nonempty prepared archive to use those exact bytes for
a native build. The caller owns that archive and must keep it unchanged until the build command
returns. Builders leave it in place. `BUILD_CONTEXT_INPUT` and `BUILD_CONTEXT_OUTPUT` are
mutually exclusive. Review publication uses this input mode after context export and hash
calculation.

## Review image pipeline

Publish images in the catalog through GitLab CI. Each push to the default branch starts the
pipeline in `.gitlab-ci.yml`. It runs the check jobs that
[TESTING.md](../TESTING.md#checks-on-each-push) describes, and it publishes only on request.
The Kubernetes runner prepares and uploads the build context. The native build Job publishes
the image. CI saves the registry digest as a job artifact.

`image_push_pipeline.py` owns the image catalog, input hashes, registry reuse, and receipts.
Builders own context selection, native build Jobs, publication, and runtime checks. Review CI
covers each image of the `REVIEW_IMAGE` list in `.gitlab-ci.yml`: the runtime family, Dagster,
frontend, the two COLMAP runners, sorter, ODM, and the CVAT images. The MCP repository builds
its image in its own CI with the support builder. The COLMAP runner uses the existing Splat
archive and build Job. I360, Splat trainer images, other notebook profiles, and the CVAT
semantic frontend use separate build workflows.

Preparation exports one archive and binds it to the image and input hash. Publication passes
that archive through `BUILD_CONTEXT_INPUT`. The build script uploads it unchanged. The COLMAP
Job stages its context from that archive. The caller keeps the archive unchanged until
publication returns. Builders remove their own scratch directories and leave the supplied
archive in place.

Tags use `inputs-<sha256>`. The hash includes context paths, bytes, modes, links, builder
recipes, native Job templates, runtime image defaults, and supported builder overrides. Archive
timestamps and entry order do not affect it. An existing authenticated manifest skips the
build. Only an authenticated manifest 404 permits a new build. Missing tags also repair an
absent publication without relying on the previous push's success. External package indexes and
mutable base tags can change without a source change. The input tag identifies the build
request. The returned registry digest identifies the resulting image.

The pipeline serializes builds across images and pushes with one GitLab resource group. It
uploads contexts with the AWS CLI and retains the native build resource bounds. Dagster runs
the native import check when CI reuses an existing tag. A failed check leaves the receipt
`pending`, as do publication and digest readback failures. Each completed receipt records the
source commit, input hash, review tag, and immutable image reference.

`image_build_lifecycle.py` owns interruption and overlap checks. The planner records each CI
build name before submission. All six catalog builders accept that name through
`IHV_IMAGE_BUILD_JOB_NAME`. Operator builds retain their existing default names.

CI cleanup captures recent native logs, checks the Job UID, and sets an unfinished build's
deadline to one second. It requires a terminal Job and no active owned Pods before recording
settlement. The Job and receipt remain available. A failed read does not count as settlement.
The CI script deadline leaves time for cleanup and artifacts. A hard runner failure can prevent
cleanup. Each new publication therefore checks previous project builds and their owned Pods
before submitting another build. An unfinished build blocks publication. The API server filters
both reads of this check. It returns only Jobs that have not succeeded and only live Pods. A
live Pod of a succeeded build Job still blocks publication. Registry reuse does not submit
another build.

Set `REVIEW_IMAGE_FILTER` through a per-push CI variable to publish one catalog image, for
example `git push -o ci.variable="REVIEW_IMAGE_FILTER=ci-check" origin main`. A push without
the filter publishes no image. For the full catalog, start a pipeline from the Run pipeline
form without the filter. Content tags still determine which images need a build. A newer
pipeline on `main` cancels only the check jobs of an older one, because the check jobs are
`interruptible` and `workflow:auto_cancel:on_new_commit` is `interruptible`. A requested
publish runs to the end, also while it waits for the `review-image-builds` resource group.

The pipeline selects the project-owned `ihv-review-images` runner. See
[the runner configuration](ci/README.md) for its namespace identities and installation steps.
Publish job Pods use the `ihv-image-builder` service account and mounted credentials. Check job
Pods use `ihv-check-jobs`, which no Role binds. Both CI shells initialize kubectl with the
`k8s/runtime/kubectl_runtime.sh` helper. The main script and cleanup run in separate shells.
Each shell uses the mounted service-account token and CA to create its own runtime
configuration. No stored CI kubeconfig is required.

The runner must reach the Kubernetes API, registry, and public S3 endpoint. The pinned job
image supplies Python, Bash, Git, kubectl, tar, and the AWS CLI. The registration accepts
tagged jobs from IHV and MCP on protected refs only, up to four jobs at a time. The resource
group still runs one publication at a time.

Prepare one context for local inspection:

```sh
python3 -m k8s.images.image_push_pipeline \
  --image operations --report tmp/image-review/operations.json
```

For a release, open the successful default-branch CI job for the image. Download
`image-review/<image>.json` from its artifacts. Verify the receipt's `commit` and pin its
`immutable_image` in the workload manifest. Keep a pin outside every build context. A pin
inside a context changes the input hash of that image, so the pin commit rebuilds it. For this
reason, `ingestion/deploy/` holds the Dagster and sorter Dockerfiles, manifests, and launch
scripts, and the sensor ingestion manifests. No source list names that folder. Apply the
manifest as a separate deployment. See the
[qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/dev/image-push-pipeline-2026-10-16/README.md)
for the original validation. The
[completion record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/dev/image-push-pipeline-finish-2026-10-16/README.md)
tracks default-branch activation and live interruption checks.
