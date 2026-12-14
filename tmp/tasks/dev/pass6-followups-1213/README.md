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
