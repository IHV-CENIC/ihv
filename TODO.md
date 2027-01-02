# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Current Tasks

### Urgent

- [WAIT] Update the dependencies with known advisories in our images, and rebuild and roll out
  each image. [Advisories](tmp/tasks/k8s/version-audit-1222/README.md#first-run) On December 28
  we approved the auth rollout below. Wait: the map auth subtask.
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
  - [WAIT] Replace the Pacific copy with a new base backup. Wait: the NRP repair of
    `rook-pacific`, and our approval to delete the claim `thingsboard-postgres-pacific-1`.
  - [WAIT] Give each ThingsBoard copy a restore path from the WAL-G archive of the primary, so
    that a copy that falls more than 4 GB behind can still catch up. The operator reads only a
    Barman Cloud archive, and NRP has no Barman Cloud plugin. On December 28 we chose options A
    and C.
    [Options](tmp/tasks/sensors/thingsboard-pacific-wal-gap-1226/README.md#restore-path-for-the-copies-options-december-28)
    Wait: subtask A.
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
  - [WAIT] Read the first runs of the restart CronJobs and the alert digest on `1e96b475…`.
    Wait: their next runs, the digest at 11:00 UTC on January 2 and the restarts at 02:00 to
    05:00 UTC on January 3 (`rollout2/watch-long/`).

- [/] Second pass: simplify and speed up our workflows, as we asked again on December 30. The
  decisions at the end of the first pass hold: no affected-test selection, no CI sharding, and
  no retirement list. The pass ended after 22 slices on December 31, when each candidate left
  needed our approval or a design choice, or kept a wait that its test proves.
  [Record](tmp/tasks/dev/simplify-goal-1230-pass2/README.md#candidate-list) On December 31 we
  chose each waiting subtask, and we added two tasks: the scripts out of our manifests and the
  shared test fakes.
  - [/] Compare only sizes in the nightly sync `ihv-s3-to-cephfs-nightly`, and sizes and
    modification times each Sunday (UTC), as we chose on December 31. On December 31 the sync
    ran 3 h 21 min, nearly all of it one S3 `HEAD` for each of 853,000 unchanged objects. Each
    weeknight run now uses 32 checkers and sends no `HEAD`. The Sunday run keeps the old
    comparison and its 8 checkers.
    [Probe](tmp/tasks/storage/s3-cephfs-checkers-1231/README.md#options-for-us)
    - [WAIT] Read the first two runs. The size-only run of January 1 took 12 min, from 02:00 to
      02:12 UTC. It copied 1,422 new files (171 MiB) and deleted none.
      [Log](tmp/tasks/storage/s3-cephfs-checkers-1231/first-run-0101/sync.log) Wait: the Sunday
      run at 02:00 UTC on January 3.
  - [x] Compare each compute log of the regional S3 artifact copies by the MD5 of both listings
        each night, and download every log each Sunday (UTC), as we chose on December 31. On
        December 31 Central took 99 min and East 73 min to download all 129,654 logs on both
        sides. A read-only probe found the download nearly the whole run. The state archives
        keep a nightly download. Publish `s3-mirror` and pin it in both CronJobs with the
        preflight above. [Probe](tmp/tasks/storage/regional-artifact-proof-1231/README.md)
    - [x] Read the first runs of the nightly MD5 proof, on January 2 with image `82f6867f`.
          Central took 26 min, and East 27 min, in place of 83 and 54 min on January 1. The
          hash check matched 132,405 and 132,408 compute logs with 0 differences, and the
          download matched the 21 state archives.
          [First runs](tmp/tasks/storage/s3-mirror-rollout-0101/README.md#watch)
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
  - [WAIT] Apply the CronJob from `63dbc0e9a`. The apply also moves it to failure runtime
    `2783c09b`, so it waits with the runtime rollout to objects that write data. Then start a
    new seed Job from the CronJob, and enable the daily schedule after it passes. Wait: our
    approval.

- [/] Update or hold each open finding of the first dependency audit: 43 image updates in our
  major lines, 9 newer major lines, 38 PyPI pins or bounds, and 26 npm direct dependencies. The
  three holds keep the PostgreSQL and PostGIS major lines until March 22. The CVAT server and
  UI images are behind v2.87.0. On December 28 we made the choices in the items below.
  [First run](tmp/tasks/k8s/version-audit-1222/README.md#first-run)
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
  - [WAIT] Vision PyPI findings: 38 open in the SAM3 shim, the YOLO26 shim, the serverless
    gateway, and the semantic launcher. The three shims share one FastAPI stack, and other
    sessions change `vision/cvat/` often. Wait: one batch for all five files, with a GPU check
    of `torch` 2.16.0 in the SAM3 shim.
    [Vision](tmp/tasks/k8s/version-audit-1222/README.md#vision-findings)
  - [WAIT] `boto3` 1.44.19 in `Dockerfile.s3-mirror`. Wait: the end of the mirror seed that
    runs on this image.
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
  - [WAIT] Workloads that write data: `splat-review-comments`, the CVAT Helm workers, frontend,
    Nuclio, and OPA, and the `ihv-sort-unsorted-nightly` installer. Wait: our approval of their
    restarts.
  - [WAIT] Databases and the CI runner: `cvat-postgresql`, `coder-postgres`,
    `nrp-thingsboard-influxdb-influxdb2`, `thingsboard-timescaledb-pacific`, and
    `ihv-image-runner-gitlab-runner`, and the `ihv-mcp` Deployment of `mcp`. Wait: our
    approval.
  - [x] Add the owner coverage check of the survey to the weekly node review, so that a new
        owner without a list, or a Pod on a host that its profile excludes, fails the review.
        We chose an alert over a review step. `IHVPodOnExcludedNode` already finds a Pod on an
        excluded host. The new `IHVOwnerWithoutNodeList` fires within an hour of a new owner
        without a list, and it reads only kube-state-metrics, so it needs no new read access.
        `k8s/config/node-coverage-exceptions.json` names the 25 known owners without a list. On
        December 29 the rule found none other on NRP Prometheus, and without the exceptions it
        found exactly those 25.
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
  - [/] Replace the host pins of the data workloads, as we decided on December 29.
    [Survey](tmp/tasks/dev/node-pins-1229/README.md#findings-and-actions)
    - [WAIT] Read the first runs on the new rules: `influxdb-standby-reconcile` at 18:37 UTC on
      December 29; `influxdb-backup` (03:17 UTC), `influxdb-backup-central`, and
      `influxdb-backup-south-east` on December 30; and `influxdb-restore-drill` and
      `influxdb-restore-drill-central` on January 3. Wait: their schedules.
    - [WAIT] Apply the zone rule to `cvat-postgres18-pacific`,
      `map-postgis-pacific-recovery-20261116`, `thingsboard-postgres-pacific`, and
      `thingsboard-timescaledb-pacific` at the next planned restart of each. An apply restarts
      the database and leaves it on fiona. Wait: the next planned restart of each database.

- [WAIT] Finish the code analysis pipeline in `dev/analysis/`.
  [Record](tmp/tasks/dev/code-analysis-1220/README.md) Wait: the overlay receipt check below.
  - [WAIT] Check the overlay receipt in the log of a scene run with a depth or sky overlay. The
    P July 24 profile has no overlay. Wait: the first approved scene run with a depth or sky
    overlay.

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
  - [WAIT] Review the 22 rules kept on December 22. Each node still had a fault or a taint that
    blocks a probe. `k8s-chase-ci-05` now also reports `GPUFailed`, and `k8s-chase-ci-01` still
    has 0 GPUs. [December 22 review](tmp/tasks/dev/node-review-1222/README.md) On December 29
    the 20 records of this group stayed until January 5. Each still had a blocking NRP taint, a
    fault, no NRP listing, or 0 allocatable GPUs.
    [December 29 review](tmp/tasks/dev/node-review-1229/README.md) Wait: their review date,
    January 5.
  - [WAIT] Review the records kept on December 25 on their dates: `hcc-chase-shor-c4709` on
    January 3, after the December 29 review, `nrp-01.laccd.edu` on December 30,
    `k8s-chase-ci-07` and `ucm-fiona01` on December 31, `hcc-nrp-sec-c1109`, `k8s-haosu-03`,
    and `suncave-14` on January 1, `ry-gpu-08` on January 2, and `nautilus-it-cpu13` on
    January 8. [Review](tmp/tasks/dev/node-review-1225/README.md#review-on-december-25) On
    December 28 `k8s-haosu-09` stayed until January 3, because it was not Ready for 185 minutes
    in seven days, the last at 17:21 UTC on December 27.
    [December 28](tmp/tasks/dev/node-review-1228/README.md) Wait: their review dates.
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
    - [WAIT] Keep each WAL-G archive by our December 22 policy: a weekly base backup, at least
      30 days of base backups and WAL, and a monthly check that restores the backups before it
      deletes older ones. The purge also covers the 0.31 GB that the evicted first TimescaleDB
      backup left. The CVAT backup runs weekly since December 22 at 04:59 UTC, on Sunday at
      09:17 UTC. [Retention](tmp/tasks/dev/walg-archiver-1222/README.md#retention) Wait: the
      first purge reads of February 2 to 7.
      - [WAIT] Read the first purge of each archive in its run on February 2 to 7. Wait: no
        backup is 30 days old before January 21, so the January runs delete nothing.
    - [WAIT] Choose whether to keep the old barman objects under `IHV/BACKUPS/cnpg-wal/` and
      `IHV/BACKUPS/cnpg-wal-trial/`, and the barman-cloud tools in the database images. Each S3
      prefix needs our approval before a delete. Wait: January 21, 2027, when each
      CloudNativePG WAL-G archive holds 30 days.

- [WAIT] Promote the scripts that tasks rebuilt to owner tools, with parameters and tests. Work
  in slices: add the tools of one skill, write that skill, then start the next slice. A project
  skill can point at a tool only after it exists. We chose this order on December 23. The
  Splat, map, and Label Studio tools are in [splat/TODO.md](splat/TODO.md),
  [map/TODO.md](map/TODO.md), and [vision/TODO.md](vision/TODO.md).
  [Survey](tmp/tasks/dev/tmp-audit-1222/README.md#code-to-promote) Wait: the area tools of
  `splat-release` and `gpu-trial`. The first runs of both rollouts of December 24 passed.
  - [WAIT] Write the project skills `splat-release` and `gpu-trial` after their area tools.
    Wait: `splat_stage_job.py` and the Splat release tools in [splat/TODO.md](splat/TODO.md),
    and `trial_job.py` in [map/TODO.md](map/TODO.md). A skill can point only at a tool that
    exists.

### Maintenance

- [x] Bound duplicate evidence in S3 recovery reports.

- [x] Index prior S3 versions for repeated delete markers.

- [x] Carry split S3 histories across pages without copying them.

- [x] Count sites in a sliding window for node decisions.

- [x] Apply pull recovery limits through one decision path.

- [x] Separate pull detection from Kubernetes recovery actions.

- [x] Index pull events by Pod before checking recovery.

- [x] Search only the nearest timestamp groups on each GPS track.

- [x] Index glasses capture times by sidecar path.

- [x] Keep reviewed GPS selections as ranges.

- [x] Stop field adjacency checks at the first qualifying edge.

- [x] Reject distant GPS samples before checking polygon edges.

- [x] Trim both ends of a survey with one coverage check.

- [x] Check home endpoints before scanning a flight track.

- [x] Stream patch replacements and count final views once.

- [x] Reuse patch view splits across tiles.

- [x] Reuse nearest camera distances during patch selection.

- [x] Order views by direction once for matching and holdout checks.

- [x] Group expected camera views and captures by source.

- [x] Stop comparing capture extents at the first intersection.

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
