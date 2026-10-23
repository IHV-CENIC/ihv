<!-- working-on: Qualify compatibility retirement before removing current operational paths. Keep the service-account TLS adapter until the cluster CA passes strict validation in each consumer. Keep upload baselines, flat replay fields, and explicit old-database query selection until current consumers and persisted data have retirement proof. Then remove each adapter with its obsolete tests. No live change is authorized by this item. See the [candidate audit](tmp/tasks/dev/simplify-docs-followon-2026-10-22/candidate-closeout.md). -->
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

- [/] Qualify compatibility retirement before removing current operational paths. Keep the
  service-account TLS adapter until the cluster CA passes strict validation in each consumer.
  Keep upload baselines, flat replay fields, and explicit old-database query selection until
  current consumers and persisted data have retirement proof. Then remove each adapter with its
  obsolete tests. No live change is authorized by this item. See the
  [candidate audit](tmp/tasks/dev/simplify-docs-followon-2026-10-22/candidate-closeout.md).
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
  - [ ] Reload only the replay worker after live change is authorized. Preserve delivery
        leases, attempts, outboxes, and retained logs. Require fresh image and container
        identity checks, graceful stop, complete log capture, and a prepared rollback. Keep
        this release step separate from local source and image qualification.
  - [x] Retain the service-account TLS adapter within tenant-user privileges. The provided CA
        chain still fails strict validation. Cluster CA repair is outside this work. Retirement
        remains conditional on strict checks passing in every consumer with a provided chain.
  - [ ] Prove upload-baseline replacement against current sources and destinations. Keep the
        baseline adapter and its tests until this gate passes.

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
