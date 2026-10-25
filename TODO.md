<!-- working-on: Diagnose the transient ThingsBoard transport response-queue interruption from October 24 at 02:35 UTC. Use tenant-visible Kafka broker and coordinator evidence. Preserve queue state and retained logs. The HTTP callback times out after coordinator warnings. No Kafka repair is qualified. -->
<!-- working-on: Qualify paired runtime and delivery-archive updates for the fourteen CronJob consumers with missing archive settings. Compare the Prometheus bridge runtime separately. Audit the installed external cluster monitor and local archive watchdog. Preserve notification transitions, outboxes, workloads, and retained evidence. Use isolated failure/recovery controls with SMTP acceptance and archive readback. Do not count the sorter's wrapper-only init as a sender-runtime update. Qualify pinned diagnostic images before reuse. See the [consumer audit](tmp/tasks/k8s/failure-alert-consumer-audit-2026-10-18/README.md). -->

# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](dev/TEMPORARY_FILES.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Pending Tasks

### Priority Tasks

### Maintenance Tasks

- [x] Activate only the qualified Studio replay worker after separate authorization. Pin image
      a86d43cf8c6d, preserve the other nine containers and persistent state, retain the
      original worker and complete logs for rollback, and verify real storage in all three
      sinks. See the
      [activation plan](tmp/tasks/dev/studio-timeout-image-2026-10-24/activation-plan.md).

- [x] Build and qualify the replay-only timeout candidate on Studio after authorization. The
      local context changes one comparison in the exact running module. Keep the running
      worker, other services, logs, data, and rollback image intact during qualification.
      Request separate authorization before activation. See the
      [proposal](tmp/tasks/dev/thingsboard-replay-errors-2026-10-24/evidence/release-proposal.json).

- [/] Diagnose the transient ThingsBoard transport response-queue interruption from October 24
  at 02:35 UTC. Use tenant-visible Kafka broker and coordinator evidence. Preserve queue state
  and retained logs. The HTTP callback times out after coordinator warnings. No Kafka repair is
  qualified. See the
  [log window](tmp/tasks/dev/thingsboard-replay-errors-2026-10-24/evidence/server-log-window.json).

- [ ] Diagnose the single tenant pod identity lookup timeout during Studio replay activation.
      The command exceeds its 20-second outer bound before database access. A later diagnostic
      returns the same UID and HTTP 200. Preserve the 15-second API timeout and captured
      evidence. Capture a new failure before changing credentials, routing, or deadlines. See
      the
      [access evidence](tmp/tasks/dev/studio-timeout-activation-2026-10-24/evidence/postgres-access-diagnosis.json).

- [x] Qualify repair of Studio's malformed `com.ihv.s3-mount.plist`. The file at
      `/Users/ihv/Library/LaunchAgents/com.ihv.s3-mount.plist` fails XML parsing at line 15,
      column 31. Preserve its hash and capture the loaded launchd definition and current mount
      before preparing a repair from the maintained template. Do not change the live file or
      mount without authorization. See the
      [parse receipt](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-02/evidence/studio-consumers.json).

- [ ] Install the qualified Studio S3 mount plist after separate authorization. Use the
      configuration-identical
      [candidate](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/com.ihv.s3-mount.candidate.plist).
      Recheck the original file hash, loaded job and mount before installation. Preserve
      wrapper bytes and the existing KeepAlive boolean. Qualify any job load separately.

- [x] Diagnose the retained Map alert-history count timeout. The initial aggregate hit its
      20-second server limit twice. All captured failing replay samples show
      `IO / DataFileRead`. The continuation's payload-free count takes 9.18 seconds with the
      same wait. Later heap and unchanged aggregate reads pass in 93 and 73 milliseconds.
      Capture a fresh failing read before changing SQL, indexes, or deadlines. Keep the
      original failure and limit. No I/O repair is proven or live change authorized. See the
      [continuation](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-01/README.md).
      The unchanged October 25 replay passes in 80 milliseconds. Close active investigation
      without a repair claim. Reopen on a fresh failure. See the
      [checkpoint](tmp/tasks/dev/todo-closeout-2026-10-25/README.md).

