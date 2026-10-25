<!-- working-on: Build and qualify the replay-only timeout candidate on Studio after authorization. The local context changes one comparison in the exact running module. Keep the running worker, other services, logs, data, and rollback image intact during qualification. Request separate authorization before activation. -->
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

- [x] Qualify compatibility retirement and close the investigation with the accepted retention
      decision. Retire flat replay fields and the unused legacy-query transport. Retain scoped
      upload baselines and the CA-scoped TLS adapter as supported operational paths. Preserve
      current history access and retained data. See the
      [decision](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-08/README.md).
  - [x] Capture the October 23 read-only checkpoint. Strict TLS still rejects the cluster
        certificate. Studio retains 430,641 upload-baseline rows. Installed replay emits both
        field shapes. The bounded history query passes, but its full count times out. See the
        [retirement record](tmp/tasks/dev/compatibility-retirement-2026-10-23/README.md).
  - [x] Compare complete bounded history inventories. Map retains 1,489 delivery identities.
        The archive has 1,626 identities with no overlap. Keep the current `map-history` path.
        This does not prove the legacy transport is required. The unchanged aggregate now
        passes after metadata reads. No I/O repair is proven. See the
        [continuation](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-01/README.md).
  - [x] Retire flat replay fields and the legacy database-query transport from maintained
        source after the managed consumer audit and the user's confirmation of no outside
        consumers. Keep nested batch/ledger output, both current history sources, retained
        logs, and persisted data. See the
        [consumer qualification](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-02/README.md).
  - [x] Qualify an isolated replay upgrade with synthetic PostgreSQL 18.6 data. Preserve active
        leases, prior attempts, raw events, and other sinks. Verify failed-request retry,
        expired-lease recovery, graceful stop, rollback, and no duplicate deliveries. See the
        [release rehearsal](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-03/README.md).
  - [x] Build and qualify the replay-only release on Studio after the user's authorization.
        Candidate `flat-retirement-20261023-r2` adds one layer over the exact running image.
        Only `replay.py` changes. All seven isolated controls pass, including SIGTERM during an
        outstanding request. All ten production container identities remain unchanged. See the
        [Studio qualification](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-04/README.md).
  - [x] Reload only the Studio replay worker after the user's explicit authorization. Require
        healthy operation, canonical output, three real sink checks, unchanged other services,
        and preserved attempt/event samples. Keep full retained logs and rollback files. Record
        the completed rollout separately from image qualification. See the
        [Studio rollout](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-05/README.md).
  - [x] Retain the service-account TLS adapter within tenant-user privileges. The provided CA
        chain still fails strict validation. Cluster CA repair is outside this work. Retirement
        remains conditional on strict checks passing in every consumer with a provided chain.
  - [x] Accept scoped upload baselines as the current policy. Keep both databases, the carry
        path, and tests. No replacement or migration proof is claimed.
  - [x] Qualify the current upload-baseline dependency through fresh read-only checks. Four
        files per tree still need their approvals. Without the baseline, the installed selector
        selects those eight unchanged files again. Their S3 objects lack stored modification
        times. All 430,641 approval rows remain intact. Keep the adapter, carry path, and
        tests. At this checkpoint, the replacement gate remained open. See the
        [baseline qualification](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-06/README.md).
  - [x] Compare ordinary S3 timestamps with scoped approvals through eight synthetic controls.
        The timestamp candidate changes five upload decisions. Keep the current adapter and
        approval rules. The user accepted retention on October 24. No live metadata migration
        runs. See the
        [replacement comparison](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-07/README.md).

- [x] Qualify Kubernetes client 37 generated models before lifting the development cap. Client
      37.0.1 produces 79 type errors in nine callers. Those callers pass with retained client
      36.0.3. Check namespace-cleanup diagnostics, the semantic launcher, and Dagster scale and
      queue contracts. Keep live mutations separate from this qualification. See the
      [failed check](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-05/evidence/lint-final-rerun.log)
      and
      [focused pass](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-05/evidence/kubernetes-focused-mypy.log).

  - [x] Reproduce the recorded errors and repair one more Dagster diagnostic from the wider
        check. Permit client 37 while excluding client 38. All three type-check groups pass.
        The main suite passes 5,736 tests and skips eight. Both client versions pass all 151
        Dagster tests. All 30 launcher tests pass with client 37. Both reviews have no blocker.
        See the [qualification](tmp/tasks/dev/kubernetes-client-37-2026-10-24/README.md).

