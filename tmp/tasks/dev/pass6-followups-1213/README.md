# Sixth simplify pass follow-ups (December 13)

We approved the four decisions that the sixth pass left open. The pass plan is
[simplify-pass-1213](../simplify-pass-1213/README.md).

## Steps

1. [x] Delete `install_urllib3_service_account_ssl_context`, its marker, and its test. No
       caller remains in this repository or in the mcp repository.
2. [x] Split `storage/scripts` into subfolders by role. Update the Mac installer and runner,
       the image source lists, the manifests, the docs, and the tests.
3. [x] Split the sensor-notebook modules out of the `sensors/influxdb` root. Keep the imports
       that generated notebooks use working, or regenerate the notebooks in the repository.
4. [x] Build, smoke-test, pin, and apply each image with changed code, one image for each push.
       Send the Splat session the live Dagster digest. All eight images are live from 09:35 UTC
       on December 14.
5. [x] Reinstall the Mac bundles: the monitor, the ChirpStack watchdog, and the nightly upload.
       See [Mac bundles](#mac-bundles).

The alert-audit-backup image waits for the December 14 backup check, so it builds last.

## Images to build

Each push builds one image (`REVIEW_IMAGE_FILTER`). A build needs a new commit on `main`, so
the pin commit of one image goes out with the filter of the next image.

| Order | CI name                  | Pins                                                               | Live move                        |
| ----: | ------------------------ | ------------------------------------------------------------------ | -------------------------------- |
|     1 | `dagster`                | `MAP_DAGSTER_IMAGE` in `ingestion/deploy/runtime-images.env`       | Render, `kubectl diff`, apply    |
|     2 | `sorter`                 | `SORTER_IMAGE` in `ingestion/deploy/runtime-images.env`            | The installer, before 09:00 UTC  |
|     3 | `collectors`             | The PurpleAir Deployment, the weather CronJob, and the fixture     | `kubectl diff`, apply            |
|     4 | `sensor-reconciliation`  | `sensors/config/runtime-images.env`                                | None: the Jobs run on demand     |
|     5 | `cvat-semantic-launcher` | `vision/k8s/cvat-semantic-launcher.yaml`                           | `kubectl diff`, apply            |
|     6 | `s3-mirror`              | The mirror, readback, and S3-to-CephFS manifests in `storage/k8s/` | Between runs                     |
|     7 | `failure-runtime`        | 40 references                                                      | After the December 14 first runs |
|     8 | `alert-audit-backup`     | 11 references                                                      | After the December 14 check      |

Images that need no build: the operations image (step 2 changed only the source paths of three
byte-identical scripts), and the Influx runtime and Splat trainer images (step 1 deleted an
unused function). The sensor notebook image stages no moved module.

The failure runtime moved to `498566eb` at 08:15 UTC on December 13. Its daily copies and CVAT
backend backups first run on it from 03:43 to 06:27 UTC on December 14, and the
alert-audit-backup check runs from 04:31 to 09:11 UTC. The failure-runtime move waits until
both end.

## Progress

- Step 1: the focused `tests/k8s/runtime` run passed (33 tests).
- Step 2: six subfolders now hold 34 of the 42 files. The root keeps `common.sh`, which about
  80 files and several images source, and four single tools. The readback tools
  (`archive_readback.py`, `readback_chirpstack_east.py`, `stream_k8s_file_verified.py`) wait
  for the alert-audit-backup rebuild, because
  `storage/k8s/chirpstack-archive-backup-east-readback.job.yaml` runs
  `/workspace/storage/scripts/archive_readback.py` from a pinned image digest. The full main
  suite passed (8,601 tests, 9 skipped), 309 Dagster tests passed, and `make lint` passed.
- The Mac reinstall in step 5 left the old flat copies under `~/Library/Scripts/ihv/`. A stale
  copy can hide a missed path. The upload-bisync runner still loaded the flat
  `storage/scripts/local_operation_lock.py`, so we reinstalled it first. On December 14 we
  moved the flat copies aside. [Mac bundles](#mac-bundles)
- Step 3: the 12 notebook generator modules moved to `sensors/influxdb/notebook_generation/`.
  Only they and the tests import them, and no image stages them, so the move needs no build.
  The 10 runtime modules and `sensor_notebook_home.py` stay at the root. The Hub refreshes the
  export notebook on each launch, but it seeds `sensor-data-analysis.ipynb` only once. Saved
  copies import `sensor_csv_analysis` and `sensor_csv_analysis_cache` by path. The generated
  device notebooks import `sensor_notebook` and `sensor_notebook_sources`, and four runtime
  images stage those two. 2,619 sensor, dev, notebook, and image tests passed, and `make lint`
  passed.

## Mac bundles

The deploy scripts ran from a worktree at `b08d3587`, so the Mac got the pushed code.

- Both installed bundles were older than the move of alert delivery to `k8s/alerting/`, so each
  reinstall ships about two months of changes. [Monitor sync](mac/monitor-dryrun.txt) and
  [watchdog sync](mac/watchdog-dryrun.txt), both dry runs
- The Mac runs `/usr/bin/python3` 3.9.6, and no test keeps the Mac code compatible with 3.9. We
  staged both bundles in a preflight folder on the Mac. All 34 and 44 files compiled, and both
  entry modules imported. Two synced modules need Python 3.10 or later
  (`prometheus_alert_digest` and `prometheus_alert_query`), but neither entry module loads
  them. [Preflight](mac/preflight-py39.txt). After the reinstall, we moved both runners to the
  project venv `upload-venv`, which runs Homebrew Python 3.14.7, and redeployed both bundles.
- The new environment files match the installed files for each key and value. We compared value
  hashes, so no secret left the Mac or the cluster.
- The watchdog deployer read its default QoS cutoff from a `tmp/` record that we deleted on
  October 17, so a deploy without the setting stopped. `b08d3587` reads the watchdog's own
  `DEFAULT_QOS_CUTOFF`, the installed value.
- Before each deploy, we saved the bundle, environment file, runner, and plist in
  `/Users/ihv/.local/share/ihv/backups/reinstall-20261214/` on the Mac.
- The monitor deployed at 03:10:36 UTC on December 14. Its scheduled runs report healthy, and
  the agent exits 0. [Deploy](mac/monitor-deploy.txt)
- The watchdog deployed at 03:12:32 UTC. The new code runs the same 19 checks in the same
  order. Only `delivery-backlog` fails, as before, and both cluster heartbeats return HTTP 204.
  The watchdog log also showed the cause of that backlog. [Deploy](mac/watchdog-deploy.txt) and
  [backlog record](../../sensors/chirpstack-backlog-1214/README.md)
- We reinstalled the nightly-upload bundle at 16:05 UTC on December 14, after we approved it.
  The weekly checksum audit and the nightly upload had ended, and both agents were idle. The
  Mac checkout moved from `638e0f33` to `18760b18`, and
  `storage/macos/install.sh --only-nightly` exited 0. [Install log](mac/nightly-install.log)
- Before the install, we saved the payload, both plists, and the venv package list in
  `/Users/ihv/.local/share/ihv/backups/reinstall-20261214-nightly/` on the Mac.
- The install added 27 files in the new package layout. In the three runner scripts, only the
  module paths changed. The venv packages, `pyvenv.cfg`, and both plists stay the same. Most
  module changes are import paths. `upload_baseline_carry.py` split into the carry and plan
  modules. [Module map](mac/nightly-module-map.txt),
  [before](mac/nightly-payload-sha256-before.txt), and
  [after](mac/nightly-payload-sha256-after.txt)
- With the runner's `PYTHONPATH`, 26 modules imported from the payload on Python 3.14.7, and
  the three entry modules printed their usage. [Import check](mac/nightly-import-smoke.txt)
- A plan-only upload with the nightly settings ran from 16:08 to 16:17 UTC. It listed 507,794
  raw and 242,892 sorted files and selected 0 files to copy, the same as the 10:00 UTC run.
  [Plan-only log](mac/nightly-plan-only.log)
- A dry run of the pre-upload reconciler read the same copy report (SHA-256 `624c9453…`) as the
  10:00 UTC run. Both runs count 181,562 rows and plan the same 2 moves. Six rows moved from
  `missing` to `already_reconciled`. [Dry run](mac/nightly-reconcile-dry-run.txt)
- The 2 moves are the same 2 files on December 12, 13, and 14, so a later step moves them back
  each day. The old code does the same.
- The new watchdog runner on Python 3.14.7 found six orphaned Nextcloud chunks (6 GiB) in
  `IHV-UPLOAD/_unsorted`. They are from March and June, and no file changed after July 27. The
  old runner on `/usr/bin/python3` reported zero files at each audit, with the same code and
  settings. The audit calls `os.walk` without `onerror`, so a folder that launchd cannot read
  reads as empty. The check fails from 13:56 UTC. A deferred audit during bisync reports `ok`,
  so a new failure transition goes out about every 20 minutes.
  [Finding](mac/watchdog-nextcloud-1214.txt)
- The Mac Studio's own Nextcloud client uploaded the originals of the March chunks. A local
  delete reached the server for one video. For the other, the server kept chunk-named pieces,
  so the client removed its local copy. S3 never held either complete video. The audit scans
  the external drive, but the client syncs the NVMe, and bisync skips chunk files. So the audit
  misses new chunks, such as one from August 20. [Originals](mac/nextcloud-originals-1214.md)
- We reinstalled the upload-bisync runner at 17:32:26 UTC on December 14, after we approved it.
  `storage/macos/install.sh --only-upload-bisync` exited 0. The runner changed only the lock
  module path, and the plist and `volume_guards.sh` stay the same. The run from 17:32:37 UTC
  completed with exit 0. We saved the runner, guards, plist, and payload hashes in
  `/Users/ihv/.local/share/ihv/backups/reinstall-20261214-bisync/` on the Mac.
  [Install and run](mac/bisync-reinstall.log)
- At 17:45:21 UTC we moved the 44 old flat entries (88 files) to
  `/Users/ihv/.local/share/ihv/backups/reinstall-20261214-flat-copies/` on the Mac, with the
  same relative paths. Git tracks none of them at `18760b18`, and every moved file kept its
  SHA-256. With the runner's `PYTHONPATH`, 25 modules imported from the payload and none from
  elsewhere, and the four entry modules printed their usage. `storage` and `common` now load as
  namespace packages, as in the repository. The bisync run from 17:45:40 UTC completed with
  exit 0. [Move](mac/flat-copies-move.log) and [manifest](mac/flat-copies-manifest-sha256.txt)
- The nightly upload at 10:00 UTC on December 15 ran on the new bundle and passed in 10 minutes
  23 seconds. Each tree selected 0 files. The reconciler moved the same 2 files again, but the
  source of both moves was the quarantine folder of December 14. So no later step moves them
  back. The reconciler moves its own last quarantine copy again.
  [Moves](mac/reconcile-moves-1215.log)
- We deployed the reconciler fix of `912169c63` at 15:28 UTC on December 17, after we approved
  it. Both agents were idle. The Mac checkout moved from `429a1ac84` to `e53872760`, and
  `storage/macos/install.sh --only-nightly` exited 0. Before the install, we saved the payload,
  both plists, and the venv package list in
  `/Users/ihv/.local/share/ihv/backups/reinstall-20261217-nightly/` on the Mac.
  [Install log](mac/nightly-install-1217.log)
- The install changed 11 of the 31 payload files. Besides the fix, they carry the full import
  paths of `ea7c0b56d` and the removal of a `Z` replacement before `fromisoformat` in
  `common/values/time_helpers.py`. Each Mac Python runner uses Python 3.14, which reads `Z`.
  After the install, all 31 files match `e53872760`, the plists and venv packages stay the
  same, and 30 modules of the nightly, media landing, and Nextcloud push payloads import.
  [Payload](mac/nightly-payload-diff-1217.txt)
- A dry run of the reconciler at 15:29 UTC counts `kept_in_quarantine=2` where the December 14
  dry run counted `dry_run=2`. The two rows are the two files, and no move is planned. The
  10:00 UTC run that morning, on the old code, had moved both into the quarantine folder
  `20261217T100010Z`. [Dry run](mac/nightly-reconcile-dry-run-1217.txt)
- The first nightly run on the fix, at 10:00 UTC on December 18, wrote report
  `20261218T100008Z`. It is not a dry run. It has 179,405 `already_reconciled` rows, 2,155
  `missing` rows, and 2 `kept_in_quarantine` rows, and no `moved` row. The 2 kept rows are the
  two files, and each stays in its quarantine folder.
  [Report](mac/reconcile-report-1218.txt)
- The first three-tree audit at 07:59 UTC on December 15 found the chunk from August 20 and 10
  more. [Chunks](../../storage/no-media-loss-1214/chunks/README.md#eleven-more-chunk-files)

### 1. Dagster

- Pipeline 97700 built `ihv-map-dagster@sha256:5de23696…` from `13770b1a`, which holds the
  Splat commit `22aacc6b`. [Image record](dagster/dagster.json)
- A smoke Job loaded `ingestion.dagster.dagster_defs` (12 jobs, 3 schedules, 4 sensors) and
  imported the moved lock modules. The old `storage.scripts.s3_operation_lock` path does not
  import. [Log](dagster/smoke.log) and [Job](dagster/smoke-job.yaml.txt)
- `kubectl diff` of the render showed the three image lines and the `ry-gpu-08` exclusion from
  `bcb8184c`. [Diff](dagster/kubectl-diff.txt)
- At 02:16 UTC on December 14 the instance ConfigMap, the webserver, and the daemon took the
  new image. No run Pod was active. Both services were ready at 02:17 UTC, the sensors ran
  without errors, and the daemon's instance file names `ry-gpu-08`. [Apply](dagster/apply.log),
  [rollout](dagster/rollout.txt), and [daemon log](dagster/daemon-log.txt)

### 2. Sorter

- Pipeline 97701 built `ihv-sort-unsorted@sha256:8e7d7062…` from `e072e4e2`.
  [Image record](sorter/sorter.json)
- A smoke Job printed the sorter `--help` and ran the AWS CLI, ExifTool 13.59, and rclone
  1.75.0. The sorter module and `psycopg2` import. [Log](sorter/smoke.log) and
  [Job](sorter/smoke-job.yaml.txt)
- A `kubectl` shim ran the installer with `kubectl diff` in place of `apply`. At the old pin
  the render matched the live CronJob. At the new pin only the image line changed. The
  installer sends `kubectl` output to `/dev/null`, so the shim writes its diff to stderr.
  [Diff](sorter/kubectl-diff.txt)
- At 02:25 UTC on December 14 the installer updated `ihv-sort-unsorted-nightly`. No sorter Job
  was active. The next run is at 01:00 Pacific, 09:00 UTC. [Before](sorter/cronjob-before.json)
  and [apply](sorter/apply.log)
- The first nightly run on `8e7d7062` passed from 09:00:18 to 09:06:28 UTC on December 14. It
  uploaded the sorted report and the progress files. [Log](sorter/first-run-1214-log.txt)

### 3. Environmental collectors

- Pipeline 97703 built `ihv-environmental-collectors@sha256:3daeeb39…` from `98193ab0`.
  [Image record](collectors/collectors.json)
- A smoke Job used the weather CronJob's Pod settings, with no credential and no
  service-account token. `sensors.thingsboard.weather_gov.observation_sync` and both PurpleAir
  modules import, and the older flat and `dashboard.*` paths do not. The weather `--help` exits
  0 through the failure harness, and the PurpleAir service `--help` exits 0. The result is a
  new entry in `tests/fixtures/weather-gov-image-entrypoints.json`. [Log](collectors/smoke.log)
  and [Job](collectors/smoke-job.yaml.txt)
- Two pins changed: the PurpleAir Deployment (from `e9980625`) and the weather CronJob (from
  `0e4640e1`). `kubectl diff` showed only the two image lines. The 1,841 `tests/sensors` tests
  pass. [Diff](collectors/kubectl-diff.txt)
- The apply ran at 02:31 UTC on December 14. The new PurpleAir Pod started at once, and its
  first cycle succeeded in 4.0 seconds. [Before](collectors/deploy-before.json),
  [CronJob before](collectors/cronjob-before.json), [apply](collectors/apply.log), and
  [Pod log](collectors/purpleair-pod-log.txt)

### 4. Sensor-store reconciliation

- Pipeline 97706 built `ihv-sensor-store-reconciliation@sha256:0e955295…` from `50c783a7`.
  [Image record](reconciliation/sensor-reconciliation.json)
- A smoke Job ran as the image's user 10001. The reconciliation Job stopped at its password
  check, and the backfill printed its usage. Both entrypoints, the two notebook source modules,
  and the two transport modules from slices 3 and 7 import. [Log](reconciliation/smoke.log) and
  [Job](reconciliation/smoke-job.yaml.txt)
- The one pin is `SENSOR_STORE_RECONCILIATION_IMAGE` in `sensors/config/runtime-images.env`.
  The reconciliation and history-backfill Job templates read it. Both run only on demand, so no
  live object changes.
- Commit `83b9ee3e` renamed the smoke Job records to `smoke-job.yaml.txt`. The node-exclusion
  contract reads every tracked YAML file, and the collector smoke Job's `hostname NotIn` list
  has no `# node-exclusions:` marker.

### 5. CVAT semantic launcher

- Pipeline 97708 built `cvat-semantic-launcher@sha256:5c4073b0…` from `f35aaffa`.
  [Image record](launcher/cvat-semantic-launcher.json)
- The manifest pins the digest twice: the Deployment image and `SEMANTIC_LAUNCHER_IMAGE` for
  the worker Jobs. `kubectl diff` showed only those two lines, and the 253 `tests/vision` tests
  pass. No semantic worker Job was active. [Diff](launcher/kubectl-diff.txt)
- The apply ran at 02:48 UTC on December 14 and replaced the Pod. The new Pod is ready with 0
  restarts, and `/healthz` answers 200. [Before](launcher/deploy-before.json),
  [apply](launcher/apply.log), and [log](launcher/pod-log.txt)

### 6. s3-mirror

- Pipeline 97710 built `ihv-s3-mirror@sha256:55de47c5…` from `51dac750`.
  [Image record](s3-mirror/s3-mirror.json)
- A smoke Job copied 40 files and read the receipt in 4 shards. It then changed one file, added
  one, and copied again. The second receipt held 41 files, all 4 shards read it with no writes,
  and both changed files compare equal at the destination. [Log](s3-mirror/smoke.log) and
  [Job](s3-mirror/smoke-job.yaml.txt)
- Only the East mirror writer runs the code that slices 9 and 10 changed. The regional artifact
  copies and the S3-to-CephFS sync run unchanged scripts and keep their digests. The Pacific
  writer stays suspended on its own digest until its repair.
- The East writer and its reader Job manifest pin the new digest. `kubectl diff` of the writer
  showed only the image line. The 939 `tests/storage` tests pass.
  [Diff](s3-mirror/kubectl-diff.txt)
- At 02:58 UTC on December 14 a JSON patch moved `ihv-data-mirror-east` to `55de47c5`. The
  patch first tests the old image, so a different live value changes nothing. No run was
  active, and the schedule stays active. The first run on the new image starts at 10:13 UTC.
  [Before](s3-mirror/cronjob-before.json), [patch](s3-mirror/patch.json), and
  [apply](s3-mirror/apply.log)
- The first East mirror run on `55de47c5` passed from 10:13 to 11:04:37 UTC on December 14. Its
  receipt lists 1,030,450 files and 8,945,685,345,241 bytes, with no errors.
  [Summary](s3-mirror/first-run-summary.txt) and [log](s3-mirror/first-run.log)

### 7. Failure runtime

- Pipeline 97712 built `ihv-failure-runtime@sha256:5774be45…` from `94005c36`.
  [Image record](failure-runtime/failure-runtime.json)
- Since `498566eb`, 28 files of the runtime closure changed. Alert delivery moved to
  `k8s/alerting/`, the bundle upload got one owner for its completion marker, and
  `sensors/thingsboard/mirror_refresh.py` joined the image. No live consumer names an alert
  module, and each of the 12 modules that live consumers run exists in the new source. So an
  image-only patch stays safe. [Consumers](failure-runtime/live-consumers.txt) and
  [entry points](failure-runtime/live-entrypoints.txt)
- The probes of the [`498566eb` qualification](../failure-runtime-qualify-1212/README.md)
  passed on December 14 with every alert channel off. The rclone and Python wrapper commands
  lacked both keys and got `TERM`, and each bundle held the same files with the same sizes as
  on December 12. The digest probe rendered 29 rows, and its normal run returned 0. No message
  went out. [rclone log](failure-runtime/rclone-probe-log.txt),
  [rclone readback](failure-runtime/rclone-probe-readback.txt),
  [Python log](failure-runtime/python-probe-log.txt),
  [Python readback](failure-runtime/python-probe-readback.txt),
  [digest Job](failure-runtime/digest-probe-job.yaml.txt), and
  [digest log](failure-runtime/digest-probe.log)
- All 41 references in this repository and the two MCP restart senders pin `5774be45`. The 34
  live consumers move with guarded patches after the December 14 first runs and the
  alert-audit-backup check end at 09:11 UTC.
- From 09:18:06 to 09:19:22 UTC on December 14, guarded JSON patches moved all 34 live
  consumers from `498566eb` to `5774be45`. The groups are the same as in the
  [`498566eb` move](../failure-runtime-move-498566eb-1213/README.md#groups). Group 3 also holds
  the S3-to-CephFS and CephFS free-space CronJobs. Each patch tests the old image at each
  runtime path before it replaces it. The server dry run of all 34 passed first.
  [Script](failure-runtime/move/patch_runtime.py), [groups](failure-runtime/move/groups.txt),
  [dry run](failure-runtime/move/dryrun.txt), and [apply](failure-runtime/move/apply.log)
- At 09:20 UTC all 34 consumers used `5774be45`, and each suspend state matched the saved
  object. [Read-back](failure-runtime/move/readback.txt)
- The new PurpleAir Pod started at 09:18:16. Its init container ran `5774be45` and exited 0,
  and its first cycle succeeded in 2.4 seconds.
  [Pod log](failure-runtime/move/purpleair-pod-log.txt)
- The first runs of groups 1 and 2 on `5774be45` passed from 09:20 to 11:00 UTC, except the
  ChirpStack archive dead-man at 09:20. It failed on the Mac delivery backlog, as before the
  move. Its runs passed again after the drain at 11:34 UTC, and from 13:56 UTC they repeat the
  Mac watchdog's Nextcloud failure in [Mac bundles](#mac-bundles). The watcher lists the
  PurpleAir Deployment as pending only because its Pod label differs.
  [Group 1](failure-runtime/move/first-runs/group1.txt) and
  [group 2](failure-runtime/move/first-runs/group2.txt)
- The saved live objects for a rollback stay on the workstation in
  `failure-runtime/move/group*/`, outside Git. Group 6 in `groups.txt` names only the
  mirror-refresh CronJob for the first-run watch, so `patch_runtime.py` must not run it.
- The move ships `sensors/thingsboard/mirror_refresh.py`, so at 09:21:04 UTC we applied the
  CronJob `thingsboard-mirror-refresh` with its service account, Role, and RoleBinding. A
  `kubectl diff` after the apply is empty. The service account can patch the two mirror
  Clusters and not the primary. Its first run is at 04:40 UTC on December 15.
  [Apply](failure-runtime/move/mirror-refresh-apply.log)
- The first runs of groups 3 and 5 passed by 09:01 UTC on December 15, except the Qdrant East
  snapshot at 03:43 UTC. Qdrant was down during the West CephFS stall. The Qdrant restart from
  02:00 UTC scaled it to 0 at each of its 7 tries, because `ihv-mcp` could not mount West
  CephFS. The 3 snapshot Pods found the connection refused or closed.
  [Group 3](failure-runtime/move/first-runs/group3.log),
  [group 5](failure-runtime/move/first-runs/group5.log), and
  [snapshot logs](alert-audit-backup/qdrant-snapshot-east-1215.log)

### 8. Alert-audit-backup

- Commit `522e1fed` moved the three ChirpStack readback tools to
  `storage/scripts/chirpstack_readback/`, and its push built
  `ihv-alert-audit-backup@sha256:60da3439…` in pipeline 97745.
  [Image record](alert-audit-backup/alert-audit-backup.json)
- A smoke Job ran as the image's user 70 with no credentials. `archive_readback.py` printed its
  usage from the new path, and the old path does not exist. Its SHA-256 matches the repository
  file, which the readback runner passes as the expected code hash. The CVAT backend and ODM
  modules printed their usage. The coordinated backup and the WAL receipt check have no
  `--help`, so they imported and stopped at their required settings. The alert-audit entry
  point loads, and age 1.3.2, `pg_dump` 18.6, boto3, and psycopg2 work.
  [Log](alert-audit-backup/smoke.log) and [Job](alert-audit-backup/smoke-job.yaml.txt)
- The 11 backup CronJobs and the East readback Job template pin `60da3439`. The regional S3
  report readback template keeps `d60ea71c`, because its module did not change.
- From 09:35:25 to 09:35:43 UTC on December 14, guarded JSON patches moved the 11 CronJobs from
  `a3bd0770` to `60da3439`. No backup Job was active, and the server dry run passed first. Each
  suspend state stayed the same: only `direct-odm-state-backup-pacific` is suspended.
  [Script](alert-audit-backup/patch_image.py), [dry run](alert-audit-backup/dryrun.txt),
  [apply](alert-audit-backup/apply.log), and [read-back](alert-audit-backup/readback.txt)
- After the patches, `kubectl diff` of the five pinned manifests is empty. The CVAT backend
  manifest and the coordinated backup, rendered with `--enable`, are among them.
  [Drift](alert-audit-backup/drift-after.txt)
- The first runs on `60da3439` are the hourly alert-audit backups and the WAL receipt check,
  then the daily ODM and CVAT backups from 04:31 to 09:11 UTC on December 15.
- The first runs on `60da3439` passed from 09:51 UTC on December 14 to 09:11 UTC on December
  15, except the ODM East backup at 04:31 UTC. It reached its 600-second deadline with no Pod
  during the West CephFS stall. Its source claim `map-dagster-data-west-v1` is on West CephFS.
  The ODM Pacific backup stays suspended. [First runs](alert-audit-backup/first-runs.log)