- [x] Triage the three retained failed `map-dagster-run-pod-health` Jobs from October 22 at
      15:30, 15:40, and 15:50 UTC. Each reports `BackoffLimitExceeded`. Capture Pod logs and
      compare later runs before choosing a repair or cleanup. Preserve workloads and alert
      state. No live change is authorized. See the
      [Job identities](tmp/tasks/dev/compatibility-retirement-2026-10-23/evidence/health-jobs-retained.json).
      Archived logs identify one upstream Pod in ImagePullBackOff. That Pod is now absent.
      Later health runs succeed. No monitor repair or cleanup is needed. Keep the image-pull
      cause unproven. See the
      [triage](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/job-triage-conclusion.md).

- [x] Diagnose the intermittent job-watcher fixture deadline failure. The complete-outcome case
      in `test_wait_job_failure_logging.py` exceeded its three-second deadline in a full gate.
      The script and fixture have no changes. Capture the blocked step before changing the
      deadline or watcher cleanup rules. See the
      [diagnostic record](tmp/tasks/dev/abstract-refactors-2026-10-21/slice-09/evidence/wait-job-timeout.md).
      The October 25 observer-error case times out twice. The bounded collector does not locate
      the blocked step. A traced replay passes in 0.536 seconds, and the unchanged full gate
      passes all watcher cases. Close this bounded investigation without a cause or repair
      claim. Keep the original deadline and reopen on a fresh failure. See the
      [capture](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/watcher-observed.json).

- [x] Diagnose the intermittent Mypy deadline failure in the negative typing fixture. The
      unchanged InfluxDB API case exceeded its 120-second deadline during the report slice.
      Host load was high when captured. Locate the blocked step before changing the fixture
      deadline. See the
      [diagnostic record](tmp/tasks/dev/abstract-refactors-2026-10-21/slice-04/evidence/typing-timeout.md).
      The October 25 focused checks pass unchanged. Close the bounded investigation without a
      cause or repair claim. Preserve the deadline and reopen on a fresh failure.

- [x] Diagnose the intermittent startup timeout in the PostgreSQL writer-guard fixture.
      `test_unfenced_start_preserves_upstream_arguments_and_status` timed out in the full gate
      and on startup replay 100. The unchanged focused suite and 500 traced starts pass.
      Capture the blocked step before changing the guard or its three-second test deadline. See
      the
      [diagnostic record](tmp/tasks/dev/abstract-refactors-2026-10-21/slice-01/evidence/writer-timeout.md).
      The October 25 focused checks pass unchanged. Close the bounded investigation without a
      cause or repair claim. Preserve the deadline and reopen on a fresh failure.