- [x] Qualify the recovered ThingsBoard replay errors from the October 23 Studio rollout.
      Eleven attempts fail, then succeed for the same event and sink. Use the retained attempt
      IDs and read-only source evidence to identify the causes. Keep rollout and Kafka
      diagnosis separate from this qualification. See the
      [record](tmp/tasks/dev/thingsboard-replay-errors-2026-10-24/README.md).
  - [x] Reproduce all ten timeout errors through the real storage verifier and shared GET
        transport. Accept positive fractional budgets and keep zero and negative budgets
        invalid. All 47 focused tests pass. The current Studio module reproduces the old guard
        failure. No live update runs.
  - [x] Correlate the HTTP 500 with a device-auth queue timeout and nearby Kafka coordinator
        warnings. The source timestamps align within milliseconds. No request ID proves the
        correlation. The coordinator failure's underlying cause remains unproven.

  - [x] Pass the final aggregate with 5,744 main tests, eight skips, and 151 Dagster tests.
        Both reviews have no blocker. Keep Studio image qualification and Kafka diagnosis as
        separate follow-ups. No live fix or rollout is claimed.

- [/] Build and qualify the replay-only timeout candidate on Studio after authorization. The
  local context changes one comparison in the exact running module. Keep the running worker,
  other services, logs, data, and rollback image intact during qualification. Request separate
  authorization before activation. See the
  [proposal](tmp/tasks/dev/thingsboard-replay-errors-2026-10-24/evidence/release-proposal.json).

- [ ] Diagnose the transient ThingsBoard transport response-queue interruption from October 24
      at 02:35 UTC. Use tenant-visible Kafka broker and coordinator evidence. Preserve queue
      state and retained logs. The HTTP callback times out after coordinator warnings. No Kafka
      repair is qualified. See the
      [log window](tmp/tasks/dev/thingsboard-replay-errors-2026-10-24/evidence/server-log-window.json).

- [ ] Qualify repair of Studio's malformed `com.ihv.s3-mount.plist`. The file at
      `/Users/ihv/Library/LaunchAgents/com.ihv.s3-mount.plist` fails XML parsing at line 15,
      column 31. Preserve its hash and capture the loaded launchd definition and current mount
      before preparing a repair from the maintained template. Do not change the live file or
      mount without authorization. See the
      [parse receipt](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-02/evidence/studio-consumers.json).

- [ ] Diagnose the retained Map alert-history count timeout. The initial aggregate hit its
      20-second server limit twice. All captured failing replay samples show
      `IO / DataFileRead`. The continuation's payload-free count takes 9.18 seconds with the
      same wait. Later heap and unchanged aggregate reads pass in 93 and 73 milliseconds.
      Capture a fresh failing read before changing SQL, indexes, or deadlines. Keep the
      original failure and limit. No I/O repair is proven or live change authorized. See the
      [continuation](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-01/README.md).

- [ ] Triage the three retained failed `map-dagster-run-pod-health` Jobs from October 22 at
      15:30, 15:40, and 15:50 UTC. Each reports `BackoffLimitExceeded`. Capture Pod logs and
      compare later runs before choosing a repair or cleanup. Preserve workloads and alert
      state. No live change is authorized. See the
      [Job identities](tmp/tasks/dev/compatibility-retirement-2026-10-23/evidence/health-jobs-retained.json).

- [x] Bind staged streaming sensor files to the existing file adapter. Remove nested workbook
      lifecycle from the query publisher. Preserve row conversion, format bytes, workbook
      limits, progress, cleanup, failure order, and atomic publication. See the
      [local record](tmp/tasks/dev/simplify-docs-followon-2026-10-22/README.md).

- [x] Own complete spatial assignment policy with one private evidence-bound decision record.
      Remove partial point and footprint interfaces. Preserve geometry calls, confidence,
      source scoping, review reasons, payload order, and input evidence. See the
      [local record](tmp/tasks/dev/simplify-docs-followon-2026-10-22/README.md).

- [x] Own complete review-action artifacts and private bound decisions. Remove partial input,
      report-file, and execution-report interfaces. Preserve decision precedence, filenames,
      artifact bytes, effect order, errors, and execution gates. See the
      [local record](tmp/tasks/dev/simplify-docs-followon-2026-10-22/README.md).

