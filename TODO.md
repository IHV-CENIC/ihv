# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Current Tasks

### Urgent

- [WAIT] Update the dependencies with known advisories in our images, and rebuild and roll out
  each image. [Advisories](tmp/tasks/k8s/version-audit-1222/README.md#first-run) On December 28
  we approved the auth rollout below. Wait: the map auth subtask.
  - [x] The Influx runtime pinned `certifi` 2026.7.22, which trusts emSign roots with leaked
        intermediate keys, and `urllib3` 2.7.0 with two high advisories. We pinned 2026.11.20
        and 2.8.1 and published `ihv-influx-runtime@sha256:0e315062…`, which the seven
        manifests now name. We applied the six CronJobs and the bridge at 03:16 UTC on December
        23, as routine applies. The new bridge Pod resumed from its watermark at 03:17 UTC with
        no gap. [Rollouts](tmp/tasks/k8s/version-audit-1222/README.md#december-23-rollouts)
  - [WAIT] The map auth service locked `better-auth` 1.7.14 with a high advisory, `hono`
    4.13.14 with six, and `@hono/node-server` 2.1.5 with two. We locked 1.7.31 and 2.1.13, and
    the audit then moved `hono` to 5.0.5 and `nodemailer` to 11.1.0. Job 213661 published
    `ihv-map-better-auth@sha256:fd1130d5…`, which `map/k8s/better-auth.yaml` now names. On
    December 28 we approved the rollout, although `hono` 5 and `nodemailer` 11 are major
    versions. First check the image in a copy: the health and session endpoints, and one test
    mail to our own address. Then apply the Deployment from `HEAD`, check a real sign-in, and
    roll back to the old digest on a failure. We applied it at 02:33 UTC on December 28. The
    health and session endpoints gave 200, and a wrong sign-in gave 401. The test password
    reset sent no mail, because no account has our address. Left: a real sign-in with our
    account. [Rollout](tmp/tasks/dev/decisions-1228/README.md#map-auth-decision-12) The service
    and the frontend log no sign-in requests, so only our own sign-in shows it. Wait: our
    sign-in to the map with our account.
  - [x] The map frontend locked `vite` 8.3.5, whose development server allows remote code
        execution when it listens on the network. We locked 8.4.5 and rolled out
        `ihv-map-frontend@sha256:5f3f8e28…` at 21:48 UTC on December 22.
        [Fixes](tmp/tasks/k8s/version-audit-1222/README.md#advisory-fixes)
        [Rollout](tmp/tasks/k8s/nginx-patch-1222/README.md#map-frontend-vite-rollout)

- [WAIT] Confirm the first replacement writer Pod after a failure. Check that it gets the
  destination lock, loads the saved proofs, and continues with the next unproven batch. Record
  the lock wait. Wait: the next failed East writer Pod.

- [WAIT] Verify the Pacific mirror of West ihv-data. Keep the West refresh and its writers
  active. Reuse the existing Pacific claim and paths, retain replaced files and disable
  destination deletions. East passed its independent readback on December 12 and runs daily. We
  enabled Pacific on December 22 to run the missed copy. Before using Pacific for recovery,
  verify the full receipt with an independent destination-only reader.
  [December 11 run](tmp/tasks/dev/backup-retries-1210/README.md#cronjob-run-of-december-11)
  [Natural copy](tmp/tasks/dev/east-natural-copy-1205/README.md) Since January 1 its freshness
  and run-failed alerts pause while `rook-pacific` reports `PG_AVAILABILITY`, and for two days
  after the flag clears; see `k8s/monitoring/MONITOR_COVERAGE.md`. Wait: NRP repair of the 5
  incomplete placement groups of `rook-pacific`.
  - [x] Track Job `ihv-data-mirror-pacific-29965573` through its 72-hour deadline on December
        25 at 17:50 UTC. The read-only and write probes passed, the original lock was free and
        the Job started on the original claims with requests of one CPU and 2 GiB. The daily
        schedule remains at 10:13 UTC with overlapping runs forbidden.
        [Resumption record](tmp/ihv-health-evidence/ihv-pacific-resume-20261222-174837/README.md)
        Since 18:11 UTC on December 22 its 8 checkers wait on the Pacific metadata server,
        which still reports 5 incomplete placement groups and slow metadata I/O.
        [Stall](tmp/tasks/dev/pacific-mirror-stall-1223/README.md) The Job moved 0 B until the
        deadline, and it failed with `DeadlineExceeded` at 17:51 UTC on December 25. Pacific
        Ceph still had 5 incomplete placement groups. The run of December 26 stalled the same
        way after its inventory, and it failed at its deadline at 06:13:08 UTC on December 27.
        At 09:05 UTC Pacific Ceph still had 5 incomplete placement groups. The runs of December
        28 and 29 stalled the same way. On December 29 at 19:02 UTC `rclone` waited in
        `ceph_mdsc_wait_request` with 104 B written, and Pacific Ceph still had 5 incomplete
        placement groups.
        [Run of December 29](tmp/tasks/dev/mirror-pacific-1229/README.md#run-of-december-29)
        The run of December 30 printed `0 B / 0 B` each minute after its inventory. At 15:51
        UTC its 8 checkers waited in `ceph_mdsc_wait_request`, and Pacific Ceph still had 5
        incomplete placement groups.
        [Run of December 30](tmp/tasks/dev/mirror-stats-rollout-1229/README.md#first-runs-of-december-30)
        [Deadline](tmp/tasks/dev/pacific-mirror-stall-1223/README.md#deadline-on-december-25)
        Since January 1 the Ceph preflight stops each Pacific run with exit 3 in its first
        seconds while `rook-pacific` reports unavailable placement groups, in place of a stall.
        [First preflight stop](tmp/tasks/storage/s3-mirror-rollout-0101/README.md#watch)
  - The previous retry expired on December 2. Pacific Ceph reported slow metadata I/O and five
    incomplete placement groups on December 3. The December 22 probes tested client access.
    [Retry end and health](tmp/tasks/dev/pacific-retry-end-1202-jHLagzzP/README.md),
    [client trace](tmp/tasks/dev/pacific-client-trace-0354-20261130-CxjiJWFQ/README.md), and
    [lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).

- [WAIT] Remove the two paused Nextcloud folder connections in the `johngraham` account on the
  Mac Studio. The paused client there most likely still lists the archive `IHV` and the NVMe
  `IHV-UPLOAD` as two-way sync folders. We moved their old sync databases into a hold, so a
  resumed client starts a first sync, which deletes nothing. We stay out of that account.
  [Client](tmp/tasks/storage/mac-disk-dedup-1225/README.md#items-3-and-11-the-sync-trace-and-the-nextcloud-client-december-28)
  Wait: someone signed in to that account.

- [x] Decide how CI Pods avoid `gpn-cisco2-nautilus.greatplains.net`. Three `test` jobs on
      December 26 ran on this Intel Xeon E5-2680 v3 node, and each failed: one at the 30-minute
      limit, two with 27 and 40 setups that timed out at 30 s, mostly test PostgreSQL starts.
      Each run on another node passed. Option 1: a new exclusion record with the hold
      `ci-runner-jobs`. Option 2: a rule in `k8s/ci/runner-values.yaml` that avoids the label
      `feature.node.kubernetes.io/cpu-model.id=63` on all 34 Haswell nodes. The retry of 10:15
      passed on another Haswell node, so the fault follows the host and option 1 fits better.
      On December 28 we chose option 1: a `workload` record that holds `ci-runner-jobs`, with a
      review within 14 days. One runner upgrade carries it, with the release of `patternlab`,
      the `us-west` preference of the runner and its job Pods, and both digests of the check
      image. The live runner list also still holds `patternlab.calit2.optiputer.net`, which the
      December 26 node review released, so the next runner upgrade carries that change too.
      [Record](tmp/tasks/dev/ci-test-timeout-1226/README.md#third-slow-run-pipeline-100194)
      Commit 8f7067355 adds the record, with review on January 11, and we published the
      registry on December 28.
      [Records](tmp/tasks/dev/decisions-1228/README.md#node-records-decisions-9-and-10) Done:
      we approved the runner upgrade on December 30, after a fourth slow run there. Revision 12
      of the runner release went live at 23:01 UTC. The job Pods avoid `gpn-cisco2` and 11 more
      hosts, and `patternlab` left the list. A retried `test` job passed on another node.
      [Upgrade](tmp/tasks/dev/decisions-1228/README.md#runner-upgrade-decision-14)

- [ ] Decide how CI Pods avoid `gpn-cisco1-nautilus.greatplains.net`. On December 30, job
      217272 of pipeline 101375 ran there, and 67 test setups timed out at 30 s, as on
      `gpn-cisco2`. The same commit passed `check_commit lint test` here. This node has the
      Intel Xeon E5-2680 v3 of `gpn-cisco2`, which holds `ci-runner-jobs` since December 30.
      Option 1: a `workload` record that holds `ci-runner-jobs`, as for `gpn-cisco2`. Option 2:
      the rule on the Haswell label `feature.node.kubernetes.io/cpu-model.id=63` from
      December 28. A second slow host of this model gives option 2 a new reason.

- [WAIT] Replace the Pacific ThingsBoard copy `thingsboard-postgres-pacific`. It needs WAL
  segment `0000000B00000090000000CD`, which the primary removed, and it has no archive since
  December 22. So it cannot catch up, and `thingsboard-mirror-refresh` failed each run from
  16:40 UTC on December 25. The South-East copy refreshes, and four copies stream with no lag.
  A new base backup needs the deletion of the Pacific claim, and Pacific Ceph still has 5
  incomplete placement groups. On December 28 we chose option 2, then option 3.
  [Record](tmp/tasks/sensors/thingsboard-pacific-wal-gap-1226/README.md#options) Wait: the
  subtasks below.
  - [x] Leave `thingsboard-postgres-pacific` out of `thingsboard-mirror-refresh`, so the Job
        stops failing for a known cause. Keep its claim. Commit ffdc27dcc went live at 02:26
        UTC on December 28, and the run of 04:40 UTC passed with the South-East copy.
        [Refresh](tmp/tasks/dev/decisions-1228/README.md#thingsboard-mirror-refresh-decision-1)
  - [WAIT] Replace the Pacific copy with a new base backup. Wait: the NRP repair of
    `rook-pacific`, and our approval to delete the claim `thingsboard-postgres-pacific-1`.
  - [WAIT] Give each ThingsBoard copy a restore path from the WAL-G archive of the primary, so
    that a copy that falls more than 4 GB behind can still catch up. The operator reads only a
    Barman Cloud archive, and NRP has no Barman Cloud plugin. On December 28 we chose options A
    and C.
    [Options](tmp/tasks/sensors/thingsboard-pacific-wal-gap-1226/README.md#restore-path-for-the-copies-options-december-28)
    Wait: subtask A.
    - [x] C: the primary keeps `wal_keep_size` 8GB on WAL volumes of 20 GiB, about 42 hours of
          WAL. The copies keep 4GB on their 10 GiB volumes. Commit 51da222ea, applied at 23:52
          UTC on December 28 with no restart.
    - [WAIT] A: a catch-up step from the WAL-G archive. When a woken mirror needs WAL that the
      primary removed, it fetches the missing segments into the `pg_wal` of the hibernated copy
      with `wal-g wal-fetch`, then wakes the copy. Each run needs our approval until we approve
      the tool. Built: `storage.recovery.walg.walg_catchup` in the WAL-G image,
      `sensors.thingsboard.mirror_catchup` for the Job, and `missingSegment` in the refresh
      receipt. The `ihv-wal-g` build `ec2df6ba` went live on all 24 WAL-G objects on
      December 29. Next: a qualification run with our approval, on a hibernated mirror such as
      South-East. Then the docs of the restore path.
      [Build](tmp/tasks/sensors/thingsboard-pacific-wal-gap-1226/README.md#build-of-option-a-december-28),
      [rollout](tmp/tasks/storage/walg-rollout-1229/README.md) Wait: our approval of the
      qualification run.

### Priority

- [/] Recover from stalled image pulls by the outcome of each workload, as we decided on
  January 1: frequent checks end the run, other CronJobs and Deployments get a new Pod, and
  databases and Dagster runs are reported. From December 28 to 31 pulls stalled on a few nodes,
  and a stalled Pod lost its run. [Record](tmp/tasks/dev/pull-stalls-0101/README.md)
  - [x] Give the six restart CronJobs a Job deadline and a Pod deadline, in commit 0103b47ee.
  - [x] Scale the pull budget with the image size (`k8s.images.pull_budget`,
        `k8s/config/image-sizes.json`), and use it in the Pod deadline test.
  - [x] Add `k8s.failure_logging.pull_stall_recovery`, its CronJob and Roles, the alert
        `IHVPodImagePullStalled`, and the eviction policy of six daily and weekly CronJobs.
  - [x] Publish the failure runtime image and roll it out. Apply the six restart CronJobs, then
        the recovery: one run with `--dry-run` in a copy first, then the CronJob. Qualify an
        eviction with a probe Job whose image cannot be pulled. On January 2 a live eviction on
        `bb8277e3…` got HTTP 415, because the in-cluster client sent a body without a JSON
        type. Runtime `1e96b475…` of the fix `97eed4e75` qualified, and since 01:04 UTC it runs
        in the 16 CronJobs of both stages, the recovery, and the two mcp restart CronJobs. A
        second live check evicted twice and then reported. The 16 objects that write data keep
        `305f68e3…`.
        [Rollout](tmp/tasks/dev/pull-stalls-0101/README.md#second-runtime-january-2)
  - [WAIT] Read the first runs of the restart CronJobs and the alert digest on `1e96b475…`.
    Wait: their next runs, the digest at 11:00 UTC on January 2 and the restarts at 02:00 to
    05:00 UTC on January 3 (`rollout2/watch-long/`).
  - [x] Add a pull path probe (`k8s.nodes.pull_path_probe`): DNS, TCP, TLS, token, manifest,
        and blob throughput against both registries, and the MTUs.
  - [x] Run the probe on the pas and MGHPCC nodes of December 29 and on control nodes, and
        review those records early. On January 1 at 23:17 to 23:35 UTC seven of the eight nodes
        pulled our new runtime fresh in 2.0 to 3.1 s and downloaded the base layer at 9 to 32
        MB/s from NRP S3 West and CloudFront, like the controls. So the fault is gone, and its
        cause stays unknown. With our approval we released `gpu-05`, `gpu-11`, `pas.char`,
        `pas.hous`, `pas.port`, and `pas.reno`. `pas.losa` and `pas.losa2` keep their review on
        January 5. [Review](tmp/tasks/dev/node-review-0101b/README.md)

- [/] Second pass: simplify and speed up our workflows, as we asked again on December 30. The
  decisions at the end of the first pass hold: no affected-test selection, no CI sharding, and
  no retirement list. The pass ended after 22 slices on December 31, when each candidate left
  needed our approval or a design choice, or kept a wait that its test proves.
  [Record](tmp/tasks/dev/simplify-goal-1230-pass2/README.md#candidate-list) On December 31 we
  chose each waiting subtask, and we added two tasks: the scripts out of our manifests and the
  shared test fakes.
  - [x] Run the frontend build in the lint job, and install only the npm packages of each CI
        job.
  - [x] Correct the stale rules in the docs and skills: the Mac Studio fast-forward, the image
        list of the skill `rollout`, a Dagster rebuild that no longer happens, and an old path.
  - [x] Run `initdb` and the PostgreSQL tool check once in each test process.
  - [x] Apply the removal of the three WAL archive alerts that cannot fire, and of the archiver
        series that only they read, as we approved on December 31. Since December 22 the
        archive command of CloudNativePG stores nothing and always succeeds, and the WAL-G
        checks prove the archive. The five files went live from `33aa47e3d` at 06:15 UTC on
        January 1, and the three rules keep 5, 10, and 5 alerts, as the commit holds.
  - [x] Copy files with a shell `cp` wrapper in the Finder metadata test of the build contexts.
  - [x] Fail each test that reaches a host outside this machine, and give the five tests that
        did a test double or stand-in keys.
  - [x] Roll out the Ceph preflight of the mirror copy, as we approved on December 31. The copy
        stops before it starts when Ceph reports unavailable placement groups in the cluster of
        its source or destination claim. Publish the `s3-mirror` image with
        `REVIEW_IMAGE_FILTER=s3-mirror` and pin it in the East and Pacific mirror CronJobs, as
        the skill `rollout` says. The same publish carries the proof of the regional copies
        below. [Rollout](tmp/tasks/storage/s3-mirror-rollout-0101/)
    - [x] Pin `ihv-s3-mirror@sha256:82f6867f…` from `6eb5fe5bd` in `5b0525c36`, and apply it to
          both mirror CronJobs at 06:37 UTC on January 1. A copy of the East mirror passed the
          image check.
    - [x] Read the first runs of January 1. Both Jobs started at 10:13 UTC, without a refused
          create. East checked 1,422 new or changed files by checksum, reused the proofs of the
          other 1,099,293 files (9.39 TB in all), and wrote its receipt at 11:25 UTC. Pacific
          stopped at 10:13:26 UTC with exit 3, because `rook-pacific` still reported
          unavailable placement groups. The missed slot of December 31 has no cause on record.
          [First runs](tmp/tasks/storage/s3-mirror-rollout-0101/README.md#watch)
  - [x] Check that each relative link in our Markdown reaches a tracked file and heading, and
        fix the 57 links that did not.
  - [x] Run the shell test scripts as pytest tests, so they run beside the Python tests.
  - [x] Parse test manifests with the C loader of libyaml, and share one list of tracked YAML
        files.
  - [x] Hide the service-account token of the CI check Pod from each test, as on our Mac.
  - [x] Correct the CI rule that a test cannot reach the cluster API.
  - [x] Run the three Mypy groups at the same time.
  - [x] Search the whole checkout for a removed name before the commit, as the skill `land` now
        says.
  - [x] Correct the wait of the check image pin. The runner upgrade of December 30 did not add
        the new digest.
  - [/] Compare only sizes in the nightly sync `ihv-s3-to-cephfs-nightly`, and sizes and
    modification times each Sunday (UTC), as we chose on December 31. On December 31 the sync
    ran 3 h 21 min, nearly all of it one S3 `HEAD` for each of 853,000 unchanged objects. Each
    weeknight run now uses 32 checkers and sends no `HEAD`. The Sunday run keeps the old
    comparison and its 8 checkers.
    [Probe](tmp/tasks/storage/s3-cephfs-checkers-1231/README.md#options-for-us)
    - [x] Apply `storage/k8s/s3-to-cephfs-cronjob.yaml` from `be79943df` at 15:27 UTC on
          December 31. The nightly CronJob keeps its live failure runtime `305f68e3…`, because
          the roll of the Python 3.15.3 runtime to objects that write data waits for our
          approval. Pipeline 101519 passed.
    - [WAIT] Read the first two runs. The size-only run of January 1 took 12 min, from 02:00 to
      02:12 UTC. It copied 1,422 new files (171 MiB) and deleted none.
      [Log](tmp/tasks/storage/s3-cephfs-checkers-1231/first-run-0101/sync.log) Wait: the Sunday
      run at 02:00 UTC on January 3.
  - [x] Refresh the run times in `TESTING.md` with the pipelines of December 31.
  - [x] Run the Mypy groups one after another again: the parallel gate saved no time in CI.
  - [x] Give the two macOS mount shell tests a short `sleep`, as their fakes answer at once.
  - [x] Consolidate the repeated test fakes, as we chose on December 31, and keep the full scan
        of Cisco Secure Endpoint on our Mac. The main suite writes 1,114 fakes in 619 tests,
        and only 303 of them have their own content. The scanner checks each new file at its
        first run, 130 to 300 ms, but a hard link to a checked file starts in 4 to 5 ms.
        [Record](tmp/tasks/dev/test-fakes-consolidation-1231/README.md)
    - [x] Write each test fake through `write_executable` or `copy_executable`.
    - [x] Let `write_executable` hard-link each content that the test process already wrote.
    - [x] Move the fake bodies that two or more test files define into `tests/support`: the
          refusing `kubectl` of three image test files, and six argument loggers. The other
          shared bodies are one-line `exit` stubs, as short as a helper call.
  - [/] Compare each compute log of the regional S3 artifact copies by the MD5 of both listings
    each night, and download every log each Sunday (UTC), as we chose on December 31. On
    December 31 Central took 99 min and East 73 min to download all 129,654 logs on both sides.
    A read-only probe found the download nearly the whole run. The state archives keep a
    nightly download. Publish `s3-mirror` and pin it in both CronJobs with the preflight above.
    [Probe](tmp/tasks/storage/regional-artifact-proof-1231/README.md)
    - [x] Pin the same image in `regional-s3-artifacts.yaml`, and apply both CronJobs at 06:37
          UTC on January 1. They keep their live failure runtime `305f68e3…`, because the roll
          of the Python 3.15.3 runtime to objects that write data waits for our approval.
    - [WAIT] Read the first runs of the nightly MD5 proof. Wait: the runs at 05:37 and 05:47
      UTC on January 2.
  - [x] Load the shared ThingsBoard group in a resource alert replay case only when the case
        checks one of its alerts.
  - [/] Move the inline scripts of our manifests into tracked script files, as we chose on
    December 31: 104 scripts in 66 manifests that day, and 110 on January 1. Each script
    reaches its container through a ConfigMap from a kustomize `configMapGenerator` with a
    hashed name, so ShellCheck and the tests read each file, and a script change shows in the
    Pod template. `tests/k8s/test_manifest_scripts.py` lists the manifests that still hold an
    inline script, and fails on a new one.
    [Record](tmp/tasks/k8s/manifest-scripts-1231/README.md)
    - [/] Let our manifest tools render a kustomize folder from a commit. `apply_committed`
      renders a folder and refuses a single file of it. `derived_job`, `apply_image_pin`, and
      `verify_image` read the render of the folder of a file. Next, with each move: the suspend
      and restart apply scripts, the template renderers, the deploy scripts that apply a
      working file, and the build recipes of `image_push_pipeline`. Keep `metadata.namespace`
      in each workload file, for `live_drift` and the admin change watch.
      [Tool map](tmp/tasks/k8s/manifest-scripts-1231/README.md#tool-map)
    - [/] Move the scripts of the 39 one-off Jobs and Pods that are not live. They need no
      rollout. The Dagster East readback moved first, to
      `storage/k8s/dagster-artifacts-east-readback/`. ShellCheck found two `grep -q` pipes that
      `pipefail` can fail at random, and we fixed them. 37 of the 39 moved by January 1. Two
      stay inline.
      `sensors/thingsboard/diagnostics/thingsboard_fleet_recovery/history-render.py` renders a
      Job from `sensors/reconciliation/k8s/sensor-history-backfill.job.yaml` and edits its
      inline script. `vision/scripts/mirror_sam3_to_s3.sh` applies
      `vision/k8s/sam3-mirror-job.yaml` alone with `kubectl apply -f`. Each needs its tool
      changed first.
    - [ ] Move the scripts of the 16 templates, and let each renderer make the hashed
          ConfigMap.
    - [ ] Move the scripts of the 11 live manifests. Apply each that writes no data after a
          clean diff. Those that write data wait for our approval.

- [x] Simplify and speed up our workflows, as we asked on December 30: up to 25 slices, one
      commit for each. Make the checks faster, remove duplicate code, add checks for past
      failures, and question rules with old premises.
      [Record](tmp/tasks/dev/simplify-goal-1230/README.md)
  - [x] Run each test group of the Prometheus resource replay as its own test.
  - [x] Remove the stale CVAT shim copies that `42546f5ef` restored, and stop such a restore in
        the pre-commit hook.
  - [x] Skip the 15 s rclone retry wait in the upload resume test.
  - [x] Scan for image digests only in files that hold `@sha256:`.
  - [x] Run Prettier, ShellCheck, and `node --check` in parallel in `make lint`.
  - [x] Replay the waggle query worker deadline with a 1 s alarm.
  - [x] Make 8 the default of `TEST_WORKERS`.
  - [x] Correct the TESTING.md risk about React component tests.
  - [x] Mark each failed data-protection Job that a later run of its CronJob recovered.
  - [x] Remove the fallbacks for a missing Dagster from five Dagster modules.
  - [x] Remove the ConfigMap archive of December 9 and its lint and scan exclusions.
  - [x] Refuse a `shared_commit` hunk that joins our lines to a paragraph of another session.
  - [x] Remove three unused shell helpers that we approved on December 30.
  - [x] Remove the `DELETE=1` mode of `storage/macos/mirror.sh`.
  - [x] Remove the September 6 probes of the backup lock and the legacy sort.
  - [x] Keep only the latest result in the daily data-protection check item.
  - [x] Poll the restored server each 0.2 s in the WAL-G restore check tests.
  - [x] Add the hunk guard and the index gotchas to the skill `land`.
  - [x] Record our five keep decisions of December 30 in the Analysis decisions log.
  - [x] Correct which workers package the Splat feature and validation helpers in
        `splat/BASELINE.md`.
  - [x] Share one Mypy cache across the worktrees of `check_commit`.
  - [x] Refresh the run times in `TESTING.md` after the full check of `3d1b7bd29`.
  - [x] Count the helpers of `map/frontend/test/support/` as test code in the Analysis index.
  - [x] Merge the duplicate state writer, file check, SHA-256, Pod read, plan approval, and S3
        missing-key code that we approved on December 30.
  - [x] Share the code of the other duplicate groups that we approved on December 30, and
        record our keep decisions for the rest.

- [WAIT] Mirror the whole `ihv-cenic` bucket outside the West Ceph cluster, in the private,
  versioned East bucket `ihv-cenic-mirror`. The CronJob `s3-bucket-mirror-east` copies without
  deletes and checks every West object. The seed Job `s3-bucket-mirror-east-seed` started at
  15:07 PT on December 22 (about 21 TiB, up to five days). Next: enable the daily schedule
  after it passes. [Mirror](storage/regional-s3-artifacts.md#whole-bucket-mirror-in-east) On
  December 28 we approved a new seed run from the CronJob, and the daily schedule after it
  passes. The seed Job copied 928 GiB by 00:53 UTC on December 23, and 7.73 TiB of the 7.95 TiB
  that it had listed by 05:22 UTC on December 24. A disruption ended that Pod, and the Job
  ignores such a Pod. Its second Pod started at 22:30 UTC on December 24 and had moved 11.43
  TiB of the 11.73 TiB that it had listed by 22:45 UTC on December 26, at 13 to 44 MiB/s. The
  Job deadline stopped it at 23:07:45 UTC on December 27. At its last line, 23:00:10 UTC, the
  second Pod had moved 13.539 TiB of the 13.647 TiB that it had listed, and 5 objects had
  failed with HTTP 502. Its failure wrapper kept the log under the resource name
  `s3-bucket-mirror-east`. [Seed](tmp/tasks/storage/bucket-mirror-seed-1227/README.md) A new
  seed Job from the CronJob skips each object that matches, so it copies only the rest. At
  00:13 UTC on December 30 `s3-bucket-mirror-east-seed-4` failed with `BackoffLimitExceeded`
  after 7 tries on the old image. Its last check matched 2,566,391 objects and found 4 Dagster
  logs that West wrote during the run. Wait: the subtask below.
  - [x] Copy and check again each object that the one-way check finds missing, changed, or
        unread. On December 29 four Pods of `s3-bucket-mirror-east-seed-4` failed, because each
        check found 5 to 335 objects that West wrote during the run. `9981d9a75` adds the
        catch-up, pipeline 101051 published `ihv-s3-mirror@sha256:ec6c419a…`, and `63dbc0e9a`
        pins it. A check Pod showed the committed script in the image.
        [Seed](tmp/tasks/storage/bucket-mirror-seed-1229/README.md)
  - [WAIT] Apply the CronJob from `63dbc0e9a`. The apply also moves it to failure runtime
    `2783c09b`, so it waits with the runtime rollout to objects that write data. Then start a
    new seed Job from the CronJob, and enable the daily schedule after it passes. Wait: our
    approval.

- [/] Update or hold each open finding of the first dependency audit: 43 image updates in our
  major lines, 9 newer major lines, 38 PyPI pins or bounds, and 26 npm direct dependencies. The
  three holds keep the PostgreSQL and PostGIS major lines until March 22. The CVAT server and
  UI images are behind v2.87.0. On December 28 we made the choices in the items below.
  [First run](tmp/tasks/k8s/version-audit-1222/README.md#first-run)
  - [x] Development tools: Prettier 3.10.3, markdownlint-cli2 0.25.0, and `cryptography` 51.0.1
        pass their checks. New holds keep `jupyterhub` on the major line of the hub chart,
        `cvat-cli` and `cvat-sdk` on the CVAT server version, and Pillow 13.0.0 until a fixed
        release exists.
        [Batch 1](tmp/tasks/k8s/version-audit-1222/README.md#batch-1-development-tools)
  - [WAIT] Pin a rebuilt check image in `.gitlab-ci.yml`. Job 213520 published
    `ihv-ci-check@sha256:64d2c08f…` with `django` 6.1.4, `filelock` 4.7.0, `tornado` 6.6.2, and
    `cryptography` 51.0.1. The runner allows only the pinned digest, so a runner upgrade that
    allows both digests comes first. The runner upgrade of December 30 did not add it, and the
    live runner still allows only `16d20a88`. The image of job 213520 also predates the Dagster
    pins of `c7cdf9eca`, so a new build comes first. Until then each check job installs the
    newer requirements at its start: about 12 s of the 26 s prepare step of test job 217423.
    Pin the new digest after the upgrade, and drop the old one at the next upgrade.
    [Check image](tmp/tasks/k8s/version-audit-1222/README.md#check-image) Wait: our approval of
    a runner upgrade that allows the digest of the new build.
  - [x] Dagster, Influx runtime, and sensor pins: `dagster` 1.13.35, SQLAlchemy 2.0.59,
        `rasterio` 1.5.2, `python-dateutil` 4, `reactivex` 6, `paho-mqtt` 2.2.0, and `numpy`
        2.5.5 pass their tests. A new hold keeps SQLAlchemy off 2.1, which needs psycopg 3.
        [Batch 2](tmp/tasks/k8s/version-audit-1222/README.md#batch-2-dagster-influx-runtime-and-sensor-pins)
  - [x] Let the audit read pip pins in Dockerfiles, such as `rasterio` in `Dockerfile.dagster`,
        and every requirements file. It finds 34 more PyPI findings.
        [Requirement sources](tmp/tasks/k8s/version-audit-1222/README.md#requirement-sources)
  - [x] PostGIS archive pins: `barman` 3.21.0, `boto3` and `botocore` 1.45.7, `s3transfer`
        0.19.5, `urllib3` 2.8.1, and `python-dateutil` 4 built as
        `ihv-map-postgis@sha256:105c29bf…`. On December 28 we approved the staged rollout. On
        December 29 the East and Pacific replicas took it at 18:11 and 18:13 UTC, and a
        switchover made `-3` the West writer at 18:17 UTC. The old writer `-1` stayed in
        shutdown for 10 minutes, until the probe restarted the WAL-G receiver that held it, and
        was ready at 18:28 UTC. Replication and the WAL-G archive lost nothing.
        [Batch 3](tmp/tasks/k8s/version-audit-1222/README.md#batch-3-postgis-archive-pins)
        [Rollout](tmp/tasks/k8s/postgis-rollout-1229/README.md)
  - [x] Splat pins and two holds: `pyyaml` 6.0.5 in both splat images, and holds for OpenCV
        4.10.0.84, which Nerfstudio 1.1.5 requires, and the Alpine `s3transfer` 0.17.1.
        [Batch 4](tmp/tasks/k8s/version-audit-1222/README.md#batch-4-splat-pins-and-two-holds)
  - [x] Notebook `boto3`: the SAM3 and YOLO notebook files and their environment checks name
        1.45.7. [Batch 5](tmp/tasks/k8s/version-audit-1222/README.md#batch-5-notebook-boto3)
  - [x] Map frontend packages: 13 of 14 on their newest release, and a React chunk group that
        keeps the entry chunk under 500 kB. MapLibre moves to 6.8.0, the newest release that
        fits.
        [Batch 6](tmp/tasks/k8s/version-audit-1222/README.md#batch-6-map-frontend-packages)
  - [x] Decide whether the upstream MapLibre worker file gets its own size limit. MapLibre 6.9
        and later ship worker assets of 506 to 557 kB, above the 500 kB limit of the map build.
        On December 28 we chose a limit of 600 kB for that worker asset only. Every other asset
        keeps 500 kB. Then drop the hold, and move MapLibre to its newest release. Commit
        4922ef5e1 moves MapLibre to 6.23.1 with the 600 kB limit for its worker. The frontend
        `ihv-map-frontend@sha256:56a062d0…` went live at 03:18 UTC on December 28, and the site
        served its worker of 506,836 bytes and each chunk.
        [Images](tmp/tasks/dev/decisions-1228/README.md#images)
  - [x] Splat viewer and tools: `three` 0.188.0 and `splat-transform` 3.13.1, with
        byte-identical SPZ and composed PLY outputs.
        [Batch 7](tmp/tasks/k8s/version-audit-1222/README.md#batch-7-splat-viewer-and-splat-tools)
  - [x] Auth service majors: `hono` 5.0.5 and `nodemailer` 11.1.0 pass the Node suite on
        PostgreSQL and send the same SMTP message.
        [Batch 8](tmp/tasks/k8s/version-audit-1222/README.md#batch-8-auth-service-majors)
  - [x] Speech image: NeMo 3.1.0, `huggingface-hub` 2.8.0, and `peft` 0.22.0 resolve, pass
        `pip check`, and import SALM. The model load waits for the rollout.
        [Batch 9](tmp/tasks/k8s/version-audit-1222/README.md#batch-9-speech-image)
  - [x] Nerfstudio notebook image: the newest Jupyter releases for its Python 3.10, with holds
        on JupyterLab 4.6.7, Notebook 7.6.6, and Jupyter Builder 1.3.0.
        [Batch 10](tmp/tasks/k8s/version-audit-1222/README.md#batch-10-nerfstudio-notebook-image-and-auth-pin)
  - [WAIT] Vision PyPI findings: 38 open in the SAM3 shim, the YOLO26 shim, the serverless
    gateway, and the semantic launcher. The three shims share one FastAPI stack, and other
    sessions change `vision/cvat/` often. Wait: one batch for all five files, with a GPU check
    of `torch` 2.16.0 in the SAM3 shim.
    [Vision](tmp/tasks/k8s/version-audit-1222/README.md#vision-findings)
  - [WAIT] `boto3` 1.44.19 in `Dockerfile.s3-mirror`. Wait: the end of the mirror seed that
    runs on this image.
  - [x] Roll out the speech image of batch 9, `ihv-map-field-capture-stt@sha256:a5945766…` of
        Job 213666. The speech Deployment runs no Pod. After the rollout, load the SALM model
        on a GPU. The frontend of batch 6, `ihv-map-frontend@sha256:3db4bd29…`, went live at
        03:21 UTC on December 23.
        [Rollouts](tmp/tasks/k8s/version-audit-1222/README.md#december-23-rollouts) On December
        28 we approved the pin and one short GPU Job that loads SALM and transcribes a test
        clip. The first GPU check loaded SALM but failed the request: NeMo 3.1 ran a Triton
        kernel, which builds a C helper in a read-only home. Commit 64b81386c keeps the encoder
        on the PyTorch path. Its image `ihv-map-field-capture-stt@sha256:9796c55f…` transcribed
        the clip on an L4 at 04:02 UTC on December 28, word for word. The Deployment names it
        since 04:04 UTC, still with 0 replicas.
        [Speech](tmp/tasks/dev/decisions-1228/README.md#speech-image)
  - [/] Image findings: 52 open in three groups, the data services, the job tools, and the
    build bases. `alpine/k8s` can go to 1.35 or 1.36, within one minor of the NRP server. On
    December 28 we chose all three groups. Update the job tools and the build bases in batches.
    Plan each data service upgrade as its own item, with a backup and a staged rollout, and
    bring each to us for a go.
    [Images](tmp/tasks/k8s/version-audit-1222/README.md#image-findings)
    - [x] Job tools: `aa00ef041` moves `rclone` to 1.76.1, both `aws-cli` images to 2.44.9,
          `alpine/k8s` to 1.36.8, `alpine` to 3.25, `alpine/git` to 2.56.1, `busybox` to
          1.38.0, `curl` to 8.24.0, and `skopeo` to v1.25.1, in 63 references of 49 files. A
          hold keeps `alpine/k8s` within one minor version of the NRP API server, 1.35.12. On
          December 29 from 18:30 to 18:33 UTC, 8 CronJobs and 3 Deployments took the new pins
          from `2d5176698`, and the three Deployments run `rclone` v1.76.1. Job templates take
          a pin at their next submission. The three parked GPU shims keep the old images until
          their NRP preflight faults are fixed. [Batch](tmp/tasks/k8s/job-tools-1229/README.md)
      - [WAIT] Read the first run of each CronJob. The first `chirpstack-archive-backup-east`
        run passed at 19:34 UTC on December 29: it verified four encrypted East copies with
        `rclone` v1.76.1. Wait: the last restart CronJobs at 05:00 UTC on December 31.
        [Runs](tmp/tasks/k8s/job-tools-1229/watch-1/ihv-cenic/)
    - [WAIT] Move `rclone` in `ingestion/kubernetes/kubernetes_rclone_container.py` and
      `storage/k8s/Dockerfile.s3-mirror`. Wait: the next Dagster image build, and the end of
      the mirror seed.
    - [/] Build bases: Python 3.15.3 in about 26 Dockerfiles, Node, CUDA, PyTorch, Rust, the
      Jupyter bases, GDAL, and TiTiler. Each rebuilt image needs its own rollout.
      [Plan](tmp/tasks/k8s/build-bases-1229/README.md)
      - [/] Batch 1: `python:3.15.3-alpine3.25` in the failure runtime and collectors images
        and four raw Job images. Publish both images, then roll each out. With our approval,
        `qualify_runtime run` passed runtime `sha256:2783c09b…` at 19:59 UTC on December 29.
        `0ee6a7846` and mcp `1996a6f` pin it, and pipeline 101030 passed. Stage 1, the 9
        objects that write no data, went live at 22:34 UTC. Stage 2, the 7 restart CronJobs
        with `jhub-hub-restart`, went live at 22:37 UTC, and the 2 of mcp at 22:38 UTC with mcp
        `daf3a8f`, which also moves them to the job images of IHV. The new collectors image
        passed the Weather.gov import and help checks.
        [Rollouts](tmp/tasks/k8s/build-bases-1229/README.md#rollouts-of-december-29)
        - [WAIT] Read the first run of each CronJob of both stages. By 23:04 UTC on December 29
          each of the 9 objects of stage 1 had a passed run on the new runtime. Wait: the stage
          2 restarts, from the proxy at 02:00 UTC on December 30 to the last at 05:00 UTC on
          December 31. [Watch](tmp/tasks/k8s/build-bases-1229/runtime-rollout/)
          [Stage 1](tmp/tasks/k8s/build-bases-1229/README.md#first-runs-of-runtime-stage-1)
        - [WAIT] Roll the new runtime and the collectors image to the objects that write data,
          with `qdrant-snapshot-east`. Wait: our approval.
      - [/] Batch 2: `python:3.15.3-slim-trixie` in the raw images of the alert digest and
        email bridge CronJobs, the CephFS transfer Pod, and the ODM cache init container. Apply
        both CronJobs and read their first runs. `pgstac-migrate` stays on 3.14.7: `pypgstac`
        0.10.0 needs `hydraters`, which has no Python 3.15 wheel. Both CronJobs took the new
        image in runtime stage 1 at 22:34 UTC on December 29. Next: their first runs.
      - [/] Batch 3: `python:3.15.3-slim-trixie` in six catalog images (`sensor`, `api`,
        `postgres-tls`, `influx-runtime`, `influx-public-api`, `sensor-reconciliation`) and the
        local ChirpStack archive. Publish each image. Their consumers write data, so each
        rollout waits for our approval. Dagster and the CI check image stay on 3.14.7, because
        Dagster 1.13.35 requires Python below 3.15. The sorter gets its own batch. Pipeline
        101010 published the six images. The read-only `ihv-influx-public-api` runs
        `sha256:0cfcbf8f…` since 19:51 UTC on December 29.
        - [WAIT] Roll out `sensor`, `api`, `influx-runtime`, and `sensor-reconciliation`, and
          `postgres-tls` with the CVAT database sidecar, which restarts that database. Wait:
          our approval.
      - [/] Batch 4: `node:26.15.1-alpine3.25` in the map frontend, auth, splat compositor, and
        splat review and comments images. Publish `frontend`, `auth`, and `splat-compositor`,
        and build the two review images by hand. The auth and comments services write data, so
        their rollouts wait for our approval. The frontend runs `sha256:d6d9df64…` since 19:57
        UTC on December 29, and the review viewer runs `20261229-node26` since 20:07 UTC.
        `0ddf2ab71` fixes the compositor build on Alpine 3.25, and pipeline 101024 published
        it. No manifest pins the compositor.
        - [WAIT] Roll out `auth`, and build and roll out the comments image. Wait: our
          approval.
      - [x] Batch 5: `ghcr.io/osgeo/gdal:ubuntu-small-3.13.4` in the map GIS import Pod, a
            one-off Pod that takes it at its next start.
      - [WAIT] mcp: `python:3.15.3-slim-trixie` in `Dockerfile` and `Dockerfile.combined` of
        mcp, which the image audit does not read. mcp commit `daf3a8f` moved its two restart
        CronJobs to the job images of IHV. On December 29 a wheel-only resolve for Python 3.15
        on Linux found a wheel for each package except `onnxruntime`: 1.32.0 has wheels for
        3.11 to 3.14 only, and `fastembed` needs it. mcp `9fc9b62` writes this hold above each
        `FROM` line. [Resolve](tmp/tasks/k8s/build-bases-1229/mcp-py315/) Wait: an
        `onnxruntime` release with Python 3.15 wheels.
      - [WAIT] TiTiler 2.5.1 in the map Deployment and the `titiler-cases` job. The runner
        allows only the listed digest of that job image. Wait: the runner upgrade of the check
        image item.
    - [WAIT] Data services: one plan for each upgrade, with its backup, stages, check, and way
      back. [Plans](tmp/tasks/k8s/data-services-1229/README.md) Each item waits for our go.
      - [WAIT] ThingsBoard: CE 4.3.1.9 now. 4.4 has no CE edition: it needs a license key and a
        one-way migration, so it needs our decision first. Wait: our go and the 4.4 decision.
      - [WAIT] ZooKeeper 3.10.0, one member at a time. Our probes use `ruok`, so the
        AdminServer change does not touch them. Wait: our go.
      - [WAIT] Valkey 8.1 on the official image, because `bitnamilegacy/valkey` stopped at
        8.1.3. Wait: our go.
      - [WAIT] ThingsBoard PostgreSQL 16.16, with the reindex list of 16.10 to 16.16, and the
        clients and the WAL-G base with it. Pacific waits with its Ceph SKIP. Wait: our go.
      - [WAIT] InfluxDB 2.10.3: port our engine patch and qualify it again, keep the old WAL
        delay and cache defaults, then the standby before the primary. Wait: our go.
      - [WAIT] TimescaleDB Spilo 4.0-p3. Hold the one-way `ALTER EXTENSION timescaledb UPDATE`
        as a separate go. Wait: our go.
      - [WAIT] mcp Qdrant 1.20.4, then 1.21.0, with a snapshot before each step and new drill
        snapshots after. Wait: our go.
      - [WAIT] STAC API 7.4.3 in a copy Deployment, then live. Wait: our go.
      - [WAIT] PostGIS 3.7.1: check `\dx` for the removed tiger geocoder first, and hold the
        one-way extension upgrade as a separate go. Wait: a 3.7.1 image and our go.
      - [WAIT] CVAT 2.87.0, the server and then the workers. Wait: our go.

- [/] Add a watch for admin changes to our workloads. NRP admins can stop or change Pods that
  run vulnerable code, as one did to two nginx Deployments on November 20. A CronJob runs every
  15 minutes and fails on a workload that another human account wrote last, a Pod delete with
  no controller cause, or a maintained workload that is gone or scaled down. A failed run fires
  our CronJob failure alert. Once a week, the watch also lists each live image that differs
  from the repo and each live workload with no repo manifest.
  [Plan](tmp/tasks/k8s/version-audit-1222/README.md#plan) On December 28 we approved the apply
  below.
  - [x] Write the three checks, with tests. A dry run found no writer finding in 1,150 objects,
        and the runner Pods that a name pattern now covers.
        [Watch](tmp/tasks/k8s/version-audit-1222/README.md#admin-change-watch)
  - [x] Add the manifest on `ihv-operations@sha256:127e8977…`, with the `monitoring` node
        exclusions and the 80 expected workloads that `make cluster-nodes-sync` writes.
        [Manifest](tmp/tasks/k8s/version-audit-1222/README.md#watch-manifest)
  - [x] Page on a failed, stale, or long watch run. Commit 0f4bfac3f of the alert session adds
        `ihv-admin-change-watch` to the three name lists of `ihv-cronjob-alerts.yaml` and a row
        to `MONITOR_COVERAGE.md`.
  - [x] Apply the watch and the parity CronJob with the rule file, then set the coverage rows
        to the live state. The alert session adds `ihv-image-parity` to the rule file. On
        December 28 we approved the apply of `k8s/monitoring/admin-change-watch.yaml` and
        `k8s/monitoring/ihv-cronjob-alerts.yaml`. On December 23 a parity run from the Mac with
        its config found 0 open and 2 acknowledged findings, both of `map-better-auth`. The
        first run failed on a list with `"items": null`, which commit f4f89c178 reads. Both
        CronJobs run `ihv-operations@sha256:2c42eb0e…` since 03:15 UTC on December 28. Commit
        6e5ba40be names the helper Pods that our tools delete, and the run of 03:30 UTC found
        no open finding.
        [Watch](tmp/tasks/dev/decisions-1228/README.md#admin-change-watch-decision-19)
  - [x] Add the weekly live parity report of plan step 3. Each run clones the YAML files of
        both public repos. The first run lists 11 image differences and 4 live workloads with
        no repo manifest. The CronJob `ihv-image-parity` runs it on Mondays on
        `ihv-operations@sha256:78798169…`, and the watch ConfigMap acknowledges the 15 known
        findings until January 12.
        [Parity](tmp/tasks/k8s/version-audit-1222/README.md#parity-report)
  - [x] Read CronJobs from the API in the parity report, and run the fix in the weekly CronJob.
        Its first run, at 16:30 UTC on December 28, gave 121 false `image` findings with
        `live none` in 75 CronJobs. The items of an API list carry no kind, so
        `container_images` read each CronJob as a Deployment. The fix finds the CronJob
        template by its path. Image `ihv-operations@sha256:ec5b459c…` holds it, and `b41580c11`
        pins it for both CronJobs of `k8s/monitoring/admin-change-watch.yaml`. A check copy of
        `ihv-image-parity` gave 0 open findings. We applied both CronJobs at 18:38 UTC, and the
        first run of the admin change watch passed at 18:49 UTC.
        [Run](tmp/tasks/dev/image-parity-1228/README.md)
  - [x] Give the four workloads with no repo manifest a source that the report reads. A
        `parity-source` comment names the workload of the Influx read proxy and standby patch
        files, and the config names the scripts that render the sorter and coordinator
        CronJobs. [Sources](tmp/tasks/k8s/version-audit-1222/README.md#parity-report)
  - [x] Apply `ihv-cephfs-webdav` and `ihv-dagster-webdav`, so they run the
        `rclone/rclone:1.75.0` digest of their manifests. We applied both at 03:19 UTC on
        December 23. They already ran these bytes by tag.
        [Rollouts](tmp/tasks/k8s/version-audit-1222/README.md#december-23-rollouts)

- [WAIT] Read the NRP admin announcements from email and the NRP Slack, and link each one to
  the watch findings. Wait: about January 10, 2027, when the watch has two weeks of findings.
  Then we choose how a session reads the NRP mail and Slack: a connector, or a forwarded label.
  [Plan](tmp/tasks/k8s/version-audit-1222/README.md#plan)

- [WAIT] Review each required `us-west` rule against our December 22 rule: a work Pod prefers
  `us-west`, and requires it only when its work needs West. 47 Pod templates require it. 26
  have West data: 18 do bulk I/O on a West CephFS claim, and 8 mount a West RBD claim. 9 are
  services next to their West data. 12 are work Pods with no West data, such as the build Jobs,
  `influxdb-watchdog`, and the regional S3 copies, and the CI runner with its job Pods. On
  December 28 we chose classes C and D: the 9 services next to West and the 12 work Pods with
  no West data change to a preference. The CI runner and its job Pods change in the runner
  upgrade of the check image. Classes A and B stay required, each with a one-line reason in its
  manifest. [Review](tmp/tasks/k8s/us-west-rules-1223/README.md) Then we chose that each West
  preference also requires a North America region. On December 28 we applied the new rules to
  65 objects. ZooKeeper, Valkey, TimescaleDB and the JupyterHub hub mount West RBD claims, so
  on December 28 we chose class B for them: they require `us-west`.
  [Placement](tmp/tasks/dev/decisions-1228/README.md#placement-decision-11) They rolled from
  04:22 to 04:59 UTC on December 28.
  [Rolls](tmp/tasks/dev/decisions-1228/README.md#class-b-rolls) At 22:52 UTC on December 29 the
  Dagster webserver and daemon preferred `us-west` and required a North America region, and the
  live `label-studio` list held `k8s-haosu-11`. Only the CI runner is left. Wait: the runner
  upgrade of the check image item.

- [/] Give each Pod owner in our namespaces a registry host list. On December 28 the splat
  viewer had only a region rule, ran on `nautilus-it-gpu06.fullerton.edu`, where its S3 reads
  hung, and loaded no splat for 21 hours. A survey of the live objects on December 29 found
  about 60 owners without a list, and 23 Pods on hosts that most profiles exclude, among them
  `thingsboard-native-coap` on the same Fullerton node.
  [Survey](tmp/tasks/dev/decisions-1228b/README.md#placement-survey-december-29)
  - [x] The viewer `splat-review` takes the `core-services` list since 00:20 UTC on
        December 29.
  - [x] 26 manifests whose objects write no data or take a list only at their next Job: the
        map, STAC, WebDAV, CVAT launcher and gateway, and InfluxDB public API Deployments, the
        parked GPU shims, speech, media worker and NodeODM Deployments, the restart CronJobs,
        the backup and watchdog CronJobs, and the two Splat build Job templates. By 01:00 UTC
        on December 29 the live objects matched commit `1909b445b`: 15 CronJobs and 12
        Deployments applied, the NodeODM affinity patched with its replicas left at 0, and the
        generated alert rule, node review roles and CronJob, and admin change watch list
        applied. A new survey found 15 Pods on excluded hosts, down from 23: 8 ThingsBoard and
        2 CVAT Pods wait on the next subitem, `influx-read-proxy` has no manifest,
        `label-studio-s3-gateway` waits on the sync that the December 28 node review held, and
        3 Pods sit on hosts that only GPU or Kafka profiles exclude.
        [Record](tmp/tasks/dev/decisions-1228b/README.md#placement-survey-december-29)
  - [x] The seven ThingsBoard native Deployments without a list (core, JS, HTTP, MQTT, CoAP,
        web UI, gateway) and `influxdb-timescaledb-bridge` take the `core-services` list from
        `83ea9ebab`, applied one at a time with our approval from 04:40 to 05:01 UTC on
        December 29. No new Pod runs on a listed host. The second core Pod waited on a stalled
        image pull on `suncave-13` that the kubelet canceled after 6 minutes, and the retry
        pulled. The bridge now runs on `k8s-3090-02.clemson.edu` in `us-east`, where its first
        cycles found no gaps.
        [Record](tmp/tasks/dev/decisions-1228b/README.md#thingsboard-and-bridge-restarts-december-29)
  - [WAIT] Workloads that write data: `splat-review-comments`, the CVAT Helm workers, frontend,
    Nuclio, and OPA, and the `ihv-sort-unsorted-nightly` installer. Wait: our approval of their
    restarts.
  - [WAIT] Databases and the CI runner: `cvat-postgresql`, `coder-postgres`,
    `nrp-thingsboard-influxdb-influxdb2`, `thingsboard-timescaledb-pacific`, and
    `ihv-image-runner-gitlab-runner`, and the `ihv-mcp` Deployment of `mcp`. Wait: our
    approval.
  - [x] Give the Jobs of `verify_dagster_image_in_k8s.sh` the registry list. The script pipes
        its Job through `cluster_node_exclusions constrain`, which adds the 40 `dagster-runs`
        hosts.
  - [x] Give `influx-read-proxy` the `core-services` list. Its Deployment is not in the repo,
        so the list goes in its patch file
        `sensors/influxdb/influx-read-proxy-west.patch.yaml`, a registry target since
        `4a0eb02ff`. One of its two Pods ran on `nrp-01.laccd.edu`, which that profile
        excludes. The committed patch went live at 01:38 UTC on December 29, and both new Pods
        run on hosts outside the list.
        [Record](tmp/tasks/dev/decisions-1228b/README.md#live-lists-of-8da19f5f1-december-29)
  - [x] Add the owner coverage check of the survey to the weekly node review, so that a new
        owner without a list, or a Pod on a host that its profile excludes, fails the review.
        We chose an alert over a review step. `IHVPodOnExcludedNode` already finds a Pod on an
        excluded host. The new `IHVOwnerWithoutNodeList` fires within an hour of a new owner
        without a list, and it reads only kube-state-metrics, so it needs no new read access.
        `k8s/config/node-coverage-exceptions.json` names the 25 known owners without a list. On
        December 29 the rule found none other on NRP Prometheus, and without the exceptions it
        found exactly those 25.
    - [x] Check that the rule stays quiet for a day. It went live at 17:56 UTC on December 29,
          and its first evaluation was `ok` with no alert. In the 72 hours to 20:52 UTC on
          January 1 it raised no alert, pending or firing, and its group evaluated on both
          Prometheus replicas with no failed evaluation.
          [Record](tmp/tasks/dev/alert-audit-0101/README.md#closed-todo-wait)
    - [x] Give the `mcp` CronJobs `ihv-mcp-restart` and `qdrant-restart` the `core-services`
          list. mcp `3b0e0e0` adds it with the standard region rule, live at 17:48 UTC on
          December 29. Their exception stays, because the IHV consumer index does not read mcp
          manifests. [Record](tmp/tasks/dev/mcp-restart-lists-1229/)
      - [WAIT] Check that the first runs pass on a host outside the list. Wait: the runs at
        02:00 UTC on December 31.
    - [x] Render `ihv-reference-ingest-coordinator` again from the mcp writer CronJob, so that
          it takes the `reference-ingest` list of the writer. The live copy kept a list of 4
          hosts from an older render. The render from mcp `3b0e0e0`, kept unsuspended, went
          live at 17:50 UTC on December 29. Its Role now names the writer Jobs until February
          1, 2028. [Record](tmp/tasks/dev/mcp-restart-lists-1229/)
      - [WAIT] Check its first run with the new list. Wait: the run at 12:00 UTC on
        December 30.
  - [x] Remove the host pins outside the registry that need no restart of a data workload. A
        survey of the live objects and the three repos on December 29 found pins that a
        `kubectl patch` or `edit` added and each later apply kept. `aaf11248e` gives
        `map-titiler` the standard region rule, whose preferred list replaced a live preference
        for `hcc-nrp-shor-c5934.unl.edu` at 05:57 UTC. It also drops the host preferences of
        the `rclone` reader template and the shared media reconcile Job, the host of the SAM3
        i360 segment 0 stream 0 Job, the skopeo debug Job, and the mount retry diagnostic.
        [Survey](tmp/tasks/dev/node-pins-1229/README.md)
  - [/] Replace the host pins of the data workloads, as we decided on December 29.
    [Survey](tmp/tasks/dev/node-pins-1229/README.md#findings-and-actions)
    - [x] The four Central InfluxDB CronJobs left `nrp-c16.nysernet.org` for a shared claim
          label with Pod affinity on any us-east host outside the `core-services` list, and
          `influxdb-backup-south-east` left `rich-gw-40g-ps.gatech.edu` for zone `gatech`, all
          without a toleration of reserved hosts. Commits ec0dbe0a0 and b306abfbd, replaced
          live at 07:55 UTC; the three Central runs from 08:00 to 08:15 passed.
          [Record](tmp/tasks/dev/node-pins-1229/README.md#backups-december-29)
    - [x] Commit a80c03d33 deletes the preference of `cvat-redis-master` for
          `rci-tide-cpu-05.sdsu.edu`, live at 07:57 UTC, and the live preference of the
          InfluxDB primary for three SDSC hosts, live at 08:16 UTC. Each Pod was ready within a
          minute. [Redis](tmp/tasks/dev/node-pins-1229/README.md#cvat-redis-december-29)
          [InfluxDB](tmp/tasks/dev/node-pins-1229/README.md#influxdb-primary-december-29)
    - [WAIT] Read the first runs on the new rules: `influxdb-standby-reconcile` at 18:37 UTC on
      December 29; `influxdb-backup` (03:17 UTC), `influxdb-backup-central`, and
      `influxdb-backup-south-east` on December 30; and `influxdb-restore-drill` and
      `influxdb-restore-drill-central` on January 3. Wait: their schedules.
    - [x] Delete the toleration of any `nautilus.io/reservation` from the InfluxDB primary, the
          standby, and the six West InfluxDB CronJobs, approved on December 29. The patch of
          November 27 had added it to the primary, which went to the `osdf` node
          `node-1-5.sdsc.optiputer.net` without its preference; the standby ran on the `csuf`
          node `nautilus-it-cpu02.fullerton.edu`. Commits c584ea3c7 and d869307d7 went live at
          17:45 to 17:49 UTC: the primary runs on `node-2-11.sdsc.optiputer.net` and the
          standby on `rci-tide-gpu-03.sdsu.edu`, neither reserved, and the runs of 18:00 and
          18:07 passed on unreserved nodes. A repo test and the alert `IHVPodOnReservedNode`
          keep it out.
          [Record](tmp/tasks/dev/node-pins-1229/README.md#reserved-node-tolerations-removed-december-29)
    - [x] Replace the pin of the four Pacific database copies to `fiona.its.hawaii.edu` with
          zone `hawaii` and the `monitoring` registry list, as we decided on December 29. The
          other three Hawaii nodes are reserved for `osdf`, so the copies stay on fiona, and
          the NRP region `pacific` also holds Korea, Singapore, and Guam.
          [Record](tmp/tasks/dev/node-pins-1229/README.md#pacific-zone-rule-december-29)
    - [WAIT] Apply the zone rule to `cvat-postgres18-pacific`,
      `map-postgis-pacific-recovery-20261116`, `thingsboard-postgres-pacific`, and
      `thingsboard-timescaledb-pacific` at the next planned restart of each. An apply restarts
      the database and leaves it on fiona. Wait: the next planned restart of each database.

- [WAIT] Finish the code analysis pipeline in `dev/analysis/`.
  [Record](tmp/tasks/dev/code-analysis-1220/README.md) Wait: the overlay receipt check below.
  - [x] Write the symbol index, the reference graph, and the orphan report as JSON Lines.
  - [x] Add review batches and a decisions log, so that a later run does not review a settled
        orphan again.
  - [x] Review the 57 orphans of December 20 with that log. Ask us to approve each `remove`,
        `move`, and `wire` decision before any code changes.
        [Review](tmp/tasks/dev/code-analysis-1220/README.md#layer-2-review)
  - [x] Apply the 17 `remove`, 2 `move`, and 2 `wire` decisions that we approved on December
        20, in grouped commits. The two `wire` decisions are Splat tasks: a CPU stage for the
        native training cache, and the timeout budget of the mapping phase.
        [Applied](tmp/tasks/dev/code-analysis-1220/README.md#applied-decisions-of-december-20)
  - [x] Add a recurring Analysis step that reviews the pending orphans with `review_batches`
        and `decisions`. We approved this routine on December 20.
        [Tile orphans](tmp/tasks/dev/code-analysis-1220/README.md#tile-orphans-of-december-20)
  - [x] Write the duplicate groups as JSON Lines with group IDs.
        `python3 -m dev.analysis.duplicates` writes `tmp/analysis/duplicates.jsonl`.
        [Duplicate groups](tmp/tasks/dev/code-analysis-1220/README.md#duplicate-groups)
  - [x] Run `python3 -m dev.analysis.duplicates` in the Analysis refresh step, after `orphans`.
        We approved this change to the recurring step on December 20.
  - [x] Record duplicate decisions in the decisions log. Key each decision on one member and
        its `body_hash`, by our decision of December 20. A `group_id` changes when a member
        joins the group, so a group key would reopen settled reviews.
        [Decisions](tmp/tasks/dev/code-analysis-1220/README.md#duplicate-decisions-in-the-log)
  - [x] Write review batches of the pending duplicate members. Each batch shows the whole group
        of each member, with the decisions of the other members.
        [Batches](tmp/tasks/dev/code-analysis-1220/README.md#duplicate-review-batches)
  - [x] Review the hash group, and record the SAM3 trial scripts in every group as `keep`, by
        our decision of December 9.
        [Hash group](tmp/tasks/dev/code-analysis-1220/README.md#review-of-the-hash-group)
  - [x] Replace `prepared_cache.sha` of the splat-trainer runtime with
        `common.io.file_hashes.sha256_file`. We approved this `merge` on December 20.
        [Merge](tmp/tasks/dev/code-analysis-1220/README.md#applied-merge-of-the-cache-hash)
  - [x] Review the 76 pending duplicate members in `tmp/analysis/review/duplicates-*.md`.
        [Review](tmp/tasks/dev/code-analysis-1220/README.md#review-of-the-pending-duplicates)
  - [x] Propose shared-module candidates from the duplicate groups. Give each group a theme, an
        interface, its callers, and the deletion test.
        [Candidates](tmp/tasks/dev/code-analysis-1220/README.md#shared-function-candidates)
  - [x] Apply the 3 merges that we approved on December 21, one commit each: the sorted counts,
        the Kubernetes manifest match, and the DA3 loader.
        [Merges](tmp/tasks/dev/code-analysis-1220/README.md#applied-merges-of-december-21)
  - [x] Move the overlay receipt of the depth prior and the sky loss into
        `ingestion/workflows/splat_training_overlay.py`. On December 21 we chose this deeper
        form, option D, so that one module writes and checks the receipt of each overlay.
        [Overlay receipt](tmp/tasks/dev/code-analysis-1220/README.md#applied-overlay-receipt-merge)
  - [x] Build the splat-trainer runtime and COLMAP runner images with
        `splat_training_overlay.py`.
        [Builds](tmp/tasks/splat/overlay-receipt-images-1221/README.md#builds)
  - [x] Pin `splat-trainer@sha256:bcff448c…` and `colmap-runner-caspar@sha256:392a4c03…` in
        `splat/configs/scene.yaml` and the 3 scene configs. We chose on December 21 to ship
        both pins before a qualification run.
        [Pins](tmp/tasks/splat/overlay-receipt-images-1221/README.md#pins-of-december-21)
  - [x] Check the first scene run on the new pins. On December 21 run `20261221-p0724-v1` of
        the P July 24 Mini cross-grid profile ran COLMAP on `392a4c03` and trained on
        `bcff448c`. COLMAP 4.2.1 on CUDA made three models of 19, 93, and 15 images. The
        trainer ran 30,000 steps and exported 2,635,936 Gaussians, with the GPU image cache in
        `uint8`. We dropped the comparison with run v7, because v7 used the retired P
        2025-10-02 scene. [Scene record](tmp/tasks/splat/p-july24-scene-1221/README.md)
  - [WAIT] Check the overlay receipt in the log of a scene run with a depth or sky overlay. The
    P July 24 profile has no overlay. Wait: the first approved scene run with a depth or sky
    overlay.
  - [x] Choose one rule for a relative overlay path. Both `depth_prior.install` and
        `sky_losses.install` now read it under the scene folder, and an absolute path stays as
        it is. The depth install test runs with both forms from another working folder. The
        pinned image `bcff448c` keeps the old depth rule until the next runtime build, and no
        profile turns on the depth prior.
  - [x] Find near copies that differ only in their names. The cross-name scan also compares the
        bodies with their names numbered.
        [Near copies](tmp/tasks/dev/code-analysis-1220/README.md#near-copies-with-other-names)
  - [x] Resolve an attribute of an annotated parameter through its type. Without the attribute
        name fallback, the report finds 482 more orphan trees. Types can show which of them are
        dead. The types make 323 calls exact, and no orphan tree changed.
        [Record](tmp/tasks/dev/code-analysis-1220/README.md#types-of-annotated-parameters)
  - [x] Add a `languages` setting, then index the TypeScript of `map/frontend/`.
        [TypeScript index](tmp/tasks/dev/code-analysis-1220/README.md#typescript-index)
  - [x] Read each `dependents` path from the main checkout, so `../mcp` resolves in a linked
        worktree in another folder.
        [Record](tmp/tasks/dev/code-analysis-1220/README.md#dependents-from-the-main-checkout)
  - [x] Index the methods of TypeScript classes, with their references. Then let the duplicate
        report compare the TypeScript functions and methods, with a body hash without format
        and comments.
        [Record](tmp/tasks/dev/code-analysis-1220/README.md#typescript-methods-and-duplicates)
  - [x] Split `dev/analysis/python_symbols.py` by ownership: the scope rules and symbol IDs go
        to `python_scopes.py`, and the facts of syntax nodes go to `python_syntax.py`.
        [Record](tmp/tasks/dev/code-analysis-1220/README.md#split-of-the-python-reader)
  - [x] Index our shell scripts: their functions, and the scripts and functions that they call.
        The index reads 185 scripts with 326 functions and resolves 1,003 function calls. The
        orphan report adds 15 shell candidates for the next Analysis refresh.
        [Shell index](tmp/tasks/dev/code-analysis-1220/README.md#shell-index)
  - [x] Close the index gaps of the December 20 review: resolve a decorator name through its
        import, such as `@fixture`, and accept a folder match in a text file only for a name
        that looks like code. Read the files that the mcp repository imports from us as
        entrypoints. Then put the record forms `text:` and `?.` and the shared command helpers
        in one module.
        [Index gaps](tmp/tasks/dev/code-analysis-1220/README.md#index-gaps-of-december-21)
  - [x] Make the decisions log robust. Hash the code without its format and docstring, check
        each log line when we read it, and give a clear error for a missing `[review]` table.
        [Robust log](tmp/tasks/dev/code-analysis-1220/README.md#robust-decisions-log)
  - [x] Let `approve --closed` record an approval that we gave before a change but did not log.
        The summary counts the closed code changes without an approval in the log.
        [Closed subjects](tmp/tasks/dev/code-analysis-1220/README.md#approval-of-closed-subjects)
  - [x] Carry a decision over to moved code by default. The decision of a subject that the
        index no longer holds goes to the one current subject without a decision that has the
        same hash.
        [Carry over](tmp/tasks/dev/code-analysis-1220/README.md#decisions-that-carry-over-after-a-move)
  - [x] Resolve an import through a tracked directory symlink. Tests and `cut_tiles.py` import
        `vision.label_studio.tiles` through `vision/label_studio -> label-studio/tools`.
        [Folder links](tmp/tasks/dev/code-analysis-1220/README.md#imports-through-a-folder-link)
  - [x] Merge `restoreVegetationIndices`, `restoreRgbRenderings`, and `restoreRasterViews` of
        `map/frontend/src/catalog/mapCatalogRecords.ts` into callbacks of one helper
        `restoreByDatasetId`.
        [TypeScript pair](tmp/tasks/dev/code-analysis-1220/README.md#review-of-the-first-typescript-pair)

- [SKIP] Act on the NRP admins' answer about the CSI `MountDevice` stalls. From 02:45 to about
  14:40 UTC on December 3 the Central InfluxDB backup claim on `nrp-c16.nysernet.org` waited up
  to 15 minutes to mount. Twenty-eight Central Jobs failed at their deadlines, and each failure
  alerts. The stall then ended without a change, and every Central Job from 14:30 UTC passed.
  Two West CephFS volumes stalled on other nodes near 05:30 UTC. Central Ceph still reports
  slow operations. Namespace access cannot read the CSI node plugin or Ceph logs. The note for
  the admins now has the end time. Wait for us to report the answer from the admins. If the
  stall returns, add its window to the note. It returned on West CephFS from about 02:00 UTC on
  December 15, after 32 of 318 West OSDs went down at 00:07 UTC with `PG_AVAILABILITY`. New
  Pods on four West CephFS volumes waited on six nodes, and `ihv-mcp` had no ready replica from
  02:01 to 06:08 UTC. The stall ended near 06:05 UTC, after `PG_AVAILABILITY` and the MDS
  warnings cleared at 05:58 UTC. The note has the window and its end.
  [December 15 record](tmp/tasks/dev/west-ceph-osd-outage-1215/README.md)
  [Stall record](tmp/tasks/dev/influx-central-mount-1203/README.md#end-of-the-stall) and
  [note for the admins](tmp/tasks/dev/influx-central-mount-1203/nrp-admin-note.md) Blocker:
  only the NRP admins can read the CSI node plugin and Ceph logs. We must report the answer
  from the admins.

- [WAIT] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  Wait: the review dates in the subtasks, the next on December 30.
  - [x] Review the seven records due December 23. `k8s-haosu-11` left the registry after three
        rounds of pinned autoscaler copies passed. On `k8s-haosu-23` the kubelet could not stop
        one copy's Pod sandbox, so it keeps its three holds. Five `unstable` records had
        not-Ready minutes in the last 72 hours and stay.
        [Review](tmp/tasks/dev/node-review-1223/README.md)
  - [x] `k8s-haosu-09` has the `unstable` class since December 22, which the email bridge
        avoids. Its review is on December 25 with the December 18 records.
  - [x] Apply `vision/cvat/k8s/cvat-import-worker-autoscaler.yaml` from `HEAD`, so the
        autoscaler can use `k8s-haosu-11`. We applied it at 02:01 UTC on December 23, after
        `kubectl diff` showed only that host line. Routine node-review applies need no
        approval.
  - [WAIT] Review the three records kept on December 23 that remain on their dates:
    `k8s-haosu-12` on January 4, after the December 29 review, and the record of `prp-gpu-2` on
    December 30. On December 29 we moved `k8s-haosu-23` to Unstable with the hold `ml-build`,
    and added six Internet2 pas hosts, `gpu-11.nrp.mghpcc.org`, and a hold on
    `perfsonar.csusb.edu`, all with a review on January 5. The live lists were current by 18:57
    UTC, except 14 held databases and brokers and the CI runner settings. Later that day we
    made `gpu-05.nrp.mghpcc.org` Unusable and moved `ren-gp-argo-01.madren.org` to Unstable
    after three of our workloads failed in Pod setup or teardown on it. The live lists were
    current again by 23:39 UTC, except the same 17 held databases and brokers and the CI runner
    settings. [Decisions](tmp/tasks/dev/node-exclusions-1229/README.md) The December 25 review
    kept `hcc-chase-shor-c4709`, `hcc-nrp-sec-c1109`, and `nrp-01.laccd.edu`. The December 26
    review kept `prp-gpu-2`, which was not Ready from 19:21 to 19:40 UTC that day. The January
    1 review kept `hcc-nrp-sec-c1109`, `k8s-haosu-03`, and `suncave-14` until January 8.
    [January 1 review](tmp/tasks/dev/node-review-0101/README.md) The January 2 review released
    `k8s-igrok-05`, removed the class `unstable` from `nrp-01.laccd.edu`, and kept 11 records
    until January 4 to February 1. In a Pod on `nautilus-it-gpu05` and `nautilus-it-gpu06` the
    TLS handshake to the GitLab registry still timed out.
    [January 2 review](tmp/tasks/dev/node-review-0102/README.md)
    [Dates](tmp/tasks/dev/node-review-1223/README.md#time-rule)
    [December 26 review](tmp/tasks/dev/node-review-1226/README.md#review-at-2205-utc) Wait:
    their review dates.
  - [x] Recheck `patternlab.calit2.optiputer.net` with pinned probes of the archive dead-man
        and CVAT autoscaler. From 22:45 UTC on December 19 it could not pull the 17 MiB failure
        runtime image, and probes of both failed the same pull after 10 minutes.
        [Recheck](tmp/tasks/dev/alert-audit-1219/README.md#recheck-at-2300) On December 26 the
        pinned probes pulled the image in 984 ms and ran, so the record has the class
        `workload` with only the `reference-ingest` hold, due January 23.
        [December 26 review](tmp/tasks/dev/node-review-1226/README.md#review-at-2205-utc)
  - [WAIT] Review the 22 rules kept on December 22. Each node still had a fault or a taint that
    blocks a probe. `k8s-chase-ci-05` now also reports `GPUFailed`, and `k8s-chase-ci-01` still
    has 0 GPUs. [December 22 review](tmp/tasks/dev/node-review-1222/README.md) On December 29
    the 20 records of this group stayed until January 5. Each still had a blocking NRP taint, a
    fault, no NRP listing, or 0 allocatable GPUs.
    [December 29 review](tmp/tasks/dev/node-review-1229/README.md) Wait: their review date,
    January 5.
  - [x] Keep the `monitoring` and `core-services` workloads off
        `nautilus-it-gpu06.fullerton.edu` and `nautilus-it-gpu05.fullerton.edu`. Done
        December 22. TLS handshakes from both nodes to NRP S3 and the NRP GitLab registry time
        out, and ten of our Jobs failed there that day. Both nodes are now in the `monitoring`,
        `core-services`, and `map-tls-health` profiles. The 35 CronJobs of these profiles took
        the new lists at 15:29 UTC. The services, databases, and copies keep their old lists
        until their next planned restart, and the placement alert covers them until then.
        [Decision](tmp/tasks/dev/data-protection-check-1222/README.md#decision-on-the-monitoring-and-core-services-profiles)
  - [x] Review the 11 records kept on December 18. Five nodes failed the time rule or had a
        fault. The other six keep holds whose workloads have no safe copy, or the TLS holds of
        `k8s-haosu-07`. [December 18 review](tmp/tasks/dev/node-review-1218/README.md) On
        December 20 three image pulls waited 7 to 10 minutes in the kubelet pull queue of
        `k8s-haosu-07`, and a pinned copy passed at 04:33.
        [Recheck](tmp/tasks/dev/alert-audit-1219/README.md#recheck-at-0426-on-december-20) On
        December 23 three rounds of each TLS check passed on `k8s-haosu-07`, and a time rule
        preview gave each record's earliest pass.
        [Early evidence](tmp/tasks/dev/node-review-1225/README.md) On December 23 and 24 four
        runs of the alert email bridge failed. Each waited 3 to 7 minutes in the pull queue of
        `k8s-haosu-23`, `k8s-haosu-11`, or `k8s-haosu-07`.
        [Bundles](tmp/tasks/k8s/read-bundles-1224/README.md#what-the-bundles-show) On December
        25 `k8s-haosu-07` left the registry, after pinned copies of its three TLS and CephFS
        checks passed. The other 10 records stay: seven had not-Ready minutes in the window,
        `k8s-haosu-03` and `suncave-14` report fault conditions, and the Kafka hold of
        `nautilus-it-cpu13` has no safe copy.
        [December 25 review](tmp/tasks/dev/node-review-1225/README.md#review-on-december-25)
  - [WAIT] Review the records kept on December 25 on their dates: `hcc-chase-shor-c4709` on
    January 3, after the December 29 review, `nrp-01.laccd.edu` on December 30,
    `k8s-chase-ci-07` and `ucm-fiona01` on December 31, `hcc-nrp-sec-c1109`, `k8s-haosu-03`,
    and `suncave-14` on January 1, `ry-gpu-08` on January 2, and `nautilus-it-cpu13` on
    January 8. [Review](tmp/tasks/dev/node-review-1225/README.md#review-on-december-25) On
    December 28 `k8s-haosu-09` stayed until January 3, because it was not Ready for 185 minutes
    in seven days, the last at 17:21 UTC on December 27.
    [December 28](tmp/tasks/dev/node-review-1228/README.md) Wait: their review dates.
  - [x] Decide on an exclusion record for `starlightdtn108.scidmz.northwestern.edu`. The
        December 18 review released it. Then cluster DNS failed there twice for the central
        alert-audit backup, at 11:21 and 21:21 UTC on December 24, and runs on other nodes
        passed. We recommend a `workload` record that holds the profile of the three
        alert-audit backups, with a review within 14 days.
        [Candidate](tmp/tasks/dev/node-review-1225/README.md#candidate-starlightdtn108scidmznorthwesternedu)
        On December 28 we chose no record. Both DNS failures came on one day, and no run failed
        there after them. A repeat failure goes to the next audit.
  - [x] Decide on an exclusion record for `k8s-haosu-11.sdsc.optiputer.net`. The December 23
        review released it. On December 26 from 14:40 to 14:53 UTC its container runtime did
        not stop the container of a failed-Job archive run.
        [Archive run](tmp/tasks/dev/alert-audit-1227/README.md#failed-job-archive-run-on-k8s-haosu-11-at-1425-utc-on-december-26)
        Then it was not Ready twice: three archive dead-man runs failed there from 19:12 to
        19:25 UTC, and it was Ready again at 20:08:57 UTC. A backup dead-man Pod scheduled
        there at 00:56:00 UTC on December 27 never started, and the node was Ready again at
        01:28:10 UTC. It has the taint `nautilus.io/kured-node-reboot`. It was not Ready again
        until 02:33:24 UTC. `k8s-haosu-05`, `-07` (twice), `-09`, `-12`, and `-23` were also
        not Ready from 23:25 UTC on December 26 to 02:51 UTC on December 27. Several had the
        kured taint. So the outages hit the SDSC haosu group. A record for one node would not
        keep the small Jobs off the next node of the wave.
        [Failures](tmp/tasks/dev/alert-audit-1227/README.md) On December 28 we chose an
        `unstable` record with `review_due` 2027-01-03. Add it with the skill `node-review`.
        Commit 8f7067355 adds the record, and we published and synced it on December 28.
        [Records](tmp/tasks/dev/decisions-1228/README.md#node-records-decisions-9-and-10)
  - [x] Decide on an exclusion record for `k8s-haosu-07.sdsc.optiputer.net`. It left the
        registry on December 25. After its reboot it was Ready from 10:37:57 UTC on December
        27, but from 12:00 to 14:25 UTC its pulls from the NRP registry failed 6 of our short
        runs: three run Pod checks, one CVAT autoscaler run, and the CVAT and PostGIS TLS
        checks. The other runs of these CronJobs passed on other nodes, and the PostGIS check
        read a valid certificate. By 20:24 UTC we saw at least 15 failed runs there. From 19:42
        to 20:24 UTC four CVAT autoscaler runs in a row waited there about 10 minutes each. In
        that time the autoscaler could start at most one other run. Each pull of
        `ihv-operations` that we saw on the node ran past the Job deadline of 300 s. The delete
        of the Pod cancels its pull. So the image does not reach the node, and each run of
        these CronJobs that lands there fails.
        [Slow pulls](tmp/tasks/dev/alert-audit-1227/README.md#tls-checks-on-k8s-haosu-07-at-1415-utc)
        [Cancelled pulls](tmp/tasks/dev/alert-audit-1227/README.md#run-pod-checks-on-k8s-haosu-07-from-1640-utc)
        [Autoscaler](tmp/tasks/dev/alert-audit-1227/README.md#cvat-autoscaler-stopped-from-1942-to-2024-utc)
        Done December 27: an `unusable` record with `review_due` 2027-01-03, in commit
        `1a00ecd19`, published and synced to the live objects.
        [Review](tmp/tasks/dev/node-review-1227/README.md)
  - [x] Review the 14 records kept on December 11. Done December 18. `bak-hpc1`,
        `hcc-prp-c5038` and `starlightdtn108` left the registry, and four more nodes left the
        profiles that their copies cleared. All 26 copies passed, and the Northwestern DNS
        probe passed all 450 checks.
        [December 18 review](tmp/tasks/dev/node-review-1218/README.md)
  - [WAIT] Review the 15 records due January 2. Their workloads have no copy that runs without
    side effects. The `gp-engine.usd.edu` record left the registry on December 18 with its only
    consumer, the native `map-postgis` StatefulSet.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md#registry-result)
    Wait: their review date, January 2.
  - [SKIP] Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity
    block the original workload checks. At 22:34 UTC on December 3, all three still had the
    `nautilus.io/issue` taint, and Haosu-22 also had a `self-node-remediation` taint. At 07:45
    UTC on December 9 Chase CI 01 had no `nautilus.io/issue` taint, but it had the
    `nvidia.com/gpu=nodeshutdown` taint and 0 allocatable GPUs. Haosu-21 and Haosu-22 still had
    the `nautilus.io/issue` taint and 0 allocatable GPUs.
    [GPU rule review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md) Blocker: the
    `nautilus.io/issue` taints and GPU capacity block the original workload checks. Only the
    platform can remove the taints.
  - [x] Qualify production delivery and capture on `bak-hpc1.csub.edu`. The node was cordoned
        at 02:14 UTC on December 4, so its copies could not run.
        [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md) and
        [December 4 review](tmp/tasks/dev/node-review-1204/README.md#current-faults) On
        December 11 it was no longer cordoned, but it had 13 not-Ready minutes in seven days,
        the last at 21:05 UTC on December 10.
        [December 11 review](tmp/tasks/dev/node-review-1211/README.md) Done December 18: copies
        of each held workload passed, and the node left the registry.
        [December 18 review](tmp/tasks/dev/node-review-1218/README.md)
  - [WAIT] Qualify scheduled backend backup and coordinated cloud capture on Fullerton GPU 06.
    Namespace access cannot trace the link that drops full-size TLS segments. Keep the hold.
    Repeat the paired TLS Jobs monthly, and clear the hold only after the default attempts
    pass.
    [Paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md)
    On December 29 each default attempt from the node timed out again, and each smaller one
    passed. [December 29 check](tmp/tasks/dev/paired-tls-1229/README.md) Wait: the next monthly
    paired TLS check, about January 29.

- [WAIT] Qualify consistent alert state across both public Prometheus replicas. Compare each
  named replica with the public endpoint. Keep the bridge's union by alert identity and require
  readable rule state from both replicas before recovery. Preserve routing and notification
  state. Wait: a later replica check or an exporter recovery, as the subtasks describe.
  - [WAIT] Namespace access cannot read the public routing, proxy, or kubelet records, or
    repair kube-state-metrics. The bridge reads both named replicas and keeps an alert that
    either one reports, so a lagging replica cannot hide an alert. Keep that union and record
    each replica mismatch that a later check finds. At 03:17 UTC on December 3, all three
    sources reported the same firing alerts. Only pending alerts on short-lived Dagster step
    Pods differed. At 21:34 UTC on December 3 and 00:02 UTC on December 4, all three reported
    the same 14 alerts. At 12:17 and 17:23 UTC on December 4, all three reported the same 4 and
    12 alerts. At 06:59 UTC on December 5, replica 0 lacked one firing alert for a Job that
    failed one minute before. Forty-two seconds later all three had it. At 14:15 UTC on
    December 7, all three reported the same 8 alerts. At 11:44 UTC on December 8, each source
    reported 14 alerts. Replica 0 held the `thingsboard-timescaledb-0` memory alert as pending,
    because a 75-second gap in its memory samples at 09:01 UTC started the timer again. The
    other two sources held it as firing. At 00:46 UTC on December 9, all three reported the
    same 14 alerts. At 15:40 UTC on December 10, replica 0 held the CPU underuse alert of the
    East writer as pending, and the other two sources as firing. The two replicas saw the ratio
    pass 0.20 in different minutes. At 05:50 UTC on December 22, each firing alert was in all
    three sources. Only a pending alert on a short-lived CI runner Pod was missing from
    replica 0. At 03:42 UTC on December 24, replica 0 held 16 `KubeJobFailed` alerts of
    `ihv-cenic` as pending, and the other two sources held them as firing. In the hour before,
    replica 0 missed scrapes of the kube-state-metrics port 8443. Its lowest `up` was 0, and a
    Job series had 56 of 60 samples. So each gap started the 15-minute timers again.
    [December 24 check](tmp/tasks/k8s/prometheus-via-pod-1224/README.md#replica-check)
    [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and
    [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
    Wait: a replica mismatch in a later check. Namespace access cannot see the routing records.
  - [WAIT] Verify pending memory timers through exporter recovery. The guard requires fresh
    memory samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) Wait:
    the next kube-state-metrics exporter recovery. Namespace access cannot repair the exporter.

- [WAIT] Apply the West-first rule to the other persistent database Pods outside West. These
  ran on East, south-east, or Pacific storage on December 2: ThingsBoard PostgreSQL `east`,
  `pacific`, `south-east`, and `east-expiry-drill`, TimescaleDB `east` and `pacific`, CVAT
  PostgreSQL `east` and `pacific`, alert-audit PostgreSQL `east`, and the East and Pacific
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. On
  December 18 we deleted `east-expiry-drill` and its claims with our approval. The ThingsBoard
  `pacific` copy is hibernated since December 13, with the West archive as its mirror. A design
  on December 3 proposes WAL archiving to regional buckets and recovery drills, with a first
  trial on the alert-audit database that needs our approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) On
  December 4 the preparation found that the alert-audit image has no `barman-cloud` tools, so
  the trial first changes it to `ghcr.io/cloudnative-pg/postgresql:18.7-system-trixie`. Both
  databases use the `C` collation, so the C library change keeps index order. In-tree archiving
  ends in CloudNativePG 1.31.0, and its plugin needs an operator-namespace install. The archive
  patch and a drill cluster passed server dry runs.
  [Trial preparation](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md)
  We approved the trial on December 5. It used in-tree archiving, because namespace access
  cannot install the plugin. At 07:40 UTC the cluster archived WAL, but the CloudNativePG image
  has no account for UID 70, which owns the data. Peer authentication failed, so the cluster
  went back to the Alpine image at 07:57 UTC with the same claims.
  [Trial](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#trial-on-december-5-rolled-back)
  Image `ihv-alert-audit-postgres` adds that account and passed a local build and a peer
  authentication check.
  [UID 70 image](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#uid-70-image)
  The repeat at 08:42 UTC used the published image with the tag `18.7-ihv.1` and no
  `retentionPolicy`. The database was down for about 3 minutes. WAL archiving works, and the
  first base backup completed at 08:48 UTC. A drill cluster in East recovered from the archive
  and matched the West rows at 08:47 UTC. The failure alert now fires only while the newest
  archive attempt failed, so a short S3 outage does not page.
  [Repeat](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#repeat-on-december-5-with-the-uid-70-image)
  Each further database restarts a production writer, so it needs our decision. Six Pods read
  West claims from nodes outside West. The CVAT and JupyterHub deploys at 02:17 UTC on December
  3 moved five of them to West nodes: two CVAT workers, ClickHouse, kvrocks, and the hub.
  [Deploys](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/deploy-1203/README.md) At 03:58
  UTC the WebDAV server moved to `k8s-u200-00.calit2.optiputer.net` in West. Its West
  preference comes from commit `c63ce276`, and it answered HTTP 200. All six Pods now run in
  West. [WebDAV move](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/webdav-apply/apply.log)
  The Pacific replica memory task ends when that replica retires. Delete no claim or database
  resource without our approval for that object, because an operator can delete its claim.
  [Inventory](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/README.md) ThingsBoard and Map
  PostGIS West began archiving on December 7. Wait: the WAL archiver subtask.
  - [WAIT] Qualify a namespace-owned WAL archiver before CloudNativePG 1.31.0 removes in-tree
    `barmanObjectStore` archiving. The operator ran 1.29.2 on December 18, and its admission
    warning names 1.31.0. A WAL-G Job backed up an isolated PostgreSQL fixture, streamed its
    WAL to East S3, and restored it to the chosen point.
    [Probe output](tmp/tasks/dev/cnpg-backup-qualification-1211/walg-namespace-proof.log) On
    December 22 we chose one design for each database: a `wal-g wal-receive` Deployment on a
    replication slot, a weekly remote `wal-g backup-push`, and a check CronJob. It restarts no
    database. Since December 22 it archives all six databases, and none uses barman.
    [Record](tmp/tasks/dev/walg-archiver-1222/README.md) Wait: the first purge reads of
    February 2 to 7, and January 21, 2027.
    - [x] Build an `ihv-wal-g` image with WAL-G v3.0.10 pinned by SHA-256. Pipeline 99346
          published
          `ihv-wal-g@sha256:4e27f2fd432495acd2dc0f33072342f6f9a35fbb10753e48b893dc71e29de060`.
    - [x] Qualify it on a West CloudNativePG cluster with the production layout: failover to a
          new timeline, a receiver outage up to `max_slot_wal_keep_size`, `wal-verify`, and a
          point-in-time restore across the timeline. Done December 22 on `walg-qual-1222`:
          every test passed. A liveness probe cut the failover delay from 4 min to 79 s.
          [Qualification](tmp/tasks/dev/walg-archiver-1222/README.md#qualification)
    - [x] Delete the qualification cluster `walg-qual-1222`, its claims, and the S3 prefix
          `IHV/BACKUPS/walg-qualification/walg-qual-1222`. Done December 22 at 03:47 UTC after
          our approval: 35 archive objects, the Cluster, and its four claims are gone.
          [Delete](tmp/tasks/dev/walg-archiver-1222/README.md#qualification-cluster-delete)
    - [x] Turn on the archiver for CVAT PostgreSQL West. Done December 22 at 02:20 UTC with no
          restart: a receiver, a daily base backup, and a 15-minute check. A restore drill from
          the archive matched the live row counts.
          [Production](tmp/tasks/dev/walg-archiver-1222/README.md#production)
    - [x] Turn on the archiver for TimescaleDB West, with a permanent Patroni slot. Done
          December 22 at 02:20 UTC with no restart: a receiver, a weekly base backup, and a
          15-minute check. The first base backup took 10.5 min, and the check passed at 02:38.
          [Production](tmp/tasks/dev/walg-archiver-1222/README.md#production)
    - [x] Find why the receivers of alert-audit and Label Studio restarted 7 times each in 72
          hours. Done: all 14 restarts came on December 22 between 21:00 and 21:20 UTC, when
          the approved node lists restarted each single-instance database. `wal-g` exits 1 on
          `connection refused`. The 15-minute checks pass `wal-verify` across the window, so
          the WAL has no gap. `CPUThrottlingHigh` comes from the liveness probe: one `psql` run
          uses 40 ms of CPU against a quota of 12 ms in each 100 ms period.
          [Record](tmp/tasks/k8s/walg-receiver-restarts-1224/README.md)
    - [x] Set the liveness `periodSeconds` of `wal-receive` from 30 to 300 in the 6 archive
          manifests, so the probe bursts stop `CPUThrottlingHigh` on 4 receivers. A lost slot
          then restarts the receiver after 15 min. Each receiver restarts once, and the slot
          keeps the WAL.
          [Options](tmp/tasks/k8s/walg-receiver-restarts-1224/README.md#fix-options) On
          December 28 we approved option A. Apply the receivers one at a time, and read the
          15-minute check of each before the next. Commit 565f2e335 sets 300 s. Each check
          passed after its receiver, the last at 03:56 UTC on December 28.
          [Receivers](tmp/tasks/dev/decisions-1228/README.md#wal-g-receivers-decision-7)
    - [WAIT] Keep each WAL-G archive by our December 22 policy: a weekly base backup, at least
      30 days of base backups and WAL, and a monthly check that restores the backups before it
      deletes older ones. The purge also covers the 0.31 GB that the evicted first TimescaleDB
      backup left. The CVAT backup runs weekly since December 22 at 04:59 UTC, on Sunday at
      09:17 UTC. [Retention](tmp/tasks/dev/walg-archiver-1222/README.md#retention) Wait: the
      first purge reads of February 2 to 7.
      - [x] Add the CronJob `<archive>-retention` to each archive manifest: plan, restore in a
            scratch claim as large as the writer's data volume, then purge before the boundary.
            The six archives take days 2 to 7 of each month.
            [Runbook](storage/recovery/walg/README.md#retention)
      - [x] Apply the six CronJobs and run one Job from each. Done December 22: with standing
            scratch claims, no fsync per extracted file, resumed S3 reads, and the node profile
            `walg-archive`, each archive restored its newest backup and deleted nothing.
            TimescaleDB took 230 s and opened `timescaledb 1914` relations.
            [Qualification](tmp/tasks/dev/walg-archiver-1222/README.md#qualification-of-the-monthly-run)
      - [x] Fail the restore check when a database does not open, and remove the files of an
            earlier run from the standing claim. Done December 22: `ihv-wal-g` `51ceae1b`
            carries both, and the six archives run it.
      - [WAIT] Read the first purge of each archive in its run on February 2 to 7. Wait: no
        backup is 30 days old before January 21, so the January runs delete nothing.
    - [x] Run a TimescaleDB restore drill: copy `wal-g` into the Spilo image and restore the
          newest backup in a scratch Pod. Compare row counts with the live database. Done
          December 22: the newest backup restored in under 3 minutes and replayed to
          `3B/A812E228`. Every count before the 11:00 UTC cutoff matched the live standbys:
          `device_telemetry` 15,185,934 rows, `bridge_points` 52,765,438 rows, equal on each of
          807 bucket days, and the four state tables.
          [Drill](tmp/tasks/dev/timescaledb-restore-drill-1222/README.md)
    - [x] Move the four CloudNativePG archives to the WAL-G archiver before the operator
          reaches 1.31.0: ThingsBoard native, Map PostGIS West, alert audit, and Label Studio.
          Done December 22 from 11:34 to 11:39 UTC with our approval and no restart. The four
          Clusters and the sources of their copies lost `barmanObjectStore`. The daily barman
          base backups and `ihv-wal-archive-receipt-check` retired. The ThingsBoard primary
          keeps 4 GB of WAL, and its mirrors refresh twice a day. Each archive command still
          succeeded, each receiver stored the next segment, and the six checks passed at 11:41
          UTC. The old barman objects stay.
          [Barman removal](tmp/tasks/dev/walg-archiver-1222/README.md#barman-removal)
    - [x] Remove `storage/recovery/protection/wal_archive_receipt_check.py`, its tests, and its
          entry in `common/README.md` at the next build of the alert-audit-backup image. Its
          CronJob retired on December 22. Done December 24: the module, its test, its line in
          the source list, and its import in the image check are gone. The `common/README.md`
          entry was gone already. The next build drops it from the image.
    - [WAIT] Choose whether to keep the old barman objects under `IHV/BACKUPS/cnpg-wal/` and
      `IHV/BACKUPS/cnpg-wal-trial/`, and the barman-cloud tools in the database images. Each S3
      prefix needs our approval before a delete. Wait: January 21, 2027, when each
      CloudNativePG WAL-G archive holds 30 days.
    - [x] Stop the CPU throttling of the WAL-G receivers. `CPUThrottlingHigh` (info) showed 11%
          to 44% of periods throttled at a 1 to 3 mCPU average under the 120m limit. On
          December 22 at 05:58 UTC each receiver ran with `GOMAXPROCS=1`, and the six checks
          passed. [Receiver CPU](tmp/tasks/dev/walg-archiver-1222/README.md#receiver-cpu)

- [WAIT] Promote the scripts that tasks rebuilt to owner tools, with parameters and tests. Work
  in slices: add the tools of one skill, write that skill, then start the next slice. A project
  skill can point at a tool only after it exists. We chose this order on December 23. The
  Splat, map, and Label Studio tools are in [splat/TODO.md](splat/TODO.md),
  [map/TODO.md](map/TODO.md), and [vision/TODO.md](vision/TODO.md).
  [Survey](tmp/tasks/dev/tmp-audit-1222/README.md#code-to-promote) Wait: the area tools of
  `splat-release` and `gpu-trial`. The first runs of both rollouts of December 24 passed.
  - [x] Node review: add `review_record` and `review_time_rule --state`. `review_record` writes
        the keep, trim, and release decisions of one review from a JSON file, in the layout
        that Prettier gives the registry, and fails on any other change. `--state` adds whether
        NRP lists each node, its Ready status, other true conditions, taints, and a cordon.
        They replace the `update_registry.py` and `state.py` copies. A read on December 23
        found `CPUFailed` on `k8s-haosu-03` and `CperHardwareErrorFatal` on `suncave-14`, two
        of the records due December 25.
  - [x] Node review: add `sync_live_lists.py` before the node reviews of December 25 to
        January 2. It patches the live lists that `live_drift` reports, one object at a time,
        and holds StatefulSets and database clusters. A dry run on December 23 read all 89
        consumers: 86 current, 2 absent, and `hub` with the old list that waits for a Helm
        upgrade. With `k8s-haosu-03` released in a copy of the registry, the server accepted 56
        patches, the tool held 9 database clusters, and the NRP utilization webhook refused 20
        Deployment and StatefulSet patches.
        [Dry runs](tmp/tasks/dev/node-review-1225/README.md#live-list-sync-dry-runs)
  - [x] Write the project skill `node-review`.
        [.claude/skills/node-review/SKILL.md](.claude/skills/node-review/SKILL.md) gives the
        eight steps of a review, from the time rule to the live list sync, with the approvals
        and the gotchas of past reviews. `sync_live_lists --all` takes each published consumer.
  - [x] Jobs: add `k8s/jobs/follow_job.py` on a shared `k8s/jobs/job_evidence.py`. It follows a
        Job and saves its logs and events before NRP deletes the Pods. It replaces 73 Job
        watchers. Logs are append-only, with one file for each container run, so a rotated log
        keeps its start. On the ODM rerun `rerun-06` it saved a 6.9 MB log that equals a fresh
        full read. `common/io/redaction.py` now holds the shared redaction.
        [Record](tmp/tasks/k8s/follow-job-1223/README.md)
  - [x] Jobs: add the launch options of `follow_job.py` from the survey.
        `--job N --from-cronjob CJ` makes the Job first, and takes its name from `--job`, not
        from a second `--name`. `--cronjob CJ --since TIME` waits for the first scheduled run,
        and reads only the CronJob on each poll. `--delete-on-success` deletes the Job with a
        UID precondition, after it saves the evidence. Three live runs of
        `ihv-failed-job-archive` passed on December 23.
        [Launch options](tmp/tasks/k8s/follow-job-1223/README.md#launch-options-of-december-23)
  - [x] Jobs: close three gaps of `follow_job.py` that the review found. A Pod status that lags
        a restart can send the read of an ended run to the next run. The summary does not name
        the S3 bundle of a failed Job below `_logs/job/`. A follow that starts after a log
        rotation does not mark the missing start of the log.
        [Review](tmp/tasks/k8s/follow-job-1223/README.md#review-of-december-23)
        [Gaps](tmp/tasks/k8s/follow-job-1223/README.md#gaps-of-december-23)
  - [x] Jobs: add `k8s/jobs/reader_pod.py`. It replaces 70 sleeping-Pod manifests. The tool
        starts a reader Pod with a claim or S3 keys. It runs a script from standard input,
        fetches files in 8 MiB pieces with a SHA-256 check, and stops the Pod. Each profile
        takes the pin of a committed file. `constrain_job_nodes` now places a bare Pod. We left
        out `push`, because the survey found one push. We left out the `colmap` and `trainer`
        profiles, because no committed file pins their images.
        [Record](tmp/tasks/k8s/reader-pod-1223/README.md) A live start, exec, fetch, and stop
        passed on December 24: a fetch of 9 MiB in two pieces matched its SHA-256, and the
        claim mounted read-only.
        [Live run](tmp/tasks/k8s/reader-pod-1223/README.md#live-run-of-december-24)
  - [x] Jobs: add `k8s/jobs/derived_job.py` and the WAL-G drill renderer in
        `storage/recovery/walg`, for restore drills and health probes. `derived_job.py` makes a
        Job from a committed CronJob, Job, or Deployment, and follows it. `restore_drill.py`
        runs the plan and restore steps of a retention CronJob and prints the result in place
        of the purge. It does not start while the scratch claim is in use or near the monthly
        run. [Record](tmp/tasks/k8s/derived-job-1223/README.md) On December 24 the NRP webhook
        admitted a `derived_job` Job that `verify_image` made. Done: we approved one live drill
        of `cvat-postgres-walg`, and it passed at 09:06 UTC on December 24. It restored the one
        base backup, replayed 8 WAL segments, found 873 relations in `cvat`, and deleted
        nothing.
        [Live drill](tmp/tasks/k8s/derived-job-1223/README.md#live-drill-of-december-24)
  - [x] Write the project skill `run-job`. Name `follow/summary.json` as the result of a run,
        and make our approval a step before a live `restore_drill run`.
        [Record](tmp/tasks/dev/run-job-skill-1223/README.md)
  - [x] Rollouts: add `k8s/dev/apply_committed.py`, which applies a manifest from `HEAD`. Reuse
        the commit reader of `k8s/images/apply_image_pin.py`. Fix the three scripts that apply
        working files: `k8s/jobs/apply_keeping_suspend.sh` (lines 41 and 42),
        `k8s/failure_logging/apply_restart_failure_logging_manifests.sh` (lines 45, 49, and
        51), and `k8s/nodes/publish_node_exclusions.sh`. Then add
        `follow_job.py --apply REV:PATH`, which applies a committed Job manifest and follows
        the Job. Merge the commit reader of `k8s/jobs/derived_job.py` with it, and warn when
        the working file differs from `HEAD`. We left out `follow_job --apply`. Two routes
        cover it: `derived_job run --kind Job` makes a Job with a new name from a committed
        manifest and follows it, and `apply_committed apply` followed by `follow_job --job`
        keeps the name of the manifest and its other objects.
        [Record](tmp/tasks/k8s/apply-committed-1223/README.md)
  - [x] Rollouts: add the staged order and the first-run watch of an image rollout, on
        `follow_job.py`. Since December 23, `k8s/images/apply_image_pin.py` applies the pins.
        Together they replace 10 rollout kits. `apply_image_pin --only NAMESPACE/NAME` applies
        one stage, and `--applied FILE` lists each applied object with its time.
        `k8s/jobs/watch_first_runs.py` follows the first scheduled run of each CronJob in that
        file, in one loop. [Record](tmp/tasks/k8s/first-run-watch-1223/README.md)
  - [x] Rollouts: end a first-run watch at its first read when the job template of the CronJob
        names the new image in no container. Such a watch now ends as `unpinned`, with status 0
        like `suspended`.
        [Record](tmp/tasks/k8s/first-run-watch-1223/README.md#unpinned-cronjobs)
  - [x] Rollouts: add `dev/tools/pipeline.py` to wait for a pipeline, trace a failed job, and
        print the image digests. It replaces 17 pipeline watchers. `wait --commit` follows the
        newest pipeline that holds the commit and ends at the first failed job. `digest` counts
        only a published or reused report with a digest. Retries stay in GitLab.
        [Record](tmp/tasks/dev/pipeline-tool-1223/README.md)
  - [x] Rollouts: add `k8s/images/verify_image.py`. It replaces 96 new-image smoke Jobs. `run`
        copies a committed CronJob, Job, or Deployment that uses the image with `derived_job`
        and runs the check as a quiet Job. A consumer with other containers needs a command for
        each. No such workload uses the JupyterHub profile images, so their 23 listed smoke
        Jobs stay with the check Pods in `notebooks/k8s/`.
        [Record](tmp/tasks/k8s/verify-image-1223/README.md)
  - [x] Rollouts: add a check Pod for the `ihv-sensor-jupyterhub` profile image in
        `notebooks/k8s/`, as the yolo, sam3, and nerfstudio images have. `verify_image` cannot
        check it, and the survey found 4 `sensor-nb-smoke` Jobs. Done:
        `notebooks/k8s/check-sensor-jupyterhub-env.pod.yaml` runs the home step and both
        notebooks. A test keeps it on the profile image, the Dockerfile pins, and the notebook
        lines that it edits. [Record](tmp/tasks/notebooks/sensor-check-pod-1224/README.md)
  - [x] Rollouts: let `derived_job` set the CPU and memory of a container, and let
        `verify_image` use it for a short check. A copy keeps the requests of its consumer, and
        NRP blocks our Pod creates when more than 4 Pods use under 20% of their memory request.
        Done: `derived_job --resources C=CPU,MEMORY` and `verify_image --resources CPU,MEMORY`.
        [Record](tmp/tasks/k8s/job-resources-1224/README.md)
  - [x] Rollouts: add `native_probe --image` and `RUNTIME_IMAGE` in the validation. Build
        `native_probe.pinned_job` on `derived_job`, with `--image-repo` and `--node`. A probe
        keeps the deadlines of the live template, and a refused create is now a `Refused`
        result, not a traceback. [Record](tmp/tasks/k8s/native-probe-image-1224/README.md)
  - [x] Rollouts: add `k8s/failure_logging/qualify_runtime.py` with probe templates in the
        repo. With `native_probe --image` and `RUNTIME_IMAGE`, it replaces 112 files in 21
        failure-runtime kits. The probe code ships in the runtime image first, because a
        template holds parameters only. Its first live run also qualifies
        `native_probe --image`, which the NRP webhook refused on December 24. Done: pipeline
        99826 published `ihv-failure-runtime@sha256:5c867e25…`. Both probes and their S3
        readback passed at 03:48 UTC on December 24, and `native_probe --image` passed at 03:51
        UTC. [Record](tmp/tasks/k8s/qualify-runtime-1224/README.md)
        [Proposal B](tmp/tasks/dev/tmp-audit-1222/evidence/report-ops-scripts.md)
  - [x] Rollouts: add probes of the Bash wrapper and of the failed-Job archive to
        `qualify_runtime`, and a `--validate-delivery` step. Done: `run` also runs a quiet copy
        of the Bash wrapper Job `failure-log-validation-restart` and a copy of
        `ihv-failed-job-archive`, and checks the outcome, the log, and the Bash bundle. It
        deletes the Bash copy after its checks, before `KubeJobFailed` fires.
        `--validate-delivery` keeps the channels of the Bash Job. On December 24 at 05:23 and
        05:28 UTC live runs of runtime `22c97e97` passed each probe and copy.
        [Record](tmp/tasks/k8s/qualify-consumers-1224/README.md)
  - [x] Write the project skill `rollout`. Give a standard `verify_image` check for each kind
        of image, because no file keeps one. Done: `.claude/skills/rollout/SKILL.md` gives the
        check of each kind as a rule that reads the Dockerfile and the consumers. The NRP
        webhook refused the first live checks, so they run again with `qualify_runtime`.
        [Record](tmp/tasks/k8s/rollout-skill-1224/README.md)
  - [x] Alerts: fix the guide of `k8s/diagnostics/prometheus_query.py` and add `--via-pod`. It
        replaces 750 query files and 301 raw `curl` calls. Done: `--output -`,
        `--format table`, `--via-pod NAMESPACE/POD[:CONTAINER]`, four read sets, and the table
        Cluster reads in `k8s/README.md`. Its first reads of both replicas found a mismatch,
        now in the item on consistent alert state.
        [Record](tmp/tasks/k8s/prometheus-via-pod-1224/README.md)
  - [x] Alerts: add `k8s/dev/health_snapshot.py`. It replaces 5 `health.sh` and 6 identical
        `failed_detail.sh` scripts. Done: nine read-only sections write JSON and `summary.md`,
        and each failed Job keeps its Job, Pods, and redacted logs. Its first live run took 46
        seconds and found 21 failed Jobs and 2 probe Pods that an early `qualify_runtime` left.
        [Record](tmp/tasks/dev/health-snapshot-1224/README.md)
  - [x] Alerts: give a DNS failure of `archive_failed_jobs` one more attempt. On December 24 at
        02:35 UTC, `[Errno -3] Try again` failed its run with no second attempt. Done: runtime
        `22c97e97` retries `EAI_AGAIN`, and a name that does not resolve still fails at once.
        It passed `qualify_runtime`, a copy of the archive, and a Bash wrapper Job. 18 routine
        objects run it, 2 of them in mcp, and the archive run of 05:10 UTC passed.
        [Record](tmp/tasks/k8s/dns-runtime-1224/README.md)
  - [x] Rollouts: roll runtime `22c97e97` to the 16 objects that write data, such as the backup
        CronJobs, the S3 mirrors, and the Deployment `ihv-purpleair-sync`.
        [List](tmp/tasks/k8s/dns-runtime-1224/README.md#pins-and-diff) Stage 3 applied 2
        objects at 09:09 UTC on December 24, and both first runs passed. Stage 4 applied the
        other 14 CronJobs at 09:17 UTC. The first run of each of 13 passed between 09:21 UTC on
        December 24 and 06:27 UTC on December 25. `s3-bucket-mirror-east` stays suspended until
        its seed Job passes, so it has no run yet.
        [Watch](tmp/tasks/k8s/dns-runtime-1224/watch-data-2/summary.json)
  - [x] Tests: pause before the signal in the three tests that signal a `sleep & wait` shell
        right after its ready mark. On December 24 a wrapper test got 137 after the 10 s grace,
        because its TERM came before the shell blocked in `wait`. Done: a 0.5 s pause, as in
        the other tests of a background child.
        [Record](tmp/tasks/dev/probe-test-leak-1224/README.md#second-failure-of-the-same-shape)
  - [x] Tests: make `test_probe_command_exits_143_on_term` stop its script after a time-out. On
        December 24 its time-out in job 214225 left the script and its pipe, and the
        `gc.collect()` of the next wrapper test failed that test too. Done: a `with` block and
        a kill in `finally`. With a forced time-out, the wrapper test now passes.
        [Record](tmp/tasks/dev/probe-test-leak-1224/README.md)
  - [x] Rollouts: make `verify_image` copy a CronJob or a Deployment by default. On December 24
        it copied the one-off Job `chirpstack-archive-backup-east-readback`, whose ConfigMap a
        run makes, so the check Pod never started. Done: the default takes a CronJob or a
        Deployment before a Job, then a Pod of only the image.
        [Record](tmp/tasks/k8s/rollout-skill-1224/README.md)
  - [x] Alerts: add `k8s/failure_logging/read_bundle.py` and a committed readback Pod. They
        replace 99 bundle readers and 66 readback Pods. Done: `read_bundles.py` reads in a
        `reader_pod` rclone reader in `ihv-cenic`, whose image is the committed pin. A live run
        fetched 5 bundles of the alert email CronJob, 35 files, each with a matching SHA-256.
        [Record](tmp/tasks/k8s/read-bundles-1224/README.md)
  - [x] Write the project skill `alert-audit`. Done: `.claude/skills/alert-audit/SKILL.md`
        takes a snapshot, sorts each finding into known or new, and reads with the tools of
        Cluster reads.
  - [x] Storage: add `storage/recovery/protection/claim_archive.py`. It replaces 55
        claim-archive files. Done: `claim_archive.py` archives and proves each claim in the
        Pod. `claim_archive_job.py` runs it as a Job from the committed image pin and recovery
        recipient, and refuses a claim that a running Pod mounts. On December 24 the server
        accepted a dry run for a retained 1 GiB claim.
        [Record](tmp/tasks/storage/claim-archive-1224/README.md)
  - [x] Storage: roll the pin of `ihv-alert-audit-backup` with `claim_archive.py` with the
        skill `rollout`. Pipeline 99842 published
        `ihv-alert-audit-backup@sha256:1f47b77059b39bd88423d4613dcb6fb6b0bb70e1afacd7918a9b2026b0a43bc0`
        on December 24 at 06:05 UTC, without the retired WAL archive receipt check. Commit
        `952d2b4d9` pins it. Stage 1 applied `ihv-alert-audit-backup-east` at 09:27 UTC, and
        its first run passed. Stage 2 applied the other 9 CronJobs at 09:32 UTC. The first run
        of each of 8 passed between 10:11 UTC on December 24 and 09:11 UTC on December 25.
        `direct-odm-state-backup-pacific` stays suspended, so it has no run.
        [Watch](tmp/tasks/storage/claim-archive-1224/watch-backup-2/summary.json)
  - [x] Write the project skill `s3-read`. Done: `.claude/skills/s3-read/SKILL.md` reads with
        `read_bundles`, or with an rclone reader of `reader_pod` and the read-only keys. On
        December 24 a live reader ran each of its rclone commands.
        [Record](tmp/tasks/storage/s3-read-skill-1224/README.md)
  - [WAIT] Write the project skills `splat-release` and `gpu-trial` after their area tools.
    Wait: `splat_stage_job.py` and the Splat release tools in [splat/TODO.md](splat/TODO.md),
    and `trial_job.py` in [map/TODO.md](map/TODO.md). A skill can point only at a tool that
    exists.

### Maintenance

- [x] Count conflicting drone memberships in one pass.

- [x] Index reviewed drone recordings by object keys.

- [x] Select each Insta360 capture once in preference order.

- [x] Build sorter media sets from one folder index.

- [x] Group sorter keys by S3 source in one pass.

- [WAIT] Review the ExifTool pin each quarter. Run `python3 -m dev.tools.check_exiftool_pin`.
  When CPAN has a newer production release, read its change notes for tags that our code reads,
  such as GPS, dates, and DJI or Insta360 tracks. Then set the new version and SHA-256 in
  `dev/install/install_exiftool.sh`, and build the Dagster and sorter images to qualify it.
  Wait: the next review, about March 16, 2027.

- [SKIP] Let the Pacific map copy `map-postgis-pacific-recovery-20261116` read the West
  writer's WAL archive, as the East copy did from December 16. Blocker: on December 22 we
  removed the barman archive from the writer and from the East copy's source, so both copies
  stream only from the writer.
  [Replication](storage/map-postgis-regional-replication.md#wal-archive)

- [WAIT] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or
  late Job in its task, with the saved logs. The check marks a failed Job with `recoveredBy`
  when a later run of its CronJob passed, and it sends no message. Each check has a record in
  `tmp/tasks/dev/data-protection-check-MMDD/README.md`. This item at `6619c3a7b` holds the
  results of December 10 to 29. The December 29 check at 01:40 UTC found 12 Jobs to review, and
  11 had a record. The new one is an East ChirpStack backup whose pull of the failure runtime
  stalled on `gpu-05.nrp.mghpcc.org`, and later runs passed.
  [Check](tmp/tasks/dev/data-protection-check-1229/README.md) Wait: the December 30 run.
  - [WAIT] Decide whether the check reads the seven daily backups without the label
    `app.kubernetes.io/part-of: ihv-data-protection`: `direct-odm-state-backup-east`, `-s3`,
    and `-pacific`, `influxdb-backup`, `-central`, and `-south-east`, and
    `thingsboard-native-postgres-backup`, whose run failed on December 30. The check lists Jobs
    by that label only. Wait: our approval to change the live backup CronJobs.

- [WAIT] Weekly: run
  `python3 -m dev.tools.tmp_audit --include-scratchpads --plan tmp/cleanup-plan.json`. Move the
  code that a second task copied to its owner. Ask us to approve the plan, then apply it, as
  [dev/TEMPORARY_FILES.md](dev/TEMPORARY_FILES.md#cleanup) says. On December 24 we approved the
  full plan, and apply deleted 2,045 entries and 3.59 GiB.
  [Deletion](tmp/tasks/dev/tmp-audit-1222/README.md#deletion-of-december-24) Wait: the next
  run, about December 31, 2026.

- [SKIP] Recover the full SRT sidecars of B-North clip 0005 from July 23,
  `DJI_20260723141823_0005_{D,F}_point187.SRT`. Both copies in
  `IHV/SORTED/BLOCKS/B-North/2026-07-23/m3m/DJI_202607231342_008/` stop at 1 MiB, and the `_D`
  sidecar ends inside record 2,834 of about 3,865. A listing of all 1,984,876 objects in the
  bucket found no other copy. The missing records cover the return and landing, so the Splat
  frame selection loses no sensor pass. Blocker: no original copy exists, and on December 28 we
  closed the item. [Record](tmp/tasks/splat/route-frames-1213/README.md#truncated-sidecar)

#### Analysis

- [WAIT] Roll the longer error tail of the WAL-G steps out with the next `ihv-wal-g` build. At
  01:26 UTC on January 2 a `wal-verify` failure on `cph-dgx-node7` kept only the last 400
  characters of the wal-g output. They began inside its localhost fallback, so the log lost why
  the connection to `PGHOST` failed. `storage/recovery/walg/walg_command.py` now keeps 2000
  characters. The image runs on 24 WAL-G objects, with the WAL receivers and the backups, so
  its rollout needs our approval. [Failure](tmp/tasks/dev/failures-0102-0132/README.md) Wait:
  the next approved `ihv-wal-g` rollout.
- [x] Refresh the code index, the orphan report, and the duplicate report. Run
      `python3 -m dev.analysis.code_index`, then `python3 -m dev.analysis.orphans` and
      `python3 -m dev.analysis.duplicates`. Run them in our checkout beside the `mcp` checkout,
      because the index reads the imports of `../mcp`. Check that `tmp/analysis/manifest.json`
      names the current commit and no failed file. Check that `tmp/analysis/orphans.jsonl`
      holds no module with a `__main__` guard, no notebook, and no function with a registration
      decorator. Check that each member of `tmp/analysis/duplicates.jsonl` is a function or a
      method of the index, in one group only.
- [x] Review the pending orphans. Run `python3 -m dev.analysis.review_batches`, and record a
      decision for each orphan in `tmp/analysis/review/` with
      `python3 -m dev.analysis.decisions record`. Ask us to approve each `remove`, `move`,
      `wire`, and `fix-index` decision, then run `decisions approve`. Put each approved code
      change in a task. Check that `python3 -m dev.analysis.decisions summary` shows 0 pending
      and 0 changed orphans.

Last completed: 2026-12-21

## Deferred

- [WAIT] Qualify the coordinated relay schedule if the East writer starts to use
  `--verification-session`. The live East CronJob passes no arguments, so it runs the
  sequential writer. Each check below needs a full production relay run and an independent
  readback. Wait: an East writer that uses `--verification-session`.
  - Check relay passes in batches. A relay run now checks each pass as one batch, so a deadline
    loses that pass's proofs. The sequential East writer saves proofs after each batch of about
    30 minutes of reads.
  - Measure the bounded writer metadata checks during a full proof merge. Preserve proof order
    and atomic output.
    [Writer validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md)
  - Release reader reservations after each checksum report. Bind each relay to the exact writer
    UID and its remaining time budget.
    [Scheduled launcher check](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md)
  - Measure the bounded East reader metadata scan. Preserve both fingerprint checks and sorted
    checksum proofs.
    [Reader validation](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md)
- [WAIT] Add an age limit to mirror proofs if the threat model must cover deliberate edits on
  the East claim. A proof stays valid until a file changes, so a person who writes to East can
  edit a file and its proof line together. The independent reader then passes. Wait: a threat
  model that must cover deliberate edits on the East claim.
