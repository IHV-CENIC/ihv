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
4. [ ] Build, smoke-test, pin, and apply each image with changed code, one image for each
   push. Send the Splat session the live Dagster digest.
5. [ ] Reinstall the Mac bundles: the monitor, the ChirpStack watchdog, and the nightly
   upload bundle if `storage/scripts` moves.

The alert-audit-backup image waits for the December 14 backup check, so it builds last.

## Images to build

Each push builds one image (`REVIEW_IMAGE_FILTER`). A build needs a new commit on `main`, so
the pin commit of one image goes out with the filter of the next image.

| Order | CI name                  | Pins                                                                 | Live move                                   |
| ----: | ------------------------ | -------------------------------------------------------------------- | ------------------------------------------- |
|     1 | `dagster`                | `MAP_DAGSTER_IMAGE` in `ingestion/deploy/runtime-images.env`         | Render, `kubectl diff`, apply               |
|     2 | `sorter`                 | `SORTER_IMAGE` in `ingestion/deploy/runtime-images.env`              | The installer, before 09:00 UTC             |
|     3 | `collectors`             | The PurpleAir Deployment, the weather CronJob, and the fixture       | `kubectl diff`, apply                       |
|     4 | `sensor-reconciliation`  | `sensors/config/runtime-images.env`                                  | None: the Jobs run on demand                |
|     5 | `cvat-semantic-launcher` | `vision/k8s/cvat-semantic-launcher.yaml`                             | `kubectl diff`, apply                       |
|     6 | `s3-mirror`              | The mirror, readback, and S3-to-CephFS manifests in `storage/k8s/`   | Between runs                                |
|     7 | `failure-runtime`        | 40 references                                                        | After the December 14 first runs            |
|     8 | `alert-audit-backup`     | 11 references                                                        | After the December 14 check                 |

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
- The Mac reinstall in step 5 leaves the old flat copies under
  `~/Library/Scripts/ihv/storage/scripts/`. A stale copy can hide a missed path, so the
  reinstall moves them aside after we approve that.
- Step 3: the 12 notebook generator modules moved to `sensors/influxdb/notebook_generation/`.
  Only they and the tests import them, and no image stages them, so the move needs no build.
  The 10 runtime modules and `sensor_notebook_home.py` stay at the root. The Hub refreshes the
  export notebook on each launch, but it seeds `sensor-data-analysis.ipynb` only once. Saved
  copies import `sensor_csv_analysis` and `sensor_csv_analysis_cache` by path. The generated
  device notebooks import `sensor_notebook` and `sensor_notebook_sources`, and four runtime
  images stage those two. 2,619 sensor, dev, notebook, and image tests passed, and
  `make lint` passed.

### 1. Dagster

- Pipeline 97700 built `ihv-map-dagster@sha256:5de23696…` from `13770b1a`, which holds the
  Splat commit `22aacc6b`. [Image record](dagster/dagster.json)
- A smoke Job loaded `ingestion.dagster.dagster_defs` (12 jobs, 3 schedules, 4 sensors) and
  imported the moved lock modules. The old `storage.scripts.s3_operation_lock` path does not
  import. [Log](dagster/smoke.log) and [Job](dagster/smoke-job.yaml.txt)
- `kubectl diff` of the render showed the three image lines and the `ry-gpu-08` exclusion from
  `bcb8184c`. [Diff](dagster/kubectl-diff.txt)
- At 02:16 UTC on December 14 the instance ConfigMap, the webserver, and the daemon took the new
  image. No run Pod was active. Both services were ready at 02:17 UTC, the sensors ran without
  errors, and the daemon's instance file names `ry-gpu-08`. [Apply](dagster/apply.log),
  [rollout](dagster/rollout.txt), and [daemon log](dagster/daemon-log.txt)

### 2. Sorter

- Pipeline 97701 built `ihv-sort-unsorted@sha256:8e7d7062…` from `e072e4e2`.
  [Image record](sorter/sorter.json)