- [x] Own complete block-GDD dashboard content with one private template-bound chart builder.
      Remove partial overview, detail, and guide interfaces. Preserve IDs, payloads, ordering,
      layouts, source isolation, and tracked export bytes. See the
      [local record](tmp/tasks/dev/simplify-docs-followon-2026-10-22/README.md).

- [x] Own complete per-object extractor execution with private bound local inputs. Move shared
      callback types to recording config and remove the single-implementation execution
      protocol. Preserve admission, commands, output bounds, errors, temporary cleanup, and
      attachment order. Repair affected extraction-guide source links. See the
      [local record](tmp/tasks/dev/simplify-docs-followon-2026-10-22/README.md).

- [ ] Diagnose the intermittent job-watcher fixture deadline failure. The complete-outcome case
      in `test_wait_job_failure_logging.py` exceeded its three-second deadline in a full gate.
      The script and fixture have no changes. Capture the blocked step before changing the
      deadline or watcher cleanup rules. See the
      [diagnostic record](tmp/tasks/dev/abstract-refactors-2026-10-21/slice-09/evidence/wait-job-timeout.md).

- [ ] Diagnose the intermittent Mypy deadline failure in the negative typing fixture. The
      unchanged InfluxDB API case exceeded its 120-second deadline during the report slice.
      Host load was high when captured. Locate the blocked step before changing the fixture
      deadline. See the
      [diagnostic record](tmp/tasks/dev/abstract-refactors-2026-10-21/slice-04/evidence/typing-timeout.md).

- [ ] Diagnose the intermittent startup timeout in the PostgreSQL writer-guard fixture.
      `test_unfenced_start_preserves_upstream_arguments_and_status` timed out in the full gate
      and on startup replay 100. The unchanged focused suite and 500 traced starts pass.
      Capture the blocked step before changing the guard or its three-second test deadline. See
      the
      [diagnostic record](tmp/tasks/dev/abstract-refactors-2026-10-21/slice-01/evidence/writer-timeout.md).

- [/] Qualify paired runtime and delivery-archive updates for the fourteen CronJob consumers
  with missing archive settings. Compare the Prometheus bridge runtime separately. Audit the
  installed external cluster monitor and local archive watchdog. Preserve notification
  transitions, outboxes, workloads, and retained evidence. Use isolated failure/recovery
  controls with SMTP acceptance and archive readback. Do not count the sorter's wrapper-only
  init as a sender-runtime update. Qualify pinned diagnostic images before reuse. See the
  [consumer audit](tmp/tasks/k8s/failure-alert-consumer-audit-2026-10-18/README.md).

- [ ] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
      Preserve the original 45-candidate approval and 142-file snapshot. Resolve the
      [H4 validity and completion hold](tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md) through
      the existing [Map recovery task](map/TODO.md). Qualify a separate recovery manifest
      against explicit product identities, audit-backed aliases, distinct alternate products,
      and retired views. Require negative checks for missing, wrong-source, draft, ambiguous,
      and retired products. Keep the original restore verifier strict. Prove exclusive worker
      ownership before any activation. Do not reactivate the historical approval or infer H4
      completion from its public object. See the
      [reconciliation record](tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md).

- [ ] Qualify the maintained sorter template with a matching application image. The installed
      `e4ce7ced` image exposes `scripts.ihv_sorter`, while the maintained template calls
      `ingestion.sorter`. Preserve the deployed child arguments during alert maintenance.
      Publish and qualify a matching image before reinstalling the maintained template. See the
      [import evidence](tmp/tasks/k8s/failure-alert-consumer-qualification-2026-10-20/README.md#sorter-application-hold).

- [ ] Diagnose the local Docker failure-runtime control timeouts before using that path as a
      release gate. Two 25-second controls stop at different wrapper stages. A separate-process
      fixture also times out. Native cluster controls pass. Preserve the source-compilation
      stack and exact failed controls. Do not change wrapper behavior or deadlines without a
      repeatable cause. See the
      [qualification record](tmp/tasks/k8s/failure-alert-consumer-qualification-2026-10-20/README.md#local-control-limits).

### Cleanup and Recovery

### Deferred Tasks

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).