- [x] Qualify paired runtime and delivery-archive updates for the fourteen CronJob consumers
      with missing archive settings. Compare the Prometheus bridge runtime separately. Audit
      the installed external cluster monitor and local archive watchdog. Preserve notification
      transitions, outboxes, workloads, and retained evidence. Use isolated failure/recovery
      controls with SMTP acceptance and archive readback. Do not count the sorter's
      wrapper-only init as a sender-runtime update. Qualify pinned diagnostic images before
      reuse. See the
      [consumer audit](tmp/tasks/k8s/failure-alert-consumer-audit-2026-10-18/README.md). All
      fourteen guarded updates and the watchdog environment change pass readback. All ten
      approved messages have unique archive records and SMTP acceptance. Native and installed
      owner controls pass. Exact-identity cleanup removes only the three test Jobs. See the
      [rollout](tmp/tasks/k8s/failure-alert-rollout-2026-10-25/README.md).

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
  Preserve the original 45-candidate approval and 142-file snapshot. Resolve the
  [H4 validity and completion hold](tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md) through the
  existing [Map recovery task](map/TODO.md). Qualify a separate recovery manifest against
  explicit product identities, audit-backed aliases, distinct alternate products, and retired
  views. Require negative checks for missing, wrong-source, draft, ambiguous, and retired
  products. Keep the original restore verifier strict. Prove exclusive worker ownership before
  any activation. Do not reactivate the historical approval or infer H4 completion from its
  public object. See the
  [reconciliation record](tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md).
  A
  [frozen draft](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/recovery-manifest.frozen-draft.json)
  now passes historical identity and seven negative controls. Activation remains false. The
  [H4 trial proposal](tmp/tasks/dev/todo-closeout-2026-10-25/h4-trial-proposal.md) separates
  process memory from file cache before another full conversion. The original preflight hash,
  processing image digest and COG options now match the retained archive. Seventeen offline
  collector controls, server dry-run and both reviews pass. The
  [synthetic native Job](tmp/tasks/dev/todo-closeout-2026-10-25/h4-collector/README.md) awaits
  approval. Require native descendant cleanup evidence before the full-width trial. The
  executable strip trial still needs preparation and qualification. No trial runs. A separate
  [source-read guard](tmp/tasks/dev/todo-closeout-2026-10-25/h4-source-budget/README.md) passes
  twenty local controls and both reviews. It pins object identity, charges ranges before reads
  and stops queued reads after failure. Its strengthened
  [admission control](tmp/tasks/dev/todo-closeout-2026-10-25/h4-atomic-control/decisions.md)
  rejects the original code without a timing window. All twenty controls and both reviews pass.
  S3 transport, TLS and GDAL remain unqualified.

- [x] Qualify the maintained sorter template with a matching application image. The installed
      `e4ce7ced` image exposes `scripts.ihv_sorter`, while the maintained template calls
      `ingestion.sorter`. Preserve the deployed child arguments during alert maintenance.
      Publish and qualify a matching image before reinstalling the maintained template. See the
      [import evidence](tmp/tasks/k8s/failure-alert-consumer-qualification-2026-10-20/README.md#sorter-application-hold).
      Image `842bb2f28cc9c387eec8969b6dbd924a0de268e62fbdcff44634d15e085e8537` passes native
      source-hash, import and CLI checks. The deployed application stays unchanged. See the
      [receipt](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/sorter-qualification-result.json).

- [ ] Diagnose the local Docker failure-runtime control timeouts before using that path as a
      release gate. Two 25-second controls stop at different wrapper stages. A separate-process
      fixture also times out. Native cluster controls pass. Preserve the source-compilation
      stack and exact failed controls. Do not change wrapper behavior or deadlines without a
      repeatable cause. See the
      [qualification record](tmp/tasks/k8s/failure-alert-consumer-qualification-2026-10-20/README.md#local-control-limits).
      The October 25 exact-image replay reaches its outer limit at the first wrapper. Keep
      local release-gate use blocked. The arm64 host and amd64 image differ, but that does not
      prove a cause. See the
      [capture](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/docker-control.json). A later
      parent stack lands in stdlib source compilation before fixture startup. It does not
      identify a wrapper or spawn defect. Stop this sequence and retain the local gate hold.
      See the
      [stack](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/docker-parent-stack.json). A
      redesigned wrapper-entry capture locates the parent in `communicate`. A child-side
      capture locates source compilation during wrapper imports. The original 25-second child
      deadline still expires. These samples do not explain the full delay or prove an emulation
      cause. See the
      [phase record](tmp/tasks/dev/todo-closeout-2026-10-25/docker-phase/README.md). A later
      cache comparison lets four wrapper commands finish under their original deadlines. The
      outer capture ends during bridge validation, so the full result and cache-only repair
      remain unqualified. Preserve the sampled invalid bytecode headers. Stop this sequence
      without runtime or deadline changes. See the
      [cache record](tmp/tasks/dev/todo-closeout-2026-10-25/docker-compile-record/README.md).

### Cleanup and Recovery

### Deferred Tasks

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).