- A smoke Job printed the sorter `--help` and ran the AWS CLI, ExifTool 13.59, and rclone
  1.75.0. The sorter module and `psycopg2` import. [Log](sorter/smoke.log) and
  [Job](sorter/smoke-job.yaml.txt)
- A `kubectl` shim ran the installer with `kubectl diff` in place of `apply`. At the old pin the
  render matched the live CronJob. At the new pin only the image line changed. The installer
  sends `kubectl` output to `/dev/null`, so the shim writes its diff to stderr.
  [Diff](sorter/kubectl-diff.txt)
- At 02:25 UTC on December 14 the installer updated `ihv-sort-unsorted-nightly`. No sorter Job
  was active. The next run is at 01:00 Pacific, 09:00 UTC. [Before](sorter/cronjob-before.json)
  and [apply](sorter/apply.log)

### 3. Environmental collectors

- Pipeline 97703 built `ihv-environmental-collectors@sha256:3daeeb39…` from `98193ab0`.
  [Image record](collectors/collectors.json)
- A smoke Job used the weather CronJob's Pod settings, with no credential and no
  service-account token. `sensors.thingsboard.weather_gov.observation_sync` and both PurpleAir
  modules import, and the older flat and `dashboard.*` paths do not. The weather `--help` exits
  0 through the failure harness, and the PurpleAir service `--help` exits 0. The result is a new
  entry in `tests/fixtures/weather-gov-image-entrypoints.json`. [Log](collectors/smoke.log) and
  [Job](collectors/smoke-job.yaml.txt)
- Two pins changed: the PurpleAir Deployment (from `e9980625`) and the weather CronJob (from
  `0e4640e1`). `kubectl diff` showed only the two image lines. The 1,841 `tests/sensors` tests
  pass. [Diff](collectors/kubectl-diff.txt)
- The apply ran at 02:31 UTC on December 14. The new PurpleAir Pod started at once, and its first
  cycle succeeded in 4.0 seconds. [Before](collectors/deploy-before.json),
  [CronJob before](collectors/cronjob-before.json), [apply](collectors/apply.log), and
  [Pod log](collectors/purpleair-pod-log.txt)

### 4. Sensor-store reconciliation

- Pipeline 97706 built `ihv-sensor-store-reconciliation@sha256:0e955295…` from `50c783a7`.
  [Image record](reconciliation/sensor-reconciliation.json)
- A smoke Job ran as the image's user 10001. The reconciliation Job stopped at its password
  check, and the backfill printed its usage. Both entrypoints, the two notebook source modules,
  and the two transport modules from slices 3 and 7 import. [Log](reconciliation/smoke.log)
  and [Job](reconciliation/smoke-job.yaml.txt)
- The one pin is `SENSOR_STORE_RECONCILIATION_IMAGE` in `sensors/config/runtime-images.env`.
  The reconciliation and history-backfill Job templates read it. Both run only on demand, so no
  live object changes.
- Commit `83b9ee3e` renamed the smoke Job records to `smoke-job.yaml.txt`. The node-exclusion
  contract reads every tracked YAML file, and the collector smoke Job's `hostname NotIn` list
  has no `# node-exclusions:` marker.

### 5. CVAT semantic launcher

- Pipeline 97708 built `cvat-semantic-launcher@sha256:5c4073b0…` from `f35aaffa`.
  [Image record](launcher/cvat-semantic-launcher.json)
- The manifest pins the digest twice: the Deployment image and `SEMANTIC_LAUNCHER_IMAGE` for the
  worker Jobs. `kubectl diff` showed only those two lines, and the 253 `tests/vision` tests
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
- At 02:58 UTC on December 14 a JSON patch moved `ihv-data-mirror-east` to `55de47c5`. The patch
  first tests the old image, so a different live value changes nothing. No run was active, and
  the schedule stays active. The first run on the new image starts at 10:13 UTC.
  [Before](s3-mirror/cronjob-before.json), [patch](s3-mirror/patch.json), and
  [apply](s3-mirror/apply.log)

