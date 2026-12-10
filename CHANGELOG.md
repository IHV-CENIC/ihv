# Changelog

## 2026-12-10

- Pinned the East mirror writer and reader on `ihv-s3-mirror@sha256:12e1e709…`, which reads
  East file identities with 32 workers. A smoke Job confirmed the setting in the image. A
  guarded patch set it on the suspended CronJob at 12:26 UTC, and the resume patch tests it.
  [Image](tmp/tasks/dev/backup-retries-1210/README.md#image-with-32-identity-workers)

- Declared the whole Dagster build context in `dagster-sources.list`. The list now also names
  `ingestion/`, the GIS packages, the fixtures, and `requirements-dagster.txt`, so the builder
  stages its Dockerfile plus one list. The exported context holds the same entries as before.
- Normalized the runtime image source lists and widened the closure test to every catalog list.
  The lists are sorted and never name their own Dockerfile, and three lists that held only a
  Dockerfile are gone. The influx restore image has its own list, so neither influx context
  carries files its Dockerfile never copies. No image filesystem changes.
- Moved the sensor, field-capture, and failure-runtime staging of the runtime image builder
  onto catalog source lists. A component without a list now stages only its Dockerfile. Before
  this change, the alert-audit Postgres context received 39 field-capture files that its
  Dockerfile never copies. A new test pins its Dockerfile-only context.
- Staged the six CVAT image contexts from source lists. Each CVAT row of
  `native-image-catalog.tsv` now names its list in the `sources` column, which the CVAT builder
  used to ignore. One list call replaces the per-component `case` and `if` blocks. A new test
  exports each offline CVAT context and checks that every `COPY` source is staged. The context
  digests did not change.
- Staged the sorter and image-archive publisher contexts from source lists. A list entry that
  ends in `/` now stages a whole folder. Each Dockerfile has a `<name>-sources.list` beside it,
  and a test checks that a `COPY` line reaches each entry. The contexts no longer carry the
  unused `requirements.txt`, and the publisher no longer carries five unused `common/` modules.
  Image contents do not change.
- Stopped the WAL receipt check before its Job deadline. On December 9 two runs reached the
  300-second deadline, and Kubernetes deleted their Pods with the logs. The check now stops
  after 240 seconds with a result line and exits 1. Each S3 request has 2 attempts of at most
  35 seconds. The Job deadline is 600 seconds, live from 09:25 UTC. The image that holds the
  code is built after the CVAT backend rollout ends.
  [Time limit](tmp/tasks/dev/wal-receipt-time-limit-1210/README.md)

- Gave the Dagster image one list of shared files. `ingestion/dagster/k8s/dagster-sources.list`
  names them, and the new `k8s_image_stage_source_list` helper stages them.
  `Dockerfile.dagster` copies the staged trees whole in place of 30 per-file `COPY` lines. A
  test fails when a listed file has no `COPY` that reaches the image. The staged file set did
  not change.
- Corrected three stale claims in the guides. The dashboard guide now gives
  `sensors.inventory.<module>` for coordinate tools. The InfluxDB runtime guide says why
  `image-sources.list` leaves out `historical_forward.py` and drops a retired ConfigMap step.
  The Map guide limits the `storage.s3.s3_client` ownership claim to Map services, Field
  Capture, and ingestion.
- Folded `k8s/jobs/kubectl_job_commands.py` into `common.io.kubectl`. The ODM Batch adapter,
  the Job retry command, and the data-protection Job check now use the shared runner. They read
  the exit status from `KubectlError`. Every kubectl command line stays the same. The Dagster
  image copies `common/io/kubectl.py` in place of the removed module.
- Replaced retired ConfigMap text in two guides. `notebooks/k8s/README.failure-logging.md` now
  shows the `ihv-failure-runtime` init container, the `/scripts` mount, and
  `PYTHONPATH=/scripts` for every wrapper option. Its troubleshooting steps check that runtime
  instead of a ConfigMap. `common/README.md` now names the `ihv-environmental-collectors` image
  for PurpleAir and Weather.gov.
- Gave the ODM output layout one owner. `ingestion/media/media_storage_paths.py` now defines
  the ODM project folder, the checkpoint folder, the stats and orthophoto paths, and the
  published COG key with its inverse. Six ODM and sorting modules read these keys from it.
  Every key and URI stays the same. `map/ODM_QUALITY.md` names the checkpoint folder and the
  owner.
- Remove the unused sorter KMZ source helper, `ingestion/sorter/kmz_source.py`, with its tests
  and README lines. The sorter reads live PostGIS boundaries. No script, manifest, or module
  ran the helper after the July launch rewrite.
- Give Python reads of Kubernetes Secret values one owner in `common/io/kubectl.py`.
  `secret_values` reads one Secret and decodes the named keys, and `decode_secret_values`
  decodes a Secret that the caller already read. The external alert environment, the InfluxDB
  public API provisioner, the CVAT seed-task creator, and the GitLab registry checks use them.
  A missing key now raises one `ValueError` that names the Secret.
- Give Bash reads of Kubernetes Secret values one owner in `k8s/runtime/k8s_secret_values.sh`.
  kubectl decodes each value with its go-template `base64decode` function, so no host needs a
  local `base64` tool. The failure-log credential loader, the Splat storage environment, the
  build-context upload, and the two CVAT scripts use it. Each script keeps its own switches and
  failure policy. A test stops other shell scripts from decoding Secret values.
- Read East file identities with 32 workers, not 8. The West writer waits one round trip across
  the country for each uncached East identity, so its proof load took 26.8 of the 48 minutes
  before the first batch. A read-only probe read 120 identities each second with 8 workers and
  390 to 510 with 32. One setting, `EAST_METADATA_WORKERS`, now serves the proof load, the
  proof record after each batch, and the East reader.
  [Identity reads](tmp/tasks/dev/backup-retries-1210/README.md#east-identity-reads)
- Give Milesight downlink exchanges one owner in `sensors/chirpstack/downlink_exchange.py`. It
  refuses a device with queued downlinks and opens the event stream before the enqueue. It
  feeds the stream to a capture until the capture is done. Before, the EM500 status probe, the
  history probe, and the reliability rollout each had a copy. A failed enqueue now cancels the
  open stream. A test stops any other sensor module from enqueueing a downlink.
- Give guarded ChirpStack profile changes one owner in
  `sensors/chirpstack/guarded_profile_sync.py`. It owns the manager Protocol, the assignment
  and queue guard, the snapshot writer, the rollback loop, and the command runner, which the
  Milesight and Dragino synchronizers each copied before. Each synchronizer keeps its target,
  read-back check, snapshot shape, and report. Dragino now also restores a profile whose update
  call failed, as Milesight did. A failed restore no longer stops the other restores, and the
  error names each profile left unrestored. The Milesight refusal for a queued downlink now
  uses the shared message.
- Give ThingsBoard telemetry reads one owner in `sensors/thingsboard/ts_kv.py`. ThingsBoard
  stores each value in one typed column of `ts_kv`, and the decode depends on the column order.
  The module owns `value_columns(alias)` for the SELECT list, the matching
  `source_value_from_columns` decode, `integer_value`, and the telemetry key-ID lookups
  `key_ids`, `key_id`, `frame_counter_key_id`, `payload_key_ids`, and `packet_key_ids`. The
  ChirpStack reconcilers, the InfluxDB backfills, the empty-uplink and packet-gap audits, and
  four fleet diagnostics now use it. The decoder left
  `sensors/influxdb/fleet_backfill_packets.py`, and the standalone key lookups in seven modules
  are gone. Two tests stop any other sensor module from writing the column list or selecting
  from `key_dictionary`. A missing repair key now reads "ThingsBoard has no KEY telemetry key",
  which matches the frame-counter message. The ChirpStack reconciliation, collector, and
  failure-runtime images hold this code.
- Move the live Central and East CVAT backend backups to build `2e09ce4c` at 07:20 UTC, after
  the West backend run passed at 06:07 UTC and the coordinated run at 06:59 UTC on this build.
  The server diff changed only the two images. All daily CVAT and alert-audit backups now use
  `2e09ce4c`.
  [Rollout](tmp/tasks/dev/cvat-coordinated-1209/README.md#rollout-of-build-2e09ce4c)
- Switch the East writer to image `9841c3d2`, as the user chose. At 07:15 UTC guarded JSON
  patches suspended the manual run `ihv-data-mirror-east-manual-1209` after batch 6 saved its
  proofs, moved the CronJob `ihv-data-mirror-east` to the new image, and held its schedule. The
  new manual run `ihv-data-mirror-east-manual-1210` started at 07:16 UTC from the saved proofs.
  The old run matched 6 batches of 532,588 files with 0 differences, so 947,331 of 1,021,082
  files have proofs. Its peak RSS was 1.31 GiB.
  [Switch](tmp/tasks/dev/backup-retries-1210/README.md#east-switch) and
  [run end](tmp/tasks/dev/east-mirror-oom-1209/README.md#manual-run-end)
- Give the Mac Studio LaunchAgent deploy one owner. The sourced library
  `k8s/failure_logging/remote_mac_launchagent.sh` sets the SSH and rsync options and copies a
  bundle with the failure-alert package. It then runs
  `k8s/failure_logging/install_launchagent.sh` from that bundle on the Mac. That script writes
  the environment file with mode 0600, installs the runner and plist, and reloads the
  LaunchAgent. The module `k8s/failure_logging/remote_alert_env.py` reads the SMTP and token
  Secrets with the shared kubectl runner and builds the alert-delivery environment. The
  external cluster monitor, archive watchdog, and local archive deployers now use them. Their
  Python heredocs, copied SSH setup, and one-line install commands are gone. The tests now run
  each deployer against recording stand-ins for ssh, rsync, scp, and kubectl, and a loopback
  test runs the installer in a temporary home. Five changes are deliberate. The environment
  goes to the Mac on SSH standard input, not through a local temporary file and scp. The
  installer creates `~/Library/LaunchAgents` when it is absent. Empty environment text, an
  unknown installer option, or a setting name that is not a shell name stops the deploy before
  any change. The local archive deployer checks `IHV_ARCHIVE_REPLAY_ENABLED` before it copies
  anything. Each bundle now holds the installer script.
- Give each kind of ingestion S3 traffic one named client profile in
  `ingestion/storage/s3_clients.py`. `DEFAULT_PROFILE` holds the former review-action values (5
  and 300 second timeouts, 5 adaptive attempts, 64 connections, path addressing). Review
  actions and the ten modules that borrowed the review-action client now name it directly.
  `MEDIA_READ_PROFILE` serves the image and INSV reads, and `GPS_CACHE_PROFILE` serves the
  embedded-GPS cache with its `MAP_EMBEDDED_GPS_CACHE_S3_*` settings. The report lock and
  survey sources derive tighter profiles. `ingestion/review/review_action_s3_config.py` is
  gone. Three changes are deliberate. The `MAP_REVIEW_ACTION_S3_*` settings no longer apply,
  because no manifest, document, or live workload sets them. The GPS cache and image-read
  clients are now kept per thread, not per process. The INSV range reader now uses path
  addressing like every other client of the bucket. The Dagster, sort-unsorted, and ChirpStack
  reconciliation images hold this code.
- Give the operator commands one kubectl runner, `common/io/kubectl.py`. It builds the command
  line with the context, request timeout, and namespace. It sends a JSON body or a manifest on
  standard input and decodes JSON replies. A failed command raises `KubectlError`, a
  `CalledProcessError` whose message ends with the last error line of kubectl. The sensor
  migration commands, the native build lifecycle, the shared-media rounds, and the native node
  probe now use it in place of their own subprocess calls. The PurpleAir, Weather.gov, Kafka,
  and transport-audit commands also use it, and `sensors/transport/kubectl_transport.py` is
  gone. Each caller keeps its timeouts and checks. The standalone `cron_alerts` scripts and
  `collector-proof.py` stay as they are because they run without the repository root on the
  import path. The sensors README table now gives the `config/`, `inventory/`, and `transport/`
  paths of its shared files.
- Reuse the hashes of unchanged files in the Dagster East copy. A file keeps its hash from the
  last verified receipt while the size and time of its destination copy stay the same. A daily
  run reads only the journal, the files with a new size or time, and their destination copies.
  Every seventh run reads every file on both sides and names itself in `latest-full`. The new
  `verified-identities` file holds the size and time of each accepted destination file, and the
  receipt stays the only source of hashes. A retry uses the identities of the last verified
  run. A daily run no longer finds damage that keeps the size and time of a file. The seventh
  run finds it and copies the file again. The scratch volume grows from 64 to 512 MiB for six
  path lists of about 26 MB.
  [Hash reuse](tmp/tasks/dev/dagster-east-reads-1210/README.md#hash-reuse)
- Read each file once on each side in the Dagster East copy, not three times. The two bulk
  copies now compare size and modification time, not checksums. The December 9 run read 52 GiB
  three times from West and three times from East in 7 hours 42 minutes. On December 10 the
  first copy read 12.2 GB in 13 minutes and wrote nothing. The receipt still reads every source
  file, and the final check still reads every destination file. If a destination file has other
  bytes but the source size and time, or gives a read error, the run copies it again, keeps the
  replaced file under `versions/<run>-repair`, and checks it again. The survey journal gets no
  such copy, because only its staged version may go to the destination. The final check no
  longer logs one row for each matching file. These rows filled the kubelet log, which kept
  only the last 17 minutes of the December 9 run.
  [Reads](tmp/tasks/dev/dagster-east-reads-1210/README.md)
- Retry the other daily backups that are safe to run again. The Dagster East and regional S3
  copies retry a failed Pod 6 times, because they skip what already matches and delete nothing.
  Qdrant retries twice, because a failure after its prune can push out one older snapshot. The
  CVAT backend backups retry once, because a failure after the prune adds one archive pair. The
  coordinated CVAT backup deletes nothing. It retries twice, and its deadline goes from 1 to 3
  hours to hold three full attempts. Each CronJob ignores a Pod that node remediation evicts.
  Guarded patches changed the live CronJobs at 03:05 UTC. The data-protection check now reports
  a Job that passed on a retry, so that the log of the failed Pod can be saved before NRP
  removes it.
  [Other backup retries](tmp/tasks/dev/backup-retries-1210/README.md#other-backup-retries)
- Size each East mirror proof batch by its estimated read time, not by its bytes. A batch ends
  before a file that would pass 30 minutes, or at 100,000 files. The estimate is 10
  milliseconds for each file plus 1 second for each 12 MB. A probe of the proof store gave the
  bytes of the manual run's batches: 81 to 91 GB took more than 2 hours, and 309 GB took 2
  hours 50 minutes. Under the 512 GiB limit a failure lost up to 3 hours of reads. Now it loses
  about 30 minutes or less, or the reads of one file larger than about 21 GB. The flag
  `--proof-batch-bytes` is now `--proof-batch-seconds`. Each batch start line in the log now
  gives its bytes.
  [Batch size](tmp/tasks/dev/backup-retries-1210/README.md#batch-size-by-read-time)
- Walk the East destination with 16 workers at each writer start, and read each entry type from
  its directory listing. The writer used the sequential source scan for East, which read 42,281
  directories one at a time from West and called `lstat` for 1.02 million files, only to learn
  which directories exist. It took 45 minutes before each attempt. A read-only probe read the
  whole East claim this way in 206 seconds. The `--parallel-destination-inventory` flag is
  gone, because the bounded walk is now the only destination walk.
  [Walk probe](tmp/tasks/dev/backup-retries-1210/README.md#east-startup-walk)
- Retry a failed East mirror writer or reader Pod up to 6 times within the 20-hour deadline. A
  replacement writer loads the saved proofs and continues with the next unproven batch, so a
  failure no longer waits up to 24 hours for the next run. The backoff of 10 seconds that
  doubles to 6 minutes also waits out a CephFS session of a lost Pod that still holds the lock.
  Guarded patches changed only `backoffLimit` on the live CronJob and on the running manual Job
  at 01:47 UTC. [Retries](tmp/tasks/dev/backup-retries-1210/README.md)

## 2026-12-09

- Each ChirpStack repair build now gets a new image tag. Before,
  `sensors/chirpstack/server-patches/build.sh` gave every build the tag
  `ihv/chirpstack:4.19.2-ihv.3`. So a rebuild moved the tag that the Studio Compose file uses.
  The new tag adds the UTC start time, the first eight characters of a hash of the repair
  files, and six random hex characters. The script stops before the clone if the tag, the
  archive or the receipt already exists. It saves the image as an archive. The receipt holds
  the tag, image ID, platform, archive SHA-256, upstream commit and input hash. The README now
  records the running image ID,
  `sha256:e98ba6491674bda47e18b401e7695f048f64d82c8562099cef44525e46fb5464`.
- `make lint` passes again after the December 9 Homebrew upgrade of shellcheck and hadolint.
  Rule SC2337 found seven `cmd | grep -q` checks under `pipefail`. There, grep can exit at the
  first match, and the first command can then fail with SIGPIPE. So a passing check can fail.
  The ThingsBoard native-stack validator, the Mac S3 and CephFS mount scripts, and the COLMAP
  runner now read the whole output before the match. The regional S3 readback runs in BusyBox
  ash, so it uses a POSIX `case` and a length check. The ChirpStack server patch Dockerfile
  uses `cp -R`, as rule SC2336 asks. The Mac mount scripts change only after a reinstall, and
  the image scripts only after a rebuild.
- `make lint` passes again. Rule MD036 rejected the bold `DON'T WORK ON TASKS PAST THIS POINT`
  line in `map/TODO.md` because the line looked like a heading. An MD036 `disable` comment
  above the line and an `enable` comment below it now stop that check for this line only. The
  words of the line did not change. Prettier puts a blank line after an HTML comment, so a
  `disable-next-line` comment cannot reach the line.
- The `k8s` mode of `splat/scripts/upload_buildctx_from_archive.sh` no longer puts the
  build-context archive into a ConfigMap. The uploader creates the upload Job with the SHA-256
  checksum of the archive. Then it sends the archive to the container on stdin through
  `kubectl attach`. The container uploads the archive to S3 only when the checksum matches. If
  the attach fails, the uploader deletes its Job. The scene submitter loses its
  `SUBMIT_BUILDCTX_UPLOAD_JOB` option, and `k8s/images/upload_buildctx_latest.yaml` is gone.
  The four `buildctx-*` ConfigMaps in `ihv-cenic` are archived with the December 9 ConfigMaps
  and removed. All 61 code ConfigMaps from December 9 are now archived.
- Moved the YOLO, SAM3, and Nerfstudio notebook image builds onto the shared runtime builder as
  `yolo-notebook`, `sam3-notebook`, and `nerfstudio-notebook`. Each image has a source list in
  `notebooks/images/`, and the YOLO Dockerfile copies its notebooks by repository path. The
  three build Jobs, `sync_image_build_context.sh`, and the `nerfstudio-build` node profile are
  gone. The shared build template now reads `--use-new-run` from
  `IMAGE_BUILD_KANIKO_USE_NEW_RUN`. The default is `true`, and the Nerfstudio build sets
  `false`, so Kaniko still records the removed package metadata. The live SAM3 and Nerfstudio
  build-context ConfigMaps are archived and removed. The review pipeline does not build these
  images.
- Moved the standalone Nerfstudio runner and its three helpers into the operations image under
  `/opt/ihv/nerfstudio-standalone/`. The Job copies them into its assets volume with an init
  container. `submit_nerfstudio_job.sh` no longer creates a run-scoped ConfigMap, and the
  permission check no longer asks for ConfigMap access. The Job still runs the upstream
  Nerfstudio 1.1.5 image. Pin a rebuilt operations digest in the template before the next
  standalone run.
- Moved the regional S3 report copy, resume, and batch scripts into the operations image under
  `/opt/ihv/regional-s3/`. The three `storage/k8s/regional-s3-report-*.job.yaml` manifests now
  fill scratch volumes from an init container instead of mounting script ConfigMaps. The
  October 9 copy script moved byte for byte to `storage/scripts/copy_regional_s3_reports.sh`,
  because the resume Job pins its SHA-256. Lint skips that frozen file. The runbook no longer
  creates script ConfigMaps. These Jobs stay on hold, and their init containers need a rebuilt
  operations digest before any run. The rclone progress-log check now skips archived and frozen
  files.
- Removed `map/k8s/postgis-writer-guard.yaml`, the kept ConfigMap copy of the PostGIS writer
  guard scripts. The writer runs the guard from the operations image, and no workload mounted
  the ConfigMap. The live ConfigMap went away with the other unmounted code ConfigMaps. The
  guard tests now run the packaged scripts directly.
- Dropped the legacy `ihv-image-runner-gitlab-runner` ConfigMap from the runner post-renderer.
  The runner takes its scripts from its image and its TOML from the `-settings` ConfigMap. The
  post-renderer still checks the chart scripts against the image first. A Helm rollback to an
  older revision restores the old ConfigMap from that revision. The live ConfigMap matched the
  archive, so it was deleted at 18:07 PST. The runner Pod stayed ready.
- The `hub` ConfigMap no longer holds `jupyterhub_config.py` and `z2jh.py`, which the hub takes
  from the pinned operations image. The deploy now removes the file glob from the chart's
  ConfigMap template and the key filter from the volume. The new checksum restarts the hub once
  at the next deploy. The empty `JUPYTERHUB_SCRIPTS_IMAGE` rollback is gone. At 18:04 PST the
  live keys matched the archive and left the ConfigMap. The running hub stayed healthy.
- Stopped the CVAT chart from creating its three script ConfigMaps. The deploy now turns
  `cvat-redis-scripts`, `cvat-redis-health`, and `cvat-clickhouse-scripts` into Helm partials.
  The script guard and the checksum annotations still read them. Thus Redis and ClickHouse do
  not restart for this change. A render of the pinned 2.84.0 chart differs only by the three
  ConfigMaps. The empty `CVAT_DATABASE_SCRIPTS_IMAGE` rollback to those ConfigMaps is gone. The
  live keys matched the archive, so the three ConfigMaps were deleted at 18:02 PST. Redis and
  ClickHouse stayed ready.
- Archived the 55 live code ConfigMaps from the December 9 survey in
  [k8s/archive/configmaps/2026-12-09/](k8s/archive/configmaps/2026-12-09/README.md). Each
  ConfigMap has a record of its metadata and the checksum and Git blob ID of each key. The
  archive keeps exact copies of the 38 scripts and the parameter files that Git did not hold.
  At 17:57 PST the 50 ConfigMaps outside Helm lost their code keys. 26 of them now hold only
  parameters, and 24 that held only code are gone. Each live key matched the archive before the
  change. The suspended CronJob `map-direct-odm-big-sets-20261027` never ran, and the r2
  CronJob replaced it, so it is gone too. The five Helm ConfigMaps and the four repo sources
  that still create code ConfigMaps remain open in `TODO.md`.
- Removed code from the live `ihv-cenic` ConfigMaps of the semantic launcher and the July 24
  SAM3 trials at 17:38 PST. Nine ConfigMaps that held worker, refine, pilot, or derive code are
  gone. The saved run profile `semantic-profile-333b4e505dd61d3881f4` now holds only its
  prompts and labels. Each removed parameter file matches `semantic-launcher-data` or a file in
  git. Three trial script versions were missing from git, so
  `yolo/trials/sam3-i360-p-20260724/` now keeps them as exact records that lint skips.
  `yolo/TRIALS.md` notes that the retained trial manifests cannot run again without a worker
  image. The local backup of all eleven ConfigMaps is in
  `tmp/tasks/yolo/configmap-code-removal-1209/`.
- Made the semantic launcher take its GPU worker only from its digest-pinned image. ConfigMaps
  now carry only parameters, as the Kubernetes ConfigMap guidance describes. The launcher, the
  GPU Job builder, and `yolo/scripts/deploy_cvat_semantic_launcher.sh` no longer have a
  `configmap` worker source. A saved run without an image-owned worker cannot start GPU work
  again, so launch its selection again. The current launcher image still reads
  `SEMANTIC_WORKER_SOURCE`, so the manifest keeps that setting. Rebuild the CVAT semantic
  launcher image, then pin it and remove the setting in one change.
- Made `WATCHDOG_MODE` required for the InfluxDB watchdog and removed the combined `all` mode.
  Every CronJob already sets `service` or `snapshots`, in the repo and in the live namespace.
  No caller used the `all` default. A missing or unknown mode now fails before any check
  starts. Rebuild the InfluxDB runtime image to deploy this change.
- Closed the simplify and docs pass after all 25 slices. The final gate passed `make test`:
  8087 tests passed and 9 skipped, the Dagster suite passed 175, and the Better Auth suite
  passed 11. Every lint step passed except the known MD036 failure at `map/TODO.md:710`. Slice
  23 also found a broken I360 MediaSDK build context, and commit 6b5e413a fixed it. The image
  rebuild task in `TODO.md` lists each image and Mac installation that holds code from the
  pass.
- Gave the ChirpStack backup runners one receipt writer. The database runner and the
  service-state runner each wrote their state receipts with inline Python. That made four
  copies of the same atomic mode-0600 write. The new adjacent
  `storage/macos/write-chirpstack-backup-state.py` writes the failing, database, and
  service-state receipts, and the receipt shapes do not change. It refuses a service-state
  receipt that does not name redis, mosquitto, and mosquitto_archive in that order. The stubbed
  Studio test harness moved to `tests/support/chirpstack_studio_test_support.py`. New tests run
  the service-state runner and pin both of its receipts. The archive and service-state runbooks
  tell the operator to install the writer next to the runners. Copy the writer and both runners
  to `~/Library/Scripts/ihv` to deploy this change.
- Let the ThingsBoard telemetry module own the device write path. `write_device_batch` in
  `sensors/thingsboard/thingsboard_telemetry_writes.py` now takes a device ID, builds the
  `timeseries/ANY` path, and has the shared policy of 3 attempts with a 1 second base delay as
  its default. The Dragino SE01 and Milesight reconcilers, the block and hybrid GDD backfills,
  and the fleet recovery radio repair no longer build the path or repeat the policy. The hybrid
  GDD backfill lost its two path constants. A new test pins the default policy. Rebuild the
  images that copy `sensors/` to deploy this change.
- Gave five in-cluster image builders one archive build run. Five builders repeated the same
  tail: upload the context, render the Kaniko Job, apply it, and wait. They are the runtime,
  CVAT, Dagster, frontend, and I360 builders. The new `k8s_image_run_archive_build` function in
  `k8s/images/k8s_image_build_common.sh` does these steps, and each builder keeps its own wait
  timeout and exports. The function renders the whole Job before `kubectl` reads it, so a
  render error applies nothing. A stub harness ran 13 builder cases before and after the change
  with the same results.
- Fixed the I360 MediaSDK image build context. The November 17 folder reorganization moved the
  staged modules into `common/config`, `common/io`, `map/postgres`, `ingestion/commands`, and
  `ingestion/media`, but the builder still created only the old folders. Each build therefore
  stopped at the first copy, and the source-text tests did not see it. The builder now stages
  each file through the shared stager, which creates its folder. A new test runs the builder
  with stub cluster, registry, and upload commands. It checks that the uploaded context holds
  every file that the Dockerfile copies.
- Gave the ChirpStack archive and core database backups one runner. The two Mac Studio runners
  were 134-line copies that differed only in the database, the lock and state file names, and
  messages. The new `run-chirpstack-database-backup.sh` runner takes an `archive` or `core`
  label, and each LaunchAgent template passes its label. The labels, schedules, logs, lock
  files, and state receipts stay the same. A stub harness ran six scenarios before and after
  the change. The files, receipts, exit codes, and S3 and Docker calls were the same. New tests
  run the runner for both labels, and the archive backup had no test before. The Studio keeps
  its installed copies until a reinstall, which the image map lists.
- Reconciled three READMEs with the current tree. `tests/README.md` listed 25 test files and
  one support module from the sibling `mcp` and `coder` repositories. It now points to those
  repositories. The ingestion README named a split media module that the split candidate plan
  absorbed in October. The splat scripts README pointed three shared Job and image helpers into
  `splat/k8s` instead of the repository `k8s` folder.
- Gave four ThingsBoard device telemetry writers one batch write loop. Two backfills and two
  ChirpStack repair reconcilers each built the device telemetry path, split the records into
  batches, wrote each batch with retries, and stopped at the first failure.
  `thingsboard_telemetry_writes.py` now owns that loop as `write_device_telemetry`, and each
  caller keeps its own failure rule. The two reconcilers also shared their report counters, so
  `write_planned_device_telemetry` now owns those. Two new tests prove the batch order, the
  device path, and that no batch follows a failed batch.
- Gave the two ODM orthophoto recovery strategies one band module. The sequential and the
  spatially tiled strategies each wrote the four-band table, the `odm_orthophoto` command with
  its GeoTIFF options, and the four-band assembly and band-count check. These now live in
  `ingestion/odm/direct_odm_orthophoto_bands.py`, so an output option changes in one place for
  both strategies. All eight generated test scripts stayed byte-identical. The ownership test
  now fails if a strategy writes its own `odm_orthophoto` or `gdal_translate` call.
- Gave the two S3 restore scripts the recovery AWS CLI JSON runner. Each script kept a private
  copy of `run_aws_json` without its retries. The runner now takes an `attempts` count, and
  both scripts use one attempt. The studio restore must not run its `copy-object` write two
  times, because a lost response would then add a second object version. A failed command or a
  response that is not an object now reports the shared runner's message. Two new tests prove
  that the copy and the manifest read each run one time.
- Gave the semantic launcher one Job envelope and one ConfigMap create-or-read flow. The CPU
  and GPU Job builders each wrote the retry limit, Job TTL, pull secret, and labels. Two
  builders wrote the completion index variable, and the dirt builder replaced its own command.
  The run start repeated its read, create, and read steps for two maps. Each shape now has one
  helper in `jobs.py` or `controller.py`, and the seven stage manifests stayed byte-identical.
  A new test proves that a reused run ID with other data cannot start.
- Gave the InfluxDB watchdog the shared Kubernetes service-account client for its Event post.
  The watchdog built its own token read, TLS context, and POST request, so it kept a second
  copy of the cluster CA workaround. `emit_event` now calls `KubernetesServiceAccountClient`,
  and the runtime image copies `k8s/runtime/k8s_service_account.py` into `/app`. The client
  reads the HTTPS port variable, which is also 443 in the cluster. A failed post still writes a
  log line and does not fail the run, and two new tests prove both results. The runtime tests
  now read their import path from `image-sources.list`. The three watchdog CronJobs use this
  code after the next runtime image build.
- Gave the live map catalog one schema module and removed a query helper with one caller. The
  ordered DDL plan and the `initialize_live_catalog_schema` function now share
  `ingestion/catalog/live_catalog_schema.py`, and the separate plan module is gone. The plan
  still needs no database connection, so tests inspect it directly. `LiveRelatedRecordQuery`
  now runs its own read query. The record-query module keeps only `previous_record` for the
  three live write owners. The SQL text and statement order did not change.
- Ran the full gate of the simplify and docs pass after 14 of its 25 slices. The gate passed
  `make test`: 8060 tests passed and 9 skipped, and the Dagster suite passed 175. Every lint
  step passed except the known MD036 failure at `map/TODO.md:710`. A new Maintenance task in
  `TODO.md` lists the images that hold code from the pass. Two rejected candidates are the SAM3
  trial scripts that `yolo/TRIALS.md` keeps and the semantic launcher's ConfigMap worker
  source.
- Gave the CSV analysis and export sensor notebooks one matric response split guide. Both
  reference cell modules held the same 62 lines of tutorial text and code. The new
  `sensors/influxdb/sensor_notebook_matric_split.py` owns that text. Its `matric_split_cell`
  function adds the heading and the example that reads each notebook's own response records.
  The generated notebooks did not change. The isolated generator test now copies the new
  module.
- Deleted the Nerfstudio notebook generator. The eight modules in `notebooks/generators` held
  each cell of `notebooks/workflows/nerfstudio_standalone_workflow.ipynb` as Python strings. A
  test required the tracked notebook to match their output byte for byte. Neither changed after
  the repository layout change. The tracked notebook is now the only source, as for the other
  workflow notebooks. A new test in `tests/notebooks/test_jupyterhub_profile_workflows.py`
  checks its section order and unique cell IDs. It also checks the submit and monitor steps and
  that each code cell is valid Python. The notebook itself did not change.
- Split the 310-line `prepare` in `sensors/reporting/prepare_sheets.py` into one builder per
  workbook sheet. The new `sensors/reporting/workbook_sheets.py` builds the hourly source,
  daily formulas, overview, both chart data sheets, inventory, and ReadMe, and holds the shared
  cell helpers. `prepare_sheets.py` keeps `comparison_dates`, the orchestrating `prepare`,
  chart request binding, and the command. A golden comparison on the same analysis inputs found
  `workbook-input.json` and the chart requests identical. New tests cover the comparison-day
  rule, including the local day of a rain event that starts in the evening.
- Deleted `ingestion/dagster/dagster_production_workflow.py`. Its standalone
  `production_ingestion_result` ran the six production report stages in order, but no code,
  command, notebook, or image called it. Only one test did. The Dagster production job runs the
  same stages through its own assets. The payload test now calls the six stage payload
  functions and the result shaper directly, with every earlier assertion kept.
  `ingestion/README.md` and `map/EXTRACTION.md` no longer name the helper.
- Ran the full gate after slice 10 of the simplify pass. `make test` passes with 8,062 general
  tests, the same 9 skips as after slice 5, and 175 Dagster tests. Markdownlint still fails
  only on the stop line at `map/TODO.md:710`, which waits for the user's choice. Prettier,
  ruff, and the other lint steps pass.
  [Lint record](tmp/tasks/dev/map-todo-md036-1209/README.md)
- Gave the two CVAT-to-YOLO converters one export-to-dataset driver. In
  `yolo/scripts/cvat_image_export.py`, `convert_trial_export` copies each checked image and its
  target into a split. `parse_trial_arguments` reads the shared options, and
  `write_trial_dataset` writes the staged dataset with its `data.yaml` and manifest. Each
  converter now supplies only a `TrialFormat`: its per-image target, its counts, and its
  manifest rules. A byte comparison of the old and new code on the same exports found all
  output files identical. A new test shows that a failing target writes nothing for its image.
- Gave the three direct ODM operator actions one opening check and one audit name rule. In
  `ingestion/odm/direct_odm_retry_policy.py`, `open_failed_entry_action` checks for a failed
  entry, a retry token and reason, and a token that no processor retry used. It returns the
  manifest's own entry and execution records. `operator_audit_path` names each action audit.
  The orientation preflight, processor retry, and isolated diagnostic keep their own extra
  checks after the shared ones, so a request with more than one fault can now report a
  different first error. Some error texts now use one form for all three actions, for example
  "direct ODM retry requires a retry token and reason". A processor retry on an entry without
  an execution record now stops with a `ValueError`, not an `AttributeError`, and a new test
  pins this. A diagnostic on an entry that did not fail now reports "diagnostic requires a
  failed entry". The audit name rule dropped a `+00:00` replacement that could not match, so
  audit names do not change.
- Gave the external cluster monitor and the Mac archive watchdog one check-alert owner.
  `k8s/monitoring/monitor_checks.py` replaces `check_delivery_validation.py`. It owns the
  shared `CheckResult` type and maps each check onto its own transition, with the check as the
  JSON details. It also builds the synthetic delivery-validation checks. Each monitor keeps its
  identity, reasons, and return policy. A new test pins the transition that each monitor sends.
  The failure runtime asset list names the new file, so the failure runtime image and both Mac
  installations need a rebuild or redeploy before the change runs.
- Gave the alert-audit and CVAT backend backups one archive-pair retention owner.
  `storage/recovery/archive_pair_retention.py` plans which complete archive and receipt pairs
  to delete, deletes them by explicit version, and reads each Central delete back. The two
  Central retry hooks stay separate. Three changes are deliberate. Both plans now skip versions
  with an empty or `null` version ID, so a pair with such a latest version is never complete
  and never deleted. A Central readback error without an S3 response, such as a read timeout,
  now keeps its own type. Retention errors name the backup. The alert-audit image source list
  ships the new module, which the CVAT backend Job also runs.
- Gave the three InfluxDB token flows one dedicated bucket-authorization type.
  `sensors/influxdb/bucket_authorization.py` replaces the permission matcher. It builds the
  creation request, yields the active copies by description, and checks the scope of each one.
  The PurpleAir provisioner, the operator-read rotation, and the public API provisioner use it,
  and each keeps its own reuse policy. Two changes are deliberate. Scope errors now name the
  authorization's description. The public API provisioner now skips only inactive copies, as
  the other flows do, and checks the scope of each existing copy before it counts them.
- Ran the full gate after slice 5 of the simplify pass. `make test` passes with 8,037 general
  tests and 175 Dagster tests. Prettier failed on three `splat` documents, and commit
  `bac6dc51` reflowed them without a word change. Markdownlint still fails on the stop line at
  `map/TODO.md:710`, which waits for the user's choice, and the other lint steps pass.
  [Lint record](tmp/tasks/dev/map-todo-md036-1209/README.md)
- Split the 723-line `prometheus_failure_capture` module at its process boundary.
  `prometheus_failure_targets` selects the owned Splat batch failures and reads the
  Job-controller rejection pages. `prometheus_failure_capture` keeps the capture queue in the
  bridge state. `prometheus_failure_archive` is the child process that the queue starts with
  `python -m` to archive one alert. The archive module owns the stage and cursor prefixes that
  the child writes on stderr and the parent reads. The function bodies move without change. The
  tests split the same way, and a new test starts the real child process, so a wrong module
  name fails the test. The failure-runtime packaging list holds the two new modules. All 210
  focused tests pass.
- Read the Prometheus alert scope once for each bridge or digest run. The new
  `prometheus_alert_scope` module gives one frozen `AlertScope` value with the record
  namespace, the monitored namespaces, the team, and the bridge CronJob. The bridge, digest,
  query, contract, history, and terminal-Job modules take this value in place of separate
  namespace and team arguments. Before this change, the bridge read `PROMETHEUS_ALERT_TEAM`
  five times in each poll. The digest now excludes the bridge CronJob that
  `PROMETHEUS_ALERT_STATE_OWNER` names, as the bridge does. `AlertScope.require_namespaces`
  rejects an empty namespace list. The bridge still records that error as a query outage, and
  the digest still fails before it reads its state. Two new tests follow both paths.
  `prometheus_alert_query.py` falls from 508 to 457 lines. The change also repairs the shared
  list-parser test that the alert-routing slice broke. All 246 focused tests pass.
- Give each of four Dagster jobs one config module. The production, selected sorted-set ODM,
  selected extractor, and direct-ODM batch jobs each had a `*_config.py` module for defaults
  and a `*_run_config.py` module for one run-config function. Each run-config function moves
  into its `*_config.py` module, and this change deletes the four `*_run_config.py` modules.
  `dagster_artifact_config` now owns the PVC report directory as `DAGSTER_REPORT_DIR` and
  `dagster_report_path(name)`. These replace four report-directory constants,
  `production_report_path`, and 23 hard-coded report paths. A comparison with HEAD gave
  byte-identical run configs, defaults, and review-action schema defaults, with and without
  environment overrides. All 281 focused tests pass.
- Give failure-alert state one store interface. The new `FileAlertStateStore` has the same
  `load` and `write` methods as the CronJob annotation store, so `load_transition_state`
  returns a store for both backends. The `isinstance` dispatch in `persist_transition_state`
  and the `StateOwner` union are deleted, and the delivery, webhook, digest, and command
  modules call `write` on the store. All 245 focused tests pass, with two new tests for the
  file store and the unsupported backend.
- Retire the finished alert-routing state migration. On December 9 the live bridge state held
  its `prometheus_alert_routing` marker, so the migration cannot run again. The critical-only
  rule moves into `prometheus_alert_contract`, and this change deletes
  `prometheus_alert_routing.py` and the five migration tests. The bridge and the digest now
  read one set of scope settings and the bridge CronJob name from `prometheus_alert_query`. The
  bridge and terminal-Job tests share one in-memory state store in `tests/support`.
- Pin the East mirror writer and reader to `ihv-s3-mirror` image `38890a03` from commit
  `f5727a11`. Its smoke Job passed with one file in each batch, and a guarded JSON patch
  changed only the image of the live CronJob `ihv-data-mirror-east` at 15:21 UTC.
- Read only the identities of a batch's own files after its checksums and after its comparison.
  The East mirror writer ran two full source inventories after each proof batch, 2.5 to 4.5
  minutes each for 1.02 million files, and held two copies of the inventory in memory. One full
  inventory now runs at the end of each pass. It finds new, changed, and removed files and
  creates new destination directories.
- Close each East mirror proof batch at 100,000 files as well as at 512 GiB. The comparison
  memory grows with the file count. On December 9 one batch of 520,452 small files raised the
  writer RSS by 1 GiB, and its working set reached 2.71 GiB of the 3 GiB limit. The option
  `--proof-batch-files` changes the limit.
- Record the recovery of the Mac Studio ChirpStack service-state backup. Its run at 09:20 UTC
  passed, both deadman checks passed at 09:36 UTC, and `chirpstack-archive-backup-east`
  verified the December 9 Redis and Mosquitto files at 09:43 UTC. The cause of the December 8
  failure stays in the Mac log.
  [Evidence](tmp/tasks/sensors/chirpstack-deadman-1208/README.md#recovery-on-december-9)
- Finish the move of the live failure-runtime consumers to `ac170f6a`. The sorter, the last
  consumer without a first run, passed at 09:02 UTC.
- Finish the `s3transfer==0.17.1` pin in the alert-audit backup image. ODM state S3 passed at
  09:11 UTC, so each consumer of build `d60ea71c` passed on it.

- Restore a fresh East CVAT coordinated backup. A retry passed at 08:22 UTC and verified 515
  objects with 4,581,444,387 bytes. The last success before it ended at 07:21 UTC on
  December 8. Build `2e09ce4c` now runs the coordinated backup and the West alert-audit and
  CVAT backend backups. [Evidence](tmp/tasks/dev/cvat-coordinated-1209/README.md#second-retry)
- Raise the East CVAT coordinated backup's process timeout from 1,100 to 3,000 seconds, 10
  minutes below its one-hour Job deadline. The December 6 deadline change for the 4.58 GB
  fisheye data kept the old process limit, and on December 9 that limit stopped a retry in its
  copy stage. A test now derives the timeout from the deadline.
  [Cause](tmp/tasks/dev/cvat-coordinated-1209/README.md#process-timeout)
- Log CVAT cloud copy progress to stderr after each 64 objects and after the last object, with
  the object count, bytes, and UTC time. The failure wrapper keeps stderr, so a stopped copy
  shows how far it got.
- Retry a failure-log bundle upload after a TLS EOF or a reset connection, with 3 attempts and
  waits of 1 and 2 seconds. Each attempt signs the request again. On December 9 a TLS EOF
  stopped the upload of a failed backup's bundle, and only the failed-Job sweeper kept its log.
  A timeout gets no retry, because the persistence helper has a 30-second limit.
  [Evidence](tmp/tasks/dev/cvat-coordinated-1209/README.md#tls-faults-on-four-sites)
- Retry temporary network faults in the anonymous privacy check of the alert-audit, CVAT cloud,
  and CVAT backend backups. From 05:31 to 06:58 UTC TLS faults to S3 hit Jobs on four sites,
  and the alert-audit East backup failed after its upload passed. The three modules now share
  `storage/recovery/anonymous_denial.py`. It retries HTTP 503, a temporary DNS answer, a TLS
  handshake timeout or EOF, and a reset connection, with four attempts. It still requires
  HTTP 403. The image sets `PYTHONPATH=/workspace`, because its entrypoint runs the script by
  path, and the build runs that script file. A test checks that the image source list holds
  each local module that its sources import.
  [Evidence](tmp/tasks/dev/cvat-coordinated-1209/README.md#tls-faults-on-four-sites)
- Pin `python3=3.14.11-r0` in the alert-audit backup and PostGIS archive Dockerfiles. Alpine
  3.24 replaced `3.14.10-r2`, so pipeline 96909 stopped in its first `apk add`. The other pins
  still match the 3.24 index, and the full pin set installs in the base image.
  [Build](tmp/tasks/dev/cvat-coordinated-1209/README.md#build-on-december-9)
- Keep the cause of a failed East CVAT coordinated backup in its log. On December 9 the
  scheduled run stopped with only `URLError`, and its retry stopped with only
  `CalledProcessError`. The exit line now keeps the network cause type and errno, and the S3
  operation and code. For a failed `pg_dump` or `pg_dumpall` it keeps the command, the exit
  code, and the last three stderr lines, with quoted text and IPv4 addresses masked. A JSON
  line on stderr marks the start of each stage: capture, copy, and publish.
  [Evidence](tmp/tasks/dev/cvat-coordinated-1209/README.md)
- Give the East mirror writer 3 GiB of memory. At 05:08 UTC the kernel stopped the December 8
  run at the 2 GiB limit, 9 seconds into the comparison of a batch of 518,661 small files.
  Three earlier batches of 241,363 files matched with 0 differences, so 414,743 files now have
  proofs. The live CronJob has used 3 GiB since 05:21 UTC. The relay schedule renderer now sets
  its reader memory to 2 GiB. [Memory stop](tmp/tasks/dev/east-mirror-oom-1209/README.md)
- Review the nine node exclusion records due December 10, one day early. Native copies started
  in 5 to 19 seconds on `k8s-3090-01.clemson.edu`, `node-2-6.sdsc.optiputer.net`, and
  `hcc-nrp-sec-c1109.unl.edu`. The first two leave the registry, and the third keeps only its
  `purpleair` hold. The other six records stay until December 16. Three of those nodes had too
  many not-Ready minutes, and slow image downloads stopped or delayed copies on the other
  three. [Review](tmp/tasks/dev/node-review-1209/README.md)

## 2026-12-08

- Publish the combined March 26 Big 3 + Big 4 product `b22371747acc526d` from `1335_001`. Local
  ODM ended at 19:00 UTC and uploaded 147.810 GiB with 0 differences. The COG Job ran on
  `cph-dgx-node6.humboldt.edu` in `us-west`, so the new node rules work. The product passed map
  readback, and public STAC lists it at 19:54 UTC with a route coverage of 59.06%.
  [Publication](tmp/tasks/map/march26-route-group-1208/README.md#publication)
- Deploy the Dagster image `ihv-map-dagster@sha256:9be7507a…` from commit `60afe9fd` at 19:04
  UTC. It carries the progress lines of the source downloads. Its first run passed.
  [Deploy](tmp/tasks/map/dagster-deploy-9be7507a-1208/README.md)
- Log the progress of the direct-ODM and I360 source downloads. Their `rclone copy` commands
  had no `--stats` option, so a successful copy printed nothing. On December 8 the March 26
  download Job ran 90 minutes and left no line about the copy. Each source download now passes
  `--stats 1m --stats-one-line --stats-log-level NOTICE`.
  [Evidence](tmp/tasks/map/download-progress-1208/README.md)
- Deploy the Dagster image `ihv-map-dagster@sha256:6ab0e528…` from commit `3ed38a3b` at 18:13
  UTC. It carries the parallel source reads and the node rules of the stage Jobs. Its first run
  passed. The March 26 local ODM Job started before the deploy and keeps its old spec.
  [Deploy](tmp/tasks/map/dagster-deploy-6ab0e528-1208/README.md)
- Keep the direct-ODM stage Jobs off the nodes of the `dagster-runs` exclusion profile, and
  prefer `us-west` for them. The pipeline built these Jobs in code with no node rule. So on
  December 8 the March 26 metadata Pod ran on the excluded node `pas.loui.net.internet2.edu` in
  `us-east`. There one reader read the West CephFS claim four times slower than in `us-west`.
  The metadata, processor, transfer, and COG builders now use the registry helper that the
  splat Jobs use. [Evidence](tmp/tasks/map/odm-stage-placement-1208/README.md)
- Read the ODM source images with eight parallel readers in both hash passes, and log their
  progress. On December 8 the March 26 metadata Pod in `us-east` read 1,808 images (17 GB) two
  times from the West CephFS claim. This took 4 hours 16 minutes and wrote no log line. A probe
  on the claim read 6.97 MB/s with one reader and 62.11 MB/s with eight readers in `us-west`.
  Each pass now writes a line before its first read, after each 100th image, and after the last
  image. The local ODM stage runs the same two passes on its local disk.
  [Evidence](tmp/tasks/map/metadata-hash-phase-1208/README.md)
- Review the 24 node exclusion rules due December 9 one day early. 22 of the 23 nodes still
  showed their fault in Prometheus. On `gdc-mren-dtn.scidmz.northwestern.edu` a native DNS
  probe timed out to the CoreDNS Pod on `ps-sdmz.southalabama.edu` in all 10 rounds, the same
  fault as `starlightdtn108`, and a control node passed all 450 checks. Every rule stays.
  `gdc-mren-dtn` joins the December 11 Northwestern recheck, and the others are due on
  December 15. [Review](tmp/tasks/dev/node-review-1208/README.md)
- Show rclone progress in the shared-media stage Job and the regional report batch worker. Each
  of their four commands set `--stats` but printed nothing, because rclone writes stats at INFO
  level. A new test checks each tracked manifest and script with an rclone `--stats` command.
  The October 9 regional report copy stays unchanged, because its resume Job pins the SHA-256
  of its script.
- Keep the alert email, the alert digest, and the CVAT import worker autoscaler off
  `prp-gpu-2.t2.ucsd.edu`. The node went NotReady 10 times from 23:35 UTC on December 7 to
  10:50 UTC on December 8. Since 08:19 UTC each failed alert email and autoscaler run ran
  there, and two alert email runs stayed Running until the 6-minute deadline after their work
  ended. The three CronJobs went live with the exclusion at 10:58 UTC.
  [Evidence](tmp/tasks/dev/alert-email-deadline-1208/README.md)
- Measure the June 1, 2026 Pix4D RGB and NDVI rasters within Big 1 to Big 4. The RGB raster
  passes the 99% gate in each boundary. An audited write labels the NDVI raster
  `GIS - NDVI - All (Big 3 97% coverage)` in its record and STAC item. H4
  `DJI_202512161333_007` has no validity mask, so its label waits for the deferred December 16,
  2025 H4 task.
  [Measurements](tmp/tasks/map/raster-coverage-label-1208/README.md#the-three-unmeasured-rasters-on-december-8)
- Make the East Dagster artifacts copy log its progress. rclone writes its `--stats` lines at
  INFO level, and its default log level is NOTICE. So two copies that node stops ended on
  December 8 left empty logs. The four rclone commands of `map-dagster-artifacts-east` now also
  pass `--stats-one-line --stats-log-level NOTICE`.
  [Copy failures](tmp/tasks/dev/runtime-ac170f6a-qualify-1208/move/README.md#dagster-copy-on-december-8)
- Move the last test helpers that tests imported from other test modules to `tests/support`:
  `intake_report`, `native_source`, and the review-table report fixtures. The 94 affected tests
  now also pass with `--import-mode=importlib`.
- Move the planner inputs of the survey-area tests to
  `tests/support/survey_area_planning_support.py` as `planning_inputs`. The pipeline tests
  imported them from the planning test module, which works only while pytest puts
  `tests/ingestion` on the import path.
- Give the tests that read the Dagster manifest one loader in
  `tests/support/map_ingestion_dagster_test_support.py`. It finds one resource by kind and
  name, lists the resources of one kind, and parses the `dagster.yaml` settings of the instance
  ConfigMap. Six modules in `tests/ingestion/dagster/` and two in `tests/map/` use it in place
  of their own parsers.
- Test that the Dagster webserver, the daemon, and the run launcher `job_image` pin one
  `ihv-map-dagster` digest. Each deploy changes the three pins by hand, and a changed daemon
  pin now fails the test.
- Deploy the Dagster image with route groups, `ihv-map-dagster@sha256:5763c344…` from commit
  `6263d8f8`, at 09:33 UTC. Its first run passed. At 09:47 UTC the survey policy gained the
  approved March 26 Big 3 + Big 4 entry. The next run admitted product `b22371747acc526d` from
  all 452 families of `1335_001`, and its download started at 09:55 UTC.
  [Deploy](tmp/tasks/map/dagster-deploy-5763c344-1208/README.md) and
  [admission](tmp/tasks/map/march26-route-group-1208/README.md#policy-on-december-8)
- The July 13 Big 3 product from `1134_003` passed map readback, and public STAC lists it with
  a route coverage of 97.6%. The July 13 Big 2 product from `1007_001` and `1059_002` also
  passed: its ODM run went from 08:44 to 12:37 UTC, the COG stage wrote 7.7 GB, and public STAC
  lists it since 13:23 UTC with a route coverage of 97.56%.
  [Big 2](tmp/tasks/map/source-selection-1205/README.md#big-2-publication-on-december-8)
- Split the survey-area pipeline tests by owner. The policy and reviewed-record tests moved to
  `tests/ingestion/test_survey_area_policy.py`, and the shared tick context and policy helpers
  to `tests/support/survey_area_pipeline_support.py`. The pipeline tests fell from 619 to 439
  lines, and the same 37 tests pass. The group evaluation tests now import the discovery
  helpers from `tests/support`.
- Move the alert-audit backups, the CVAT backend backups, the ODM state backups, and the two
  readback Jobs to build `d60ea71c` of `ihv-alert-audit-backup`, which installs s3transfer
  0.17.1 by hash. Alpine's boto3 1.43.6 requires s3transfer 0.17 or later. The alert-audit
  CronJobs moved at 08:38 UTC, and the West run passed at 09:11 UTC. The CVAT backend backups
  moved at 09:27 UTC, and the ODM state backups at 10:36 UTC. The Pacific ODM state backup
  stays suspended. For these consumers, the build changes no code that they run, only Alpine
  packages and s3transfer.
  [Moves](tmp/tasks/dev/alert-audit-backup-s3transfer-1207/README.md#second-pin-on-december-8)
  and
  [fourth pin](tmp/tasks/dev/alert-audit-backup-s3transfer-1207/README.md#fourth-pin-on-december-8)
- Run one frontend nginx worker in place of 54. The Pod has a CPU limit of 250m, but nginx
  started one worker for each CPU that the container can run on, and each worker kept its own
  idle connections to the map Services. Since 09:13 UTC the frontend sets
  `NGINX_ENTRYPOINT_WORKER_PROCESSES_AUTOTUNE`, so nginx takes its worker count from the CPU
  quota. Requests in a row on new client connections now always reuse an upstream connection,
  and the Pod memory fell from 46 to 8 MiB.
  [Workers](tmp/tasks/map/frontend-workers-1208/README.md)
- Let a reviewed source selection name a group of Big routes, such as
  `Big 3/Still boundary+Big 4/Still boundary`. The March 26 flights alternate between Big 3 and
  Big 4, so discovery held both routes. Discovery now joins the visits of a group's routes into
  one visit, and a pass over another Big route stays in the visit as context. Planning writes
  one `UGCS/Big-3+Big-4` set with an approved association for each route. Coverage review
  measures each route that the published folder names. The group measures a collection of its
  route geometries, because PostGIS drops the shared part of an overlapping MultiPolygon. On
  the two March 26 reports, a dry run admits one product from all 452 families of `1335_001`.
  [Route groups](tmp/tasks/map/march26-route-group-1208/README.md)
- Move the 34 live failure-runtime consumers to `ac170f6a` in five groups, from 03:02 to 09:03
  UTC. Each server diff before a group changed only the runtime line, and at 09:04 UTC the
  diffs of all 34 consumers were empty. The first runs of Groups 1 to 3 passed, apart from a
  Dagster artifacts copy that a node stop ended.
  [Move](tmp/tasks/dev/runtime-ac170f6a-qualify-1208/move/README.md)
- Keep the frontend's connections to the map Services open. The frontend nginx opened a new
  connection for each proxied request. Commit `49205c02` sends Better Auth, Field Capture,
  STAC, and TiTiler requests through `upstream` blocks with `keepalive 16`. An idle connection
  closes after 4 seconds, before the 5 seconds of uvicorn and Node, so nginx never sends a POST
  on a connection that the Service closed. One shared test harness now runs the real nginx for
  the proxy tests. The image went live at 08:34 UTC. A reused connection saves 63 ms to STAC
  and 49 ms to TiTiler, and the public STAC and TiTiler routes got 61 to 79 ms faster.
  [Deploy and timing](tmp/tasks/map/frontend-keepalive-1208/README.md)
- Archive a Job that a retry completed after a failed Pod. `ihv-failed-job-archive` selected
  only Jobs with a `Failed` or `FailureTarget` condition, so a Dagster run Job whose duplicate
  Pod passed after a failed Pod left no record. The sweeper now saves one bundle for each
  failed-Pod count in a folder named `<created>-failed-pods-<n>`. It does this while the Job
  runs and for 24 hours after it completes, so it can save a failed Pod before Kubernetes
  removes it. Runtime `ac170f6a` carries the change, and all 38 runtime references pin it. The
  first run at 03:05 UTC archived five such Jobs from December 7 and 8. Their failed Pods were
  already gone.
  [Move and sweeper runs](tmp/tasks/dev/runtime-ac170f6a-qualify-1208/move/README.md)
- Run the map frontend, the Field Capture API, and Better Auth near the West map primary. The
  three Deployments now prefer `us-west` nodes and skip the `core-services` node exclusions.
  Before the change the frontend ran in Korea, the Field Capture API in Great Plains, and
  Better Auth in Chicago. A public scout event read dropped from 749 ms to 149 ms, and a STAC
  read from 648 ms to 316 ms. STAC stays near the East cluster that it reads. TiTiler also
  stays, because S3 West is about 50 ms from each measured site.
  [Measurements](tmp/tasks/map/api-placement-1208/README.md)
- Deploy Dagster image `ihv-map-dagster@sha256:64a4aa15…`, built from `1b410169`. It includes
  `286546d9`, so a STAC item that Dagster rebuilds from its record keeps
  `ihv:boundary_coverage`. The apply at 02:23 UTC came between two batch runs and also put the
  `ucm-fiona01.ucmerced.edu` exclusion into the run Pod template. The first run on the image,
  `b773dbc5`, passed. [Deploy](tmp/tasks/map/dagster-deploy-1208/README.md)
- Keep Dagster run Pods off `ucm-fiona01.ucmerced.edu`. The node went NotReady on December 6
  and 8, and on December 8 a Dagster batch run lost its worker Pod there. The monitoring and
  East artifact profiles already excluded it.
  [Run loss](tmp/tasks/map/dagster-node-loss-1208/README.md)
- Run a Field Capture API read again after its database connection drops. At 01:10 UTC the
  first public scout event read after an idle connection drop returned 500. The API now runs a
  failed GET request one more time when its connection dropped while the request ran, and logs
  the root error. A statement timeout and a write do not run again. The fix runs since 02:03
  UTC. [Evidence](tmp/tasks/map/field-capture-stale-connection-1208/README.md)
- Show the measured boundary coverage in the map name of each partial public raster, such as
  `ODM - Orthomosaic - H5 (72% coverage)`. A raster with more than one boundary names each
  partial boundary, such as `(Big 4 44% coverage)`. Audited writes gave 39 dataset records and
  their STAC items the field `boundary_coverage`, and STAC items now carry it as
  `ihv:boundary_coverage`. A same-day union analysis found that combined products could reach
  the 99% gate for E, Ce, and H4. [Labels](tmp/tasks/map/raster-coverage-label-1208/README.md)
  and [same-day union](tmp/tasks/map/raster-coverage-union-1207/README.md)
- Page when a WAL archive command hangs. The Map PostGIS, ThingsBoard, and alert-audit WAL
  archive alerts now also fire when a segment waits for upload for ten minutes and the primary
  archived nothing for 30 minutes. A quiet database has no waiting segment, so it does not
  page. [Alert](tmp/tasks/dev/wal-archive-hang-alert-1208/README.md)
- Check every 15 minutes that each East WAL archive holds its primary's newest segment. The
  CronJob `ihv-wal-archive-receipt-check` compares the newest object in each archive path with
  `cnpg_pg_stat_archiver_last_archived_time` of the primary, so a no-op archive command can no
  longer hide behind a current archiver view. A failed run fires `IHVCronJobRunFailed`. The
  first run covered the alert-audit, Map PostGIS, and ThingsBoard archives, and each was within
  1 second of its primary. The Map and ThingsBoard promotion steps now include the check's
  archive entry. [Check](tmp/tasks/dev/wal-archive-receipt-check-1207/README.md)

## 2026-12-07

- Admit the July 13 Big 2 and Big 3 products with the reviewed source selections. Dagster moved
  to `ihv-map-dagster@sha256:93a920bd…`, and the live survey policy gained the two July 13
  entries. The next run admitted Big 2 from `DJI_202607131007_001` and `DJI_202607131059_002`,
  and Big 3 from `DJI_202607131134_003`. Both products started ODM.
  [Deployment](tmp/tasks/map/source-selection-1205/README.md#deployment-on-december-7)
- Archive WAL and base backups from the Map PostGIS West writer
  `map-postgis-west-recovery-20261002` to East S3, with no `retentionPolicy`. The writer moved
  to the archive image `ihv-map-postgis:18.6-ihv.1` with a switchover. Its monitor now keeps
  the archiver metrics, and `IHVMapPostgresWALArchiveFailing` pages while the primary cannot
  archive. A drill cluster in East recovered from the first base backup. Its rows matched West
  in each compared table. The only difference was skipped Dagster sensor ticks that West
  deleted at their age limit of 7 days. Hibernation stopped the drill Pod and kept its claims.
  The Map and ThingsBoard docs now give the steps that start archiving on a promoted copy. The
  alert tests share one `promtool_series` helper.
  [Evidence](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-map-postgis-1207/README.md)
- Let survey discovery read reviewed source choices from `source_selections` in
  `survey-area-policy.json`. Each choice binds every qualified capture of its date by prefix
  and inventory hash, and names the captures to use for one Big area. Discovery skips the other
  qualified captures for that area, and the survey-group gate still applies. If the captures of
  that date change, discovery holds that date and area. The new `survey_review_records` module
  validates these choices and the reviewed launch exclusions. On the July 13 reports, a dry run
  admits the two choices that the user approved: Big 2 from `1007_001` and `1059_002`, and Big
  3 from `1134_003`. No policy entry is live yet.
  [Evidence](tmp/tasks/map/source-selection-1205/README.md#reviewed-selection-record-on-december-7)
- Move the East CVAT coordinated backup CronJob to the alert-audit backup build `d60ea71c`,
  which adds s3transfer 0.17.1. No other image source changed since its last build. The deploy
  script with `--enable` kept the schedule active, because the manifest keeps `suspend: true`
  as its install state.
  [Evidence](tmp/tasks/dev/alert-audit-backup-s3transfer-1207/README.md#publish-and-first-pin-on-december-7)
- Archive WAL and base backups from ThingsBoard PostgreSQL `thingsboard-native-postgres` to
  East S3, with no `retentionPolicy`. `IHVThingsBoardWALArchiveFailing` pages while the primary
  cannot archive. `sync_wal_archive_secret.sh` copies the two S3 keys and prints no key value.
  A drill cluster in East recovered from the second base backup. Its rows matched West, except
  for 40 rows that West wrote after the drill's last replayed segment. The first base backup
  cannot start a restore, because the archive does not have its first segment. The alert-audit
  and ThingsBoard alert tests now share one promtool replay helper.
  [Evidence](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-thingsboard-1207/README.md)
- Install s3transfer 0.17.1 by hash in the alert-audit backup image, and run `pip check` in its
  build. Alpine's boto3 1.43.6 needs s3transfer 0.17, but Alpine ships 0.16.0. No manifest uses
  the new build yet. [Evidence](tmp/tasks/dev/alert-audit-backup-s3transfer-1207/README.md)
- Make eight alert replay tests fail when `promtool` is missing. They called `pytest.skip`
  before, so a run without `promtool` passed them with no check. The tests run only on local
  machines, because CI only publishes images.
- Add the Map PostGIS WAL archive image `ihv-map-postgis`. It keeps the Alpine PostGIS base of
  the West writer, because the `en_US.utf8` collation sorts by bytes on musl. It adds barman
  3.20.1 and its S3 client from PyPI, each pinned by hash. `pip check` runs in the build. It
  found that Alpine's boto3 1.43.6 needs a newer s3transfer than Alpine ships, so boto3 also
  comes from PyPI.
  [Evidence](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-map-postgis-1207/README.md)
- Keep source-set flight paths on the public `/sources/` gallery only. Public STAC source-set
  items get no path property, and their geometries stay as they are.
- Close the July 27 Big 1–4 combined mosaic work. On December 7 the user decided that a date
  with a product for each Big needs no separate combined product. The four July 27 single-Big
  products stay public, and the combined raster asset stays held. `map/README.md` records the
  rule.
- Delete the WAL drill cluster `ihv-alert-audit-wal-drill-east` and its two claims (10 GiB and
  5 GiB on `rook-ceph-block-east`), with the user's approval. The drill proved on December 5
  that a restore from the archive works. The production cluster, its East mirror, and the
  archive bucket stay.
  [Evidence](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/drill-delete-1207/README.md)
- Move the CVAT semantic worker to the December 7 SAM3 image `28c38cc1` (CUDA 13, Python 3.14).
  The SAM3 runtime imports `pkg_resources`, which Setuptools 82.0.0 removed, so the worker
  installs `setuptools==81.0.0`. On one segment the new image matched the old image with a mean
  IoU of 0.9967 over 11 labels. The launcher `cvat-semantic-launcher@sha256:99871c17` went live
  at 14:11 UTC, and its health, route, reconciler, and CVAT checks passed.
  [Evidence](tmp/tasks/yolo/semantic-worker-sam3-1207/README.md)
- Remove the two `admin_users` lists from the JupyterHub config. The `users` list of the
  `admin` role under `hub.loadRoles` is now the only list of admin users, so the hub no longer
  logs a warning at each start. Helm revision 57 went live at 13:52 UTC. The owner keeps the
  admin role, and the idle culler gets HTTP 200.
  [Evidence](tmp/tasks/dev/jupyterhub-admin-users-1207/README.md)
- Render the helper folder lookup of the public and private sensor export notebooks from one
  function, `render_repo_root_lookup`. The two copies had drifted. When no folder holds the
  helper, each setup cell now stops with a `RuntimeError` that names `NOTEBOOK_REPO_ROOT`, not
  a bare `StopIteration`. The setup notes of the private notebook now describe that error.
  [Evidence](tmp/tasks/sensors/export-root-lookup-1207/README.md)
- Move the JupyterHub chart from 4.4.1 to 4.4.5, the newest stable release. The hub runs
  JupyterHub 5.5.5 and the proxy runs `configurable-http-proxy` 5.4.0. The chart changes only
  image tags. Apart from secrets that `helm template` makes at random, the rendered manifests
  differ only in those tags and the chart labels. Helm revision 56 serves it from 13:10 UTC.
  `/hub/api` returns version 5.5.5, and the hub log has no error. JupyterHub 5.5.5 still ships
  the integer schema version, so the schema overlay stays.
  [Chart comparison and deploy](tmp/tasks/dev/jupyterhub-chart-445-1207/README.md)
- Move the JupyterHub profiles to the Jupyter Docker Stacks snapshot of December 7. The Scipy,
  R, Julia, Tensorflow, Pytorch, Datascience, Pyspark, and All Spark profiles and the default
  single-user image use the `2026-12-07` tags, with `cuda13` for Pytorch. These images run
  Python 3.14 and JupyterHub 6.2.0 in the user server, so packages from `pip install --user`
  must be installed again. The SAM3 image (`28c38cc1`) uses the `cuda13` base with Transformers
  5.26.0 and Hugging Face Hub 2.6.0, and its env check passed all image checks. The Sensor Data
  image (`c9147ff0`) uses the Scipy base with pandas 3.1.2 and polars 2.2.0, and both of its
  notebooks ran in the image. Helm revision 55 serves the profiles from 13:01 UTC.
  [Evidence](tmp/tasks/dev/jupyter-profile-move-1207/README.md)
- Fix the first code cell of the public sensor export notebook. In the Sensor Data profile the
  kernel starts in `/home/jovyan`, so the cell found no helper folder and raised
  `StopIteration` in the live image `f4a5977e`. Commit c60a1446 removed the
  `NOTEBOOK_REPO_ROOT` lookup on October 30. The cell reads it first again, as the private
  export notebook does. A new test runs the cell from a home folder and checks that the image
  sets the variable. Users get the fix with the next Sensor Data image.
  [Evidence](tmp/tasks/sensors/public-export-root-1207/README.md)
- Use the Ultralytics predict defaults in the YOLO26 shims
  (`cvat-yolo26-shim@sha256:16e64b1e`). The shim no longer sets `nms`, `iou`, `max_det`, and
  `retina_masks`. On an RTX 2080 Ti node both task `13` replies are byte-identical to the Step
  6 image. The gateway discovered the semantic model, the shims are parked again, and the CVAT
  check passed. This ends the version steps of the CVAT, YOLO, and SAM upgrade.
  [Evidence](tmp/tasks/yolo/predict-defaults-1207/README.md)
- All five wrapped data-protection CronJobs passed a natural run on runtime `9e6df983`. The
  last one, `map-dagster-artifacts-east`, passed at 11:21 UTC. Its Pod was gone a minute later,
  but `latest-success` on the East claim names its receipt of 144,976 checked files.
  [Evidence](tmp/tasks/dev/waits-check-1207/README.md#dagster-east-run)
- Build the YOLO, SAM3, and nerfstudio notebook images from their tracked Dockerfiles.
  `notebooks/scripts/sync_image_build_context.sh <profile>` fills the ConfigMap
  `<profile>-jupyterhub-build-context`, and each build Job copies it into its Kaniko context.
  The heredoc copies are gone, so each Dockerfile has one copy. A new test requires each env
  check Pod to expect exactly the pins of its Dockerfile. In the cluster, each copy step wrote
  files with the SHA-256 values of the tracked files.
  [Evidence](tmp/tasks/dev/notebook-build-context-1207/README.md)
- Move the YOLO26 shims to Ultralytics 8.4.229, OpenCV 5.1.0.95, polars 2.2.0, and
  `nvidia-ml-py` 13.615.71 (`cvat-yolo26-shim@sha256:78581a5d`). PyPI yanked the old polars
  1.43.0. On the RTX 2080 Ti node of the Step 5 canary, both task `13` replies are
  byte-identical to the Step 5 image. The semantic shim started, the gateway discovered its
  model, the shims are parked again, and the CVAT check passed.
  [Step 6 evidence](tmp/tasks/yolo/step6-1207/README.md)
- Remove the kubernetes 36 token workaround from the CVAT semantic launcher
  (`cvat-semantic-launcher@sha256:0f706c45`). Client 37.0.3 stores the in-cluster token under
  `BearerToken`, so the workaround did nothing. In the cluster, the new image listed Jobs and
  ConfigMaps with the launcher service account. After the rollout the reconciler read the saved
  runs without an error, and the CVAT check passed.
  [Launcher evidence](tmp/tasks/yolo/launcher-step5-1207/README.md)
- Move the JupyterHub YOLO profile to Ultralytics 8.4.229, OpenCV 5.1.0.95, boto3 1.44.19, and
  `python-dotenv` 1.2.4 (`yolo-jupyterhub@sha256:cf285e36`). Ultralytics 8.4.229 changes no
  predict code. Its polars calls pass with polars 2.2.0, which the notebook already ran. The
  env check passed on the new image, and Helm revision 54 serves it with a healthy hub.
  [Step 6 evidence](tmp/tasks/yolo/step6-1207/README.md)
- Move the CVAT semantic launcher to Python 3.15.2 on Debian 13 with ffmpeg 7.1.6 and the 48
  newest package versions (`cvat-semantic-launcher@sha256:9c5fa740`). Against the old image,
  all 2,760 frames of the inspected i360 source give the same 4 segments. Two segments decode
  identically, the other two average 78 and 87 dB, and all 12 review samples have the same
  pixel values. After the rollout the reconciler read the saved runs without an error, and the
  CVAT check passed. [Launcher evidence](tmp/tasks/yolo/launcher-step5-1207/README.md)
- Move the CVAT serverless gateway to Python 3.15.2 (`python:3.15.2-slim-trixie`) with the 20
  exact versions of commit `bace996e` (`cvat-serverless-gateway@sha256:073a0736`). The rolling
  update replaced both Pods without downtime. A semantic detector call through the gateway
  returned 76 task `13` shapes, byte-identical to the Step 5 canary. The CVAT check passed
  before and after the detector was parked again.
  [Gateway evidence](tmp/tasks/yolo/gateway-step5-1207/README.md)

## 2026-12-06

- Move the SAM3 shim to fastapi 0.165.2, uvicorn 0.55.0, and Pillow 13.0.0
  (`cvat-sam3-shim@sha256:732ed7bb`). On one RTX 2080 Ti its four task `13` replies are
  byte-identical to the Step 2 image. During the rollout its health, versions, and functions
  probes passed, and the gateway listed `pth-facebookresearch-sam3`. SAM3 is parked again, and
  the parked CVAT check passed. [SAM3 evidence](tmp/tasks/yolo/sam3-step5-1207/README.md)
- Move the YOLO26 shims to fastapi 0.165.2 and uvicorn 0.55.0
  (`cvat-yolo26-shim@sha256:c655a416`). On the RTX 2080 Ti node of the Step 4 canary, both task
  `13` replies are byte-identical to the Step 4 image. The semantic shim started, the gateway
  discovered its model, the shims are parked again, and the CVAT check passed.
  [YOLO26 evidence](tmp/tasks/yolo/yolo26-step5-1207/README.md)
- Name the limited color range in the encode command of the semantic launcher. The i360 camera
  source is full range. ffmpeg 5.1 converted it to the limited range without an explicit
  option, but ffmpeg 7.1 keeps the full range. Thus the Python 3.15 launcher image wrote other
  pixel values and failed the segment comparison. With `out_range=tv` in the scale filter, both
  images decode the first 60 frames of the inspected source identically, and the live image
  does not change. A new test runs the production encode command on a full-range source.
  [Launcher evidence](tmp/tasks/yolo/launcher-step5-1207/README.md)
- Move the YOLO26 shims and the JupyterHub YOLO profile to the newest `cuda13` Jupyter base,
  `quay.io/jupyter/pytorch-notebook:cuda13-2026-12-07` (`cvat-yolo26-shim@sha256:84818885` and
  `yolo-jupyterhub@sha256:3b8211ac`). The base runs Python 3.14.10 and torch 2.14.1+cu130. On
  the RTX 2080 Ti node of the Step 3 canary, the 76 semantic shapes on task `13` match the Step
  3 image with a union IoU of 1.0 for each label. The CVAT check passed, and the shims are
  parked again. JupyterHub Helm revision 53 serves the new notebook image, and its package,
  notebook, and mount check passed.
  [Step 4 evidence](tmp/tasks/yolo/cuda13-step4-1207/README.md)
- Resume a partial registry blob upload at the next attempt of the image archive publisher. The
  chunk publisher saves the upload location after each chunk. The next attempt asks the
  registry for the stored offset and continues the blob from it. A live probe on December 7
  showed that the GitLab registry discards a session in which a chunk breaks off. Thus the
  archive publisher now passes each chunked attempt the deadline of its time limit, and the
  chunk publisher starts no chunk that can end after it. The saved upload stays after a
  transport or server error. A registry refusal, a discarded session, or a rejected digest
  starts a new upload, and a saved location for another destination is never contacted. The
  archive publisher now rejects a time limit that is not a whole N, Ns, Nm, Nh, or Nd. The
  chunk publisher rejects numbers with a leading zero. CI built image
  `ihv-image-archive-publisher@sha256:b15d229a`, and its two scripts match commit `b72757bd`.
  `k8s/images/k8s_runtime_images.sh` and the three notebook build Jobs now use it.
  [Registry probe, reviews, and image check](tmp/tasks/dev/publisher-resume-1207/README.md)
- Give the yolo notebook image publisher 2 hours for each upload attempt. The cuda13 base has
  one 3.1 GB layer, and a retry uploads a partial layer again from its start. On December 7 the
  first build uploaded 2.35 GB of that layer in its 30-minute attempt, and the retry started
  again at 0.84 MB/s. The resume fix for all publisher Jobs is a Priority task.
  [Publish log](tmp/tasks/yolo/cuda13-step4-1207/build-jupyterhub-run1-image-publish.log)

- Finish the move of the failure-logging wrapper to one runtime pin, `ihv-failure-runtime`
  `9e6df983`. From 02:00 to 05:09 UTC on December 7, the eight remaining restart senders passed
  their first runs on it with clean logs. All 38 references and both MCP restart senders use
  this pin since December 5.
  [December 7 runs](tmp/tasks/dev/waits-check-1207/README.md#first-runs-on-runtime-9e6df983)

- Move the YOLO26 shims and the JupyterHub YOLO profile to Ultralytics 8.4.228
  (`cvat-yolo26-shim@sha256:f62cf43b` and `yolo-jupyterhub@sha256:6a86ac8a`). The shims pass
  the 8.4.121 `nms`, `iou`, `max_det`, and `retina_masks` values, because later releases
  changed those defaults. On task `13` the semantic detector returned the same 76 shapes as
  8.4.104, with IoU 1.0 for every label. The CVAT check passed, and both detectors are parked
  again. No instance checkpoint is promoted, so the instance detector has no canary yet.
  [Step 3 evidence](tmp/tasks/yolo/ultralytics-step3-1207/README.md)

- Move the SAM3 shim to Python 3.14.10, torch 2.15.0 with CUDA 13.2, torchvision 0.29.2, and
  transformers 5.26.0 (`cvat-sam3-shim@sha256:1a35292d`). On task `13` its 317 canary masks
  match the old image with a mean IoU of at least 0.9995. The shape counts and top scores did
  not change, and the image still supports `sm_75` GPUs. The CVAT check passed with SAM3
  running, and SAM3 is parked again.
  [Step 2 evidence](tmp/tasks/yolo/sam3-step2-1207/README.md)

- Make the YOLO26 shims' model-sync init containers name a missing `best.pt` or `model.json`
  and the S3 prefix they synced. On December 7 the instance shim's init container exited 1 with
  an empty log, because no instance checkpoint is staged yet.

- Make the CVAT image build wait as long as its Job deadline (4 hours by default), not 60
  minutes. On December 7 the SAM3 build Job was still publishing when the 60-minute wait ended,
  so the script reported a failure and printed no digest. A failed Job still ends the wait
  early.

- Pin the `cvat/server` and `cvat/ui` 2.84.0 bases by digest, and add a test that keeps each
  CVAT base FROM line on a digest. Docker Hub last pushed both tags on November 24, before the
  December 7 builds, so the pins match the bases of the live images.
  [Digest evidence](tmp/tasks/yolo/cvat-284-1207/base-digests.md)

- Move the SAM3 mirror Job to Python 3.14.10 and `huggingface-hub` 2.6.0. The 2.6.0 client
  keeps `snapshot_download` and the file digests from `model_info`, and it resolves the pinned
  `facebook/sam3` revision. The S3 mirror already holds that revision, so the Job did not run.

- Upgrade CVAT from 2.73.0 to 2.84.0 (Helm revision 42) after a fresh coordinated East backup.
  The migrations left 0 unapplied, and the API server now avoids the `core-services` hosts.
  Tasks `13` and `41` kept their annotation digests. Export, import, YOLO26 inference, SAM3
  click and text prompts, and native polygon review all passed. Acceptance task `42` stays
  until the user approves its deletion.
  [Acceptance](yolo/TRIALS.md#cvat-2840-acceptance-december-7)

- Raise the CVAT coordinated backup's cloud byte limit from 2 GiB to 8 GiB and its Job deadline
  from 20 minutes to one hour. CVAT task `41` added 178 raw fisheye PNGs (3.31 GB) to the 1.27
  GB that the December 6 run verified in 8 minutes. A manual run on December 7 then failed the
  total-byte check. The rebuilt image (`ihv-alert-audit-backup@sha256:6c65339c`) then verified
  4,581,444,387 bytes in 515 objects in 15.5 minutes.
  [Failed run](tmp/tasks/yolo/cvat-284-1207/backup.log) ·
  [Passing run](tmp/tasks/yolo/cvat-284-1207/backup-2.log)

- Prepare the CVAT 2.84.0 upgrade. The chart, server, UI base, UI source, `cvat-cli`, and the
  launcher's CLI now pin 2.84.0, and a new test keeps them on one release. The SAM3 text-prompt
  patch now targets `submitInteraction`, which CVAT 2.81.0 added. The import autoscaler also
  counts `rq:scheduled:import`, where CVAT 2.77.0 and later keep import retries. Candidate
  server, frontend, and launcher images are built and pinned. The 19 migrations passed on a
  throwaway copy of the live database, with unchanged counts. The production rollout follows a
  fresh coordinated backup. [Step 1 evidence](tmp/tasks/yolo/cvat-284-1207/README.md)

- Finish the SAM3 text-prompt browser checks in CVAT job `7`. Click-only mode, preview
  cancellation, native polygon conversion, and the return of local tool settings all passed.
  Task `13` kept its 373 saved shapes, and SAM3 is back at zero replicas.
  [Browser checks](yolo/TRIALS.md#sam3-text-prompts-december-7)

- Keep the CVAT API server off the `core-services` excluded hosts in `cvat-values.yaml`, as
  ClickHouse already is. The restarted server landed on `fiona8-1`, which rebooted six times
  from November 29 to December 2. The change deploys with the next CVAT Helm upgrade, so it
  causes no extra restart now.

- Keep `map-dagster-artifacts-east` off `ucm-fiona01`. Its December 6 copy failed when that
  node went NotReady, and the node already has an exclusion entry for 387 not-Ready minutes in
  seven days.
  [First runs](tmp/tasks/dev/waits-check-1206/README.md#first-runs-on-runtime-9e6df983)

- Wrap the East mirror writer with the failure-logging wrapper from its image. A probe on
  `ihv-s3-mirror` `a956b80b` uploaded the log of a failed command and of a SIGTERM, and the
  command saw no S3 keys. The writer and reader pin that digest, and the reader keeps no
  credentials. A script patches the live writer between the December 6 and December 7 runs.
  [Wrapper in the writer](tmp/tasks/dev/s3-mirror-wrapper-1207/README.md)

- Restart `cvat-backend-server` with the user's approval. The rollout took 1 minute 40 seconds,
  and the new server reads and writes its data folder. CVAT task `41` now holds the 178 i360
  raw-fisheye seed frames in 3 jobs, ready for labels.
  [Restart](tmp/tasks/yolo/cvat-node-mount-1205/README.md#restart-on-december-7)

- Check the waits due on December 6. The East run reached `reused-proofs` and matched 3 more
  batches with 0 differences. `qdrant-snapshot-east`, `jhub-proxy-restart`, and
  `ihv-s3-to-cephfs-nightly` passed on runtime `9e6df983`. `map-dagster-artifacts-east` failed
  when its node went NotReady. 15 RBD placement groups stay degraded.
  [Due waits](tmp/tasks/dev/waits-check-1206/README.md)

- Bake the failure-logging wrapper into the `s3-mirror` image, as the user chose on December 6.
  The build packs a wrapper-only `failure-logging.pyz` into `/opt/ihv` and runs it once. The
  East writer can then save a failed log with no init container, so the round launcher guard
  stays as it is. The context test checks that the archive holds only wrapper modules.

- Match the native build idle-check test to the filtered reads from `8bf1929d`. Its fake
  `kubectl` now accepts the Job read that skips succeeded Jobs and the Pod read that returns
  only live Pods. All 649 `tests/dev` tests pass.

- Add optional directional coverage checks to the COLMAP camera screen. On the compact B North
  i360 patch, direct support recovers 20 right-facing views. The training hold remains because
  three of six independent right-facing views pass.
  [Native qualification](tmp/tasks/splat/bnorth-compact-input-qualification-20261205/)

- Run the I360 fisheye frame sampler with node-local scratch instead of a shared Ceph claim,
  and verify its output. All 178 PNGs of stream 0 are 3840-by-3840 RGB, numbered without a gap,
  and pass a PIL check. The manifest value `raw-dual-fisheye` is inaccurate, because each PNG
  shows one lens. The manifest test now pins the emptyDir scratch, and three unreachable
  cleanup commands are gone. [Run record](tmp/tasks/yolo/i360-sampler-1205/README.md)

## 2026-12-05

- Finish the CPU comparison of frozen YOLO detections and SAM3 text prompts on all 24 IHV
  frames, then review every overlay. Only 3 of 31 YOLO trunk boxes match a SAM3 mask. All three
  YOLO cluster boxes are false positives, and most of the 49 SAM3 cluster masks sit on visible
  fruit. [Overlay review](tmp/tasks/yolo/sam3-review-1205/README.md)

- Run the production boundary review on all 159 public derived rasters. All 57 survey-area
  products pass. Of the other 102, 57 pass and 45 fail the 99% gate, and 42 of those have no
  quality hold. Most come from flights that covered only part of a block.
  [Audit](tmp/tasks/map/derived-raster-audit-1205/README.md)

- Trace the August 7 B-North extreme sparse points through each bundle step of a checkpoint
  rerun. The rerun split into 13 components, and none of the 72 points became extreme. 36 of
  them entered at ground level with 15° ray angles, so the extreme points come from the
  original shot poses. [Bundle trace](tmp/tasks/map/aug7-bundle-trace-1205/README.md)

- Count every pixel of the private July 24 Ca–Cc orthophoto inside each block. Ca has 96.55%
  valid pixels, Cb 94.76%, and Cc 94.63%, so all three fail the 99% gate. A northern gap belt
  holds 69% of the invalid area and contains 9 of the 18 omitted shots. The other gaps are edge
  notches. [Pixel count](tmp/tasks/map/july24-cacc-pixels-1205/README.md)

- Qualify discovery's detection of incomplete captures, continuations, and restarted attempts
  against the July 13 and March 26 checks. Discovery held each case for a selection and
  admitted no partial capture as a complete area.
  [Selections](tmp/tasks/map/source-selection-1205/README.md)

- Write CVAT YOLO datasets through a staging folder. Both exporters give the folder the dataset
  name only after both exports and the manifest succeed, so a failed export leaves no partial
  dataset.

- Let the API server filter the native build idle check. It reads only Jobs that have not
  succeeded and only live Pods, and a live Pod of a succeeded build Job still blocks. The reads
  fall from 54 MB of Jobs and 60 MB of Pods to 6.6 MB, and the live check takes 2.2 seconds.
  [Timeout](tmp/tasks/dev/image-build-inventory-1205/README.md)

- Propose source selections for the held July 13 and March 26 captures. July 13 Big 2 is a
  continuation of two flights, and Big 3 is a restart that one flight covers in full. Both
  proposals pass the gate. March 26 is one Big 3 + Big 4 route flown twice, and the second
  attempt has a blur run. [Selections](tmp/tasks/map/source-selection-1205/README.md)

- Hold two copies of one capture as absent, not as an identity conflict, when neither copy has
  native images. The June 26 Ca–Cc captures hold only video, so they need no source selection.
  [Comparison](tmp/tasks/map/june26-copies-1205/README.md)

- Recheck the CVAT, YOLO, and SAM stable releases for the planned upgrade. The proposed targets
  are CVAT 2.84.0, Ultralytics 8.4.227, and torch 2.15.0 with transformers 5.26.0 for the SAM3
  shim. SAM 3.1 stays a separate video trial. The upgrade waits for the user's choice of
  versions. [Version research](tmp/tasks/yolo/stack-versions-1205/README.md)

- Add a CVAT instance-mask exporter for YOLO segmentation training. Each accepted CVAT mask
  becomes one polygon under a versioned label profile. A mask with separate parts, no pixels,
  or a one-pixel width stops the conversion, and the manifest counts filled holes. A draft
  instance profile holds the detector's five instance labels. The semantic and instance
  exporters now share one reader that checks the CVAT export.

- Let the CVAT semantic exporter use a versioned label profile. `--labels` selects a profile in
  `yolo/config`, so the four-label seed tasks can be exported. The manifest records the profile
  path and SHA-256, and the default stays the 11-label profile.

- Add the approved source capture path to each Big survey product. An ODM product now keeps the
  path of its source selection, and a derived raster shows it in public STAC as
  `ihv:capture_path`. Its item geometry stays the raster outline, and source sets do not show
  the property. A one-time Job added the paths to the 57 live products, and the replica and
  public STAC readback passed for all 57. Dagster now runs image `da3cd9d9`.
  [Record](tmp/tasks/map/capture-paths-1205/README.md)

- Publish the June 8 Big 2 map product, the last of the 31 initial Big products. The approved
  retry processor ran ODM for 3.6 hours and uploaded 299 GiB. The COG and map readback steps
  passed, and the product completed at 14:54 UTC. Through the public map host, the tile gave
  the recorded PNG bytes, the 7.8 GB COG answered, and STAC listed the product once. All 57
  journal products are now complete.
  [Product](tmp/tasks/dev/june8-big2-retry-20261205/README.md#product)

- Read the COLMAP GPU mapper output through a pipe instead of a named FIFO. On macOS the FIFO
  open could fail or wait forever when the mapper stopped before the reader woke, so the stage
  could miss a CPU fallback or hang. The helper tests now need bash 4.4 or later and stop each
  shell after 60 seconds. [Failure and fix](tmp/tasks/dev/colmap-fifo-eintr-1205/README.md)

- Speed up each writer comparison on the East mirror. Without a file list, `rclone checksum`
  opened every directory under the East claim in each batch, and one unreadable directory
  outside the batch failed the comparison. The writer now lists only the directories of the
  batch paths and uses 32 checkers. On the writer node, 32 checkers read East 1.4 to 2 times
  faster than 8, and rclone used less than 123 MiB. The East readback keeps its walk and 8
  checkers. [Probe](tmp/tasks/dev/east-checker-probe-1205/README.md)

- Create only the missing destination directories in each mirror proof batch. The writer called
  `mkdir` on all 40,879 East directories in each batch. On December 5 batch 1 waited 41 minutes
  on East metadata with almost no CPU. The writer now keeps the directory list from its
  start-up destination walk. Tests cover the serial and parallel walks and the failure for a
  file at a source directory path.
  [Directory gap](tmp/tasks/dev/east-natural-copy-1205/README.md#batch-1-directory-gap)

- Qualify the bounded XMP reader on scheduled metadata Job `555e749d`. The Job ran the module
  from deployed image `1012e1ef`. Its metadata matched the November 26 native control on the
  same 3,728 images. Four reports are byte-identical, and the image cache differs only in entry
  order. The dataset stage loaded all images in 58 seconds and read at most 0.67 GB from disk.
  A full read of each image is 37.7 GB.
  [Qualification](tmp/tasks/dev/june8-big2-retry-20261205/README.md#xmp-reader-qualification)

- Finish the move to failure runtime `9e6df983`. The natural sorter run at 09:00 UTC passed in
  78 seconds and reused all 99 sets. The install script then moved the sorter at 09:01 UTC.
  Server diffs of all 34 consumers were then empty. The first runs of the restart senders and
  one daily copy come on December 6 and 7.
  [Group 5](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md#group-5-and-final-diffs)

- Run the East alert-audit mirror on the same archive image as West. A failover makes it the
  writer, and it had no archive tools on Alpine PostgreSQL 18.6. It restarted at 08:57 UTC, was
  down about 30 seconds, and streams again on PostgreSQL 18.7. A test now requires the same
  image and data owner in both manifests.
  [East mirror](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#east-mirror-on-the-archive-image)

- Admit the approved June 8 Big 2 processor. Metadata Job `555e749d` read all 3,728 images, and
  the user approved the retry. The deployed code queued it after a server dry run of the
  processor. A guarded write between scheduled ticks added the queued entry to the survey
  journal. The 08:50 UTC tick created processor `…-big-d70c2349` (UID `333da5e1`) at 08:53 UTC
  on a West node, and the journal shows `local_odm_submitted`.
  [Retry](tmp/tasks/dev/june8-big2-retry-20261205/README.md)

- Archive WAL from the West alert-audit database, and prove a restore from the archive. CI
  published `ihv-alert-audit-postgres`, and tag `18.7-ihv.1` names its digest, because
  CloudNativePG reads the PostgreSQL version from the tag. The cluster moved to that image at
  08:42 UTC with archiving and no retention policy, and the database was down for about 3
  minutes. The first base backup completed at 08:48 UTC. Drill cluster
  `ihv-alert-audit-wal-drill-east` recovered in East and matched the West rows at 08:47 UTC.
  `IHVAlertAuditWALArchiveFailing` now fires only while the newest archive attempt failed, so a
  three-minute S3 outage that recovers does not page. The cluster manifest matches live.
  [Repeat](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#repeat-on-december-5-with-the-uid-70-image)

- Move the InfluxDB standby to West storage and West nodes. The standby stopped at 08:07:51
  UTC, a copy Job moved its 730 MB data directory to claim `influxdb-standby-west-data` and
  matched all 2,839 files, and the standby was ready at about 08:24:50 UTC. The registry now
  keeps the standby patch off `core-services` hosts. The public API and the read proxy use the
  standby again, and the stop window has the same 1,101 typed rows on the primary and the
  standby. The one-hour compare to 09:24 UTC was also exact, with 4,954 rows on both sides. The
  old south-east claim stays until the user approves its deletion.
  [Move](tmp/tasks/dev/influx-standby-west-1202-Mf6tRw2d/prep/README.md#move-on-december-5)

- Watch WAL archiving on the West alert-audit database, and add an archive image for it. The
  metrics now keep the archiver series, and critical alert `IHVAlertAuditWALArchiveFailing`
  fires after ten minutes of archive failures, long before the WAL volume fills. The first
  trial at 07:36 UTC archived WAL, but the CloudNativePG image had no account for UID 70, which
  owns the data, so the cluster went back to its Alpine image at 07:57 UTC. New image
  `ihv-alert-audit-postgres` gives `postgres` that UID and GID, and a local build passed a peer
  authentication check.
  [Trial and image](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-trial-prep/README.md#uid-70-image)

- Serve the Sensor Data notebooks from image `f4a5977e`. The export notebook now explains
  `include_depth=True`, which adds `depth_cm`, the installed probe depth at each reading. The
  image also carries the matric parser fix for local decoding. JupyterHub release 51 went live
  at 08:00 UTC, and a check Pod found the option in the notebook and the client.
  [Deploy check](tmp/tasks/sensors/probe-depth-history-1204/README.md#notebook-image)

- Keep the minute alert senders off `k8s-haosu-07` and `k8s-haosu-03`. On December 5, fifteen
  runs of the two archive dead-man checks and the email bridge failed by deadline. Their image
  pulls or container creation waited minutes on a few nodes, and consecutive runs landed on the
  same node. The critical stale alerts then fired. The node registry now excludes both nodes
  from the dead-man, bridge, and digest CronJobs until a review on December 11. The four live
  CronJobs changed at 07:20 UTC, and the next runs passed.
  [Failures and apply](tmp/tasks/dev/haosu07-deadlines-1204/README.md#december-5-sender-exclusion)

- Finish the alert digest deploy. The bridge and the digest run on runtime `9e6df983`, with the
  Slack retry and the first-window fix. The 07:00 UTC digest covered 92 warning series, emailed
  the user's three addresses, and moved its window to 07:00 UTC.
  [Later runs](tmp/tasks/dev/runtime-batch-qualify-1204/move/README.md#later-runs)

- Add interval summaries to the public sensor API at `/anonymous/v1/summaries`. For each alias
  and interval, it returns the count, mean, minimum, maximum, first and last times, and last
  value. ATMOS and matric frames are decoded first. A 31-day ATMOS window now returns all
  88,759 readings as 744 hourly intervals in 5.5 seconds. A standby reply that ends early now
  returns 502 on both routes, not a short page. Image `78648cf0` went live at 06:42 UTC.
  [Live check](tmp/tasks/dev/map-chart-summaries/README.md)

- Load the map sensor chart from interval summaries. A 31-day ATMOS window now shows all 88,759
  readings from one read, with no partial-history warning. A coarser interval merges the loaded
  intervals without a new read. A finer interval reads again. A chart with more than 20,000
  intervals asks for a longer interval and makes no read. Map colors merge the daily intervals
  of each alias. Image `72c2f3cc` went live at 06:49 UTC.
  [Live check](tmp/tasks/dev/map-chart-summaries/README.md#frontend-deploy-december-5)

- Load the soil probe depths into the live map catalog. The table
  `gis.map_catalog_probe_depths` now holds 24 probes on 12 devices at 45.72 cm, each with an
  audit row. [Load](tmp/tasks/sensors/probe-depth-history-1204/README.md#live-load)

- Keep matric readings below 10 °C from SDI-12-LS-US915-1 (P) and -2 (Cc). Their firmware 1.2.0
  sends a 10-character frame that keeps its CR before a legacy checksum, and the parser
  rejected it. The public API now accepts that frame after the checksum passes. From 12:07 to
  18:26 UTC on December 4, P went from no readings to 75 readings of 9.1 to 9.9 °C.
  [Evidence](tmp/tasks/sensors/matric-below-10c-1205/README.md)

- Verify the sensor charts and overlays with real readings. Identity, units, aggregation, stale
  flags, mobile layout, keyboard close, loading and error states, and query volume passed. A
  partial history warning now names the time of the newest loaded reading, because the API
  returns the oldest readings first. Table headers on a narrow screen now break only between
  words. [Evidence](tmp/tasks/map/sensor-verify-1205/README.md)

- Continue the B North i360 corridor splat to 4,000 steps. The export keeps zero visible high
  centers and reduces sky-edge opacity. Fine-texture retention falls.
  [Comparison](splat/SKY_MASK_TRIALS.md#corridor-continuation-to-4000-steps)

## 2026-12-04

- Open sensor history from the map. A click on a sensor marker opens the chart for all linked
  devices at that point. While **Color by** shades the vineyard blocks, a click on a block
  opens the chart for its sensors. While the map colors by a reading, the chart loads the map
  measurement and window at once. A load of the window that the map shows keeps the map on the
  last 24 hours. [Live check](tmp/tasks/map/sensor-overlay-live-1204/README.md)

- Share the charted sensors and the color scale between the sensor history chart and the map. A
  ring in its chart line color marks each charted device on the map until **Clear the rings**.
  When the map colors the loaded window, the chart shows the map legend and each device's map
  value and marker color. [Live check](tmp/tasks/map/sensor-overlay-live-1204/README.md)

- Close the InfluxDB full-restore question for July 27 to August 3. Damaged live field metadata
  hid 89,013 rows that the TSM files still held, and the restore was correct. The October 4
  repair fixed production. Live counts now match the September restore exactly.
  [Check](tmp/tasks/sensors/influx-restore-fidelity-1204/README.md)

- Share the measurement, time window, and statistic between the sensor history chart and the
  map overlay. The chart opens with the map settings. Each load, and each statistic change
  after a load, moves the map to the chart settings. The map keeps **Latest reading**, and the
  overlay panel shows a fixed window with a link back to the last 24 hours.
  `map/frontend/src/sensorView.ts` holds the rules.
  [Live check](tmp/tasks/map/sensor-overlay-live-1204/)

- Publish the P July 24 i360 ground reference at the lane crossing. Train with 128 views and
  check 16 held-out views. The drone alignment still needs independent horizontal landmarks.
  [P crossing preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossingground2k)

- Publish the adjacent B North walk with the DA3 0.90 sky cutoff. It keeps more of the
  protected skyline than DA3 0.50 and leaves more sky opacity on the same 52 held-out views.
  [Matched mask results](splat/SKY_MASK_TRIALS.md#adjacent-walk-transfer)

- Check the map layer controls and the overlay legend live. Each layer has a visibility toggle
  and opacity. The soil matric temperature legend keeps its 10.7–12.9 °C scale with 41, 32, or
  0 sensors selected. Labels and markers draw above imagery and block shading.

- Skip absent imagery layers when the map applies imagery visibility and opacity. A basemap
  switch removes them until the new style loads, and one switch logged 300 console errors.
  `applyCatalogRasterState` in `mapCatalogRaster.ts` now holds this rule.

- Publish the 2k DA3 and PaGeR splats for the adjacent B North i360 walk. Compare the same 52
  held-out views. DA3 clears more sky, while PaGeR keeps more of the protected skyline.
  [Matched mask results](splat/SKY_MASK_TRIALS.md#adjacent-walk-transfer)

- Publish the B North July 13 northbound drone control and the terrain-aligned two-pass
  preview. Each pass trains for 4,000 steps. A terrain-derived elevation shift reduces the
  median surface separation from 2.55 m to 0.34 m in the local overlap.
  [Terrain-aligned passes](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronecorrectedpair4k)

- Deploy map frontend image `5383580975e9` from CI job 204702. Colored sensor markers now draw
  above gray markers at the same position, and the basemap turns gray while **Color by** shows
  readings. The live check passed for both.

- Set the East mirror CronJob to image `09bf1032`, which reuses file proofs, for its 10:13 UTC
  run on December 5. The early East copy ended at its 20-hour deadline at 23:23:54 UTC, as
  chosen. It kept its copied files without a receipt. It waited on I/O for its last 31 minutes.
  [Early copy end](tmp/tasks/dev/east-early-copy-1204/README.md#end)

- Deploy public API image `70c7ca17` with `include_depth=true`. Readings exports now request
  `depth_cm` from the API and no longer read the depth file, so each reading has one depth
  source. `depth_cm` now follows the quality columns. A live one-hour soil export gave 45.72 cm
  on all 628 soil and matric readings.

- Add the `gis.map_catalog_probe_depths` catalog table and the `load-probe-depths` loader. The
  loader inserts new depth changes and updates changed depths, with one audit row per write. It
  never deletes a row, and a table lock lets only one load run at a time.
  `python3 -m sensors.influxdb.probe_depth_record record` adds a redeployment to
  `sensors/data/probe_depths.json`. It validates the whole file first and keeps the key order
  and file mode. The full schema plan passed in a throwaway Pod with the live catalog image
  (PostGIS 3.6.4, PostgreSQL 18.6). The Dagster image now holds the depth module and file. See
  [Probe Depth History](map/SCHEMA.md#probe-depth-history).

- Add `include_depth=true` to the public readings API. Each soil and matric reading of a
  recorded probe then carries `depth_cm` at its observation time, and other readings carry
  `null`. The flag is opt-in, so older clients keep their strict field checks. The Python
  client takes `include_depth=True`, and the API image now holds the probe depth record.

- Record the installed depth of the 24 soil probes in `sensors/data/probe_depths.json`, each at
  the assigned 18 in (45.72 cm). A depth change applies from its UTC time until the next
  change, so one probe's depth periods cannot overlap. `sensors/influxdb/probe_depths.py`
  answers the depth at an observation time. Single probes use channel 0.

- Add `depth_cm` to the readings export and the snapshot CSV. Each soil and matric reading of a
  recorded probe gets the depth in effect at its observation time. Other readings have no
  depth. `ProbeDepths.reading_depth_cm` holds this rule, so the public API can use it next.

- Turn the map basemap gray while **Color by** shows readings. The raster basemap draws
  vineyard land use green, and that green showed through the faded blocks without readings.
  Without an overlay, the basemap keeps its colors.
  [Map guide](map/WEBAPP.md#boundaries-and-sensors)

- Deploy CVAT semantic launcher image `sha256:5a8ad901…` (`6cc63578`), so **Run a new pass** is
  live. No semantic run was active. The image keeps the qualified worker checksum `c3e6c97e…`,
  and the profile ConfigMap is unchanged. `/healthz` returns 200.
  [Launcher guide](yolo/README.md#semantic-launcher-source-ownership)

- Publish the separate B North i360 walk from 798–834 seconds as the SegFormer sky-mask
  reference. The fixed-camera run uses 144 physical positions, 496 training views, and 52
  held-out views.
  [Adjacent walk](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjsegformer2k)

- Add the B North July 13 southbound drone control to the standalone viewer. Train the
  fixed-calibration straight leg for 4,000 steps from 20 training views and check three
  held-out views. Use the control to review the two ground layers and perimeter artifacts.
  [Southbound preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronesouth4k)

- Turn the splat camera in place on left-drag or one-finger drag. Scroll to move along the new
  viewing direction. [Viewer controls](splat/review/README.md#camera-and-panel-state)

- Draw a colored sensor marker above a gray marker at the same position. Each live SDI-12 node
  shares its position with a later SE01 node, so **Color by** hid all four colored markers.
  [Map guide](map/WEBAPP.md#boundaries-and-sensors)

- Deploy map frontend image `sha256:cc7e94dc…` from CI job 204528 (`2338c3ef`). Sensor history
  reads labels from `/anonymous/v1/sensors`. **Compare with**, **Color by** block shading, and
  the block table pass a live check against the public API.

- Deploy public API image `sha256:ac5efa52…` from CI job 204460 (`c90d00b8`), so
  `/anonymous/v1/sensors` serves 26 aliases with display fields only. Its aliases and fields
  match the metadata readings of the last 24 hours for matric potential, ATMOS temperature, and
  UV-A. PurpleAir has no inventory entry in either path.
  [API guide](sensors/influxdb/public_api/README.md)

- List each shaded vineyard block in the **Color by** panel with its value, unit, and the
  number of its devices that have readings. The table gives a text equivalent of the block
  colors. [Map guide](map/WEBAPP.md#boundaries-and-sensors)

- Use the overview scale for lateral pan even near the orbit point. Slow scrolls make small
  moves, and fast scrolls move the camera farther. [Viewer controls](splat/review/README.md)

- Show the export time in the Splat date column as `HH:mm` in Pacific Time.
  [Viewer table](splat/review/README.md)

- Shade vineyard blocks by the marker overlay. Each block shows the lowest minimum, the highest
  maximum, or the mean of its colored devices on the marker scale. Each device counts once. A
  block without a reading turns faint gray. A node and its probe markers share one device name,
  so they share one color. [Map guide](map/WEBAPP.md#boundaries-and-sensors)

- Color the map sensor markers by a public reading. **Color by** loads the last 24 hours of one
  measurement and colors each marker by its latest reading, mean, minimum, or maximum. Five
  viridis stops span the values of all map sensors, and a legend shows them with the unit. A
  marker stays gray without a reading, or when more than one device uses its name. A partial
  window shows no colors, because the API returns the oldest readings first. The chart and the
  overlay share one history client. [Map guide](map/WEBAPP.md#boundaries-and-sensors)

- Close the static InfluxDB `device_meta` proposal without a write. No Flux dashboard reads
  InfluxDB, the export tool joins the device map in Python, and the public API joins inventory
  fields at read time. Mark field-blocked sensor tasks as skip or wait with their blockers.
  [Sensor tracker](sensors/TODO.md#analysis-and-dashboards)

- Overlay an earlier window in the map sensor history. **Compare with** loads the same
  measurement 1, 7, or 28 days earlier, with the same length and interval. Dashed lines in the
  same colors show it on the loaded window's times, and a second table summarizes it. A failed
  earlier load keeps the loaded chart. [Map guide](map/WEBAPP.md#sensor-history)

- Retire the EM300-DI from repository tooling and maintained guides. The user confirms no
  current or future deployment at IHV. Remove its audit, profile synchronizer, pinned decoder
  and their tests and fixtures. Remove its forced full-history window from the fleet backfill.
  The shared sensor-inventory policy now excludes its name and DevEUI from GIS, map catalog,
  device-map, ThingsBoard sync and device-health dashboard generation. The fleet guides no
  longer list it as a fleet device. They label its August 2026 evidence historical. The
  checked-in device map, GIS sheet and device-health dashboard still list it until their next
  live regeneration. Live registrations are unchanged.
  [Historical record](sensors/CHIRPSTACK.md#historical-em300-di-record)

- Add `/anonymous/v1/sensors` to the public sensor API. It lists each inventory alias once with
  its device name, block, and label, the same values that `include_metadata=true` adds to
  readings. It omits DevEUIs, descriptions, and locations. The list comes from the deployed
  inventory and needs no standby query. The map sensor history reads it once and requests
  readings without metadata, so a full page drops from about 2.5 MB to about 0.7 MB. The page
  size bound returns to 2 MiB.
  [Public API contract](sensors/influxdb/public_api/README.md#sensor-list)

- Move the Splat camera and orbit target together with scroll, middle-drag, and pinch. Forward
  and backward travel can continue past the original orbit target.
  [Viewer controls](splat/review/README.md#camera-and-panel-state)

- Scroll the standalone Splat catalog to the active row on opening or reloading a splat. The
  row appears on load even when a saved filter would hide it.
  [Viewer behavior](splat/review/README.md)

- Add **Run a new pass** to the dense SAM3 video launcher. After a run finishes, it starts a
  separate run when the model, runtime, image, or profile revision changed. If the revision is
  unchanged, it reopens the finished run. It never starts while the selection has an active
  run. A normal repeat launch still reopens the existing run.
  [Launcher behavior](yolo/ARCHITECTURE.md#dense-video-workflow)

- Open public sensor history from the map. A history button beside each sensor and sensor group
  opens the panel and selects only the aliases of those map sensors. The browser reads the
  approved inventory fields with `include_metadata=true` and keeps only the device name, block,
  and label. Each alias now shows its inventory label. A page may now use up to 4 MiB, because
  metadata raises a full page to about 2.5 MB. [Map guide](map/WEBAPP.md#sensor-history)

- Repair 36 broken record links in the root, map, and sensors TODO documents. Twenty-two links
  point to records that a 2026-10-17 cleanup removed. They now use GitLab permalinks at
  `8e4bf64b`. Three sensors links now resolve from the `sensors/` folder. Eleven links point to
  local records that were not kept, and their items now say so. Mark the June 8 Big 2 processor
  approval as waiting. Kubernetes removed its metadata Job after the December 3 TTL, so a new
  metadata run must complete first.

- Train and publish raw, strict-threshold, and guarded PaGeR sky-mask splats on the matched B
  North i360 patch. Reuse the 19 held-out views to compare all seven PaGeR and DA3 splats.
  Record the prewarmed GPU inference settings and canopy trade-offs.
  [PaGeR results](splat/SKY_MASK_TRIALS.md#pager-results)

- Publish a DA3 sky mask trial at a 0.90 cutoff on the matched B North i360 patch. It preserves
  more of the protected skyline than 0.50. Sky-edge opacity remains below the earlier verified
  mask. [Held-out comparison](splat/SKY_MASK_TRIALS.md#depth-anything-3-results)

- Add block and source filters, browser-local visibility, generation details, and persistent
  public comments to the standalone Splat viewer. Verify public range reads for all 59 catalog
  entries, including the published P drone composition and three new i360 Depth Anything
  experiments. Record the drone and i360 recipes and the 19-view sky-mask comparison.
  [Viewer](splat/review/README.md) · [Recipes](splat/RECIPES.md) ·
  [Results](splat/SKY_MASK_TRIALS.md)

- Repeat the registry token and digest lookup of the image publish job after a network error. A
  DNS lookup failure (`EAI_AGAIN`) failed the `dagster` job of pipeline 95971 and the
  `operations` job of pipeline 96048 on December 4. `registry_digest` now waits 5, 10, and 20
  seconds between four attempts when a request gets no HTTP status. An HTTP status is an answer
  from the registry, so it still fails at once, and a manifest 404 still means an absent image.
- Pin the `s3-mirror` image `sha256:09bf1032…` from CI job 203852 (`7f5fbb81`) on the East
  writer and reader manifests. A smoke Job on this image copied two files three times. The
  second run reused both proofs and read no file contents. After one file changed, the third
  run read only that file, and the independent verify passed. The Pacific manifests keep the
  earlier image, because the live Pacific schedule stays suspended with it.
- Let the shared-media mirror reuse verified file proofs. Each run read all 8.9 TB on West and
  then on East, about 38 hours, so no run could pass its 20-hour deadline. The worker now keeps
  each proof in `.ihv-mirror/proofs.jsonl` with the source and destination file identities
  (size, mtime, ctime, and inode). A later run reuses a proof only while both identities stay
  the same. Without a verification relay, the worker checks each pass in batches of 512 GiB. It
  adds the proofs after each batch, so a run that stops at its deadline keeps its finished
  batches. A damaged line ends the store and keeps the proofs before it. The independent reader
  still reads every destination file. Two relay tests now change their source files first,
  because an unchanged second run no longer reads any file. A `_stage` helper replaces six
  progress prints, and the worker went from 806 to 767 lines.
  [Rate and projection](tmp/tasks/dev/east-early-copy-1204/README.md)
- Put the Splat scene runner under the shared failure runtime pin. Its submission archive init
  container still pinned `6336a086`, because the runtime updater did not read `splat/k8s/jobs`.
  The updater now reads that folder and counts 38 references, and the template pins `e445cdde`.
  A fixture on the runner image showed that a rejected child Job submission keeps its exit code
  and archives four files with the `e445cdde` package. A new test fails when a tracked manifest
  that names the runtime is outside the updater's folders.
  [Probe and change](tmp/tasks/dev/splat-runner-pin-1204/README.md)

- Split the two alert modules that were over 500 lines. Behavior is unchanged.
  - `k8s.failure_logging.k8s_failure_alert_monitor` holds the four helpers that Python monitors
    use with the sender. They set the file-backed environment, parse the delivery-validation
    flag, write the JSON diagnostics file, and send the isolated validation pair. The sender
    went from 519 to 370 lines.
  - `k8s.monitoring.prometheus_alert_poll_state` holds the bridge's query-failure streak and
    recovery confirmations behind `record_fetch_failure`, `clear_fetch_failures`, and
    `confirmed_recoveries`. The bridge went from 521 to 426 lines.
  - Both modules are in the runtime asset list, so the next `ihv-failure-runtime` image carries
    them.

- Run the sorter child from its own image folder. The first natural run of the sorter template,
  at 09:00 UTC on December 4, failed at import. The container works in `/scripts`, and the
  failure runtime marks `common` as a regular package there, so Python ignored the image's
  `common`. The child in both sorter templates now sets `PYTHONPATH=/work/repo` and changes to
  `/work/repo`. Two guarded patches changed the live CronJob, and a manual Job passed at 11:22
  UTC with 99 sets. A new test runs each template's preamble against a fake runtime built from
  the runtime Dockerfile.
  [Failure and fix](tmp/tasks/dev/sorter-template-qualify-1203/README.md#first-natural-run-on-the-template-december-4)

- Send immediate Prometheus alert messages only for critical alerts. All other IHV alerts go to
  one email and one Slack digest at 03, 07, 11, 15, 19, and 23 o'clock Pacific. Failure capture
  still archives failed Jobs of every severity to S3.
  - `k8s.monitoring.prometheus_alert_routing` holds the rule. Its first bridge poll clears
    warning records from before the rule and sends no recovery message for them. A failed or
    empty rule read delays that step and every recovery to the next poll.
  - Only critical terminal Job failures enter the pending delivery queue. The bridge drops a
    queued warning entry, so no warning entry stays in the queue.
  - The new `ihv-prometheus-alert-digest` CronJob reads the warning history with `query_range`.
    It covers the time since the last delivered digest, up to 24 hours. For each series it
    shows the target, the rule summary, the first start, the last end, the firing windows, and
    the firing minutes. It also counts the critical alerts that fire at run time.
  - The digest email goes through the audited path with the kind `digest`. The covered time is
    stored with the accepted email, so a failed email sends the same window again. Quiet probe
    settings send nothing.
  - The CronJob rules add the digest to the run-failed and near-deadline alerts and give it a
    10-hour last-success limit. The new code needs a new `ihv-failure-runtime` image.

- Keep both regional S3 copy CronJobs off the 9 `core-services` West hosts. The East copy of
  December 4 lost its Pod at 06:34 UTC, when `ucm-fiona01` went NotReady. That node booted 21
  times in 7 days. `storage/k8s/regional-s3-artifacts.yaml` is now a node-exclusion target, and
  a test requires the profile on both CronJobs. The live CronJobs got only the affinity at
  07:18 UTC. A manual East copy passed at 07:54 UTC with 0 differences. The failed East and
  Qdrant runs both kept complete capture bundles in S3.
  ([record](tmp/tasks/dev/regional-copy-nodes-1204/README.md))
- Run the CVAT TLS check and the CVAT PostgreSQL `tls-reload` sidecar on the PostGIS TLS image
  `b1629f33`, with the `map.postgres` module paths. A node now downloads one TLS image for both
  databases. The user approved the restart. Helm revision 41 restarted `cvat-postgresql-0` at
  07:01 UTC. The database was ready again after about 30 seconds, and the East and Pacific
  replicas streamed again at 07:03 UTC. The full deploy script was not used, because it would
  move the import autoscaler and the TLS check to runtime `e445cdde` before the batch move. A
  test now requires one image for the CVAT and PostGIS checks and real module files.
  ([record](tmp/tasks/dev/cvat-tls-image-1204/README.md))
- The first warning digest ran at 23:00 PST. It covered 9 warning series, and SMTP accepted the
  email to the user's three addresses. The Slack post printed no warning.
- Finish the ConfigMap reduction with the user's approval. At 06:30 UTC the 20 suspended
  video-splat and ODM metadata Jobs from November 15 to 19 and their 8 maps were deleted. The
  `thingsboard-ts-handoff-916-west` and `thingsboard-ts-handoff-930-west-return` clusters were
  deleted with their claims, Certificates, and TLS Secrets. The production TimescaleDB clusters
  kept their Pods. The bootstrap manifests `timescaledb-handoff-east.yaml` and
  `timescaledb-handoff-west-return.yaml` are removed from `storage/k8s/`. Saved copies are in
  `tmp/tasks/dev/handoff-held-jobs-1204/`. At 06:52 UTC the Certificate and TLS Secret
  `thingsboard-ts-handoff-916-east-server`, left from the cluster deleted on December 2, were
  deleted too.
  ([record](tmp/tasks/dev/configmap-retire-1202-Hx4pVq7c/README.md#held-jobs-and-handoff-clusters-done-december-4))
- Add `tests/k8s/test_failure_runtime_inventory.py`. It reads both failure runtime file lists
  the way the deploys do. Each list must hold every first-party module that its files import,
  name in a string, or run with `python -m`, and every script that its shell files run. Listed
  Python must need only the standard library, except one reviewed lazy `urllib3` import. The
  test replaces the bridge-only dependency test.
  - The test found that `prometheus_failure_capture.py` in the alert list loads four capture
    and upload modules that only the full list held. The Mac external monitor and the
    ChirpStack hosts copy the alert list. No host imports that module yet, so no alert failed.
    The four modules moved to the alert list. The image and the ZIP still get them.
  - `failure_logging_runtime.asset_inventory()` reads either list by name. The image-context
    and ChirpStack bundle tests now use it in place of their own `bash` calls.
- Move the digest's range read from `prometheus_alert_query.py` to the new
  `prometheus_alert_history.py`. The query module went from 528 to 448 lines and keeps only the
  bridge's reads. `request_json` and `source_settings` are now public, so both reads use one
  transport and one test fake. The runtime file list and its archive test name the new module.
- Retry a failed digest post to Slack or the generic webhook in the same run, up to 3 requests
  5 seconds apart. Before, a failed post was lost, because the email and the window were
  already saved. Save the first digest window start before the Prometheus read, so a failed
  first run does not lose that window. Both changes go live with the next runtime pin.
- Hide the generic webhook URL and token in the saved command logs of the alert bridge and the
  digest. Neither Pod gets these variables now, so this guards a later Secret edit. A test
  requires each SMTP, Slack, webhook, and audit credential in both redaction lists. Live since
  05:58 UTC. ([reconcile log](tmp/tasks/dev/alert-digest-qualify-1204/reconcile-redact.log))
- Deploy the two-level alert delivery. Runtime `e445cdde` passed a quiet digest probe that
  rendered 24 hours of live warnings, and both wrapper probes. The 37 runtime pins moved to it.
  The alert bridge, the digest CronJob, and both dead-man checks run it live. Other consumers
  keep `ad305d56` until their natural checks pass. The bridge's first poll cleared 176 warning
  records without recovery messages and kept the one critical record. The first digest runs at
  23:00 PST. ([qualification and deploy](tmp/tasks/dev/alert-digest-qualify-1204/README.md))

- Move six services off unstable West nodes, with the user's approval. The new `core-services`
  node profile lists the eight West nodes that booted six or more times in seven days, among
  them `ucm-fiona01.ucmerced.edu` (21 boots) and `fiona8-1.calit2.uci.edu` (6). Sensor
  ingestion, the ThingsBoard rule engine, Valkey, and CVAT ClickHouse use it here. Qdrant uses
  it in the MCP repository, and MCP follows Qdrant to its host. Each live move patched only the
  required node affinity. The two-replica services had no outage, and Valkey, ClickHouse,
  Qdrant, and MCP each stopped for 32 seconds to 6 minutes.
  ([moves](tmp/tasks/dev/unstable-node-move-1204/README.md))

- Keep the `starlightdtn108.scidmz.northwestern.edu` hold one more week. On December 4 a native
  Job on it timed out over UDP and TCP to the CoreDNS Pod on `ps-sdmz.southalabama.edu` in all
  three rounds. A control Job on another node reached all 16 CoreDNS Pods. The next review is
  December 11. ([check](tmp/tasks/dev/northwestern-dns-1204/README.md))

- Review the ten node exclusions due December 4 or 5. Native copies passed on `gpn-cisco1` and
  `gpn-cisco2`, so their holds are removed. `ucm-fiona01.ucmerced.edu` now has a hold for the
  monitoring and archive dead-man profiles after 387 not-Ready minutes in seven days. Seven
  records stay with new review dates. A patch changed only the hostname exclusions of 18 live
  CronJobs. ([review](tmp/tasks/dev/node-review-1204/README.md))

- Stop two alerts that asked for no action. `IHVPodMemoryUnderutilized` now skips standby
  databases: a CNPG instance in recovery and the regional TimescaleDB standbys. Each standby
  keeps the memory budget of the writer that it can replace, and its load is flat
  ([evidence](tmp/tasks/dev/memory-alerts-1204/README.md)). `IHVBatchJobFailed` now stops 6
  hours after a failure, even if the failed Job stays. It and `IHVBatchJobDisappeared` are now
  warnings. Four Splat Jobs that failed on November 27 kept the critical alert firing for six
  days. They are archived to S3 and deleted with the user's approval
  ([record](tmp/tasks/dev/splat-job-archive-1204/)).

- Keep node-review probe copies from sending alerts. Three of the probed health templates load
  the `ihv-failure-slack` Secret, and `k8s.nodes.native_probe` copied their alert settings
  unchanged. Every container of a copy now blanks the Slack and webhook URLs, turns off email
  and wrapper alerts, and keeps alert state in a file in its own Pod. A failed command still
  saves its log to S3.

- Let `rotate-collector-tokens.py` rotate the PurpleAir token now that PurpleAir runs as a
  Deployment. The helper records the replica count, scales the Deployment to 0, and waits up to
  90 seconds for its Pod to end. After the token checks pass, it restores the recorded count.
  The weather.gov CronJob keeps its suspension and verification Job.
  - A journal from before the cutover recorded the PurpleAir CronJob. The helper stops on it
    before it scales the Deployment.
  - `collector-proof.py` reads the first cycle of the restored Pod and requires a success.
  - Local tests cover lost replies, interruptions during the token steps, a Pod that does not
    end, a replaced Deployment, and a Deployment that was already at 0. No live rotation has
    used the new path.

- Run the PurpleAir sync as a Deployment. The CronJob started a new Pod every 10 minutes, so a
  node that had to download the images first could fail the run. The service
  `sensors.purpleair.service` runs the unchanged wrapped sync at start and at each 10-minute
  boundary. A failed cycle keeps its log under `_logs/deployment/ihv-cenic/ihv-purpleair-sync/`
  in S3.
  - A cycle past 300 seconds gets `SIGTERM`, and its process group gets `SIGKILL` 50 seconds
    later. As PID 1, the service then kills any process that outlives its cycle, so no two
    cycles overlap.
  - The rules in `ihv-purpleair-sync-reliability` alert when no cycle succeeded for 30 minutes,
    when the metrics are missing for 15 minutes, and when the container restarts.
  - `ihv-purpleair-sync-restart` restarts the Deployment every two days. The CronJob rules
    cover it in place of the old CronJob.
  - The first cycle and the 01:30 UTC cycle succeeded in less than 3 seconds, with both sinks.
    The scrape is up, and the three rules are healthy and inactive. The old CronJob is deleted,
    and its five Jobs stay for the sweeper.

  [Plan, cutover, and checks](tmp/tasks/dev/purpleair-deployment-1204/README.md)

## 2026-12-03

- Raise the PurpleAir sync deadline from 300 to 540 seconds. A Pod waited 7 minutes for its
  node's image download queue, so the run failed before its command started. The new deadline
  stays below the 10-minute period, so the next run is never skipped. A test keeps the deadline
  between the observed wait and the period.
  [Change and first run](tmp/tasks/dev/purpleair-deadline-1203/README.md)

- Hide the failure-log upload keys from copies that use no S3. With
  `FAILURE_LOG_HIDE_S3_KEYS=1` both wrappers remove `AWS_ACCESS_KEY_ID` and
  `AWS_SECRET_ACCESS_KEY` from the command's environment and keep them for the upload. The
  Dagster and Qdrant CronJobs set the flag.
  [Change and checks](tmp/tasks/dev/s3-keys-hidden-1203/README.md)

- Limit the rclone wrapper's upload time. A stalled S3 upload could run until `SIGKILL` and
  lose the log. The wrapper now stops the upload after `FAILURE_LOG_UPLOAD_LIMIT_SECONDS`, 30
  seconds by default, prints a warning, and keeps the command's exit status.
  [Change and checks](tmp/tasks/dev/rclone-upload-limit-1203/README.md)

- Run the five unwrapped data-protection CronJobs under a failure-logging wrapper. On December
  3 the 09:30 UTC `chirpstack-archive-backup-east` run hit its deadline and left no log. The
  ChirpStack, Dagster, and two regional copies now run under the rclone wrapper, and the Qdrant
  snapshot runs under the Python wrapper. Each wrapper runs the unchanged command, saves a
  failed run's log to S3 under the CronJob's name, and sends no message. Each Pod grace is 60
  seconds, and a test checks it against the wrapper limits that it reads from the wrapper
  sources. [Change](tmp/tasks/dev/data-protection-wrap-1203/README.md)

- Close the November 18 recovery checks. The East shared-media readback passed on November 29,
  the alert bridge delivery audit passed on November 30, and the reference coordinator's first
  natural run passed on December 3. The check of alert state across both Prometheus replicas
  stays open as its own task.
  [Delivery audit](tmp/tasks/dev/bridge-posthold-audit-20261130-F7amwXtG/README.md)

- Keep the Python wrapper's log at a Job deadline. It forwarded `SIGTERM` and then waited with
  no limit, so a command that ignored `SIGTERM` or a child that kept the output open held it
  until `SIGKILL`. The command now runs in its own process group. After the first `SIGTERM` or
  `SIGINT`, the wrapper kills the group after the grace, or 2 seconds after the command exits,
  and then persists the log, also after status 0. A probe Pod on the rebuilt runtime saved the
  log in 12 seconds. The same probe on the current pin lost it after the full 30-second grace.
  [Change and checks](tmp/tasks/dev/python-wrapper-term-1203/README.md)

- Prove the rclone wrapper's `SIGTERM` upload in the cluster, and remove two noise lines from
  its Pod log. A graceful delete of a probe Pod on runtime `655f981b` uploaded the bundle with
  the command's last output in 7 seconds. The same probe on the current pin `ad305d56` lost the
  log after the full 30-second grace. The wrapper now removes its output FIFOs before the
  upload, so rclone prints no NOTICE. It also hides the `Killed` report from BusyBox `ash`. A
  probe on the rebuilt runtime `47d2eaeebd77` showed neither line at 21:05 UTC.
  [Cluster proof](tmp/tasks/dev/rclone-wrapper-term-1203/README.md#cluster-proof)

- Upload the rclone wrapper's log when the Pod receives `SIGTERM`, as at a Job deadline. The
  wrapper ran its command in the foreground, so its signal trap ran only after the command
  ended, and Kubernetes killed the Pod first. The command now runs in the background. On
  `SIGTERM` the wrapper forwards the signal, waits up to 10 seconds, and uploads the log one
  time, also after a second signal.
  [Change and checks](tmp/tasks/dev/rclone-wrapper-term-1203/README.md)

- Pin sorter image `57b7daf2` and deploy the repository sorter template. The old pin,
  `e4ce7ced`, predated the November 17 move to `ingestion/sorter`, so the template's module
  could not start on it. On `57b7daf2` a dry run that wrote nothing matched the live report,
  and three fresh sets got the same blocks. The live sorter now reads PostGIS boundaries
  directly and runs runtime `ad305d56`.
  [Dry runs](tmp/tasks/dev/sorter-template-qualify-1203/README.md)

- Let the alert-audit backup wait through Central S3 HTTP 503 `SlowDown`. The Central retry
  hook now repeats a verified read or a create-only PUT after HTTP 503, up to five requests in
  about 30 seconds. An unconditional write keeps the SDK budget. The three backups run image
  `32e6285f` with this change from 17:57 UTC. In the day to 19:25 UTC on December 3, East
  passed 24 of 24 runs, West 23 of 24, and Central 22 of 24. Both Central runs on the new image
  waited through HTTP 503 and passed.

- Move every failure-logging consumer to one runtime pin, `ad305d56`. The update script moved
  the last 14 repository references, and a test now requires the qualified digest for all of
  them. The sorter templates drop their second wrapper copy, which only let a newer runtime
  replace an older one, so 30 references remain. Eight live senders moved with their repository
  manifests after a quiet import probe passed. The sorter stays on its live template until a
  separate task qualifies its newer boundary code.

- Verify the first natural run of the CPU-first reference coordinator. At 12:00 UTC it found no
  changed input, chose `skip`, and left the suspended GPU writer Job unstarted.

- Replace an East mirror Pod that node remediation evicts. The natural East copy failed after
  32 seconds, when node remediation fenced its node and the taint manager evicted the Pod. The
  East writer CronJob and reader Job keep `backoffLimit: 0` and now ignore a Pod with
  `DisruptionTarget=True`, so the Job starts a replacement. A live merge patch changed only the
  writer's job template, and the schedule stayed active.

- Apply the repository weather.gov observation sync manifest. The live CronJob moved from
  collectors `e691864d` and the `dashboard.thingsboard` module to collectors `7665abc1` and the
  `sensors.thingsboard` module, with failure runtime `ad305d56`. The 09:15 UTC run wrote all 90
  KSTS observations.

- Restore the JupyterHub idle culler's role. From October 30 the admin role at
  `hub.config.JupyterHub.load_roles` replaced the chart's role list, so the culler got HTTP 403
  and culled no idle server. The admin role is now under `hub.loadRoles`, and a test forbids
  `load_roles` under `hub.config`. Release revision 50 went live at 08:40 UTC, and the culler's
  first user list request got HTTP 200.
  [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md)
- Point the `map-dagster-restart` failure capture at `map-dagster-webserver`. From September 11
  it named `map-dagster-services`, which no Deployment has, so a failed restart saved no Pods.
  A test now requires that each restart sender's script names its capture target. A failing
  probe at 08:27 UTC saved the webserver Pod list and logs.
  [Target check](tmp/tasks/dev/dagster-restart-target-1203/README.md)
- Move six Bash restart senders to failure runtime `ad305d56` with their repository manifests.
  The live CronJobs ran `206ede7a` with the wrapper path from before November 17, and five
  pulled `alpine/k8s:1.34.9` by tag. They went live at 08:17 UTC with no schedule or `suspend`
  change. A test now requires `ad305d56` for these senders.
  [Bash restart move](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#bash-restart-senders-on-ad305d56)
- Let six restart senders save their workload's Pods when a restart fails. Their Roles now read
  the target kind, its ReplicaSets or ControllerRevisions, its Pods, Pod logs, and events, and
  the only write stays `patch`. Before, five failure bundles held `Forbidden` for the Pod
  lists. A failing probe at 08:05 UTC saved the Pod list and Pod logs.
  [Roles and probe](tmp/tasks/dev/restart-role-capture-1203/README.md)
- Move the consumers that send no failure alert, and the alert email bridge, to failure runtime
  `ad305d56`. Its image inputs differ from `9557499a` only by the failed-Job sweeper module.
  Three groups went live from 05:50 to 06:36 UTC. The autoscaler, TLS check, PurpleAir, and
  bridge passed on it, and the bridge delivered an alert email at 06:04 UTC.
  [Pin rollout](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md#move-to-ad305d56-on-december-3)
- Replace a CVAT backend backup Pod that node loss evicts. On December 2 and 3 the East backup
  failed when its West GPU node failed and the taint manager evicted the Pod. The three backup
  CronJobs now ignore a Pod with `DisruptionTarget=True`, so the Job starts a replacement. A
  backup command failure still fails the Job. An eviction probe confirmed the policy, live
  since 06:39 UTC. [Diagnosis](tmp/tasks/dev/cvat-east-backup-1203/README.md)
- Label the Jobs of the `regional-s3-artifacts` CronJobs, so the daily data-protection check
  lists them. The CronJobs carried `app.kubernetes.io/part-of=ihv-data-protection`, but a
  CronJob label does not reach its Jobs. Both Pod templates now carry the label, live since
  04:46 UTC. A test requires it for each labeled CronJob in the repository.
  [Gap and apply](tmp/tasks/dev/regional-s3-job-label-1203/README.md)
- Apply the repository `map-postgis` StatefulSet, which has had zero replicas since
  September 15. It adds the `gdc-mren-dtn.scidmz.northwestern.edu` exclusion, drops four
  released holds, and moves the TLS sidecar to `b1629f33` with module
  `map.postgres.postgres_tls_service`. A copy of the live TLS check template loaded that module
  on `b1629f33` first. No Pod started.
  [Drift review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/postgis-drift-1203/README.md)
- Let the failed-Job sweeper read more than one namespace. Each `--namespace` value is swept in
  turn, and a namespace that cannot be listed fails the run without stopping the others. A
  read-only Role in `nrp-thingsboard` is live since 04:26 UTC. The CronJob still sweeps only
  `ihv-cenic`, because the current runtime image keeps only the last `--namespace` value.
  [Central InfluxDB mount events](tmp/tasks/dev/influx-central-mount-1203/)
- Sweep failed Jobs in `nrp-thingsboard` as well as `ihv-cenic`. The sweeper CronJob runs
  runtime `ad305d56` with both namespaces since 05:04 UTC. Its first run archived the 19 failed
  `nrp-thingsboard` Jobs of the last day, and the next run archived none again.
  [Sweeper runs](tmp/tasks/dev/influx-central-mount-1203/README.md#sweeper-in-nrp-thingsboard)
- Move the CephFS WebDAV server to a West node at 03:58 UTC. It was the last of six Pods that
  read West claims from nodes outside West. Its one Pod is ready, and the public endpoint
  answers HTTP 200.
  [Apply log](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/webdav-apply/apply.log)
- Deploy the PostGIS TLS checks on image `b1629f33` with the module
  `map.postgres.postgres_tls_probe`. The repository pinned both on November 17, but the live
  CronJobs still ran `ea0e4fd6` with the old module path. A native copy of each TLS check
  passed on the new image first.
  [Copies](tmp/tasks/dev/tls-autoscaler-fail-1203/digest-qualify/)
- Give the CVAT and PostGIS TLS checks a 600-second Job deadline. On December 3 a first image
  download took 6 minutes and failed the 180-second CVAT check before it ran. The probe limits
  each socket operation to 5 seconds, and each check still ends before its next 15-minute run.
  A merge patch changed only the deadline on the three live CronJobs.
  [Failure bundles](tmp/tasks/dev/tls-autoscaler-fail-1203/README.md)
- Add `python -m k8s.nodes.native_probe` for node exclusion reviews. It copies the Job template
  of a live CronJob to one Job per held node. Only the node affinity changes. It saves Pod
  events on each poll and keeps every probe Job for the failed-Job sweeper. It starts copies
  away from the minute boundary. It also reports a minute-level source CronJob that stops
  scheduling. Its first run repeated the PostGIS TLS copy on Clemson, which passed with a
  4-second start.
  [Run](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/clemson-retry-0hz3oz/results.json)
- Review the 23 due node exclusion records with pinned copies of live health CronJobs. Five
  records closed after every copy passed: `hcc-nrp-shor-c5834`, `k8s-3090-01.usd`,
  `nautilus01.hsrn`, `pas.pitt`, and `chi-dgx-node01`. `patternlab` and `prp-gpu-2` also left
  the `archive-deadman` profile, and `patternlab` left `email-bridge`. Clemson keeps its holds
  after slow image downloads. Fifteen holds have no copy that runs without side effects, so
  their next review is January 2. Three tests now read their expected node lists from the
  registry. The backup dead-man copies wrote their CronJob's state annotation while the
  controller created a Job. The controller then stopped scheduling that CronJob, and its stale
  alert fired from 02:55 UTC until a metadata annotation requeued it at 03:00 UTC.
- Patch only the required node affinity of the 16 live CronJobs that the registry renders. Four
  of them gained the missing December 2 `gdc-mren-dtn` hold. All 16 dropped the holds released
  on December 3. The three minute-level CronJobs kept their schedules.
  [Patch](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/live-hold-patch/result.json)
  [Probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md)
- Move five Pods that read West claims to West nodes. They are the CVAT annotation and export
  workers, ClickHouse, kvrocks, and the JupyterHub hub. CVAT Helm revision 40 also removed the
  temporary host guard on the backend server. The server now runs on another West node. The
  live hub hold on `ren-gp-argo-01.madren.org` had no record, so the new `jupyterhub-hub`
  profile keeps it under the weekly review. A separate apply restored the absent
  `cvat-sam3-shim` Deployment at zero replicas. Public CVAT and JupyterHub routes passed three
  times. [Deploys](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/deploy-1203/README.md)

## 2026-12-02

- Remove four superseded November 17 CASPAR Jobs and their two code ConfigMaps. The shared West
  scratch claim remains bound with the same identity and specification.
  [Cleanup record](tmp/tasks/dev/caspar-job-retire-20261202/README.md)

- Lift the `cvat-autoscaler` hold on five nodes after pinned copies of the live autoscaler Job
  completed there: `node-2-6`, `sdsmt`, `oru.gp-argo`, and two UNL hosts. Their other holds
  stay. On three other nodes the probes stalled on image downloads, so those holds stay. The
  `sdsmt` record had no other profile and is removed.
  [Probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/autoscaler-probes-m2c20y/README.md)

- Remove the `video-splat-gpu` holds for `k8s-haosu-09` and `ry-gpu-08`. Each node allocated a
  GPU in three of three probe rounds, so the device-plugin fault from a lost GPU did not recur.
  The first retry used an Alpine image that cannot run `nvidia-smi`, and the rerun used the
  Debian Python image. The Splat placement test now takes its held node from the registry.
  [Review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/README.md)

- Archive every failed Job in `ihv-cenic` with its Pods, logs, and events. The
  `ihv-failed-job-archive` CronJob runs `k8s.failure_logging.archive_failed_jobs` every five
  minutes on failure runtime `52986759`, with a Role that can only read. Each failure state
  gets one folder under `s3://ihv-cenic/_logs/job/`, and `capture-complete.json` goes last. The
  first run archived the 20 failures of the last day. A probe whose image could not download
  kept its Pod events after Kubernetes deleted the Pod.
  [Rollout and checks](tmp/tasks/dev/failed-job-sweeper-1202-Zp6teAtR/README.md)

- Upgrade the project image runner to Runner 19.5.4 with chart 0.94.4. The upgrade used only
  namespace access. IHV job 201679 and MCP pipeline 95715 passed on the new manager, and the
  four inactive ReplicaSets are retired. No workload mounts the legacy runner ConfigMap now.
  [Upgrade record](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md)

- Move every failure-logging consumer that sets `SEND_FAILURE_ALERTS=0` to the current wrapper
  runtime `9557499a`, and require that in a test. Consumers that send failure alerts keep the
  runtimes qualified for alert delivery. TLS health and the CVAT import autoscaler passed on
  the new pin. The backup CronJobs move after registry downloads recover.
  [Pin rollout](tmp/tasks/dev/failure-runtime-pin-1202-Zt6rMw4q/README.md)

- Count the three failure-runtime references that the alert-audit wrapper added. The release
  update tool now expects 31 references in 23 files, so `make all` passes again after
  `51521927`.

- Keep CI job Pods off nodes in a new `ci-runner-jobs` exclusion profile. The node generator
  now fills a TOML string array marked `# node-exclusions-toml:`, so the registry also writes
  the hostname list inside the runner's Helm values. The first runner image build failed on
  `gdc-mren-dtn.scidmz.northwestern.edu`, the node already excluded from monitoring for DNS
  failures. The change takes effect with the runner upgrade.
  [Upgrade notes](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md)

- Review the 50 overdue node exclusion records. Retain 23 whose nodes still showed their fault,
  such as a scheduling-blocking taint, a GPU failure condition, or a missing node, and set
  their next review to December 9. The other 27 nodes were Ready, so they keep their overdue
  dates until a workload probe tests the original failure.
  [Review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/README.md)

- Run the three alert-audit backups under the failure-logging wrapper. An init container copies
  `failure-logging.pyz` from the pinned `ihv-failure-runtime` image, and a failed run saves its
  redacted output to `s3://ihv-cenic/_logs/` with no message. The redaction list adds
  `PGPASSWORD`. The first wrapped run in each region passed, and the 19:21 UTC Central run
  passed on a node outside the new exclusion.
  [Wrapper and runs](tmp/tasks/dev/alert-audit-rebuild-1202-Rb5kQ2xN/README.md)

- Run all three alert-audit backup regions from one rebuilt image,
  `ihv-alert-audit-backup@sha256:80730542`, which retries S3 HTTP 503 Slow Down in the privacy
  check. Pipeline 95658 built it from `243a165c`. West and East had used an October 9 image,
  and Central had used the November 17 redirect-recovery image. A test now requires one image
  for all regions. The first West and East runs passed. The first Central run failed when a DNS
  lookup on `gdc-mren-dtn.scidmz.northwestern.edu` returned a temporary failure, the second DNS
  failure on that node, so the node joins the `monitoring` exclusion profile. Apply the new
  exclusion to the six affected CronJob manifests.
  [Image pin and first runs](tmp/tasks/dev/alert-audit-rebuild-1202-Rb5kQ2xN/README.md)

- Cut over to the CPU-first reference coordinator. At 18:05 UTC the GPU writer CronJob began to
  create suspended Jobs with `concurrencyPolicy: Replace`, and the coordinator CronJob resumed.
  No late run started. Move the IHV stale-run alert from the writer to the coordinator, because
  a skipped writer Job never completes. An observer waits for the first natural run at 12:00
  UTC on December 3. [Cutover](tmp/tasks/dev/reference-cutover-1202-Q7mRfX2c/README.md)

- Pin GitLab Runner chart 0.94.4 and the Runner 19.5.4 image for the project runner. The
  chart's four scripts match the scripts in the runner image. A test checks that the renderer,
  Helm values, image recipe, and install command use the same pins. The live runner stays on
  19.1.2 until CI builds the new image and the upgrade runs.
  [Upgrade plan](tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md)

- Retire rollback copies of large ConfigMaps. Delete 14 old zero-replica ReplicaSets of
  `ihv-influx-public-api` and `map-titiler` and the 13 superseded code maps that only they
  held. Delete 19 more unreferenced code map versions whose families now ship in images,
  including ten `ihv-monitor-failure-code-*` maps. The 32 maps held about 4 MB. Prune 17 old
  StatefulSet revisions with a temporary history limit of 0. No running Pod changed. Deleting
  the held `thingsboard-ts-handoff-916-east` cluster also deleted its 10 GiB East claim,
  because the operator removes the claim of a deleted cluster. That claim held a September 30
  rollback copy. The live TimescaleDB clusters kept their claims.
  [Retirement](tmp/tasks/dev/configmap-retire-1202-Hx4pVq7c/README.md)

- Point the legacy `mqtt.nrp-nautilus.io` Ingress to the project `thingsboard-native-mqtt`
  Service in `nrp-thingsboard`. The old backend Service no longer existed. HTTPS requests now
  reach the transport Pods, but the shared ingress carries no MQTT traffic. MQTT devices use
  port 1883 on `thingsboard.nrp-nautilus.io`.
  [Repoint](tmp/tasks/dev/mqtt-ingress-repoint-1202-Tq8wLm3v/README.md)

- Record that the `ihv-failure-slack` webhook posts to a dedicated IHV Slack. The user
  confirmed on December 2 that alert posts there are acceptable, so new bridge alert rules need
  no separate channel check.

- Close the InfluxDB standby timeout diagnosis. Stalled writes on the standby RBD image in
  `rook-south-east` cause the timeouts. In both December 2 stall windows, the standby held the
  same typed rows as the primary, 1,556 and 1,259 rows, so no write was lost.
  [Typed rows](tmp/tasks/dev/influx-typed-rows-1202-Wq4nT8sz/README.md)

- Alert through the IHV bridge when a standalone data-protection Job fails.
  `IHVDataProtectionJobFailed` matches failed readback, `regional-s3-report-*`, and
  `ihv-*-seed-*` Jobs that no CronJob owns, because kube-state-metrics exports no Job labels.
  The bridge sends an email and a Slack post when the alert fires and when it clears, and it
  saves no failure bundle. At rollout it reported the three known failed seed Jobs to the
  user's three email addresses and to the existing `ihv-failure-slack` webhook.
  [Alert checks](tmp/tasks/dev/data-protection-alert-1202-Hk3vT9pW/README.md)

- Match both December 2 InfluxDB standby timeout bursts, 42 timeouts in all, to stalled writes
  on the standby RBD image in `rook-south-east`. The writer stacks waited in WAL writes.
  Rewrite the tasks that needed a storage, monitoring, or platform owner around namespace
  access, and leave the legacy MQTT Ingress choice to the user.
  [Correlation](tmp/tasks/dev/influx-observer-rearm-1202-dyWesmFy/README.md#correlation-on-december-2)

- Qualify the CPU-first reference coordinator with CPU image `43cfee30` from MCP
  pipeline 95600. The real preflight returned `skip` for 777 PDFs and left a test writer Job
  suspended. A forced `index` action resumed a second test writer Job, which completed. The
  test objects were deleted, and the production coordinator stays suspended until the cutover.
  [Qualification](tmp/tasks/dev/reference-coordinator-qualify-1202-kQnqejJV/README.md)

- Verify the December 2 East Dagster backup. The writer succeeded at 12:29 UTC, and the
  East-only reader and the journal parse verified the same receipt, schema version 1, and 57
  product records. [Parse result](tmp/tasks/dev/east-journal-1202-0615-xCmc0ZoF/verified.json)

- Record the failed first natural East mirror copy. Its node went `NotReady` at 14:43 UTC after
  the inventory and 3 hours of checksums. The observer saved the Pod, logs, and events. A new
  observer waits for the December 3 copy.
  [December 2 failure](tmp/tasks/dev/east-natural-copy-1202-bqdoeLhQ/README.md)

- Retry HTTP 503 Slow Down in the alert-audit backup privacy check. The anonymous request
  retries up to three times with a 1, 2, and 4 second wait, and it still requires HTTP 403. Two
  of the three Central failures on December 1 stopped at this check. The fix needs a rebuilt
  backup image before it runs.

- Run the three CVAT backend backups under the existing failure-logging wrapper. A failed
  command's log now goes to `s3://ihv-cenic/_logs/` before Kubernetes removes the Pod, and the
  wrapper sends no message. A wrapped East run passed at 09:04 UTC and replaced the failed
  06:27 UTC run. [CVAT wrapper](tmp/tasks/dev/cvat-east-wrapper-1202-vpWZKDlv/README.md)

- Repair the Makefile scope test for the vendored-file exclusion from `a8ee6fc0`. The test now
  requires the `ihv-lint-exclude` pathspec and the `.gitattributes` exclusions for vendored
  trees. [Stale test](tmp/tasks/dev/makefile-scope-test-1202-MezSqpMX/README.md)

- Add a read-only check for failed and late data-protection Jobs. It lists the Jobs labeled
  `app.kubernetes.io/part-of=ihv-data-protection`, reports failed Jobs and active Jobs past 80%
  of their deadline, and saves their log tails. It sends no message. The first run found 7
  failed Jobs among 29, including a new CVAT East backup failure.
  [First check](tmp/tasks/dev/data-protection-check-1202-iBXjDIuJ/README.md)

- Record the end of the November 29 Pacific seed retry. It reached its 72-hour deadline at
  01:40 UTC on December 2. NRP's shared `KubeJobFailed` alert fires for it, but no IHV rule
  delivers it. Pacific Ceph still reports slow metadata I/O and five incomplete placement
  groups, so no lock probe ran.
  [Retry end and health](tmp/tasks/dev/pacific-retry-end-1202-jHLagzzP/README.md)

- Provision the reference coordinator account, Role, and RoleBinding from MCP commit `60cd096`.
  All 17 impersonated access checks gave the expected result. No Pod uses the account yet.
  [Account checks](tmp/tasks/dev/reference-coordinator-gate-0730-20261202-RLZzgrEC/README.md)

- Recheck the waiting West ThingsBoard pool and GPU node holds. The `rbd` pool still had 45
  degraded placement groups of 1,024, down from 211. All three held GPU nodes still had NRP
  issue taints.

## 2026-12-01

- Normalize file modes in the MCP image context. MCP commit `5c1b5a2` exports `0644` and `0755`
  modes, so clean clones made with umask `0000` and `022` give the same inputs digest. The
  published IHV mirror and bridge images have no world-writable files.
  [File-mode fix](tmp/tasks/dev/reference-cpu-qualify-0550-20261202-FPPLAsni/README.md#file-mode-fix)

- Replace the planned admission policy for the nightly reference launcher with a design that
  needs only namespace rights. MCP commit `60cd096` starts the suspended GPU writer Job from a
  CPU coordinator. Its Role lists only the scheduled writer Job names. A live probe Job
  confirmed the immutable Pod template, the version check, and the resume.
  [Coordinator design and probe](tmp/tasks/dev/reference-coordinator-gate-0730-20261202-RLZzgrEC/README.md)

- Restore the repository Prettier check. Rewrap `CHANGELOG.md`, the kube-state-metrics incident
  note, and the map, Splat, and YOLO TODO files. Each change is whitespace only, and no open
  branch or worktree had pending content edits to these files.

- Read back the December 1 ThingsBoard dump with the separate read-only reader. The stored
  checksum matched all 606,580,785 bytes, and `pg_restore` read the full stream with 1,604
  entries. [Dump readback](tmp/tasks/dev/thingsboard-dump-readback-1201-OeXXWEve/README.md)

- Re-arm the InfluxDB standby observer at counter 327. The counter rose by 49 after the last
  window ended on December 1, and no profile captured those increases.
  [Re-armed observer](tmp/tasks/dev/influx-observer-rearm-1202-dyWesmFy/README.md)

- Arm an observer for the first natural East mirror copy. It saves the Job, Pods, and logs at
  completion, then starts the destination-only reader with the producer image. The server dry
  run admitted the reader plan.
  [Natural copy observer](tmp/tasks/dev/east-natural-copy-1202-bqdoeLhQ/README.md)

- Save the logs of two failed Central alert-audit backups from December 1. One had a DNS lookup
  failure and one had an S3 HTTP 503 response. Neither was a redirect.
  [Saved logs](tmp/tasks/dev/central-redirect-1201-dQbpuJDP/README.md)

- Verify the November 30 natural node review. The exact scheduled Job reported 46 due node
  entries and four due process entries, as expected, and the last success time stayed
  unchanged. The December 1 ThingsBoard backup completed on `node-1-1.sdsc.optiputer.net`.
  [Natural run results](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/README.md)

- Verify the reduced Qdrant budget after the December 1 02:00 UTC restart. The replacement Pod
  runs with 800 millicores and 1,280 MiB and kept the original claim. Qdrant and MCP passed the
  collection check, and the StatefulSet returned to `RollingUpdate`. Both Pods were unchanged
  on December 2.
  [Restart checks](tmp/tasks/dev/resource-audit-2037-20261129-rPnoDkYx/README.md)

- Activate the daily East mirror of West ihv-data. Its independent destination-only readback
  verified 1,003,258 files and 8,928,888,048,882 bytes against the seed receipt, with zero
  writes and no source access. Kubernetes had removed the finished Pods, so the guarded
  activation used the readback rows that were saved while the Pods existed. Pacific stays
  suspended. [Activation checks](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md)

- Assign the project image runner to the MCP project, which was part of IHV. MCP pipeline 95584
  published the CPU image for the unchanged `a29edfa` inputs. A standalone read-only preflight
  with that image returned `skip` for all 777 reference PDFs. CI checkouts gave the image
  world-writable application files. Record GitLab 19.5.8 in the runner README.
  [CPU image and preflight checks](tmp/tasks/dev/reference-cpu-qualify-0550-20261202-FPPLAsni/README.md)

- Exclude vendored files from lint and format checks. Preserve patch context in Git whitespace
  checks.

- Deploy the compressed node-review registry in `nrp-thingsboard`. The mounted ConfigMap
  payload fell from 74,732 to 7,690 bytes. A standalone Job reproduced the full reviewer
  report. The retry preserved the existing alert rule and CronJob schedule.
  [Rollout checks](tmp/tasks/dev/namespace-configmap-rollout-20261201-duTpQg/README.md)

## 2026-11-30

- Verify sensor-ingestion recovery after the 07:41 UTC readiness timeouts. Both API replicas
  stayed on the same Pods with zero restarts. PostGIS logged three timed-out write attempts for
  one uplink. A direct read found its event and uplink rows, both with the live ChirpStack
  source. See the
  [database timeouts](tmp/tasks/dev/sensor-readyz-0741-20261130-Gm2ZXhGk/postgres-summary.json)
  and
  [exact readback](tmp/tasks/dev/sensor-readyz-0741-20261130-Gm2ZXhGk/typed-event-readback.json).

- Reproduce the ODM conditional replacement failure on the West Ceph 19.2.4 S3 gateway. A
  matching ETag returned HTTP 200 for a read and HTTP 412 for replacement in a versioned
  bucket. Exact readback confirmed that the rejected writes preserved the test object. Removed
  its test version. See the
  [live check](tmp/tasks/map/odm-conditional-put-20261130-87wu7aaq/result.json),
  [original evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md),
  and
  [Ceph 19.2.7 release notes](https://docs.ceph.com/en/latest/releases/squid/#v19-2-7-squid).

- Verify recovery from nine InfluxDB replication timeouts between 07:10 and 07:20 UTC. Direct
  reads matched all 725 typed rows. Both monitoring replicas recorded nine HTTP 500 writes and
  higher RBD write latency in both bursts. Standby profiles showed write-ahead log lock waits
  during the second burst. See the
  [correlated checks](tmp/tasks/dev/influx-wal-0711-20261130-62trw7gf/verified.json).

- Remove the West hostname override from the Splat viewer. The replacement Pod served both
  complete models through the public route. Both checksums matched, and Chrome rendered the
  default model. See the
  [download checks](tmp/tasks/dev/splat-dns-public-20261130-0s4_5edt/c7ba95dc-live.json) and
  [Chrome check](tmp/tasks/dev/splat-dns-public-20261130-0s4_5edt/production-browser-verified.json).

- Verify recovery from eight InfluxDB replication timeouts near 06:44 UTC. Both monitoring
  replicas recorded eight HTTP 500 writes. Direct reads matched all 375 typed rows.
  [Data comparison](tmp/tasks/dev/influx-wal-0644-20261130-h2mOgIBt/typed-readback.json) and
  [monitoring comparison](tmp/tasks/dev/influx-wal-0644-20261130-h2mOgIBt/metrics-comparison.json).

- Verify the 06:47 UTC coordinated East CVAT backup. The scheduled Job completed at 06:55:07
  UTC. An independent reader verified all 337 exact private object versions.
  [Readback receipt](tmp/tasks/dev/east-cvat-natural-1130-igLjp8bG/readback.json)

- Prune completed steps and incident history from the project and component TODO files. Keep
  open work, release gates, and links to current evidence.

- Verify InfluxDB recovery after 16 replication timeouts from 05:56 to 06:00 UTC. Direct reads
  matched all 506 typed rows across 34 measurements. See the
  [typed readback](tmp/tasks/dev/influx-wal-0556-20261130-D9CRju9j/typed-readback.json).

- Verify the delayed 05:31 UTC East alert-audit backup. The original Job completed at 05:34:07
  UTC after a sampled kernel I/O wait. The isolated restore matched both table fingerprints and
  recovered 6,234 events. See the
  [native and restore checks](tmp/tasks/dev/east-audit-0531-20261130-95fpODP4/README.md).

- Verify recovery from the 05:12 UTC InfluxDB replication timeouts. Both replicas recorded a
  45-second gap in standby RBD write completions. Direct reads matched 317 typed rows. See the
  [incident checks](tmp/tasks/dev/influx-wal-0512-20261130-4izegGgM/README.md).

- Verify both retained CASPAR diagnostic model files and trace their canonical source paths.
  The shared image list matches only 14 performance images and 13 recovery images. See the
  [native source readback](tmp/tasks/dev/caspar-source-lineage-20261130-ndfNIq3b/README.md).

- Verify the 05:21 UTC Central backup. The isolated restore matched both table fingerprints and
  recovered 6,234 events. Both replicas recorded zero Central 3xx increases during the run. See
  the
  [restore and ingress checks](tmp/tasks/dev/central-audit-0521-20261130-Vgd9CxPD/README.md).

- Retire the old Dagster TLS startup hook. The webserver, daemon, and run launcher use the
  verified GitLab digest. Both live services passed strict Kubernetes SDK reads. The 06:20 UTC
  direct ODM run succeeded on that digest. See the
  [publication and runtime checks](tmp/tasks/map/dagster-strict-tls-ci-20261130-3f5RBaKE/README.md).

- Trace the delayed 04:40 UTC alert bridge to a registry pull timeout on Fullerton. The
  original Job completed after retrying the same runtime digest. See the
  [native Job and monitoring checks](tmp/tasks/dev/urgent-rule-recheck-0453-20261130-1otPJWSF/README.md).

- Verify the Pacific memory alert after the replacement timer reached six hours. Both replicas
  reported it firing. Replica 1 retained its earlier start time. The scheduled bridge preserved
  one alert state, and both audit copies showed zero new deliveries. See the
  [timer and delivery checks](tmp/tasks/dev/pacific-timer-0426-20261130-UJK0ZfZj/README.md).

- Confirm the 04:37 UTC Splat outage recurred at the shared NRP ingress. The alternate ingress
  served the complete default model, and Chrome rendered it over the local tunnel. See the
  [recurrence checks](tmp/tasks/dev/ingress-splat-0437-20261130-20e8b802/README.md).

- Verify the delayed 04:21 UTC Central alert-audit backup. The original Job completed at
  04:24:01 UTC. The isolated restore matched both table fingerprints and recovered 6,234
  events. All three monitoring routes reported the completion. See the
  [native backup checks](tmp/tasks/dev/central-audit-0421-20261130-xKsdqbVc/README.md).

- Verify the two failed November 29 Central alert-audit backup keys. The signed version checks
  found no retained archive or receipt for either attempt. See the
  [exact version checks](tmp/tasks/dev/central-redirect-window-0405-20261130-PDPgMRh4/README.md).

- Verify the InfluxDB standby observer handoff. The successor received counter 158 and sampled
  the same standby after normal expiry. See the
  [live handoff](tmp/tasks/dev/influx-observer-handoff-20261130-Z6rsmx7h/README.md).

- Verify the public Splat viewer after NRP DNS returned the working ingress address. Chrome
  rendered 3,078,494 Gaussians. See the
  [browser and DNS checks](tmp/tasks/dev/ingress-splat-0342-20261130-D3z8ywG3/README.md).

- Verify the 03:31 UTC East alert-audit backup. The isolated restore recovered 6,230 events and
  matched both table fingerprints. All three monitoring routes matched the native completion.
  See the [backup checks](tmp/tasks/dev/east-audit-0331-20261130-Kn3AOqA3/README.md).

- Verify the published June 8 Big 1 orthomosaic. The public COG and all 11 Map field tile
  checks passed. See the
  [public map verification](tmp/tasks/dev/big1-june8-processor-20261130-oHvCFbfN/public.md).

- Verify the 03:21 UTC Central alert-audit backup. The isolated restore recovered 6,230 events
  and matched both table fingerprints. All three monitoring routes matched the native
  completion. See the
  [backup checks](tmp/tasks/dev/central-audit-0321-20261130-wSJZvVKC/README.md).

- Verify the default July 24 Splat in Chrome. The full model rendered after the temporary West
  route was restored. See the
  [normal DNS checks](tmp/tasks/dev/splat-clean-dns-20261130-vL9fzTk9/README.md).

- Verify the published June 17 Big 1 orthomosaic. The public STAC item matches the admission.
  The public COG and the Map NDVI tiles passed checks for all 11 eligible fields. See the
  [public map verification](tmp/tasks/dev/big1-june17-coverage-20261130-Qz396nSM/README.md).

- Verify the 03:11 UTC West alert-audit backup. The isolated restore recovered 6,230 events and
  matched both table fingerprints. All three monitoring routes matched the native completion.
  See the [backup checks](tmp/tasks/dev/west-audit-0311-20261130-JQ2JuliZ/README.md).

- Restore Splat viewer downloads with a temporary West ingress route. The public default and
  control models match their full checksums. See the
  [live recovery](tmp/tasks/dev/splat-live-1130-o86eHjZN/README.md).

- Verify the June 8 Big 1 multispectral output. All 585 shots reconstructed in one component.
  The full raster checksum matched, and all 11 eligible fields passed the native coverage
  screen. See the
  [output checks](tmp/tasks/dev/big1-june8-processor-20261130-oHvCFbfN/README.md).

- Restore Shore c5930 placement for the ThingsBoard PostgreSQL backup. The original schedule
  and registry match the reviewed change. The next natural run has a separate observer. See the
  [placement evidence](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/README.md).

- Give the workload placement test its own two-profile registry. Removing a live hold no longer
  prevents the test from checking that worker placement ignores backup exclusions.

- Verify the ThingsBoard production backup claim on Shore c5930. A read-only Job matched the
  605,271,835-byte archive checksum and read the full restore stream with 1,599 entries. See
  the
  [production readback](tmp/tasks/dev/shore-c5930-claim-readback-20261130-TG5P1AbS/README.md).

- Verify the June 17 Big 1 multispectral output. The independent reader matched the 3.05 GB
  orthophoto and eight priority files to the checksum receipt. ODM retained all 547 shots. See
  the [output checks](tmp/tasks/dev/big1-june17-processor-20261130-CYb2QoMi/README.md).

- Verify the 02:31 UTC East alert-audit backup after the placement update. A separate restore
  recovered 6,229 audit events and matched both table fingerprints. All three monitoring routes
  matched the native completion time. See the
  [scheduled restore](tmp/tasks/dev/fiona-east-placement-20261130-6dJdrlNB/east-0231/README.md).

- Verify a full PostgreSQL dump on Shore c5930 using disposable storage. A separate reader
  matched its checksum and traversed the archive. Readback from the production claim remains
  open. See the
  [dump and readback checks](tmp/tasks/dev/shore-c5930-full-backup-20261130-PUGU1vJB/README.md).

- Verify the 02:21 UTC Central alert-audit backup. The isolated restore recovered 6,229 audit
  events and matched both table fingerprints. Both replicas and the public route matched the
  native completion time. See the
  [scheduled restore](tmp/tasks/dev/central-audit-0221-20261130-2FADcKcf/README.md).

- Verify the Kafka memory window after the retired container aged out. Both portal formulas
  returned 41.28% on all three monitoring routes. NRP deployment of the permanent correction
  remains open. See the
  [age-out and broker checks](tmp/tasks/dev/kafka-ageout-0217-20261130-cG90n3oD/README.md).

- Verify PostgreSQL backup image resolution on Shore c5930. The pinned image started, and three
  direct reads matched the 3,626-byte manifest. The placement hold remains active. See the
  [image and observer checks](tmp/tasks/dev/shore-c5930-image-20261130-OBT8DUa1/README.md).

- Verify the 02:11 UTC West alert-audit backup. The independent restore recovered 6,228 audit
  events and matched both table fingerprints. All three monitoring routes cleared the old
  failure warning. See the
  [scheduled restore](tmp/tasks/dev/west-audit-0211-20261130-5Ke2M6Zt/README.md).

- Verify the 02:00 UTC West and Central InfluxDB metadata snapshots. Both scheduled readers
  verified the original snapshots on read-only claims. All three monitoring routes matched the
  four completion times. See the
  [snapshot and readback checks](tmp/tasks/dev/influx-metadata-0200-20261130-4NxrVx96/README.md).

- Verify that the Pacific mirror lock blocks an alternate node. The read-only probe reached the
  same inode and CephFS refused the shared lock. A suspended replacement passed server
  admission. See the
  [lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).

- Verify alert bridge state reads on Chico DGX node 01. The deployed bridge confirmed 35
  terminal Job UIDs in 13 seconds. An isolated retry and capture fixture passed. Live delivery
  on Chico still needs qualification. See the
  [native results](tmp/tasks/dev/chico-bridge-live-20261130-a3MPGMAs/README.md).

- Verify InfluxDB data after the 00:17 UTC standby timeouts. Replication returned HTTP 204, and
  both databases matched all 392 typed rows in the incident window. See the
  [writer, storage, and data checks](tmp/tasks/dev/influx-wal-0017-20261130-Ta3PtxDW/README.md).

- Restore Fiona placement for East alert-audit backups. The full backup and independent restore
  matched both table fingerprints. The live schedule and registry match the reviewed change.
  See the
  [restore and placement checks](tmp/tasks/dev/fiona-east-placement-20261130-6dJdrlNB/README.md).

- Verify the 01:31 UTC East alert-audit backup. The isolated restore recovered 6,228 audit
  events and matched both table fingerprints. All three monitoring routes matched the native
  completion time. See the
  [scheduled restore](tmp/tasks/dev/east-audit-0131-20261130-YMZYPY42/README.md).

- Prune 217 completed entries from the Map, Sensors, Splat, and YOLO task lists. Keep open
  subtasks and outstanding review requirements in their task lists.

- Prune completed recovery and verification steps from the project TODO. Keep the open
  monitoring, storage, and publication checks with their evidence links.

- Restore USD placement for Dagster health checks. Two native probes passed during an active
  ODM run. The live schedule and registry match the reviewed scope. See the
  [workload and placement checks](tmp/tasks/dev/usd-dagster-review-20261130-M8R8HKBF/README.md).

- Verify the 01:21 UTC Central alert-audit backup. The isolated restore recovered 6,228 audit
  events and matched both table fingerprints. Both replicas and the public route matched the
  native completion time. See the
  [scheduled restore](tmp/tasks/dev/central-audit-0121-20261130-VYuvNWUe/README.md).

- Trace the 01:11 UTC West alert-audit backup failure. The host lacked the NVIDIA container
  runtime at startup. A later probe on the same host encrypted a fresh snapshot and verified
  both private object versions. The 02:11 observer is active. See the
  [startup and readback checks](tmp/tasks/dev/west-audit-failed-0111-20261130-Io7LBzFz/README.md).

- Verify the 01:00 UTC West and Central InfluxDB metadata snapshots. Both scheduled readers
  matched the original snapshots on their read-only destination claims. All three monitoring
  routes matched the four completion times. See the
  [snapshot and readback checks](tmp/tasks/dev/influx-metadata-0100-20261130-So3Ur5sN/README.md).

- Verify Dagster recovery after the 00:50 UTC health failure. The archived log shows an HTTP
  500 from GraphQL before the Pod eviction. The 01:00 scheduled check passed, and all three
  monitoring routes cleared the failure alert. See the
  [failure and recovery checks](tmp/tasks/dev/dagster-health-0050-20261130-GDUuFhm8/README.md).

- Arm verification for the 04:13 UTC East Dagster artifact backup. The observer checks the
  original scheduled writer and waits for its receipt. Kubernetes admitted a dry run for the
  destination-only reader on a separate node. See the
  [observer and admission checks](tmp/tasks/dev/east-dagster-native-1130-EMm91Xzn/README.md).

- Verify the 00:31 UTC East alert-audit backup. The isolated restore recovered 6,225 audit
  events and matched both table fingerprints. Both replicas and the public monitoring route
  reported the native completion time. See the
  [scheduled restore](tmp/tasks/dev/east-audit-0031-20261130-sQ2BB2jZ/README.md).

- Verify the 00:21 UTC Central alert-audit backup. The isolated restore recovered 6,225 audit
  events and matched both table fingerprints. All three monitoring routes reported the native
  completion time. See the
  [scheduled restore](tmp/tasks/dev/central-audit-0021-20261130-MHaGmzDe/README.md).

- Verify alert delivery after the Chico node hold. All 16 minute slots from 00:03 through 00:18
  UTC completed. Both audit databases matched one SMTP acceptance for each of the 35 firing IHV
  Job UIDs. See the
  [schedule and delivery audit](tmp/tasks/dev/bridge-posthold-audit-20261130-F7amwXtG/README.md).

- Verify the 00:11 UTC West alert-audit backup. The isolated restore recovered 6,225 audit
  events and matched both table fingerprints. All three monitoring routes matched the
  completion time. See the
  [scheduled restore](tmp/tasks/dev/west-audit-0011-20261130-AAlzuMtI/README.md).

- Verify the midnight West and Central InfluxDB metadata snapshots. Each scheduled reader
  verified its writer's snapshot from the read-only destination claim. All three monitoring
  routes matched the native completion times. See the
  [snapshot and readback checks](tmp/tasks/dev/influx-metadata-0000-20261130-GHxhKAmG/README.md).

- Hold Chico DGX node 01 for alert email after repeated runtime image-pull failures. The
  scheduled bridge resumed on the Berkeley host and reconciled 40 alerts. See the
  [incident and recovery checks](tmp/tasks/dev/bridge-deadline-2351-20261129-9xxRVtmI/README.md).

## 2026-11-29

- Arm the next InfluxDB standby timeout observer. Both monitoring replicas saw no new writer
  timeouts or HTTP 500 writes from 15:20 through 23:43 UTC. The successor waits for the
  original observer to finish and uses its final counter. See the
  [rollover and standby checks](tmp/tasks/dev/influx-observer-handoff-20261130-Z6rsmx7h/README.md).

- Verify the 23:10 through 23:30 UTC PurpleAir deliveries. InfluxDB and both ThingsBoard
  database copies matched all three source hashes. The native Kafka partition checks returned
  zero findings. See the
  [delivery and broker checks](tmp/tasks/dev/purpleair-2330-20261129-PL2UF1iG/README.md).

- Verify live Sage H02A delivery after the query timeouts. The maintained check validated 97
  recent records. Two machines then retrieved the same 79 records for one fixed window. See the
  [delivery check](tmp/tasks/dev/sage-delivery-2335-20261129-1qoHf2tS/README.md).

- Verify the 23:31 UTC East alert-audit backup. The isolated restore recovered 6,225 audit
  events and matched both table fingerprints. All three monitoring routes matched the native
  completion time. See the
  [scheduled restore](tmp/tasks/dev/east-audit-2331-20261129-yiWnbs8M/README.md).

- Verify the 23:21 UTC Central alert-audit backup. The isolated restore recovered 6,225 audit
  events and matched both table fingerprints. All three monitoring routes matched the native
  completion time. See the
  [scheduled restore](tmp/tasks/dev/central-audit-2321-20261129-cxSdVnmo/README.md).

- Verify both scheduled Big 1 processor handoffs. The native Jobs matched the reviewed plan
  versions and used two of three slots. See the
  [native handoffs](tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/processor-handoffs-2320.json).

- Verify the June 8 and June 17 Big 1 metadata on the original scratch claim. The read-only
  reader verified six reports per date, with 585 and 547 complete spectral families. See the
  [metadata readback](tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md#metadata-report-readback).

- Remove the legacy Kubernetes TLS startup hook from both Dagster image recipes. The full
  repository gate and CI input checks passed. Publishing and deployment remain pending. See the
  [source and release checks](tmp/tasks/map/dagster-strict-tls-20261129-Vmr7xmQ7/README.md).

- Verify strict Kubernetes API certificate validation after the chain changed. Both local
  Python SDKs and both Dagster services read the current Big 1 metadata Jobs with strict
  verification and matched their UIDs. See the
  [chain and SDK checks](tmp/tasks/map/local-kubernetes-tls-20261129-KfWjA6OO/README.md).

- Restart memory underutilization timers when a replacement Pod takes the same name. Both
  monitoring replicas replayed the East and Pacific replacements. The live rollout preserved
  existing PostgreSQL timers. See the
  [rule and delivery checks](tmp/tasks/dev/tb-database-sizing-20261129-noxSrr4K/timer.md).

- Reduce the East and Pacific TimescaleDB memory requests and limits from 12 GiB to 10 GiB.
  Both standbys kept their original claims and resumed TLS replication. The qualified promotion
  test peaked at 5.73 GiB. See the
  [promotion and rollout checks](tmp/tasks/dev/tb-database-sizing-20261129-noxSrr4K/README.md).

- Bound XMP reads in new ODM metadata Jobs when the full packet fits in the first 64 KiB. The
  native parser returned identical metadata for six Big 1 TIFFs. The full repository checks
  passed. See the
  [native comparisons and tests](tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/xmp-prefix/README.md).

- Verify the live June 8 and June 17 Big 1 admissions. The scheduled run admitted 585 and 547
  families. A separate read matched both new admission hashes and all six live neighboring
  hashes. See the
  [admission and readback checks](tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md).

- Verify the scheduled East Qdrant snapshot at the staged resource budget. The restore
  recovered all 19,923 points, and peak memory was 576.5 MiB. See the
  [East restore and query checks](tmp/tasks/dev/qdrant-east-budget-2056-20261129-nmvCWUUT/README.md).

- Verify the 20:31 UTC East alert-audit backup and the 20:32 UTC metrics proxy OOM. The restore
  recovered 6,225 events. Both replicas reset 72 shared Job timers and kept the 39 checked IHV
  Job and standby timers. See the
  [restore and alert checks](tmp/tasks/dev/east-audit-2031-20261129-UNYmdXfQ/README.md).

- Verify TCP acknowledgments in the Fullerton CVAT TLS timeout. All four default attempts had
  acknowledgments for the full ClientHello and received zero TLS bytes. See the
  [socket counters](tmp/tasks/dev/fullerton-cvat-tcp-acks-2029-20261129-hGEH3gEF/README.md).

- Reproduce the Fullerton CVAT backup TLS timeout. All ten default attempts failed, and all ten
  smaller-segment attempts passed. The backup placement hold remains active. See the
  [paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md).

- Verify the 20:21 UTC Central alert-audit backup. Both private versions matched, and the
  isolated restore recovered 6,225 audit events. All three monitoring routes reported the
  native completion. See the
  [scheduled restore](tmp/tasks/dev/central-audit-2021-20261129-Lpwlx2ag/README.md).

- Reduce Map sensor ingestion requests by one CPU and 1 GiB across both replicas. The rollout
  kept at least two ready endpoints, and PostgreSQL confirmed live ChirpStack writes. See the
  [usage and rollout checks](tmp/tasks/dev/service-resource-review-2012-20261129-F87QkDGs/README.md).

- Verify the 20:00 UTC West and Central InfluxDB metadata snapshots. Both readers verified the
  exact snapshots, and all three monitoring routes matched the native completion times. See the
  [writer and readback checks](tmp/tasks/dev/influx-metadata-2000-20261129-ppvysIKI/README.md).

- Verify the published mirror image at one CPU and 2 GiB. A Kubernetes fixture checked 998,928
  empty files and peaked at 1,896 MiB with zero limit hits or OOM events. See the
  [native fixture result](tmp/tasks/dev/mirror-full-size-ci-1951-20261129/README.md).

- Qualify an 8 GiB dry run for the extra West ThingsBoard recovery copy. The live budget
  remains 12 GiB while its RBD pool has degraded placement groups. See the
  [memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md).

- Reduce anonymous readings API requests by 300 millicores and 640 MiB across both replicas.
  Both replacements passed direct probes and returned the same public data. See the
  [usage and rollout checks](tmp/tasks/dev/readings-api-requests-1938-20261129/README.md).

- Recheck the June 8 Big 2 processor approval. The live metadata UID and server dry run matched
  the reviewed plan. The scheduled handoff still needs approval. See the
  [approval preflight](tmp/tasks/dev/june8-big2-approval-1931-20261129/README.md).

- Verify the 19:31 UTC East alert-audit backup. The independent restore matched both table
  fingerprints and recovered 6,225 audit events. See the
  [scheduled restore](tmp/tasks/dev/east-audit-1931-20261129/README.md).

- Verify the two Big 1 plan versions against the production catalog. June 8 Big 3 keeps the
  same selection under its existing production dataset ID. See the
  [catalog and plan checks](tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md).

- Verify the 19:21 UTC Central alert-audit backup. Both private versions and table fingerprints
  matched. The restore recovered 6,225 audit events. See the
  [scheduled restore](tmp/tasks/dev/central-audit-1921-20261129/README.md).

- Verify the 18:00 and 19:00 UTC West and Central InfluxDB metadata snapshots. All four
  read-only checks verified the exact snapshots. The three monitoring routes matched all eight
  native completion times. See the
  [snapshot and readback checks](tmp/tasks/dev/influx-metadata-1900-20261129/README.md).

- Verify that both Prometheus replicas again report all four standby memory warnings. Neither
  audit database recorded a new SMTP acceptance for those warnings. See the
  [replica and delivery checks](tmp/tasks/dev/standby-warning-gap-1653-20261129-myOjhU/README.md).

- Install the two reviewed Big 1 checkpoints and their bound policy. A separate Pod verified
  all new and original file hashes. The first scheduled worker passed. Both source reports
  remain held until their review turns. See the
  [live checkpoint handoff](tmp/tasks/dev/big1-activation-20261129-hyNSJi6m/README.md).

- Recheck both regional media Jobs. The East reader advanced 734.13 GB at 49.03 MB/s. The
  Pacific writer still waits on CephFS metadata. Both daily schedules remain suspended. See the
  [live progress checks](tmp/tasks/dev/regional-mirror-wait-1910-20261129/README.md).

- Deploy the published Big 1 Dagster runtime and launcher image. The Map code location loaded,
  and scheduler and queue heartbeats passed. See the
  [runtime rollout](tmp/tasks/dev/big1-dagster-rollout-20261129-ywJ9Ym4P/README.md).

- Restore the 18:31 UTC East alert-audit backup. Both private versions and both table
  fingerprints matched. All three monitoring routes matched the native completion. See the
  [scheduled restore](tmp/tasks/dev/east-audit-1831-20261129-ow9_nx5c/README.md).

- Verify the published Dagster image for the two held Big 1 surveys. The native Job matched all
  three workflow hashes. The deployment and run launcher dry runs passed. See the
  [release verification](tmp/tasks/dev/big1-ci-image-20261129-pmD4O1lo/README.md).

- Restore the 18:21 UTC Central alert-audit backup. Both private versions and both table
  fingerprints matched. All three monitoring routes matched the native completion. See the
  [scheduled restore](tmp/tasks/dev/central-audit-1821-20261129-q1auuqjq/README.md).

- Trace the 17:24 UTC metrics proxy OOM kill. Both replicas reset 72 shared Job-failure timers.
  All 35 IHV terminal alerts kept their timers. See the
  [timer and delivery checks](tmp/tasks/dev/shared-job-timer-20261129-h8eASqyW/README.md).

- Locate the Pacific mirror stall after its verification binding and before initial transfer. A
  separate node confirmed the exclusive lock. See the
  [session and lock checks](tmp/tasks/dev/pacific-relay-stage-20261129-kvpg78xg/README.md).

- Arm a guarded standby backup for the November 30 East CVAT schedule. Kubernetes accepted the
  dry run. Twelve handoff tests passed. See the
  [observer and checks](tmp/tasks/dev/east-cvat-catchup-1130-va_ypiq4/README.md).

- Verify the East CVAT backup image after the NRP ingress recurrence. Both prior hosts pulled
  the exact digest and passed the runtime checks. See the
  [image and DNS checks](tmp/tasks/dev/cvat-east-registry-1750-20261129-2WG8ZY/README.md).

- Verify Pacific mirror metadata on an alternate node. The original writer retained its lock.
  Kubernetes admitted the suspended alternative writer preview. See the
  [metadata and admission checks](tmp/tasks/dev/pacific-alternate-metadata-1743-20261129-FAlw4O/README.md).

- Reproduce NRP ingress timeouts on the published IPv4 peer. Six authoritative servers returned
  the intermittent peer, and the alternate answered all six pinned workstation checks. Both
  internal monitoring replicas were ready. See the
  [DNS recurrence and route checks](tmp/tasks/dev/ingress-peer-recurrence-1741-20261129-ajTfKf/README.md).

- Verify the 17:30 UTC West and Central InfluxDB metadata snapshots. Both scheduled readers
  verified the exact writer snapshots. See the
  [writer and readback checks](tmp/tasks/dev/influx-metadata-1730-20261129-ooYg9O/README.md).

- Start ChirpStack from the restored November 29 database and state. Four Studio ciphertexts
  matched the verified East copies. The isolated API matched all 11 applications and 27
  devices. See the
  [combined application restore](tmp/tasks/dev/chirpstack-east-app-drill-20261129-Bb9qg7/README.md).

- Restore the 17:31 UTC East alert-audit backup. Both private versions and both table
  fingerprints matched. The restore recovered 6,225 events. See the
  [scheduled restore](tmp/tasks/dev/east-audit-1731-20261129-ZCVAHW/README.md).

- Restore the current East ChirpStack Redis and MQTT state files. Redis loaded 3,118 keys. Both
  Mosquitto brokers passed a local QoS 1 delivery check. See the
  [state restore](tmp/tasks/dev/chirpstack-east-state-restore-20261129-l55cda/README.md).

- Restore the current East ChirpStack integration archive. The isolated PostgreSQL restore
  recovered 772,700 application events and 965,547 gateway frames. See the
  [integration restore](tmp/tasks/dev/chirpstack-east-integration-restore-20261129-B3ypKZ/README.md).

- Restore the 17:21 UTC Central alert-audit backup. Both private versions and both table
  fingerprints matched. The restore recovered 6,225 events. See the
  [scheduled restore](tmp/tasks/dev/central-audit-1721-20261129-aaK3P5/README.md).

- Restore the current ChirpStack core database from the East archive. The disposable restore
  recovered 25 table data entries, including 11 applications and 27 devices. See the
  [core restore](tmp/tasks/dev/chirpstack-east-core-restore-20261129-z5gtgu/README.md).

- Verify the 17:00 UTC West and Central InfluxDB metadata snapshots. Both scheduled readers
  verified their exact snapshots with zero problems. See the
  [writer and readback checks](tmp/tasks/dev/influx-metadata-1700-20261129-tcYtr3/README.md).

- Check live CVAT dependencies from the alternate West node. PostgreSQL passed a read-only TLS
  query, Redis and Kvrocks answered PING, and the policy service returned HTTP 200. See the
  [native dependency checks](tmp/tasks/dev/cvat-tide-live-dependencies-20261129-Jy7gIs/README.md).

- Verify CVAT startup on the alternate West node. The isolated Job returned three HTTP 200
  responses through nginx in 97 seconds. The production endpoint stayed on its original Pod.
  See the
  [startup and public checks](tmp/tasks/dev/cvat-alternate-startup-20261129-wv7oZ4/README.md).

- Verify standby memory warning delivery through a Prometheus replica timer split. The bridge
  kept all four warnings active, and both audit databases found zero new SMTP acceptances for
  them. See the
  [replica and delivery checks](tmp/tasks/dev/standby-warning-gap-1653-20261129-myOjhU/README.md).

- Verify the 16:21 UTC Central alert-audit backup. A separate reader verified both private
  versions. The isolated restore matched both table fingerprints and recovered 6,225 events.
  See the [scheduled restore](tmp/tasks/dev/central-audit-1621-20261129-7N0kYb/README.md).

- Set the coordinated East and Pacific mirror reader budget to one CPU and 2 GiB per Pod.
  Server dry runs admitted both rendered plans. See the
  [render and admission checks](tmp/tasks/dev/mirror-reader-budget-20261129-FylR9E/README.md).

- Measure mirror checksum throughput with one CPU per reader. Five Jobs on the published image
  verified the 396-file sample in both regions. West read at 250.56 MB/s and East read at
  146.07 MB/s. See the
  [native read checks](tmp/tasks/dev/mirror-one-cpu-throughput-20261129-QlvhKF/README.md).

- Restore the 16:31 UTC East alert-audit backup. The isolated restore matched both table
  fingerprints and recovered 6,225 events. See the
  [scheduled restore](tmp/tasks/dev/east-audit-1631-20261129-EMu0rm/README.md).

- Verify server admission for the coordinated East mirror on the published image. The candidate
  requests one CPU and 2 GiB per reader. Its combined CPU request is seven. Both live schedule
  holds remain in place. See the
  [admission and hold checks](tmp/tasks/dev/east-mirror-ci-schedule-20261129-IdFSmA/README.md).

- Deploy the alert bridge state read retry. The 16:25 UTC scheduled Job ran on the GitLab CI
  digest and reconciled 41 firing alert series. See the
  [publication and rollout checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md).

- Verify GitLab CI publication of the bridge retry and mirror readback images. Both receipts
  match protected main and the reviewed input hashes. The mirror image passed an isolated
  destination readback. See the
  [pipeline and image checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md).

- Verify the 16:00 UTC West and Central InfluxDB metadata snapshots. Both scheduled readers
  verified the exact snapshots and reported zero problems. See the
  [writer and readback checks](tmp/tasks/dev/influx-metadata-1600-20261129-xV3Oxp/README.md).

- Explain the shared 12-hour warnings for the East and Pacific mirror Jobs. East continued its
  checksum reads. Pacific still waits on CephFS metadata. See the
  [warning and worker checks](tmp/tasks/dev/mirror-age-warning-20261129-1tpyju/README.md).

- Test the pinned metrics proxy with two synthetic scrapes starting about 1.19 seconds apart.
  The proxy completed both at 40 MiB and 64 MiB. See the
  [isolated proxy checks](tmp/tasks/dev/ksm-aligned-scrapes-20261129-CDPk6S/README.md).

- Verify recovery from the 15:17 UTC InfluxDB standby timeouts. Replication returned HTTP 204.
  Both databases matched 463 typed rows across 33 measurements. See the
  [replication and readback checks](tmp/tasks/dev/influx-standby-recurrence-1517-20261129-omqUCE/README.md).

- Match four more shared metrics proxy OOM kills to scrape failures on both replicas. Both
  replicas kept all four standby warning timers through 120 scrapes after the boundary fix. See
  the [scrape and delivery comparison](tmp/tasks/dev/ksm-proxy-1556-20261129-SZtSSc/README.md).

- Trace three ChirpStack archive monitor deadlines after the Haosu-09 reboot. Both 08:03 UTC
  schedules passed. Neither replica recorded a firing archive stale alert. See the
  [monitor and host timeline](tmp/tasks/dev/chirpstack-deadman-0801-20261129-WHFHBr/README.md).

- Restore the November 28 scheduled East CVAT backup through the application. The drill matched
  25 tasks, 4,498 shapes, and two exact PNGs. It wrote and exported a test annotation within
  the isolated fixture. See the
  [application checks](tmp/tasks/dev/east-cvat-natural-app-20261128-76kZ4b/README.md).

- Trace the 08:01 UTC CVAT autoscaler deadline to the same post-reboot host as the email bridge
  failure. The next scheduled autoscaler completed at 08:11:47 UTC. See the
  [host and recovery timeline](tmp/tasks/dev/cvat-autoscaler-0801-20261129-ajExWe/README.md).

- Verify alternate West storage access for the CVAT backend. Both original claims mounted
  read-only on `rci-tide-cpu-03.sdsu.edu`. The placement patch passed server dry run. The live
  backend kept its ready endpoint. See the
  [mount and placement checks](tmp/tasks/dev/cvat-alternate-west-20261129-mctwLt/README.md).

- Verify the 15:31 UTC East alert-audit restore and correlate two CVAT backend restarts with
  host reboots. The backup restore recovered 6,225 events. CVAT returned HTTP 200 on all six
  current API checks. See the
  [restore and node timeline](tmp/tasks/dev/east-audit-1531-20261129-cQk4Pm/README.md).

- Reconstruct the manager Pod replacement before the November 25 Kueue outage. Both monitoring
  replicas recorded Deployment generation 10 throughout the window. See the
  [rollout and Pod history](tmp/tasks/dev/kueue-rollout-history-20261129-vYP176/README.md).

- Verify a combined release branch for the bridge retry and mirror readback fix. All 60 focused
  tests passed, and both CI image input hashes matched the individual releases. Publication
  needs GitLab Maintainer access. See the
  [combined release checks](tmp/tasks/dev/combined-release-auth-20261129-r4I4p2/README.md).

- Verify the 15:21 UTC Central alert-audit backup and recheck the East CVAT image pull. The
  Central restore recovered 6,225 audit events and matched both table fingerprints. Fiona
  pulled the exact East CVAT backup image and passed its runtime checks. See the
  [restore and same-node pull evidence](tmp/tasks/dev/central-audit-1521-20261129-lEaZSt/README.md).

- Recheck the Kafka portal memory formula after another container lifetime aged out. It
  returned 81.9% for two lifetimes and 41.21% for the active container. See the
  [current RSS and age-out check](tmp/tasks/dev/kafka-portal-1519-20261129-NRQW4D/README.md).

- Verify the 15:11 UTC West alert-audit backup. A separate reader verified both private
  versions. An isolated restore matched both table fingerprints and recovered 6,225 events. All
  three monitoring routes matched the original completion. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-1511-20261129-VOUnmK/README.md).

- Verify terminal Job delivery against both audit database copies. All 35 firing alerts matched
  their native UIDs and one SMTP acceptance each. Both database copies matched all 65 terminal
  UIDs in the nine-day window. See the
  [regional delivery comparison](tmp/tasks/dev/terminal-delivery-1513-20261129-7qBz5h/README.md).

- Recheck the four held CASPAR Jobs and their approved image lists. The qualified candidate
  claim remains Bound. A server dry run rejected an image change in the original suspended
  Job's immutable template. See the
  [live holds and dry run](tmp/tasks/dev/caspar-hold-recheck-20261129-0RPQck/README.md).

- Verify the 15:00 UTC West and Central InfluxDB metadata snapshots. Both 15:07 readers
  verified the exact writer snapshot from its read-only destination claim. See the
  [scheduled writers and readback](tmp/tasks/dev/influx-metadata-1500-20261129-zlk9aJ/README.md).

- Compare seven-day ThingsBoard database memory peaks with the standby warnings. The
  CloudNativePG primary reached 12.54 GiB total. Replica 1 still uses its earlier timer
  restart. See the
  [memory and timer checks](tmp/tasks/dev/database-memory-7d-20261129-ub9rIh/README.md).

- Recheck authoritative NRP DNS after the ingress timeouts. All six servers returned the
  working IPv4 address to the workstation. Default routes worked from all three test sources.
  Forced requests to the old IPv4 address still timed out. See the
  [authoritative DNS and TLS comparison](tmp/tasks/dev/ingress-dns-convergence-20261129-wbN8R6/README.md).

- Check East mirror readback progress against its deadline. The original reader averaged 56.78
  MB/s over 39 minutes and recorded zero memory limit or OOM events. Pacific still waits on
  CephFS metadata. See the
  [deadline and resource check](tmp/tasks/dev/mirror-deadline-20261129-wDILOd/README.md).

- Verify the 14:11 UTC West alert-audit backup. A separate read verified both private object
  versions. An isolated restore matched both table fingerprints and recovered 6,225 events. All
  three monitoring routes matched the original completion. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-1411-20261129-nzQsqQ/README.md).

- Replay the shared waiting rule against two failed CI Pods. Both replicas reported 112 false
  waiting samples for each Pod. The candidate removed those results while the Job failure
  remained visible. See the
  [24-hour replay](tmp/tasks/dev/terminal-waiting-recheck-20261129-mtpgjn/README.md).

- Arm a readback fallback for the November 30 East CVAT backup. The fallback checks the
  original scheduled Job and its receipt before using the alternate East endpoint. Six fixture
  checks passed. See the
  [timeout replay and fallback](tmp/tasks/dev/east-cvat-readback-fallback-20261129-HQXm7r/README.md).

- Recheck ConfigMap cleanup holds. The rollback revisions and held workloads still reference
  their ConfigMaps. The project account still lacks access to complete the template search. See
  the [live dependency recheck](tmp/tasks/dev/retained-configmaps-20261129-dDkRSY/README.md).

- Verify the 14:31 UTC East alert-audit backup. An isolated restore matched both table
  fingerprints and recovered 6,225 audit events. All three monitoring routes matched the
  original Job completion. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-1431-20261129-o36UnY/README.md).

- Trace the legacy ThingsBoard MQTT hostname. Its ingress points to a retired Service. The
  production load balancer returned an MQTT CONNACK on port 1883. See the
  [live route comparison](tmp/tasks/dev/thingsboard-mqtt-route-20261129-POfsfn/README.md).

- Verify the 14:10, 14:20, and 14:30 UTC PurpleAir deliveries. Independent reads matched all
  three source hashes in InfluxDB and both ThingsBoard database copies. See the
  [native Jobs and readback](tmp/tasks/dev/purpleair-delivery-1430-20261129-KVs8pM/README.md).

- Trace the ThingsBoard Kafka rollout warning to a node exclusion in an `OnDelete` template.
  All three brokers ran on other hosts. Kafka reported zero unavailable, under-replicated, or
  below-minimum-ISR partitions. See the
  [native and rule checks](tmp/tasks/dev/kafka-rollout-alert-20261129-gWluDx/README.md).

- Verify InfluxDB standby recovery through 14:25 UTC. Both replicas recorded zero new writer
  timeouts or HTTP 500 writes after 10:58 UTC. The standby completed 3,111 more RBD writes, and
  the primary reported HTTP 204. See the
  [extended standby check](tmp/tasks/dev/influx-stability-1425-20261129-IorsDoa8/README.md).

- Verify the 14:21 UTC Central alert-audit backup. A separate reader verified both private
  object versions, and an isolated restore matched both table fingerprints and recovered 6,225
  audit events. All three monitoring routes matched the native completion. See the
  [scheduled restore and monitoring checks](tmp/tasks/dev/central-audit-1421-20261129-0muJDHyX/README.md).

- Verify the latest 20 direct ODM batch runs and the live West survey journal. All sampled runs
  succeeded. The stable journal parsed 55 products, including one recorded failure. Its SHA-256
  differs from a zero-filled file of the same size. See the
  [live Dagster and journal checks](tmp/tasks/dev/dagster-direct-live-1418-20261129-fQy02sDg/README.md).

- Audit live hostname exclusions before the November 30 review. The registry matched Git. All
  46 checked workload definitions covered their source exclusions. The Dagster launcher and
  CVAT Redis matched their profiles. See the
  [live placement audit](tmp/tasks/dev/node-exclusion-recheck-1410-20261129-NmsgiI1h/README.md).

- Verify the 14:00 UTC West and Central InfluxDB metadata snapshots. Both writers completed.
  The 14:07 scheduled readers opened the latest Bolt files from read-only destination claims
  and reported zero problems. See the
  [scheduled writers and readback](tmp/tasks/dev/influx-metadata-1400-20261129-nfJh762M/README.md).

- Audit terminal Job alerts after the memory rule rollout. All 35 firing alerts matched one
  native failed Job UID, one saved acknowledgment, one capture receipt, and one SMTP acceptance
  each. The nine-day audit found no duplicates across 65 terminal Job UIDs. See the
  [current reconciliation](tmp/tasks/dev/terminal-delivery-1400-20261129-U84zDYMx/README.md).

- Preserve standby memory warning timers at the exact two-minute snapshot cutoff. The replay
  passed at the boundary and after fresh data returned. Both Prometheus replicas and the public
  route loaded the updated rules. Both replicas kept all four existing alert timers. See the
  [trace, regression, and rollout](tmp/tasks/dev/memory-snapshot-boundary-20261129-xFFmy8da/README.md).

- Reproduce the public Prometheus route timeout. The old ingress address failed five of six
  checks across the workstation and two Pods. The alternate passed all six. The workstation and
  a fresh DNS query returned different IPv4 addresses. See the
  [DNS and peer checks](tmp/tasks/dev/urgent-waits-1336-20261129-zCoPr3Qj/README.md).

- Verify the 13:31 UTC East alert-audit backup. A separate reader verified both private object
  versions. An isolated restore matched both table fingerprints and recovered 6,225 audit
  events. All three monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-1331-20261129-lcC3kNqY/README.md).

- Verify the 13:21 UTC Central alert-audit backup and warning recovery. A separate reader
  verified both private object versions. An isolated restore matched both table fingerprints
  and recovered 6,224 audit events. All three monitoring routes cleared the warning. SMTP
  accepted one failure and one recovery email. See the
  [scheduled restore and recovery](tmp/tasks/dev/central-audit-1321-20261129-eTCaTmbv/README.md).

- Verify the 13:11 UTC West alert-audit backup. A separate reader matched both private object
  versions. An isolated restore matched both table fingerprints and recovered 6,224 audit
  events. All three monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-1311-20261129-jPtVk9O4/README.md).

- Verify the East CVAT schedule warnings and pinned image. SMTP accepted one email for each
  warning. The backup image and tools ran on both tested hosts. An older registry peer still
  timed out from the original host. See the
  [warning and image checks](tmp/tasks/dev/east-cvat-preflight-20261129-2SPxQCfV/README.md).

- Restore Central audit backup coverage through a standalone catch-up. An independent restore
  recovered 6,224 events and matched both table fingerprints. Both failed upload prefixes had
  zero versions. The 13:21 UTC scheduled run remains open. See the
  [catch-up and restore proof](tmp/tasks/dev/central-audit-recovery-1301-20261129-8SQGUaz3/README.md).

- Right-size both alert-audit API Pods to 500 millicores and 512 MiB each. The change freed one
  CPU and 3 GiB of requested memory. Both new replicas passed live readiness and database
  checks. See the
  [resource and rollout checks](tmp/tasks/dev/alert-audit-sizing-20261129-7PW06ZZj/README.md).

- Compare signed and unsigned HEAD requests to the same Central backup object. Both requests
  completed TLS and timed out on both tested peers. Both monitoring replicas identified one
  HAProxy Pod with counter increases in both failed upload windows. See the
  [request and gateway checks](tmp/tasks/dev/central-audit-1221-20261129-ZUK20Uiq/followup-1237.md).

- Verify the 12:31 UTC East alert-audit backup. A separate reader matched both private object
  versions, and an isolated restore matched both table fingerprints. The restore recovered
  6,221 audit events. All three monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-1231-20261129-GzgVmUlI/README.md).

- Trace the 12:21 UTC Central alert-audit backup and its catch-up to two upload failures. The
  signed read checks also timed out. SMTP accepted one failure notification. See the
  [backup and transport checks](tmp/tasks/dev/central-audit-1221-20261129-ZUK20Uiq/README.md).

- Trace the CPU throttling alerts to the TimescaleDB SQL readiness probe and GitLab runner
  manager. Both used less than 8 millicores in the highest five-minute sample. Five native SQL
  checks passed. The latest CI pipeline finished before the runner alert started. See the
  [alert and workload checks](tmp/tasks/dev/cpu-throttling-20261129-J9IBWbWE/README.md).

- Prepare one retry for a Kubernetes timeout while the bridge reads saved alert state. A state
  write gets one attempt. The package recovered the saved state on Linux after a real socket
  timeout. GitLab publication remains open. See the
  [state read retry checks](tmp/tasks/dev/bridge-state-get-retry-20261129-XKLWGnno/README.md).

- Trace the 11:45 UTC bridge failure to the Kubernetes API connection during state load. The
  next scheduled run succeeded. Read-only probes passed on the incident and recovery nodes. See
  the
  [failure and recovery checks](tmp/tasks/dev/bridge-failure-1145-20261129-6qFhducF/README.md).

- Verify the original East shared-media reader resumed its checksum pass. The same process
  reached 163.15 GB of logical reads. The Pacific seed still waits on CephFS metadata. See the
  [regional process and Job checks](tmp/tasks/dev/monitoring-rule-drift-1144-20261129-wK9AaGYT/regional-progress.md).

- Complete independent verification of the November 29 East Dagster artifact backup. The
  East-only reader matched all 138,064 files with zero differences. A separate reader matched
  the survey journal checksum and parsed all 55 records. See the
  [writer and independent readback](tmp/tasks/dev/east-dagster-1129-20261129-i4jb9EQy/reader-handoff.md).

- Enable the checked-in Splat no-Pod warning on the existing batch rule. Both replicas and the
  public route evaluated the new rule. Isolated Kubernetes Jobs verified the live bridge
  capture package and the delegated runner archive path. See the
  [live rule and native checks](tmp/tasks/dev/splat-admission-live-20261129-RaJMiyEu/README.md).

- Verify the 11:31 UTC East alert-audit backup. A separate restore matched both table
  fingerprints and recovered 6,220 audit events. Both monitoring replicas recorded the new
  result on successful scrapes, and all three routes matched by 11:32:41 UTC. See the
  [restore and scrape checks](tmp/tasks/dev/east-audit-1131-20261129-4ybFnVSL/scheduled-1131/README.md).

- Verify the 11:15 UTC Weather.gov sync. Independent reads matched 238 fields across 119 KSTS
  observations in both ThingsBoard copies. All three monitoring routes matched the scheduled
  completion. See the
  [source readback and monitoring checks](tmp/tasks/dev/weather-1115-20261129-AlDuX1Vd/README.md).

- Verify completion of the original East Dagster writer and startup of the independent reader.
  The writer matched 138,064 files. The reader mounted the East claim read-only and identified
  the same receipt and its survey journal. See the
  [writer completion and reader startup](tmp/tasks/dev/east-dagster-1129-20261129-i4jb9EQy/reader-handoff.md).

- Verify the 11:21 UTC Central alert-audit backup. Independent reads matched both private
  versions. The isolated restore matched both table fingerprints and recovered 6,220 audit
  events. All three monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/central-audit-1121-20261129-Qe0ozzLT/README.md).

- Trace the 11:02 UTC public readings API restart. Three liveness probes timed out during high
  host I/O pressure on Fiona. The other replica stayed available, and both API endpoints
  recovered. See the
  [probe, host, and public read checks](tmp/tasks/dev/readings-api-restart-1102-20261129-FWH4iA8R/README.md).

- Verify the 11:11 UTC West alert-audit backup. Independent reads checked both private object
  versions. The isolated restore matched both table fingerprints and recovered 6,220 audit
  events. All three monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-1111-20261129-ZLgW09nk/README.md).

- Prepare the mirror readback worker for GitLab release. The isolated commit has the verified
  image inputs and passes all 35 focused tests. Publication needs a GitLab maintainer. See the
  [release and authentication checks](tmp/tasks/dev/mirror-readback-release-20261129-IwkgbNQT/README.md).

- Verify the 10:40, 10:50, and 11:00 UTC PurpleAir deliveries. Independent reads matched all
  three observations in InfluxDB and both ThingsBoard copies. Kafka had no unavailable or
  under-replicated partitions. See the
  [independent reads and Kafka checks](tmp/tasks/dev/purpleair-delivery-1100-20261129-8KVtO4jB/README.md).

- Recheck both NRP ingress peers from the workstation and two cluster Pods. One peer timed out
  on 26 of 30 matched requests. The other returned HTTP for all 30. See the
  [11:01 peer comparison](tmp/tasks/dev/ingress-peer-recheck-1102-20261129-je2YqpZm/README.md).

- Verify four hours of InfluxDB standby recovery. Both monitoring replicas recorded no new
  writer timeouts or write HTTP 500 responses. The standby disk completed 3,516 writes, and
  replication returned HTTP 204. See the
  [replica and primary checks](tmp/tasks/dev/influx-stability-1053-20261129-5tCag9xK/README.md).

- Trace the 10:31 UTC East backup visibility delay and two earlier proxy OOM kills. Both
  replicas picked up the backup on their next successful scrape. All four database memory alert
  timers survived the earlier scrape gaps. See the
  [scrape timing and alert continuity](tmp/tasks/dev/east-backup-scrape-1047-20261129-jQeq0pne/README.md).

- Recheck ThingsBoard Kafka and database memory. Kafka reported zero unavailable or
  under-replicated partitions and zero below minimum ISR. The four memory underutilization
  alerts were on standbys. Their 24-hour working sets peaked below 0.66 GiB. The active
  PostgreSQL primary peaked at 9.21 GiB. See the
  [native partition and sizing checks](tmp/tasks/dev/chirpstack-east-1030-20261129-0Jy0JBGE/kafka-and-sizing.md).

- Verify the 10:30 UTC East ChirpStack archive copy. A separate reader matched all five SHA-256
  sidecars and verified 2.02 GB of ciphertext on the original claim. See the
  [copy and independent readback](tmp/tasks/dev/chirpstack-east-1030-20261129-0Jy0JBGE/README.md).

- Verify the 10:30 UTC PurpleAir retry and 35 firing terminal Job alerts. The retry matched the
  observation in both stores. All 35 alerts matched their native Job UIDs, acknowledgments,
  capture receipts, and one SMTP acceptance each. See the
  [delivery reconciliation and readback](tmp/tasks/dev/alert-delivery-1031-20261129-JVCJiJyW/README.md).

- Verify the 10:31 UTC East alert-audit backup. The isolated restore matched both table
  fingerprints and recovered 6,220 audit events from the verified private versions. All three
  monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-1031-20261129-Afci2XeT/scheduled-1031/README.md).

- Verify that the original East Dagster artifact writer entered the destination checksum pass.
  Its rclone read counter increased by 2.60 GB in 79 seconds. The receipt and independent
  readback remain pending. See the
  [destination checksum check](tmp/tasks/dev/central-redirect-recheck-20261129-uzrGVv8Q/east-writer.md).

- Verify the 10:21 UTC Central alert-audit backup and recheck the redirect path. The isolated
  restore matched both table fingerprints and recovered 6,220 audit events. All 12 matched
  requests passed on the current shared address. See the
  [restore evidence](tmp/tasks/dev/central-audit-1021-20261129-uBoaMRgf/README.md) and
  [route checks](tmp/tasks/dev/central-redirect-recheck-20261129-uzrGVv8Q/README.md).

- Match missing audit replica-lag data to its exact scrape target. An overlapping healthy Pod
  cannot hide a missing or stale lag metric. The alert keeps one identity per region. See the
  [overlap replay and rollout](tmp/tasks/dev/audit-lag-overlap-20261129-PBua953D/README.md).

- Verify the 10:11 UTC West alert-audit backup. Independent reads verified both private
  versions. An isolated restore matched both table fingerprints and recovered 6,220 audit
  events. Both named replicas and the public route matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-1011-20261129-95MnOYUs/README.md).

- Correct the East audit replica-lag warning. The primary must report a valid replay position
  for the same mirror and zero pending bytes before the rule clears the lag condition. Both
  named replicas and the public route verified the updated alert and the two recording rules.
  See the
  [rollout and replay checks](tmp/tasks/dev/east-audit-lag-rule-20261129-OPQ2Ymku/README.md).

- Compare four East alert-audit replica-lag alerts with the West primary's replay metrics. The
  primary reported zero replay bytes and seconds at the matching sample times. Native SQL later
  confirmed zero byte lag. See the
  [exporter and database comparison](tmp/tasks/dev/east-audit-lag-0943-20261129-aQULLk9o/README.md).

- Deploy the Kafka memory warning correction. It accounts for active file cache when scrape
  samples match and retains the original warning signal when cache evidence is incomplete. Both
  named replicas and the public route loaded the change. See the
  [replay and live rule checks](tmp/tasks/dev/kafka-cache-warning-20261129-0t0FLi8L/README.md).

- Verify the 09:31 UTC East alert-audit backup. An independent reader verified both private
  versions. The isolated restore matched both table fingerprints and recovered 6,220 events.
  All three monitoring routes matched the native completion. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-0931-20261129-OU345qC9/scheduled-0931/README.md).

- Measure Kafka broker 1 memory warning traffic. SMTP accepted five warnings and six
  recoveries. The working set peaked at 80.02% of the limit. Excluding active file cache put
  all 438 comparable warning samples below the threshold. See the
  [delivery audit and memory breakdown](tmp/tasks/dev/terminal-delivery-0917-20261129-D5OjpQsI/README.md).

- Verify the 09:21 UTC Central alert-audit backup. The independent reader verified both private
  versions. The isolated restore matched both table fingerprints and recovered 6,220 audit
  events. See the
  [restore and monitoring evidence](tmp/tasks/dev/central-audit-0921-20261129-bVLx57GT/README.md).

- Verify the 09:15 UTC Weather.gov sync. Both ThingsBoard copies matched 240 fields for 120
  KSTS observations. All three monitoring routes matched the scheduled completion. See the
  [source readback and scrape samples](tmp/tasks/dev/weather-0915-20261129-M0g5LV4l/README.md).

- Verify the 09:11 UTC West alert-audit backup. A separate reader verified both private object
  versions. The isolated restore matched both table fingerprints and recovered 6,220 audit
  events. See the
  [restore and monitoring evidence](tmp/tasks/dev/west-audit-0911-20261129-rOkfuoOU/README.md).

- Verify the 09:11 UTC direct ODM batch-state backup. An independent West S3 read matched the
  archive SHA-256 and restored all 158 files from the exact object version. See the
  [native Job and isolated restore](tmp/tasks/dev/direct-odm-backup-0911-20261129-mxxMOJex/README.md).

- Match the stalled Pacific writer mount to the original CSI subvolume. Both replicas report
  two client IDs on `mds.pacific-b`. The storage owner still needs the Tide-02 session and
  pending request. See the
  [mount and metadata service checks](tmp/tasks/dev/pacific-mds-route-0904-20261129-mtPFjst6/README.md).

- Verify the 09:00 UTC West nightly sorter and all three report objects by exact S3 version.
  The sorter inventoried 84,000 files and reused all 99 set results. Both replicas and the
  public route matched the native completion. See the
  [sorter and report checks](tmp/tasks/dev/sorter-0900-20261129-xaYKDMQW/README.md).

- Pass the full repository checks for the mirror readback metadata candidate. The exact commit
  passed 7,325 main tests and 174 Dagster tests, with nine skips. GitLab returned no pipeline
  for the candidate. See the
  [full gate and CI lookup](tmp/tasks/dev/mirror-metadata-full-gate-20261129-v5aJTDMN/README.md).

- Verify all three PurpleAir observations from the 08:40 and 08:50 UTC Jobs. The first 08:50
  Pod timed out on ThingsBoard, and its observation matched both telemetry stores. The retry
  delivered a newer observation. See the
  [native attempts and exact readback](tmp/tasks/dev/purpleair-delivery-0850-20261129-LvgRlFMI/README.md).

- Verify the 08:30 UTC East ChirpStack archive copy. A separate read-only Job verified all five
  encrypted files in the latest set. Both monitoring replicas and the public route matched the
  scheduled completion. See the
  [copy and readback evidence](tmp/tasks/dev/chirpstack-east-0830-20261129-RwFocc67/README.md).

- Verify the two independent regional S3 reads. Central downloaded 86,660 compute logs, and
  East downloaded 86,663. Both counts matched the scheduled writers. Each reader verified eight
  approval archive hashes. See the
  [terminal readback evidence](tmp/tasks/dev/regional-artifact-recheck-20261129-EcExkfIL/README.md).

- Verify the 08:31 UTC East alert-audit backup. A separate reader verified both private
  versions. The isolated restore matched both table fingerprints and recovered 6,220 audit
  events. Both named Prometheus replicas and the public route matched the native completion.
  See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-0831-20261129-k86aN1g8/scheduled-0831/README.md).

- Verify the 08:15 UTC Weather.gov sync. Both ThingsBoard database copies matched all 232
  fields for 116 KSTS observations. All three monitoring routes matched the completion. See the
  [source and database checks](tmp/tasks/dev/weather-0815-20261129-dJscmJWL/scheduled-0815/README.md).

- Match five scheduled deadlines to Haosu-09 runtime errors. All four affected schedules
  resumed. Both Prometheus replicas report the same container and sandbox error counts. See the
  [native Job and kubelet comparison](tmp/tasks/dev/haosu09-bridge-controls-20261129-MpOPTo76/README.md).

- Verify the scheduled alert-email bridge recovery after the 08:01 UTC deadline. The native
  08:12 Job reconciled 40 firing alert series. SMTP accepted one outage and one recovery email.
  See the
  [native timeline and delivery audit](tmp/tasks/dev/terminal-delivery-0810-20261129-4b2zHL1k/README.md).

- Verify the 08:11 UTC West alert-audit backup. Both private versions passed readback. The
  isolated restore matched both table fingerprints and recovered 6,219 events. See the
  [restore and monitoring evidence](tmp/tasks/dev/west-audit-0811-20261129-6Oq3JOMn/README.md).

- Verify three scheduled PurpleAir deliveries through 08:00 UTC. All three source hashes
  matched in InfluxDB and both ThingsBoard database copies. The native Kafka checks found zero
  partitions below minimum ISR. See the
  [delivery and broker checks](tmp/tasks/dev/purpleair-delivery-0800-20261129-UXkK3oTQ/README.md).

- Verify both scheduled regional artifact writers. Central matched 86,660 compute logs and East
  matched 86,663. Both matched eight approval archives. Start two destination-only readers. See
  the
  [writer and readback evidence](tmp/tasks/dev/regional-artifact-recheck-20261129-EcExkfIL/README.md).

- Pass the offline CVAT application drill for the November 29 East catch-up. The restored API
  matched 25 tasks and 4,498 shapes. Both East frames and the new test annotation passed the
  dataset export check. See the
  [full offline restore and production postflight](tmp/tasks/dev/east-cvat-full-drill-20261129-M6pe2qqo/README.md).

## 2026-11-28

- Verify the offline CVAT restore gateway with one exact East PNG. Complete and ranged reads
  matched the stored bytes. The gateway rejected the write. See the
  [gateway check](tmp/tasks/dev/east-cvat-app-drill-20261129-3ManRFT9/README.md).

- Verify login and restored task access on the November 29 East CVAT catch-up. The exact live
  image ran on a private local network and listed 25 restored tasks. See the
  [application checks](tmp/tasks/dev/east-cvat-app-drill-20261129-3ManRFT9/README.md).

- Verify that the original East Dagster writer reached receipt reconciliation. The first bulk
  copy and source checksum pass finished. Independent readback remains open. See the
  [native Job and copy stage](tmp/tasks/dev/east-dagster-reconcile-20261129-YJfBXeQs/README.md).

- Verify the 07:31 UTC East alert-audit backup. The exact-version read and isolated restore
  passed. Both table fingerprints matched, with 6,214 recovered audit events. See the
  [restore and scrape timing](tmp/tasks/dev/east-audit-0731-20261129-CT6TjNEm/scheduled-0731/README.md).

- Restore the November 29 East CVAT catch-up on disposable storage. All 69 logical table
  hashes, 64 sequences, four roles, and 56 backend files matched. See the
  [isolated restore](tmp/tasks/dev/east-cvat-bundle-restore-0731-20261129-X3MtxRLm/README.md).

- Verify the 07:15 UTC Weather.gov sync. Both ThingsBoard database copies match all 234 fields
  for 117 KSTS observations. All three monitoring routes match the native completion. See the
  [source and database checks](tmp/tasks/dev/weather-watch-0715-20261129-JNWJyyia/scheduled-0715/README.md).

- Verify the 07:21 UTC Central alert-audit backup. The exact-version read and isolated restore
  passed. Both table fingerprints matched, with 6,214 recovered audit events. See the
  [restore and monitoring checks](tmp/tasks/dev/central-audit-0721-20261129-enxQKN9G/README.md).

- Verify the East CVAT catch-up. The standalone Job completed, and a separate East reader
  checked both receipts, the encrypted bundle, and all 337 exact private object versions. See
  the
  [native completion and independent readback](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/fallback-readback/README.md).

- Verify the Pacific attachment rule candidate against both live replicas. Its only new result
  is the unused Tide-04 attachment. See the
  [full rule comparison](tmp/tasks/dev/pacific-attachment-recheck-0713-20261129-2ZhCxRor/README.md).

- Verify the 07:11 UTC West alert-audit backup. The exact-version read and isolated restore
  passed. Both table fingerprints matched, with 6,214 recovered events. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-0711-20261129-aieKECED/README.md).

- Start the standalone East CVAT catch-up after the original Job reached its deadline. The
  backup container started on the pinned host with the reviewed image. See the
  [native handoff checks](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/handoff.md).

- Restore the November 28 East CVAT database and backend on disposable storage. All 69 logical
  table hashes, 64 sequences, and 56 backend files matched. See the
  [isolated restore checks](tmp/tasks/dev/east-cvat-bundle-restore-0700-20261129-dykESy5V/README.md).

- Restore Kubernetes CLI access after the issuer timeout. The East CVAT fallback passed server
  dry run. A handoff watches the original Job before any fallback starts. See the
  [access recovery and fallback checks](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/fallback.md).

- Verify the second InfluxDB standby stall and recovery. The same RBD image paused again. Both
  databases matched 311 rows across that interval after replication recovered. See the
  [recurrence and readback](tmp/tasks/dev/influx-standby-recurrence-0646-20261129-DqaK3ufQ/README.md).

- Match the East CVAT backup pull timeout to the affected NRP ingress peer on UC Merced. A
  second Pod on the same node reproduced the timeout. See the
  [native and same-node checks](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/ingress.md).

- Identify the exact InfluxDB standby RBD image in the timeout window. Both replicas show 90
  seconds without an image write completion. The next 27 writes averaged 8.84 seconds. See the
  [image and OSD comparison](tmp/tasks/dev/influx-rbd-binding-0643-20261129-24lmA7mr/README.md).

- Verify the November 28 scheduled East CVAT backup. A separate reader checked both receipts,
  the encrypted bundle, and all 337 private object versions. See the
  [scheduled backup readback](tmp/tasks/dev/east-cvat-natural-1128-4hO0F1pq/README.md).

- Verify InfluxDB data across the standby timeout window. The two databases match all 509 rows
  from 46 measurements in the `ihv` bucket. See the
  [native readback](tmp/tasks/dev/influx-standby-readback-0638-20261129-vXMRtHFK/README.md).

- Verify the 06:31 UTC East alert-audit backup. A separate reader verified both private
  versions. The isolated restore matched both table fingerprints and recovered 6,212 events.
  See the
  [backup and monitoring checks](tmp/tasks/dev/east-audit-0631-20261129-7pxx3hCq/scheduled-0631/README.md).

- Trace six InfluxDB replication timeouts during a standby disk stall. Both replicas recorded
  12 writer timeouts and no disk write completions across 90 seconds. Replication recovered.
  See the [writer and disk evidence](tmp/tasks/dev/influx-wal-0607-20261129/README.md).

- Verify the three PurpleAir deliveries through 06:20 UTC. InfluxDB and both ThingsBoard
  database copies matched all three source hashes. Kafka reported zero partitions below minimum
  ISR. See the
  [delivery and broker checks](tmp/tasks/dev/purpleair-delivery-0620-20261129-3cvSGjCB/README.md).

- Reproduce NRP ingress peer timeouts from the workstation and two cluster Pods. The alternate
  address returned HTTP on all 30 requests. See the
  [three-source recheck](tmp/tasks/dev/ingress-peer-recheck-0625-20261129-TzgXC8YD/README.md).

- Verify the 06:21 UTC Central alert-audit backup. A separate reader verified both private
  versions. The isolated restore matched both table fingerprints and recovered 6,211 events.
  See the
  [backup and monitoring checks](tmp/tasks/dev/central-audit-0621-20261129-1iJ0pVIp/README.md).

- Verify shared-media readback on Kubernetes with the exact reviewed sources. The isolated Job
  checks both files, rejects a FIFO, and makes zero writes. See the
  [native fixture checks](tmp/tasks/dev/mirror-readback-metadata-0602-20261129-5VuGTHX3/README.md).

- Verify the 06:15 UTC Weather.gov sync. Both ThingsBoard database copies match all 240 fields
  for 120 KSTS observations. All three monitoring routes match the native completion. See the
  [source and database checks](tmp/tasks/dev/weather-watch-0615-20261129-zIp52PU1/scheduled-0615/README.md).

- Verify the 06:11 UTC West alert-audit backup. A separate reader verified both private
  versions. The isolated restore matched both table fingerprints. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-0611-20261129-xD7Qm7L1/README.md).

- Check each receipt path once during independent shared-media readback. Reject nonregular
  files before the full SHA-256 comparison. See the
  [readback verification](tmp/tasks/dev/mirror-readback-metadata-0602-20261129-5VuGTHX3/README.md).

- Verify the regional mirror locks during the CephFS metadata waits. The Pacific writer holds
  the exclusive lock, and the East reader holds its shared lock. See the
  [process and storage evidence](tmp/tasks/dev/regional-metadata-wait-0558-20261129-9zTwsWdp/README.md).

- Trace the Weather.gov warning difference across Prometheus replicas. One replica cleared the
  warnings one evaluation later. The email audit has one failure and one recovery acceptance.
  See the
  [monitoring and email evidence](tmp/tasks/dev/prometheus-continuity-0554-20261129-sL1kxUM4/README.md).

- Recheck the held Splat GPU host. Its two target GPUs reported Xid zero, and active Pods
  requested all eight GPUs. Keep the placement hold pending device and NVLink checks. See the
  [fault history and current capacity](tmp/tasks/dev/splat-gpu-recheck-0552-20261129-K8vUh803/README.md).

- Verify the live West survey journal during the East Dagster backup. The full parse found 55
  product records and matched the native SHA-256. See the
  [journal and copy-stage checks](tmp/tasks/dev/east-artifact-stage-0548-20261129-3jJO7XzD/README.md).

- Reconcile the current CronJob success records after more Jobs expired. Retained metrics
  confirm the Direct ODM completion. The weekly node-review status still points to a manual
  run. See the
  [current ownership audit](tmp/tasks/dev/cron-ownership-0542-20261129-RMmUnFMk/README.md).

- Audit 35 firing terminal Job alerts on November 29. All matched native failures and had one
  SMTP acceptance and one capture receipt each. See the
  [delivery checks](tmp/tasks/dev/terminal-delivery-0540-20261129-0J5MxlxK/README.md).

- Verify three scheduled PurpleAir deliveries in InfluxDB and both checked ThingsBoard database
  copies. All three source hashes matched. See the
  [readback and Kafka checks](tmp/tasks/dev/purpleair-delivery-0530-20261129-WbWZ33St/README.md).

- Verify the 05:31 UTC East alert-audit backup. An independent reader verified both private
  versions. The isolated restore matched both table fingerprints. See the
  [scheduled restore](tmp/tasks/dev/east-audit-0531-20261129-W7OzS2vh/scheduled-0531/README.md).

- Reproduce intermittent NRP ingress timeouts from a workstation and a cluster Pod. The
  alternate address returned HTTP on all 20 requests. See the
  [paired peer checks](tmp/tasks/dev/ingress-peers-0527-20261129-pRrDD5ZD/README.md).

- Verify the 05:21 UTC Central alert-audit backup. An independent read verified both private
  versions. The isolated restore matched both table fingerprints. See the
  [restore and monitoring checks](tmp/tasks/dev/central-audit-0521-20261129-dvVRaChD/README.md).

- Verify the 05:15 UTC Weather.gov sync after its scheduled retry. Both ThingsBoard database
  copies match all 242 fields for 121 KSTS observations. See the
  [source and database checks](tmp/tasks/dev/pacific-watch-rearm-0417-20261129-LAYLOgsv/weather/next-0515/scheduled-0515/README.md).

- Recover three Dagster steps blocked by registry timeouts. All three original Jobs completed,
  and the parent run succeeded. The next scheduled health check passed. See the
  [recovery checks](tmp/tasks/dev/dagster-health-0510-20261129-hFMdlMMx/README.md).

- Verify the 05:11 UTC West alert-audit backup. A separate reader verified both private
  versions. The isolated restore matched both table fingerprints. See the
  [backup, restore, and monitoring checks](tmp/tasks/dev/west-audit-0511-20261129-RVeV1kUc/README.md).

- Restore the scheduled Dagster restart after the old webserver Pod record blocked its
  replacement. Both Dagster services and STAC passed their application checks. See the
  [rollout evidence](tmp/tasks/dev/map-restarts-0500-20261129-ocgeBjAT/README.md).

- Start the November 29 East Dagster artifact readback observer. It tracks the original writer
  and waits for its receipt before launching one read-only reader. See the
  [handoff checks](tmp/tasks/dev/east-dagster-1129-20261129-i4jb9EQy/README.md).

- Verify the 04:50 UTC Dagster health recovery. Both original runs succeeded. The scheduled
  check passed, and all three monitoring routes cleared the stale alert. See the
  [run and monitoring checks](tmp/tasks/dev/dagster-health-0450-20261129-faVnfROp/README.md).

- Restore startup for two Dagster Pods blocked on registry TLS timeouts. Both replacements used
  the original Jobs and pinned image. The sorted metadata step completed. See the
  [registry and restart checks](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/dagster.md).

- Qualify node-aware Pacific attachment alerts. The candidate matches consumers to their own
  node and preserves exporter-gap coverage. Both named replicas returned Tide-04 in a read-only
  replay. See the
  [rule qualification](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/README.md).

- Verify the 04:31 UTC East alert-audit backup and warning recovery. The isolated restore
  matched both table fingerprints. SMTP accepted one recovery message. See the
  [backup and delivery checks](tmp/tasks/dev/east-audit-0331-20261129-PzgGBcbc/scheduled-0431/README.md).

- Identify why the Pacific attachment alert clears while Tide-04 remains attached. Both
  replicas returned Tide-04 when the comparison matched the claim and node. See the
  [native consumer and rule comparison](tmp/tasks/dev/pacific-attachment-node-0432-20261129-VIknsuLR/README.md).

- Verify the 04:21 UTC Central alert-audit backup. Independent readback verified both private
  versions, and an isolated restore matched both table fingerprints. See the
  [backup and restore checks](tmp/tasks/dev/central-audit-0421-20261129-HyB3zk4Z/README.md).

- Restore seven Weather.gov observations after ThingsBoard TLS timeouts. A separate read
  matched all 254 expected fields in both database copies. See the
  [failed run and replay checks](tmp/tasks/dev/pacific-watch-rearm-0417-20261129-LAYLOgsv/weather/README.md).

- Verify the 04:11 UTC West alert-audit backup. A separate reader verified both private
  versions, and the isolated restore matched both table fingerprints. See the
  [backup and restore checks](tmp/tasks/dev/pacific-watch-rearm-0417-20261129-LAYLOgsv/west/README.md).

- Verify the East shared-media seed and all five checksum readers finished. The writer receipt
  records 1,003,258 files. A separate readback uses the original East claim. See the
  [completion and handoff](tmp/tasks/dev/east-seed-completion-0401-20261129-dRdR3SOs/README.md).

- Restart the standby writer observer on the same InfluxDB container. Three monitoring routes
  kept the timeout counter at 118 through the gap. See the
  [baseline and observer checks](tmp/tasks/dev/influx-observer-rearm-0355-20261129-RxR9UzYs/README.md).

- Verify Kafka broker 0's portal calculation fell to 122.35% as a retired container aged out of
  the window. The active container measured 40.68% of its request. See the
  [RSS and cgroup checks](tmp/tasks/dev/kafka-portal-window-0353-20261129-3m8YMTWl/README.md).

- Alert on terminal West, Central, and East audit backup failures. All three monitoring routes
  reported the 03:31 UTC East failure, and SMTP accepted one warning. See the
  [rule and delivery checks](tmp/tasks/dev/audit-backup-run-alerts-0320-20261129-JADxtbPr/README.md).

- Keep sorted-ODM registration tests offline. Their fixtures now supply a spatial metadata
  resolver alongside the asset availability check. All 44 focused tests pass with the
  production GDAL adapter blocked. See the
  [reproduction and validation](tmp/tasks/dev/sorted-odm-live-test-0343-20261129-GAEGZZgk/README.md).

- Verify ThingsBoard telemetry recovery on the next scheduled Weather.gov run. Both database
  copies matched all 252 fields across 126 observations. All three monitoring routes cleared
  the schedule alerts. See the
  [scheduled readback and Kafka check](tmp/tasks/dev/weather-gov-readback-0241-20261129-yR2npfui/scheduled-0315/README.md).

- Verify the West alert-audit backup after two scheduled failures. The 02:11 UTC archive
  restored 6,172 events. The 03:11 UTC backup restored 6,184 events. Both restores matched the
  table fingerprints. See the
  [exact version and monitoring checks](tmp/tasks/dev/west-audit-0311-20261129-I3ITJhUX/README.md).

- Register the active CVAT Redis placement hold in the live node reviewer. A standalone Job
  read the corrected registry and matched all 48 due node entries and four due process entries.
  See the
  [registry and native checks](tmp/tasks/dev/node-registry-drift-0306-20261129-7kHkiPIE/README.md).

- Verify three consecutive scheduled PurpleAir deliveries against InfluxDB and both ThingsBoard
  database copies. Two native Kafka checks found full partition replication. See the
  [delivery and broker proof](tmp/tasks/dev/purpleair-sustained-0250-20261129-OqQSv8W8/README.md).

- Restore 14 missing Weather.gov KSTS observations to ThingsBoard. The native readback matched
  all 28 measurement fields in both database copies. See the
  [exact source and recovery checks](tmp/tasks/dev/weather-gov-readback-0241-20261129-yR2npfui/README.md).

- Verify the ChirpStack archive backlog recovered. The Studio check and scheduled deadman
  passed. Both named Prometheus replicas and the public route cleared the alerts. See the
  [watchdog proof](tmp/tasks/dev/chirpstack-deadman-recovery-0237-20261129-T49uJJv4/README.md).

- Restore the acknowledged 02:20 PurpleAir observation. Both ThingsBoard copies matched all 25
  fields after one replay. See the
  [recovery proof](tmp/tasks/dev/purpleair-ack-0220-20261129-HSdukdC7/README.md).

- Restore five PurpleAir observations to ThingsBoard. One replay wrote the batch, and both
  database copies matched the original hashes. See the
  [scheduled recovery and replay proof](tmp/tasks/dev/purpleair-recovery-0230-20261129-vAoWzM98/README.md).

- Verify the November 29 02:21 UTC Central audit backup by exact object version. The isolated
  restore recovered 6,176 audit events. See the
  [restore and monitoring checks](tmp/tasks/dev/central-audit-0221-20261129-3gKN3gkw/README.md).

- Deploy independent nginx liveness for CVAT. The replacement mounted both original claims.
  Both public routes passed, and the temporary host guard kept the replacement on the tested
  node. See the
  [native rollout](tmp/tasks/dev/cvat-nginx-rollout-0223-20261129-DjCuNR2V/README.md).

- Qualify a CVAT nginx liveness probe that checks its listener. The native fixture kept nginx
  running through application errors while readiness continued to fail. See the
  [probe and mount qualification](tmp/tasks/dev/cvat-nginx-liveness-0207-20261129-UacCooGN/README.md).

- Verify recovery of two Dagster runs delayed by West CephFS mounts. Both original Pods
  succeeded. See the
  [Pod and Job results](tmp/tasks/dev/cvat-warm-backend-0338-20261128-bjNXHcFo/README.md#dagster-and-west-capacity).

- Verify the scheduled East Dagster backup after enabling the journal guard. The independent
  East reader matched all 137,268 files and checked the survey journal. See the
  [scheduled writer and readback evidence](tmp/tasks/dev/east-dagster-qualified-1128-20261129-gO4ogJFL/README.md).

## 2026-11-27

- Retain Northwestern's monitoring placement hold. Three native rounds reproduced loss to a
  current CoreDNS endpoint while the control passed. Review again on December 5. See the
  [paired resolver checks](tmp/tasks/dev/northwestern-dns-0218-20261128-VJUc2WbF/README.md).

- Resize the East and Pacific TimescaleDB standbys from 16 GiB to 12 GiB. Both replacements
  resumed verified TLS streaming and matched the bounded warm read on their original claims.
  See the [native promotion and rollout](tmp/tasks/dev/database-sizing-0121-lACr1W/README.md).

- Deploy the verified InfluxDB reverse reconciliation fix. Two live scans passed and both
  forward watermarks advanced. The repair limits matched their prior values. See the
  [native rollout checks](tmp/tasks/dev/influx-runtime-ci-replay-0046-0c2hfa/README.md).

- Submit the reviewed InfluxDB reverse reconciliation fix through GitLab CI. The image input
  hash and three focused tests match the validated fix. See the
  [release checks](tmp/tasks/dev/influx-runtime-ci-replay-0046-0c2hfa/README.md).

- Deploy the verified Dagster startup health image. The first scheduled Job completed on the
  digest. The native fixture verified the 900-second threshold. See the
  [image and scheduled observer](tmp/tasks/dev/operations-health-ci-replay-0026-JZqFRI/README.md).

- Verify all three retained B-North capture receipts on the deployed bridge image. The probe
  made no S3 writes and the audit still has one SMTP acceptance. See the
  [native receipt and delivery checks](tmp/tasks/dev/bridge-capture-reuse-live-0031-GZqFXF/README.md).

- Qualify the Central audit backup image on its 00:21 UTC scheduled run. Exact-version readback
  restored both tables. The published mirror also passed its native fixture. See the
  [Central restore](tmp/tasks/dev/central-audit-candidate-0014-xXsBPm/README.md) and
  [mirror fixture](tmp/tasks/dev/mirror-ci-replay-2357-hKscvf/README.md).

- Deploy and qualify the Dagster worker resize. The 00:20 UTC worker completed with requests of
  one CPU and 4 GiB. See the
  [rollout and scheduled worker](tmp/tasks/dev/dagster-resize-deploy-0009-jKuVAm/README.md).

- Match five midnight deadline failures to the same SDSC node. PurpleAir completed at 00:10 UTC
  on the new archive image. See the
  [platform events and recovery](tmp/tasks/dev/midnight-deadline-0000-Fn8EUv/README.md).

- Deploy the GitLab failure runtime to the alert bridge and PurpleAir. The scheduled bridge Job
  reconciled 62 firing alert series. Both native command fixtures saved all four artifacts. The
  Pacific seed writer also started after the reserve check. See the
  [rollout and mirror evidence](tmp/tasks/dev/bridge-archive-read-2356-Vu0ISg/README.md).

- Publish the reviewed failure archive and Central backup fixes to GitLab main. Both contexts
  match their tested input hashes. Retry the Dagster build after its runner timed out during
  setup. See the
  [GitLab jobs and receipt observers](tmp/tasks/dev/backup-failure-ci-replay-2344-KcOZC5/README.md).

- Publish the verified direct ODM worker resize to GitLab main. All 174 Dagster tests and both
  server dry runs passed. The Dagster image build is running. See the
  [publication and admission checks](tmp/tasks/dev/dagster-resize-after-expat-2337-Z9J31Z/README.md).

- Match 11 standby HTTP errors to two InfluxDB replication timeout windows. The first window
  captured writes in the WAL and waits on its mutex. The observer now keeps watching after each
  capture. See the
  [writer profiles and disk samples](tmp/tasks/dev/influx-wal-2133-2322-6AlYH4/README.md).

- Push the verified Expat pin fix to GitLab main. The targeted pipeline runs only the
  alert-audit backup image build. See the
  [publication and receipt observer](tmp/tasks/dev/alert-audit-expat-ci-2333-lEHwYe/README.md).

- Restore the 23:21 UTC Central audit backup from its exact private archive version. Both table
  fingerprints and all three monitoring routes matched. See the
  [restore and monitoring checks](tmp/tasks/dev/central-audit-2321-K6Kwqo/README.md).

- Verify the full East Dagster survey journal against its published checksum. The read-only Job
  parsed all 55 product records. See the
  [full journal read](tmp/tasks/dev/east-journal-full-parse-2317-wgnjik/README.md).

- Restore the 23:11 UTC West audit backup from its exact private archive version. Both table
  fingerprints and all three monitoring routes matched. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-2311-sFce2Y/README.md).

- Reproduce the Fullerton CVAT TLS failure at the default TCP segment size. Both PostgreSQL
  paths passed at 1,388 bytes and timed out at 1,398 bytes in the last pair. See the
  [paired segment-size checks](tmp/tasks/dev/fullerton-tls-packet-size-2310-6bUkP6/README.md).

- Isolate the coordinated CVAT backup failure on Fullerton GPU 06 to PostgreSQL TLS
  negotiation. The service and primary Pod paths both passed on the last successful backup
  host. See the
  [capture and paired TLS checks](tmp/tasks/dev/fullerton-coordinated-capture-2304-XF52Bk/README.md).

- Verify read-only CVAT capture and encryption on Fullerton GPU 06. Update the CSU hold record
  with its successful retry. See the
  [workload and held-node checks](tmp/tasks/dev/held-node-recheck-2259-wuNhL2/README.md).

- Set the pending East readback to one CPU and 4 GiB. The new readback plan passed server dry
  run. The restarted observer tracks the original seed. See the
  [readback budget and admission](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).

- Start the Pacific destination-only readback handoff. The pinned image verified 998,928
  fixture paths at one CPU and 4 GiB. The observer waits for all three seed Jobs to complete.
  See the
  [readback handoff and fixture](tmp/tasks/dev/pacific-readback-handoff-2247-hsHywr/README.md).

- Start the Pacific checksum reader handoff. It waits for the same running writer container and
  all five assignments before starting the two indexed Jobs. See the
  [reader handoff and tests](tmp/tasks/dev/pacific-reader-handoff-2240-hfvKXG/README.md).

- Restore the 22:31 UTC East alert-audit backup from its exact private archive version. Both
  table fingerprints and all three monitoring routes matched. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-2231-cPL28c/README.md).

- Extend the Pacific read-only inventory deadline from 90 minutes to four hours. The original
  Pod kept scanning. Both observers track the same Job with its new deadline. See the
  [deadline and handoff checks](tmp/tasks/dev/pacific-inventory-deadline-2234-rUI75X/README.md).

- Start the Pacific seed handoff. It waits for the original inventory and checks the reserve
  and live admission before starting the writer. See the
  [handoff and verification](tmp/tasks/dev/pacific-seed-handoff-2223-tgHawF/README.md).

- Restore the 22:21 UTC Central audit backup from its exact private archive version. Both table
  fingerprints and all three monitoring routes matched. See the
  [restore and monitoring checks](tmp/tasks/dev/central-audit-2221-TebKcn/README.md).

- Match the CVAT autoscaler deadline to a kubelet restart and two long image waits on SDSC node
  2-9. A later read-only check passed on the same node. See the
  [restart, pull and alert timeline](tmp/tasks/dev/cvat-node29-pull-timeline-2214-CgAV45/README.md).

- Restore the 22:11 UTC West audit backup from its exact private archive version. Both table
  fingerprints and all three monitoring routes matched. See the
  [restore and monitoring checks](tmp/tasks/dev/west-audit-2211-ZKCTYM/README.md).

- Prepare the in-place Pacific media seed. Two more hosts passed read-only mounts. Server dry
  runs admitted the writer and both reader Jobs at one CPU and 2 GiB requested per Pod. See the
  [pinned image and seed admission](tmp/tasks/dev/pacific-seed-plan-2206-axlFhH/README.md).

- Trace the 22:02 UTC CVAT autoscaler deadline to the image pull window on SDSC node 2-9. Both
  replicas saw the Job failure, the next scheduled Job passed, and the API returned HTTP 200.
  See the
  [native events and alert samples](tmp/tasks/dev/cvat-cold-pull-2202-Bji3xM/README.md).

- Verify the scheduled East CVAT backup against its exact private versions. An independent
  reader checked both receipts, the encrypted bundle, and all 337 cloud objects. See the
  [scheduled backup readback](tmp/tasks/dev/east-cvat-natural-1127-0vEl55/README.md).

- Review GP Engine and PRP with the deployed PostGIS TLS and Dagster health checks. PRP also
  passed with an active direct ODM launcher. Retain both placement exclusions and review again
  on December 4. See the
  [native node checks](tmp/tasks/dev/engine-prp-placement-2156-SGMBvK/README.md).

- Prepare the direct ODM Dagster resize on current GitLab main. All 174 Dagster tests passed,
  and the packaged candidate passed server admission at one CPU and 4 GiB. See the
  [release and admission checks](tmp/tasks/dev/dagster-resize-release-2148-RTg5PB/README.md).

- Verify the retained Pacific Dagster v5 archive and the current West direct ODM report. The
  legacy claim mounted read-only, and the WebDAV report matched the West claim. See the
  [archive and West runtime checks](tmp/tasks/dev/pacific-dagster-v5-readonly-2141-Wl9wWe/README.md).

- Mount the original Pacific ODM scratch claim read-only and read a retained process log. Both
  monitoring replicas confirmed the attachment alert cleared. Preserve the claim and retained
  data. See the
  [scratch mount and alert check](tmp/tasks/dev/pacific-scratch-readonly-2136-ibutco/README.md).

- Restore the 21:31 UTC East audit backup from its exact private archive version. Both table
  fingerprints and all three monitoring routes matched. See the
  [East restore and monitoring checks](tmp/tasks/dev/east-audit-2131-tqFx14/README.md).

- Verify read-only mounts of the original Pacific shared-media claim after the old attachment
  cleared. Start the West-to-Pacific capacity check before seeding. See the
  [mount and inventory checks](tmp/tasks/dev/pacific-reattach-2128-vJ7aSP/README.md).

- Verify the 21:21 UTC Central alert-audit backup by exact private object version. Both
  monitoring replicas and the public route matched the native completion. See the
  [readback and monitoring checks](tmp/tasks/dev/backup-observers-2106-lYhJMh/central/README.md).

- Reapply the Expat pin fix to current GitLab main in a local release branch. The Linux amd64
  build and two-table archive restore passed. See the
  [failed CI job and release checks](tmp/tasks/dev/gitlab-review-199661-2114-uoPLxu/README.md).

- Verify the 21:11 UTC West alert-audit backup by exact private object version. Both monitoring
  replicas and the public route matched the native completion. See the
  [readback and scrape timing](tmp/tasks/dev/backup-observers-2106-lYhJMh/west/README.md).

- Verify the P-Headland mapping retry. All three planned windows exited successfully and
  reported 128 registered views each. See the
  [native retry proof](tmp/tasks/dev/terminal-alert-audit-2046-PgxDtx/followup-2110/README.md).

- Review GP-Argo and Chase CI 07 with the deployed CVAT images. Chase CI 07 also passed the
  bridge fixture and archive heartbeat check. Keep both node holds and review again on
  December 4. See the
  [placement review](tmp/tasks/dev/haosu06-odm-review-2103-W3mfRU/README.md).

- Record a CVAT autoscaler deadline after a refused containerd connection and a missing
  container task on Haosu-05. The next three scheduled Jobs completed. See the
  [runtime and recovery evidence](tmp/tasks/dev/cvat-sandbox-2052-PvoyGM/README.md).

- Match all 58 firing Splat Job alerts to native failures and one SMTP acceptance per Job UID.
  Verify the new P-Headland Job's private archive and original error log. See the
  [terminal alert audit](tmp/tasks/dev/terminal-alert-audit-2046-PgxDtx/README.md).

- Close the September 25 combined mission hold check. The four published orthomosaics cover the
  five approved captures, and the suspended launcher has no active run. See the
  [live hold check](tmp/tasks/dev/sept25-hold-recheck-2046-rPob3n/README.md).

- Reproduce the NRP Kafka memory flag across five container instances. The live broker had zero
  memory-limit events and all 645 partitions had three in-sync replicas. See the
  [broker and admission checks](tmp/tasks/dev/kafka-memory-2036-Z9QRZz/README.md).

- Restore the scheduled 20:31 UTC East audit backup from its exact private version. Both table
  fingerprints matched the receipt in temporary PostgreSQL. See the
  [East restore and monitoring checks](tmp/tasks/dev/east-audit-2031-GLjyd7/README.md).

- Review Cisco2 and CSU2 placement exclusions with the deployed bridge images. Cisco2 passed
  active Dagster health, and CSU2 passed the archive heartbeat read. Retain both exclusions and
  review again on December 4. See the
  [placement review](tmp/tasks/dev/placement-review-2028-bNqABH/README.md).

- Check NRP account utilization and admit Pod and Job dry runs in IHV and ThingsBoard. The
  portal lists only the Kafka memory flag. All six East seed Pods already request one CPU and 2
  GiB. See the
  [utilization and admission checks](tmp/tasks/dev/nrp-account-2022-DAFCzt/README.md).

- Verify that both monitoring replicas stopped reporting the old Pacific attachments. Replay
  the candidate rule against the observed disappearance. Pacific still has five incomplete
  placement groups. See the
  [Pacific hold review](tmp/tasks/dev/pacific-held-check-6Xb6o2/README.md).

- Verify both private object versions for the scheduled 20:21 UTC Central alert-audit backup.
  Both monitoring replicas and the public route matched the completion time. See the
  [Central backup checks](tmp/tasks/dev/central-audit-2021-8Utyp9/README.md).

- Restore the scheduled 20:11 UTC West audit backup from its exact private version. Both table
  fingerprints matched the receipt. The East seed reader passed a fresh dry run and still needs
  the final seed receipt. See the
  [West restore](tmp/tasks/dev/west-audit-2011-PKv7dV/README.md) and
  [East admission check](tmp/tasks/dev/east-readback-fresh-preflight-bgGJDW/README.md).

- Verify the notification policy for the failed 19:09 UTC alert bridge Job. The three
  monitoring routes stayed below the seven-minute freshness limit. See the
  [freshness and delivery checks](tmp/tasks/dev/bridge-delivery-1909-T6Ei9N/README.md).

- Verify the Cisco1 bridge retry and capture fixture at the deployed requests. Retain its four
  placement exclusions and review again on December 4. See the
  [Cisco1 review and native evidence](tmp/tasks/dev/cisco1-native-PcaMay/README.md).

- Verify Kafka broker 0 recovery after a node outage. All 645 partitions regained three in-sync
  replicas. The NRP memory flag combined four container lifetimes. See the
  [Kafka and portal checks](tmp/tasks/dev/kafka-portal-restart-nAejpl/README.md).

- Verify the scheduled 19:31 UTC East audit backup by exact private archive and receipt
  versions. The independent reader made zero writes. See the
  [East audit readback](tmp/tasks/dev/east-audit-1931-ixKgYA/README.md).

- Trace the remaining July 24 private raster gaps to limited camera coverage. The 12 omitted
  exposures fall outside the tested ray envelope for both windows. See the
  [remaining source view checks](tmp/tasks/map/july24-residual-views-ELgNG3/README.md).

- Verify the CSU alert bridge retry and capture fixture at the deployed requests. Retain both
  placement exclusions and review again on December 4. See the
  [CSU review and native result](tmp/tasks/dev/csub-retry-nPJEGi/README.md).

- Measure final July 24 private raster coverage against the published map. The Block P south
  gap interrupts 23.1% of the sampled row segments. Keep the combined raster private. See the
  [coverage and row support checks](tmp/tasks/map/july24-final-footprint-BSO3hP/README.md).

- Verify both private versions from the scheduled 19:21 UTC Central audit backup. The reader
  ran on a separate node and made zero S3 writes. The PurpleAir retry reached both sinks and
  produced no terminal Job notification. See the
  [readback and delivery audit](tmp/tasks/dev/central-audit-1921-qG68Re/README.md).

- Stop the B-North video-preparation Pod flagged by NRP. Its replacement requests four CPU
  cores and 4 GiB of memory. Retain the five saved batches on the West claim. See the
  [admission and batch checks](tmp/tasks/dev/nrp-bnorth-rightsize-z56plg/README.md).

- Verify alert bridge recovery after its node became NotReady. The next two scheduled Jobs
  completed. See the
  [bridge events and monitoring checks](tmp/tasks/dev/urgent-recheck-1910-rUAQKMAb/README.md#alert-bridge-recovery).

- Calibrate the July 24 Block Q outer seam and verify the standalone private raster. The
  north-south NIR jump fell from 1.61 to 1.17 times nearby controls. See the
  [calibration and full-grid readback](tmp/tasks/map/july24-q-join-view-3NnezI9v/README.md).

- Verify both West checksum reports for the current East seed. The pinned validator matched all
  1,000,768 rows to the frozen plans. All three East readers are still processing. See the
  [relay and reader checks](tmp/tasks/dev/urgent-recheck-1910-rUAQKMAb/README.md).

- Verify 31,840 July 24 gap samples at native resolution. The private review covers 96.93% of
  Block P and 99.42% of Block Q on the comparison grid. See the
  [native review and seam measurements](tmp/tasks/map/july24-native-source-crops-KYMIAE4y/README.md).

- Verify the saved July 24 headland model after a report script failed. A separate Pod read all
  256 registered images and the accepted checkpoint. See the
  [checkpoint and alert checks](tmp/tasks/dev/urgent-recheck-1855-emLZYTQD/README.md).

- Recover 686 cells in the July 24 Block P south gap and 1,437 in Block Q's northeast gap in
  private previews. Each added value comes from a calibrated July 24 view. See the
  [source and continuity checks](tmp/tasks/map/july24-p-south-source-WN4UGZUg/README.md).

- Recover the B-North ground mask output after the staging and image-pull failures. A separate
  Pod verified the manifests and all 480 stored frames. See the
  [retry and checksum readback](tmp/tasks/dev/urgent-recheck-1840-7DOR22XW/README.md).

- Verify the full July 24 four-band private review raster. Empty source cells are transparent
  and all four stored bands match the native render. See the
  [private COG and coverage](tmp/tasks/map/july24-q-native-mesh-JNOp0Fk8/README.md#four-band-private-review-raster).

- Verify the July 24 Block Q correction in a full-scene native NIR render. Core alignment rose
  from 78.4% to 97.1%. Block P positive coverage stayed stable. See the
  [full-scene readback](tmp/tasks/map/july24-q-native-mesh-JNOp0Fk8/README.md#full-scene-nir-readback).

- Qualify the local July 24 Block Q correction in the pinned ODM renderer. Core row alignment
  rose from 79.5% to 97.6%. The native preview retains alpha across the central window. See the
  [mesh, view, and coverage checks](tmp/tasks/map/july24-q-native-mesh-JNOp0Fk8/README.md).

- Test a local surface correction for July 24 Block Q. The same July 24 camera views agreed
  more closely in all four bands over the central break. The preview remains private. See the
  [surface checks](tmp/tasks/map/july24-q-central-surface-fkXzm6f5/README.md).

- Measure July 24 row continuity and Block Q source support. The Block P mask interrupted 29.4%
  of samples in the south row-break window. Block Q's northeast smear has sparse source
  overlap. Its central row break kept positive NIR. See the
  [row and source checks](tmp/tasks/map/july24-pq-continuity-h5ms2R8c/README.md).

- Verify four-band source coverage in the July 24 Block P gaps. Exact mesh visibility retained
  43 cells under the preview's overlap rule. The private preview marks the other 4,636 gap
  cells as no-data. See the
  [multiband checks](tmp/tasks/map/july24-multiband-jDHOYbJQ/README.md).

- Verify 55 firing Job alerts and 13 retired UIDs. Each had one SMTP acceptance. The new Splat
  pose reader failed after its transfer-marker wait expired. See the
  [native and delivery audit](tmp/tasks/dev/urgent-recheck-1805-x7XmyAY4/README.md).

- Measure source support in the July 24 Block P texture gaps. Four surface trials left 520
  cells outside all tested NIR camera footprints. The 12 omitted exposures did not reach the
  gaps within the tested ray bound. See the
  [camera and surface controls](tmp/tasks/map/july24-source-geometry-mmHqMDNc/README.md).

- Trace the July 24 P + Q candidate's Block P smears to mesh faces with no assigned source
  view. A separate NIR view selection recovered none of the 4,679 affected cells. The candidate
  remains private. See the
  [read-only render and mesh comparison](tmp/tasks/map/july24-seam-test-hLMzXQAZ/README.md).

- Verify the first East alert-audit backup after the database resize. All three regions have
  verified scheduled backups and independent exact-version readback. See the
  [three-region verification](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/east-1731/README.md).

- Trace three retired Splat deadline Jobs to Pods that remained unscheduled in their retained
  samples. Keep the execution log search open for the other four retired Jobs. See the
  [scheduling and deadline evidence](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/retired-deadlines.md).

- Verify the first checksum report from the current East seed. The other four readers added
  checksum output on their original Pods. See the
  [relay and reader checks](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/east-seed.md).

- Verify the first Central alert-audit backup after the database resize. A reader on a separate
  node verified both private object versions. All three monitoring routes matched the native
  completion. See the
  [Central backup evidence](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/central-1721/README.md).

- Verify 55 firing Job alerts and retain evidence for 12 retired Jobs. The delivery audit found
  one acceptance per UID. Thanos recovered seven historical Pod identities and showed two OOM
  kills. See the
  [alert and archive evidence](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/README.md).

- Verify the first West alert-audit backup after the database resize. An independent reader
  verified both private object versions. All three monitoring routes matched the native
  completion. See the
  [scheduled backup and readback](tmp/tasks/dev/urgent-recheck-1706-8kB0PZw7/west-1711/README.md).

- Prepare the direct ODM Dagster run worker request of one CPU and 4 GiB. The scheduled
  worker's observed peak was 3.39 GiB. The candidate passed the Dagster suite and server dry
  run. GitLab publication and live qualification remain pending. See the
  [sizing and validation](tmp/tasks/dev/urgent-recheck-1706-8kB0PZw7/README.md).

- Reduce the West and East alert-audit database requests to 2 GiB per Pod. Both replacements
  kept their claims. WAL streaming and both audit receivers passed verification. See the
  [NRP and rollout checks](tmp/tasks/dev/nrp-util-live-BQDYjXFK/README.md).

- Verify the East CephFS proof fixture after correcting its node selector. The read-only reader
  on a separate node verified all 500,000 proof rows. See the
  [native fixture and held-task checks](tmp/tasks/dev/continued-waits-1643-igcjLfYc/README.md).

- Apply the reviewed survey journal guard to the idle East Dagster CronJob. The live command
  matches the maintained manifest. The observer follows the next natural writer and its
  read-only reader. See the
  [live guard and observer](tmp/tasks/dev/continued-waits-1643-igcjLfYc/east-dagster-guard.md).

- Verify the 16:31 UTC East alert-audit backup. The independent reader verified both private
  object versions, and all three monitoring routes matched the native completion. See the
  [East backup and independent checks](tmp/tasks/dev/east-audit-1631-Ws5dlyhg/README.md).

- Recover thirteen PurpleAir observations missed during the InfluxDB outages. The primary
  readback matched all thirteen original hashes, and both public PM2.5 series returned the
  restored timestamps. Both scheduled readers verified the 16:30 snapshots. See the
  [source, replay, and readback checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#exact-replay-of-all-thirteen-observations).

- Complete the Kafka CPU rollout. All three brokers kept their original claims and use 1,330
  millicores requested and a 1,596-millicore limit. All 645 partitions regained three in-sync
  replicas. See the
  [controlled rollout and native checks](tmp/tasks/dev/kafka-rollout-1352-gRg0Ea5p/README.md#final-broker).

- Verify the 16:21 UTC Central alert-audit backup. The independent reader verified both private
  object versions. All three monitoring routes matched the native completion. See the
  [Central backup and independent checks](tmp/tasks/dev/central-audit-1621-jN8PfCIf/README.md).

- Verify recovery delivery for both 16:00 UTC InfluxDB snapshot failures. All three monitoring
  routes showed them clear, and each received one SMTP recovery acceptance. The 16:20 PurpleAir
  collector wrote to both sinks. See the
  [alert and collector checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1620-utc-alert-recovery).

- Verify the 16:11 UTC West alert-audit backup. Both private object versions passed independent
  readback. All three monitoring routes matched the native completion. See the
  [scheduled backup and independent checks](tmp/tasks/dev/west-audit-1611-rlaGHpXT/README.md).

- Verify both fresh InfluxDB snapshots after the primary moved. Separate read-only Jobs
  verified the exact West and Central stamps. The replacement primary returned three controls
  and lacked all thirteen affected PurpleAir observations. See the
  [fresh snapshot readback](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1615-utc-fresh-snapshots).

- Verify the 16:10 UTC PurpleAir run after the InfluxDB primary moved. Both sinks accepted the
  observation, and both public PM2.5 series returned it. See the
  [collector and public checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1610-utc-collector-recovery).

- Verify the InfluxDB primary replacement off the node with recurring readiness failures. The
  replacement kept its original claim. The watchdog and both retained snapshot readbacks
  passed. Stage the two PurpleAir observations from the 16:00 UTC recurrence. See the
  [native checks and observation proofs](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1600-utc-recurrence-and-replacement).

- Restore the alert email schedule after cleaning up a Pod whose containers had exited. The
  scheduled Jobs resumed at 15:56 UTC. SMTP accepted one recovery email per cleared alert
  across ten InfluxDB and PurpleAir alerts. See the
  [scheduled recovery](tmp/tasks/dev/bridge-node2-6-1552-DZ5rI5yp/README.md#scheduled-recovery).

- Keep future alert email Jobs off the node where runtime cleanup held the schedule. The live
  registry and CronJob match the maintained hold. See the
  [placement and native checks](tmp/tasks/dev/bridge-node2-6-1552-DZ5rI5yp/README.md).

- Verify NRP admission and resize the retained ThingsBoard East expired-WAL drill. The
  replacement released 500 millicores and 8 GiB of requested capacity. It kept both claims and
  resumed WAL streaming. See the
  [portal, sizing, and restart checks](tmp/tasks/dev/nrp-live-policy-1544-jlPvC0vz/README.md).

- Verify both exact 15:30 UTC InfluxDB snapshots and the PurpleAir gap on the primary.
  Independent readback passed for both regions. The primary returned two controls and lacked
  all eleven affected observations. See the
  [snapshot readback and primary query](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1537-utc-readback-and-primary-gap).

- Verify InfluxDB collector and snapshot writer recovery after Kubernetes replaced the primary
  Pod on its original claim. The public standby returned the new PurpleAir observation. See the
  [replacement and recovery evidence](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1530-utc-writer-and-collector-recovery).

- Verify the delayed 15:20 UTC PurpleAir run and stage its two affected observations. The
  stored fields match the collector hashes. Both records passed the offline InfluxDB sink
  check. See the
  [catch-up run and recovery data](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#delayed-1520-utc-run-and-staged-observations).

- Restore the exact 15:11 UTC West backup in an isolated local PostgreSQL instance. Both
  restored table fingerprints and row counts matched the receipt. See the
  [West restore proof](tmp/tasks/dev/west-audit-1511-RNorhiU5/west-restore.json).

- Verify the stale InfluxDB readback failures and the blocked 15:20 PurpleAir start. SMTP
  accepted one email per firing alert across all ten identities. See the
  [native and alert checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#snapshot-checks-and-collector-scheduling-at-1520-utc).

- Stage the eight verified PurpleAir observations for recovery. The maintained InfluxDB sink
  rendered the exact timestamps in an offline check. See the
  [staged payload proof](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/purpleair-staged-proof-1513.json).

- Verify the 15:11 UTC West alert-audit backup. Both private object versions passed readback.
  All three monitoring routes reported the native completion by 15:13:39 UTC. See the
  [West backup and monitoring checks](tmp/tasks/dev/west-audit-1511-RNorhiU5/README.md).

- Verify the nine PurpleAir observations missing from the public PM2.5 series. Read-only
  ThingsBoard checks matched the source hashes for eight observations. See the
  [observation gap and stored-value checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1500-utc-client-paths-and-observation-gap).

- Recheck retained script ConfigMaps with binary keys and ephemeral containers in scope. The
  readable workloads had zero active script mounts. Rollback references and incomplete Argo and
  PodTemplate access still hold cleanup. See the
  [current reference audit](tmp/tasks/dev/configmap-waits-1457-QIIh9xke/README.md).

- Verify both InfluxDB metadata snapshot stale-success notifications. All three monitoring
  routes agreed on eight firing alerts. SMTP accepted one email per alert. See the
  [delivery records](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/scheduled-delivery-1453.json).

- Verify one SMTP acceptance per firing InfluxDB and PurpleAir alert. The watchdog, standby
  reconciler, and PurpleAir stale-success alerts added three new acceptances. See the
  [current alert delivery records](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/scheduled-delivery-1448.json).

- Verify all five East seed readers began checksums. The last reader cleared its Ceph metadata
  wait on the same Pod. The original writer remains active. See the
  [reader and writer checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md#1446-utc-checksum-progress).

- Verify both retained InfluxDB metadata snapshots after four writer failures. The 14:37 UTC
  readers verified the existing 14:00 UTC snapshots. See the
  [exact snapshot stamps and Job UIDs](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/verified-1437-prior-only.json).

- Verify the 14:31 UTC East alert-audit backup. An independent reader verified both private
  object versions. Both named replicas and the public endpoint reported the Job's completion
  time. See the
  [East backup and monitoring checks](tmp/tasks/dev/east-audit-1431-v8zlUYQP/README.md).

- Verify alert delivery for both InfluxDB snapshot failures and the PurpleAir failure. Both
  replicas and the public endpoint agreed on all three alerts. SMTP accepted one email for each
  alert. See the
  [failure and delivery checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md).

- Verify the 14:21 UTC Central alert-audit backup. A reader on a separate node verified both
  private object versions. Both named replicas and the public endpoint reported the Job's
  completion time. See the
  [Central backup and monitoring checks](tmp/tasks/dev/central-audit-1421-tSZftupL/README.md).

- Confirm the failure archive import error on both failed 14:00 UTC PurpleAir Pods. The exact
  West prefixes had zero stored versions. The native logs remain available. See the
  [archive and alert check](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/README.md#failure-archive-recheck).

- Verify the 14:11 UTC West alert-audit backup and both private object versions. Both replicas
  recovered from a proxy OOM scrape failure. See the
  [West backup and exporter checks](tmp/tasks/dev/west-audit-1411-66tN4XIa/README.md).

- Trace two ThingsBoard queue timeouts during the Kafka rollout. PurpleAir recovered on retry
  and wrote to both sinks on the next scheduled run. Both new InfluxDB snapshots passed
  independent readback. See the
  [native checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/README.md).

- Set the maintained and live Kafka templates to 1,330m requested CPU and 1,596m CPU limit. The
  native validator verifies resources against owned revisions. Broker 2 passed recovery. Broker
  1 is under observation. See the
  [Kafka template and controlled rollout](tmp/tasks/dev/kafka-rollout-1352-gRg0Ea5p/README.md).

- Verify the Kafka 1,596-millicore limit during retained-volume recovery. The fixture restored
  all 645 partitions to three in-sync replicas, passed three readiness probes, and matched
  54,000 records. See the
  [Kafka recovery and production checks](tmp/tasks/dev/kafka-budget-1326-V2UNpt5W/README.md#retained-volume-result).

- Add a candidate guard for Pacific attachment alert gaps. Replay retained both exact claim
  identities across 36 missed samples. The monitoring owner retains deployment. See the
  [Pacific rule replay](tmp/tasks/dev/attachment-rule-1337-wQzy5keA/README.md).

- Verify the November 27 13:31 UTC East alert-audit backup. Independent readback passed. All
  three monitoring routes caught up after the shared exporter gaps. See the
  [East backup and exporter checks](tmp/tasks/dev/east-audit-1331-GRwwSAdY/README.md).

- Compare live Kafka CPU use with a 1,330-millicore request and 1,596-millicore limit. The
  server dry run passed. The retained-volume test is running. See the
  [production load and isolated fixture](tmp/tasks/dev/kafka-budget-1326-V2UNpt5W/README.md).

- Verify that the CSU bridge fixture cannot schedule at the deployed CPU request. The
  production bridge kept its schedule and succeeded. See the
  [CSU scheduling and capacity evidence](tmp/tasks/dev/urgent-1316-goBW1gBt/csub-placement.md).

- Verify the November 27 13:21 UTC Central alert-audit backup. An independent reader verified
  both private object versions. All three monitoring routes matched the native time. See the
  [Central readback and monitoring](tmp/tasks/dev/central-audit-1321-Auo3yi5Y/README.md).

- Replay the terminal Pod waiting guard on both live Prometheus replicas. The guard removed the
  stale bridge Pod waiting alert from the replay. The actual Job failure stayed visible. See
  the [live replay and native failure](tmp/tasks/dev/urgent-1316-goBW1gBt/waiting-alert.md).

- Verify that West checksum reads advance while the three East seed readers wait on Ceph
  metadata. The original seed and its readback observer remain active. See the
  [live reader and metadata checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md#checksum-reader-progress).

- Verify the 13:11 UTC West alert-audit backup and both private object versions. Both named
  replicas and the public endpoint matched the native completion. See the
  [West backup and scrape comparison](tmp/tasks/dev/west-audit-1311-GdYMqqQt/README.md).

- Verify PurpleAir and both InfluxDB metadata snapshot readbacks after network access returned.
  Both 13:00 UTC snapshot Jobs and the independent 13:07 checks passed after the primary Pod
  replacement. The West recovery email was accepted. See the
  [native recovery and alert evidence](tmp/tasks/dev/influx-network-recovered-1244-KtNmshrW/README.md).

- Exclude one node from CVAT autoscaler placement after its runtime timed out during startup
  and cleanup. The next scheduled Job passed. See the
  [CVAT placement and next run](tmp/tasks/dev/cvat-deadline-1251-F1Q8lRpD/README.md).

- Verify the 12:31 UTC East alert-audit backup. Both private object versions passed independent
  readback. All three monitoring routes agreed. See the
  [East backup and monitoring proof](tmp/tasks/dev/east-audit-1231-2jUheX6h/README.md).

- Verify the next scheduled Central alert-audit backup after the DNS failure. Both exact
  private object versions passed independent readback. All three monitoring routes matched the
  native completion time. See the
  [scheduled Central backup and readback](tmp/tasks/dev/central-audit-1221-2hyvcZn8/README.md).

- Verify the 12:11 UTC West alert-audit backup. A separate reader verified both private object
  versions, and all three monitoring routes matched the native completion. See the
  [West backup and monitoring proof](tmp/tasks/dev/west-audit-1211-3KiBMqi4/README.md).

- Verify all 777 reference sources and checkpoint entries with CPU-only reads while the
  scheduled GPU Pod waits for placement. Confirm both Qdrant keyword indexes. See the
  [native source and checkpoint checks](tmp/tasks/dev/reference-gpu-admission-1202-Lf5RGmXI/README.md).

- Verify one SMTP acceptance for each of ten current PurpleAir and InfluxDB alerts. Match two
  Pacific attachment timer resets to the latest kube-state-metrics proxy OOM kill. See the
  [alert delivery and Pacific timer checks](tmp/tasks/dev/urgent-alert-delivery-1153-QiB96J14/README.md).

- Recover the 11:21 UTC Central alert-audit backup after DNS lookups failed. Verify both
  private object versions from the manual Central catch-up and the scheduled East backup. See
  the
  [backup recovery and readback checks](tmp/tasks/dev/central-node-dns-1143-5iT3OqnB/README.md).

- Verify the journal-inclusive East Dagster backup. The independent reader matched all 137,036
  files on the read-only destination and verified the survey journal. See the
  [native readback evidence](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/README.md#november-27-native-readback).

- Recheck five queued GitLab build plans. The backup, failure runtime, and mirror inputs
  changed. Replay the current release commit and verify the receipt checks. See the
  [release evidence](tmp/tasks/dev/release-context-1131-aVg7DK4Q/README.md).

- Qualify an alternate network path for the InfluxDB primary. Fresh Pods in both namespaces
  reached the test receiver, and the placement change passed server dry run. See the
  [network and placement checks](tmp/tasks/dev/purpleair-recurrence-1050-Zshj7DUp/README.md#alternate-node-check).

- Verify the 11:11 UTC West alert-audit backup. An independent reader checked both private
  object versions. Both monitoring replicas and the public endpoint matched Kubernetes'
  completion time. See the
  [readback and monitoring checks](tmp/tasks/dev/west-audit-1111-QqfVsVTj/README.md).

- Isolate packaged failure-log helpers from application imports. The Linux fixture retained all
  four command artifacts and preserved the original application import and exit status. See the
  [package checks](tmp/tasks/dev/purpleair-recurrence-1050-Zshj7DUp/README.md#failure-archives).

- Complete the Studio nightly upload retry after a West S3 listing timeout. Verify that the
  retry released its ticket and the next scheduled archive dead-man passed. See the
  [recovery and terminal checks](tmp/tasks/dev/studio-nightly-1038-x3JyCA6f/README.md).

- Verify the 10:21 UTC Central alert-audit backup. An independent reader verified both private
  object versions. Both named replicas and the public route matched the native completion time.
  See the
  [readback and monitoring checks](tmp/tasks/dev/central-audit-1021-YBjjJKHd/README.md).

- Match 15 more main kube-state-metrics scrape failures to proxy OOM kills. Confirm that scrape
  timing accounts for the later one-evaluation difference in the ChirpStack alert clear. See
  the
  [termination and recovery audit](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md#november-27-recurrence-and-archive-alert-timing).

- Use four workers to check the East mirror destination before any transfer. The writer keeps
  its exclusive lock and checks retained files as well as current files. See the
  [validation and rollout status](tmp/tasks/dev/east-destination-implementation-U5m8xy1E/README.md).

- Restart the flagged East seed writer with one CPU and 2 GiB requested. All six new Pods
  reached Ready, and the NRP portal reported zero utilization violations. See the
  [cutover checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md).

- Verify the native ThingsBoard stack during a phased Kafka rollout. The read-only check
  inspected all three brokers, verified 470 topics, and reached a Ready gateway. Keep the
  existing prerequisites for topic mutations. See the
  [native and regression checks](tmp/tasks/dev/kafka-read-only-hBW6G8Zv/README.md).

- Restart the two flagged Kafka brokers with one CPU requested and a two-CPU limit. All 645
  partitions regained three in-sync replicas, and NRP still admitted new Jobs. See the
  [rollout and admission checks](tmp/tasks/dev/nrp-policy-recheck-PQ3IBD6g/README.md).

- Verify the temporal repair v4 model against the approved CASPAR list. Native COLMAP
  reproduced the registration pass with 1,348 images. See the
  [camera registration checks](tmp/tasks/dev/caspar-cohorts-jBvQIkBi/README.md#camera-registration).

- Find the original CASPAR scene model. All 1,337 registered image names match the approved
  list. Both held model roots contain source 0006 only. See the
  [source and registration checks](tmp/tasks/dev/caspar-cohorts-jBvQIkBi/README.md).

- Restart both InfluxDB Pods with 2 GiB requests. Verify reads on their original claims and
  confirm replication and NRP admission. See the
  [live resize checks](tmp/tasks/dev/nrp-policy-recheck-PQ3IBD6g/README.md).

- Verify both saved CASPAR models by file hash. The native image-name audit found 14 and 13
  exact matches against the shared 1,366-name manifest. Keep the four Jobs suspended. See the
  [input and registration checks](tmp/tasks/dev/admission-recovery-0756-Z6opRLfg/caspar.md).

- Verify the standalone node reviewer and both prepared InfluxDB resize dry runs after Nautilus
  admission recovered. The reviewer matched the tracked registry and the local report. See the
  [native checks](tmp/tasks/dev/admission-recovery-0756-Z6opRLfg/reviewer.md).

- Save i360 extraction in resumable batches. A retry validates each completed view against its
  saved hash. Start the first full B North video on CPU scratch. See the
  [run record](tmp/tasks/splat/ground-matching-20261120/full-bnorth-video/README.md).

## 2026-11-26

- Restart the five East seed readers after Nautilus admission returned. All five Pods reached
  Ready with one CPU and 2 GiB each. The original writer kept the five saved reports. See the
  [cutover and runtime checks](tmp/tasks/dev/east-reader-cutover-cFSJazST/README.md).

- Stop the five idle East seed readers and retain the active writer and saved reports. The
  pinned image passed a restart at one CPU per reader. Track admission for both replacement
  Jobs. See the [cutover checks](tmp/tasks/dev/east-reader-cutover-cFSJazST/README.md).

- Verify the East backup restore and final retired Splat alert clearance. Test Kafka recovery
  at 1.2 CPUs and prepare one-CPU replacements for the active mirror readers. Nautilus denied
  both replacements and both suspensions. See the
  [restore, recovery and admission checks](tmp/tasks/dev/urgent-kafka-0728-zCcbpPwv/README.md).

- Restore the 07:21 UTC Central backup and verify 65 terminal Job delivery records. Five
  removed Jobs kept their saved acknowledgments. See the
  [backup, delivery, and retention checks](tmp/tasks/dev/urgent-waits-0721-XiyoehN5/README.md).

- Set both maintained InfluxDB memory requests to 2 GiB. The pinned engine replayed a 107-shard
  recovery fixture under each workload's query settings. Nautilus denied the live dry runs. See
  the [sizing and admission checks](tmp/tasks/dev/influx-sizing-bHBECgFg/README.md).

- Audit Nautilus Pod utilization across three project namespaces. The account gate still
  rejected the reviewer dry run. Identify the active East seed and the steady database
  workloads with low use. See the
  [Pod audit](tmp/tasks/dev/pod-utilization-HtYj66pF/README.md).

- Apply inventory-bound launch exclusions during survey discovery. The isolated Dagster tick
  retained companion header proofs and froze both Big 1 plans. See the
  [admission and checkpoint checks](tmp/tasks/map/big1-admission-0631-XPJ568kf/README.md).

- Complete the private July 24 raster after per-tile filtering and a texturing retry. Block P
  row directions improved in two central windows. See the
  [P and Q comparisons](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-private-tiling-result.md).

- Qualify both Big 1 source inventories and replay same-day grouping. The added sources trigger
  a repeat-attempt hold on both Big 2 choices. See the
  [full source and grouping review](tmp/tasks/map/companion-native-0541-bH4g8ZX0/README.md).

- Measure the first private July 24 orthomosaic at 33% Block P coverage. Start a smaller
  OpenMVS tile trial with the retained depth maps. See the
  [coverage and private trial](./tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-private-tiling-result.md).

- Prevent zero-length Flux queries in the InfluxDB bridge's reverse history scan. The local
  replay preserves all 28 weekly windows. See the
  [failure and replay](tmp/tasks/dev/influx-reverse-0605-sfCu1lR8/README.md).

- Recheck both held Big 1 companion sources. The June 8 scan matches all 2,947 native headers
  and both companion JPEGs. See the
  [live holds and fresh scan](tmp/tasks/map/companion-native-0541-bH4g8ZX0/README.md).

- Recheck all five image input hashes and their receipt guards for the queued GitLab CI
  release. See the
  [release plan checks](tmp/tasks/dev/release-context-0536-XrcVZZ1n/README.md).

- Verify a restore of the 05:31 UTC East alert-audit backup. Both restored table fingerprints
  matched the receipt. See the
  [readback and isolated restore](tmp/tasks/dev/east-audit-0531-nmIok5PB/README.md).

- Verify the 05:21 UTC Central backup and terminal alert state for 65 firing and two retired
  Job UIDs. See the
  [backup and alert audit](tmp/tasks/dev/central-audit-0521-pl6yQUaQ/README.md).

- Use the last complete container set in the memory warning fallback. Both Prometheus replicas
  loaded the rule and preserved the four pending timers. See the
  [membership checks and rollout](tmp/tasks/dev/memory-snapshot-membership-0506-VzjnXmGU/README.md).

- Verify the 05:11 UTC West alert-audit backup and the next kube-state-metrics outage. Both
  replicas kept all four memory warning timers. See the
  [backup and outage evidence](tmp/tasks/dev/west-audit-0511-31x4Fppl/README.md).

- Reject zero-filled survey journals in the East Dagster backup writer and independent reader.
  See the [journal guard checks](tmp/tasks/dev/east-journal-header-0557-OZkpqDN8/README.md).

- Verify five fixed row-direction comparison windows for the July 24 P + Q private trial. See
  the
  [Block P control results](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/row-direction-controls.md).

- Verify memory warning continuity through the first exporter OOM kill after rollout. Both
  Prometheus replicas preserved the four original warning timers. See the
  [live evaluation check](tmp/tasks/dev/memory-warm-0328-20261127-I8t24K/README.md#first-natural-exporter-gap).

- Verify the 04:31 UTC East backup and audit 67 firing and two retired Job UIDs. Both retired
  Jobs retain private captures and one accepted failure email. See the
  [regional backup and terminal audit](tmp/tasks/dev/terminal-audit-0430-20261127-bs0dMW/README.md).

- Explain how two InfluxDB writer timeouts can yield one HTTP error. Replay the pinned logging
  writer and correlate the recurring standby failures with live storage samples. See the
  [recurrence and next capture](tmp/tasks/dev/influx-writer-recurrence-0411-20261127-Bmpwxj/README.md).

- Verify the original 04:13 UTC East Dagster schedule started with the repaired journal
  selection. See the
  [scheduled writer checks](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/scheduled-writer-start.md).

- Refresh the GitLab CI input plans after the shared-media and node placement changes. Verify
  that stale receipt hashes fail. See the
  [release context and write check](tmp/tasks/dev/release-context-0416-20261127-KssCYh/README.md).

- Verify another Xid 79 fault on the same Splat GPU. Keep the placement hold and the platform
  review open. See the
  [fault interval and live hold](tmp/tasks/dev/splat-gpu-recurrence-0408-20261127-eZNLu8/README.md).

- Verify both Pacific attachment alerts after the exporter restarts. Both returned to firing
  and neither delivery history showed a new notice. See the
  [attachment recurrence check](tmp/tasks/dev/memory-warm-0328-20261127-I8t24K/pacific-attachment-recurrence.md).

- Start the private July 24 P + Q raster trial from the verified sparse solution. Qualify both
  saved Block P comparison controls. See the
  [private trial and control checks](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-private-trial.md).

- Preserve pending Pod memory warnings through brief main exporter outages. Both Prometheus
  replicas loaded the verified rule and kept their existing timers. See the
  [live gap replay and rollout](tmp/tasks/dev/memory-warm-0328-20261127-I8t24K/README.md).

- Verify the scheduled West refresh and measure all five East checksum reader reservations. See
  the
  [original Jobs and both replicas' metrics](tmp/tasks/dev/priority-waits-0158-20261127-TA2nSr/west-refresh-and-east-reservations.md).

- Compare both local July 24 P + Q sparse reconstructions. RootDSP-SIFT recovered all 225 Block
  P shots and kept their horizontal errors below 0.82 m. See the
  [matched descriptor and survey checks](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/field-sparse-comparison.md).

- Qualify the local July 24 P + Q ODM metadata for all 380 families. Match the six camera
  records to the archive and run a sparse descriptor comparison. See the
  [metadata and camera checks](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/native-preflight.md).

- Verify both Pacific attachment alerts after the Prometheus replica restart. The other replica
  kept the alerts firing, and neither delivery history recorded another notice. See the
  [attachment and notification checks](tmp/tasks/dev/pacific-alert-restart-0325-20261127-hDZ2bn/README.md).

- Trace the omitted July 24 P + Q shots through the original OpenSfM track store and submit the
  local sparse baseline to run after metadata qualification. See the
  [reconstruction evidence](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/sparse-reconstruction.md).

- Compare the July 24 P + Q camera heights with bare-earth terrain. Bind all 380 exposures and
  check the omitted shots in the Block P comparison window. See the
  [terrain screen](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/terrain-screen.md).

- Verify the July 24 P + Q native header evidence. Preserve its Big-route hold and prepare the
  separate field metadata preflight. See the
  [source and admission evidence](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/native-preflight.md).

- Record the July 24 P + Q regeneration baseline. Verify the Block P row defects at the same
  scale as July 27 Big 3 and compare the source and reconstructed shots. See the
  [comparison and archive checks](tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/README.md).

- Measure the East seed reader reservations after their first-round reports and verify the
  Pacific CSI warnings against the exact claim identity. See the
  [live reservation and storage checks](tmp/tasks/dev/priority-waits-0239-20261127-gljmFf/README.md).

- Verify the scheduled 02:31 UTC East backup after Prometheus recovery. Both private object
  versions passed independent readback. See the
  [backup evidence](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/east-0231/README.md).

- Capture four memory warning timer resets after replica 1 restarted. Verify the startup
  behavior in a local control. See the
  [timer comparison](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/memory-restart.md).

- Verify replica 1 recovery and one accepted bridge recovery email. All three monitoring
  endpoints matched the scheduled West and Central backup times. See the
  [recovery checks](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/README.md).

- Verify the scheduled Central backup off PAS and restore its exact private archive. Both table
  fingerprints matched the receipt. See the
  [backup and restore checks](tmp/tasks/dev/priority-waits-0221-20261127-2jMXYX/README.md).

- Verify the Prometheus replica 1 Pod replacement and retain exact backup monitoring checks
  through the outage. See the
  [replacement and observer checks](tmp/tasks/dev/priority-waits-0215-20261127-8gbxPE/README.md).

- Verify the replica 1 outage from two nodes and the accepted bridge notification. The
  scheduled West backup passed exact-version readback. See the
  [outage evidence](tmp/tasks/dev/priority-waits-0207-20261127-Iht2iT/prom-replica1-outage.md).

- Compare all 15 Kueue restarts with CPU throttling and the other Pod probes on both nodes. The
  project account still needs the platform probe logs. See the
  [restart controls](tmp/tasks/dev/priority-waits-0207-20261127-Iht2iT/kueue-pressure.md).

- Verify the 69 firing Splat alerts against native Job UIDs, bridge acknowledgments, and
  exactly one accepted failure email each. See the
  [02:04 UTC audit](tmp/tasks/dev/priority-waits-0203-20261127-nB94p4/README.md).

- Restore the partial 17:21 UTC Central audit archive twice from its exact private version. The
  table fingerprints matched across restores. The scheduled Job remains failed without a
  completion receipt. See the
  [restore check](tmp/tasks/dev/priority-waits-0158-20261127-TA2nSr/README.md).

- Overlap up to eight destination metadata checks when merging shared-media mirror proofs. Keep
  proof order and atomic result publication. See the
  [writer regression and Linux benchmark](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md).

- Verify the 01:21 UTC Central alert-audit backup reached its scheduled deadline on PAS. Both
  Prometheus replicas and the public endpoint reported the terminal condition. See the
  [terminal result](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/original-central/README.md).

- Verify the 01:31 UTC East alert-audit backup. Independent readback verified both private
  object versions. Both Prometheus replicas and the public endpoint matched the native
  completion time. See the
  [East backup checks](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/east/README.md).

- Exclude PAS from future Central alert-audit backups after its registry timeout recurred.
  Retain the December 2 review. See the
  [placement and live verification](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/README.md).

- Plan and launch indexed mirror readers after the writer publishes each proof round. Bind the
  launch to the writer UID, claims, previous Jobs, and remaining deadline. See the
  [launcher checks](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/README.md).

- Verify clearance for four retired Splat Job alerts after their 30-minute sample window. The
  delivery audit matched the earlier acceptances. See the
  [clearance and delivery checks](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/retired-alerts/README.md).

- Verify the 01:11 UTC West alert-audit backup by exact object version. Both Prometheus
  replicas and the public endpoint matched the native completion time. See the
  [West backup checks](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/west/README.md).

- Let an explicit shared-media reader exit after its selected checksum round. Validate retained
  reports before a later round. Fresh Linux containers passed the proof checks. See the
  [reader and admission results](tmp/tasks/dev/priority-waits-0050-20261127-98zJh7/README.md).

- Release the East mirror receipt before rclone starts. Verify the staged checksum manifest
  before checking report coverage. The 998,928-file fixture reduced container memory peak by
  about 397 MiB and reported zero memory limit events. See the
  [readback measurements](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md).

- Verify the 00:31 UTC East alert-audit backup. Independent readback verified both private
  object versions. Both Prometheus replicas and the public endpoint matched the native
  completion time. See the
  [East backup checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/east/README.md).

- Check GitLab write access with a push dry run in the HTTPS helper. Keep credentials out of
  the temporary askpass file and keep local pre-push hooks on real pushes. See the
  [transport and test results](tmp/tasks/dev/gitlab-write-probe-20261127-rFONOw/README.md).

- Verify the 00:21 UTC Central alert-audit backup by exact object version. Both Prometheus
  replicas and the public endpoint matched the native completion time. See the
  [Central backup checks](tmp/tasks/dev/gitlab-write-probe-20261127-rFONOw/central/README.md).

- Verify the 00:11 UTC West alert-audit backup. Independent readback verified both private
  object versions. Both Prometheus replicas and the public endpoint matched the native
  completion time. See the
  [West backup checks](tmp/tasks/dev/priority-waits-0010-20261127-lii3Ih/west/README.md).

- Reduce the East mirror readback's Python peak by about 312 MiB. The worker passes the exact
  authenticated bytes to the standard JSON decoder and verifies the same 998,928-file fixture.
  See the
  [benchmark and validation](tmp/tasks/dev/east-readback-decode-2356-20261126-IVkf7l/README.md).

- Start a bounded capture for the next live memory recording gap. The retained outage tests
  triggered both replicas. Healthy inputs stayed on the shorter query. See the
  [gap capture](tmp/tasks/dev/memory-triggered-2350-20261126-vj7l2T/README.md).

- Make the November 27 East Dagster backup watcher resume its reader after a lost create
  response. Save the admitted Job before creation and check it on retry. See the
  [handoff tests and running watcher](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/README.md).

- Verify memory timer recovery with two local Prometheus processes and a failing test exporter.
  The guard kept its pending start time through recovery. See the
  [local Prometheus test](tmp/tasks/dev/memory-native-replay-2340-20261126-XdmhhM/README.md).

- Verify the latest CVAT and direct ODM health checks. Complete the 30-minute Prometheus
  capture with the same four pending memory timers on both replicas. See the
  [health and observer results](tmp/tasks/dev/urgent-2335-20261126-xphKK9/README.md).

- Verify the 23:31 UTC East backup by exact object version. Check the recorded success times of
  54 CronJobs for diagnostic ownership. See the
  [backup and owner audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md).

- Keep the weekly node review's freshness separate from native diagnostics. An owned diagnostic
  Job moved the last-success time and caused a false recovery email. The runbook now renders a
  standalone diagnostic. See the
  [schedule and alert audit](tmp/tasks/dev/node-review-2325-20261126-tJeMSA/README.md).

- Verify the 23:21 UTC Central alert-audit backup by exact object version. Recheck all 73
  firing Job UIDs against native failures and SMTP acceptances. See the
  [Central backup and alert audit](tmp/tasks/dev/central-audit-2321-20261126-NNVEWj/README.md).

- Compare Kafka broker startup with the steady-use audit. Broker 1 began recovering 623 logs
  and was Ready after 6 minutes 4 seconds. The startup metrics leave the two-core budget open.
  See the
  [Kafka startup comparison](tmp/tasks/dev/kafka-startup-2316-20261126-SK55Ik/README.md).

- Verify the 23:11 UTC West alert-audit backup by exact object version. Both Prometheus
  replicas and the public endpoint matched the native completion time. See the
  [scheduled backup and monitoring comparison](tmp/tasks/dev/west-audit-2311-20261126-FvXV3L/README.md).

- Match two later exporter OOM kills to pending memory warning resets on both replicas. Capture
  current scrape and recording inputs for the next natural gap. See the
  [timer reset comparison](tmp/tasks/dev/memory-gap-watch-2305-20261126-HrrjiL/README.md).

- Verify the 22:11 UTC West and 22:31 UTC East alert-audit backups by exact object version.
  Confirm the native West, Central, and East completion times on all three monitoring
  endpoints. See the
  [regional audit and Pacific check](tmp/tasks/dev/regional-audit-2302-20261126-xomKLj/README.md).

- Replay the pending memory warning with the maintained recording rules. The local guard
  requires fresh memory from each expected container and passed the existing behavior tests.
  See the [full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md).

- Replay pending memory alerts through short telemetry gaps. A bounded guard preserves the
  timer when fresh memory still matches the same Pod UID. See the
  [replays and live input check](tmp/tasks/dev/memory-pending-2250-20261126-Q6rF5O/README.md).

- Qualify a read-only check for the two retained CASPAR input paths. The published COLMAP image
  verifies synthetic model hashes and camera registration. Native admission remains blocked.
  See the
  [readback and admission evidence](tmp/tasks/dev/caspar-readback-2240-20261126-U6n1iR/README.md).

- Verify the four retained CASPAR Job bindings. Both immutable maps contain the approved
  1,366-image list. The Jobs remain suspended with no owned Pods. See the
  [input binding and hold checks](tmp/tasks/dev/urgent-2233-20261126-j1j1WZ/README.md).

- Guard the East seed readback handoff against a repeated NRP admission denial. The seed has
  four checksum reports. A local supervisor waits for the original observer before retrying the
  exact readback. See the
  [handoff and admission checks](tmp/tasks/dev/east-readback-admission-2226-20261126-VUUcI5/README.md).

- Compare InfluxDB resources around the standby write timeout. Both current containers recorded
  zero memory-limit events. The standby stayed below one GiB in the sampled window. See the
  [resource and backup checks](tmp/tasks/dev/urgent-2221-20261126-uV9V3R/README.md).

- Compare Kafka CPU use with partition leadership, traffic, and readiness. All 645 partitions
  had three replicas in sync. Both replicas recorded 16 failed readiness probes with no sampled
  readiness loss or new restarts. See the
  [broker and probe comparison](tmp/tasks/dev/kafka-utilization-2215-20261126-3RQWjh/README.md).

- Compare the latest NRP admission denial with the published 24-hour resource calculation. Both
  replicas identify two Kafka and two InfluxDB Pods with matching owner annotations. See the
  [resource and ownership checks](tmp/tasks/dev/nrp-admission-2207-20261126-gLAfTn/README.md).

- Verify that fresh mirror readers can finish a later checksum round after the original readers
  exit. The local fixture checks a changed path and verifies the final receipt with West
  removed. See the
  [fixture and scheduled health results](tmp/tasks/dev/mirror-one-round-proof-2200-20261126-KFj8sM/README.md).

- Measure East mirror reader reservations before and after checksum reports. Three readers held
  six CPUs and six GiB while waiting for the writer. See the
  [role and resource comparison](tmp/tasks/dev/east-reader-reservations-2157-20261126-yjhpIX/README.md).

- Verify repeated TimescaleDB StatefulSet replacements on all three regional copies. The
  sampled replacements retained the same database Pods, PVCs, and PostgreSQL start times. See
  the
  [controller cadence and SQL proof](tmp/tasks/dev/timescale-controller-2144-20261126-sGbhQZ/README.md).

- Compare TimescaleDB memory by role with current bridge target watermarks. The West primary
  peaked at 7.39 GiB including cache. Each streaming standby peaked below 1 GiB. See the
  [per-Pod capacity and watermarks](tmp/tasks/dev/timescale-failover-capacity-2139-20261126-ihty68/README.md).

- Verify the 21:31 UTC East audit backup. Both private object versions passed independent
  readback, and all three monitoring endpoints matched the Job completion. See the
  [scheduled writer and storage checks](tmp/tasks/dev/east-audit-2131-20261126-Yfj9pD/README.md).

- Trace the missing memory underuse warnings for four ThingsBoard database Pods. The latest
  proxy OOM kills interrupted both replicas. The longest pending warning lasted 3 hours 52
  minutes of the required six hours. See the
  [raw memory and scrape comparison](tmp/tasks/dev/memory-underuse-2131-20261126-EMhTK2/README.md).

- Establish the available monitoring window for the retired Central Splat stage Pod. The first
  namespace sample comes more than three hours after the Job failure. The original Pod UID
  still needs a retained native record. See the
  [Pod and namespace coverage checks](tmp/tasks/dev/stage-pod-uid-2125-20261126-v9RmnN/README.md).

- Verify the 21:21 UTC Central alert-audit backup. Both private object versions passed
  independent readback. Both Prometheus replicas and the public endpoint reported the native
  completion by 21:23:05 UTC. See the
  [writer, storage, and monitoring checks](tmp/tasks/dev/central-2121-20261126-lDOn6y/README.md).

- Verify the 21:11 UTC West alert-audit backup. Both private object versions passed independent
  readback. The 46-second image pull accounted for most of the 62-second Job. See the
  [native and storage checks](tmp/tasks/dev/west-audit-2111-20261126-8X1vss/README.md).

- Keep firing CPU underuse warnings active for three minutes through brief telemetry gaps. The
  captured replay covered six false recoveries. Both Prometheus replicas loaded the rule and
  retained all seven pending alert start times. See the
  [replay, delivery, and rollout checks](tmp/tasks/dev/urgent-health-2056-20261126-OWH0Oo/README.md).

- Verify that the 20:50 UTC direct ODM schedule recovered. Kubernetes and Dagster recorded
  success, and the latest 20 runs passed. Both monitoring replicas recorded a 25-minute runtime
  pull that overlapped both Chico image waits. See the
  [scheduled run and node timing](tmp/tasks/dev/chico-image-wait-2038-20261126-uFDTmu/README.md).

- Verify recovery after two image pulls waited on Chico. The bridge resumed its scheduled Jobs.
  The Mac monitor recorded one SMTP acceptance each for failure and recovery. The original
  direct ODM run completed after three ticks skipped. See the
  [image events, terminal outcomes, and delivery audit](tmp/tasks/dev/chico-image-wait-2038-20261126-uFDTmu/README.md).

- Verify the 20:31 UTC East alert-audit backup by exact private object version. Both Prometheus
  replicas and the public endpoint matched the original Job's completion time. See the
  [scheduled Job and readback](tmp/tasks/dev/east-audit-2031-20261126-RSZN4j/README.md).

- Report Dagster Pods that stay Pending after assignment and the existing grace period. The
  packaged checker detects the live case that had no Warning event. See the
  [replay and full gate](tmp/tasks/dev/odm-pending-health-20261126-7YUipP/README.md).

- Verify both private versions from the 20:21 UTC Central backup. The scrape timing explains
  the 30-second gap between the replicas' recorded success times. See the
  [writer, readback, and monitoring comparison](tmp/tasks/dev/central-2021-20261126-K527ai/README.md).

- Confirm that the 20:20 UTC direct ODM tick skipped while the previous launcher waited on an
  image pull after the Chico reboot. See the
  [live launcher and schedule checks](tmp/tasks/dev/odm-liveness-2010-20261126-jNDqrW/README.md).

- Compare both replicas' retained Pacific OSD and pool samples. Three OSDs stayed down and out
  in the returned samples, and five placement groups stayed incomplete. See the
  [sample window and activation counters](tmp/tasks/dev/pacific-osd-timeline-20261126-fIdPUp/README.md).

- Verify 22 private captures and one accepted failure per UID for seven retired Splat Jobs.
  West kept execution logs for four of the Jobs. See the
  [exact archives and delivery audit](tmp/tasks/dev/retired-splat-2003-20261126-YSEAzd/README.md).

- Keep the CVAT TLS and CephFS free-space checks off `prp-gpu-2.t2.ucsd.edu`. Two scheduled TLS
  Jobs and the hourly CephFS Job passed with the new placement rule. See the
  [live placement and scheduled checks](tmp/tasks/dev/health-placement-20261126-RhuCa1/README.md).

- Match the Central S3 ingress to HAProxy response counters around two redirect events. Both
  replicas show Central 3xx increments and flat West and East controls. See the
  [route and response counter comparison](tmp/tasks/dev/central-route-1950-20261126-aEyc9h/README.md).

- Verify that each of the 73 firing terminal Job UIDs had one accepted failure notification.
  Both monitoring replicas and the public endpoint matched the native Job set. See the
  [terminal Job and SMTP audit](tmp/tasks/dev/terminal-job-recheck-1945-20261126-LVt3zh/README.md).

- Verify the 19:31 UTC East alert-audit backup. Both private object versions passed readback.
  The native success time matched both Prometheus replicas and the public endpoint. See the
  [writer and independent readback](tmp/tasks/dev/east-audit-1931-20261126-pPklGx/README.md).

- Confirm stalled block-device requests during the CVAT Redis probe failure. Nine completed
  writes added 96.816 seconds of combined write time. The storage owner needs the acting
  placement groups and logs. See the
  [raw counter comparison](tmp/tasks/dev/cvat-redis-io-window-20261126-iawGDI/README.md).

- Verify that the InfluxDB replication header can produce the `Date` request metric label.
  Compare the standby's single HTTP 500 response with the two writer timeout increments. See
  the
  [pinned parser and request metric comparison](tmp/tasks/dev/influx-writer-recurrence-1913-20261126-kT3LUG/README.md).

- Verify the 19:21 UTC Central backup on a separate native reader. The reader checked both
  private object versions. See the
  [scheduled backup and alert checks](tmp/tasks/dev/east-audit-restore-1831-20261126-0qgtGN/next-central/README.md).

- Reopen the InfluxDB writer timeout diagnosis after two new standby timeouts. Compare the
  primary log, standby request counters, and RBD latency. See the
  [recurrence and replication checks](tmp/tasks/dev/influx-writer-recurrence-1913-20261126-kT3LUG/README.md).

- Verify recovery checks for the CVAT TLS and CephFS deadlines. Confirm both failure messages
  and the independent monitor's failure and recovery messages during the Kueue outage. See the
  [native and delivery audit](tmp/tasks/dev/scheduled-deadlines-1900-20261126-LcTyij/README.md).

- Trace the November 25 Job admission gap to Kueue webhook call errors. Both replicas report
  zero available Kueue managers and 15 restarts near failed liveness probes. See the
  [API server and Kueue comparison](tmp/tasks/dev/admission-webhook-recheck-20261126-wr86sS/README.md).

- Verify public standby pagination with a 21,635-reading download and six native health
  requests under the five-second deadline. See the
  [download and probe checks](tmp/tasks/dev/standby-download-recheck-20261126-x7wEqb/README.md).

- Verify private West archive versions for four failed CVAT autoscaler Pods. Each archived
  traceback matches the native log. See the
  [archive and delivery check](tmp/tasks/dev/cvat-autoscaler-archive-20261126-QEaazP/README.md).

- Identify the CVAT Redis volume and the Ceph OSD with the highest latency during the stall.
  The exact placement group comparison remains open. See the
  [OSD, device, and volume evidence](tmp/tasks/dev/cvat-rbd-attribution-20261126-BmgoVk/README.md).

- Restore the exact 18:21 UTC Central and 18:31 UTC East audit backups in isolated PostgreSQL
  instances. Both tables in each restore match their receipt fingerprints. See the
  [restore and monitoring checks](tmp/tasks/dev/east-audit-restore-1831-20261126-0qgtGN/README.md).

- Verify CVAT recovery after the Redis liveness restart. Two failed autoscaler Jobs coincided
  with slow RBD operations and a 92-second append-only file replay. See the
  [native recovery and storage checks](tmp/tasks/dev/cvat-autoscaler-1826-20261126-o4MmlL/README.md).

- Verify the recovered 18:21 UTC Central backup on a separate native reader. Both private
  versions pass readback. See the
  [native reader and alert checks](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/central-1821.md).

- Verify the June 8 Big 2 metadata receipts and dry run its exact processor plan. See the
  [frozen selection and processor review](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/dagster.md).

- Add a GitLab CI target for the retained CASPAR solver and maintained COLMAP package. See the
  [review runner instructions](k8s/ci/README.md#build-pipeline).

- Check the four retained CASPAR Jobs against the published COLMAP image. A local build
  preserves the retained solver executable and accepts their command. See the
  [retained solver and package comparison](tmp/tasks/dev/caspar-entrypoint-1813-20261126-cHnyTb/README.md).

- Verify the first scheduled Dagster run on the new image and start the June 8 Big 2 metadata
  preflight from its frozen admission. See the
  [batch and preflight evidence](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/dagster.md).

- Reproduce the 57 due node reviews and four due process reviews with the live registry and the
  pinned reviewer. See the
  [native run and local comparison](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/reviewer.md).

- Activate the published Dagster retry image in the webserver, daemon, and run launcher. Both
  services passed readiness with all schedules running. See the
  [native rollout and schedule checks](tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/dagster.md).

- Verify the published COLMAP restore on both West CephFS paths. The model files and archived
  receipts match byte for byte. See the
  [native restore checks](tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/colmap.md).

- Verify native admission recovery, the Central backup's exact versions, and the East Dagster
  bulk receipt. See the
  [native and dry-run checks](tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/README.md).

- Verify the Splat GPU hold after Xid 79 and node GPU faults on `ry-gpu-08`. See the
  [fault window and placement check](tmp/tasks/dev/regional-audit-1737-20261126-G8OyK3/splat-gpu.md).

- Document Central's conditional backup upload and receipt failure checks. Verify the West and
  East backups that ran around the Central failure. See the
  [regional readback and live alert rule](tmp/tasks/dev/regional-audit-1737-20261126-G8OyK3/README.md).

- Add bounded Central S3 redirect diagnostics to the audit backup writer. The packaged SDK
  fixture confirms the original request target and retry limit. See the
  [redirect and restore checks](tmp/tasks/dev/central-redirect-evidence-20261126-gwqyyA/README.md).

- Verify the combined alert-audit image with the updated package pin and archive identity
  changes. The isolated restore and ten capture scenarios passed. See the
  [current release checks](tmp/tasks/dev/priority-waits-1715-20261126-KXK2zL/README.md).

- Trace the 17:21 UTC Central audit backup failure to its completion receipt upload. Central
  retained one readable private archive version. See the
  [writer failure and object check](tmp/tasks/dev/priority-waits-1715-20261126-KXK2zL/central-failure/README.md).

- Verify InfluxDB standby liveness over 24 hours on both replicas. The public readings route
  and the API Pod's standby service checks passed. See the
  [standby health check](tmp/tasks/dev/standby-recheck-1708-20261126-wlvwYk/README.md).

- Match one Prometheus replica difference to a genuine drop in the West reader's CPU use. Both
  replicas cleared the warning, and the bridge recorded one accepted recovery. See the
  [CPU and delivery comparison](tmp/tasks/dev/active-waits-1656-20261126-DgOcXO/replica-analysis.md).

- Check the legacy node-review script ConfigMap in its live namespace. The current reviewer
  uses the data-only registry. Argo and PodTemplate reference checks remain open. See the
  [retained ConfigMap check](tmp/tasks/dev/active-waits-1656-20261126-DgOcXO/README.md).

- Verify the 16:31 UTC East audit backup by exact private object version. The encrypted archive
  matches its receipt, which contains both table fingerprints. See the
  [scheduled East backup check](tmp/tasks/dev/east-audit-1631-20261126-Re5zu2/README.md).

- Verify one accepted failure email for each of three retired Central prefetch Job UIDs.
  Confirm all three alerts cleared without a new delivery or capture. Identify one additional
  missing execution stream. See the
  [delivery and archive checks](tmp/tasks/dev/prefetch-retirement-1643-20261126-8IbydM/README.md).

- Confirm the live East seed uses the published West-source reconciliation worker. All four
  remaining checksum readers advanced over 47 minutes. See the
  [runtime and reader checks](tmp/tasks/dev/east-mirror-progress-1635-20261126-rsX700/README.md).

- Verify the 16:21 UTC Central audit backup by exact private object version. Both Prometheus
  replicas and the public endpoint report the native completion time. See the
  [scheduled backup check](tmp/tasks/dev/node-review-1629-20261126-GNePp2/central-1621.md).

- Verify that the NRP account utilization gate also blocks the 100-millicore node reviewer.
  Both replicas reported zero allocatable GPUs on Haosu-22. See the
  [review and admission checks](tmp/tasks/dev/node-review-1629-20261126-GNePp2/README.md).

- Verify CVAT autoscaler recovery after both attempts lost access to Redis during Pod
  replacement. The next scheduled Job completed at 16:01:42 UTC. See the
  [Job and Redis evidence](tmp/tasks/dev/batch-name-only-1612-20261126-jUXBsv/cvat/README.md).

- Keep an unknown outcome and archive only the alert when a failure or disappearance alert has
  no valid Job UID. See the
  [name-only alert checks](tmp/tasks/dev/batch-name-only-1612-20261126-jUXBsv/README.md).

- Use the native Job and Pod UIDs to select Job diagnostics and Events. Keep collected logs
  only when the Pod identity matches before and after the log reads. See the
  [archive identity checks](tmp/tasks/dev/batch-archive-uid-1557-20261126-jP970h/README.md).

- Release the raw shared-media receipt after parsing to reduce memory during destination-only
  readback. Keep the receipt digest and every file checksum check. See the
  [full-size readback checks](tmp/tasks/dev/east-readback-scale-1544-20261126-Hl2nWY/README.md).

- Check three days of resource history for workloads considered for NRP admission recovery.
  Preserve Kafka probe headroom, ThingsBoard scaling thresholds, and InfluxDB recovery memory.
  The account portal needs sign-in to show the actual violation list. See the
  [resource history](k8s/monitoring/incidents/2026-11-26-nrp-job-admission.md#request-checks-for-kafka-thingsboard-and-influxdb).

- Confirm the NRP denial applies to account resource use. Compare live requests and measured
  use from 60 Pods on both replicas. Preserve the active East seed while the portal's exact
  violation list remains open. See the
  [admission and resource checks](k8s/monitoring/incidents/2026-11-26-nrp-job-admission.md).

- Identify the shared monitoring Deployment and record the eight proxy OOM windows for its
  owner. Both Prometheus replicas reported no further failed scrapes through 15:29 UTC. See the
  [incident record](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md).

- Verify the 15:21 UTC Central audit backup by exact private object version. Scrape timing
  accounts for the 30-second difference between the two recording rules. See the
  [backup and timing checks](tmp/tasks/dev/central-lag-east-1524-20261126-E8VDTp/README.md).

- Keep the CVAT import autoscaler off Chase CI-07 after two Job deadlines. The next three
  scheduled Jobs completed in 23, 26 and 33 seconds on other nodes. See the
  [deadline and placement checks](tmp/tasks/dev/cvat-chase07-1515-20261126-ZWptiI/README.md).

- Verify the 14:21 UTC Central audit backup. The writer completed in 25 seconds. A separate
  local reader verified both private versions and the archive hash. Both Prometheus replicas
  and the public endpoint recorded the exact success time. See the
  [scheduled backup evidence](tmp/tasks/dev/central-audit-1421-20261126-BSJaUp/README.md).

- Queue and archive brief Splat Job controller `FailedCreate` events by native Event UID.
  Preserve evidence across API expiry and retries. See the
  [capture checks](tmp/tasks/dev/splat-controller-events-1450-20261126-HydUiJ/README.md).

- Archive rejected child Job submissions from the delegated Splat runner when capture is
  enabled. Reuse the pinned failure runtime and retain the original child apply exit code. See
  the
  [delegated runtime checks](tmp/tasks/dev/splat-delegated-admission-1434-20261126-XK7ZYX/README.md).

- Archive failed applies from the local Splat submitter, including quota rejections before
  Kubernetes creates a Job. Preserve the original exit status and redact credentials. See the
  [local archive checks](tmp/tasks/dev/splat-submit-admission-1420-20261126-AjbCip/README.md).

- Add a warning for a started Splat Job without an observed Pod. Exclude suspended Jobs and
  archive native controller events by Job UID. The change still needs CI publication and a
  scheduled bridge check. See the
  [monitoring checks](tmp/tasks/dev/splat-admission-monitor-1405-20261126-Y3V6RP/README.md).

- Match all eight paired kube-state-metrics scrape failures to proxy OOM kills. Both replicas
  show the same eight failed containers with lifetime memory maximums of 41.16 to 42.86 MiB.
  The configured limit is 40 MiB. See the
  [production memory comparison](tmp/tasks/dev/ksm-production-memory-1400-20261126-aZvi3W/README.md).

- Test the running kube-state-metrics proxy image with two overlapping synthetic scrapes. Both
  responses passed at the production 40 MiB limit. The monitoring owner still needs production
  memory measurements at the OOM kills. See the
  [test and live checks](tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md).

- Reconcile the held direct ODM recovery task with the live queue. All four plans in its only
  approved journal are complete. Public reads match their rasters and both index tiles per
  area. The December 2025 H4 work stays deferred under the Map task. See the
  [journal and readback checks](tmp/tasks/dev/recovery-journal-audit-1340-20261126-RVK5LF/README.md).

- Trace seven shared scrape failures to OOM kills in the main kube-state-metrics proxy. The
  latest failure reset both connections. Both replicas kept the CPU warning active through the
  live gap. See the
  [proxy and alert evidence](tmp/tasks/dev/ksm-cpu-gaps-1330-20261126-shYKPb/README.md).

- Verify the 13:21 UTC Central audit backup. The writer finished in 19 seconds. An independent
  local reader verified both private versions and the archive hash. Both Prometheus replicas
  and the public endpoint recorded the success. See the
  [scheduled backup evidence](tmp/tasks/dev/urgent-alert-recheck-1313-20261126-YWDNBk/README.md#central-audit-backup).

- Keep the CPU pressure warning active for three minutes through a short drop or telemetry gap.
  The captured trace reproduces two false recoveries on the original rule. Both replicas loaded
  the change and kept the pending alert's start time. See the
  [delivery audit and replay](tmp/tasks/dev/urgent-alert-recheck-1313-20261126-YWDNBk/README.md#cpu-pressure-warning).

- Run the published COLMAP restore image on isolated Linux ext4 volumes. All five model files
  matched the archived worker. Only the order of the model keys differs in the result receipt.
  NRP still denies the exact native CephFS verifier. See the
  [runtime and receipt comparison](tmp/tasks/dev/colmap-runtime-1303-20261126-lyG9vB/README.md).

- Keep Chase CI-07 off the alert bridge and both ChirpStack archive watchdogs after container
  startup failures and an eviction. All three 12:59 UTC Jobs passed on other nodes. The bridge
  reconciled 85 firing alert series. See the
  [incident and scheduled verification](tmp/tasks/dev/bridge-1155-1205-20261126-WLc2d0/README.md).

- Limit East checksum reader metadata scans to eight concurrent file checks and preserve plan
  order. The full gate passed, and an isolated Linux check verified 64 files after source
  removal. See the
  [metadata samples and runtime checks](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md).

- Verify the GitLab Dagster image for the Big 2 scheduled metadata retry. The exact container
  loaded the schedule and matched six CI source hashes. NRP denied the native smoke Job and
  both Deployment image dry runs. See the
  [release and admission evidence](tmp/tasks/dev/dagster-retry-release-1226-20261126-nKLpvy/README.md).

- Verify the 12:21 UTC Central audit backup. The writer finished in 20 seconds. A local reader
  verified both exact private object versions and the archive hash. Both Prometheus replicas
  recorded the success. See the
  [Central backup proof](tmp/tasks/dev/big2-metadata-1214-20261126-dsbaPX/README.md#central-backup-at-1221-utc).

- Recheck the June 8 Big 2 metadata handoff. The frozen admission matches the journal, and the
  current retry code passed the full gate and 42 focused checks. The deployed Dagster image
  lacks the queue code. The planned STAC item and both raster objects are absent. See the
  [handoff evidence](tmp/tasks/dev/big2-metadata-1214-20261126-dsbaPX/README.md).

- Parse the complete West survey journal from the source claim. It contains 55 products and one
  retained June 8 Big 2 metadata Job failure. All 20 sampled direct ODM runs succeeded. See the
  [source verification](tmp/tasks/dev/reference-terminal-1202-20261126-15sHUA/README.md#west-survey-journal-and-east-readback).

- Verify the 12:00 UTC reference-ingest run. It checked 777 documents with zero errors. Both
  Prometheus replicas recorded the same success time. See the
  [native run and time checks](tmp/tasks/dev/reference-terminal-1202-20261126-15sHUA/README.md).

- Verify the B-North Splat sky-color replay retry. It uses the same image, removes the NumPy
  import and checks the original PLY digest. Kubernetes records the retry as complete. See the
  [replay evidence](tmp/tasks/dev/urgent-reference-1158-20261126-lKA6To/README.md).

- Verify that both West checksum readers started hashing for the East shared-media seed. All
  three East readers remained in their metadata pass. The writer had no shard reports. See the
  [reader and relay checks](tmp/tasks/dev/east-shard-followup-1152-20261126-H4CY5b/README.md).

- Verify completion of the original East Dagster bulk copy. The writer matched 136,064 files.
  Its receipt omits the survey journal, and NRP denied the independent bulk reader. The next
  scheduled writer uses the corrected journal selection. See the
  [writer and reader evidence](tmp/tasks/dev/east-survey-selection-20261125-C3Wj2h/README.md#original-writer-completion).

- Verify a retained Dagster step log for one missing Kubernetes Pod. The worker-start event
  identifies the Job. The exact S3 stderr version matches the Dagster API's 3,133 bytes. The
  original Pod execution stream remains open. See the
  [Dagster log verification](tmp/tasks/dev/queue-recheck-1134-20261126-4ID8yI/README.md).

- Verify the final East Dagster checksum stage and the Pacific storage fault. The staged East
  receipt has 136,064 entries and omits the survey journal. Both replicas reported three
  Pacific OSDs down with their `activate` init containers in `CrashLoopBackOff`. See the
  [regional storage checks](tmp/tasks/dev/urgent-recheck-1126-20261126-JgqNGb/README.md).

- Verify the 11:21 UTC Central audit backup. It completed in 26 seconds. A local reader
  verified both private object versions and the archive hash after NRP denied Job admission.
  Both Prometheus replicas recorded the exact success time. See the
  [backup and scrape evidence](tmp/tasks/dev/central-audit-1121-20261126-ap1B47/README.md).

- Recover the Mac Studio nightly upload after a West S3 listing timeout. Verify the old writers
  stopped, release the failed run's ticket, and start the standard LaunchAgent. The retry
  finished at 11:44 UTC. A signed West listing confirmed its ticket was absent, and the 11:48
  UTC archive dead-man Job passed. See the
  [Studio recovery checks](tmp/tasks/dev/wait-skip-1103-20261126-06EMXk/README.md).

- Verify startup of the fifth East checksum reader on its original Pod and pinned image.
  Kubelet measured 4.962 seconds for the pull and nearly two hours including waiting. All five
  readers report Ready. See the
  [startup and pull timing](tmp/tasks/dev/east-reader-start-1053-20261126-8acigQ/README.md).

- Update the alert-audit backup image's Alpine Expat pin to `2.11.0-r0`. The previous pin
  failed in GitLab job 199425. The Linux amd64 build passed and restored both tables from an
  encrypted test snapshot. See the
  [build and restore checks](tmp/tasks/dev/audit-backup-ci-1040-20261126-Ud0yA2/README.md).

- Compare the East checksum readers before hashing. All four running readers gained CPU time
  between samples and waited on CephFS metadata at the first sample. Two other Pods started
  containers on the node where the fifth reader still waits for a sandbox. See the
  [reader stage evidence](tmp/tasks/dev/east-reader-stage-1035-20261126-enCs4R/README.md).

- Compare kube-state-metrics handler time with both Prometheus replicas' scrape durations. The
  two longest scrapes took 124 and 131 seconds. Exporter samples point to a delay outside the
  measured handler. See the
  [timing evidence](tmp/tasks/dev/ksm-scrape-stage-1026-20261126-yJRoJC/README.md).

- Verify the 10:21 UTC Central audit backup. It completed in 20 seconds. Both Prometheus
  replicas recorded its exact success time. A local reader verified both private versions and
  the archive hash after NRP denied native reader admission. See the
  [backup evidence](tmp/tasks/dev/central-audit-1021-20261126-2a5mwru8/README.md).

- Verify the East seed checksum handoff for 998,928 files. The writer published all five
  assignments. Four readers started, and East slot 1 still lacked a ready sandbox. See the
  [handoff evidence](tmp/tasks/dev/bridge-release-smoke-0839-20261126-WHnUJz/east-seed.md#distributed-checksums).

- Review the two GPU exclusions due November 26. Both hosts still have platform `NoSchedule`
  taints. The original allocation probes remain pending. See the
  [node review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md).

- Recover terminal capture receipts from the exact archived Job UID before starting a new
  capture. Resume interrupted lookups at the last checked folder. The full gate passed, and the
  packaged command found the two earlier B-North receipts with zero S3 writes. See the
  [verification](tmp/tasks/dev/capture-receipt-reuse-0942-20261126-zbiYJN/README.md).

- Compare the current East and West Dagster survey journals. Both contain nonzero data, and
  their hashes differ. The East copy is dated November 24, and the West copy is dated
  November 26. See the
  [journal readback](tmp/tasks/dev/east-survey-selection-20261125-C3Wj2h/README.md#current-journal-pair).

- Verify bridge recovery after the 09:33 UTC deadline. The 09:41 scheduled Job completed on the
  pinned image in 25 seconds and reconciled 85 firing alert series. See the
  [native recovery evidence](tmp/tasks/dev/terminal-alert-audit-0934-20261126-GuqGhN/README.md#bridge-schedule).

- Audit 83 firing terminal Job alerts across both Prometheus replicas and the public endpoint.
  All matched native failures. The new B-North mapping failure had one SMTP acceptance and
  three stored captures. A rollout snapshot shows why the bridge retried the archived UID. See
  the
  [terminal Job and capture audit](tmp/tasks/dev/terminal-alert-audit-0934-20261126-GuqGhN/README.md).

- Check Central and East S3 for 16 missing Job execution streams. Both regions completed the
  exact-prefix version checks. Neither returned matching Pod metadata or execution logs. See
  the
  [regional archive checks](tmp/tasks/dev/retained-log-regions-0926-20261126-9d4112mj/README.md).

- Verify nine worker source files in the COLMAP image from GitLab job 199346. Their hashes
  match the release commit. NRP denied admission for the native CephFS check. See the
  [publication and package evidence](tmp/tasks/dev/colmap-ci-0919-20261126-uQN7eT/README.md).

- Verify the 09:21 UTC Central audit backup. Both Prometheus replicas reported its exact
  completion time. A local reader verified the two private versions and the archive hash after
  NRP denied the reader Job. See the
  [scheduled backup and local readback](tmp/tasks/dev/central-audit-0921-20261126-i_ujq7vm/README.md).

- Trace the East seed delay to the destination inventory. The writer reached 390,000 East files
  and reported CephFS metadata waits. The fifth reader has an attached volume and waits for its
  image. See the
  [seed progress check](tmp/tasks/dev/bridge-release-smoke-0839-20261126-WHnUJz/east-seed.md#destination-inventory).

- Qualify the Dagster image from GitLab job 199345. The native import check passed in 26
  seconds. The receipt matches the merged commit, input hash and verified digest. See the
  [publication check](tmp/tasks/dev/direct-odm-live-0813-20261126-tz7hdy/README.md#dagster-ci-receipt).

- Verify scheduled PurpleAir recovery after the 08:50 UTC deadline failure. The delayed 09:00
  UTC Job completed in nine seconds. InfluxDB and ThingsBoard both accepted its writes. See the
  [native recovery evidence](tmp/tasks/dev/deadline-pair-0859-20261126-8FTdxQ/README.md).

- Trace three alert differences across 21 Prometheus samples. The last retired Job alert
  cleared. The CVAT and PurpleAir warning differences match delayed scrape results. The next
  CVAT autoscaler Job passed. See the
  [replica comparison](tmp/tasks/dev/replica-window-0852-20261126-wh4SJA/README.md).

- Deploy the verified alert bridge image from GitLab job 199335. It retains confirmed terminal
  Job deliveries during replica loss and reuses capture receipts by Job UID. The first
  scheduled Job reconciled 85 firing alert series. See the
  [release verification](tmp/tasks/dev/bridge-release-smoke-0839-20261126-WHnUJz/README.md).

- Trace the East shared-media seed failure to an API eviction before a node reboot. The East
  claim still has its required directories and 1.87 TiB free. A read-only check found no
  success receipt or exclusive writer lock. See the
  [eviction and destination check](tmp/tasks/dev/east-seed-evicted-0834-20261126-uGpcJQ/README.md).

- Verify West archive versions for seven absent Splat Jobs. Five have 4,050 saved execution
  lines. Each Job UID has one accepted failure email. Two Pod execution streams remain missing.
  See the
  [archive and delivery audit](tmp/tasks/dev/terminal-retired-check-0826-20261126-PqN0mb/README.md).

- Verify the twelfth scheduled Central alert-audit backup. The writer completed in 21 seconds.
  A reader on a different node checked both private versions. Both Prometheus replicas reported
  the writer's exact success time. See the
  [backup and exact readback](tmp/tasks/dev/central-audit-0821-20261126-mTBK46/README.md).

- Verify current CVAT and direct ODM recovery. CVAT returned HTTP 200 and had a ready backend
  endpoint. All 20 sampled Dagster runs succeeded. The live survey journal differs from an
  all-zero file. The approval still has one failed H4 COG step. See the
  [service and raster evidence](tmp/tasks/dev/direct-odm-live-0813-20261126-tz7hdy/README.md).

- Verify bridge container startup after a missing NVIDIA runtime error on
  `ry-gpu-08.sdsc.optiputer.net`. The bridge module loaded on that node and on the control node
  with the same pinned images. See the
  [startup checks](tmp/tasks/dev/bridge-gpu08-0802-20261126-KqG3Zk/README.md).

## 2026-11-25

- Verify alert polling recovery after Prometheus replica 1 finished replay. Both named replicas
  answered queries. The 07:57 UTC bridge Job reconciled 95 firing alert series and the saved
  outage state cleared. See the
  [recovery and alert comparison](tmp/tasks/dev/bridge-live-0756-20261125-IjINUh/README.md).

- Exclude `prp-gpu-2.t2.ucsd.edu` from both ChirpStack dead-man schedules after three deadline
  failures. The first six scheduled Jobs passed after the change. See the
  [placement and native Job checks](tmp/tasks/dev/deadman-placement-0725-20261125-rUj3eh/README.md).

- Verify full independent Central regional artifact readback. The reader downloaded 83,349
  compute logs and verified all eight approval archive hashes. See the
  [scheduled recovery and full readback](tmp/tasks/dev/central-artifacts-finished-0728-20261125-qptwHz/README.md).

- Verify the eleventh scheduled Central audit backup. The writer finished in 26 seconds. A
  reader on a different node verified both private versions and the archive hash. See the
  [backup and exact readback](tmp/tasks/dev/central-audit-0721-20261125-AbkABU/README.md).

- Verify private West capture versions for three absent Splat Jobs. The stored records match
  all three original Job UIDs. The reader verified 3,884 execution log lines, and the archive
  has one SMTP acceptance per Job failure. See the
  [capture and delivery audit](tmp/tasks/dev/removed-splat-capture-0718-20261125-plx7mg/README.md).

- Trace four scheduled Job deadlines to two nodes. Three Jobs used cached images on Haosu-09.
  The bridge started one second before it was stopped after two delayed pulls. The external
  monitor's freshness failure and recovery emails both reached SMTP. See the
  [deadline and delivery audit](tmp/tasks/dev/replica1-replay-0711-20261125-MxMMaO/README.md).

- Verify two exact private object versions restored by the scheduled Central artifact copy. The
  writer compared 83,349 compute logs and eight approval archives. Full independent readback
  remains open. See the
  [exact restored versions](tmp/tasks/dev/urgent-live-0702-20261125-P0tjEV/README.md#central-restored-versions).

- Verify scheduled East CVAT backup recovery. The writer finished in 485 seconds. A separate
  reader verified the exact receipts, encrypted bundle and all 337 private object versions. See
  the
  [scheduled recovery evidence](tmp/tasks/dev/urgent-backup-readback-0657-20261125-tmH7qa/README.md#east-cvat).

- Verify one accepted outage notification after replica 1 lost readiness. The worker rebooted.
  All 106 terminal Job alerts on replica 0 match native failures and saved acknowledgments. See
  the
  [outage delivery audit](tmp/tasks/dev/alert-outage-impact-0651-20261125-r0biub/README.md).

- Confirm a second alert polling outage after Prometheus replica 1 lost readiness. The bridge
  recorded six consecutive failed polls. A bounded observer checks both endpoints and the next
  scheduled reconciliation. See the
  [replica 1 outage evidence](tmp/tasks/dev/urgent-followup-0645-20261125-fgnZzr/README.md#prometheus-and-alert-bridge).

- Verify Prometheus replica recovery and resumed alert reconciliation. The scheduled bridge
  reconciled 115 firing alerts and cleared the outage state. The replicas agreed on 106
  terminal Job alerts after replay. See the
  [recovery evidence](tmp/tasks/dev/prometheus-replica0-dns-20261125-b5f8PE/README.md).

- Preserve confirmed terminal Job alerts when a Prometheus replica is unavailable. The bridge
  retains positive terminal observations across retries and retries durable deliveries.
  Recovery requires complete reads. See the
  [alert checks](tmp/tasks/dev/terminal-alert-replica-loss-20261125-d44xa6/README.md).

- Verify the tenth scheduled Central audit backup. The independent reader verified both private
  versions and the archive hash. See the
  [backup and readback](tmp/tasks/dev/central-audit-0621-20261125-zRG5pU/README.md).

- Compare CVAT Redis slow-fsync warnings with the two captured autoscaler deadlines. Neither
  Job overlapped a warning after application startup. Two Jobs that overlapped warnings
  completed. See the
  [fsync timing check](tmp/tasks/dev/cvat-redis-fsync-followup-20261125-hBckLv/README.md).

- Confirm the email bridge missed seven alert polls when Prometheus replica 0 was unreachable.
  The scheduled Job exited zero during the outage. See the
  [bridge and replica evidence](tmp/tasks/dev/prometheus-replica0-dns-20261125-b5f8PE/README.md).

- Trace the CVAT autoscaler exit 255 after a host reboot and during runtime errors. Both
  replicas report a newer kernel and a kubelet restart. The replacement Pod completed on the
  same node. See the
  [host and runtime evidence](tmp/tasks/dev/cvat-exit255-followup-20261125-jbFBgv/README.md).

- Exclude PAS from CVAT autoscaler placement after the pinned init image pull times out again
  at the same registry address. The next three scheduled Jobs pass in 16 to 17 seconds. See the
  [recurrence and placement check](tmp/tasks/dev/pas-registry-followup-20261125-eFAwnY/README.md).

- Verify six hours of stable InfluxDB standby timeout and HTTP 500 counters. A bounded observer
  now captures both Prometheus replica views and the database logs on a counter change. See the
  [timeout follow-up](tmp/tasks/dev/influx-timeout-followup-20261125-ehEdT2/README.md).

- Match the delayed Central backup reader on Haosu-07 to a concurrent 10 to 20 GB image pull.
  Both Prometheus replicas show the overlap and the following disk pressure. Two CVAT Jobs then
  completed on the same node. See the
  [pull timing](tmp/tasks/dev/haosu-recurrence-20261125-aGOzJs/README.md).

- Verify the ninth scheduled Central audit backup. The first reader reached its deadline during
  image pull. A separate reader verified both private versions and the archive hash. Both
  Prometheus replicas recorded the writer's exact success time. See the
  [backup and reader retry](tmp/tasks/dev/central-audit-0521-20261125-e1u90O/README.md).

- Exclude `sdsmt.gp-argo.greatplains.net` from the CVAT import worker autoscaler after three
  Job deadlines. The next three scheduled Jobs finish in 17 to 25 seconds. See the
  [placement check](tmp/tasks/dev/cvat-sdsmt-placement-20261125-tKlrUC/README.md).

- Render suspended mirror writer and reader CronJobs from a matching GitLab CI receipt and
  bound claims. Two consecutive native runs pass independent readback. See the
  [schedule checks](tmp/tasks/dev/mirror-scheduled-plan-20261125-tvJmBS/README.md).

- Measure the native mirror verifier on 997,122 synthetic paths. A 4 GiB test completes with
  zero memory limit events. A scheduled writer and five readers also pass the independent
  CephFS readback test. See the
  [scale and scheduling checks](tmp/tasks/dev/mirror-relay-native-scale-20261125-coRPr6/README.md).

- Recheck terminal Job alert delivery after two Jobs left the firing set. The live audit
  matched 108 firing UIDs and 161 saved acknowledgments to exactly one failure acceptance each.
  Both pending queues were empty. See the
  [alert recheck](tmp/tasks/dev/terminal-alert-recheck-20261125-A6NCKY/README.md).

- Suspend the launcher for the terminal September 25 combined approval. The four published Big
  orthomosaics cover all five source captures. See the
  [rollout](tmp/tasks/dev/sept25-combined-hold-20261125-Blv0Gg/README.md).

- Select the live survey journal independently from the East Dagster backup's one-hour bulk age
  filter. The native test verified the fresh journal, an older bulk file, and the previous East
  version. See the
  [journal selection repair](tmp/tasks/dev/east-survey-selection-20261125-C3Wj2h/README.md).

- Verify the eighth scheduled Central audit backup and independent readback. Both private
  object versions passed. The two Prometheus replicas recorded the same success time. See the
  [backup evidence](tmp/tasks/dev/central-audit-0421-20261125-JIATpT/README.md).

- Trace a CVAT autoscaler deadline failure after both images were cached. The next successful
  run cleared the project alert while it was pending. An observer now records slow Pods before
  their deadline. See the
  [deadline and alert audit](tmp/tasks/dev/wait-skip-live-20261125-5F6kQL/README.md).

- Integrate parallel checksum verification into the shared-media mirror worker. On disposable
  CephFS claims, read-only workers detected a same-size mismatch. The writer repaired it and
  retained the old data. An independent reader verified the receipt. See the
  [worker checks](tmp/tasks/dev/mirror-relay-integration-20261125-hKdHbU/README.md).

- Verify that both Pacific claims remain attached during two alert resets. Both resets follow
  failed kube-state-metrics scrapes. The pool still reports five incomplete placement groups.
  See the
  [alert reset check](tmp/tasks/dev/mirror-proof-merge-20261125-v6bRim/pacific-alert-reset.md).

- Verify mirror checksum receipt reconciliation on separate native CephFS claims. The prototype
  distinguishes repairs, source changes and removals. A Linux scale check covers 997,122 paths.
  See the [merge checks](tmp/tasks/dev/mirror-proof-merge-20261125-v6bRim/README.md).

- Verify the CephFS proof handoff for parallel mirror checks. Read-only data mounts, exclusive
  receipt publication and cross-node writer locks pass on a disposable claim. See the
  [handoff check](tmp/tasks/dev/mirror-proof-transport-20261125-dsvvL7/README.md).

- Verify simultaneous West and East checks of 396 files. Both read-only claims match every
  expected checksum. Their short sample rates exceed the one-pass floor. See the
  [paired claim check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md).

- Verify the seventh scheduled Central audit backup and independent exact-version readback.
  Both private objects match. Both Prometheus replicas still showed the prior hour after the
  writer completed. See the
  [backup and replica checks](tmp/tasks/dev/central-audit-0321-20261125-yK6Vbs/README.md).

- Verify parallel checksum reads on the existing East mirror. Three concurrent nodes matched
  192 files at a combined 141.5 MB/s. The daily limit still needs sustained West and East
  measurements. See the
  [parallel checks](tmp/tasks/dev/east-four-node-check-20261125-613dNz/README.md).

- Verify the deployed alert bridge read path on Cisco1. It reads both named Prometheus replicas
  and confirms 108 terminal Job UIDs. The placement review remains open. See the
  [native check](tmp/tasks/dev/cisco1-bridge-read-20261125-LHNtTT/README.md).

- Verify a natural CVAT autoscaler success on Haosu-07 after the earlier image pull deadline.
  Both replicas report the same owned Pod and completed Job. See the
  [same-node recovery](tmp/tasks/dev/east-checker-rate-20261125-fPlwAD/haosu-cvat.md).

- Measure East mirror checksum concurrency with two disjoint read-only samples. Both
  comparisons matched every expected hash. Thirty-two hash workers improved the sample rate by
  28% to 31%. The daily limit remains unqualified. See the
  [worker comparison](tmp/tasks/dev/east-checker-rate-20261125-fPlwAD/README.md).

- Measure East shared-media verification on the retained claims. The source read rate puts one
  pass at 21.8 hours. An East-node sample matched on both claims. The 20-hour daily limit
  remains unqualified. See the
  [throughput checks](tmp/tasks/dev/urgent-readiness-0239-20261125-d0d03Y/README.md).

- Reconcile source changes during regional shared-media verification. Keep valid proofs for
  unchanged files and recheck changed paths. Require fresh comparison reports and preserve
  retained destination versions. Verify the packaged worker on native CephFS. See the
  [source reconciliation checks](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md).

- Verify recovery of the 18:20 Pacific CVAT autoscaler Job. The first Pod exited 255. Its
  replacement completed on the same node. Preserve the observed startup and termination. See
  the [retry evidence](tmp/tasks/dev/cvat-autoscaler-recurrence-20261125-tGuIAn/README.md).

- Verify alert handling after the 18:20 Pacific CVAT autoscaler retry. Both replicas recorded
  completion without a failure alert. The delivery archive contains the terminal Splat control
  and no alert for the retried Job. See the
  [alert audit](tmp/tasks/dev/urgent-readiness-0239-20261125-d0d03Y/cvat-alert-audit.md).

- Verify the sixth consecutive scheduled Central audit backup. A separate node verified the
  owner-only archive and receipt by exact version. See the
  [backup readback](tmp/tasks/dev/central-audit-0221-20261125-weNYAk/README.md).

- Verify that the West nightly refresh changed files in the active East checksum selection.
  Four sampled files changed after inventory. A scratch snapshot returned permission denied.
  Keep the active seed under observation. See the
  [source change check](tmp/tasks/dev/east-source-cohort-20261125-24Rsfp/README.md).

- Verify the packaged COLMAP restore on both West CephFS compute paths. All four packaged
  source hashes matched. The native fixture reproduced all five archived model files and three
  receipts. It passed interrupted publication and staging-link removal checks. See the
  [image verification](tmp/tasks/dev/splat-ba-cephfs-20261125-kn36z9/image-verification.json).

- Publish COLMAP CPU restore outputs on CephFS with exclusive hard links. Preserve existing
  outputs and resume a matching partial model. Sync the model and receipts before publishing
  the result. Native checks reproduced the archived bytes on both compute paths. See the
  [CephFS restore verification](tmp/tasks/dev/splat-ba-cephfs-20261125-kn36z9/README.md).

- Verify the retained COLMAP input list against its original digest. Both ConfigMaps contain
  the same 1,366 images. The West CephFS control returned `EINVAL` on an exclusive directory
  rename. Keep the retained workers suspended while qualifying publication. See the
  [native filesystem check](tmp/tasks/dev/splat-ba-retained-20261125-65rsQY/README.md).

- Trace Central backup freshness to kube-state-metrics scrape timing. The six-hour sample
  includes 19 successful scrapes longer than 60 seconds and 22 failed scrapes. A successful
  scrape took 119.747 seconds and preceded a two-minute gap near the 17:21 backup. See the
  [scrape comparison](tmp/tasks/dev/central-scrape-0121-20261125-DLcHf8/README.md).

- Verify the fifth consecutive Central audit backup after the redirect failure. A separate
  reader verified the owner-only archive and receipt by exact version. Both named Prometheus
  replicas reported the Kubernetes success time. See the
  [scheduled backup check](tmp/tasks/dev/urgent-0108-20261125-fC5QOD/README.md#central-audit-backup).

- Verify the packaged COLMAP CPU restore worker in the native build. All four packaged source
  hashes match the commit. The native converter reproduces the archived output bytes, accepts a
  retry, and rejects changed calibration. See the
  [image verification](tmp/tasks/dev/splat-ba-restore-20261125-yxv9jh/image-verification.json).

- Package the fixed-calibration COLMAP CPU restore worker. Compare its output with the archived
  worker using native COLMAP. Screen camera registration and calibration before publication.
  Sync the output files before publishing the result marker. See the
  [CPU restore checks](tmp/tasks/dev/splat-ba-restore-20261125-yxv9jh/README.md).

- Package the approved COLMAP bundle adjustment inputs and solver summary handoff. Match all
  three archived staging receipts. Use the Linux kernel rename when libc lacks the wrapper. The
  native image passed staging, model restore, collision and invalid path checks. See the
  [input and Linux checks](tmp/tasks/dev/splat-ba-input-20261125-2LQuJ7/README.md).

- Package the native COLMAP model-delta writer and reader. Their patches and ready receipt
  match the archived format byte for byte. Publish the restored model only after every file
  passes verification. See the
  [model delta checks](tmp/tasks/dev/splat-model-delta-20261125-1mMAAM/README.md).

- Verify the checkpoint file command in a native COLMAP build. The packaged source hash matched
  the committed file. The Linux fixture passed its committed-WAL snapshot, exact copy and
  page-cache receipt checks. See the
  [native checkpoint verification](tmp/tasks/dev/splat-checkpoint-files-20261125-7Mq2i2/README.md).

- Package the COLMAP checkpoint file command. It snapshots committed SQLite rows and verifies
  each file before replacing the destination. The archived bundle adjustment fixture produced
  the same receipt with the maintained command. See the
  [checkpoint file checks](tmp/tasks/dev/splat-checkpoint-files-20261125-7Mq2i2/README.md).

- Verify the fourth consecutive Central audit backup after the redirect failure. The 16:21
  Pacific writer and an independent reader passed on separate nodes. The reader verified the
  private archive and receipt by exact version. See the
  [scheduled backup check](tmp/tasks/dev/central-audit-0021-20261125-QOBVzY/README.md).

- Require the native Dagster import check before CI records successful image reuse. The check
  uses the exact registry digest. A failure keeps the receipt pending. Verify the published
  digest from GitLab job 199093 with the existing 600-second deadline. See the
  [reuse verification](tmp/tasks/dev/dagster-ci-reuse-20261125-yzt1Gt/README.md).

- Verify the packaged Splat mapping database worker in a native COLMAP build. The source hash
  matches the committed file, and the packaged CLI passes the Linux SQLite fixture. This build
  had registry publication disabled. See the
  [native build check](tmp/tasks/dev/splat-mapping-worker-20261125-ohF5lJ/README.md#native-build).

- Reconcile the new Splat preflight alert by Job UID. Both Prometheus replicas match the native
  failure. The bridge saved one acknowledgment and one capture. SMTP accepted one notification.
  The corrected fixture passed on the same trainer image. See the
  [terminal Job check](tmp/tasks/dev/urgent-alert-drift-20261125-UW8qyb/README.md).

- Package the Splat mapping database worker in the COLMAP build context. It preserves mapping
  tables and checksums while leaving the full source intact. See the
  [archive compatibility check](tmp/tasks/dev/splat-mapping-worker-20261125-ohF5lJ/README.md).

- Add the COLMAP runner to GitLab image review. The existing builder accepts the planned
  archive and retains the native build identity. Verify the geometry file in a separate
  unpublished image build. See the
  [build and CI checks](tmp/tasks/dev/colmap-review-ci-20261125-z823go/README.md).

- Stage the maintained Splat geometry checker in the COLMAP image build context. Verify the CLI
  from the isolated archive. See the
  [packaging check](tmp/tasks/dev/splat-colmap-geometry-package-20261125-0LStB5/README.md).

- Verify that the public Prometheus endpoint returns samples from either named replica across
  requests. Match both runtime fingerprints and the Central backup's raw sample timestamps. See
  the [routing evidence](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).

- Verify the 15:21 Pacific Central alert-audit backup. An independent Job read the exact
  private archive and receipt versions. See the
  [scheduled writer and readback](tmp/tasks/dev/central-s3-transport-20261125-5bKfGT/README.md#scheduled-backup-and-readback).

- Identify the two CephFS CSI Pods on the nodes with retained Pacific attachments. Both Pods
  report Ready and the data pool still has five incomplete placement groups. See the
  [CSI and mount evidence](tmp/tasks/dev/pacific-csi-node-health-20261125-ZEA4ud/README.md).

- Trace the Splat bundle adjustment checkpoint files to four suspended Jobs. Check exact model
  restore, corruption rejection, and committed SQLite snapshots. See the
  [checkpoint format evidence](tmp/tasks/dev/splat-worker-source-ownership-20261125-tGQ8zx/README.md#bundle-adjustment-checkpoint-handoff).

- Export the standby InfluxDB storage-writer timeout counter. Verify one fresh series on both
  Prometheus replicas and the public endpoint. See the
  [counter verification](tmp/tasks/dev/influx-writer-stages-20261125-D9GxsN/README.md).

- Verify that the weekly node-review image reports 56 overdue node entries and three process
  entries. Reconcile the one terminal Job alert that stopped firing with its archived
  notification. See the
  [reviewer and alert audit](tmp/tasks/dev/urgent-alert-drift-20261125-ppYbD4/README.md).

- Reproduce the Central S3 same-URL redirect with unsigned HEAD requests. Matched West and East
  requests pass through the same TLS addresses. See the
  [Central transport comparison](tmp/tasks/dev/central-s3-transport-20261125-5bKfGT/README.md).

- Trace a 30-second CVAT alert recovery difference to kube-state-metrics scrape timing. Confirm
  one SMTP acceptance per alert transition. See the
  [replica and delivery checks](tmp/tasks/dev/cvat-replica-recovery-20261125-w9tmG4/README.md).

- Verify the first three scheduled CVAT autoscaler Jobs after the GP Argo placement change. All
  three completed in 19 to 28 seconds. Both autoscaler alerts cleared. See the
  [scheduled runs and alert checks](tmp/tasks/dev/cvat-gp-sandbox-20261125-LZtOG1/README.md#scheduled-recovery).

- Exclude GP Argo from future CVAT autoscaler Jobs after a sandbox deadline and delayed
  cleanup. Verify live placement and retain the Central backup hold. See the
  [placement evidence](tmp/tasks/dev/cvat-gp-sandbox-20261125-LZtOG1/README.md).

- Trace the 14:26 Pacific CVAT autoscaler deadline to an init image pull timeout. The IPv4
  address from the kubelet event also times out from a separate network. The current
  authoritative address responds. See the
  [registry address evidence](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/registry-address-followup.md).

- Match the archived Splat geometry audit to its maintained worker. Confirm the scalar metrics,
  CLI output, and input rejection on 13 controls. Preserve the retained ConfigMaps for their
  suspended Jobs. See the
  [geometry comparison](tmp/tasks/dev/splat-worker-source-ownership-20261125-tGQ8zx/README.md).

- Verify the 14:21 Pacific Central alert-audit backup on Sphinx. The writer completed after a
  115-second image pull. The independent reader verified the private archive and receipt by
  exact version. See the
  [scheduled run and readback](tmp/tasks/dev/central-audit-followup-20261125-a4hqOt/README.md).

- Check for a live Pacific CephFS mount control. All six project claims remain Bound without
  Pod consumers. No Pacific capacity sample appears in the six-hour check. Both known
  attachment alerts are firing. See the
  [mount control evidence](tmp/tasks/dev/pacific-mount-inventory-20261125-FKIes4/README.md).

- Verify all 20 sampled direct ODM Dagster runs succeeded. Read the separate September 25
  combined-mission approval in its terminal failed state. All four published area rasters
  return valid range responses and trace to the same five captures. See the
  [approval and catalog check](tmp/tasks/dev/gitlab-pipeline-recovery-20261125-sByL0Q/direct-odm-review.md).

- Pass the Dagster import check on Sphinx with the exact digest from GitLab job 199093. Its
  image pull waited 143 seconds and started as the CVAT image pull ended. The original CI
  receipt remains pending. See the
  [verification evidence](tmp/tasks/dev/gitlab-pipeline-recovery-20261125-sByL0Q/README.md).

- Verify the Dagster manifest from GitLab job 199093 by input tag and digest. The import
  verification reached its deadline on Oru. Start an isolated check on another node with the
  same digest and deadline. See the
  [Dagster publication evidence](tmp/tasks/dev/gitlab-pipeline-recovery-20261125-sByL0Q/README.md).

- Match the CVAT and PurpleAir event timings to Haosu-07 kubelet metrics. A separate 144-second
  runtime image pull overlapped the CVAT request. Keep diagnosis open for the node logs and
  configuration. See the
  [verified overlap](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/pull-overlap-verified.json).

- Trace the 13:28 Pacific CVAT autoscaler deadline to a delayed image pull on Haosu-07. The
  container started 12 seconds before the deadline. Kubelet recorded 44 image removals for
  space earlier on that node. Two later scheduled Jobs passed on another node. See the
  [image pull evidence](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/README.md).

- Match ten InfluxDB primary replication errors to standby write HTTP 500 responses. The
  responses averaged about 10 seconds in the first group and 20 in the second. The cause of the
  storage wait remains open. See the
  [standby response comparison](tmp/tasks/dev/influx-replication-target-metrics-20261125-lZvMJ9/README.md).

- Verify the pinned Dagster health workload on Cisco1 while a direct ODM launcher is active.
  Confirm that the launcher succeeds. Recheck the owner and live template for all three planned
  backup observers. See the
  [native check and observer pins](tmp/tasks/dev/cisco1-dagster-review-20261125-z6wQuq/README.md).

- Verify Cisco1 idle CVAT reads and live archive heartbeats on Cisco1 and CSU. Match five
  missing Central backup evaluations to failed kube-state-metrics scrapes on one Prometheus
  replica. See the [Cisco1 checks](tmp/tasks/dev/cisco1-cvat-review-20261125-fVkvVw/README.md)
  and the [scrape trace](tmp/tasks/dev/central-freshness-replicas-20261125-YEvtJ7/README.md).

- Review the West object versions for the 14 missing Pod streams. The ten matching log versions
  contain two runtime diagnostics. Recheck the live exclusion registry and record 56 due node
  reviews and three due process reviews. See the
  [log version check](tmp/tasks/dev/retained-log-version-audit-20261125-tiD8cZ/README.md) and
  the [node review](tmp/tasks/dev/node-review-live-20261125-gzJm3j/README.md).

- Verify the 13:21 Pacific Central alert-audit backup after the previous upload failure. The
  Job completed in 20 seconds on the same node. A separate reader verified both private
  versions. See the
  [scheduled recovery evidence](tmp/tasks/dev/central-audit-redirect-20261125-LBgaoN/README.md#scheduled-recovery).

- Reproduce Central S3 same-URL redirects from two nodes. Four HTTP 302 responses lacked S3
  request IDs. Both private synthetic uploads and all 24 exact-version checks passed. See the
  [Central redirect evidence](tmp/tasks/dev/central-audit-redirect-20261125-LBgaoN/README.md).

- Reuse diagnostic captures for the same confirmed Job UID across metric gaps and activation
  changes. Retire inactive receipts after Kubernetes confirms Job deletion or replacement. Keep
  saved receipts when a lookup fails. See the
  [capture evidence](tmp/tasks/dev/terminal-capture-identity-20261125-2L4wyk/README.md).

- Compare Pacific attachment and alert history. Both retained attachments stay attached in
  every returned sample. The Pacific data pool has five incomplete placement groups. Keep the
  original claims and mirror hold. See the
  [storage evidence](tmp/tasks/dev/pacific-csi-20261125-EJZJOO/README.md).

- Reconcile the 109 firing terminal Job alerts with native Job UIDs, saved acknowledgments,
  SMTP acceptances and capture receipts. All 160 saved UID acknowledgments match the audit
  archive. Both pending queues are empty. See the
  [delivery audit](tmp/tasks/dev/urgent-delivery-20261125-XQgHq7/README.md).

- Verify the exact Splat trainer image against its retained 4,000-step GPU run. The read-only
  check verifies the checkpoint, four evaluation renders and exported PLY hash. See the
  [native training readback](tmp/tasks/dev/splat-image-native-20261125-HxbTvd/README.md).

- Verify the July 3 B North source for both the published multispectral ortho and the held RGB
  trial. All 354 still exposures have nadir RGB and spectral headers. Terrain-based clearance
  estimates exceed 15 m. See the
  [source check](tmp/tasks/map/july3-bnorth-source-20261125-DkDe3m/README.md).

- Finish the read-only East Dagster artifact comparison. Of 134,538 paths in the failed
  receipt, only the survey journal has a different checksum. All paths are present. The
  scheduled backup and independent readback remain open. See the
  [comparison](tmp/tasks/dev/urgent-live-20261125-Q8yWGc/README.md#east-dagster-artifact-comparison).

- Verify that both InfluxDB metadata snapshot checks recovered after the morning schedule gap.
  Job API errors tracked a failing admission webhook. The replication write timeouts remain
  open. See the
  [schedule and replication evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#influx-replication-and-snapshot-timing).

- Publish the B North sky-opacity experiment for visual comparison. The held-out sky has more
  blue-tinted pixels, and foreground scores near the skyline fall.

- Publish a multi-view sky filter comparison for the B North compact i360 patch. Remove 1,826
  Gaussians with sky support from at least eight camera positions and no foreground mask
  conflict.

- Publish the B North compact sky-mask comparison. Verify the same camera transform and 19
  held-out views against the compact baseline.

- Verify the published Splat trainer runtime and trace 11 archived script versions to nine live
  ConfigMaps. Keep the maps for the 23 suspended Jobs. See the
  [worker provenance check](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-worker-provenance).

- Qualify the first scheduled Central alert-audit backup after its node exclusion. It completed
  in 28 seconds. A separate reader verified the private archive and receipt by exact version.
  See the
  [backup verification](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#central-audit-backup-placement).

- Pin the Central artifact copy to the fallback image from GitLab job 199050. The native smoke
  verified the packaged files and both exact canary versions. The scheduled copy and Central
  readback remain pending. See the
  [image evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#central-copy).

- Use one selected survey journal snapshot for both the East Dagster copy and its checksum.
  Keep full destination verification. The updated CronJob awaits its next scheduled copy and
  independent readback. See the
  [journal race evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#survey-journal-race).

- Recheck the CVAT import autoscaler after the node exclusion. Three more scheduled Jobs
  completed within 300 seconds. Keep the December 2 review date. See the
  [recovery check](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#cvat-autoscaler-recovery).

- Exclude `oru.gp-argo.greatplains.net` from Central alert-audit backups after a published
  backup hit its deadline during sandbox cleanup. Verify the exact private archive and receipt.
  See the
  [placement check](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#central-audit-backup-placement).

- Confirm that the Central audit backup still excludes `gp-argo.usd.edu`. Remove its node
  runtime qualification from the tenant queue under the
  [existing scope decision](k8s/monitoring/incidents/2026-11-11-alert-audit-central-recovery.md#tenant-scope-and-support-escalation).

- Verify a Splat trainer CUDA smoke after warming its pinned image. Keep the GPU exclusion
  after device metrics report Xid 79. See the
  [GPU smoke evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-gpu-smoke).

- Start read-only diagnosis of the East Dagster artifact backup. The failed catch-up matched
  134,537 files and found one difference. Compare the unpublished receipt with East bytes. See
  the
  [backup audit](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#east-dagster-artifact-backup).

- Find a cold image pull timeout in the Splat smoke check on the held GPU node. Prepare a
  CPU-only image warm-up and a repeat of the original CUDA check. See the
  [GPU smoke evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-gpu-smoke).

- Verify the Central fallback with an empty and a nonempty diagnostic object. A separate reader
  matched the bytes and checked private access for both exact versions. See the
  [native canary](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#central-copy).

- Add a guarded fallback for missing Central compute logs after a rejected PUT. Require exact
  version readback and the full scheduled comparison. The image still needs CI publication and
  qualification. See the
  [fallback verification](tmp/tasks/dev/urgent-central-copy-20261125-uvo9J2/README.md#central-copy).

- Verify the InfluxDB standby health probe, a public read and the latest replication status.
  Keep the original download stall open for recurrence evidence. See the
  [standby check](tmp/tasks/dev/urgent-standby-20261125-dQuCZQ/README.md#standby-health).

- Preserve each Pod attempt log for the next scheduled Central artifact copy. A replay matched
  all 152 keys from the last failed Job. See the
  [watcher verification](tmp/tasks/dev/urgent-nextcheck-20261125-3BCW6N/README.md#central-artifacts).

- Recover transient API reads in the East mirror handoff. Check for the named reader before
  retrying an uncertain create. Verify the destination-only Job in a server dry run. See the
  [handoff check](tmp/tasks/dev/urgent-checksum-20261125-KdqUKq/README.md#east-media).

- Verify the archived `pipeline_common.sh` bytes in two COLMAP runner image digests. The other
  archived worker sources remain open. See the
  [image evidence](tmp/tasks/dev/urgent-runtime-20261125-bVpHGD/README.md#archived-splat-workers).

- Exclude `oru.gp-argo.greatplains.net` from CVAT import autoscaler placement after three
  deadline failures. Three scheduled Jobs passed on other nodes under the same deadline. See
  the
  [placement check](tmp/tasks/dev/urgent-runtime-20261125-bVpHGD/README.md#cvat-autoscaler).

- Trace a Splat alert difference to the end of the Prometheus failure window. Record three more
  CVAT autoscaler timeouts and start a watcher for Pod events and logs. See the
  [timing evidence](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#prometheus-replicas).

- Verify the East CVAT catch-up after the scheduled startup timeout. A separate reader verified
  the receipt, encrypted bundle and all 337 private object versions. The next scheduled backup
  remains due. See the
  [catch-up readback](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#east-cvat).

- Publish the B North compact ground-lift comparison. Move 696 Gaussian centers to the fitted
  terrain. Keep their shapes, colors, opacities, and horizontal positions.

- Publish a depth-only comparison for the B North compact i360 patch. The export removes 696
  visible Gaussians that stay below the fitted terrain and keeps the same camera frame.

- Publish the B North compact i360 left-side control. Use the container CPU limit to set the
  standalone viewer's Nginx worker count. The viewer passes a startup check on the 256-core
  node that exhausted its memory before the change.

- Publish two B North i360 experiments in the standalone splat viewer. The compact preview
  covers 17.6 m with supported views on both sides. The extended row retry uses a shorter
  densification holdoff.

## 2026-11-24

- Restore five missing Central artifacts with conditional writes. Separate readers matched all
  152 affected objects to West and verified the five exact private versions. The scheduled copy
  still needs to pass. See the
  [repair evidence](tmp/tasks/dev/urgent-terminal-20261124-a6xTv7/README.md#central-artifacts).

- Find a 15-minute image pull delay in the failed East CVAT backup. Start a catch-up with the
  same image and deadline. Track the next scheduled backup and the catch-up for independent
  readback. See the
  [startup evidence](tmp/tasks/dev/urgent-terminal-20261124-a6xTv7/README.md#east-cvat).

- Reproduce the Central copy signature failures with synthetic objects. Exact-version readback
  confirmed all 14 rejected uploads left no object. Four failing PUT traces received HTTP 302.
  See the
  [Central diagnosis](tmp/tasks/dev/urgent-recheck-20261124-3MfBKr/README.md#central-artifacts).

- Deploy the published alert bridge runtime. A Kubernetes smoke test verified the packaged
  capture stage and the existing 45-second timeout. A scheduled Job reconciled 135 firing alert
  series on the new image. See the
  [rollout evidence](tmp/tasks/dev/urgent-rollout-20261124-mhQVHF/README.md#bridge-runtime).

- Prepare independent readers for the East media seed and the next scheduled East CVAT backup.
  Both readers passed server dry run. Each watcher waits for a successful producer and its
  receipt. See the
  [release and readback checks](tmp/tasks/dev/urgent-release-20261124-aYGkmH/README.md).

- Record the last known operation when a batch diagnostic capture times out. Preserve the
  45-second limit and save only the stage name in retry state. The new runtime still needs
  publication and deployment.

- Verify the retained Pacific media attachment across both Prometheus replicas. The original
  claim remains Bound, and no active Pod uses it. See the
  [attachment evidence](tmp/tasks/dev/urgent-diagnostics-20261124-rTNBNy/README.md#pacific-attachment).

- Audit 159 SMTP acceptances. Each of the 20 terminal Job UIDs received one alert. Link two
  retained bridge failures to diagnostic capture timeouts. See the
  [delivery audit](tmp/tasks/dev/urgent-followup-20261124-eptj7m/README.md#alert-delivery).

- Test a shorter B North i360 patch with saved four-direction matches. The 63-position solve
  reduces held-out GPS RMS from 4.19 to 0.29 m on the same interval. Seed validation keeps
  three held-out right views for the preview. See the
  [qualification](tmp/tasks/splat/ground-matching-20261120/half-width/v1/qualification-v2.json).

- Verify the first scheduled Central alert-audit backup on the replacement image. A separate
  reader checked both exact S3 versions, the encrypted archive hash and private access. See the
  [scheduled-run evidence](tmp/tasks/dev/urgent-followup-20261124-eptj7m/README.md#central-alert-audit).

- Verify four exact repaired Central artifact versions. Two are empty and two contain log data.
  Record the recurring CVAT autoscaler deadlines and the local Git history search for archived
  Splat workers.

- Retry the East media seed on a different node after the previous node became NotReady.
  Preserve the claims and transfer limits. Capture Pod status and keep both mirror schedules
  suspended pending checksum readback.

- Deploy the published image for the Central alert-audit and East coordinated CVAT CronJobs.
  Verify both image pins through Kubernetes readback. Scheduled-run verification remains open.

- Close the Timescale range recheck after the read returned 3,837 rows in 6.3 milliseconds.
  Record the failed East media seed retry and keep both regional mirrors suspended.

- Start the [public sensor export guide](sensors/sensor-exports/README.md) with an all-sensor
  CSV example. Document date, block, and measurement filters for the full public catalog.

- Remove private GIS matching hints from the published device map and its exports. Use the
  resolved DevEUI for device joins.

- Include surveyed quad-probe coordinates in CSV and JSON Lines readings exports and in the
  snapshot map. See the
  [probe location guide](sensors/sensor-exports/README.md#export-the-device-map-and-quad-probe-locations).

- Export the scoped field device map and surveyed quad-probe coordinates from the public GitLab
  API. See the
  [probe location commands](sensors/sensor-exports/README.md#export-the-device-map-and-quad-probe-locations).

- Generate a readings CSV and device map from the same public API query. See the
  [sensor snapshot command](sensors/sensor-exports/README.md#build-the-json-map-and-readings-csv).

- Keep development validation self-contained and retire an obsolete notebook diagnostic. Export
  the sensor report workbook with openpyxl from the reporting environment.

- Parallelize East CVAT source version checks within the existing transfer budget. A profiled
  backup finished in 560 seconds under the original deadline. An independent reader verified
  its bundle and all 337 object versions. See the
  [backup evidence](tmp/tasks/k8s/health-recovery-20261124-VuUXMx/README.md#backup-and-copy-recovery).

- Restore the Dagster direct ODM survey journal and six source reports. Verify all 55 product
  admissions and 210 source states. The first scheduled run passed at 11:03 Pacific. See the
  [recovery evidence](tmp/tasks/k8s/health-recovery-20261124-VuUXMx/README.md#dagster-direct-odm).

- Restore public CVAT access. Give the nginx application probes five seconds to answer. The
  backend Pod became ready and returned HTTP 200 on five consecutive public checks.

- Add the [public sensor exporter](sensors/sensor-exports/README.md). List measurements and
  columns, select a date range, block, or sensor type, and write CSV or JSON Lines.

- Document the public export keys by sensor and show which field devices fall outside the
  public catalog. See the
  [sensor selector table](sensors/sensor-exports/README.md#public-sensor-types-and-selectors).

## 2026-11-23

- Verify the Central artifact recovery with a Central-only reader. It read 79,597 compute logs
  and checked the hashes of eight approval archives. See the
  [Central readback](tmp/tasks/k8s/health-recovery-2026-11-18/resume-2345-20261123-dQQT0n/README.md).

- Restore the missing Central artifact with a conditional S3 PUT. Verify its private version
  and compare all 165 affected objects with West. The independent comparison passed. See the
  [Central recovery check](tmp/tasks/k8s/health-recovery-2026-11-18/followup-delivery-20261123-D3Z7vp/central-cases-1ijMoK/README.md).

- Verify the East coordinated CVAT backup retry. An independent reader checked the receipt,
  encrypted bundle and all 337 private object versions. The retry passed under the original
  deadline. See the
  [backup timing and readback](tmp/tasks/k8s/cvat-scheduled-backups-20261120/phase-result-20261123-62pWWn/README.md).

- Audit 24 hours of alert delivery. SMTP accepted 78 messages. Each of the two terminal Job
  identities received one message. Both Prometheus replicas show a newer successful InfluxDB
  watchdog run before each of its five recovery emails. See the
  [delivery audit](tmp/tasks/k8s/health-recovery-2026-11-18/followup-delivery-20261123-D3Z7vp/README.md).

- Verify the Studio timeout repair through live SMTP acceptance. Studio sent six failures and
  six recoveries under one timeout identity. Its separate bridge freshness alerts also passed.
  See the
  [delivery check](tmp/tasks/k8s/health-recovery-2026-11-18/followup-20261123-AvX7wB/README.md).

## 2026-11-22

- Include Studio's Python 3.9 socket timeout in the shared Prometheus alert. Verify direct and
  wrapped timeouts on Studio and keep unhealthy readings independent. See the
  [runtime check](tmp/tasks/k8s/health-recovery-2026-11-18/post-studio-20261122-jSJcyp/README.md).

- Group timeouts from the three shared Prometheus queries into one Studio alert. Keep usable
  unhealthy readings as separate alerts. Verify the new module in a Studio test and the next
  scheduled poll. See the
  [timeout repair](tmp/tasks/k8s/health-recovery-2026-11-18/resume-20261122-JpxQDw/README.md).

- Verify the scheduled Central CVAT backend backup and the first scheduled East coordinated
  backup on the new GitLab image. Separate readers checked the exact receipts, archives, and
  all 337 East cloud object versions. See the
  [scheduled receipts](tmp/tasks/k8s/cvat-scheduled-backups-20261120/scheduled-closeout-20261122-X3qhpj/README.md).

## 2026-11-21

- Deploy the GitLab image digest for the East coordinated CVAT backup. Verify the live command,
  schedule, deadlines, and patched module hash. See the
  [rollout checks](tmp/tasks/k8s/cvat-scheduled-backups-20261120/rollout-20261121-OIohwS/README.md).

- Retry temporary DNS failures during CVAT cloud backup privacy checks. Require HTTP 403 for
  both object URLs. A live test recovered from both injected failures. A separate reader
  verified the recovery bundle and all 337 exact object versions. See the
  [backup checks](tmp/tasks/k8s/cvat-scheduled-backups-20261120/resume-20261121-uDp5du/README.md).

- Match the failure logging test to the deployed CVAT TLS probe command. Keep the checks for
  log limits and notification ownership. The full quality gate passed.

- Verify the active ConfigMap migration and the approved archive retirements. The audit found
  zero active script mounts in readable workloads. Keep the retained rollback and handoff
  references. See the
  [migration checks](tmp/tasks/k8s/image-owned-remaining-20261119/active-closeout-dx3EQn/README.md).

- Align the CVAT source chart and TLS health schedule with their live image pins and commands.
  Verify both full specs with server dry runs. See the
  [source pin checks](tmp/tasks/k8s/image-owned-remaining-20261119/resume-20261120-1744/retained-check-I2bBbU/helm-reconcile-EZt7KG/source-pin-iAydlr/README.md).

- Reconcile the CVAT and JupyterHub Helm releases with their live image-backed workloads.
  Verify the same five Pods, four storage claims, and both HTTP endpoints after the upgrades.
  See the
  [reconciliation checks](tmp/tasks/k8s/image-owned-remaining-20261119/resume-20261120-1744/retained-check-I2bBbU/helm-reconcile-EZt7KG/README.md).

## 2026-11-20

- Deploy the GitLab runner with its chart scripts in the pinned image. Verify the live script
  hashes and the settings-only mounts. The new manager passed the filtered CI job. Keep the old
  ConfigMap for rollback. See the
  [runner rollout checks](tmp/tasks/git/runner-sync-VyW9N9/live-rollout/README.md).

- Deploy the GitLab-published TimescaleDB Spilo image to East and Pacific. Verify TLS peer
  identity, WAL replay, and a matching telemetry sample on each standby. Keep the startup
  ConfigMap for the held clusters and rollback revisions. See the
  [live checks](tmp/tasks/k8s/image-owned-remaining-20261119/resume-20261120-1744/rollout.md).

- Raise the Prometheus email bridge memory to 256 MiB after Kubernetes killed three Pods. The
  next three scheduled Jobs passed. See the
  [runtime checks](tmp/tasks/storage/ihv-data-mirror-resume-20261120/README.md).

- Recover the East coordinated CVAT backup within its original deadline. Verify the exact
  recovery bundle and all 337 private destination object versions through a separate reader.

- Verify the scheduled CVAT backend backups in West, Central, and East. Separate readers
  checked the exact receipts, ciphertext hashes, and private access in all three regions. See
  the [scheduled backup checks](tmp/tasks/k8s/cvat-scheduled-backups-20261120/README.md).

- Archive and retire 20 Hub and launcher ReplicaSets, seven StatefulSet revisions, and the last
  failed ODM Job that used a script ConfigMap. Restore the StatefulSet history limits and
  verify the same Ready Pods. See the
  [retirement record](tmp/tasks/k8s/image-owned-remaining-20261119/replace-retained-verified-20261120/README.md).

- Pin the semantic launcher after its readiness and A10 worker checks. New runs use the
  image-owned worker. Keep the legacy profile for retries and rollback.

- Deploy the pinned operations image for the CVAT Redis, ClickHouse, and JupyterHub chart
  scripts. Verify the new Pods and their existing storage. Keep the old ConfigMaps for
  rollback.

- Package CVAT Redis, ClickHouse, and JupyterHub chart scripts in the operations image. Add
  deploy options that check the pinned chart scripts and load them from that image.

- Close the COLMAP checkpoint test's SQLite connections after each read. The test suite treats
  warnings about unclosed connections as errors.

- Deploy the pinned operations image for node review, the PostGIS writer guard, the direct ODM
  controller, and ZooKeeper. Keep the registry and ZooKeeper settings in data-only ConfigMaps.
  Verify PostGIS on disposable storage, the next scheduled ODM Job, and ZooKeeper quorum after
  each replacement. See the
  [rollout evidence](tmp/tasks/k8s/image-owned-remaining-20261119/rollout-20261120/README.md).

## 2026-11-19

- Remove legacy ThingsBoard settings and retired CVAT and semantic trial ConfigMaps. Package
  the PgSTAC migration script in the operations image. See the
  [cleanup evidence](tmp/tasks/k8s/configmap-reduction-pass3-20261119/README.md).

- Deploy the TiTiler reader and the Dagster queue-count module from a pinned operations image.
  Move the operator-only database bootstrap code into the same image. See the
  [release evidence](tmp/tasks/map/image-owned-runtime-20261119/README.md).

- Move direct ODM backups, regional S3 artifact copy and readback, and the report reader into
  pinned images. The ChirpStack reader projects its JSON plan and checks the reader checksum.
  Remove the unused development failure-logging ConfigMap generator and manifest. See the
  [release evidence](tmp/tasks/storage/image-owned-recovery-20261119/README.md).

- Remove 138 ConfigMaps from retired workloads, including 87 from completed Splat Jobs. Save
  their payloads and Job manifests for replay. Package the failure-logging Python code in the
  shared runtime image and deploy it to six CronJobs. Failure artifacts still go to private S3.
  See the [cleanup evidence](tmp/tasks/k8s/configmap-reduction-pass2-20261119/README.md).

- Remove 135 obsolete and temporary Kubernetes ConfigMaps. Move CVAT backup code, shared-media
  workers, the West capacity wrapper, and public InfluxDB API source into pinned images. Remove
  temporary default build ConfigMaps after successful uploads. Preserve rollback references and
  keep the regional mirror schedules suspended. See the
  [cluster evidence](tmp/tasks/k8s/configmap-cleanup-20261119/README.md).

- Add an opt-in Dagster COLMAP run for prepared Splat captures. Keep failed phase receipts and
  durable checkpoints. Retry recognized worker interruptions without repeating accepted phases.

- Preserve each configured COLMAP feature database on durable storage before validation.
  Publish it for matching after SQLite integrity and feature records pass. Reject incomplete
  settings before extraction and keep failed checkpoints and their reported paths for recovery.

- Compare frozen YOLO and SAM3 boxes on 14 GPS test images with source-only labels. Record
  trunk and cluster precision, recall, and overlap sensitivity. See the
  [GPS box scorecard](yolo/TRIALS.md#gps-yolo-and-sam3-box-scorecard-november-19-2026).

- Finish 20 GPS test references and verify 106 masks in CVAT task 40. Score frozen SAM3 trunk,
  cluster, and hardware masks separately for the new and carried test frames. See the
  [test accuracy trial](yolo/TRIALS.md#gps-semantic-test-accuracy-november-19-2026).

- Assemble 120 GPS-linked fisheye frames from 22 field visits. Verify 438 SAM3 draft masks in
  the training and validation tasks and 113 carried masks across all splits. Reserve 14 new
  test images for independent labeling. See the
  [expanded GPS cohort](yolo/TRIALS.md#expanded-gps-semantic-cohort-november-19-2026).

- Review rig and hardware labels on all 22 GPS pilot frames. Add visible rig masks, correct
  sprinkler and PVC labels, and add large shadows in two frames. Verify the corrected maps and
  CVAT copies. Record five GPS-backed expansion sources. See the
  [reviewed hardware pilot](yolo/TRIALS.md#gps-hardware-and-shadow-review-november-19-2026).

- Remove the default Splat frame cap and keep the two fps target. Retain an explicit cap for
  comparisons and include it in the request identity. The P end-to-end rerun remains in
  progress.

- Add `camera_rig` masks to seven GPS semantic pilot frames. Verify 22 class maps and three new
  CVAT tasks. The other 15 frames need rig review. See the
  [camera rig trial](yolo/TRIALS.md#semantic-camera-rig-trial-november-19-2026).

- Test automatic label cleanup on the 22-frame semantic pilot. Verify four oversized sprinkler
  removals in draft class maps. Flag recurring camera-edge irrigation masks and discrepancies
  between full image and crop shadow passes. See the
  [cleanup audit](yolo/TRIALS.md#semantic-label-cleanup-audit-november-19-2026).

- Add a semantic shadow trial for the same 22 GPS-linked vineyard images. Save one class per
  pixel and verify all 106 CVAT masks. SAM3 proposes shadows in 15 images. Visual review finds
  missed shade and inherited object errors. See the
  [semantic shadow trial](yolo/TRIALS.md#gps-semantic-shadow-trial-november-19-2026).

- Prepare a 22-frame vineyard review pilot from seven GPS-verified videos. SAM3 generates 959
  instance proposals for trunks, grape clusters, trellis posts, irrigation lines, and sprinkler
  heads. Verify the stored masks and the three CVAT tasks. Plan a 120-image batch after pilot
  corrections. See the
  [GPS cohort trial](yolo/TRIALS.md#gps-linked-vineyard-review-cohort-november-19-2026).

- Publish the standalone Splat reviewer at `/splats`. Add a sortable table, model notes, and a
  resizable panel. Place the accepted P July 24 splat in sorted storage and list 31 experiments
  separately. All 32 exports pass public byte-range reads. See the
  [viewer guide](splat/review/README.md).

- Archive and remove 347 obsolete Splat ConfigMaps after fresh workload-reference checks. Keep
  nine maps used by nonterminal workloads. Namespace count drops from 478 to 131. Preserve
  Jobs, logs, checkpoints and outputs. The archive passes complete S3 readback. Worker
  migration into pinned images remains in progress. See the
  [migration record](tmp/tasks/splat/worker-images-20261119/).

- Trace the central Splat defect to training-view selection and missing seed support. Restore
  existing same-flight views and complete a local 4k repair with unchanged geometry gates.
  Update the existing planner to preserve spatial three-view support. Keep native admission
  mandatory and preserve the original full artifact. See the
  [qualification record](splat/BASELINE.md).

- Complete a six-frame YOLO/SAM3 comparison using an existing side-on July 24 block P video.
  Both frozen detectors rerun on the same new frames as SAM3. Artifact checks and qualitative
  review pass. YOLO misses visible trunks and predicts a person as a cluster. SAM3 finds some
  trunks but still has misses. No IHV accuracy is measured. Retain nine outputs from the
  evicted original CPU run and hold its unsubmitted resume. See
  [the side-on trial](yolo/TRIALS.md#side-on-video-comparison-november-19-2026).

- Recover the West and Central CVAT backend backups and the East coordinated backup.
  Independent readers verify both regional archive pairs and all 217 East cloud objects. Add
  placement holds for the shared node in the three failed runs. Reference ingestion verifies
  777 documents after a scoped GPU node hold. Require seven failed observations for the
  Prometheus-derived Studio Alertmanager check so brief interruptions can clear. The full suite
  passes 7,003 main tests and 171 Dagster tests, with nine skips. See the
  [recovery evidence](tmp/tasks/k8s/stack-recovery-20261119/README.md).

- Exclude haosu-21 from Splat GPU placement after a confirmed device failure. Node Problem
  Detector reports Xid 79 and a GPU fallen off the bus while the node remains Ready. Preserve
  separate CPU health rules and the interrupted training checkpoint. Recover the local visual
  repair trials through existing native owners. See the
  [device fault evidence](tmp/ihv-health-evidence/splat-gpu-20261119/haosu21.json).

- Complete all 100 trainable Splat patches at 4k and deliver both a contiguous 33-patch preview
  and the full 3,067,960-Gaussian composition. Preserve explicit coverage gaps, source exports
  and checkpoints. Recover evaluation and export after two device failures without retraining.
  Thirty focused controls, complete Mypy and both reviews pass. Full-set visual acceptance and
  automatic Dagster execution remain open. See
  [the full-capture qualification](splat/BASELINE.md#complete-capture-patch-qualification-november-19).

- Complete a two-frame CPU SAM3/YOLO comparison pilot and inspect an overlay. Start the full
  24-frame comparison on CPU with unchanged model inputs and matching rules, persistent logs,
  and a one-hour on-node cap. Retire the duplicate unscheduled GPU retry. The pilot reports
  disagreement rather than accuracy; full-batch results and review remain pending. Preserve the
  442 unscheduled observations from the expired GPU attempt. See
  [the comparison record](yolo/TRIALS.md#queue-timeout-and-separate-execution-budget-november-19-2026).

## 2026-11-18

- Complete the first accepted two-section Splat composition. Train a distinct neighboring
  section with 50% overlap, then compose both corrected 4k exports in their shared frame.
  Preserve Gaussian shape, SH3 color and both sources. The 75,390-Gaussian result loads in the
  existing viewer and the user accepts it. Twenty focused controls, complete Mypy and both
  reviews pass. Keep full-capture execution in progress. See
  [the adjacent-patch result](splat/BASELINE.md#first-adjacent-patch-composition-november-18).

- Add native Splat input admission with explicit XY context, independent training support,
  triangulation checks and aligned loss masks. Deliver corrected 0.80 at 4k and 8k; the user
  accepts both and keeps 4k as the efficient default. Deliver the corrected 0.75 comparison.
  Preserve checkpoints and source exports. Scope the lost-GPU node fault to Splat GPU work.
  Nine input-admission controls, both reviews and the full repository gate pass. Adjacent-patch
  stitching and complete-capture Dagster execution remain in progress. See
  [the corrected baseline](splat/BASELINE.md#corrected-local-geometry-november-18).

- Move reusable Splat training profiles into `splat/configs/training/`. Keep their flags
  unchanged and reserve `configs/scenes/` for complete production requests. The original
  scene-image contract, full checks and both review axes pass.

- Record the first SAM3/YOLO comparison failure with cause unknown and no comparison outputs.
  Verify imports in the pinned runtime on CPU, then submit a GPU retry with the existing
  redacted S3 failure-log wrapper and a bounded Pod-state observer. Preserve the frozen model
  inputs and prior attempt. Ten focused wrapper tests and configuration checks pass. GPU
  inference and comparison review remain pending. See
  [the diagnostic retry](yolo/TRIALS.md#failed-comparison-attempt-and-logged-retry-november-18-2026).

- Record visual acceptance of both full-resolution Splat quality outputs. Retain 4k for faster
  review and the continued 8k model as the accepted local quality reference. Preserve all
  controls, exports and checkpoints. Keep larger-capture and production adoption separate. See
  [the acceptance scope](splat/BASELINE.md#visual-acceptance-of-the-quality-trials-november-18).

- Keep the Splat reviewer camera when switching models or reloading. Add **reset pos.** and
  collapse the entire floater to a **>** button. Save camera and panel state in the current
  browser tab. Verify the changes in the existing tab and restore its original model and
  camera. See the [reviewer controls](splat/review/README.md#camera-and-panel-state).

- Add an experimental Splat quality profile at the accepted local extent. Complete native
  full-resolution training at 4k, then continue the same saved state to 8k total steps. Matched
  SSIM improves from 0.311 to 0.331 and LPIPS falls from 0.634 to 0.575. Preserve the control,
  both new exports and checkpoints. Record the staging repair, verified delivery and bounded
  GPU idle time in
  [the quality trials](splat/BASELINE.md#fixed-area-quality-trials-november-18). Keep area
  growth paused and visual adoption open.

- Prepare and queue a label-free YOLO/SAM3 comparison on the same 24 IHV images. Freeze two
  text prompts, source weights, image hashes, score cutoffs, and one-to-one box matching.
  Preserve masks and disagreement overlays as planned outputs. Seven matching-contract checks
  and both review axes pass. Treat agreement as comparison evidence, not accuracy or reference
  truth. Keep leaf outlines separate from disease-crop classification. GPU execution remains
  queued. See
  [the protocol](yolo/TRIALS.md#sam3-comparison-on-unlabeled-ihv-frames-november-18-2026).

- Complete a nested Splat scope-scaling trial using the existing native owners. Double area and
  training views, retain the same held-out pixels, and preserve training effort per image. The
  verified 4k output keeps central image scores close to the accepted local control, with a
  339-second worker and 1,076 MiB peak GPU memory. Record the conditional overlap and tiling
  plan in [the baseline](splat/BASELINE.md#controlled-scope-scaling-november-18).

- Finish the three public-only vision baselines and verify their selected checkpoint hashes.
  Cluster detection scores 91.98% precision and 97.46% recall on 115 public test images. Trunk
  detection scores 42.15% precision and 35.65% recall on 110 test images, well below its small
  validation group. Leaf classification scores 99.23% top-1 on 388 disease-class test crops,
  with no healthy test examples. Save detector previews on 24 IHV frames and inspect initial
  overlays. IHV accuracy and leaf transfer remain unmeasured; no CVAT model is activated. See
  [the results](yolo/TRIALS.md#completed-public-baselines-november-18-2026).

- Fix the local Splat reviewer so the camera path starts hidden and clears when selecting
  Trained splat. Maintain the existing overlay modules in `splat/review/` and verify the
  controls in the user's existing Chrome tab. Record the accepted fast-test appearance, the
  remaining central defects and the completed geometry audits in
  [the Splat baseline](splat/BASELINE.md#user-review-and-clean-overlay-controls-november-18).

- Recover a saved epoch-20 public trunk-training checkpoint and preserve failed-run evidence.
  Add dedicated shared memory after leaf/cluster data-loader allocation errors. Exclude the
  single node that rejected all three retries with a lost-GPU device-plugin error. Submit
  version-3 trials with unchanged datasets and budgets, separate outputs, pinned resume
  history, and explicit selection among recoverable checkpoints. Training and IHV evaluation
  remain in progress. See
  [the recovery record](yolo/TRIALS.md#recovery-status-check-november-18-2026).

- Complete four fast Splat patch comparisons using the existing native phase owners. Keep
  shared views and known suspect geometry, use half resolution and 2,000 steps, and verify all
  held-out renders plus viewer exports. GPU workers take 271 to 311 seconds and peak below 0.9
  GiB. Add a reusable experimental profile and record remaining visual acceptance in
  [the Splat baseline](splat/BASELINE.md#fast-patch-comparisons-november-18).

- Prepare public-only VineSet trunk, grape-cluster, and PlantVillage leaf datasets. Freeze
  grouped splits and archive hashes, preserve source attribution, and submit three bounded
  training Jobs. Keep IHV fine-tuning separate. Prepare a 24-frame image-only IHV transfer
  screen. Record absent healthy-leaf evaluation support and Pending GPU capacity in
  [the trial record](yolo/TRIALS.md#public-only-transfer-trials-november-18-2026). Training and
  prediction review remain in progress. No model accuracy or activation is claimed.

- Define
  [scout-aligned CVAT/YOLO trials](yolo/TRIALS.md#planned-scout-report-trials-november-18-2026)
  and their execution queue. Specify reviewed data, independent evaluation, SAM3 labeling
  comparisons, scene and object models, symptom and color-change pilots, and report acceptance.
  Set proposed accuracy and coverage targets. Preserve historical results. All trials remain
  planned; no training is submitted or checkpoint promoted.

- Restore 3,861 historical field records to Timescale across the two audited October hours.
  Verify all 7,782 frozen identities, mapped values and tags. Preserve the 3,921 existing rows,
  source data and live bridge configuration. Both watermarks advance, and repeated application
  inserts zero rows. Add a hash-bound historical repair tool with checked additive batches,
  conflict refusal and retry controls. Full lint, build, 6,861 main tests and 171 Dagster tests
  pass, with nine expected skips. Broader history remains outside this bounded proof. See the
  [repair evidence](tmp/tasks/sensors/timescale-history-repair-20261117/README.md).

- Deploy terminal Job notification identity by verified native Job UID. Replace the faulty
  offset-based new-failure rule. Retain failure acknowledgments across metric gaps and queue
  unaccepted events durably, including after Job deletion or replacement. Do not emit terminal
  recovery from missing metrics. Reject mismatched diagnostic snapshots. All 6,909 main tests
  and 171 Dagster tests pass, with nine skips. Both reviews and the 55-UID packaged control
  pass. Gmail daily quota still blocks positive production acceptance qualification. See the
  [repair evidence](tmp/tasks/k8s/terminal-job-alert-dedup-20261118/README.md).

- Read both named Prometheus replicas in the email bridge. Combine firing alerts by logical
  identity and require readable rule state from both replicas before recovery. Reject partial
  query responses. Preserve notification state and fail closed when a source is unavailable.
  Increase the capture worker CPU after native controls improve from 40.9 to 2.8 seconds. Hold
  email bridge placement on a node with a failed container runtime. Gmail quota and shared
  public monitoring consistency remain unresolved.

- Recover Central regional artifact copying and CVAT backend publication. Verify 73,492 copied
  objects. Bound exact Central read self-redirects and reconcile uncertain retention deletes
  through exact-version absence checks. A native backend producer and separate destination
  reader pass. Verify complete archive and receipt bytes, private ACLs and four anonymous
  denials. Application restore remains unqualified. Recover reference ingestion after excluding
  the node with GPU admission failures. Retry the East artifact copy after node eviction and
  resume the East media seed with guarded full readbacks pending. See the
  [recovery evidence](tmp/tasks/k8s/health-recovery-2026-11-18/README.md).

## 2026-11-17

- Recheck the unchanged COLMAP GPU-fallback rejection cases after an unrelated sensor-repair
  aggregate failure. All three pass. Close this occurrence as unreproduced with cause unknown.
  Preserve assertions and failed evidence. No COLMAP source or test changes. The sensor
  repair's full quality gate remains separate. See the
  [recheck](tmp/tasks/dev/colmap-fallback-check-20261117/README.md).

- Close CVAT East backend backup recovery after the normal November 18 run at 06:27 UTC. The
  unchanged producer completes in 33 seconds under its original 900-second limit. Independent
  complete reads verify the exact archive and receipt versions. Their checksums match,
  owner-only access holds, and all four anonymous reads are denied. Only two policy candidates
  are removed. All protected prior versions remain. Preserve the source claim, daily schedule,
  regional CronJobs and backup code. The earlier timeout and capture error remain unexplained.
  Application restore remains unqualified. See the
  [verification](tmp/tasks/k8s/failure-upload-resume-20261117/backup-qualified.json).

- Verify failure-log upload recovery after West S3 pool capacity improves. Current usage is
  97.01%, versus the earlier 100% peak. The existing packaged uploader writes all four
  artifacts through its original internal endpoint. Independent public-endpoint reads match
  each complete stored version and checksum. All eight anonymous reads are denied. Preserve the
  original failure logs, routes, credentials and notification policy. No project storage change
  explains the capacity recovery. The individual server-side cause remains unverified. Record
  the separate Central backup publication failure for diagnosis. See the
  [recovery evidence](tmp/tasks/k8s/failure-upload-resume-20261117/upload-qualified.json).

- Reuse hash-bound native validation receipts and accelerate projection arithmetic on CPU. A
  controlled fresh audit improves from 66.8 to 58.2 seconds. Final native input checks take
  9.11 seconds with receipts versus 76.57 seconds forced fresh, preserving every metric and
  proof hash. Changed outputs still force full checks. Verify the qualified binary digest
  before loading a private local copy, including cache-hit admission. Both reviews, 53 focused
  controls, 6,845 main tests and 171 Dagster tests pass, with nine skips. Preserve the
  concurrent owner-folder merge and adapt active experiment paths. See the
  [baseline](splat/BASELINE.md).

- Accelerate exact raw feature binding through a maintained ingestion helper and existing
  recovery packaging. The same single-core native benchmark checks 24.85 million rows in 3.1
  seconds versus 21.4 seconds, preserving complete proofs. No runtime dependency is added. Both
  reviews, 308 Splat tests and packaged-worker controls pass. Full geometry and trajectory
  gates remain required. See the [baseline](splat/BASELINE.md).

- Qualify a continuous GPU worker idle clock and separate productive solve limits. Preserve
  typed failure evidence and reap native children after monitoring faults. Correct fractional
  Kubernetes CPU quantities before setting native thread counts. Both reviews, five runner
  controls, 6,692 main tests and 157 Dagster tests pass, with nine skips. The corrected native
  worker completes in 225 seconds. Pre-start GPU allocation monitoring remains pending. See the
  [baseline](splat/BASELINE.md).

- Hold `suncave-12` for Splat GPU workers through the existing process-scoped registry. Current
  Node Problem Detector evidence reports a fatal hardware condition despite readiness. Preserve
  other workload policies and set a November 24 review. Registry validation, both reviews and
  15 placement checks pass.

- Add container CPU-budget detection and nested reconstruction time limits. The existing
  recovery launcher carries the shared helper into its native worker. Record phase/resource
  measurements and retain snapshots. Require build, command and scaling evidence for every
  actual phase in existing Splat request plans. This contract does not activate worker
  adapters. Retire the old whole-cohort CPU comparison submission paths. Reject faster
  candidates that fail unchanged GPS checks. See the [baseline](splat/BASELINE.md).

- Repair gateway MQTT session expiry and preserve per-address receipt order during queued
  uplink processing. Deploy the qualified ChirpStack image and fixed QoS-1 region subscribers.
  Enable CRC-invalid capture in both Kona forwarding filters while excluding those receptions
  from application measurements. Verify native backlog, duplicate, broker-restart and CRC
  controls, configuration readback and live traffic. Preserve the other nine services and all
  historical source data. The 706 unobserved historical counter positions retain an unresolved
  physical cause. See the [evidence](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md).

- Record the Adaptive checkpoint's measured camera-path shape disagreement despite low pixel
  error. Complete recovered ODM CPU registration, GPU adjustment and CPU restoration. All 1,270
  cameras pass the unchanged pixel and GPS checks. Full coverage and training remain pending.
  See the [baseline](splat/BASELINE.md).

- Add independent Splat batch failures, missing outcomes and deadline warnings to the standard
  monitoring bridge. Reuse the existing Kubernetes collector, S3 archive and delivery state.
  Persist pending captures before execution and retry them fairly after collector loss or alert
  expiry. Both reviews, native archive readback, lint, build, 6,662 main tests and 157 Dagster
  tests pass. Retain nine skipped cases and one inconclusive case. A real recovery failure
  verifies automatic delivery and durable archive after transient capture timeouts. Recover a
  qualified ODM checkpoint and add 13 cameras without repeating extraction or matching.
  Reconstruction and baseline quality remain open. See the [baseline](splat/BASELINE.md) and
  [monitoring contract](k8s/monitoring/README.md#independent-batch-jobs).

- Diagnose the retained haosu uploader startup timeout. Image pull and waiting took 413
  seconds, beyond the original 300-second wait. A same-node control with the cached image
  passes in 24 seconds. Exact-version S3 readback matches the frozen archive. Preserve 1,030
  protected Jobs, 80 claims, node exclusions and deadlines. Cold-cache startup and the later
  runtime termination error remain unqualified. See the
  [diagnosis](tmp/tasks/k8s/haosu-uploader-startup-2026-11-17/qualified.json).

- Isolate concurrent Kubernetes build-context uploads with unique default Job and ConfigMap
  names. Create immutable archive ConfigMaps and reject existing custom resource names.
  Preserve local uploads, S3 destinations, credentials and workload settings. Two concurrent
  native uploads pass with exact-version S3 readback. All 26 focused tests and 6,890 Python
  tests pass, with nine skips in the full repository gate. Both independent reviews pass. See
  the [verification](tmp/tasks/build-context-isolation-2026-11-17/verification.json).

- Organize code, configuration, data and tests under named owner folders. Move 1,329 files and
  update their callers, package inputs and links. Keep documents at the requested project
  roots. Preserve existing test definitions and stored data. Keep Coder and MCP in their
  separate repositories. Their local remnants contain only Finder metadata and bytecode caches.

  Rebuild and qualify the failure-logging and PostgreSQL TLS images. Update source references
  without a production rollout. Preserve application audit queries across both module layouts.
  The moved Compose file resolves to its original settings, including the data path. Both
  reviews pass. All 6,885 Python tests pass with nine skips in the full repository gate.

- Add bounded HTTP status and S3 request IDs to rejected Python failure-log uploads. Exclude
  credentials, URLs and response bodies. Preserve the original HTTP error and upload behavior.
  All 56 focused tests and 6,874 Python tests pass, with nine skips in the full gate. Both
  reviews pass. The packaged native HTTP 507 check and two natural autoscaler runs pass. Update
  only the autoscaler failure-code reference. Keep the intermittent S3 fault open.

- Restore Central alert-audit backup reads and retention after HTTP 302 self-redirects. Bound
  read retries and verify the exact stored version after an uncertain delete. Repeat a delete
  only after the same version remains present. Reject foreign redirects and unknown readback
  results. Preserve the 720-pair policy, other regions and all other CronJob settings.

  The rebuilt immutable image passes seven native SDK fault checks. The normal 23:21 UTC run
  completes in 30 seconds under its original 900-second limit. Independent exact-version reads
  verify the private archive and receipt. All protected prior versions remain, and only four
  policy candidates are removed. All 720 complete pairs remain. All 105 focused tests and 6,867
  Python tests pass, with nine skips in the full gate. Both reviews pass. Restore and
  decryption remain unqualified. See the
  [readback](tmp/tasks/storage/alert-audit-retention-redirect-2026-11-17/independent-qualified.json).

- Reconcile the weekly node-review ConfigMap with the maintained registry. Update 46 evidence
  lists, add the two maintained profiles and reconcile render targets. Preserve all 54 node
  records, review dates, process policies and script bytes. Preserve the CronJob identity, full
  specification and original 120-second limit.

  The read-only native review verifies the mounted registry and script hashes. Its original
  command passes in 11 seconds. No reviews are due at the check time. Existing holds remain
  active. Keep the November 18 Central deadline and the November 22 GPU deadline. Both reviews
  pass. Reuse the current passing repository gate because product source is unchanged. See the
  [verification](tmp/tasks/k8s/node-review-registry-sync-2026-11-17/qualified.json).

- Reproduce the direct-ODM Python loader failure on its original node with the same immutable
  image and no data mounts or credentials. The same startup check passes in West. Add a node
  exclusion only for this resubmitter and a maintained CronJob manifest. Preserve its image,
  command, mounts, resources, selectors, ten-minute schedule and 120-second deadline.

  Guard the live CronJob and weekly-review registry updates with their identities, resource
  versions and current contents. Preserve all prior source and live registry entries. The
  normal 19:32 UTC run passes in 17 seconds. All 40 focused tests and 6,844 Python tests pass,
  with nine skips in the full gate. Both final reviews have no findings. Review the scoped
  exclusion by November 24. The underlying node fault and scientific outputs remain
  unqualified. See the [incident](k8s/monitoring/incidents/2026-11-17-odm-python-startup.md).

- Preserve all 120 persisted log candidates, totaling 223,250,625 bytes, from the retained run
  roots. Use a read-only source mount. Restore every file and compare its checksum against the
  embedded manifest. Verify the complete stored archive at its exact version in the private
  recovery bucket. Anonymous current and version access is denied.

  Original files, Jobs, Pods and the claim remain unchanged. Both reviews have no findings.
  Reuse the current passing repository gate because product source is unchanged. The execution
  log audit still has ten missing current streams and four Pods absent before export. All 33
  absent previous streams have zero recorded restarts. The persisted files do not yet prove
  execution identity. See the
  [archive verification](tmp/tasks/k8s/retained-log-checkpoint-qualification-2026-11-17/persisted-log-archive-qualified.json).

- Archive and remove nine temporary audit Job records and four remaining Pods. The encrypted
  archive preserves full metadata and all available current, previous, init and regular log
  responses. Exact UID, resource version, specification and owner-reference checks guard each
  foreground deletion. Disable transport retries and preserve normal deletion bounds.

  All prior claim UIDs and specifications match after cleanup. Protected original workloads,
  source data and stored objects remain unchanged. Both reviews pass. Reuse the current passing
  repository gate because no product source changes. See the
  [readback](tmp/tasks/k8s/owned-audit-diagnostic-cleanup-2026-11-17/cleanup-qualified.json).

- Define the checkpoint publication contract and document it from the Splat guide. Create a
  dedicated private West recovery bucket with versioning. A disposable control at the proposed
  shared prefix allows anonymous access, so no scientific files are uploaded there. Existing
  bucket settings remain unchanged.

  Publish all nine selected files, totaling 5,332,857,771 bytes, and the final manifest. Verify
  every complete stored object at its exact version against the source byte count and SHA-256.
  Verify anonymous current and version access is denied. Preserve the source claim and original
  files. Model resume, complete training output and scientific validity remain unqualified.

  Native controls also reject a wrong source checksum before writing and preserve a conflicting
  stored object. All 6,844 Python tests pass with nine skips. Both final reviews have no
  findings. See the [contract](splat/CHECKPOINT_PUBLICATION.md) and
  [verification](tmp/tasks/k8s/checkpoint-publication-manifest-2026-11-17/final-native-verification.json).

  The verified manifest locator is:

  ```text
  endpoint: https://s3-west.nrp-nautilus.io
  bucket: ihv-splat-recovery-d4e2d14f5dbf
  prefix: IHV/RECOVERY/SPLAT/video-e2e-20261113/20261117T165822Z-d4e2d14f5dbf/manifests/
  manifest: 827b3fbc18716f5501531bd165476079beacbc95a464548e797c4db2c6a7c09e.json
  version: itSh7rkBCoL5jPxOOrZqvm81DBjarUL
  ```

- Correct the Central node-review deadline in TODO and the November 17 incident note. The
  registry requires November 18. The Splat GPU date remains November 22. No registry,
  exclusion, resource or release-gate change.

- Capture current and previous init-container logs in native failure bundles. Keep regular logs
  first so an init-log transport error preserves their artifacts. Keep request timeouts, tail
  limits and HTTP error files.

  Publish the qualified runtime image and update all 21 references in 17 files. Guard the image
  updates in 13 live CronJobs with their identities and full specifications. Preserve commands,
  schedules, credentials, retention and normal notifications. Normal scheduled bridge and
  archive deadman runs pass. Archive and remove only the two synthetic fixtures.

  All 24 focused tests and 6,844 Python tests pass, with nine skips in the full gate. Native
  checks prove failed-init capture, regular log capture and regular log retention after an init
  transport error. Both reviews have no findings. See the
  [native qualification](tmp/tasks/k8s/init-container-log-capture-2026-11-17/native-qualified-v2.json)
  and
  [release readback](tmp/tasks/k8s/init-container-log-capture-2026-11-17/release-qualified.json).

## 2026-11-16

- Review the Kafka CPU advisory and retain the qualified two-CPU allocation. Broker 0 uses less
  CPU on average than its peers. That observation does not qualify a smaller reservation. Keep
  the existing advisory rule and its threshold.

  All three brokers pass the original 10-second API command. All 435 topics have three replicas
  in sync. The metadata quorum has three voters and zero lag. All Pod UIDs, resource settings
  and probes match before and after the read-only review. No resource, message or alert-rule
  change. See the
  [qualification](tmp/tasks/k8s/kafka-cpu-sizing-review-2026-11-17/native-qualified.json).

- Reconcile the old bridge Pod's waiting warning without mutation. The first fresh cleanup read
  returns `NotFound`. Native reads confirm that the original Pod and failed Job are absent.
  Both replicas show no matching Pod or waiting-alert series, with fresh successful scrapes and
  coverage of more than 900 Pods.

  The original live CronJob has a new scheduled success. No archive or deletion occurs in this
  task. Keep the historical init failure cause and removal actor unknown. See the
  [native readback](tmp/tasks/k8s/terminal-bridge-pod-2026-11-17/native-absence.json) and
  [paired metrics](tmp/tasks/k8s/terminal-bridge-pod-2026-11-17/paired-metrics.json).

- Restore Python 3.14's missing default CA file through its bundled certificate installer.
  Install the base certifi bundle and its standard relative link. Preserve verification flags,
  hostname checks and user environment settings. No project dependency changes.

  The default registry probe verifies the original runtime digest without a CA override. A
  wrong hostname is rejected, and the existing Kubernetes identity still works. The new full
  gate passes 6,842 Python tests with nine skips. Both reviews have no findings. See the
  [qualification](tmp/tasks/k8s/local-python-trust-2026-11-17/tls-qualified.json).

- Review all 60 retained Job UIDs and the separate failed Splat reader. Eleven prior CronJob
  UIDs are absent before this cleanup. Preserve full encrypted metadata for six terminal
  CronJob records with no Pods and newer successful runs. Remove only those records through
  guarded orphan propagation. All 19 unsafe guard cases are rejected. Both reviews have no
  findings.

  Both direct replicas show the selected Job and firing-alert series absent. Each has fresh
  successful exporter data and coverage of 1,079 Jobs. The three referenced claims and failed
  reader retain their UIDs and full specifications. No Pod or data deletion. Keep 43 other
  original records and the reader. Its original Pod is already absent. Logs and checkpoint
  contents remain unqualified. See the
  [accounting](tmp/tasks/k8s/retained-job-owner-review-2026-11-17/final-accounting.json).

- Close the direct-ODM resubmitter timeout diagnosis as unreproduced. The original 06:22 UTC
  scheduled Job completes in nine seconds under its unchanged 120-second deadline. Its full Pod
  template and retry limit match the failed Job and current CronJob. Server-side dry run
  confirms the unchanged retention default on both Jobs.

  Keep the historical cause unknown. This read-only check does not qualify the scientific work
  or reproduce the historical set of live Jobs. No production mutation. See the
  [readback](tmp/tasks/k8s/odm-resubmitter-timeout-2026-11-17/native-qualified.json).

- Recover throttled annotation-state reads with at most three GET attempts and waits of one and
  two seconds. Keep the 20-second request timeout and single-attempt state writes. Preserve
  transition data, authorization and the bridge's 360-second Job deadline.

  Publish and qualify the runtime through the bridge's original copy step. The native HTTP
  fault check passes in 144 seconds without notifications or production writes. It verifies
  transient recovery, exhausted retries, forbidden reads and one-attempt PATCH rejection. The
  normal scheduled bridge then passes in 80 seconds. All 6,842 Python tests pass with nine
  skips. Both reviews have no findings. The API throttling cause and shared scrape failures
  remain separate work. See the
  [qualification](tmp/tasks/k8s/alert-state-read-retry-2026-11-17/natural-schedule-qualified.json).

- Correct eight existing Mypy errors in the annotation-state test fixture. Change only request
  typing and the deliberate budget-client type exception. All helper bodies and assertions
  remain unchanged. All 12 original tests, 18 current tests, direct Mypy and Ruff pass. Keep
  the retry repair separate. See the
  [evidence](tmp/tasks/k8s/annotation-fixture-types-2026-11-17/).

- Audit changing public alert counts. Eight identical fixed-time queries return either 50
  pending series or none. Both Prometheus replicas serve the public endpoint. A brief main
  scrape gap also resets rule timers. Keep the scratch recovery hold. No runtime changes.

  Record the Splat reader's new native deadline failure and a bridge GET rejected with
  HTTP 429. Two later scheduled bridge runs succeed. Queue replica qualification and bounded
  read retries. Keep remaining Pods, claims, checkpoints and notification state. See the
  [audit](k8s/monitoring/incidents/2026-11-17-alert-state-audit.md).

- Restore the Map Dagster maintenance schedule. Pin its live image to the maintained digest
  already observed in the preflight. The 54-second manual check disables notifications. The
  original 05:00 UTC Job then succeeds in 82 seconds under the unchanged 2,400-second deadline
  and 900-second per-service timeout.

  Both services retain their UIDs, images, mounts, replica counts and all 86 runtime files.
  Only their restart annotations change. No runs are active at the natural run's start. Normal
  notification settings remain intact. The fresh success metric includes the original scheduled
  run, and its stale alert is clear. The historical failure cause remains unknown. See the
  [qualification](tmp/tasks/k8s/dagster-restart-recovery-2026-11-16/normal-schedule-qualified.json).

- Review the Map address bridges and keep all six original ClusterIPs. Eight native TLS paths
  pass from the application Pod. The source scan finds no address use outside the bridge
  definition. External clients and cached addresses remain unknown. Keep the bridges until
  client migration passes its own checks. The original Service UID check still fails.

  Update the paused October manifest's historical comment. Its decoded resources match the
  baseline. Both focused tests and the generated-output check pass. No Service or database
  changes. See the
  [review](tmp/tasks/k8s/map-address-bridge-review-2026-11-16/retention-decision.json).

- Restore three ready Kafka members through guarded, one-member replacement. Keep the original
  claims, cluster identity, image, memory, heap, probe deadlines and durability settings.
  Reserve two CPUs for broker work and readiness client startup. Use `exec` so the probe owns
  its client process. Keep full replication between replacements and resume observations from
  checkpoints without another eviction.

  All three members pass the original 10-second API probe and two minutes of natural readiness.
  No new defunct probe clients remain. All 435 original topics and 610 partitions have three
  in-sync replicas. Fresh Kafka alerts are clear. The full gate passes 6,836 Python tests with
  nine skips. Nodes changed during replacement, so CPU-only causation is unproved. The
  historical heartbeat cause remains unknown. See the
  [qualification](tmp/tasks/k8s/thingsboard-kafka-readiness-2026-11-16/final-native-qualified.json).

- Reduce stale experiment alerts through guarded metadata cleanup. Audit 107 failed or retried
  Jobs and the separate active workspace reader. Preserve complete encrypted Job and Pod
  snapshots with verified decryption hashes. Remove 46 terminal Job records with no Pods.
  Confirm one earlier target is absent after a version conflict, without retrying that
  mutation. All 47 selected names have no firing alerts, with fresh metrics and a healthy
  exporter.

  Preserve every dependent resource through orphan propagation. All six data claim UIDs and
  specifications remain unchanged. The active v2 reader and its Pod keep their UIDs. Retain 60
  other histories and record the active reader's completion warning for owner review.
  Checkpoint contents remain unqualified. See the
  [accounting](tmp/tasks/k8s/retained-failed-jobs-2026-11-16/cleanup-results.json).

- Bound full East archive readback with one fixed inventory, byte-limited batches and complete
  receipt checks. Read every ciphertext once. Preserve the 900-second Job deadline, original
  claim and destination-only read access. Require every database group and stop submissions
  after a failed batch.

  All 150 ciphertexts, totaling 45,154,656,074 bytes, pass 25 native batches. Both inventories
  match all 300 file entries. All 27 native Jobs finish within the original deadline. The full
  gate passes 6,836 Python tests with nine skips. Both review fixes pass regression checks. The
  earlier broad and first batched attempts remain unqualified. See the
  [qualification](tmp/tasks/k8s/archive-batched-readback-2026-11-16/native-run-2/qualified.json).

- Review all 52 overdue node exclusions and retain each hold. Use current node reads, 32
  passing startup probes, four deadline results and two passing controls. Preserve each
  original qualification gap, all placement memberships and unrelated live registry fields. The
  fresh original-template review succeeds in 20 seconds under its 120-second deadline. Its
  stale alert clears. Keep the November 20 and November 22 deadlines as separate work. See the
  [review](k8s/monitoring/incidents/2026-11-17-node-review.md).

- Correct the alert bridge test helper's YAML return type. Preserve the helper body and every
  assertion. Direct Mypy, Ruff and all seven fixture tests pass. An AST comparison confirms
  that only the type annotation and its import change. See the
  [proof](tmp/tasks/k8s/bridge-fixture-types-2026-11-16/ast-preservation.json).

- Recover East ChirpStack archive copying with 100 GiB on the original claim. Keep its UID,
  bound volume, safety floor, copy code, schedule and deadlines. Verify all 15 expired copies
  before unchanged retention removes files.

  Independently check all 15 new ciphertexts and account for every original entry. The original
  scheduled copy succeeds and its stale alert clears. The initial manual catch-up remains
  unqualified after its original deadline. The broad full-archive diagnostic remains
  unqualified, with bounded readback work queued separately. See the
  [qualification](tmp/tasks/k8s/chirpstack-east-archive-capacity-2026-11-16/README.md).

- Restore the Dagster upload watcher's private queue counts through a restricted database
  function. Its dedicated owner has no login and can read only four queue columns. Keep raw
  records denied to the runtime role. Preserve credentials, scaling rules, image pins and other
  deployed modules.

  Native privacy tests and 6,809 full-gate Python tests pass, with nine skips. Both services
  are ready, and two natural watcher ticks complete. Both source reviews have no remaining
  findings. See the
  [qualification](tmp/tasks/k8s/dagster-queue-count-privacy-2026-11-16/README.md).

- Reconcile Map's divergent database histories and recover all three replicas on timeline 10.
  Restore 614 terminal Dagster runs, 37,544 event rows, 44,483 raw sensor events and 32,897
  uplinks. Preserve newer writer records, scientific values, quality metadata and all 15
  original claims. Keep the existing tick-retention policy and protected full history. Verify
  native replay, exact batch readback, TLS, healthy metrics and STAC's seven collections.
  Record the failed alias UID-retention check and restore all six original addresses through
  standalone bridges. The frozen full gate passes 6,802 Python tests with nine skips. Queue the
  separate private queue-count repair without broadening field-capture grants. See the
  [qualification](tmp/tasks/k8s/map-replication-recovery-2026-11-16/README.md).

- Reproduce the goals-stream cutoff with independent clients on H02A and the workstation.
  HTTP/1.1 and HTTP/2 both receive 882 bytes and fail about 60 seconds after headers from the
  same peer. Capture HTTP/2 INTERNAL_ERROR and an incomplete HTTP/1.1 response. Protocol and
  user-agent controls reject those local workarounds. Preserve the earlier unexplained
  75-second counterexample. Keep the Deployment, runtime, deadlines, retry behavior and rules
  unchanged. Service-side route and backend evidence remain required for a repair. See the
  [diagnosis](tmp/tasks/dev/scheduler-http2-2026-11-16/README.md).

- Restore email routing for all 25 Map, regional PostgreSQL and TimescaleDB alerts. Add the
  required team and central discovery labels. All 131 focused tests and both review axes pass.
  Prometheus loads every rule with healthy evaluations. A normal bridge run records SMTP
  acceptance for the Pacific WAL-receiver alert at 18:34:43 UTC. Preserve detection thresholds,
  transition state and notification ownership. Record eight audit tasks, update the existing
  scratch task, and retain a separate baseline fixture-typing follow-up. See the
  [qualification](tmp/tasks/k8s/database-alert-routing-2026-11-16/README.md).

## 2026-11-15

- Attempt a bounded read-only inspection of the retained Pacific ODM scratch claim. Native
  attachment succeeds, but CSI filesystem mounting fails with DeadlineExceeded and an
  existing-operation error. The non-root inspection code never starts. Preserve failure events,
  remove the owned Pod, and verify the claim UID, spec and Bound state. File contents and
  complete backup coverage remain unqualified. See the
  [inspection result](tmp/tasks/storage/scratch-inspection-2026-11-15/README.md).

- Record the video 3DGS baseline candidate and experiment matrix in [Splat](splat/BASELINE.md).
  Identify existing ingestion and worker owners, separate the four comparisons from diagnostic
  matching batches, and audit retained recovery artifacts. Record GPU solver adoption and
  overlap-policy integration as incomplete. Preserve all running workers and checkpoints. This
  record does not qualify automatic video execution.

- Recheck all eleven SKIP and WAIT entries. Deploy the qualified scheduler diagnostic image
  after exact base-layer, binary, native startup and server checks. Verify one native runtime
  and restore the original rollout strategy with settings preserved. Twenty-two transaction and
  archive controls and both review axes pass. Capture eleven recurring HTTP/2 stream errors
  near 60 seconds. Goal delivery remains unqualified. Correct stale historical-source wording
  and clarify direct-ODM qualification. The ten other entries retain evidence-based blockers or
  monitoring holds. See the
  [fresh audit](tmp/tasks/dev/skip-wait-audit-2026-11-15-r2/README.md).

- Qualify a diagnostic-only scheduler patch from the exact running source and ARM64 base. Both
  full host and native suites pass 49 test actions. Native reader race checks, startup help,
  binary metadata and terminal Job success pass. Dependency versions and build settings match
  production. Source preparation pins inputs and preserves module files. Keep image
  publication, guarded activation and actual goals-stream recovery pending. See the
  [qualification](tmp/tasks/dev/scheduler-reader-diagnostics-2026-11-15/README.md).

- Extend the bounded scheduler collector for fixed reader diagnostic fields. Retain error class
  and type, timings, event counts and byte counts without source text. Reject embedded
  diagnostic-shaped payloads and alternate line separators. All 33 warning-strict tests, Ruff,
  Mypy and both reviews pass. Keep native binary qualification and activation pending. See the
  [qualification](tmp/tasks/dev/scheduler-reader-diagnostics-2026-11-15/README.md).

- Prepare a source-pinned CSV adapter for the Sage central backend. Restore escaped strings
  while preserving numeric types, nulls, timestamps and metadata. All 54 upstream and
  regression checks and the full race run pass. A native synthetic Flux fixture verifies
  producer and Go client conversion. Keep central deployment identity, stored-value access and
  production activation unqualified. See the
  [candidate qualification](tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md).

- Recover complete historical matric source fields across 125 windows. Preserve 757,142 raw
  source rows, full tags and all four projected identity collisions. Both decoded fields have
  750,761 readings. All 250 artifact hashes and 92 existing decoder and quality tests pass.
  Retained public counts match on all 122 populated days after the CSV transport control. Keep
  the 6,371-row framing cohort with the existing TEROS22 qualification work. Preserve original
  values, parser rules, quality exclusions and Google reports. See the
  [source export](tmp/tasks/dev/four-blockers-2026-11-15/matric-report.md).

- Capture the recurrent scheduler goals-stream failures and improve bounded diagnostics. Add a
  one-minute to 24-hour retrospective option, fixed private error classes and retry-notice
  counts. Keep existing deadlines and log limits. All 24 collector tests and native capture
  pass. The sample has 84 masked reader errors and seven connection errors. Underlying cause
  and goals-stream recovery remain unqualified. See the
  [recurrence](tmp/tasks/dev/four-blockers-2026-11-15/scheduler-report.md).

- Qualify the missing writer stage in the Sage cloud-text diagnosis. Flux's CSV writer drops
  bare CR with `UseCRLF` enabled; Go CSV reading also normalizes CRLF. Nine synthetic controls
  and a write-free native control pass. Escaping before CSV preserves both forms. Central image
  identity, stored-value readback and production repair remain unqualified. See the
  [transport evidence](tmp/tasks/dev/four-blockers-2026-11-15/central-report.md).

- Recheck the fourteen retained scratch attachment warnings. Two fresh samples retain three
  warnings and show eleven absent from both alerts and source metrics. Complete native Pod
  lists close the old consumer-read access gap. Preserve the unchanged claim and recovery hold.
  Direct CSI state and recovery activation remain unqualified. See the
  [recheck](tmp/tasks/dev/four-blockers-2026-11-15/scratch-report.md).

- Record a lost-GPU allocation failure in the shared process policy. Exclude the affected host
  from Splat GPU stages, retain CPU and build policy scopes, and preserve existing placement
  constraints. Select the policy from actual GPU requests or limits, including init containers.

- Keep calibrated panorama intrinsics fixed during COLMAP incremental reconstruction. Add
  `COLMAP_MAPPER_FIX_INTRINSICS` to control this policy explicitly. Preserve native refinement
  defaults for non-rig runs and permit an explicit opt-out for calibration experiments. Reject
  invalid values before native processing. Verify both supported CLI option families.

## 2026-11-14

- Extract MCP into the standalone sibling repository with filtered history. Move retrieval
  tests, requirements and image recipes to that owner. Declare shared IHV source and native
  build controls. Keep core CI and tests independent of the MCP checkout. Update both workspace
  paths and preserve local state and running workloads. The standalone TODO tracks the later
  container-layout migration and blocked CI activation. See the
  [qualification](tmp/tasks/dev/extract-mcp-2026-11-14/README.md).

- Move sorter image and launch assets from MCP to `ingestion/sorter`. Move the shared image
  builder and Job template to `k8s`, and project research to the IHV root. Keep release and
  resource-policy scans on the new paths. Add archive checks that exclude MCP source from core
  sorter and publisher contexts. Keep the remaining retrieval modules in MCP. See the
  [ownership audit](tmp/tasks/ingestion/sorter-ownership-2026-11-14/README.md).

- Move the shared subprocess helper from MCP to `common/io/subprocess_helpers.py`. Keep its
  implementation unchanged and update every maintained consumer. Stage the common dependency in
  MCP images and remove MCP source inputs from COLMAP and Dagster builds. Verify isolated
  source archives and image contexts. Preserve running jobs and published artifacts. The MCP
  extraction no longer depends on 3DGS build paths. See the
  [handoff](tmp/tasks/common/subprocess-ownership-2026-11-14/README.md).

- Keep Coder visible after extraction. Add its sibling checkout and the existing MCP folder to
  both VS Code workspace definitions. Verify all folder targets and the live Explorer. Retain
  MCP at `ihv/mcp` until its separate repository move can proceed. Preserve workspace settings,
  open tabs and editor contents.

- Move Coder into the standalone sibling repository with all nine filtered history commits.
  Commit `334068b` owns its scripts, manifests, local credential path, Make targets and tests.
  Keep root Make entrypoints through delegation and update current documentation links. All 13
  standalone cases, types, native controls and both reviews pass. The root full gate passes
  6,744 main and 157 Dagster cases, with nine main skips. Preserve the stopped service, stopped
  database, storage identities and original shared settings. See the
  [qualification](tmp/tasks/dev/extract-coder-2026-11-14/README.md).

- Retain MCP extraction as SKIP because the active 3DGS build reads two package files from its
  current path. Preserve the tree and workloads while the separate owner works. The standalone
  move requires a safe handoff for those inputs. See the
  [boundary](tmp/tasks/dev/extract-mcp-2026-11-14/README.md).

- Repair Capture Sources search and add assigned-block and inclusive capture-date filters.
  Normalize text separators and preserve selections through manifest refresh. All 13 focused
  cases, frontend checks, both reviews and the full shared-policy gate pass. Roll out the
  verified immutable frontend image and confirm exact public assets. Live browser controls
  return 53 normalized B North matches and the expected single September 6 capture. Preserve
  the earlier publication wait timeout and separate transient delivery diagnostics. See the
  [qualification](tmp/tasks/map/sources-filter-2026-11-14/README.md).

- Extend shared node policy with process scope, dated fault and compatibility evidence, and
  capability selectors. Share resolution across discovery, preflight and worker placement. Keep
  all existing exclusions and require native evidence before adding a production process
  contract. All 56 focused cases, both reviews, native controls and server dry run pass. The
  isolated full gate passes 6,753 main and 157 Dagster cases, with nine main skips. Publish the
  review script while preserving the live registry and CronJob settings. See the
  [qualification](tmp/tasks/k8s/process-node-policy-2026-11-14/README.md).

- Add a bounded public gallery delivery collector. Capture page, script, proxied manifest and
  direct-origin status, timing, byte count, hashes and manifest counts without bodies. Three
  focused cases, lint, types, both reviews and native readback pass. The native capture takes
  1.823 seconds and both manifests match. Earlier HTTP 504 and S3 throughput failures retain
  unknown causes. See the
  [qualification](tmp/tasks/map/gallery-delivery-diagnostics-2026-11-14/README.md).

- Recheck the GitHub extension branch lookup against installed and current official source.
  Version 0.178.0 still selects the GitLab branch upstream. Mark the task SKIP pending a
  supported remote-selection fix. Preserve GitLab upstream, both push URLs and the working
  mirror list. See the [disposition](tmp/tasks/dev/github-branch-warning-2026-11-14/README.md).

- Move the video 3DGS task queue into `splat/TODO.md`. Preserve task status, controls and
  evidence links. Keep the shared node-policy enhancement and a Splat queue pointer in the root
  TODO.

- Add CPU-host placement to the shared node policy. Use current hardware inventory and retain
  workload health exclusions. Add the video 3DGS execution contract for local scratch, durable
  checkpoints, measured resource requests and GPU admission. The focused checks pass 37 cases.
  Native comparison runs and Dagster activation remain in progress. See the
  [performance record](tmp/tasks/splat/kubernetes-performance-2026-11-14/README.md).

- Repair moved-workspace extension settings. Remove the invalid empty Ruff configuration,
  retire deleted Pylance paths, load project Mypy 2.4.0 through window settings, and retain
  both Python environment selections. Restore Copilot database creation and repair the empty
  toolsets document. Add the existing GitHub mirror as a fetch remote and select it in both
  workspaces. Native reload, eight validation tests and full lint pass. Preserve all 19 pinned
  tabs and unrelated staged work. Track the remaining GitHub branch lookup warning separately;
  GitLab remains the upstream. See the
  [local record](tmp/tasks/dev/vscode-extension-repair-2026-11-14/README.md).

- Verify the checkout move to `ihv-cenic/ihv`. Repair 55 local map-environment path references
  and restore both direnv environments. Update Codex MCP and project paths, and verify a fresh
  MCP process. Create the local group workspace with `ihv` as its own folder. Restore 19 pinned
  tabs in order, using current development and sorter guides for two obsolete paths. Preserve
  repository settings, Git helpers and all seven linked worktrees. Add move-recovery guidance.
  Lint, frontend build, 6,853 Python cases, nine JavaScript cases and three shell checks pass.
  Nine Python cases and two JavaScript cases remain skipped. See the
  [local audit](tmp/tasks/dev/checkout-move-2026-11-14/audit.json).

- Reconstruct two readings API standby interruptions and repair their diagnostic gaps. Sampled
  history shows probe failures and clean restarts without OOM or sustained resource exhaustion.
  Deploy private API failure-phase, latency and active-attempt metrics. Retain standby runtime
  and timing families and add a scoped repeated-probe warning. The full 183-case API scope,
  eight mutation guards and six native vectors pass. Both API replicas, three small readbacks
  and live Prometheus verification pass. Preserve the database container, restart count,
  policies and data. The initial stall cause remains unknown. See the
  [qualification](tmp/tasks/dev/influx-standby-restarts-2026-11-14/diagnosis.md).

- Restore an unreachable InfluxDB monitoring routing-label assertion. Enforce required routing
  labels while retaining extra context and inherited namespaces for generic memory alerts. All
  nine monitoring tests pass, including real Prometheus replay. This changes test coverage and
  records only. No production policy or threshold changes.

- Add a maintained, bounded Sage scheduler diagnostic collector. Capture safe stream-error
  classes, runtime images and identities, queue counters, database memory and configured query
  status together. Reject missing checks and identity drift. Bound the complete run and the
  remote HTTP worker separately. All 16 collector controls, Ruff, Mypy, both review axes and
  the native read-only capture pass. Preserve production settings and source data. The original
  isolated EOF remains unexplained. See the
  [qualification](tmp/tasks/dev/sage-scheduler-diagnostics-2026-11-14/README.md).

- Verify canonical Sage recovery records commit `004add1` on GitLab and GitHub. Hosted pipeline
  92960 and its validation job pass. Close the recorded CI wait without changing application
  code, images or runtime state. Keep the remaining physical, central-access and
  recurrence-only investigations SKIP. Preserve the other agent's 3DGS work. See the
  [CI receipt](tmp/tasks/dev/non-3dgs-resume-2026-11-14/README.md).

- Complete the captured H02A backlog recovery after native memory qualification. Exact readback
  passes for the remaining 8,955 records, including 8,705 missing writes. All 431,205 originals
  reconcile to 110,641 cumulative database-verified source records and 320,564 older archived
  records. Keep all raw history and unchanged retention and limits. Verify 104 fresh
  observations from 13 source events with complete effective tags, values and nanosecond
  timestamps. Close the earlier verifier's non-core-tag gap with four regressions. Remove both
  helpers and verify an empty bounded queue, query access and zero database OOM events. Final
  lifetime memory peak is 1.726 GB. Record one separate scheduler stream EOF without claiming
  its cause or repair. See the
  [recovery result](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/recovery.md).

- Qualify the H02A database memory strategy with indexed source-identity readback and
  `GOGC=50`. All 250 native read-only control records match exactly with zero writes. The
  container lifetime peak is 1.525 GB under the unchanged 3 GiB recovery stop. A short CPU
  sample remains below 0.015 cores. Preserve the image, PVC, bucket, two-day retention,
  resources and 4 GiB hard limit. Replace Kubernetes-only readiness with bounded HTTP health
  before CLI checks. Record the first trial's rollback and the corrected rollout. Tracker and
  forwarder keep their containers. Keep the remaining source tail and fresh delivery required.
  See the
  [qualification](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/diagnosis.md).

- Trace a public Sage CSV readback mechanism with pinned API, Influx client and Go sources.
  Three synthetic controls verify CRLF normalization, standalone carriage-return preservation
  and an escaped-JSON transport alternative. Recheck the exact cloud cohort without querying
  the H02A database. All 142 rows and the cloud body hash match. Six changed source values
  contain CRLF, and one contains a standalone carriage return. The public reader mechanism
  alone does not explain all seven changes. Keep deployed-version and central stored-value
  verification blocked on service access. See the
  [research](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/resume-2026-11-14/cloud-text-research.md).

- Reconcile the H02A historical backfill after its memory guard stops the run. Completed
  receipts verify 101,686 records. A bounded resumption in groups of 64 also stops safely. Keep
  8,955 tail records outside the completion claim and all 431,205 originals archived. Remove
  both helpers and verify unchanged ready containers, an empty queue and zero OOM events. Save
  measured capacity before guard assertions. Five cursor and three diagnostic regressions pass.
  Keep replay blocked on qualified native memory headroom, with unchanged limits, retention and
  claim. Canonical pipeline 92911 passes. See the
  [stop record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/resume-2026-11-14/stop-record.md).

- Qualify a CUDA/cuDSS Ceres runner through the existing COLMAP image workflow. A same-host,
  1,102-frame comparison takes 120.0 seconds on the original CPU runner versus 42.4 seconds on
  GPU. All cameras, points and observations remain, and the geometry checks pass. Expose
  mapping allocation, input poses, threads and snapshots through the existing scene controls.
  Stop reported CPU fallback immediately. Resume P from a retained checkpoint and verify a
  newer 1,252-frame checkpoint plus actual GPU use before removing the duplicate CPU Job. The
  kept model has 1,337 frames and 807,447 points. Camera coverage, training and Dagster worker
  activation remain open. See the
  [native run record](tmp/tasks/splat/video-e2e-2026-11-13/README.md).

## 2026-11-13

- Verify fresh H02A local ingestion against 16 independent ChirpStack archive events. All 142
  observations match original values, complete source identity and nanosecond times. The
  existing read-only checker query returns HTTP 200. The patched loader has one consumer,
  prefetch 250 and no observed warnings, errors or restarts. Close the earlier rule and
  credential readiness gates. Classify seven cloud text responses that omit source carriage
  returns, while the local database preserves them exactly. Keep that central service
  investigation blocked on access. Historical backfill continues with per-batch exact readback
  and capacity checks. See the
  [fresh delivery record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/fresh-delivery.md).

- Activate the patched H02A local loader with the original digest-pinned image and an immutable
  read-only source mount. Bound batches and prefetch to 250. The waiting queue clears, and the
  first health check has zero warnings, errors or restarts. Preserve existing credentials,
  resources, placement, database and retention. Guard activation and containment by deployment
  identity and resource version. Fence delayed requests before declaring a safe pause. Keep
  backfill and independent fresh delivery required. See the
  [activation record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/activation.md).

- Qualify the H02A real-data backfill pilot with 1,000 exact destination matches. Repair
  readback checks for omitted empty tags and CSV string conversion without changing stored
  values. Eight actual-image regressions and a 157-point read-only diagnostic pass. Bound every
  batch with disk and memory checks. The projected disk use with a fourfold margin remains
  below the 3 GB stop limit and 5 GB claim. Preserve all original records. Keep full recovery
  and fresh ingestion required. See the
  [real-data pilot](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/real-pilot.md).

- Preserve the complete H02A queue snapshot before local database recovery. Archive and verify
  all 431,205 original records and 401,783,913 body bytes before acknowledgement. The complete
  census finds 431,158 ChirpStack records and 47 Sage scheduler events, with no other external
  sensor source. Retain original bodies, timestamps and AMQP properties. The compressed batches
  total about 83.2 MiB. Keep 409 newer arrivals queued at the final readback. No purge,
  retention change or production workload restart occurs. Remove the owned helper and keep
  real-data backfill and fresh ingestion required. See the
  [preservation record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/archive-preservation.md).

- Qualify a durable Sage queue archive before backlog recovery. Fifteen warning-strict tests
  pass, including storage failures, corrupt batches and missing permits. A native pilot
  preserves all 25 test messages after a refused permit, then verifies every body and AMQP
  property before acknowledgement. Sync data, receipts and every ancestor directory. Bound
  transfer inactivity and total duration. Remove all owned synthetic resources. Keep the real
  queue untouched until its separate reviewed transfer. See the
  [archive qualification](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/archive-qualification.md).

- Qualify the H02A loader safety patch against the real native broker and database. The
  original image passes all failure and redelivery cases within its 100 MiB limit. A successful
  250-record batch preserves exact values, timestamps and full tags. A disconnect after a
  successful write redelivers exactly and replays to one destination point. Native prefetch
  holds at 250. Remove all synthetic resources and verify API and runtime absence. Preserve the
  production queue, retention and unchanged database, Tracker and forwarder. Keep the loader
  paused pending durable backlog recovery and fresh ingestion proof. See the
  [native qualification](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/native-qualification.md).

- Distinguish continuous drone flight recordings from separate comparison missions in the 3DGS
  planner. Bind P July 24 recordings 0006–0008 as one cross-grid flight using reviewed object
  identities and native telemetry. Retain whole-flight and ground baselines plus one joint
  request. Exclude concurrent multispectral videos from RGB inputs. Keep complementary flights
  separate unless matching settings and camera-coverage evidence pass configurable thresholds.
  Add bounded video sampling, calibrated panorama projections and native export validation
  through existing processing owners. Worker qualification and all three comparison outputs
  remain in progress. See the [workflow guide](splat/DAGSTER_VIDEO_WORKFLOW.md) and
  [run record](tmp/tasks/splat/video-e2e-2026-11-13/README.md).

- Scaffold the Dagster video 3DGS workflow with incoming and historical report discovery.
  Nominate same-day fields from canonical paths and observed GPS points. Preserve recording
  breaks, pair Insta360 lens files, and propose GPS continuation joins. Write baseline, joint
  reconstruction and gated combination requests with Splatfacto, ODM/OpenSplat and InfiniSplat
  profiles. Keep held archives separate from eligible trial inputs. Fresh sorted and intake
  reports identify 19 field/day candidates, including 17 since May. The local Dagster run
  reproduces all 19. The main suite passes 6,548 tests with nine existing skips. All 156
  isolated Dagster tests, 28 focused tests and repository type checks pass. Native worker
  qualification, route-frame selection and deployment remain pending. See the
  [workflow guide](splat/DAGSTER_VIDEO_WORKFLOW.md) and
  [candidate list](tmp/tasks/splat/dagster-video-scaffold-2026-11-13/evidence/dual-3dgs-candidates.md).

- Roll out Sage Tracker 0.2.7 after a native H02A canary. Both startups reconcile all 27
  devices. Three inventory audits preserve every connection ID and hardware link, with no extra
  registrations. The final production check has 45 live updates across 21 devices and zero
  warnings, errors or restarts. Keep credentials, settings and the stable MQTT session. Remove
  the owned canary and audit Pods. The forwarder stays unchanged, and 86 fresh cloud records
  pass the destination check. All 40 canonical tests and the native build pass. Retain the
  immutable 0.2.5 manifest for rollback. See the
  [rollout record](tmp/tasks/dev/sage-tracker-027-2026-11-13/README.md).

- Activate Sage 0.2.7 as H02A job 5871 after the user accepts the clean 3,019-second canary
  despite its one-event coverage. Preserve the original failed two-event result. Suspend job
  5792 and verify native goal withdrawal and old-writer absence before submission. The exact
  published image is the sole writer, with zero restarts, warnings or errors. Fresh readback
  verifies 112 records from 12 events across nine devices, including identity, units and
  sentinel controls. Keep Tracker on 0.2.5 and preserve the suspended rollback and stable MQTT
  session. Local loader recovery remains open. See the
  [activation record](tmp/tasks/dev/sage-027-live-2026-11-13/README.md).

- Close the bounded Sage 0.2.7 canary observation without activation. The second window runs
  for 3,019 clean seconds, with 266 uplinks and 1,963 measurements. It sees only one filtered
  event and does not pass the required two-event gate. Delete only the owned Pod and clear only
  its MQTT session. Production and Tracker keep their original 0.2.5 containers. Preserve all
  cutover gates and stop polling. See the
  [closeout](tmp/tasks/dev/sage-027-live-2026-11-13/README.md).

- Qualify the Studio archive backlog snapshot at 10:34 Pacific. Each of the three sinks has
  651,749 delivered rows and zero outstanding rows. The fresh authenticated watchdog is
  healthy, and both selected events pass independent reads in all sinks. All ten Studio
  containers remain unchanged. Reuse the completed matching checksum audit. No restart, manual
  replay or setting change occurs. See the
  [qualification](tmp/ihv-health-evidence/backlog-2026-11-13/README.md).

- Prepare an exact-base H02A node-loader patch that leaves rejected or invalid batches
  unacknowledged and bounds prefetch to a maximum 250-record batch. The final source passes all
  11 actual-image contract tests and preserves original fields. The patch reapplies without
  fuzz. Keep the live loader paused pending native memory, redelivery, capacity and destination
  qualification. See the
  [candidate record](tmp/tasks/dev/h02a-loader-safety-2026-11-13/README.md).

- Pause the H02A local InfluxDB loader after its rejected-write acknowledgement path is
  reproduced in the exact published image. Native readback confirms no loader Pod or consumer,
  with 408,716 queued records retained. Keep the database, production Sage and Tracker on their
  original containers. Document storage measurements and data-preserving recovery gates.
  Historical loss remains unquantified. Full loader recovery stays pending. See the
  [containment record](tmp/tasks/dev/h02a-loader-capacity-2026-11-13/README.md).

- Preserve the first 0.2.7 canary result: 918 clean seconds, 79 uplinks and 545 measurements,
  with only one required regression event. Start a bounded 50-minute observation based on
  archive cadence. Prepare native goal-withdrawal and replacement-writer guards before the
  authorized cutover. Keep activation pending and preserve production and Tracker on 0.2.5. See
  the [live qualification record](tmp/tasks/dev/sage-027-live-2026-11-13/README.md).

- Publish Sage 0.2.7 through Jenkins build 10 from reviewed source `ecbb0d2`. Hosted pipeline
  92826 passes. Both architecture images pass CLI, unsupported-port behavior and six-file
  source checks. Keep earlier published digests unchanged. Production and Tracker remain on
  0.2.5 pending live canary and cutover gates. See the
  [publication record](tmp/tasks/dev/sage-publication-2026-11-13/README.md).

- Repair the Sage SDI-12 empty-object ordering in canonical commit `ecbb0d2` for candidate
  0.2.7. Exact archive replay identifies both canary rejections as deliberately empty FPort 6
  objects. Apply the existing port policy before scalar validation. Both nearby FPort 2 outputs
  retain exact hashes. All 40 tests, lint, native image build and CLI smoke pass. Both reviews
  are clear. Keep publication, live canary and cutover gates required. Preserve production and
  Tracker on 0.2.5. See the
  [repair record](tmp/tasks/dev/sage-empty-uplinks-2026-11-13/README.md).

- Verify fresh Sage cloud delivery from H02A on production 0.2.5. The final bounded readback
  returns 46 measurements with source identity. A previously empty one-minute window now
  returns 36 records. The historical cause remains unknown. Add a value-free diagnostic command
  with fixed windows, exact image checks and failure categories. All 27 focused tests, lint and
  types pass. Keep local loader recovery and 0.2.6 activation separate. See the
  [delivery record](tmp/tasks/dev/sage-cloud-delivery-2026-11-13/README.md).
- Keep Sage 0.2.6 inactive after the fresh canary fails its zero-error gate. It processes 73
  uplinks and 536 dry-run measurements before cleanup, with two rejected empty decoded objects.
  Preserve production and Tracker on 0.2.5. Delete only the owned Pod and clear only its MQTT
  session. Retain the source-evidence requirement before another canary.

## 2026-11-12

- Qualify the published Sage 0.2.6 image in a native H02A dry-run canary. The container runs
  for 664.5 uninterrupted seconds, processes 62 uplinks and renders 478 measurements with zero
  warnings, errors, invalid sentinels or restarts. Clean up its Pod and MQTT session. Keep
  production and Tracker on 0.2.5. No candidate job is submitted because fresh cloud delivery
  remains unqualified. Retain the live canary, prior-writer shutdown and destination gates for
  any future activation. See the
  [canary record](tmp/tasks/dev/sage-canary-2026-11-12/README.md).

- Restore H02A role-specific InfluxDB credentials without changing database permissions. The
  checker query passes and production job 5792 runs again on 0.2.5. Preserve the original
  Secret and use the loader's existing read/write Secret. The local loader still fails on
  expired batches. Cloud delivery remains unqualified despite a running transport. Preserve all
  queues and keep activation blocked. See the
  [credential repair](tmp/tasks/dev/sage-influx-auth-2026-11-12/README.md).

- Restore H02A node InfluxDB health with a guarded memory-limit-only change from 1000 MiB to 4
  GiB. Preserve the image and PVC identity. The same health check passes and the replacement
  Pod has zero restarts. Rule evaluation now fails with HTTP 401 because its token matches no
  active database token. Keep delivery and activation blocked for the separate credential
  repair. See the [repair record](tmp/tasks/dev/sage-rule-dependency-2026-11-12/README.md).

- Verify Sage 0.2.6 publication from source `df193ac` through successful Jenkins build 9.
  Independent registry reads confirm both platform manifests and manifest-list digest
  `sha256:5b6844902e7d5c552e6b07d8cee2e39a1a4f36eb4da79b88eb2bdb7172fa4a42`. Both published CLI
  paths and all six source hashes pass. Keep accepted version 0.2.5 unchanged. No production
  activation occurs. See the
  [publication record](tmp/tasks/dev/sage-publication-2026-11-12/authenticated-resume/README.md).

- Register Sage candidate 0.2.6 after the user completes sign-in. Jenkins build 9 starts from
  exact source commit `df193ac`. The app retains public visibility. Independent registry reads
  confirm accepted version 0.2.5 is unchanged. Keep publication open for successful build and
  AMD64/ARM64 manifest proof. Preserve running workloads. See the
  [submission record](tmp/tasks/dev/sage-publication-2026-11-12/authenticated-resume/README.md).

- Verify hosted Sage pipeline 92751 succeeds for candidate commit `df193ac`. The user will
  complete Sage sign-in. Keep ECR publication open until authenticated access is available.

- Prepare Sage candidate 0.2.6 in canonical commit `df193ac` and synchronize both remote main
  branches. Correct the remaining GitLab CI Python 3.12 image to the pinned Python 3.14.7 base.
  Preserve accepted production and Tracker templates on 0.2.5. All 36 local and exact-image
  tests pass. Native ARM64 and emulated AMD64 smoke checks pass. Both reviews find no blocker.
  Keep ECR publication open for authenticated access and hosted pipeline 92751. See the
  [release record](tmp/tasks/dev/sage-publication-2026-11-12/README.md).

- Mark remaining root tasks SKIP with their physical-access, reference-measurement or recovery
  blockers. Preserve every required gate. The final archive read finds 647,556 delivered rows
  and three outstanding rows per sink. Both selected events pass independent reads in all three
  sinks. The authenticated watchdog is healthy. Keep zero backlog required and stop polling.
  See the [health evidence](tmp/ihv-health-evidence/todo-sweep-2026-11-12/README.md) and
  [task dispositions](tmp/tasks/dev/todo-sweep-2026-11-12/dispositions/README.md).

- Complete the bounded rainfall recurrence comparison across 19 storms and 20 soil-water
  channels. Sixteen onsets pass the rain-coverage screen. Repeated decreases vary by probe,
  season and response window. Match all 20 original October 31 changes and 36 input hashes.
  Eight numerical controls pass. Retain five labeled figures, temperature and conductivity
  comparisons, quality exclusions and the historical matric-export gap. Preserve source values
  and Google reports. Add rejected-row capture for a future duplicate-export failure without
  another long query. See the
  [comparison](tmp/tasks/sensors/rain-recurrence-2026-11-12/README.md).

- Update the authored canonical Sage repository in commit `36bec2d`. Qualify the pinned Python
  3.14.7 Alpine base, retain dependency pins, and align the README with the 0.2.5 rollout
  record. Close HTTP error responses on missing, terminal and retry paths. All 36 tests, lint
  and the native ARM64 Docker gate pass. Keep publication and production activation separate.
  See the [qualification](tmp/tasks/dev/todo-sweep-2026-11-12/sage/README.md).

- Share the historical Cc raw-pair shape check through the matric parser. Preserve public and
  notebook device policies, values and quality labels. All 103 focused tests and the full gate
  pass, including 6,500 main tests and 152 Dagster tests. Both reviewed API replicas load the
  update. All 48 fixed HTTP cohort rows match. Retain the old source map for rollback. See the
  [qualification](tmp/tasks/dev/todo-sweep-2026-11-12/cc-quality/README.md).

- Qualify the installed read-only checksum audit after both reports complete. Verify 507,794
  raw files and 242,892 sorted files, with no differences or audit errors. The authenticated
  watchdog is healthy. Preserve rollback copies and the separate archive recovery gate. See the
  [qualification](tmp/tasks/dev/todo-sweep-2026-11-12/checksum/README.md).

- Repair public sensor reads that fail when a historical page mixes whole-second and fractional
  ISO timestamps. Parse the ISO format explicitly while preserving UTC instants and nanosecond
  precision. Three HTTP regression cases and all 23 focused client, quality and reporting tests
  pass. Ruff and mypy pass. Resume the historical rainfall read without source edits, sensor
  commands or Google report changes.

- Record the user's sensor-scope clarification. The user confirms no current or future EM300-DI
  deployment at IHV. Expand its existing cleanup task to cover documentation, inventory and
  health-audit references.

  The Seismic Sensor exists but is dormant and low priority. Ignore its silence until the user
  creates an activation task. Correct the fleet guide and local audit classification. Preserve
  historical observations, live registrations and Google reports.

- Audit the October 31 rain-onset window across the full observed sensor fleet. Check 57 public
  aliases, 139 series and 14,685 event values from 25 LoRaWAN devices and one PurpleAir device
  against the preceding day. Twelve soil-water channels on six nodes pass the change screen.
  One B North downslope channel shows increased variability. Four matric series show no
  comparable step, while all 231 temperature prefixes remain incomplete.

  Replay all 1,609 archived uplinks and independently check 1,059 soil-water words. All 14,235
  corresponding public values and quality flags match. Preserve the explicit precision record
  for 71 scalar timestamps. Retain reporting gaps, eight unqualified history clocks and two
  silent configured devices as evidence limits. Nine numerical controls and five figure checks
  pass. Preserve source values, physical uncertainty and Google reports. See the
  [audit](tmp/tasks/sensors/fleet-event-audit-2026-11-12/README.md).

- Record soil-sensor site history from the user. The user reports no installation changes, no
  irrigation and no sensor calibration since installation. Remove the wait for activity
  records.

  Exact packet and public value comparisons support no numerical correction. Keep rain
  coincidence separate from an unproven physical mechanism. The remaining attribution requires
  independent evidence from the event. Preserve source values and Google reports. See the
  [clarification](tmp/tasks/sensors/soil-site-history-2026-11-12/README.md).

- Close the old terminating ThingsBoard gateway follow-up at the user's request. The dated
  inspection found two Ready replacements. Keep the old process shutdown state unconfirmed and
  preserve the Pod and evidence. Node-owner verification remains outside the tenant task. No
  force deletion, node operation or workload change occurs.

- Resolve the low KaTeX advisory through a scoped exact 0.18.2 override under the math
  extension. Test both the patched floor and the requested open range, which selects 0.19.1.
  Both retain lint diagnostics and parser tokens across eight markup controls, pass five
  rendering controls and lint all 168 Markdown files. The security control rejects inherited
  trust in both patched versions while retaining explicit trusted rendering. Clean
  installation, valid dependency trees, both reviews and the full repository gate pass. Main
  source identity and installed tools verify, and the root audit reports zero vulnerabilities.
  Preserve lint rules, Markdownlint, CLI2, Prettier and engine requirements. See the
  [qualification](tmp/tasks/dev/katex-override-trial-2026-11-12/README.md).

- Correct the Sage follow-up's inherited scope restriction. The canonical `sage-lorawan`
  application is our authored repository, with a GitLab origin and GitHub publishing mirror.
  The unchanged-repository condition belonged to retiring its duplicate in-tree application.
  Remove that condition as a permanent blocker. Keep canonical dependency and release
  qualification pending, and leave the external checkout unchanged during this clarification.

- Close the local process-stall diagnosis by disposition at the user's request. Unchanged
  bounded checks pass, and no causal evidence supports a repair. Retain the conditional
  observer, failed evidence and original deadlines. A concrete recurrence can open a new
  diagnosis. The evidence establishes no repair or stack capture. Host settings stay unchanged.

- Close the overdue node-path review by tenant scope disposition at the user's request.
  Preserve all 52 exclusions, original review dates and native failure evidence. Keep node
  qualification with cluster support. Open an Urgent support item only for a specific current
  tenant blocker. No node, workload or policy change occurs.

- Label all sixteen open root tasks in progress. Start ten tasks with `WAIT:` and six with
  `SKIP:`, each followed by its reason. Separate user actions and scheduled completion from
  upstream, scope and external evidence blockers. Preserve task requirements, completed
  entries, source changes and recovery holds. Confirm the existing checksum audit remains
  running without logged errors. No process, schedule, node or Google report changes occur.

- Recheck the separate Sage repository without changing its source or runtime. Confirm the
  Python 3.12 base and stale README version against its 0.2.5 release record. Mark the pending
  synchronization task SKIP under its explicit unchanged-repository constraint. Keep base-image
  qualification and publication pending in the canonical repository. See the
  [scope check](tmp/tasks/dev/sage-scope-2026-11-12/README.md).

- Remove obsolete PDF reader constructor retries after real floor and current-version checks.
  Both supported constructors accept `strict=False`. The declared pypdf 6.16.1 floor raises an
  internal `TypeError` for malformed encryption data. The former fallback repeats that failed
  parse without recovery. Preserve error types and messages while constructing once. Keep
  metadata, healthy text, image-only pages, Unicode repair and bounded Poppler fallback
  behavior. All 30 extraction, caller and entrypoint tests pass at both 6.16.1 and 6.21.2. Real
  CLI output, scoped types, lint and both review axes pass. No dependency, stored-data or
  production image changes occur. See the
  [qualification](tmp/tasks/dev/pdf-constructor-floor-2026-11-12/README.md).

- Upgrade root Markdownlint CLI2 to 0.24.1 and remove its obsolete core override. The supported
  release directly pins patched Markdownlint 0.42.1. Preserve lint rules, Prettier and the
  declared Node and npm requirements. Clean installation, all 168 Markdown files and the full
  gate pass with 6,468 main tests, nine expected skips and 152 Dagster tests. Verify matching
  source bytes, file kinds and executable permissions between the qualified worktree and main.
  Preserve existing data-file permissions and unrelated task edits. The four low KaTeX package
  findings remain blocked by the upstream math-extension range. See the
  [dependency qualification](tmp/tasks/dev/katex-upstream-2026-11-12/README.md).

- Prepare an offline TEROS22 logger and decoder candidate before new matric sensor deployment.
  Preserve TAB and remove one outer CR/LF pair so the existing API parser verifies complete
  captured frames. Keep original numerical values and both checksum checks. The exact-base
  generator emits only local candidate files and refuses source drift or inadequate asserted
  radio capacity. Add strict packet checks, a commissioning procedure and rollback gates. All
  104 focused tests, scoped types and both review axes pass. Replay preserves numeric results
  and quality flags for all 821 retained packets. Fresh tenant reads verify the four original
  profile assignments and codec hash. No live profile, logger, telemetry or Google report
  changes occur. Keep installed-setting readback, full release qualification, one-unit
  scheduled capture and each new unit's commissioning pending. See the
  [preparation evidence](tmp/tasks/sensors/teros22-fix-preparation-2026-11-12/README.md).

- Fix regional CVAT database diagnostic selectors to use the existing metrics Services.
  Versioned PostgreSQL 18 Pod names no longer hide healthy exporter data. The real Prometheus
  regression rejects an unrelated legacy-name target. All 14 focused tests, scoped types, lint,
  documentation checks and both review axes pass. The corrected live timeline verifies 244
  regional database samples. Document that primary `pg_up` requires an exporter and its absence
  is expected in the current deployment. Keep timeout causes undetermined and preserve
  workloads, database cache, credentials and probe settings. See the
  [verification](tmp/tasks/k8s/cvat-database-metrics-2026-11-12/README.md).

- Queue TEROS22 logger and decoder diagnosis with capture-fix preparation before new matric
  sensor deployment. Require reviewed configuration, decoder checks, commissioning and rollback
  steps. Keep installed-setting readback and a complete scheduled capture on one unit as
  rollout gates. Preserve source readings, quality flags and Google reports.

- Add bounded read-only probe timeline capture for CVAT and Kafka broker 2. Preserve Pod
  identities, aligned thirty-second samples, probe counters, resource signals and explicit
  telemetry gaps. Reuse the existing Prometheus query tool. Independent query failures retain
  other evidence, and new capture directories protect earlier reports. Pass 14 focused tests,
  real Prometheus replay, scoped types, the ten-query live capture and both review axes. The
  sparse-scrape regression verifies the five-minute CPU rate window. The current workloads
  remain Ready with zero restarts. Keep recurring timeout causes undetermined and record
  database telemetry coverage separately. No workload, probe, cache, resource or credential
  changes occur. See the [diagnosis](tmp/tasks/k8s/probe-diagnostics-2026-11-12/README.md).

- Add durable per-sink PurpleAir diagnostics and bounded S3 failure capture. Retain safe source
  hashes, execution identities, timing and independent sink outcomes. Keep accepted submissions
  separate from verified delivery. Pass 41 focused source controls, 22 native and S3 controls,
  20 natural-run verifier controls, 6,431 main tests, 152 Dagster tests and all type checks.
  Both review axes pass. The native failed-sink control produces a verified four-file S3
  bundle. The natural scheduled collector succeeds on the immutable image. Independent reads
  match 24 fields in each InfluxDB store and 25 ThingsBoard fields against the original source
  hash. Preserve cadence, deadlines, retries, resources, credentials and Google reports. The
  historical outage and remote JavaScript timeout causes remain unproven. See the
  [qualification](tmp/tasks/sensors/purpleair-diagnostics-2026-11-12/README.md).

- Complete the source-supported historical PurpleAir uptime repair. All 12,983 counters match
  original API seconds in primary, standby and ThingsBoard. Verify every original timestamp and
  averaging interval, 675,116 other field values, the complete typed primary inventory and all
  612 original live-tail values. Verify actual Job and Pod identities, execution settings,
  proof freshness and current latest readings. The final 24 native batches apply exactly 11,380
  remaining updates per writable sink. Keep all original partial-delivery failures and the
  bounded login-failure evidence. Preserve collector settings and Google reports. The remote
  JavaScript timeout and transient login failure causes remain unproven. See the
  [complete qualification](tmp/tasks/sensors/purpleair-legacy-uptime-2026-11-12/canonical-ready-resume/README.md).

- Refresh historical replay guards after exact native Pod readiness. A verified 89-second
  startup delay expired the earlier proof before authentication. Preserve every original
  deadline and leave that failed Job untouched. The new proof binds fresh checks from all three
  stores to the immutable plan and exact running Pod. Pass 54 controls, both reviews, a native
  private-socket preflight and a three-record control in both writable sinks. All original
  fields and current latest readings match. The unchanged writer retains its earlier 500-record
  native qualification. Retained proof now covers 1,603 historical timestamps per store. The
  other 11,380 remain in the separate replay task. See the
  [qualification](tmp/tasks/sensors/canonical-ready-guard-2026-11-12/README.md).

- Qualify the authenticated canonical telemetry API for historical PurpleAir correction.
  Recover the three remaining old ThingsBoard counters, then verify a full 500-record native
  batch in all three stores. Preserve all original fields, current latest readings and live
  collector settings. Pass 39 controls, both reviews, a real native private-channel preflight
  and exact readbacks. Credentials remain in memory during the handoff. Keep the original
  delivery failures and failed preflight. The underlying remote JavaScript timeout cause
  remains unproven. Retained proof now covers 1,600 corrected historical timestamps per store.
  Resume the other 11,383 through the qualified path. See the
  [qualification](tmp/tasks/sensors/thingsboard-js-delivery-2026-11-12/README.md).

- Reconcile all 12,983 original PurpleAir historical uptime counters with fresh API seconds.
  Correct 1,100 counters in primary and standby and verify 1,097 in ThingsBoard. Preserve all
  57,200 other field values in the touched batches and all 612 original live-tail values.
  Retain three old ThingsBoard counters and 11,883 unreplayed timestamps as open work. Two
  accepted replay paths fail exact ThingsBoard readback with remote JavaScript timeout
  evidence. Stop both paths and add a separate ingestion diagnosis before further replay. Five
  native write Jobs finish with zero restarts. Both reviews, 36 controls, two native preflights
  and unchanged full-source receipts qualify the partial slice. Preserve collector settings and
  Google reports. See the
  [checkpoint](tmp/tasks/sensors/purpleair-legacy-uptime-2026-11-12/README.md).

- Correct PurpleAir historical uptime units while preserving the verified live-minute
  conversion. Add source-backed regressions and qualify ten-minute, hourly and daily history.
  The immutable native candidate passes 42 source controls. A guarded replay restores only 36
  held uptime fields. Independent reads verify all 108 destination counter values and preserve
  all 1,872 original field values. Collector settings and Google reports remain unchanged. All
  97 focused checks, four worker controls, 6,422 main tests, 152 Dagster tests, type checks and
  both reviews pass, with nine expected main skips. Record the confirmed older counter error as
  a separate Priority repair. See the
  [qualification](tmp/tasks/sensors/purpleair-uptime-2026-11-12/README.md).

- Expose accepted observation counts beside hourly coverage in both sensor report paths. Add an
  hourly count artifact, elapsed-hour rates and one shared completeness table for CLI reports
  and native workbooks. Preserve all nine existing analysis tables, original inventory columns
  and 46,287 quality exclusions across the 2,950,803-row snapshot. Compare all 17,911 selected
  source values, complete sink ledgers, counter gaps and bounded gateway controls. Retain
  sampling-sensitivity results and explicit limits on installed settings and RF attribution.
  Focused checks, full tests and types, both reviews and local workbook inspection pass.
  Preserve Google reports and live settings. See the
  [qualification](tmp/tasks/sensors/report-counts-2026-11-12/README.md).

- Diagnose CO2 offsets with exact source controls and dated calibration records. All 223
  selected radio packets, including each unit's minimum, match independent CO2-word decoding,
  current codec replay and public values. Recompute P, B North and F with the same matched-hour
  method. Retain P's -103 ppm difference without applying an unsupported correction. August NFC
  records and eight status exchanges do not establish November calibration state or calibration
  history. Mark fresh exposure and reference-comparison work SKIP. Preserve measurements,
  device settings and Google reports. See the
  [diagnosis](tmp/tasks/sensors/co2-offset-2026-11-12/README.md).

- Trace the October 31 soil-moisture changes to the original radio values. All 176 checked live
  packets pass current codec replay and independent moisture-register decoding. All 1,059
  scalar values match the frozen public export. Corrected rain totals 3.825 mm during the
  overlapping event. Record the mixed directions and the next rain inside the 72-hour window.
  Verify local figures. Keep physical attribution and numerical correction blocked on field,
  irrigation, calibration and saved-configuration records. Preserve source values, withheld
  history and Google reports. See the
  [diagnosis](tmp/tasks/sensors/soil-step-2026-11-12/README.md).

- Diagnose PurpleAir A/B disagreement before applying a correction. All 324 checked live
  samples match four public PM2.5 fields exactly. Independent cloud and on-device readings
  retain the disagreement. Five October 17 samples mark channel B downgraded with confidence of
  16 to 18 percent. Record agreement limits across 1,002 paired hourly medians and verify local
  figures. Keep calibration and field-condition work blocked on physical inspection and a
  reference comparison. Preserve both channels and Google reports. The same read supplies a
  live/local uptime-unit control for the existing Priority repair. See the
  [diagnosis](tmp/tasks/sensors/purpleair-channel-agreement-2026-11-12/README.md).

- Recover all three PurpleAir public-data gaps with original source values. Replay 582 retained
  live observations to InfluxDB and add 36 explicitly marked ten-minute cloud averages to both
  sinks. Independent primary and standby reads each match all 14,580 typed field values. Every
  public channel matches all 618 source observations and regains all 58 previously empty hourly
  bins. Preserve original live records and Google reports. All 41 focused tests, both native
  preflights, both guarded replay Jobs and both review axes pass. Keep historical uptime units
  and durable per-sink diagnostics as separate Priority tasks. The original collector
  specification remains unchanged. See the
  [recovery](tmp/tasks/sensors/purpleair-gap-2026-11-11/README.md).

- Verify a complete TEROS22 sensor response through LoRaWAN on B North. Two nonpersistent debug
  queries return sensor identification and a nineteen-byte measurement response. The identified
  sensor is TEROS22 firmware 1.00 at address zero. Its reported -313.2 kPa and 17.4-degree
  temperature pass both checksum checks. Fresh transmit acknowledgements bind both queued
  queries, and the queue is empty after each response. Saved settings, sampling schedules and
  Google reports remain unchanged. Keep saved-setting readback and the scheduled capture repair
  open. See the [remote proof](tmp/tasks/sensors/teros22-lora-probe-2026-11-11/README.md).

## 2026-11-11

- Repair shared matric carriage-return framing and qualify both live API replicas. Each matric
  field matches all 47,133 independent retained observations and every quality flag. Restore
  205 B North rows per field and preserve all 46,928 original observations and aliases. The
  peak-wetting window regains 194 rows and 17 hourly bins, including 159 reported zeros. Rerun
  the 2,950,803-row local analysis with unchanged incomplete-temperature exclusions. Both
  affected 72-hour wetting maxima now reach reported zero kPa. Keep calibration uncertainty and
  the separate field-logger capture blocker. All 163 focused tests, 6,411 main tests, 152
  Dagster tests and both reviews pass, with nine expected main skips. No Google reports change.
  See the [qualification](tmp/tasks/sensors/matric-cr-framing-2026-11-11/README.md).

- Trace incomplete matric temperature to the retained radio payloads. Exact replay of the
  current live codec matches all 798 wetting-window and 23 recent packets. All field separators
  survive, but each logger transmits a fixed ten- or eleven-byte sensor body. Longer potential
  text leaves less room for temperature. Manufacturer documentation makes DATACUT the leading
  configuration candidate. Keep its exact value, receive timing and sensor identity unverified
  until field readback. No device settings, deployment or Google report changes occur. See the
  [decoder review](tmp/tasks/sensors/teros22-decoder-review-2026-11-11/README.md).

- Verify the first natural coordinated CVAT backup through the qualified logging package. The
  22:47 Pacific schedule completes at 22:52:17 with exit zero and no restart. Independent
  exact-version reads verify two private receipts and the 15,350,577-byte encrypted bundle. The
  cloud receipt binds 217 objects. Controller and fresh Prometheus success times match. All
  relevant rules are healthy and no custom backup alert is active. Keep application restore
  separate. See the [natural result](tmp/tasks/storage/cvat-natural-2026-11-11/README.md).

- Confirm the deployed ATMOS API repair across all 16 weather fields and close the API task.
  Each field matches all 120,025 retained raw observations, with all 44,998 framing omissions
  restored and original values unchanged. Per the user's scope correction, do not edit the
  Google Doc reports. No Google Doc or Sheet write occurs during this refresh attempt. Local
  corrected analysis is retained without claiming report completion. See the
  [API verification](tmp/tasks/sensors/atmos-framing-2026-11-11/README.md).

- Repair empty text metadata in warning-strict sensor report analysis. Normalize device, block
  and slope columns before their existing fallback values. Both new regressions and all ten
  reporting tests pass. The exact corrected full-period command processes 2,950,393 rows and
  preserves all 46,287 quality exclusions. Four plot pairs and report tables pass under the
  same warning policy. Type, style and both reviews pass. See the
  [repair record](tmp/tasks/sensors/report-metadata-types-2026-11-11/README.md).

- Qualify the mounted report-readback bundle in its distinct East-only native preflight. The
  original five-minute Job succeeds with exit zero. Independent reads verify all 70,221
  selected names and three exact private proof versions, with denied anonymous access. The
  native worker reads one current report and ten natural older versions and blocks West. Keep
  full-byte readback separate and preserve its original-copy and 71-receipt gates. See the
  [native record](tmp/tasks/storage/report-readback-native-2026-11-11/README.md).

- Repair strict ATMOS decoding for retained escaped CR/LF endings. Preserve complete-field
  validation and malformed-payload rejection. Both API replicas mount the exact reviewed
  immutable package and remain Ready without restarts. All 101 focused tests, 6,382 main tests
  and 152 Dagster tests pass, with nine expected main skips. All 16 corrected weather fields
  match 120,025 independent raw-period observations each at exact numeric equality. Preserve
  all original values and restore 44,998 observations per field. Both reviews have no blockers.
  Report analysis, native charts and the sharing bundle remain in progress. See the
  [decoder and rollout record](tmp/tasks/sensors/atmos-framing-2026-11-11/README.md).

- Recheck the remaining root KaTeX advisory against current upstream releases. The math
  extension still excludes the patched KaTeX line. Four low entries remain and no higher
  findings appear. Mark the supported dependency repair SKIP pending upstream compatibility.
  CLI2 0.24.1 includes the patched core, so its scoped override can leave with a validated
  update. Keep the installed graph unchanged. See the
  [upstream check](tmp/tasks/dev/katex-followup-2026-11-11/README.md).

- Recheck the canonical Sage source without changing it. Its clean checkout remains at 654c32d6
  with Python 3.12 and a README opening status of 0.2.4 while sage.yaml names 0.2.5. Mark the
  cross-repository update SKIP under its unchanged-checkout constraint. Publication remains
  gated on the canonical repository's dependency and release validation. See the
  [source check](tmp/tasks/dev/sage-upstream-followup-2026-11-11/README.md).

- Qualify cold macOS notebook startup under the original 60-second bounds. The empty-cache
  Matplotlib import takes 12.4 seconds. Saved and current notebooks take 16.6 and 14.2 seconds.
  Ten output tables match by bytes. All 28 quality rows and duplicate counts match under the
  existing row-order rule. The historical timeout does not reproduce and its cause remains
  unknown. Preserve shared caches, services and original settings. See the
  [cold-start record](tmp/tasks/dev/cold-font-current-2026-11-11/README.md).

- Resolve seven explicit Mypy diagnostics in the source-selection tests. Add non-null and
  dictionary shape assertions without suppressions or production changes. The original
  five-file type scope and all 30 runtime cases pass with two workers and warnings as errors.
  Scoped Ruff and saved-format checks pass. See the
  [type record](tmp/tasks/dev/source-selection-types-2026-11-11/README.md).

- Classify active queue waits and blocked diagnostics under the all-tasks goal. Mark the live
  checksum audit, future natural CVAT schedule, node-owner shutdown check, retained node
  exclusions and unreproduced local timing diagnosis as SKIP with explicit reasons. Preserve
  required gates, original deadlines, retained evidence and tenant scope. The gateway has both
  Ready replacements. No node administration or workload restart runs. Continue the unblocked
  queue. See the [queue record](tmp/tasks/dev/goal-queue-2026-11-11/README.md).

- Add reusable public sensor export, quality screening, comparison tables, figures, and dual
  reporting paths. Reuse the public client and notebook aggregation functions. Produce the
  October 1 through November 11 Markdown report and native Google Doc with eight linked Sheets
  charts. All 39 focused tests, type and lint checks pass. All 5,838 native daily cells match
  the CLI, including 634 missing cells. Preserve raw snapshots and operational edits. See the
  [workflow](sensors/reporting/README.md) and
  [report evidence](tmp/tasks/sensors/reusable-report-20261111/).

- Qualify the distinct Weather.gov image/module release contracts. The live digest imports only
  the legacy dashboard path. The checked-in digest imports only the sensors path. Both selected
  CLIs start through the shared logging wrapper in credential-free native Jobs. Preserve the
  running collector and image pins. Add an independent native-evidence fixture and regression
  guard that rejects crossed pairs and unknown images. All nine focused tests, three negative
  pairing controls and scoped format and lint checks pass. Both review axes have no blockers.
  Import and CLI proof remain separate from future telemetry or production activation. See the
  [contract record](tmp/tasks/sensors/weather-image-contract-2026-11-11/README.md).

- Verify natural application runs after direct-monitoring diagnostics activation. The first
  Weather.gov run completes at 20:16:59 Pacific and reports 130 records written. Historical
  metrics confirm the first TLS Job completes at 20:01:07. Retained later TLS Pods verify the
  immutable package, certificate checks, zero exits and no restarts. The original TLS Job is no
  longer retained, so its exact template is not reconstructed. Preserve source, schedules,
  credentials and notification policy. Keep weather module reconciliation separate. See the
  [verification](tmp/tasks/k8s/direct-monitoring-natural-2026-11-11/README.md).

- Activate bounded durable diagnostics for five direct monitoring owners. The immutable ZIP
  runs in each original application image and preserves child imports, arguments and working
  directory. Retain 1 MiB per stream, redact named secret values, bound logging helpers and
  forward termination with the original container exit convention. Keep wrapper notifications
  disabled and preserve application policy. All 73 focused checks, 6,361 main tests and 152
  Dagster tests pass, with nine expected skips. Five native controls verify twenty private
  exact-version artifacts. Guarded activation preserves all other fields of the original
  CronJobs. Keep natural TLS/weather checks and weather source/live reconciliation separate.
  See the
  [qualification](tmp/tasks/k8s/direct-monitoring-failure-diagnostics-2026-11-11/README.md).

- Exclude Haosu-15 only from coordinated CVAT backups under the tenant scope decision. Preserve
  the unexplained image download timeout and both native controls. The scoped live update keeps
  every other backup field unchanged. Refresh only this profile and its evidence in the weekly
  review input, preserving existing drift and all review dates. Both reviews, 35 focused checks
  and the full gate pass: 6,352 main tests and 152 Dagster tests, with nine expected skips. No
  current affected tenant blocker requires an Urgent support item. Keep the next natural backup
  verification open. See the
  [placement record](tmp/tasks/storage/cvat-backup-haosu-scope-2026-11-11/README.md).

- Restore durable command diagnostics for the free-space check. A native control proves the
  existing Pod API denial aborts before upload. Enable the qualified command-only mode with two
  immutable helper overlays. A tokenless native failure retains exit 23 and all four private
  artifacts pass independent exact-version readback. All 19 focused checks and the complete
  local gate pass: 6,352 main tests and 152 Dagster tests, with nine expected skips. Preserve
  the threshold, read-only source mount, runtime images, service account, deadline, schedule
  and notification policy. No permission expansion or intentional test notification. See the
  [qualification](tmp/tasks/k8s/free-space-failure-capture-2026-11-11/README.md).

- Remove the `gp-argo.usd.edu` runtime-qualification follow-up from the tenant queue. Node
  administration belongs to cluster support. Keep the Central-only exclusion and recovered
  schedule. Fresh tenant checks find no remaining Central backup blocker, so no Urgent support
  task is needed for this incident. Preserve the retained Pod and evidence. See the
  [scope decision](k8s/monitoring/incidents/2026-11-11-alert-audit-central-recovery.md).

- Verify the first natural Central alert-audit backup after runtime recovery. The unchanged
  schedule starts the 14:21 Pacific Job, which completes at 14:21:22 with exit zero.
  Independent exact-version reads confirm its private 305,110-byte archive and receipt.
  Controller success, fresh metrics, zero active Jobs and absent staleness alert pass. Keep
  node-runtime cleanup separate. See the
  [verification](tmp/tasks/storage/alert-audit-central-natural-2026-11-11/README.md).

- Recover Central alert-audit backups after container-runtime cleanup leaves an expired Job
  blocking the hourly schedule. Add a Central-only node exclusion with a November 18 review.
  Verify the original completed export, run the corrected template and independently read its
  private 304,981-byte replacement archive and receipt. Preserve the original Pod and complete
  expired-Job evidence. Guarded orphan deletion and normal reconciliation clear the active
  reference. Fresh metrics confirm zero active Jobs and no Central stale alert. All 55 focused
  checks pass. Keep schedule, credentials, image, retention and notification policy unchanged.
  Track the next natural run and node cleanup separately. See the
  [recovery](k8s/monitoring/incidents/2026-11-11-alert-audit-central-recovery.md).

- Restore the Studio Alertmanager health check through fresh public readiness and process
  metrics. Require matching complete replica inventories and reject missing, stale, unready or
  malformed data. Preserve explicit HTTP overrides with response validation. All 24 focused
  checks and the full local gate pass, including 6,350 main Python tests and 152 Dagster tests
  with nine expected main skips. Activate one guarded source file. Five natural observations
  pass all checks, and the original confirmation policy clears the failure state. Keep
  configuration, schedules, credentials and state ownership unchanged. See the
  [probe record](tmp/tasks/k8s/alertmanager-health-probe-2026-11-11/README.md).

- Remove all high and moderate findings from the root documentation-tool dependency graph.
  Update Markdownlint and CLI2, align CLI2 with the patched core and regenerate the lockfile
  with the declared npm 12.0.2. Preserve Prettier 3.9.6 and the existing lint configuration.
  Clean installation, dependency-tree checks and all 165 Markdown files pass. The full gate
  passes 6,335 main Python tests and 152 Dagster tests, with nine expected main skips. Retain
  four low package entries from the upstream KaTeX advisory as a separate follow-up. See the
  [dependency record](tmp/tasks/dev/npm-audit-2026-11-11/README.md).

- Classify the short East audit-backup response as a container-runtime log retrieval error.
  Keep its application failure cause unknown. Inspect twelve exact failed templates and eight
  additional stable archive prefixes. Recover no historical diagnostic. Record direct-command
  persistence gaps and a native free-space logger check as separate tasks. Preserve production
  state, failed Jobs, credentials and notifications. See the
  [availability check](tmp/tasks/k8s/missing-failure-evidence-2026-11-11/README.md).

- Review the retained November 11 failure cohort with bounded, safe log projections. All 23
  remaining cohort Jobs have a later schedule success. Preserve DNS, timeout, connection and
  checksum signatures without assigning unsupported causes. Find no archived objects in the
  checked canonical prefixes for twelve missing-Pod Jobs. Record missing evidence and recurring
  CVAT/Kafka probe timeouts as separate follow-ups. Preserve failed Jobs, direct-ODM holds,
  cache, resources and notification policy. See the
  [failure review](tmp/tasks/k8s/retained-failure-review-2026-11-11/README.md).

- Add durable command failure logs to coordinated CVAT backups without a Kubernetes token. Keep
  default resource capture for other harness callers. Verify the mounted package and native
  private log readback before activation. Preserve the deployed producer bytes, image, timeout,
  source protections and notification policy. All 56 focused checks pass. The full gate passes
  6,335 main Python tests and 152 Dagster tests, with nine expected main skips. Both reviews
  have no remaining findings. Activate only the logging fields and verify the other 139
  controller and claim specifications are unchanged. Retain the separate image download timeout
  and next natural-run check. See the
  [logging record](tmp/tasks/storage/cvat-backup-failure-logging-2026-11-11/README.md).

- Restore East coordinated CVAT backup freshness with one guarded exact-template Job. Verify
  the encrypted bundle and both receipt bodies at their exact private East versions. Bind 69
  tables, 26 backend files and 217 cloud objects to the unchanged source interval. Both custom
  backup alerts clear, and all 140 controller and claim specifications remain unchanged.
  Preserve the failed Job and keep its missing historical error unproven. Record durable
  failure logging as a separate task. See the
  [recovery record](tmp/tasks/storage/cvat-east-backup-2026-11-11/README.md).

- Verify the public Alertmanager health route and Studio monitor configuration. Confirm HTTP
  404 at the configured route, three healthy process scrapes and three discovered Alertmanagers
  per Prometheus replica. Preserve the external monitor failure and notification policy. Record
  a tenant-accessible health-probe follow-up. See the
  [verification](tmp/tasks/k8s/alertmanager-route-2026-11-11/README.md).

- Diagnose the November 8 Studio checksum failure before content comparison. Both S3 roots
  return `is a file not a directory`, and neither content report exists. Fresh independent S3
  and native rclone root controls pass. Keep the historical server response unknown and
  preserve media, upload state and archive recovery gates. Record an explicit-directory-root
  repair task. See the [diagnosis](tmp/tasks/storage/checksum-diagnosis-2026-11-11/README.md).

- Audit tenant stack health and alerts without changing production state. All desired
  controller replicas, 125 bound claims and 20 discovered scrape targets pass their checks.
  Retain 43 firing and 12 pending alert series. Identify the failed Studio checksum audit,
  stale East CVAT backups, a terminating gateway Pod and the Alertmanager health route failure.
  Confirm SMTP acceptance for all 17 audited deliveries in the preceding 24 hours. Update
  archive observations and record recovery tasks. See the
  [local audit](tmp/ihv-health-evidence/audit-2026-11-11/README.md).

## 2026-11-06

- Restore both maintained references after the user supplied the local Studio access guide.
  Close the missing-guidance follow-up. The guide stays outside Git. Preserve connection
  safeguards.

- Replace dangling Studio guide links with the verified checkout gap and the required approved
  guidance prerequisite. Track restoration without inventing VPN instructions. Preserve source
  binding, other VPN sessions and strict saved host keys. Link the historical credential review
  to its retained Git revision. Correct CLI ownership validation to distinguish bound command
  callbacks from inline argparse registration. Check parser and handler owners for every
  command. Complete all 25 slices with a separate commit for each slice. The final full gate
  passes 6,347 main Python tests and 152 Dagster tests, with nine expected Python skips. The
  run has no inconclusive results and keeps all tracked inputs unchanged.

- Decode each ATMOS weather response once before selecting its five CSV channels. Preserve
  nulls, sentinel rejection, channel order and exact-key quality. All 48 focused checks pass.
  All 220 collected channel rows match the baseline across 44 payloads. Decoder evaluations
  fall from 215 to 43 for that corpus.

- Remove two redundant PDF constructor retries. The declared pypdf 6.16.1 floor and installed
  7.0.0 both accept `strict=False` and use it as the default. All 48 valid and malformed
  constructor outcomes match the former retry path, including 14 real floor-version `TypeError`
  failures. Preserve per-page Poppler recovery and metadata error handling.

- Bind CLI parsers, handlers and catalog requirements in one inventory across seven ingestion
  command owners. Remove parallel parser and phase registries. Preserve all 20 command help
  texts, defaults, choices and startup paths. All 66 focused checks pass. All 42 parser and
  handler function bodies match the baseline.

- Separate reviewed capture-source verification from SQL coverage aggregation. Bind the source
  reader to one bucket and checked boundary snapshot. Preserve inventory hashes, relocated
  listings, sidecar selection, MRK clocks and same-day decisions. All 22 focused checks pass,
  including eight real SRT and listing guard cases that pass before and after the refactor.

- Share missing-object classification across five CVAT launcher flows. Preserve each caller
  outcome, access-denied failures and missing-version rejection. Include the Storage owner in
  the launcher image and native context. All 57 focused checks pass, including isolated
  projected imports. The full twenty-slice gate passes 6,336 main Python tests and 152 Dagster
  tests, with nine expected skips and no inconclusive results. All tracked inputs stay
  unchanged during the gate.

- Give manual and admitted ODM retries a direct pure Job renderer. Remove their command-module
  dependency and repeated node-exclusion logic. Preserve approval fingerprints and both
  workspace modes. All 120 focused checks pass. All 52 real Job and error comparisons match the
  baseline.

- Separate CVAT review task readiness, stream mask preparation and completion publication.
  Preserve asynchronous recovery, frame and label checks, annotation order and completion
  seals. All 50 focused checks pass, including real packed-array and CVAT codec paths. Retained
  corrupt pixels prevent sealing. Moved task and mask algorithms retain their executable ASTs.

- Give requested native survey tags, header validation and spectral grouping one owner. Share
  it between source extraction and qualification. Preserve MRK checks, image order, auxiliary
  evidence and failure diagnostics. All 94 focused checks pass. All 980 qualification-report
  and error comparisons match the baseline.

- Bind upload-baseline carry inputs in one request and separate read-only receipt planning from
  remote verification, audit backups and insert-only database transactions. Update the
  reconciliation caller and installed nightly package. All 53 focused checks pass, including
  local-change rollback, concurrent identity failure and isolated installed imports.

- Separate capture-map drawing from gallery figure composition and file output. Preserve track
  separation, boundary labels, GPS gaps, file paths and figure cleanup. All nine focused checks
  pass. All 20 PNG byte comparisons match the baseline.

- Share public sensor response types, export fields and strict row validation across the API
  and notebook reader. Preserve pagination, field rejection, quality checks and nanoseconds.
  Repair the reproduced missing quality-module import in the notebook image payload. All 56
  focused checks pass, including isolated imports and real anonymous HTTP boundaries.

- Reconcile Map classification and extraction guides with their current owners. Repair ten
  source links. Correct Mini grouping, destination reuse, typed PostGIS inputs, job lookup and
  the two-sensor definition count. All 42 focused checks pass. Preserve all implementation
  code.

- Give shared boto3 construction and missing-object classification to Storage. Remove Map
  transport coupling across ingestion and Field Capture. Update native image contexts and
  direct callers. Preserve credentials, retries, timeouts and missing-version rejection. All
  198 focused checks pass.

- Consolidate discovery, configuration and execution across all four MCP indexers. Remove the
  duplicate runtime request and entrypoint helper module. Preserve incremental saves, extension
  policy, per-file failures and PDF parent writes. All 57 focused checks pass.

- Build immutable code ConfigMap names and payloads from one read of each source in both CVAT
  deploy scripts. Remove the reproduced source-edit race while preserving stable names, source
  hashes, CronJob objects and deployment policy. All 56 focused checks pass, and both reviews
  have no findings. The full gate passes 6,328 main Python tests and 152 Dagster tests, with
  nine expected Python skips. The run has no inconclusive results and keeps all 3,360 tracked
  inputs unchanged. Pause after ten slices at user request.

- Separate CVAT encryption, regional readback, receipts and retention from local archive
  capture and restore. Share the publication owner between the daily CLI and coordinated
  captures. Include the complete dependency set in both immutable code bundles. Preserve
  source-file commands and all archive and publication algorithms. All 48 focused checks pass
  on unchanged inputs, including restores through all three regional projected commands. Both
  reviews have no findings. The next full checkpoint is due at slice ten.

- Give Redis scalar protocol one direct owner for CVAT recovery and autoscaling. Update the
  native operations context and immutable recovery ConfigMap to carry the shared module.
  Preserve command bytes, parser errors, authentication, deadlines and queue policies. All 70
  focused checks pass on unchanged inputs, including offline imports from both packaged file
  layouts. All 48 behavior comparisons match the baseline. Both reviews have no findings. The
  next full checkpoint is due at slice ten.

- Bind complete sensor events across raw projection, repository transactions and bulk writes.
  Share SQL value order while retaining transaction-time shallow copies for raw payloads and
  references for bulk payloads. Preserve timestamp identity, source precedence and retry order.
  All 71 focused checks pass, including both source orders in isolated PostgreSQL. Match 72 raw
  SQL writes, nine bulk variants and 90 projection errors against the baseline. Both reviews
  have no remaining findings. The next full checkpoint is due at slice ten.

- Reuse prepared image archives across review planning and all five native builders. Bind each
  archive to its image and input hash, then upload it without staging sources again. Preserve
  operator builds, archive ownership, registry reuse, failure receipts and cleanup. All 181
  focused checks pass on unchanged inputs. Preserve all 141 original assertions. Both reviews
  have no findings. The next full checkpoint is due at slice ten.

- Qualify the first five simplify/docs slices with the complete Make gate. All 6,288 main tests
  and 152 Dagster tests pass, with nine expected skips and no inconclusive results. All 3,349
  tracked inputs stay unchanged during the successful run. Preserve the existing Makefile
  assertion after correcting an artifact-directory invocation override. The required formatter
  also normalizes workspace JSONC with identical setting values.

- Correct PDF extraction and parent-selection contracts across four source modules and the MCP
  architecture. Document page placeholders, parser limits, source paths, approximate windows
  and partial JSONL writes. All executable ASTs remain exact. All 29 focused checks pass. Both
  reviews have no findings. The five-slice full checkpoint remains pending.

- Retire the superseded in-tree Sage forwarder, its build and publication artifacts, and its
  exclusive tests. Remove 585 lines across three runtime modules. Promote the integration guide
  and update maintained links. All 117 focused checks pass after staging the owned deletions
  for strict source discovery. Both reviews have no findings. Keep the standalone repository
  unchanged and its base-image update required before publication.

- Separate browser sensor-history transport, aggregation and shared validation. Update chart
  callers and native Node fixtures to use direct owners. Preserve all 29 case bodies, test
  assertions, limits and algorithms. All 30 focused checks and the frontend typecheck/build
  pass with Node 26.7.0 and npm 12.0.2. Both reviews have no findings.

- Give complete set GPS evidence one owner across analysis, metadata and grouped reports. Share
  altitude selection and inferred geometry provenance. Preserve date scope, point order, direct
  altitude preference and source geometry. All 1,296 serialized metadata comparisons match. All
  182 focused cases pass. Both reviews have no findings.

- Bind five media inspection readers in one immutable record across six runtime modules.
  Sorted, unsorted, per-set and selected extractor reports share the same inputs. Preserve
  loader defaults, single-file and batch selection, cache order and output contracts. All 162
  existing focused cases and nine reader/options cases pass. Both reviews have no findings.
  Full validation remains due at slice five and goal completion.

- Set up local validation on the new Mac with Python 3.14.8, Node 26.13.0, and npm 12.0.2.
  Install both Python environments, all three npm projects, native tools, and PSScriptAnalyzer.
  Configure the GIS interpreter, Git hook, and clone identity. The full gate passes 6,287 main
  Python tests and 152 Dagster tests with no failures or inconclusive timeouts. Nine Python
  cases require an isolated PostGIS database or the pinned TiTiler image. Nine JavaScript tests
  pass, with two database cases skipped. Track seven npm audit findings as a priority
  follow-up.

- Keep sorted-metadata classification and fanout tests local by injecting their sidecar
  loaders. Preserve all assertions and production transport behavior. All 42 metadata checks
  pass without an AWS CLI or S3 credentials.

- Use canonical matric decoding and optional source quality flags in the public API and client.
  Both replicas pass live checks. The fresh snapshot restores all 257 baseline true negatives
  and matches the CSV cohort of 1,638 opportunities. Baseline F1 remains 0.37931. Keep
  unknown-unit exclusions, historical checksum limits and frozen runs. The study remains not
  evaluable with 15 positive sensor-days. All 98 focused checks pass. The full gate completes
  with 6,277 main passes, 152 Dagster passes, nine expected skips and ten inconclusive
  timeouts. See the [result](tmp/tasks/sensors/public-matric-permanent-2026-11-06/REPORT.md).

- Record unhandled test timeouts as inconclusive in both pytest runtimes. Keep deadlines,
  expected-timeout assertions and ordinary failures. Preserve JUnit evidence and remove earlier
  body-pass counts after cleanup timeouts. All seven focused checks pass in both runtimes. The
  full gate completes with ten inconclusive checks.

- Separate Mypy caches by runtime and the interpreter selected through `PATH`. Keep all
  maintained sources and native GIS checks. Eight focused checks pass. The full gate completes
  with 6,277 main passes, 152 Dagster passes, nine expected skips and ten inconclusive
  timeouts.

- Close the Map boundary Node timeout diagnostic as unreproduced. Both unchanged geometry cases
  pass within their original 15-second child limit. The cause remains unknown, and the separate
  process-stall task and required full gate remain open.

- Close the final scene-fixture timeouts as unreproduced. All 20 unchanged scene-resource cases
  pass within their original limits. The cause remains unknown; retain failure evidence and the
  separate stack-capture task.

- Reuse the immutable I360 timestamp index across glasses matches. All 221 query results stay
  exact, with 25 index builds instead of 4,080. Complete all 25 slices; the final full gate
  passes 6,249 main and 152 Dagster tests, with nine expected skips.

- Retry owned build-context cleanup once after a late filesystem write. Native and MCP builders
  share the bounded cleanup owner; persistent errors still fail. All 70 focused checks pass
  with original limits and unchanged archive identities.

- Document inferred GPS evidence across summary, spatial and report owners. Explain timestamp
  matching, provenance, nested date scope and altitude policy; all 39 focused cases pass with
  executable code unchanged.

- Run the Dagster RTK catalog guard in its required isolated test route. Its unchanged asset
  test now passes with Dagster 1.13.18; all 17 main RTK cases pass.

- Align exact source-selection tests with approval, preflight, download and transport owners.
  All 30 focused cases pass with unchanged test bodies and deadlines.

- Align local ODM tests with job, process, upload and retry owners. Preserve all 29 test bodies
  and shared source fixtures; all 81 focused cases pass.

- Bind publication retry and registration states directly to their existing owners. Remove two
  private forwarding handlers and retain all five supported states, protocols and policies. All
  50 focused checks and the full checkpoint pass: 6,243 main tests, 10 named skips and 151
  isolated Dagster tests. Retry and registration owner bytes stay unchanged.

## 2026-11-05

- Route per-set unsorted cache reads and writes directly to the existing artifact owner. Remove
  two public forwarding functions while preserving cache identity and schema 26. All 41 focused
  checks pass. Complete cold, warm, malformed, disabled and unavailable cache reports, cache
  paths and JSON bytes match the baseline.

- Move 36 authored semantic launcher and CVAT cases into default test discovery. Split the
  mixed-owner test module across contract, real-media, launcher, Kubernetes, postprocessing,
  mask and model-control owners. Share the existing scoped launcher fixture. All 70 focused
  checks pass; every old case and assertion remains. Default collection retains all 6,217
  existing cases and adds exactly 36. No production code or test limits change.

- Give survey contribution evaluation and ranking one owner. Typed contribution records replace
  the implicit intermediate mapping shape. Keep physical-source discovery separate from
  temporal checks, measured union policy, native selection construction and ranking. All 66
  focused tests pass; twelve complete discovery and measurement records plus a synthetic
  approval plan stay unchanged. Runtime source staging and isolated imports pass.

- Give survey admission and recovery publication one map readback owner. Move bounded catalog
  and rendered-tile proof checks out of the recovery journal and remove its test-only alias.
  All 48 focused checks pass. The staged Dagster source archive imports both callers through
  the canonical function; no image build or deployment runs.

- Concentrate Python parsing and normalized function facts in one owner for maintainability and
  four analysis commands. Preserve command output, path scope, collected errors and the public
  function-record export. All 11 focused tests, five fixed-corpus command comparisons and the
  full checkpoint pass.

- Remove the plaintext sorter report module from the JSON writer inventory. Keep JSON adoption
  checks on the run-output owner. All 29 focused checks and the full checkpoint pass. See the
  [repair record](tmp/tasks/dev/sorter-json-adoption-2026-11-05/verification.json).

- Close the Splat manifest fixture timeout diagnosis as unreproduced. The unchanged case passes
  with its original 30-second bound and two test workers. Its historical cause is unknown. Keep
  the full checkpoint pending. See the
  [diagnostic record](tmp/tasks/dev/splat-build-timeout-2026-11-05/verification.json).

- Use the existing recovery report writer for Studio content and alternate-copy summaries.
  Preserve JSON bytes, stdout, temporary-file modes and missing-parent failures. All 51 focused
  checks pass. Embedded remote programs and byte-verification helpers stay unchanged.

- Use the shared file digest owner in sensor caches and generated notebook receipts. Preserve
  the public analysis entrypoint for saved notebooks. All 64 focused checks pass. Ten CSV
  tables retain exact bytes. All 28 quality rows retain their exact data and duplicate counts.

- Share source-file staging across runtime and MCP image builders. Keep source selection and
  copy behavior, and create directories only when needed. All 162 focused checks and both
  complete archive comparisons pass.

- Concentrate sorter heartbeats and JSON payloads in the existing run output owner. Remove the
  old payload module and long state-forwarding interfaces. All 70 focused checks pass; fifteen
  complete artifacts retain their exact bytes across filesystem and S3 cases.

- Give full and resumable recovery workers one shared deadline, cancellation and bandwidth
  budget. Preserve the final two-minute retention interval. All 82 focused tests and the full
  checkpoint pass: 6,164 main tests and 151 Dagster tests. All 3,330 tracked inputs stay
  unchanged during that checkpoint.

- Refresh the generated failure-logging JSON source after the shared encoder refactor. All 34
  declared assets match their owners, isolated import and 21 focused checks pass, and the
  complete checkpoint passes 6,164 main tests plus 151 Dagster tests. Document local
  regeneration beside the shared helper. No deployment runs. See the
  [package repair](tmp/tasks/dev/failure-package-refresh-2026-11-05/REPORT.md).

- Qualify the unchanged local Dagster restart timeout case. It passes in 2.36 seconds with its
  original ten-second limit. No cause or repair is established. Retain failed full-gate
  evidence and require the complete checkpoint again before slice 10 commits. See the
  [bounded control](tmp/tasks/dev/restart-timeout-2026-11-05/REPORT.md).

- Separate guarded report reads, retained checkpoint proofs and worker orchestration. Package
  the complete source set with explicit ConfigMap paths. All 77 focused tests pass, including
  isolated bundle startup; all fifteen original operation bodies retain their syntax after
  owner qualification. Native recovery preflight remains a separate gate.

- Separate KML hierarchy and feature projection from retained KMZ bytes and resource joins.
  Preserve all 228 features, 55 resources and the complete archive result hash. All 16 focused
  tests, scoped types and archive parity checks pass.

- Use one finite deterministic JSON byte encoder for persisted identities across six ingestion
  modules. Preserve key order, escaping, numeric bytes and non-finite rejection. Delete two
  local encoding wrappers. All 177 focused tests and scoped type checks pass.

- Bind sorted and unsorted Dagster report workflows once for discovery and extraction. Keep
  stable mapping keys, report paths and persistence before gallery publication. All 43 focused
  Dagster tests and scoped type checks pass.

- Trace all 257 missing forecast examples to block P historical-format decoding. Frozen replay
  confirms baseline true negatives, unchanged F1 and exact restoration under the existing
  broader parser. Four bounded live probes confirm the decoder mechanism. Preserve both runs
  and record source-quality repair as a follow-up, including Cc units and checksum limits. All
  23 focused decoder tests and independent evidence checks pass. See the
  [investigation and decision](tmp/tasks/sensors/forecast-257-2026-11-05/REPORT.md).

- Unify physical survey prefix and native-image inventory rules. Separate bounded crawling and
  source review from product admission. All 110 focused tests pass, including traversal
  rejection, complete inventories and the thirty-page limit.

- Give review copy execution typed source groups and one direct owner. Keep approved selection
  and marker checks with request reporting. Preserve copy verification before conditional
  source deletion. All 84 focused tests pass, including staged runtime imports.

- Separate semantic launcher Kubernetes clients, guarded Job writes and status reads from run
  reconciliation. Routes and controls share the ConfigMap-name guard. All 51 focused tests
  pass, including request transport and staged build contexts.

- Separate sensor cache artifacts and detached-worker control from preparation stages. Preserve
  source locks, worker receipts and cache formats. Package both new owners. All 41 focused
  tests pass, including worker survival and isolated payload imports.

- Separate native survey qualification from resumable S3 review. Both review paths use one
  family, clock and MRK policy. All 60 focused tests pass.

- Reconcile public sensor metadata documentation across access, API, export and notebook
  guides. Explain both metadata flags, device coverage, null values and authenticated raw
  access. Regenerate notebook instructions with unchanged executable cells. Documentation
  checks and all 67 focused tests pass. See the
  [validation record](tmp/tasks/sensors/public-metadata-docs-2026-11-05/scope.json).

- Publish eleven approved sensor inventory fields through the public Influx API with
  `include_metadata=true`. Add Python client export support while preserving the default
  four-field response and stable aliases. Match metadata by DevEUI and preserve ConfigMap mount
  paths during inventory lookup. Seventy focused tests, both reviews, 6,139 main tests and all
  151 Dagster tests pass. Two healthy native replicas serve the verified public response. See
  the [public metadata result](tmp/tasks/sensors/public-device-metadata-2026-11-05/README.md).

- Select GDAL's explicit non-raising policy before native ODM imports. Preserve processing
  arguments, idempotent startup, missing-input behavior and pixel output. Reject unexpected
  entrypoint state before processing. Fifty focused tests, both reviews and the complete local
  gate pass. The approved native helper control removes the policy warning, and guarded cleanup
  removes only its successful owned resources. No production rollout runs. See the
  [qualified GDAL record](tmp/tasks/map/odm-gdal-policy-2026-11-04/README.md).

- Qualify the complete original local gate after the bounded execution timeouts. It passes
  6,127 main tests and all 151 isolated Dagster tests, with ten main skips, in 17 minutes and
  36 seconds. Keep all fixture limits, two workers and warning failures. The unchanged launcher
  naming case passes separately. Its instrumented command takes 1.707 seconds, with fake
  Kubernetes calls taking 0.089 to 0.148 seconds each. The historical delay remains
  unreproduced, with no host-stall cause established. See the
  [qualified gate](tmp/tasks/dev/sensor-notebook-gate-2026-11-04/README.md).

- Remove one subshell per placeholder from shared manifest rendering. Keep escaping,
  replacement order, trailing-newline trimming and error behavior. Both Bash routes, forty
  focused checks, both reviews and the complete local gate pass with their original limits. The
  paired 42-value example is 4.53 times faster. No production state changes. See the
  [repair record](tmp/tasks/dev/placeholder-subshells-2026-11-04/README.md).

## 2026-11-04

- Recheck all fifteen retained scratch-attachment warning IDs through tenant-visible evidence.
  Fourteen still fire. One is absent from two alert samples and the source metrics. The claim
  retains its UID, full specification and Bound state. Source scrape and rule evaluation are
  healthy. Preserve the bounded Pod-list access failures and the recovery hold. No consumer
  absence, CSI detachment, alert clearance or live change is claimed. Keep the fourteen firing
  warnings as a follow-up. See the
  [dated recheck](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/recheck-2218/REPORT.md).

- Close the five-second placeholder-rendering timeout diagnosis as unreproduced. All twelve
  unchanged cases pass with two workers and their original bounds. Preserve source bytes,
  assertions, the failed aggregate and its fixture tree. The cause remains unknown. No repair
  or full-gate pass is claimed. Both sensor notebook modes pass in the failed aggregate. Keep
  the complete gate required before GDAL completion. See the
  [diagnosis](tmp/tasks/dev/splat-placeholder-timeout-2026-11-04/README.md).

- Verify the repaired JupyterHub schedule through its next natural restart. The 7 PM Pacific
  Job succeeds at 7:07 PM. The new Hub Pod is Ready with zero restarts and the original Bound
  claim retains its full specification. Fresh monitoring data matches the Job completion time.
  The stale-success alert clears and its rule remains healthy. No manual restart, runtime patch
  or failed-history deletion runs. See the
  [natural restart record](tmp/tasks/notebooks/hub-natural-restart-2026-11-04/README.md).

- Close the bounded MCP publication timing diagnosis as unreproduced. Both unchanged budget
  cases pass with two workers and their original deadlines after the aggregate times out in the
  two-chunk case. Preserve source bytes, assertions, failed receipts and fixture artifacts. The
  cause remains unknown. No repair or full-gate pass is claimed. See the
  [diagnosis](tmp/tasks/dev/mcp-publication-timing-2026-11-04/README.md).

- Investigate solar-linked temperature differences across eight EM500-CO2 sensors using 5,351
  paired half-hour bins and primary manufacturer sources. Solar fits reduce held-out
  disagreement with ATMOS by 15.6–50.5% against constant-offset fits. Preserve the distinction
  between cross-block agreement and actual air-temperature accuracy. Independent pairing,
  date-split and arithmetic checks pass. Keep field-reference calibration as a separate task.
  No live data, device, dashboard or replay setting changes. See the
  [assessment](sensors/SOLAR_TEMPERATURE.md) and
  [local evidence](tmp/tasks/sensors/solar-temperature-2026-11-04/verification.json).

- Qualify the recovered ATMOS 41 timestamp with the user's accepted estimate policy. Save
  November 1, 06:33:09 UTC as a labeled estimate of first radio reception, based on eleven
  neighboring controls. Preserve the unknown exact measurement time, source hashes and original
  exports. Keep the capture time separate. No canonical import or live change runs. See the
  [timestamp record](tmp/tasks/sensors/recovered-timestamp-2026-11-04/REPORT.md).

- Scan 703,488 retained gateway archive rows from August 21 through November 4. Verify nine
  distinct CRC-pass/MIC-fail cases across six radios, including five older cases. Resolve one
  control-window edge case with a separate check. Preserve unknown-session and unreadable-row
  exclusions, original frames and cause uncertainty. No live state changes. See the
  [scan record](tmp/tasks/sensors/crc-mic-scan-2026-11-04/REPORT.md).

- Recover one authenticated ATMOS 41 observation from five retained gateway frames. Save 16
  weather fields and battery voltage in private JSON and CSV files. All 143 nearby MIC controls
  and 11 decrypt and decoder controls pass. Four candidates fail MIC checks. InfluxDB and the
  sensor database contain nearby counters but no recovered counter. Keep the unknown
  measurement time explicit. No canonical import or live state change. See the
  [recovery record](tmp/tasks/sensors/gateway-frame-recovery-2026-11-04/REPORT.md).

- Investigate evidence beyond weak-signal packet loss using 168,857 gateway receptions and
  114,254 application uplinks from October 21 through November 4. Find five CRC-valid
  known-address frames without application counterparts. Correlate the strong-signal case with
  a 96-second arrival stall, buffered frames and three downlink timing errors. Preserve the
  unresolved component and MIC-validation limits. Keep a recurrence follow-up. No radio or
  service configuration changes. See the
  [investigation](tmp/tasks/sensors/rf-loss-attribution-2026-11-04/REPORT.md).

- Reconcile all 22 original scratch attachment alert IDs within tenant permissions. Fifteen
  still fire, and seven are absent from current alerts and source metrics. Preserve the Bound
  recovery claim, original UID and volume binding. Record no Pod consumer and healthy metric
  evaluation. Keep the 15 warnings as a separate follow-up. No CSI recovery, detachment,
  cleanup or alert clearance is claimed. See the
  [reconciliation](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/REPORT.md).

## 2026-11-03

- Repair 84 migrated node-review evidence references across 46 registry records. Point five old
  paths to the retained local evidence files. Preserve their complete hashes, every other
  registry field and all 48 rendered target files. All 14 registry tests and both reviews pass.
  No live ConfigMap, exclusion, profile or review-date change runs. The full node review stays
  open. See the [repair record](tmp/tasks/k8s/node-evidence-paths-2026-11-03/README.md).

- Repair the live JupyterHub restart import and add only ReplicaSet-list and Pod-log-read
  permissions to its namespace Role. Apply the approved patches with identity and state guards.
  The native control passes import and diagnostic capture checks using the production images
  and service account. Preserve the original healthy Hub Pod, zero restarts and Bound claim.
  Remove only the successful control Job after saving evidence. All 29 focused tests, the full
  local gate and both reviews pass. Keep natural scheduled restart and alert recovery as a
  separate observation task. See the
  [repair record](tmp/tasks/notebooks/hub-restart-repair-2026-11-03/README.md).

- Qualify the unchanged local gate after two shell-fixture timeouts. Both cases pass their
  bounded two-worker rerun with the original deadlines. The full gate passes 6,116 main tests
  and 151 Dagster tests, with ten existing main skips. Preserve warning failures and all
  original deadlines. The historical cause remains unknown. Keep the separate slow-child stack
  investigation open. See the
  [diagnostic record](tmp/tasks/dev/host-stall-capture-2026-11-03/README.md).

- Document Gemini connector limits and ChatGPT custom MCP setup. Separate the current API-key
  server from the required OAuth setup. Explain where OAuth credentials must come from and
  identify Gemini Enterprise's additional Streamable HTTP requirement.

- Recover Kafka broker 1 on its original claim. Verify three Ready brokers, caught-up metadata,
  and all 568 partitions across 393 topics with three in-sync replicas. Verify no offline
  partition or Kafka StatefulSet alert. Apply the approved workload node exclusion under
  OnDelete without replacing any current Pod. Preserve healthy-member identities, restart
  counts, claims, resources and probe deadlines. An earlier raw DELETE check caused an
  unintended broker replacement before approval. Disclose and retain that event separately from
  the approved placement change. See the
  [recovery record](tmp/tasks/sensors/kafka-broker-1-2026-11-03/README.md).

- Document LLM client access to the IHV MCP server. Add the SSE endpoint, API-key headers,
  Claude Code configuration, a Python connection check, tool usage, and connection guidance.
  Separate the authenticated check from the local smoke helper, which sends no API key.

- Qualify the unchanged full local gate after intermittent shell-fixture timeouts. All 6,113
  main tests and 151 Dagster tests pass, with ten existing main skips. Keep two workers,
  warning failures and all original deadlines. A separate fresh-process observer reproduces a
  local execution stall. Its platform cause remains unknown. Retain that follow-up and the
  [receipts](tmp/tasks/dev/stack-gate-timeouts-2026-11-03/assessment-host-stalls.json).

- Record five stack-health follow-ups in priority order. Start Kafka broker 1 recovery. Keep
  separate acceptance checks for archive delivery, Jupyter restart, node reviews and
  scratch-volume attachment alerts. Preserve data, healthy services and existing limits. See
  the [health report](tmp/ihv-health-evidence/stack-2026-11-03/REPORT.md).

- Repair the alert backup image recipe from pipeline 90775. Update the Python pin to 3.14.10
  and select Expat 2.10 explicitly. The pinned PostGIS base contains Expat 2.8.3, which fails
  Python's current dependency constraint. Preserve the base digest and other package pins.
  Native build, publication and registry digest readback pass. The local gate passes 6,112 main
  cases and all 151 Dagster cases, with ten existing main skips. The unrelated uploader timeout
  does not recur under its unchanged deadline. Its historical cause remains unknown. See the
  [repair record](tmp/tasks/dev/pipeline-90775/README.md).

## 2026-11-02

- Qualify the full repository gate in 6 minutes 57 seconds. The main Python suite passes 6,112
  cases with ten existing skips. All 151 isolated Dagster cases pass. Keep both complete
  suites, warning failures, two workers and the original time limits. Repair whitespace in the
  changelog and Map TODO. Runtime source inputs remain unchanged during the run. Image
  activation and native source qualification remain separate. See the
  [qualification](tmp/tasks/dev/repository-gate-throughput-2026-11-01/retry-2026-11-02/verification.json).

## 2026-11-01

- Verify three more historical Big 4 products: September 25, August 4 and July 8. The verified
  total is now 37. August 4 covers about 98.00% and completes eight declared fields. Keep its
  partial label. The other two products cover their full route boundaries. Native identities,
  public object reads and both vegetation tiles pass. Preserve all 221 original catalog
  records, 44 boundaries and 25 previous Big objects. Absolute positional accuracy remains
  unverified. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261101/verified-35-37/README.md).

- Verify June 17 Big 4 and August 4 Big 2 as the next two historical public products, for 34 in
  total. Big 4 covers its full route boundary. Big 2 covers about 81.10% and completes six
  declared fields. Its public catalog entry retains the partial label. Native identities,
  object reads and both vegetation tiles pass. Preserve all original catalog records,
  boundaries and previous Big objects. Individual browser interaction was not repeated.
  Absolute positional accuracy remains unverified. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261101/thirty-third-fourth-publications/README.md).

- Complete native qualification of the March 26 companion flight. Checked headers increase from
  456 to all 2,260 images, with an unchanged inventory digest and 452 complete image families.
  The active companion scheduler retains its prior native and scheduled worker proofs. Preserve
  ordinary review, source caps and quality holds. Product processing and map publication remain
  separate. See the
  [progress record](tmp/tasks/map/march26-companion-review-2026-10-31/progress-20261101/README.md).

- Verify 23 more historical Big publications, for 32 public products in total. Native Job
  identities, public catalog entries, object reads and both vegetation tiles pass. The two
  October 31 additions also pass browser controls. The 21 November 1 products pass public tile
  checks without repeated browser interaction. Preserve all 221 original catalog records, 44
  boundaries and 25 previous Big objects. July 20 Big 4 passes unchanged bounded replay after
  tile timeouts. Their cause remains unknown. Absolute positional accuracy remains unverified.
  See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261101/batch-publications/README.md).

## 2026-10-31

- Verify the delay controls on the completed June 1 Big 1 survey. All 2,240 spectral images
  pass the nadir review. The actual processor runs the geometry guard before meshing and uses
  the 3D-model skip option. Published receipts retain the passing guard and both stage
  benchmarks. The process container finishes in 122 minutes 6 seconds. We make no speed claim.
  Any later speed claim needs a matched comparison. See the
  [native qualification](tmp/tasks/map/nadir-delay-controls-2026-10-31/README.md).

- Activate the qualified companion scheduling image on both Dagster services and the run
  launcher. All 6,211 tests, twenty native controls and both reviews pass, with ten existing
  skips. The first scheduled run succeeds and matches all fifteen runtime source files.
  Preserve all 31 admission references and hashes, nine completed products, operator holds, 221
  original catalog records, 44 boundaries and 25 previous Big objects. The ordinary cursor
  advances. Native progress on the March 26 companion remains open. See the
  [activation checkpoint](tmp/tasks/map/march26-companion-review-2026-10-31/verification.json).

- Verify July 20 Big 3 as the ninth historical map product. Its raster covers about 66.02% of
  the route boundary and passes the coverage threshold for block Q. Both vegetation views
  render with the partial label. Preserve all original catalog records, boundaries and previous
  Big rasters. Absolute positional accuracy remains unverified. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/ninth-publication/README.md).

- Verify August 17 Big 2 as the eighth historical map product. Its raster covers more than
  99.999% of the route boundary. All ten declared fields pass the coverage threshold. Both
  vegetation views render in the public map. Preserve all 221 original catalog records, 44
  boundaries and 25 previous Big objects. Close the tile timeout diagnosis as unreproduced
  after unchanged passing checks within the original limits. Its cause remains unknown.
  Absolute positional accuracy remains unverified. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/eighth-publication/README.md).

- Add bounded priority for unfinished companion captures on known survey dates. Alternate
  companion and multipart-layout turns while keeping ordinary source review moving. Preserve
  the 16-source cap, retry delays, native checks and same-day processing holds. All 6,211 tests
  and both source reviews pass, with ten existing skips. Native image qualification, activation
  and live companion progress remain pending. See the
  [task record](tmp/tasks/map/march26-companion-review-2026-10-31/verification.json).

- Activate the qualified source-layout priority image on both Dagster services and the run
  launcher. The first scheduled run succeeds. March 26 layout checks advance from 1,200 to all
  2,064 multipart images with an unchanged inventory digest. A following worker matches all
  fourteen source files. Preserve the same schedule, operator holds, 31 admission references
  and hashes, 221 original catalog records, 44 boundaries and 25 previous Big objects. See the
  [activation checkpoint](tmp/tasks/map/survey-source-layout-priority-2026-10-31/verification.json).

- Qualify a rotating priority slot for unfinished survey-source layouts. Keep the ordinary
  cursor moving, the 16-source cap, retry delays and existing source checks. All 6,203 tests,
  both source reviews and twelve native controls pass, with ten existing skips. Activation and
  live source-progress checks remain pending. See the
  [qualification record](tmp/tasks/map/survey-source-layout-priority-2026-10-31/verification.json).

- Verify June 17 Big 3 as the seventh historical map product. Its raster covers about 84.31% of
  the route boundary and passes the coverage threshold for block Q. Both vegetation views
  render with the partial label. Preserve all 221 original catalog records, 44 boundaries and
  25 previous Big objects. Absolute positional accuracy remains unverified. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/seventh-publication/README.md).

- Verify the first scheduled run of the qualified journal checkpoint image. The actual run Pod
  matches all thirteen source files and completes successfully without a restart. Preserve all
  31 admission references and hashes, existing completions, operator holds, 221 original
  catalog records, 44 boundaries and 25 previous Big objects. The wider historical backfill
  remains open. See the
  [native run checkpoint](tmp/tasks/map/survey-journal-checkpoints-2026-10-31/natural-run-verification.json).

- Verify June 1 and June 29 Big 1 as the fifth and sixth historical map products. Each raster
  covers more than 99.999% of its route boundary. Both vegetation views render in the public
  map. Preserve all 221 original catalog records, 44 boundaries and 25 previous Big rasters.
  Close the June 29 tile timeout diagnosis as unreproduced after unchanged passing checks
  within the original limits. Its cause remains unknown. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/fifth-sixth-publications/README.md).

- Activate the qualified Dagster checkpoint image on its two services and run launcher. Change
  only three image fields. Native readback verifies the loaded image, exact source, West
  scratch claim and three-processor cap. Restore the same running survey schedule. The next
  natural run remains pending. See the
  [activation record](tmp/tasks/map/survey-journal-checkpoints-2026-10-31/rollout-result.json).

- Qualify survey-journal checkpoints that skip unchanged product writes. Preserve immediate
  writes for product changes, errors and new discovery state. Repair Finder metadata filtering
  in the separate Dagster image archive. All 6,198 tests, both source reviews and seven native
  controls pass, with ten existing skips. Production activation remains pending. See the
  [qualification record](tmp/tasks/map/survey-journal-checkpoints-2026-10-31/verification.json).

- Verify July 20 Big 1 as the fourth historical survey publication. Its raster covers about
  99.999% of the route boundary. All 476 shots reconstruct in one component. Both vegetation
  views render in the public map. Preserve all 221 original catalog records, 44 boundaries and
  25 previous Big rasters. Absolute positional accuracy remains unverified. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/fourth-publication/README.md).

- Qualify the full repository gate with its original time limits. All 6,039 shared tests and
  151 isolated Dagster tests pass, with ten existing skips. Update the four closed timeout
  diagnoses to show that their separate required gate now passes. Their historical causes
  remain unknown. See the
  [gate receipt](tmp/tasks/dev/image-context-metadata-2026-10-30/full-gate-r7-receipt.json).

- Repair public STAC navigation behind the HTTPS proxy. Keep the `/stac` path and trusted
  forwarding headers. Native proxy controls, the full repository gate and public navigation
  checks pass. Change only the frontend image and API path setting. Preserve authentication,
  database settings and catalog records. See the
  [repair record](tmp/tasks/map/stac-proxy-links-2026-10-31/verification.json).

- Remove the unused frontend shadcn CLI and 211 tooling packages. Keep the licensed stylesheet
  and compiled CSS bytes. The dependency audit has zero findings. The required repository gate,
  native image checks and guarded public rollout pass. See the
  [qualification record](tmp/tasks/map/frontend-stylesheet-dependency-2026-10-30/verification.json).

- Exclude Finder metadata from canonical runtime image archives. Keep AppleDouble filtering,
  real build sources and meaningful input digests. All 63 affected checks, the existing archive
  check and the required repository gate pass. Both source reviews pass. See the
  [repair evidence](tmp/tasks/dev/image-context-metadata-2026-10-30/verification.json).

- Close the Splat upload-test timeout diagnosis as unreproduced. The unchanged case passes in
  1.08 seconds with its original 15-second limit. The historical cause remains unknown. Retain
  failed receipts. The separate required full repository gate stays pending. See the
  [diagnosis](tmp/tasks/dev/splat-upload-timeout-2026-10-31/verification.json).

- Close the local bisync-test timeout diagnosis as unreproduced. The unchanged case passes in
  1.46 seconds with its original 30-second limit. The historical cause remains unknown. Retain
  failed receipts. The separate required full repository gate stays pending. See the
  [diagnosis](tmp/tasks/dev/bisync-timeout-2026-10-31/verification.json).

- Close the local restart-test timeout diagnosis as unreproduced. The unchanged case passes in
  0.55 seconds with its original 10-second limit. The historical cause remains unknown. Retain
  failed receipts. The separate required full repository gate stays pending. See the
  [diagnosis](tmp/tasks/dev/restart-manifest-timeout-2026-10-31/verification.json).

- Close the PostgreSQL initialization timeout diagnosis as unreproduced. The unchanged case
  passes in 4.18 seconds with its original 30-second limit. The historical cause remains
  unknown. Retain failed receipts. The separate required full repository gate stays pending.
  See the [diagnosis](tmp/tasks/dev/postgres-initdb-timeout-2026-10-31/verification.json).

- Update the map guide for the existing public sensor-history panel. Verify the live controls,
  anonymous history query and rendered chart. Document UTC windows, intervals, statistics,
  aliases, gaps and partial results. Keep named sensor links and reading overlays planned.

- Verify the first three historical Big publications through native COG checks, catalog
  readback and separate layers in the public map. June 8 Big 4 covers its full route boundary.
  August 11 Big 2 completes block M, and September 11 Big 3 completes block Q. Both partial
  products retain their partial labels. Preserve all 221 original catalog records, 44
  boundaries and 25 previous Big rasters. The remaining backfill stays open. See the
  [publication checkpoint](tmp/tasks/map/big-history-pipeline-2026-10-29/progress-20261031/checkpoint/README.md).

- Complete the June 8 Big 2 metadata retry through the existing node-local path. The pinned
  replacement Job succeeds with 3,728 selected images. Both containers exit zero with no
  restarts. Metadata runs for 8 minutes 47 seconds. Preserve the failed Job and original cache.
  Processor handoff remains pending under the three-processor cap. See the
  [metadata result](tmp/tasks/map/big-metadata-failure-2026-10-30/metadata-success.json).

## 2026-10-30

- Admit a distinct June 8 Big 2 metadata retry after node failure. Both reviews and the exact
  native preflight pass. Verify all 3,728 prepared images, preserve the original failed Job and
  cache, and avoid its failed node. Use the existing isolated retry path. Metadata success and
  the capacity-guarded processor handoff remain open. See the
  [retry record](tmp/tasks/map/big-metadata-failure-2026-10-30/README.md).

- Isolate the invalid Git fixture from a parent checkout when tests use project-local temporary
  paths. Preserve the source-discovery failure check. All three source tests pass. Production
  Git discovery is unchanged.

- Extend the stylesheet import inventory test to include nested CSS files. The new vendor
  directory stays covered by the same completeness check. All seven interaction tests pass.
  Production styles are unchanged.

- Fix the East Dagster backup test when temporary paths are inside the project `tmp/`
  directory. Rewrite script scratch paths before inserting fixture paths. Both source-race
  cases pass; production backup behavior is unchanged.

- Add the Splat reconstruction architecture guide. Describe scene identity, COLMAP, CPU/GPU
  stages, Nerfstudio datasets, checkpoints, and durable outputs. Extract design from the README
  and preserve setup examples and commands. Link the root overview. Record the existing Pacific
  workspace default as a West qualification step before the held scene trial.

- Add the MCP retrieval architecture guide. Separate batch indexing from request-time
  retrieval. Describe source selection, extraction, chunking, embeddings, Qdrant, ranking, and
  authenticated search/fetch. Extract design from the MCP README, preserve its commands, and
  link the root overview.

- Add the storage architecture guide. Describe copy authority, local/S3/CephFS flows, writer
  coordination, regional copies, and recovery boundaries. Extract design from the storage
  README and link the root overview. Preserve all runbook commands and existing recovery holds.

- Activate the qualified Big worker and restore the survey schedule. The first natural run
  succeeds with the new image and submits 30 metadata Jobs. Preserve scoped database
  credentials, per-product quality gates and the three-processor cap. Full metadata results and
  publication remain open. See the
  [activation record](tmp/tasks/map/big-preparation-policy-2026-10-30/rollout/README.md).

- Complete the final two Big input retries. All 31 initial inputs are prepared. Both reviews
  and native preflights pass. Retain the original failed Jobs and verify both retry histories.
  Metadata, orthomosaic processing and publication remain open. See the
  [retry record](tmp/tasks/map/big-failed-input-recovery-2026-10-30/README.md).

- Harden public access while preserving member command access and application login rules.
  Retire the shared raw Influx token and route. Deploy sanitized public notebook exports. Limit
  notebook mounts to public subpaths, excluding CVAT keys, private tasks, and recovery data.
  Guard public raster inputs without S3 credentials. Restrict private control ports. Give
  Dagster a separate runtime database role. Initialize Coder privately before public ingress.
  Promote the existing CVAT owner, rotate its exposed signing key, and revoke the shared
  provider write token. Protect local credential files and setup arguments. Disable
  protected-branch force-push. Verify 6,033 canonical Python cases, with 10 skips, plus all 151
  isolated Dagster cases and native runtime checks. Record account and CI limits in
  [the audit report](tmp/tasks/security/access-hardening-2026-10-30/REPORT.md).

- Preserve selected Big input caches and separate transfer budgets from processor tiers. Add
  per-Pod fragment retention, small metadata reservations and a three-processor admission cap.
  Compose raw metadata before encoding large local retry scripts. All 6,144 tests and isolated
  native controls pass, with eight existing skips. Real metadata qualification and production
  activation remain open. See the
  [qualification record](tmp/tasks/map/big-preparation-policy-2026-10-30/README.md).

- Add standalone sensor, ingestion, and vision architecture guides. Extract design from
  operational guides and move Map processing/orchestration ownership into ingestion. Keep
  catalog, serving, and application design with Map. Move architecture command examples into
  operator guides and add storage, MCP, and Splat architecture tasks. Formatting, Markdown
  lint, 393 local links, command preservation, and both reviews pass.

- Complete the Big download canary and eleven cache-preserving replacements at 250m CPU and 1
  GiB each. Both reviews and all eleven native preflights pass. All eleven replacement Jobs
  succeed, preparing 29 of 31 inputs. Retain original Jobs, specifications and UID histories.
  Two failed inputs, metadata qualification and worker activation remain open. See the
  [recovery record](tmp/tasks/map/big-bulk-download-recovery-2026-10-30/README.md).

- Separate active YOLO methods from dated experiment records. Add generic seed-import and
  export commands with explicit source, storage, naming and label contracts. Keep trial tasks,
  fixed-source assets, results and limits in [yolo/TRIALS.md](yolo/TRIALS.md). All 22 focused
  seed/runtime checks pass. Shell examples parse, local links resolve, and documentation checks
  pass. No runtime or dataset state changes.

- Start one reviewed Big download canary with cache-safe replay and a 250m CPU / 1 GiB budget.
  Remove the workspace reset caught before activation. Revised native controls preserve cached
  inode and timestamp identities through partial and complete retries. Both reviews and the
  native preflight pass. The live init preserves four interrupted fragments and starts the
  transfer. Keep the old Job, UID history and survey pause. Wider recovery remains open. See
  the [canary record](tmp/tasks/map/big-transfer-resume-2026-10-30/README.md).

- Check the reported Git pull failure with one unchanged bounded command. It succeeds without
  changing commits or files. Concurrent VS Code fetch and pull operations suggest a temporary
  fetch-state race. No persistent branch configuration defect is found or repair claimed. See
  the [diagnostic record](tmp/tasks/dev/git-fetch-race-2026-10-30/README.md).

- Add generic SAM3 startup diagnostics to the YOLO README. Explain Pod inspection, scheduler
  events, event watching, container logs and rollout timeouts. Capture events while Pending
  before they expire.

- Qualify bounded delivery for large standalone ODM metadata scripts. Reuse the existing script
  helper and preserve metadata content. Eleven admitted Big plans exceed Linux's
  single-argument bound. The regression, all 35 focused checks, both reviews and the full gate
  pass. The published image executes a 256,003-byte script in its native control. Worker
  rollout and resource recovery remain pending. See the
  [qualification record](tmp/tasks/map/big-transfer-resume-2026-10-30/metadata-qualification.json).

- Activate Better Auth 1.7.14 after the bounded legacy account migration. The guarded rollout
  preserves every account and user value, the public key and existing rate limits. Schema,
  public session, JWKS and readiness checks pass. All 12 native controls, both source reviews,
  both activation reviews and the full repository gate pass. See the
  [activation record](tmp/tasks/map/auth-1-7-14-migration-2026-10-29/README.md).

- Diagnose the reported CVAT SAM3 Pending Pod as a recovered scheduling delay. The same Pod
  waits 66 minutes 50 seconds for node assignment, then becomes ready in 6 minutes 17 seconds.
  The unchanged active-SAM3 health check passes with zero SAM3 restarts. Earlier scheduler
  messages are unavailable, so the exact capacity or placement blocker remains unknown. No
  deployment or scale change runs. See the
  [investigation](tmp/tasks/yolo/sam3-pending-2026-10-30/README.md).

- Pass the full repository gate with all original test scopes, assertions and deadlines. Lint,
  build and 6,114 Python cases pass, with eight existing skips. Preserve the earlier failed
  receipts. The historical standalone import timeout remains unreproduced and its cause remains
  unknown. See the [gate record](tmp/tasks/dev/repository-test-gate-2026-10-30/README.md).

- Restore Big preparation admission through a reviewed pause of twelve excess transfers. Keep
  three active and preserve downloaded files. The same Dagster account then admits the native
  cache control. All four filesystem controls and the pinned rclone replay pass. Cache movement
  and replacement Jobs remain pending. See the
  [pause record](tmp/tasks/map/big-transfer-resume-2026-10-30/README.md).

- Prepare the guarded legacy Better Auth migration and publish its immutable image. Preserve
  account values while replacing the obsolete issuer constraints. All 12 native controls pass
  for fresh and legacy schemas, verified signup, existing sign-in, sessions and signed JWTs.
  Both source reviews pass. The repository test gate and production activation remain open. See
  the [preparation record](tmp/tasks/map/auth-1-7-14-migration-2026-10-29/README.md).

## 2026-10-29

- Close the historical WebDAV journal-read diagnostic as unreproduced. One unchanged bounded
  request returns the complete 66,774,595-byte journal as valid JSON in 2.13 seconds. Keep the
  original failed receipts and direct compressed PVC read. The cause remains unknown. No
  transport change or repair is claimed. See the
  [read record](tmp/tasks/map/webdav-journal-2026-10-29/README.md).

- Restore the 31 Big preparation Jobs through the qualified West scratch volume. Replace the
  stale Pacific default in the shared download, metadata and diagnostics contract. All 31
  replacement containers start. The next natural Dagster run succeeds with the new worker.
  Preserve the old claim, suspended Jobs, immutable plans and all previous catalog and raster
  records. All 87 focused controls, native checks, both reviews and 6,113 aggregate cases pass,
  with eight existing skips. Orthomosaic regeneration remains in progress. See the
  [recovery record](tmp/tasks/map/big-history-pipeline-2026-10-29/scratch-recovery/README.md).

- Deploy the qualified frontend dependency image `1dab4547` through an image-only update.
  Native Nginx checks and the anonymous browser pass. The public map retains 94 imagery layers,
  44 boundaries and 41 sensors. Hold the auth image after its read-only native check finds a
  legacy account constraint that requires migration. Preserve the active broker and database.
  See the
  [runtime receipt](tmp/tasks/map/frontend-dependency-audit-2026-10-29/frontend-runtime-verification.json).

- Qualify bounded Map dependency updates in both client and authentication packages. Clear all
  critical and high advisories. The frontend retains three low advisories in its shadcn tooling
  chain. The authentication service has none. The 56 focused checks, synthetic SMTP controls,
  production build and 6,112 aggregate cases pass, with eight existing skips. Runtime image
  publication and rollout remain pending. See the
  [repair record](tmp/tasks/map/frontend-dependency-audit-2026-10-29/README.md).

- Activate versioned Big survey processing in the existing ten-minute Dagster schedule. Deploy
  both qualified images and admit 31 historical products. The first natural run submits all 31
  input-preparation Jobs without admission errors. Preserve all 221 original catalog records,
  44 boundaries, 25 prior Big raster objects and both recovery files. Keep historical
  regeneration and broader source discovery in progress. See the
  [activation record](tmp/tasks/map/big-history-pipeline-2026-10-29/activation/README.md).

- Keep both June22Big2 captures in the maintained processing hold until their quality review
  clears. Source-prefix moves, inventory refreshes and processing revisions retain the hold.
  Preserve the independent Big1 capture and historical approval. All 83 focused controls, both
  reviews, the native image and 6,112 aggregate cases pass, with eight existing skips. See the
  [guard record](tmp/tasks/map/big-history-pipeline-2026-10-29/slice-3/README.md).

- Add resumable native source qualification and same-day Big discovery to the serialized
  Dagster worker under an explicit activation policy. Preserve separate physical lineage,
  immutable product versions, prior COGs and the historical approval file. Require measured
  field coverage and a visible map tile before completion. Label new survey revisions and
  partial routes in the map. Verify full multipart source digests, hold possible repeat
  flights, and resume admissions across an interrupted journal write. Production activation and
  historical regeneration remain pending.

- Replace the root architecture script inventory with a system overview, component boundaries,
  data flows, integrated software, development dependencies, and related GitLab repositories.
  Keep Map-specific architecture in its existing guide. Add the overview to README navigation.

- Add immutable versions for Big-area plans from qualified same-day image families. Reuse the
  native approval gate for one or several physical captures. Bind source selections, boundary
  geometry and processing revisions to separate product IDs and object prefixes. Preserve prior
  versions and physical lineage. Automatic discovery and backfill activation remain in
  progress.

- Record user acceptance of the September 25 Big 2 output, including its observed canopy
  texture and blending artifacts. Retain the original visual observations and published raster.
  See the [acceptance record](tmp/tasks/map/big-2-acceptance-2026-10-29/README.md).

- Verify all four September 25 Big areas as separate public map layers. The automatic recovery
  handoff completed publication and catalog registration from the existing COGs. Native
  preservation, anonymous STAC and real browser NDVI/NDRE checks pass. Preserve all 217 prior
  datasets, 44 boundaries, private source identities and historical approval bytes. See the
  [handoff record](tmp/tasks/map/recovery-catalog-handoff-2026-10-28/README.md).

## 2026-10-28

- Add and activate an approved recovery-publication queue in the serialized direct-ODM worker.
  Resume verified COGs through leased multipart promotion, ordinary publication checks and
  catalog registration. Preserve copied parts, source lineage and independent product progress.
  All 55 focused checks and 6,037 pytest cases pass, plus lint, type checks and the frontend
  build. Native image activation and source controls pass. See the
  [handoff record](tmp/tasks/map/recovery-catalog-handoff-2026-10-28/README.md).

- Activate the public sensor-history frontend at immutable image `77efdf99`. The native build,
  guarded image-only rollout and real public chart checks pass. The live panel renders 1,370
  observations without credentials. Existing imagery and deployment settings remain unchanged.
  Record the missing survey-area publication handoff as a separate priority task. See the
  [rollout record](tmp/tasks/map/frontend-chart-rollout-2026-10-28/).

- Repair the initial map viewport for an empty imagery catalog. Preserve coordinate pairs
  through Polygon and MultiPolygon nesting by reusing the boundary geometry owner. Keep catalog
  bounds preferred and reject empty geometry. Focused checks, the production build and native
  empty-catalog browser controls pass.

- Add a public sensor-history panel with lazy Apache ECharts line rendering. Reuse the bounded
  reader and aggregation owner. Compare up to eight public aliases with verified units, UTC
  windows, stable colors and explicit gaps. Keep partial-history and source-time summaries
  visible. Cancel superseded requests and release chart resources on close. Preserve the
  JavaScript size limit and strict content security policy. All 30 focused and 16 native
  controls pass. The real panel renders 1,370 public readings. Named links and overlays remain
  pending. Frontend image activation remains a separate step.

- Activate the qualified local ODM uploader in Dagster. The native build, canonical imports and
  real uploader/CLI controls pass for immutable image `310486e3`. Update only the webserver,
  daemon and run-launcher image references. Verify actual image IDs, uploader source, mounted
  launcher config, repository loading and required daemon health. Preserve existing Jobs,
  non-image configuration, source inventories and the historical approval.

- Include both existing Kubernetes CLI transport adapters in the Dagster build context and
  image recipe. Add an actual retry CLI check during the image build. Reproduce the missing
  module failure in the first published image and preserve its diagnostic log. All 32 focused
  controls, both reviews and the full gate pass. Native replacement image activation remains
  pending.

- Complete four separate September 25 Big orthomosaics. All four pass native geometry and
  sampled alpha coverage. Bind every source and tiled object to complete native band and mask
  hashes. Big 4's measured route validity is 99.99899%; retain its earlier 87.29% source
  estimate separately. Preserve all source inventories, the historical approval and 44
  boundaries. Retain the successful Big 4 uploader log and final four-product review. Outputs
  remain private.

- Add bounded local ODM upload recovery. Use rclone's copy retries and matching-file reuse.
  Retry temporary verification failures while retaining attempt diagnostics and failure status.
  Keep downloaded-byte checks before cleanup and preserve the workspace after failure. Verify
  six real HTTP 503 failures and eight controls in the pinned rclone image. All 69 focused
  cases and the full gate pass. Runtime image activation remains pending.

- Bind the three qualified Big products to their current source and COG objects. Verify
  complete conditional reads, every native band and mask hash, and actual raster metadata.
  Retain object identities and file hashes. Prepare the same binding gate for Big 4 and a
  combined review packet. Fourth-product qualification remains pending.

- Add bounded sensor-history aggregation for shared charts and overlays. Keep separate sensor
  summaries, explicit gaps, source timestamp precision and partial-history flags. Preserve the
  anonymous reader contract. Chart controls and display remain pending.

- Review nine native-resolution windows around the Big 1–3 flight continuations. Verify native
  alpha validity, band descriptions, and unchanged product identities. Retain visible Big 2
  canopy texture artifacts and the limits of this sample review. Recheck all five physical
  source inventories and the complete historical approval; each remains unchanged.

- Retain local ODM uploader stdout, stderr, and ordinary exit status on the existing evidence
  claim. Record log-capture status separately and preserve transfer failures. Keep upload
  verification, checkpoint routing, and cleanup behavior. Verify nine controls in the pinned
  rclone image and read retained logs after Pod removal. Arm external capture for the active
  Big 4 retry without changing its Pod.

- Qualify separate September 25 Big 1, Big 2, and Big 3 orthomosaics. Native geometry and
  sampled alpha coverage pass. Verify every base pixel and mask in their lossless tiled copies.
  Submit a distinct Big 4 retry from its verified sparse cache after the original upload
  failure. Preserve the failed run, private output separation, and historical approval. Big 4
  output and final coverage remain pending.

- Preserve completed local ODM orthomosaics and available review reports before bulk workspace
  upload. Verify their remote bytes and retain a SHA256 receipt. Keep full workspace checks,
  cleanup ordering, failed processor checkpoints, and publication gates.

- Verify all four September 25 Big input partitions in native ODM. All 8,756 selected spectral
  files pass byte, family, and nadir checks. Confirm that the five physical source inventories
  and complete historical approval remain unchanged. Final orthomosaics and raster
  qualification remain in progress.

## 2026-10-27

- Submit four separate September 25 Big reconstructions from the reviewed image-family
  selections. Retain isolated outputs, exact Job identities, and verified native metadata. Keep
  reconstruction and final raster qualification open.

- Add exact whole-family source selection for separate survey-area reconstructions. Bind
  approval to native header evidence and the selected inventory. Stage only selected spectral
  images. Check complete bytes and capture UUIDs in native preflight before processing.
  Preserve physical sources and the existing raster and publication checks.

- Audit 720 current source prefixes and all 426 metadata-report records. Verify 102 native M3M
  tracks and retain 41 additional area candidates across 22 dates. Each exceeds 95% estimated
  union coverage of a field. Six also exceed 95% for Big 2. Preserve the four reviewed
  September 25 selections and retain uncertain matches. Add a bounded report projection reader.
  Keep processing and catalog changes pending.

- Select four adjacent September 25 capture pairs by measured union coverage. Verify fresh
  boundaries, native PostGIS overlap controls, and 10,945 cached native headers. Freeze 2,189
  whole families into separate Big 1–4 source selections. Each pair exceeds 95% for at least
  one vineyard block. Big 4 remains a partial-route candidate. Keep exact family admission,
  processing, and publication pending.

- Add a review planner for separate same-day survey-area products. Preserve whole image
  families, physical sources, and capture order. Retain uncertain assignments for review.
  Exercise all 2,190 September 25 families and keep coverage and attempt classification
  unqualified. Native processing and catalog integration remain pending.

- Close the local Splat and type-contract timeout diagnostics after unchanged bounded checks
  pass. Keep the failed receipts and original limits. The interrupted aggregate remains
  unqualified.

- Add the bounded sensor-history reader for future map charts. Reuse the approved anonymous API
  and preserve source timestamp strings. Validate fixed windows, serialized pages,
  cancellation, response limits and the short success cache. Keep credentials out of browser
  requests. Named map links, aggregation and chart display remain pending.

- Confirm natural recovery of the Big-mission continuation after one tick fails before
  container startup. The next two scheduled ticks succeed. Preserve failure evidence and keep
  the unchanged reconstruction running. The underlying startup cause remains unproven.

- Start the complete September 25 Big 1–4 reconstruction after all 8,760 spectral inputs pass
  native preflight. Verify six evidence reports and five persisted physical source records. The
  processor starts its input download. Enable separate ten-minute Dagster continuation and
  verify its first successful run. Preserve the historical approval checksum and final quality
  gates. Focused controls, server admission and both review axes pass. Final products remain
  pending.

- Move the new Big-mission preflight evidence to a separate West claim after the original
  Pacific mount fails before container startup. The same-node revision starts its source
  download. Preserve the suspended original Job, native failure evidence, all existing claims
  and historical state. Both server dry runs and both review axes pass. Full preflight remains
  pending.

- Start the requested September 25 Big 1–4 mission qualification with all five source folders.
  All 10,950 native headers pass family, nadir and clock checks. The admitted metadata Job
  selects every spectral image and verifies its exact source inventory and content checksum.
  Eight controls, 114 focused tests, both server dry runs and both reviews pass. Keep full-byte
  preflight and reconstruction pending. Preserve the historical approval and raster-quality
  gates.

## 2026-10-26

- Select two high-confidence September 25 source-to-route matches for the next direct-ODM
  batch. Native MRK reads confirm 97.18% support for Big 4 and 97.36% for Big 1. All 24 sampled
  RGB headers pass source-pair and nadir checks after camera clock correction. Twelve focused
  tests pass. Preserve all production state. Recommend Big 1 first. Keep Big 4 pending its
  coverage review. Full input and publication qualification remain pending.

- Record the shortest direct-ODM recovery path after a fresh read confirms 44 completed
  approval entries, one failed historical H4 entry and zero nonterminal direct-ODM runs.
  Separate new 2026 admission from the historical restore. Require one selected source, a
  guarded approval handoff and full publication proof. Preserve the original batch and all
  quality holds. No production activation occurs.

- Restore the blocked CVAT import-worker autoscaler schedule by removing one exact expired Pod
  record after its API credentials were revoked. Retain the failed Job. The next natural
  scheduled Job succeeds with an empty queue and no scale change. Preserve the application,
  schedule, deadline, worker data and node policy. Server dry-run and both reviews pass.

- Repair the obsolete runtime copy path on ten live CronJobs after the October 25 sender
  rollout retained old installer arguments. Native controls, nine focused tests and both
  reviews pass. Complete-spec readback confirms the exact change. Both production retry Jobs
  complete. Storage has 2,487.29 GB available. The sorter reuses all 99 unchanged sets and
  uploads three reports, confirmed by independent S3 metadata reads. Dagster health recovers on
  unchanged scheduled runs.

- Install the approved configuration-identical Studio S3 mount plist after fresh guards. Retain
  a verified original backup. Independent readback passes host plist validation and confirms
  configuration, metadata, wrapper bytes and KeepAlive. Preserve the unloaded job and absent
  mount. All thirteen installer ownership tests pass.

## 2026-10-25

- Cancel the approved revised H4 strip trial after the user deferred its December 2025 source
  as low priority. Retain bounded logs and verify exact Job and Pod removal. Defer historical
  H4 conversion and dependent recovery activation. Preserve the original approval, archive,
  strict restore verifier and all qualification holds. Keep separate 2026 work in scope.

- Compare a bounded live approval projection with the original 45-candidate approval. Match the
  complete body hash, all IDs, 44 completed states and one failed H4 state. Pass seven
  projection controls and match nine deployed source files. Retain metadata only. Keep writer
  ownership and H4 correctness open. No approval or recovery-state changes.

- Match seven deployed source files and inspect the configured direct-ODM approval guard in a
  fresh container process. Observe file presence through the existing bounded HEAD probe. Pass
  thirteen existing probe tests. Keep approval validity, loaded scheduler state and exclusive
  ownership open. Preserve the approval body and all recovery state.

- Read bounded Dagster run and schedule metadata. Observe zero nonterminal runs across all six
  live nonterminal statuses and a running direct-ODM schedule. Pass seven local controls and
  retain query receipts. Keep future admission, approval-file state and exclusive ownership
  unqualified. No schedule, worker or recovery state changes.

- Capture the dated recovery-volume inventory through tenant access. Identify the WebDAV
  service as the only running writable mounter of the named claim. Retain terminal workloads
  separately and preserve read-only backups. Pass seven projection controls and complete
  offline recomputation. Keep exclusive writer ownership open. No workload or recovery state
  changes.

- Pass the dated live recovery identity check and fourteen negative controls. Match all sixteen
  required audit links. Preserve four related mission products as unselected references and
  qualify Cd's catalog distinction. Keep physical raster proof, H4 completion, worker ownership
  and the just-before-activation recheck open. Preserve the original recovery inputs.

- Reproduce the H4 warning stop through complete fresh synthetic preparation. Limit COG debug
  output to CLI conversions while preserving warning rejection and required stages. Pass
  twenty-eight controls and server dry-run. Keep source, mask, pixel, resource and time bounds
  fixed. Prepare a revised Job without launching it.

- Verify the direct-ODM inspection boundary with two private terminal-state controls. A plain
  read preserves bytes, while `submit=False` still persists approval and report files. Keep
  recovery inspection separate from scheduler ticks and retain the live ownership hold. No
  production manifest, worker or claim changes.

- Run the approved H4 strip Job and verify every prepared base pixel, internal mask and
  reviewed anomaly. Stop on six Rasterio configuration warnings before any COG attempt. Retain
  complete logs, source-read receipts and memory categories. Confirm exact Job and Pod cleanup.
  Keep the four-attempt comparison and full-grid qualification open.

- Prepare the bounded H4 strip Job with unchanged qualified collectors and the maintained mask
  rule. Pass nineteen trial controls, seven observer controls and server dry-run. Check full
  base bytes, internal masks, exact pyramid sizes and overview ranges. Keep native launch and
  recovery approval separate. Numerical overview averages and full-grid behavior remain
  unqualified.

- Verify the pinned H4 source layout through verified S3 HTTPS and the range-budget guard. Read
  only 32 KiB for metadata. Record four float32 bands, 512 by 512 blocks, DEFLATE, PIXEL
  interleave and predictor 2. Keep the host result separate from native pixel decoding.

- Pass all ten approved revised native H4 control verdicts. Verify memory categories, expected
  failures, owned-descendant cleanup, COG stages and every synthetic base pixel and mask.
  Retain both GDAL runtime versions and bounded logs. Confirm exact Job and Pod cleanup. Keep
  H4 source access, the strip trial and recovery activation unqualified.

- Run the approved synthetic H4 collector Job and retain its failed file-control evidence.
  Replace the false absolute-RSS ceiling with phase growth checks. Prepare owned-descendant
  cleanup and version receipts. Pass twenty-three offline controls, server dry-run and both
  reviews. Remove only the exact failed Job and Pod. Keep native rerun approval pending.

- Close the bounded Docker investigation after the unchanged complete fixture passes in 124.38
  seconds. Verify eight commands and seven fake deliveries with original child deadlines.
  Correct the outer observation boundary. Keep cause and repair unproven. Stop replay work.

- Strengthen the H4 admission regression without a scheduling window. Verify that the original
  source fails and the repaired source passes all twenty controls and both reviews. Keep
  runtime code and the frozen native collector payload unchanged.

- Measure local Docker compilation cost and retain sampled invalid bytecode headers. Warm
  caches let four wrapper commands finish, but the outer capture ends during bridge validation.
  Keep the full gate and causal repair unqualified. Preserve all original child deadlines.

- Prepare the H4 source-read guard with twenty local controls and both reviews. Close gaps in
  queued admission, full-object refusal and exception output. Keep native transport, TLS, GDAL
  integration and the full trial unqualified.

- Locate the local Docker control parent in `communicate` and the child in source compilation
  during wrapper imports. Preserve both captures and the original 25-second bound. Keep the
  full delay and its cause unproven. No runtime or deadline changes.

- Prepare bounded native H4 collector controls from the exact historical processing image. Pass
  seventeen offline controls, server dry-run and both reviews. Reject false qualification from
  high startup RSS or a collector fault during an expected failed child. Keep native launch
  approval and H4 recovery qualification open.

- Pass the unchanged full gate with 5,753 main tests, 151 Dagster tests and eight skips. Close
  the bounded watcher investigation without a repair claim. Retain the Docker gate hold after a
  stack capture reaches stdlib compilation before fixture startup.

- Deploy fourteen guarded sender/archive updates and the approved watchdog archive settings.
  Qualify all five delivery profiles with ten accepted archive records. Leave production state
  active without reset or restore. Keep processing arguments and retain control receipts.

- Close bounded Map-history, typing and writer investigations after unchanged passing checks.
  Recover archived health Job logs and identify the reported upstream image-pull failure.
  Preserve recurring watcher and Docker limits without changing deadlines.

- Qualify a separate frozen recovery manifest with seven rejected negative controls. Preserve
  H4 and worker-ownership holds. Prepare an H4 experiment from the recovered pre-COG memory
  evidence. Publish and natively qualify the matching sorter image without deployment.

- Repair invalid XML comments in both S3 mount templates. Add strict parser coverage for all
  macOS plist templates. Qualify a configuration-identical Studio candidate without installing
  it or changing services and mounts.

## 2026-10-24

- Activate the qualified timeout image on Studio after authorization. Verify real storage in
  all three sinks, preserve the other nine containers and bounded database samples, and retain
  the original worker, image, complete logs, and private backups for rollback.

- Build and qualify the replay-only timeout image on Studio. Pass all ten isolated controls and
  retain the parent image and all ten production containers unchanged. Activation requires
  separate authorization.

- Fix the shared GET transport's rejection of positive fractional timeouts. Reproduce the
  recovered Studio timeout errors locally and correlate the separate HTTP 500 with a server
  queue timeout. Make the readback resume fixture wait for checkpoint publication before its
  simulated interruption. Keep production checkpoint settings unchanged. The final aggregate
  and both reviews pass. No live update runs.

- Qualify Kubernetes client 37.0.1 and permit it in development requirements. Handle optional
  generated fields and preserve complete Job manifests. Keep queue tickets when worker status
  is unknown. The full repository gate and both reviews pass. No deployment changes run.

- Close compatibility retirement with the accepted retention decision. Keep scoped upload
  baselines and the CA-scoped TLS adapter as supported operational paths. No replacement or
  metadata migration is qualified.

- Reject an ordinary S3-timestamp replacement for scoped upload approvals after five policy
  mismatches in eight synthetic controls. The user accepted retention of the current rules.

## 2026-10-23

- Qualify upload-baseline retention with fresh source metadata and S3 identities. Eight sampled
  files still require approvals. Preserve both baseline databases and the current upload
  policy.

- Declare OpenCV for development checks. Keep Kubernetes below 37 until its generated-model
  callers are qualified.

- Deploy the qualified replay-only Studio image after the user's authorization. Verify real
  storage in all three sinks and preserve all nine other production containers. Retain complete
  logs, rollback files, and the old image. Record all 11 recovered ThingsBoard failures for
  separate investigation.

- Build and qualify the replay-only candidate on Studio with the user's authorization. Pass
  seven isolated controls, including SIGTERM during an outstanding request. Preserve all ten
  production containers, their configuration, and the running replay image.

- Qualify isolated replay upgrade, retry, lease preservation, graceful stop, and rollback.
  Prepare a replay-only Studio build context after finding unrelated changes in the general
  rebuild. Keep the TLS adapter within tenant-user scope and retain the separate release gates.

- Retire unused flat replay fields and the legacy database-query transport after the managed
  consumer audit and confirmation of no outside consumers. Keep canonical batch/ledger counts,
  both current history sources, verified query TLS, read-only sessions, and existing limits.
  Leave Studio image rollout separate from local source qualification.

- Compare complete retained Map and current archive alert inventories. Their 1,489 and 1,626
  delivery identities have no overlap. Clarify that current archive reads cannot replace Map
  history. Record the unchanged aggregate's passing replay without claiming an I/O repair.

- Capture current compatibility-retirement gates through read-only cluster and Studio checks.
  Retain all four paths. Strict TLS fails, and Studio retains 430,641 upload-baseline rows.
  Record the history-count I/O timeout and retained failed health-check Jobs for diagnosis.

- Close the simplify/docs pass after ten reviewed refactors and the remaining-candidate audit.
  Record concrete reasons for retained adapters and operational compatibility retirement gates.

- Bind streaming sensor formats and bounded workbook state in the existing file adapter. Remove
  nested writer lifecycle from the query publisher. Preserve row conversion, file bytes,
  workbook limits, partial-row counts, callbacks, cleanup, and atomic publication.

- Bind complete spatial assignment policy to shared evidence in one private decision record.
  Remove partial point and footprint modules. Preserve geometry, source scoping, confidence,
  identities, reasons, review fallthrough, and stable report payloads.

- Bind complete review-action artifacts and private normalized decisions in the workflow.
  Remove three partial modules. Preserve input precedence, stable filenames, artifact bytes,
  report order, errors, and existing execution gates.

- Bind complete block-GDD chart, guide, and layout construction in one content owner. Remove
  three partial modules and keep template details private. Preserve chart IDs, curve order,
  correction descriptions, layout positions, and tracked dashboard bytes.

- Own complete per-object extractor execution with private bound local inputs and actual
  recording settings. Move shared callback types to recording config and remove the partial
  local executor and single-implementation protocol. Preserve optional execution, command
  vectors, bounded output, errors, temporary cleanup, and attachment order. Repair
  extraction-guide source links, including three moved Dagster targets.

## 2026-10-22

- Own complete sorted mismatch move, split-object, and combination-marker planning. Bind split
  operations to their private session and remove both partial split/lineage modules. Preserve
  admission, listing order, collisions, source retention, plan ordering, and failures. Keep
  shared duplicate-retirement verification and authenticated execution separate.

- Own complete review-table artifacts with private saved decisions and Markdown rendering.
  Remove the decision-sheet and rendering stage modules. Bind exact-key ignore filtering and
  regenerated decision rows to one saved collection. Preserve operator decisions, stale
  ignores, source-set counts, write order, CSV/JSON/Markdown bytes, and Dagster previews.

- Own complete ThingsBoard block-sync planning and previews with private bound plans. Remove
  the inventory, planning, and preview stage modules. Keep typed updates with authenticated
  execution and inline its single-use entity reader. Preserve preview-only defaults, target
  admission, identity policy, cleanup/write order, output, and failures. Retain stale-key
  cleanup.

- Own complete i360 timing calibration with private classified evidence and bound reporting.
  Remove the partial observation and reporting modules. Preserve source order, full-block
  eligibility, H5 exclusions, manual overrides, ratios, report fields, copies, and failures.
  Keep concrete report and duration readers separate.

- Own complete hybrid-search ranking with bound settings and embedder. Remove the partial
  ranking module and repeated rerank request. Preserve normalization, fusion, ties, parent
  deduplication, rerank windows, failure order, cache lifetime, and formatted results. Test
  ranking through complete search with isolated source and embedding adapters.

- Complete 25 ownership refactor slices with a separate commit for each slice. Retire 33
  replaced runtime modules and retain concrete source, persistence, geometry, and delivery
  adapters. Commit the alignment path-quoting and one-shot sorted-report iterable repairs
  separately. Reconcile the remaining sorted-report architecture and test-inventory text. The
  completion gate passes: 5,691 general tests with eight existing environment skips, 148
  isolated Dagster tests, nine JavaScript tests, and all shell, build, lint, and type checks.
  The root-skipped RTK test also passes in the isolated Dagster environment.

- Own complete InfluxDB variable inventories with a bound tag-schema window. Bind authenticated
  context, bucket, and range once; derive key/value query choice from the requested tag. Remove
  the partial inventory module and system-tag wrapper. Preserve Flux bytes, query order,
  redaction, system-tag exclusion, sorted records, Markdown/JSON output, and failures.

- Own complete KMZ normalization with private mutations and shared placemark roles. Compute
  independent device and style eligibility once across normalization and both sensor exports.
  Remove partial normalization interfaces and repeated summary arguments. Keep the shared text
  sanitizer with text policy. Preserve names, descriptions, styles, presence counts, XML and
  archive bytes, resources, commands, and failures.

- Own complete device/block mapping with private live-device projection. Remove the generic
  attribute-record stage and duplicate name admission. Preserve source requests, attribute-name
  precedence, identity exclusions, sorting, matching, ties, map fields, source files, and
  failures.

- Own complete i360 embedded metadata catalogs with bound per-field observations. Replace three
  parallel count/sample/group maps with one field record and remove the summary stage. Reuse
  the description table across rows. Preserve scan order, first nonempty samples, group ties,
  classifications, row order, CSV bytes, source files, command output, and failures.

- Own complete successful sorter set reports with private block-mix, destination, and chunk
  projection. Remove both partial report modules. Preserve GPS and unknown-block decisions,
  ties, percentages, file and point chunks, logical Mini leaves, waypoint handling, positions,
  field order, copies, and failures. Keep shared defaults, nearest-block display, range
  compression, GPS seams, and reuse separate.

- Own complete registry-v2 probe output with private acquired evidence and bound rendering.
  Remove the report stage module while retaining token and manifest readers shared by image
  publishing. Preserve request order, digest precedence, trace limits, redaction, complete
  acquisition before printing, output, copies, and failure handling.

- Own complete KMZ block-label updates with private placement, label records, styles, and
  rendering. Remove three partial modules and the unused empty text-override map. Point and
  line records select their style. Remove unused line scale. Preserve manual anchors and
  stacked and small labels, guide-line geometry, XML and archive output, source preservation,
  commands, and failures. Keep shared geometry and atomic archive I/O separate.

- Own complete ThingsBoard variable inventories with private dashboard redaction and fleet
  aggregation. Remove both partial summary modules and inline the single-use alias/data-key
  aggregate helpers. Keep recursive traversal, Markdown rendering, authentication, and HTTP
  readers separate. Preserve canonical fields, alias resolution, whitespace, source and error
  order, redaction, copies, and output.

- Own fleet-backfill source planning inside the existing open-connection plan. Inline the
  single-use source stage and remove its repeated eight-value argument bundle. Preserve target
  and source order, full-history windows, replay admission, typed packet policy, connection
  lifetime, guarded writes, post-write verification, and credential-free reports.

- Own complete cluster-audit reports with private timestamp, status, row, and table policy.
  Remove both partial stage modules and inline the age clamp. Preserve resource order,
  timestamp normalization, inclusive stale thresholds, table bytes, commands, and failures.
  Test complete command behavior with isolated Kubernetes responses.

- Own complete capture-gallery publication with private report and deferred-inventory
  projection. Inline manifest reconciliation under its existing database lock and remove
  partial record interfaces. Preserve GPS/date scope, image hashes, replacement admission,
  watermarks, timestamp order, retries, and failure behavior.

- Own complete field-capture schedule inputs with private drone calibration, block ranking,
  tier totals, and cadence policy. Remove two policy stages and inline single-use record
  helpers with repeated argument bundles. Preserve measured overrides, priority order, floating
  totals, source/calibration order, and cached payload parity. Correct the planning guide to
  identify the live PostGIS block source and historical KML snapshot.

- Own complete PurpleAir/ATMOS comparison reports with private alignment and statistics. Reuse
  corrected summaries for the siting assessments, reducing summary calculations from ten to
  eight per successful report. Remove the metrics stage while preserving report fields,
  thresholds, local-hour policy, clock/error order, and the shared series decoder.

- Own complete sorted metadata reconciliation and report output. Remove the payload stage,
  inline its single-use envelope, and keep summaries private to the merger. Preserve source
  precedence, relation and lineage order, grouping, quality flags, one-shot inputs, and output.

- Keep set-validation records when sorted metadata partials arrive through a one-shot iterable.
  Give file and validation passes separate lazy views while retaining file admission before
  later source generation. Preserve complete list-input results.

- Own complete MediaSDK adapter admission and command construction. Share one parsed stitch
  vocabulary and remove duplicate command-stage validation and model-root forwarding. Keep
  probe order, size normalization, model precedence, codec/bitrate flags, and errors. Remove
  the command stage from image delivery. Reconcile derivative, stitch, and registrar ownership
  references in the extraction and architecture guides.

- Own complete local frame extraction with private selection, probing, and command policy.
  Remove the processing stage module and reuse validated settings per source. Inline the probe
  command and prefix selector. Preserve media commands, progress, errors, and exit status. Keep
  local and native COLMAP contexts complete.

- Own complete Weather Station widget construction with private template validation and payload
  mutation. Bind rainfall legend, axes, and rolling totals in one ordered operation. Remove the
  partial chart-policy module while preserving conversions, source binding, chart output,
  copies, and errors.

- Bind cumulative-GDD source and curve metadata to complete cloned datasource construction.
  Overview and detail charts share one typed series record. Remove their repeated nested
  assembly while preserving chart output, ordering, line styles, errors, and copies.

- Own complete device-health dashboard generation with private metric selection and widget
  rendering. Reuse chart template parts and remove the separate metric and render-request
  interfaces. Preserve generated exports, metric preference, device order, colors, and layout.

- Own paired local-alignment JSON and executable Bash artifacts in one module. Keep rendering
  private and inline the script writer and timestamp wrapper. Remove both intermediate stage
  modules. Preserve approval selection, sequence paths, plan-before-script writes, exact Bash
  bytes, executable permissions, and partial-write failures.

- Escape backticks in generated local-alignment paths. A literal filename previously evaluated
  a backtick substitution even during dry run. Keep approved source and destination names
  literal for block and route destinations, with source bytes retained during dry runs.

- Own complete unsorted intake reports with private finalization, summaries, and review
  projection. Remove the payload stage module, summary dispatcher, and redundant post-match
  path index. Preserve last-source precedence before glasses matching, path normalization, set
  order, grouping, quality flags, cache writes, and report output.

- Own complete I360 stitch manifest construction and serial execution in one module. Keep
  selection, summaries, and validated Job records private. Remove the manifest and execution
  plan stage modules. Preserve complete admission before submission, dataset and stage order,
  concrete Job builders, exact kubectl commands, and partial-failure behavior.

- Own complete report-to-STAC registration in one module. Keep required metadata, optional
  evidence, and derivative grouping private. Remove two metadata stage modules and inline the
  enrichment dispatcher. Preserve validation order, geometry precedence, I360 fields, source
  copies, catalog-writer calls, and registration results.

- Own complete derivative reports in one planning module. Keep source facts and product rules
  private, inline the single-use product dispatcher, and call the planner directly from CLI and
  Dagster. Remove the product and file-loading stage modules. Preserve product order, report
  copies, I360 contracts, error behavior, and public commands.

- Bind shared spatial assignment evidence across point policy, footprint policy, and payload
  construction. Remove repeated argument bundles and unused route-outlier parameters. Preserve
  decision order, confidence, optional evidence, and complete report output. Stop this pass
  after one substantial slice following the remaining candidate screen. The final full local
  gate passes. Retain environment-dependent PostGIS and TiTiler test limits.

- Retarget the sorted-cache negative type fixture to the bound cache configuration. Preserve
  all 57 forbidden writes and the minimal structural positive control.

- Bind per-set sorted-report cache lookup and publication to one source scope instead of
  repeating identity arguments. Preserve signature bytes, current reference observations,
  disabled-cache evaluation order, optional local/S3 transport, and report construction order.

- Bind mismatch plan compilation to one session across ordinary moves, split routing,
  combination markers, and duplicate review. Remove repeated root and listing arguments and the
  copied split-session root while preserving listing order, collisions, source revalidation,
  execution guards, and deterministic plans.

- Own complete base review-row evidence projection with private GPS source selection,
  inferred-point composition, and coordinate formatting. Preserve timestamps, duplicate
  display, sample order, summary fallbacks, invalid-count failures, and the existing row
  schema.

- Own complete sorted-media mismatch artifacts with private finding projection and CSV schema.
  Pair Markdown labels and source fields once while preserving artifact bytes, report order,
  split-plan safety evidence, review actions, and shared value formatting.

- Own complete review-row fan-out with private split admission, identities, and destinations.
  Return the original base row directly when a split gate rejects while preserving duplicate
  context, split policy, stable order, and source-row counts.

- Own complete reviewed split plans with private media inventory and section assignment. Bind
  ordered safety gates to the assignment result while preserving capture groups, paired
  sidecars, ambiguity, unresolved media, footprint evidence, and lineage payloads.

- Own complete split-candidate matching and private policy analysis behind the report
  interface. Remove unused duplicate analysis fields and guards already proven by nonempty
  evidence while preserving spatial matches, route fallback, shared context, section gates, and
  report output.

- Bind Dragino numeric artifact workers to one typed source plan across discovery, assembly,
  and worker stages. Keep connection capabilities separate and preserve source lookup timing,
  canonical gzip ordering, counters, worker cleanup, and guarded mutation isolation.

- Own complete sorted-report inspection and private adaptation in one module. Inline the
  single-use set-build dispatcher while preserving cache snapshots, shared intake inspection,
  sorted paths, sidecar links, coordinate evidence, validation, and deterministic report
  output.

- Prepare block GDD telemetry and its initial evidence from one inclusive season input. Remove
  the report-stage module and duplicate fallback specifications, keep intermediate builders
  private, and preserve numerical corrections, device placement, coverage, ordering, and live
  execution gates.

- Bind fleet-backfill report assembly to its typed execution plan. Remove the report-stage
  module and repeated plan-field arguments while preserving source windows, database
  close-before-write order, replay admission, identity verification, credential exclusion, and
  complete reports.

- Own complete local embedded GPS acquisition and CSV normalization in one module. Remove the
  unused parse-only facade and keep accumulation private while preserving command fields,
  return-code policy, path identity, sampling, altitude precedence, capture metadata, and
  expanded tracks.

- Own complete workbook inventory enrichment in one module. Hide identity matching, overlays,
  and missing-device synthesis behind loading and row merging. Preserve workbook filtering,
  match precedence, deployed identities, stable ordering, and input records.

- Own complete device/block map collection and export in one command module. Share resolved
  field projection across both indexes, hide intermediate helpers, and remove unreachable
  empty-group selection handling while preserving matching precedence, stable ties, fields,
  ordering, and entrypoints.

- Own approved review-action copies as one guarded marker-copy-delete lifecycle. Inline the
  single-use report dispatcher and hide grouping and concurrency policy. Preserve
  authorization, operation limits, source identity and retention, verified-copy ordering,
  rollback boundaries, and stable results.

- Own complete i360 metadata catalog row projection in one module. Hide individual
  classification policies behind complete rows and preserve field ordering, precedence,
  samples, counts, and CSV bytes.

- Own complete retained KMZ archive construction and private KML feature projections in one
  module. Preserve archive and resource bytes, traversal identity, geometry, resource joins,
  and catalog behavior while retaining shared XML queries and geometry owners.

- Own complete ThingsBoard rule-chain commands and snapshot-protected reconciliation in one
  module. Keep statuses private, remove the redundant planner type alias, and preserve tenant
  tests, recovery snapshots before mutation, dry-run decisions, transport failures, and exact
  output.

- Bind per-set report appends, counters, and heartbeats to the sorter output owner. Remove the
  duplicate report path and four stage helpers. Preserve fresh, reused, and failed outcomes,
  independent source roots, partial writes, error formatting, and update order.

- Own complete bounded ExifTool GPS extraction in one module. Keep command construction,
  return-code admission, and track selection private. Remove the separate track-policy module.
  Preserve shared parsers, proxy selection, timeout diagnostics, sampling, and returned track
  identity.

- Own complete KSTS archive normalization in one module. Keep typed daily observation recovery
  private to CSV-to-telemetry conversion. Remove the observation stage module. Preserve daily
  precedence, hourly weights, source units, trace rain, local timestamps, and GDD totals.

- Own sidecar coordinate and altitude decoding through one paired format policy. Remove the
  separate altitude module and parallel format switches. Preserve coordinate-only coverage
  callers, source-ordered altitude provenance, loading guards, and sampled report points.

- Own complete folder GPS seam reports in one module. Keep boundary indexes and strongest-pair
  evidence selection private. Remove the analysis stage module. Preserve hard transitions,
  independent timestamp and GPS measurements, first-pair ties, and missing-file handling.

- Own complete UgCS CSV summary rows in one module. Hide segment decoding and route aggregation
  behind the row interface. Remove two stage modules. Preserve CSV fields, source order,
  coordinate validation, and action filtering.

- Own sorter report output and progress through one run-scoped owner. Remove the copied final
  request and two stage modules. Bind paths and run state once. Preserve startup, discovery,
  per-set progress, summary and JSON write order, failure handling, and temporary-source
  cleanup.

- Own complete set-level GPS assignment in one module. Consolidate sidecar loading, alignment,
  sampled projection, and assignment ordering. Remove the intermediate projection module.
  Preserve sampling, metadata overlay, nearest-sample ties, independent mutable values, local
  and S3 reads, and progress updates.

- Own complete sorter set reuse in one module. Consolidate previous-report indexes, inventory
  fingerprints, comparison, and refresh policy. Remove four internal stage modules. Preserve
  prior report support, sidecar and proxy coverage, ETag rules, failed-record rejection, copied
  records, and timestamps.

- Own complete sorter source routing in the shared discovery policy. Consolidate media grouping
  and source-specific set construction. Keep filesystem and S3 traversal separate. Give shared
  suffixes one media owner. Preserve lazy filtering, order, limits, Mini captures, M3M folders,
  and I360 selection.

- Own complete sorter set-date resolution in one module. Consolidate candidate collection,
  metadata sampling, and resolution recording. Move cache loading to cache bookkeeping. Remove
  unused stage arguments. Preserve date priority, metadata reuse, localization, cache updates,
  and report fields.

- Own complete shared indexer parsers and lazy command dispatch directly. Remove single-use
  argument wrappers and the copied dispatch request. Preserve all four commands, help,
  namespaces, fresh parsers, summaries, errors, and artifact-specific controls.

## 2026-10-21

- Render complete sorter text records through one cohesive owner. Consolidate failure,
  provenance, routing, position, waypoint, and seam rendering. Preserve complete text bytes and
  retain the shared range formatter.

- Own complete successful sorter records in their existing assembly module. Consolidate
  assignment counts, warnings, waypoint handling, and positions. Preserve report fields,
  policy, and output while retaining shared record, chunk, and seam owners.

- Project shared media content settings once for both cache identities. Preserve complete cache
  identities, schemas, hash algorithms, paths, and transport behavior. Keep workflow-specific
  inventory and settings with each cache owner.

- Share native image identities between builders and the review pipeline. Replace parallel
  runtime and CVAT identity tables with one checkout catalog. Preserve selectors, images,
  Dockerfiles, exports, source lists, context staging, errors, and build input hash coverage.

- Run retrieval indexing from one request with context-owned progress. Remove copied phase
  requests and the callback adapter. Preserve setup, skip rules, result validation, incremental
  save order, limits, and interruption behavior.

- Assemble complete sorted metadata reports through one direct owner. Remove the intermediate
  report builder module. Preserve shared inspection, cache annotations, validation order, and
  full and fan-out output.

- Own fresh, reused, and failed sorter sets in one execution module. Consolidate per-set
  assignment, report append, and progress handling. Preserve ordering, failures, reuse, CLI
  settings, and shared state identities.

- Render archive-backed build manifests through the shared native image owner. Five builders
  retain context staging, upload, wait, digest verification, and exports. Preserve complete
  manifest bytes, environment overrides, credentials, resources, and publisher behavior.

- Let sorted and unsorted metadata reports configure shared media set inspection directly.
  Remove the intermediate unsorted settings copy from sorted assembly. Preserve extraction
  defaults, typed boundaries, cache evidence, and report output.

- Verify LA66 P2P group-zero transmission through the unchanged Kona receive path. Both radio
  fixtures preserve complete frame bytes. Restore the adapter configuration and record the
  remaining gateway work in the [repeater plan](sensors/dragino-gateway/REPEATER.md).

- Separate CronJob alert inventory tests from executable promtool replays. Share complete rule
  loading and preserve coverage, routing, suspension, failure, and recovery controls.

- Split pre-upload reconcile CLI and installed nightly payload tests. Preserve report-failure
  ordering, offline wheel checks, private atomic state, and durable claim release.

- Move static GeoJSON export tests into their own suite. Keep public map catalog and executable
  frontend checks together. Preserve all assertions, serialized bytes, and frontend source.

- Separate Dagster image and Pod contract tests. Preserve isolated test discovery, dependency
  pins, source payload checks, storage recovery, worker settings, and access rules.

- Split ODM metadata tests into processor admission, source inventory, and multispectral family
  suites. Keep each fixture local and preserve every test case and runtime safeguard.

- Split JupyterHub profile tests into configuration, image, and notebook workflow suites. Share
  YAML loading and pinned image fixtures. Preserve all assertions and deployed assets.

- Split CVAT cloud-copy tests by redirects, private publication, and uncertain writes. Preserve
  all 77 cases, exact-version checks, private receipts, and retry bounds. Keep anonymous denial
  active in every suite and leave runtime behavior unchanged.

- Split sorted-ODM pipeline tests into planning, product, and physical-source suites. Share the
  fresh metadata fixture and keep grouped-source setup local. Preserve test bodies, parameter
  cases, registration safeguards, and source-identity checks.

- Split readback regressions into guard, stream-read, checkpoint, and worker suites. Share
  common version rows and the store fake; keep single-suite helpers local. Preserve all 75
  cases and assertions, with unchanged standalone runtime and recovery rules.

- Give shared kubectl Batch adaptation its own owner. ODM retry and diagnostic commands now
  import it directly. Preserve captured Job arguments, JSON decoding, and error status; move
  adapter tests with their implementation and check both operator entrypoints.

- Separate direct-ODM preflight, processor retry, and diagnostic actions. Use one owner for
  manifest selection and retry policy. Preserve legacy entries, Job identity, audit ordering,
  and approval mutations. Point commands and tests at each direct action owner.

- Separate InfluxDB rehearsal HTTP, native process, and row-parity owners from workflow
  ordering and evidence handoff. Preserve backup guards and command semantics. Verify both
  entrypoints from an isolated copy of the complete runtime payload.

- Separate sensor export record decoding and file formats from query and publication lifetimes.
  Share Excel formula-as-text safety, include both owners in the notebook image, and split
  export tests by concern. Preserve import aliases in the test-module splitter.

- Scope the [DLOS8N repeater](sensors/dragino-gateway/REPEATER.md) to transparent uplinks with
  unchanged Kona. Defer downlinks, joins and acknowledgment qualification. Record the LA66
  transmit-framing gate and use an already joined bench sensor with unconfirmed uplinks.

- Recheck Dragino releases and source branches for the
  [DLOS8N repeater](sensors/dragino-gateway/REPEATER.md). No better new public candidate was
  identified. Keep the retained USB forwarder candidate, hardware detection and receiver
  compatibility requirements separate.

- Give sensor exploration, export, and analysis notebooks direct rendering owners. Split
  template cells by workflow stage. Preserve all generated notebook bytes, stable cell IDs, and
  both generator entrypoints.

- Separate sensor CSV decoding from source selection and statistical analysis. Update cache
  callers, packaged sources, and helper hashes. Document decoding contracts and split cache
  tests into their own module. Preserve saved notebook calls, executable calculations, missing
  data, and source files.

## 2026-10-20

- Prepare paired archive settings and the qualified sender runtime for fourteen CronJobs.
  Select the full staged sender for sorter alerts. Add archive settings to the watchdog
  deployer while keeping routine notifications disabled. Keep production rollout and external
  delivery qualification open. See the
  [qualification record](tmp/tasks/k8s/failure-alert-consumer-qualification-2026-10-20/README.md).

- Record controlled LA66 USB comparisons in the [GPS guide](sensors/dragino-gateway/GPS.md).
  External unplug and reconnect leave the gateway inventory unchanged. The same adapter
  enumerates on the Mac. Keep gateway-port diagnosis and radio qualification open.

- Close legacy Map and Pacific recovery per the October 20 user request. Accept incomplete
  verification and preserve originals and existing guards. Remove deferred follow-ups. Record
  retained uncertainty and future-change restrictions in the
  [storage retention guidance](storage/recovery/legacy-retention.md). No runtime or data
  changes.

- Confirm DLOS8N GPS position reporting with simulated location off. Correct the earlier
  CP2102-to-LA66 attribution and preserve the working GPS input. Record the evidence and
  remaining external-adapter identification in the [GPS guide](sensors/dragino-gateway/GPS.md).
  No gateway configuration or service changed.

- Add maintained [Kona access and receiver guidance](sensors/kona/README.md) and
  [DLOS8N/LA66 repeater requirements](sensors/dragino-gateway/REPEATER.md) under `sensors/`.
  Record read-only inspection, the channel mismatch and the instruction to keep Kona unchanged.
  Link the guides from sensor indexes and track the remaining architecture and bench work.

- Link the
  [repeater deployment preparation](sensors/DRAGINO_DEVELOPMENT.md#dlos8n-and-la66-repeater-work).
  Record verified local backup and candidate bundles, Kona prerequisites and the requirement to
  preserve current DLOS8N service until a maintenance window or separate test gateway is
  available.

- Identify a precompiled Dragino USB relay candidate and its companion libraries. Link pinned
  artifacts, static checks, configuration and upstream-gateway alternatives from the
  [development guide](sensors/DRAGINO_DEVELOPMENT.md#dlos8n-and-la66-repeater-work). Keep
  runtime and radio qualification open.

- Install vendor P2P v1.2.4 on the LA66 USB adapter for serial relay preparation. Verify the
  application readback and unchanged bootloader. Update the
  [adapter inventory](sensors/la66/README.md) and link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-20-p2p-install.md).
  Keep gateway relay qualification open.

- Confirm that the DLOS8N firmware detects the installed EC25-AFXD and binds its serial and QMI
  drivers. Record modem device nodes and live firmware hashes in the
  [gateway record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-ec25-detection.md).
  Keep cellular service and LA66 relay qualification open.

- Qualify ten West counterparts through full hashes, totaling 86,263,155 bytes. Reuse the
  retained snapshot and video proofs. All 13 unread originals now map to 12 West files with
  captured readability evidence. Preserve every original hold and keep source equality
  unqualified. No original file is retried or changed.

- Finish operational Cleanup and Recovery work. Match the full 179,511,171-byte parcel table
  against West and retire its terminal audit Job. Verify current West consumers, Map routing,
  and retained guards. Preserve 13 unread inodes and all original claims. Keep full-archive
  parity and original Map recovery as deferred requirements with explicit restart conditions.

- Start DLOS8N and LA66 USB repeater qualification. Inspect the generic firmware image offline,
  distinguish its SPI relay from public serial source, and link the
  [gateway record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-la66-repeater.md).
  Keep installed-device inspection and end-to-end radio tests open.

- Match 187 further GIS layer and survey pairs through full hashes, totaling 312,007,053 bytes
  per claim. Retain three unread KML files and the oversized parcel table. Audit saved
  frontiers and 22 unmatched paths without source retries. Keep full parity and all holds open.

## 2026-10-19

- Bound both original large-video reads at 550 seconds and retain their failure receipts.
  Verify the full West copy in 53 seconds on the same node. Keep ten original inodes
  unqualified. Confirm complete metadata for both legacy test input directories. Replace
  historical tracker prose with remaining actions. Preserve all claims and existing holds.

- Verify 14 additional GIS support pairs, including UgCS route files, raster sidecars,
  screenshots, and a distinct canonical snapshot. Complete metadata for the 15-file legacy
  `_misc` tree. Qualify 14 legacy counterparts while retaining its unread snapshot. Preserve
  all claims and holds after guarded cleanup of the one terminal audit Job.

- Match 247 further captured mission-input pairs through full hashes, totaling 2,175,479,991
  bytes per claim. Account for 293 verified counterparts and two unread images among 295
  captured test-mission files. Preserve the oversized video, incomplete coverage, and source
  holds. Retire five terminal audit Jobs with guarded normal deletion.

- Reconcile all 211 captured legacy sorted paths. Match 167 mission-input pairs through full
  hashes, totaling 1,698,052,939 bytes per claim. Retain five unread inputs, empty markers, and
  unmatched state paths. Preserve all claims, fences, and scratch holds after guarded audit
  cleanup. Keep full retained-source parity open.

- Complete agricultural media directory coverage and compare all 91,139 original intake/GIS
  paths and sizes with West. Match 146 selected media pairs through full hashes. Retain an
  unread Pix4D snapshot and H4 DJI image. Keep West cutovers and the three separate ODM scratch
  holds. Preserve full retained-source parity and historical path reconciliation requirements.

- Add Dragino Tools 0.4.7 Settings links to the app guide, firmware guide and Dragino wiki.
  Open documentation in the default browser. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-settings-links.md).

- Advance Pacific media recovery with verified resumable metadata artifacts. Preserve read
  bounds, interrupted handoff recovery, and unique failure evidence. Correct the stale retained
  CVAT application-restore blocker. Keep full content parity, mirror repair, and safe resume
  open.

- Accept the user-directed stopped assumption for the absent legacy ThingsBoard database and
  gateway. Remove six historical Dagster JSON reports from continued-service recovery gates.
  Verify their archived counterparts and preserve original claims, fences, and current
  services.

- Reconcile retained East and Pacific Map timeline-5 history through isolated clones. Recover
  the same four post-fork transactions and verify a regional archive restore. Preserve the
  incomplete historical tick, newer active state, all original claims, and existing fences.

- Add Dragino Tools 0.4.6 saved-log search, metadata and in-app text preview. Keep external
  opening and delete confirmation. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-saved-logs.md).

- Recover all 474 selected Central Dagster state files into a verified local archive. Pass an
  isolated restore and complete East/West history comparison. Preserve both H4 plan versions
  and the existing validity hold. Keep six unread Pacific files open. Verify normal West mirror
  execution and retain all original claims and fences.

- Add Dragino Tools 0.4.5 Settings navigation and timed discovery progress. Move Settings to
  the right end of the top bar and add Stop scanning. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-scan-feedback.md).

- Compare all 25 retained CVAT backend files with West through full hashes. Verify matching
  Central and Pacific review records and approval state. Recover the distinct retained H4 plan.
  Record current Map ancestry and retained claim guards. Keep incomplete history reads, mirror
  repair, and original-host retirement open.

- Select PostgreSQL 18 automatically for isolated SQL integration tests. Use one verified
  installation for server and client tools. Reject invalid explicit selections. Remove the
  unused local PostgreSQL 14 software and preserve its data directory.

- Add Dragino Tools 0.4.4 Device info read feedback. Show progress and separate read failures.
  Clear old values on a new attempt and keep raw console logging. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-read-feedback.md).

- Qualify the native COLMAP build from the approved Splat archive. Verify S3 readback, registry
  publication, and frame extraction from the published image. Record trainer image promotion
  and the dataset trial in [the Splat tracker](splat/TODO.md).

## 2026-10-18

- Complete the Splat configuration refactor and share local/server child Job rendering. Include
  frame-extractor dependencies in both context paths. Enforce trainer base-build ordering and
  explicit Git refs. Preserve scoped cleanup and expose storage, image, path, resource, and
  upload settings through profiles. Track native publication and training qualification in
  [the Splat tracker](splat/TODO.md).

- Continue Dragino Tools 0.4.3 with one owner for console command preparation, validation and
  guarded delivery. Reject invalid intervals and HEX. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-command-form.md).
  Install on the tablet, pass native checks and preserve app-owned files. Continue directly on
  the project fork.

- Publish the 14 queued Dragino app commits through 0.4.2 at `a11f59b`. Verify the published
  app guide and qualification records against local hashes. Confirm the IHV guide links on
  `main` and close the publication checklist. Keep sensor coverage and recovery limits open.

- Add Dragino Tools 0.4.2 with a separate live console log panel. Keep local controls visible
  and available without Bluetooth. Correct Pause/Resume labels and arrange form and output side
  by side in landscape. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-console-log.md).

- Add Dragino Tools 0.4.1 App settings and move language choices there. Rename the sensor
  controls to Sensor console and label its restart and view-switch actions. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-app-settings.md).

- Integrate Dragino Tools 0.4.0 around five direct pages. Remove Home, Bluetooth Overview and
  bottom tabs. Retain one Bluetooth owner across pages, scope discovery to the visible page,
  refresh saved logs on entry and preserve LA66 busy guards. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-integrated-navigation.md).

- Install the reviewed Dragino Tools 0.3.9 APKs on the tablet. Pass native Device info checks
  with zero console sends. Retain all 92 prior files and unchanged app-owned data. Only the
  Android-namespaced IDSCount metadata counter changes from 9 to 2. See the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-console-refactor.md).

- Build Dragino Tools 0.3.9 with one Bluetooth console owner and bounded response collection.
  Preserve all 57 saved C8FF fields in offline replay. Pass the Android tests, lint and APK
  builds. Keep tablet installation and fresh sensor verification open. See the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-console-refactor.md).

- Preserve symbolic links during IHV-UPLOAD bisync, initialization, and conflict quarantine.
  Add real-rclone regression checks for existing baselines and initialization. Deploy the fix
  through UniFi Teleport. Verify a completed normal run, both app links, and unchanged library
  bytes.

- Qualify two matching complete 256 KiB LA66 flash reads on SE01-LS-5 C8FF. Confirm its exact
  vendor application and retain the fresh 57-field BLE baseline. Keep field mapping and
  recovery open. Link the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-se01-flash.md).

- Format the project instructions and paired-context documents. Preserve all words, links, and
  table contents.

- Install Dragino Tools 0.3.8 and complete C8FF's combined live transition check. Repair
  duplicate connection requests and honor disabled auto-connect. Preserve the separate LA66
  coverage limits. See the [development index](sensors/DRAGINO_DEVELOPMENT.md).

- Install Dragino Tools 0.3.7 with connected Bluetooth devices pinned first and current status
  in each row. Remove the separate banner. Save SE01-LS-5's authenticated 57-field BLE baseline
  before OTA reset. Link the checks and remaining limits from the
  [development index](sensors/DRAGINO_DEVELOPMENT.md).

- Trace SDI-12 counter persistence and the OTA reset boundary. Bootloader v1.4 clears the
  application counter and join-state RAM addresses. Keep pre-reset capture and recovery open.
  See the
  [component audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/sdi12-v132-counter-persistence.md).

- Extend the SDI-12 offline comparison to 48 fields and record the remaining query sources.
  Distinguish configured DR from effective DR without assigning the earlier mismatch a cause.
  See the
  [component report](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/sdi12-v132-query-sources.md).

- Record B1F0 DR recheck: unchanged LA66 configuration bytes, 46 matching mapped fields after
  reset, and live authentication through the corrected PIN field. Keep full coverage open. See
  the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-dr-recheck.md).

- Add the [sensor guide](sensors/README.md) and [sensor tracker](sensors/TODO.md). Move sensor
  requirements from the root tracker and dashboard plan. Link firmware and database follow-ups
  to their owner and document directory contents, telemetry flow, and local evidence limits.

- Capture a fresh 105-field B1F0 BLE configuration and fix hexadecimal PIN input in Dragino
  Tools 0.3.6. Retain the data-rate difference against the earlier LA66 snapshot as open work.
  See the
  [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-fresh-ble-pin.md).

- Fix the macOS S3 recovery test with temporary mount directories. Test existing and missing
  directories for stale and absent mounts. Keep CLI path checks separate from recovery.

- Extend the SDI-12 configuration map to 46 named fields with an offline verifier. Preserve
  runtime-state and restore limits. Link the
  [component field-map guide](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/sdi12-v132-field-map.md)
  from the [Dragino development index](sensors/DRAGINO_DEVELOPMENT.md).

- Audit the three Map SKIP tasks and keep all three open and skipped. Replay the retained
  surface candidate: it still has 98,410 unsupported labels and 24,812 rendered gaps. Keep the
  integrity and publication holds. No new repair trial runs. See the
  [status audit](tmp/tasks/map/skip-task-audit-2026-10-18/README.md).

- Deploy the qualified wrapper-only credential repair for future sorter runs. Preserve all 59
  other runtime files, notification dispatch, workload settings, and retained Job/Pod
  identities. Native controls cover both upload outcomes and child success/failure. The full
  lint, build, and test targets pass with eight main-suite skips. See the
  [sorter repair](tmp/tasks/storage/sorter-credential-exclusion-2026-10-18/README.md).

- Delete the ten newly approved rclone credential versions with exact-version and ETag guards.
  Verify unchanged identities and complete hashes for all 162 other versions, including the
  eight original diagnostics. Retain credential rotation as a separate requirement. See the
  [cleanup record](tmp/tasks/storage/retained-credential-cleanup-2026-10-18/README.md).

- Qualify full internal-flash readback on SDI-12 sensor B1F0 with two matching 256 KiB passes.
  Keep full decoding, restore and other models open. Audit component records and IHV task
  tracking. Link the
  [component evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md)
  from the [development index](sensors/DRAGINO_DEVELOPMENT.md) and
  [firmware guide](sensors/FIRMWARE.md).

- Audit all 172 retained job-log versions with stable listings and complete hashes. Find ten
  additional rclone configurations containing the mounted S3 credentials. Preserve all objects,
  including the eight diagnostics from the approved cleanup. Request separate approval for
  these ten versions. Do not rotate credentials. See the
  [credential audit](tmp/tasks/storage/failure-bundle-credential-audit-2026-10-18/README.md).

- Qualify complete operator-managed PostgreSQL 16 startup on a separate synthetic block claim.
  Observe mount-time PGDATA mode `2770` become `2700` through existing Spilo startup. Preserve
  the database identity, proof row, complete file hashes, owners, and inodes. Leave production
  unchanged and retain the unknown historical permission actor as an open requirement. See the
  [startup control](tmp/tasks/sensors/timescale-operator-startup-2026-10-18/README.md).

- Configure artifact-upload resources through the existing scene settings. Preserve default
  manifests, profile precedence, and submission behavior. All 44 focused tests and the full
  lint, build, and test gate pass. Both independent reviews pass. Retain native qualification
  and natural host-load diagnosis as open requirements. See the
  [upload resource record](tmp/tasks/splat/artifact-upload-resources-2026-10-18/README.md).

- Audit sixteen Kubernetes failure-alert CronJobs without changing workloads or alert state.
  Identify fourteen missing archive configurations after checking referenced Secret key
  inventories. Retain paired runtime qualification and two host-side audits as follow-ups. See
  the [consumer audit](tmp/tasks/k8s/failure-alert-consumer-audit-2026-10-18/README.md).

- Remove one external `sed` process per placeholder escape from the shared renderer. Preserve
  literal values and replacement order on both Bash versions. The controlled public submitter
  now passes within its unchanged 20-second deadline. Retain natural host-load qualification as
  an open requirement. See the
  [diagnosis record](tmp/tasks/splat/scene-submitter-timeout-2026-10-17/README.md).

- Reproduce the Timescale permission failure on a separate block claim. Qualify normal SQL
  restarts after existing startup permission commands. Compare `Always` and `OnRootMismatch`
  mount policies. Preserve the production writer and retain the unproven historical actor as an
  open requirement. See the
  [control record](tmp/tasks/sensors/timescale-permission-prevention-2026-10-17/README.md).

## 2026-10-17

- Remove only the two approved mirror credential versions. Verify unchanged identities and
  complete hashes for all eight diagnostic files. Do not rotate credentials. See the
  [cleanup record](tmp/tasks/storage/mirror-credential-cleanup-2026-10-17/README.md).

- Restore audited SMTP alerts in the S3 mirror through native rclone-and-Python images. Qualify
  deliberate failure, SMTP acceptance, and complete diagnostic readback. Exclude temporary
  credentials from future bundles. Apply the reviewed CronJob patch while preserving all other
  specification fields. Inventory two retained credential files for approved cleanup. See the
  [SMTP record](tmp/tasks/storage/s3-mirror-smtp-2026-10-17/README.md).

- Audit two historical mirror hours with current checkpoints and unknown-device accounting.
  Confirm 3,861 known source field identities remain absent from SQL across stable repeated
  reads. Preserve both stores and original count tables. Record a separate bounded repair in
  the TODO. See the
  [coverage audit](tmp/tasks/sensors/late-reading-audit-2026-10-17/README.md).

- Qualify the unchanged 100m Timescale readiness probe under bounded SQL load reaching 0.559
  CPU. All 23 direct checks pass within 0.8 seconds. Natural counters add 74 successes and zero
  failures. Preserve the writer allocation, role, specifications, and regional streams. See the
  [qualification record](tmp/tasks/sensors/timescale-qualification-2026-10-17/README.md).

- Qualify all 26 main-source image publications in pipeline 89475 at `b30ce520`. Verify every
  immutable receipt, all nine native Job UIDs and terminal states, and seventeen image reuses.
  Preserve all 77 workload identities and application capacity. Close the GPU, STT, package
  revision, inventory, and nonreproducing Collectors timeout follow-ups. Retain failure history
  in the [matrix record](tmp/tasks/dev/image-pipeline-matrix-2026-10-17/README.md).

- Publish Dragino Android coverage analysis, tablet validation and LA66 installation results in
  their component GitLab repositories. Add the
  [development index](sensors/DRAGINO_DEVELOPMENT.md) and link the IHV guides to published
  records. Retain full configuration and USB reliability qualification as open work.

- Review 45.15 GB of local scratch material. Delete 5,900 reviewed stale copies and caches,
  totaling about 910 MB. Promote 34 test snapshots, one runtime image input, and the workspace
  policy. Untrack all 1,432 temporary entries and ignore the complete tree. Preserve retained
  local bytes and unrelated index entries. All 133 affected tests pass. See the
  [review record](tmp/tasks/dev/tmp-triage-2026-10-17/README.md).

- Measure twenty hours of natural Timescale readiness: about 14,400 successful probes, zero
  failures, and latency within the one-second histogram bucket. Retain heavier-load
  qualification. Correct whitespace in 39 concurrent Markdown edits without changing any
  non-whitespace byte. See the
  [maintenance record](tmp/tasks/k8s/maintenance-during-publication-2026-10-17/README.md) and
  [format record](tmp/tasks/dev/concurrent-markdown-format-2026-10-17/README.md).

- Verify all 39 firmware guide links. Publish a complete rebuilt Mac archive with file modes
  and the omitted runtime link. Verify full readback, guarded extraction, and the restored
  signature. Preserve the installed app and original S3 objects. See the
  [audit record](tmp/tasks/sensors/firmware-guide-links-2026-10-17/README.md).

- Confirm missing credential regions in the inspected SDI-12, SE01 and SE0X firmware images.
  Confirm separate SDI command tables and prepare a read-only Android bench probe. Live
  qualification remains pending. See the
  [coverage investigation](tmp/tasks/sensors/la66-config-coverage-2026-10-17/README.md).

- Use the public West endpoint for local failure diagnostics loaded from the cluster Secret.
  Preserve explicit overrides, internal routing, local bundles, and native build ownership.
  Verify the approved six-file upload by complete readback. Regenerate the development
  ConfigMap from the reviewed source helper. See the
  [diagnostic record](tmp/tasks/k8s/public-failure-diagnostics-2026-10-17/README.md).

- Synchronize sensor generator prose with the existing export and analysis notebook edits.
  Change ten Markdown constants and preserve all notebook bytes. All fifteen sensor notebooks
  reproduce exactly. See the
  [sensor generator record](tmp/tasks/notebooks/sensor-generator-prose-2026-10-17/README.md).

- Synchronize Nerfstudio generator prose with the existing notebook edits. Update only three
  generated Markdown IDs in the notebook. Preserve every cell source and code cell. The
  reproducibility checks pass. See the
  [notebook record](tmp/tasks/notebooks/nerfstudio-generator-prose-2026-10-17/README.md).

- Add safe CVAT backup connection diagnostics with SQLSTATE, node, and attempt timestamps.
  Verify credential exclusion through the native runtime and activate only the code reference
  and node field. Preserve all backup guards and the original failure. See the
  [diagnostic record](tmp/tasks/storage/recovery/cvat-backup-connection-diagnostics-2026-10-17/README.md).

- Qualify the natural East Dagster backup with 100,544 matching files, receipt readback,
  retained versions, and inactive alerts. Close the tenant exec timeout after both transport
  controls pass, with its cause unproven. Publish watcher fixture PID files atomically. Close
  the separate nonreproducing deadline issue with its cause unproven. See the
  [maintenance record](tmp/tasks/k8s/maintenance-during-publication-2026-10-17/README.md).

- Restore a fresh East CVAT coordinated backup with one guarded retry of the unchanged Job
  template. Verify the writer identity, source interval, exact encrypted object versions, and
  private ACLs. Both custom backup alerts clear. All 77 controller identities and
  specifications remain unchanged. Retain the original failure and its open diagnosis. See the
  [recovery record](tmp/tasks/storage/recovery/cvat-backup-recovery-2026-10-17/README.md).

- Share scene CPU and memory defaults across local templates and server child Jobs. Select
  local scratch storage and runner resources through the same scene configuration. Preserve
  default manifests, GPU behavior, profile precedence, and submission order. Native scene
  qualification remains open. See the
  [scene resource record](tmp/tasks/splat/scene-resource-configuration-2026-10-17/README.md).

- Select native build helper images through the shared runtime-image owner. Remove the AWS CLI
  and build-tools image literals from both Splat build templates. Preserve the current defaults
  and stage commands. Include consumed overrides in publication tags. Native qualification
  remains open. See the
  [helper record](tmp/tasks/splat/image-build-helper-images-2026-10-17/README.md).

- Move native image-build CPU and memory defaults into shared resource configuration. Accept
  tenant profile and exported values through the existing renderer. Preserve default manifests,
  equal requests and limits, legacy templates, and builder cleanup. Include consumed resource
  inputs in publication tags. Native Splat qualification remains open. See the
  [resource record](tmp/tasks/splat/image-build-resources-2026-10-17/README.md).

- Parameterize the three Splat image names and Job prefixes through shared configuration.
  Preserve existing defaults, normalized run identities, and trainer base-image links. Reject
  enabled Job-name collisions before submission. Verify long prefixes, both review axes, and
  the full gate. See the
  [naming record](tmp/tasks/splat/image-build-names-2026-10-17/README.md).

- Move 16 Splat image-build defaults into shared configuration. Accept partial tenant profiles
  and exported overrides through the public builder. Preserve required-input errors, context
  selection, and stage order. Verify two tenant profiles, both review axes, and the full gate.
  See the [profile record](tmp/tasks/splat/image-build-configuration-2026-10-17/README.md).

- Honor the configured Kaniko executor image in both Splat build templates. Keep the existing
  default in the shared Kubernetes image owner and reuse it from MCP. Verify public builder
  paths, dependency pins, and the full repository gate. Keep the broader Splat refactor open.
  See the
  [executor slice record](tmp/tasks/splat/executor-image-parameterization-2026-10-17/README.md).

- Parameterize Splat archive uploads and both scene upload modes through shared configuration.
  Preserve legacy name overrides, stage ordering, resource guards, and scoped Job operations.
  Verify two tenant profiles with native uploads and S3 checksum readback. Keep the broader
  Splat refactor open. See the
  [upload slice record](tmp/tasks/splat/build-context-parameterization-2026-10-17/README.md).

- Correct the Alert Audit Backup age package revision after both native build attempts reject
  the unavailable exact pin. Verify the package arguments against the pinned base repositories.
  Keep every other Dockerfile byte. Native publication remains open. See the
  [package revision record](tmp/tasks/dev/alert-audit-package-revision-2026-10-17/README.md).

- Resolve the STT NeMo and adapter pins together after separate installs create an incompatible
  dependency graph. Preserve the direct pins and final dependency check. Retain the original
  native failures and an offline regression. Native publication remains open. See the
  [STT record](tmp/tasks/dev/stt-dependency-resolution-2026-10-17/README.md).

- Give pre-build namespace inventories sixty seconds after the full response exceeds twenty
  seconds in CI. Retain per-request and cancellation bounds. Verify expiry still blocks new
  builds and retain the original failures. Full publication remains open. See the
  [inventory record](tmp/tasks/dev/ci-inventory-timeout-2026-10-17/README.md).

- Extend the MCP image upload attempt budget from one hour to two hours after a healthy GPU
  transfer reaches the old limit. Add scaled positive and negative controls. Keep the outer
  builder wait, Job deadline, and cancellation owners. Full native publication remains open.
  See the [budget record](tmp/tasks/dev/mcp-publish-budget-2026-10-17/README.md).

- Activate the protected default-branch image pipeline for 26 native-builder images. Verify
  Operations publication, unchanged-image reuse, cancellation, and timeout cleanup. Retain
  receipts and failure history. Deploy no application image. See the
  [completion record](tmp/tasks/dev/image-push-pipeline-finish-2026-10-16/README.md).

- Capture notebook cell timings under normal and restricted access. Retain the measurements and
  reviewed scratch-tool patch. Keep the original intermittent timeout open. See the
  [timing record](tmp/tasks/sensors/notebook-execution-timeout-2026-10-17/README.md).

## 2026-10-16

- Prepare and replay a terminal-Pod exclusion for the shared waiting alert. Preserve failure
  history and other tenants' behavior. Skip deployment at our request after confirming the
  tenant RBAC restriction. Retain the candidate and evidence. See the
  [verification record](tmp/tasks/k8s/terminal-pod-waiting-alerts-2026-10-16/README.md).

- Release 3 CPUs and 4032 MiB from excess public Influx API and SQL probe reservations. Retain
  every replica and the database cache. Restore the Timescale writer after invalid PGDATA
  permissions block SQL, bridge progress, and regional streaming. Apply the approved writer
  resize and verify recovery, eight service checks, and public reads. See the
  [capacity and recovery record](tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).

- Prepare a GitLab push pipeline for 26 native-builder review images and a scoped project
  runner. Reuse content tags, retain image digest receipts, and leave image deployment
  separate. Install and enable project runner 2458 after review and 26 service-account
  permission checks. All 76 existing application workloads retain their UIDs and specs.
  Controlled publication, artifact retrieval, and cross-push reuse pass. Default-branch
  activation and cancellation checks remain open. See the
  [pipeline record](tmp/tasks/dev/image-push-pipeline-2026-10-16/README.md).

- Qualify the next scheduled S3-to-CephFS mirror. Verify native success, normal Lease release,
  current alert recovery, the original claim, and eight retained recovery hashes. Keep the
  original failure archive. See the
  [acceptance record](tmp/tasks/storage/s3-mirror-natural-2026-10-16/README.md).

- Document general firmware checks and LA66 OTA updates for the IHV sensor fleet. Link the
  device inventory with recorded firmware. Keep dated upgrade findings and package inspection
  results in task records. Cover host setup, image roles, verification, and rollback. See the
  [procedure](sensors/FIRMWARE.md).

- Compare all 14 recorded Dragino sensor firmware versions with public release folders.
  Identify SDI-12 units 1-3 as upgrade candidates, retain per-device evidence and locations,
  and leave firmware changes for separate field work. See the
  [firmware audit](tmp/tasks/sensors/dragino-firmware-audit-2026-10-16/README.md).

- Record RTK solution status and correction age without requiring approval for those fields.
  Keep observed position conflicts and other quality gates. Accept verified older reports
  without changing their source bytes. Verify independent RGB and spectral preflights and start
  both private diagnostic processors. Deploy approved `6afae641` to both Dagster services and
  their launchers. Verify native policy, complete runtime sources, application health, seven
  fresh daemon heartbeats, and protected state. Capture quality trials remain open. See the
  [rollout record](tmp/tasks/map/ODM_RTK_RECORD_ONLY_ROLLOUT_2026-10-16.md).

- Compare four completed June captures through twelve saved files and 36 fresh native windows.
  Confirm three matching option sets and four passing shot, GPS-error, and sampled coverage
  screens. Record visible canopy distortion without changing parameters or reopening July 3.
  See the [cross-set review](tmp/tasks/map/ODM_CROSS_SET_REVIEW_2026-10-16.md).

- Skip July 3 RGB repair experiments at our direction. Prioritize results across sets with
  recorded settings and source coverage. Preserve the current parameters and case holds. See
  the [cross-set review](tmp/tasks/map/ODM_CROSS_SET_REVIEW_2026-10-16.md).

- Test a depth-supported RGB point subset with unchanged native texturing and rendering. Reduce
  unsupported labels to 98,410, but retain the failed repair after new gaps and remaining smear
  failures. Preserve all source and publication holds. See the
  [surface test](tmp/tasks/map/rgb-depth-surface-test-2026-10-16/README.md).

- Isolate geometric rejection at every unsupported RGB candidate pixel with exact native
  comparisons. Image masks and color filtering do not explain the missing area. Sparse
  photographic tracks leave support there unresolved. Preserve repair and publication holds.
  See the [support record](tmp/tasks/map/rgb-photographic-support-2026-10-16/README.md).

## 2026-10-15

- Reproduce the RGB smear in retained native UV mappings and isolate one affected triangle.
  Native replay isolates nadir-mode view selection with unchanged geometry. Strict mode leaves
  the face untextured. A one-variable native follow-up confirms vertex occlusion rejects its
  front-facing views. Native geometry tests find folded surfaces before cleanup. A heightfield
  trial with all eleven possible local views still fails source coverage and smear checks. No
  repair is accepted. Preserve source and publication holds. See the
  [isolation record](tmp/tasks/map/rgb-texture-isolation-2026-10-15/README.md).

- Establish a fast six-crop RGB texture comparison and project the retained native mesh onto
  the failure window. Preserve the visual and source-position holds while narrowing the meshing
  and texturing investigation. See the
  [comparison record](tmp/tasks/map/rgb-texture-comparison-2026-10-15/README.md).

- Recover the failed nightly S3-to-CephFS mirror with verified finite intake and sorted
  cohorts. Release the Lease normally, clear current mirror alerts, and retain replaced files
  and prior failures. Exclude the unqualified former host from future mirror Jobs. See the
  [recovery record](tmp/tasks/storage/s3-mirror-recovery-2026-10-15/README.md).

- Deploy the verified Job UID, metadata-retry, and canonical-source fixes across shared Dagster
  services and the run launcher. Verify native contracts, all source hashes, application
  health, and preserved claims, Jobs, run records, and quality holds. See the
  [rollout record](tmp/tasks/map/ODM_IDENTITY_ROLLOUT_2026-10-15.md).

- Diagnose the local Kubernetes SDK failure against the captured API certificate chain.
  Reproduce both missing key identifiers and verify a compliant local SDK control. Retain
  strict verification while cluster issuer repair remains required. See the
  [record](tmp/tasks/map/LOCAL_KUBERNETES_TLS_2026-10-15.md).

- Verify the completed RGB processor, full upload check, and publication gates. Retain its
  registration hold after native detail checks reveal northeast texture stretching. Preserve
  source images and prior catalog records. See the
  [raster review](tmp/tasks/map/ODM_RGB_RASTER_REVIEW_2026-10-15.md).

- Reuse cataloged physical sources before cached ODM registration. Preserve source annotations,
  bind real lineage, and reject ambiguous source URIs before catalog writes. See the
  [record](tmp/tasks/map/ODM_CANONICAL_SOURCE_BINDING_2026-10-15.md).

- Verify the complete June 22 group against native headers, clocks, MRK records, and canonical
  source IDs. Verify its completed metadata-only preflight while retaining the spectral hold.
  See the [record](tmp/tasks/map/ODM_SPECTRAL_FOLLOWUP_2026-10-15.md).

- Bind optional ODM Job UIDs to creation responses and archive prior identities before retry.
  Preserve verified cache UIDs and handle same-name recreation without carrying a stale UID.
  See the [record](tmp/tasks/map/ODM_JOB_UID_CONTRACT_2026-10-15.md).

- Hold the June 22 spectral output at 83/94 shots after verified native processing and upload.
  Record raster comparisons and unchanged catalog records. Retain the failed RGB mount attempt
  and start a reviewed continuation with verified cache, preserved history, and separate hosts.
  See the [record](tmp/tasks/map/ODM_RGB_CONTINUATION_2026-10-15.md).

## 2026-10-14

- Recover the June 22 spectral trial through the native metadata retry owner. Preserve its
  canonical source ID, original failed Job, and approval fields. Verify the fresh preflight and
  actual processor admission. Record the later RGB failure and keep raster qualification open.
  See the [record](tmp/tasks/map/ODM_SPECTRAL_FOLLOWUP_2026-10-15.md).

- Add explicit recovery when ODM metadata fails before a processor exists. Require a matching
  versioned preflight and retry token. Preserve original failures and keep the verified cache
  identity through later processor retries. See the
  [record](tmp/tasks/map/ODM_METADATA_STAGE_RETRY_2026-10-14.md).

- Deploy explicit native RGB selection and retain the 48-hour local processor limit. Start RGB
  and multispectral trials after source review. Recover the controller with an append-only S3
  journal after matching conditional updates fail. Preserve original sources, Jobs, and quality
  holds. See the [record](tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md).

- Deploy the saved-plan path fix in one verified Dagster image across the webserver, daemon,
  and run launcher. Native tests preserve all three position-review holds after plan writes.
  Retain original claims, run records, schedules, and admission state. Keep real RGB and
  multispectral quality qualification open. See the
  [rollout record](tmp/tasks/map/ODM_PLAN_ROLLOUT_2026-10-14.md).

- Close the stale map dashboard-route task after 30 live HTTP/HTTPS controls and anonymous
  chart checks pass. Correct the ThingsBoard access summary. The October 13 runtime repair
  remains deployed. See the [verification](tmp/tasks/map/thingsboard-routes-2026-10-14.json).

- Refresh ODM admission evidence. No processor Jobs or current approval manifest can exercise
  the new-product checks. Record the deployed saved-plan path failure and its rollout task; the
  repository regression tests pass. Keep quality qualification open. See the
  [evidence](tmp/tasks/map/odm-policy-admission-2026-10-14.json).

## 2026-10-13

- Repair headerless public dashboard routing and update HTTPS access links. Stop Coder and its
  PostgreSQL processes while retaining all original claims. Recover the verified 96,984-file
  East Dagster receipt, preserve the mismatched report version, and clear both backup alerts.
  Reconcile report changes before daily destination verification. See the
  [record](tmp/tasks/k8s/stack-repair-2026-10-13/README.md).

- Retain the scoped CVAT autoscaler exclusion after fresh readback confirms both quarantine
  taints. Keep the October 19 review date and existing workload guards. Normal client and
  workload qualification remain blocked. See the
  [review](tmp/tasks/k8s/cvat-node-review-2026-10-13.md).

- Qualify the deployed InfluxDB candidate against the recovered Flux bulk-replay workload. Two
  original-engine controls reproduce the exact duplicate. The candidate passes 20,724 identity
  queries, ten cache snapshots, and full-week parity. Preserve production and all original
  claims. Remove the native fixtures normally. See the
  [record](tmp/tasks/sensors/influxdb/flux-qualification-2026-10-13.md).

## 2026-10-12

- Correct the sensor CSV worker-survival test to wait for actual child launch. Hold the real
  worker until its notebook caller exits, then verify native completion and cache readback.
  Keep production worker code unchanged.

- Clear stale failed-Job and unused disruption-budget alerts. Correct OOM event timing and
  review due node exclusions. Complete frozen East readback, repair delayed ChirpStack storage
  checks, and mitigate CVAT autoscaler placement on a quarantined host. Keep API CPU requests
  equal to their limits at 2 CPU. Preserve data, cache, exclusion memberships, and alert
  thresholds. See the [record](tmp/tasks/k8s/alert-reconciliation-2026-10-12.md).

- Recover regional Map copies onto the current database history with retained original claims.
  Restore verified Influx and Central S3 backups, repair the Mac watchdog data-path check, and
  preserve complete email state through compressed annotation storage. Keep credentials,
  thresholds, existing data, and active disruption budgets intact. See the
  [record](tmp/tasks/k8s/four-service-recovery-2026-10-12.md).

- Resume primary InfluxDB through independent writer-lock verification. Reconcile the bridge's
  standby-first read route and bound weekly reverse counts into complete six-hour queries.
  Publish and deploy the corrected runtime image. Restore reverse reconciliation and preserve
  credentials, probes, original claims, and recovery archives. See the
  [record](tmp/tasks/sensors/influxdb/primary-health-2026-10-12.md).

- Retry the isolated Flux duplicate-row qualification after authentication recovers. Pod
  admission passes. A backup mount timeout and a changed-node reader deadline prevent
  execution. Remove both readers, controls, and their isolated NetworkPolicy normally. Preserve
  production specifications, original claims, and the cache-drain mitigation. Record the
  pre-existing primary health-probe restart cycle as a bounded recovery task. Duplicate-row
  prevention remains open. See the
  [retry](tmp/tasks/sensors/influxdb/flux-reproduction-retry-2026-10-12.md).

- Bound the Flux duplicate-row qualification attempt. Job and Pod admission time out before
  reader creation, so no engine prevention result qualifies. Verify reader-resource absence,
  preserved production controllers and Pods, unchanged Services, and all original claims. Keep
  the cache-drain mitigation and existing prevention task. See the
  [attempt](tmp/tasks/sensors/influxdb/flux-reproduction-admission-2026-10-12.md).

- Close Map/ThingsBoard and TimescaleDB regional recovery under the revised acceptance scope.
  Correct stale Map backup guidance using the qualified 107-table, 42-sequence restore. Close
  the GPU05 notebook investigation by disposition and retain its scoped exclusion. Preserve
  actual promotion and node-reuse checks without new drills or outage diagnosis. See the
  [closeout](tmp/tasks/storage/recovery/native-regional-and-notebook-closeout-2026-10-12.md).

- Close CVAT database regional copies and ChirpStack regional recovery under our revised
  acceptance scope. Retain qualified replication, restore, upgrade, backup, and monitoring
  evidence. Remove drill, continuity, and natural aged-pruning proof requirements without
  claiming those omitted checks passed. See the
  [closeout](tmp/tasks/storage/recovery/regional-acceptance-closeout-2026-10-12.md).

- Close CVAT cloud-copy and coordinated recovery qualification. Verify the first natural East
  capture, all 217 exact cloud bodies, both private receipts, and the complete encrypted
  bundle. Preserve the qualified East/Central application proof and keep production failover
  separate. See the
  [record](tmp/tasks/storage/recovery/cvat-natural-capture-closeout-2026-10-12.md).

## 2026-10-11

- Upgrade ChirpStack production PostgreSQL from 14.18 to 18.6. Preserve all 40 tables, roles,
  passwords, sequences, the old volume, and six other running services. Verify fresh stored
  traffic and encrypted off-host cutover backups. See the
  [record](tmp/tasks/storage/recovery/chirpstack-postgres18-upgrade-2026-10-11.md).

- Retire old Dagster report mirroring at our request. Stop the active copy job and preserve
  existing objects, versions, and claims. Retain the tested bounded Central version listing
  repair. See the [record](tmp/tasks/storage/dagster-report-mirroring-retired-2026-10-11.md).

- Complete East report readback for all 70,221 frozen versions, 194.25 GB, and all 14 captured
  older versions. Verify the complete retained proof, preserve all source claims, and remove
  both completed readers. Keep Central completion and update scheduling open.

- Format retained sensor notebook task documents and add headings to standalone excerpts.
  Preserve all notebook code, saved outputs, prose, and Python example syntax trees.

- Remove the unrelated Mantras worker investigation from the IHV backlog. Clarify that the
  ChirpStack build ran on Joseph's Mac and retain the observed worker exit as historical
  evidence.

- Replace the expired ThingsBoard archive verifier and resume replay. Close five retained
  metadata deliveries with exact stored values and audited settlement; preserve all source
  frames.

- Deploy ChirpStack 4.19.2 with the DevStatus and persistent MQTT session repairs. Verify fresh
  stored uplinks and preserve all nine other Compose containers.

- Build ChirpStack 4.19.2 with tested MQTT 5 session expiry and the retained DevStatus repair.
  Verify 158.20 GB of East report bodies and start one bounded continuation from that
  checkpoint.

- Add matric/temperature column-splitting examples to both sensor notebooks and saved Hub
  copies. Show separate numeric fields and matric-only selection from cached hourly tables. See
  the [record](tmp/tasks/notebooks/sensor-table-recipes-2026-10-11.md).

- Complete Central coordinated CVAT recovery for the retained nine-task point. Private bundle
  and cloud readback, PostgreSQL 18.6 replay, all 414 frames, annotations, a disposable write,
  and dataset export pass. Extend the existing guarded publisher to Central. Keep the first
  natural East capture and production promotion open.

- Complete the Central CVAT cloud copy and independent destination-only readback for all 217
  exact versions and 755,365,180 bytes. Close the cloud-copy gate while keeping coordinated
  application recovery and the first natural capture open. See the
  [record](tmp/tasks/storage/recovery/cvat-central-qualified-copy-2026-10-11.md).

- Recover five original MQTT sessions from fresh East ChirpStack backups. Retain the missing
  MQTT 5 session result and qualify expiry controls. Stop both brokers cleanly and remove all
  fixtures. Preserve production and keep complete client traffic and outage recovery open. See
  the [record](tmp/tasks/storage/recovery/chirpstack-session-recovery-2026-10-11.md).

- Read large East report objects through bounded, exact-version ranges. Discard interrupted
  segments before retry and preserve complete-file hashes, deadlines, and checkpoint guards.
  Qualify native samples and independent readback, remove the fixture, and start one changed
  reader from 386 verified files. Keep full readback open. See the
  [record](tmp/tasks/storage/regional-s3-report-range-readback-2026-10-11.md).

- Complete shared Map logical recovery from the retained 107-table backup. The final native
  restore passes all data and application checks, exits zero in all four containers, and stops
  cleanly. Independent private evidence and source-preservation checks pass. Remove the final
  fixture and close its task. Hold the failed large-object report scan for bounded range reads.
  See the [Map record](tmp/tasks/storage/map-sequence-complete-recovery-2026-10-11.md).

- Verify all Map destination data and native application consumers from the complete backup.
  Retain independent private evidence and the failed STAC shutdown result. Qualify the guarded
  shutdown correction and remove three stopped fixtures. Keep final native completion open. See
  the [record](tmp/tasks/storage/map-sequence-complete-recovery-2026-10-11.md).

- Add private version-pinned checkpoints to East report readback. Retain the captured inventory
  before body reads and resume only completed reads that pass exact proof checks. Preserve the
  full selection, West transport block, deadlines, credentials, and migration gates. See the
  [record](tmp/tasks/storage/regional-s3-report-resumable-readback-2026-10-11.md).

- Retain the complete Map backup with explicit state for all 42 sequences. Qualify native
  sequence replay, full East ciphertext readback, and decryption. Keep isolated table and
  application recovery open. See the
  [record](tmp/tasks/storage/map-sequence-complete-recovery-2026-10-11.md).

- Add optional data-cleaning and table-manipulation tutorials to both sensor notebooks. Explain
  quality checks, missing values, repeated keys, filters, grouping, joins, reshaping, and
  derived outputs. Update both saved Hub copies. See the
  [record](tmp/tasks/notebooks/sensor-table-recipes-2026-10-11.md).

- Qualify complete Map source verification and retain the encrypted 107-table backup in East.
  Verify every retained artifact and complete restore catalog parity. Keep destination data and
  consumer checks open after identifying 16 missing sequence values. Remove all seven stopped
  fixtures while preserving production and all claims. See the
  [recovery record](tmp/tasks/storage/map-complete-parallel-recovery-2026-10-11.md).

- Complete the CVAT production upgrade to PostgreSQL 18.6 and pgAudit 18.0. Qualify fresh East
  and Pacific physical copies against all 69 tables, 64 sequences, roles, owners, and grants.
  Preserve all original claims and the stopped PostgreSQL 15 directories. Restore application
  workers and schedules. Update daily capture identity and include identity sequences in its
  fingerprint. See the
  [upgrade record](tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

- Add tool overviews to the sensor analysis and export notebooks. Explain library roles, data
  flow, memory use, and file formats. Update both Hub copies while preserving code and saved
  state. See the [record](tmp/tasks/notebooks/sensor-notebook-tools-2026-10-11.md).

- Add code comments and command explanations throughout the sensor export notebook. Clarify
  progress, output files, and the seven-day discovery limit. Preserve the saved Hub settings
  and outputs. See the [record](tmp/tasks/notebooks/sensor-export-explanations-2026-10-11.md).

- Add comments and command explanations throughout the sensor analysis notebook. Update the
  saved Hub copy while preserving its CSV choice and results. See the
  [record](tmp/tasks/notebooks/sensor-analysis-explanations-2026-10-11.md).

- Avoid an empty result-pipe wait after a Job completion observer exits. Preserve terminal
  status, diagnostics, and child cleanup. The seven focused waiter cases pass.

- Restore the fresh CVAT recovery point into a separate PostgreSQL 18.6 production directory.
  Verify complete data, roles, grants, backend files, locale, and clean shutdown. Restore West
  server placement after a restart causes readiness timeouts. Production remains on 15.2 until
  guarded cutover and regional reseeding. See the
  [upgrade record](tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

- Cache sensor CSV preparation on disk and resume completed stages after kernel or server
  restarts. Read each CSV once, partition selected rows in bounded batches, and retain daily
  decode checkpoints and summary tables. Update the saved analysis notebook and its shared
  runtime. See the [record](tmp/tasks/notebooks/sensor-analysis-cache-2026-10-11.md).

- Qualify CVAT PostgreSQL 18.6 application recovery and a fresh physical standby. Verify all
  414 original frames, annotation write/export, complete replica parity, and verified TLS. The
  guarded source update passes server validation. Production cutover remains open. See the
  [upgrade record](tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

- Prepare the CVAT PostgreSQL 18.6 and pgAudit 18.0 candidate from verified source archives.
  Correct native startup directory ownership after an isolated failure. Stop Job waits on
  verified terminal failure and reap owned observers. Production remains on 15.2 until full
  recovery, application, TLS, and regional reseeding checks pass. See the
  [upgrade record](tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

- Retire the verified-stopped legacy Map replacement Pod through normal guarded deletion. Pause
  legacy reconciliation and preserve the controller, wildcard fence, quarantine, all 52 claims,
  and production routing. Retain the failed hibernation result. Original-host process stop and
  history reconciliation remain open. See the
  [retirement record](tmp/tasks/storage/recovery/quarantined-controller-retirement-2026-10-11.md).

- Add bounded streaming verification for complete Map recovery. Preserve the existing table
  fingerprint contract and duplicate rows. Replace the database-side sort with local chunk
  ordering and correct the audit filter to include PgSTAC. One bounded native probe logs 106
  completed-table summaries before its unchanged verifier deadline. Keep the prepared capture
  held. Full verification, complete retained backup, and restore remain open. See the
  [record](tmp/tasks/storage/map-complete-streaming-verification-2026-10-11.md).

- Enable daily coordinated CVAT recovery capture through existing namespace Secrets. Verify all
  217 East cloud versions and the encrypted matching bundle. Restore all 69 tables, complete
  roles, sequences, and 25 backend files on disposable storage. Preserve source resources and
  the Central retry hold. The first natural run and application drill remain open. See the
  [record](tmp/tasks/storage/recovery/cvat-recurring-capture-2026-10-11.md).

- Upgrade both production InfluxDB servers to the qualified `2.9.1-ihv.1` image after verified
  current encrypted recovery copies. Preserve existing namespace credentials and workload
  settings. Fresh ingestion, public reads, replication, zero queue gauges, and the natural
  watchdog pass. Separate engine image ownership from resource tuning to prevent a downgrade.
  See the [production record](tmp/tasks/sensors/influxdb/production-upgrade-2026-10-11.md).

- Qualify InfluxDB 2.9.1 backup tools with the existing namespace Secrets. Native checks
  preserve plaintext-token and hashed-token metadata access, reject an invalid token, and
  preserve source hashes. Fix driver temporary-file cleanup by scoping the server's temporary
  directory. Activate all four CronJobs through guarded image and pull-Secret patches. Exact
  readback preserves every other setting. Production database images stay unchanged. See the
  [tool upgrade record](tmp/tasks/sensors/influxdb/backup-tools-2026-10-11.md).

- Qualify the InfluxDB candidate against a complete captured copy. Both 87-window comparisons
  pass before and after hashed-token backup restore. A focused native Job passes mixed-version
  replication and pristine physical rollback. Preserve the failed bulk Job and its successful
  comparison evidence. Current production recovery and rollout remain open. See the
  [candidate record](tmp/tasks/sensors/influxdb/engine-candidate-2026-10-11.md).

- Publish the complete native InfluxDB candidate with pinned UI and Swagger inputs. Verify
  preserved base layers and runtime configuration, plus fresh entrypoint, CLI, real JavaScript,
  and API checks. Correct the build probe's metadata-file selection. Restored-copy and
  production qualification remain open. See the
  [candidate record](tmp/tasks/sensors/influxdb/engine-candidate-2026-10-11.md).

- Add a native InfluxDB 2.9.1 idle-queue regression and shutdown patch. Reproduce a completed
  compaction with a stale queue after the real shard-free path. The patched source clears it
  without changing TSM bytes or hiding single-file tombstone work. All 23 race tests pass on
  Darwin and Linux. Complete image and production qualification remain open. See the
  [candidate record](tmp/tasks/sensors/influxdb/engine-candidate-2026-10-11.md).

- Archive the historical sensor count investigation after 31 bounded read queries. February
  monthly, daily, mapped, and equivalent Pacific counts agree at 6,193,912. Keep daily batches
  authoritative and require a fresh mismatch before another investigation. The historical cause
  remains unproven. See the
  [disposition](tmp/tasks/sensors/influxdb/count-interval-disposition-2026-10-11.md).

- Close reference PDF extraction after native overlay publication and CUDA acceptance. Verify
  55 production points across six sources. Preserve source PDFs, outside point hashes, and 738
  other checkpoint entries. Resume the guarded nightly writer with the qualified immutable
  image. Automatic OCR remains disabled. See the
  [qualification record](tmp/tasks/mcp/reference-extraction-2026-10-10.md).

- Close the bounded Dragino history check with a candidate-only disposition. Verify five
  natural SE01 frames, unchanged codecs, native renderer guards, and all 40 retained candidates
  in both stores. Preserve SDI and canonical-replay reopening conditions. Record pending
  ThingsBoard metadata deliveries in the existing production-recovery task. See the
  [disposition](tmp/tasks/sensors/chirpstack/dragino-history-disposition-2026-10-11.md).

## 2026-10-10

- Stop the complete Map capture after its row-verification query timeout. Record exit one and
  unchanged source identities. Capture missing PgSTAC audit coverage from the same snapshot.
  Remove unused scratch resources with identity guards. Hold another capture until verification
  changes. No retained backup or complete restore qualifies. See the
  [recovery record](tmp/tasks/storage/map-complete-logical-recovery-2026-10-10.md).

- Start one bounded native logical capture of the complete shared Map database. Preserve all
  consumer scopes and existing credentials. Verify the native transport and local-scratch
  preflight. Keep complete backup retention, restore, parity, and consumer acceptance open. See
  the [recovery record](tmp/tasks/storage/map-complete-logical-recovery-2026-10-10.md).

- Qualify the Central full backup against all 87 captured-prefix windows. Verify complete raw
  evidence, preserve all 1,214 historical full-backup files outside retention, and resume the
  original daily schedule with guarded readback. Keep claim identity, source, and retention
  unchanged. See the
  [qualification record](tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

- Record the bounded reference-extraction publication blocker. The corrected native publisher
  reaches its deadline, and the tag remains absent. Preserve prepared acceptance and recovery
  controls. No production index changes. See the
  [record](tmp/tasks/mcp/reference-extraction-2026-10-10.md).

- Deploy CVAT regional database monitoring. The restricted role reaches both replicas, and
  Prometheus loads six healthy alerts. Add the required rule selector and email scope labels.
  Recovery drills remain open. See the
  [closeout](tmp/tasks/storage/recovery/cvat-monitoring-closeout-2026-10-10.md).

- Reduce the active TODO backlog from 26 to 20 rows. Retire three inactive follow-ups and
  consolidate duplicate cleanup and recovery requirements. Preserve incomplete migrations,
  claims, fences, and all original requirements. See the
  [closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-10.md).

- Reconcile PostGIS core, topology, and Tiger SQL definitions to 3.6.4 in the application and
  template databases. Qualify encrypted affected-scope recovery, rollback, full spatial and
  catalog parity, preserved permissions, regional replay, and native consumer reads. Close the
  upgrade and keep complete shared-database recovery as a separate task.

- Upgrade production to STAC 7.1.0 and PgSTAC 0.10.0 after verified schema backup, rollback,
  full catalog parity, TLS controls, and standby replay. Share the bounded migration recipe
  across Compose and Kubernetes. PostGIS reconciliation now passes its separate qualification.

- Complete bounded SAM3 exclusion reviews. Verify exact CPU dirt parity, retain unavailable GPU
  qualification, and keep all exclusions with recorded October 17 review dates.

- Support sensor CSV analysis in JupyterHub with packaged helpers and Polars. List saved
  exports for explicit CSV selection and save Hub outputs under `~/ece514`.

- Clarify dated ChirpStack backup status in all three guides. The existing `.env` and namespace
  Secret close the recovery-key gate. See the
  [shared check](tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).

- Bound Qdrant restart verification through loopback. The scanner reads 12,096 points before
  its eight-minute deadline. Preserve the claim and hold reuse because the shutdown watch
  fails. Full parity and production handoff remain open. See the
  [restart result](tmp/tasks/storage/qdrant-east-loopback-parity-2026-10-10.md).

- Qualify the East report-reader replacement runtime through native preflight and independent
  proof readback. Select its pinned backup image and interpreter for the full manifest. Keep
  full body coverage and remaining migration gates open. See the
  [readback record](tmp/tasks/storage/regional-s3-report-readback-2026-10-10.md).

- Reconcile uncertain Central CVAT cloud writes through complete existing-version readback.
  Bound conditional PUT calls, rewind verified bodies, and require full privacy checks before
  object or receipt reuse. Preserve the saved recovery point and remaining capture gates. See
  the
  [write record](tmp/tasks/storage/recovery/cvat-central-write-reconciliation-2026-10-10.md).

- Add bounded same-URL retries for Central CVAT cloud reads after retained self-redirects.
  Preserve complete version, byte, and privacy checks. Keep recurring capture open. Retain the
  separate East report preflight's terminal deadline result without a restart. See the
  [Central continuation](tmp/tasks/storage/recovery/cvat-central-copy-2026-10-10.md).

- Qualify the complete initial East report selection through all 71 original batch receipts.
  Prepare a standalone full readback with West blocked, exact East version IDs, streaming
  digests, and private proof publication. Keep Central and all remaining migration gates open.
  See the [readback record](tmp/tasks/storage/regional-s3-report-readback-2026-10-10.md).

- Retire the optional RF report-locator refactor until a real coordinated path change. Preserve
  notebook work and diagnostic behavior. See the
  [follow-up reconciliation](tmp/tasks/storage/recovery/backlog-followups-2026-10-10.md).

- Show sensor export progress with completed/total daily batches, date-range coverage, and a
  rolling observation estimate. Distinguish export, file finalization, success, and
  cancellation. Explain batching settings above the export cell.

- Move 206 task records and captured files into `tmp/tasks/`, including sensor reports, storage
  evidence, security audits, incident data, and gateway research. Preserve raw bytes, update
  references and local output defaults, and retain the sensor image's established report path.
  Add an evidence retention rule and maintained gateway guidance.

- Consolidate packet-permanent storage diagnostics into one standalone stdin payload. Preserve
  exact SQL, filtering, lifecycle, output, and detailed renamed-device errors. Document
  inherited integration snapshot writes. Qualify both selectors and the default against frozen
  original traces and credential-free subprocess checks. See the
  [consolidation record](tmp/tasks/sensors/packet-storage-payload-2026-10-10.md).

- Archive two CVAT investigations with retained errors and clear reopening conditions. Verify
  both complete restore exports and one current worker probe. Preserve production settings,
  existing restart counts, and separate migration gates. See the
  [closeout record](tmp/tasks/k8s/monitoring/cvat-investigations-closeout-2026-10-10.md).

- Qualify parser and OCR output on all eleven affected PDF copies. Add a bounded Poppler
  fallback for parser errors, preserve healthy page text, and reject noisy drawing OCR. Keep
  native image acceptance, affected-input reindexing, and checkpoint verification open. The
  earlier snapshot comparison reconciles the fifteen-point difference. Record the native build
  deadline without another retry. See the
  [extraction record](tmp/tasks/mcp/reference-extraction-2026-10-10.md).

- Qualify the shared recovery key against all three retained regional alert-audit archives.
  Verify natural backup failure and recovery SMTP acceptance from retained audit rows. Correct
  stale pending-gate wording and preserve regional retention, client continuity, and outage
  requirements. See the
  [qualification record](tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).

- Qualify sixty-five completed East report-copy batches through their original Pod identities,
  retained selection, and exact downloaded-comparison receipts. The checkpoint covers 65,000
  selected names. Preserve the active indexed Job and keep the full migration gates open. See
  the
  [batch checkpoint](tmp/tasks/storage/regional-s3-report-batches-2026-10-10.md#sixty-five-batch-checkpoint).

- Reject deleting CVAT database resources before selecting bootstrap or regional deployment
  values. Preserve existing writer and TLS checks, and document the resource inputs and return
  modes. The deployment-script checks stop before Secret or Helm writes. See the
  [guard record](tmp/tasks/yolo/cvat-deployment-guards-2026-10-10.md).

- Qualify the ChirpStack recovery-key copy through the existing ignored `.env` and namespace
  Secret convention. A fresh Secret readback decrypts the complete retained core dump. Remove
  the 1Password dependency and preserve the existing key and all backup schedules. See the
  [qualification record](tmp/tasks/storage/recovery/chirpstack-key-convention-2026-10-10.md).

- Update the Sensor Data export notebook to retain native value types, source series tags, and
  nanosecond timestamps. Preserve distinct records and include recovered historical readings in
  new exports. Existing saved exports remain intact.

- Make collector-token rotation resumable from partial server and Secret updates. Preserve
  schedule intent, guard resource identities, and reuse the verification Job. Qualify
  interruption recovery with local tests without a live rotation. See the
  [hardening record](tmp/tasks/security/collector-token-resume-2026-10-10.md).

- Add a sensor CSV analysis notebook with streaming reads, retained raw records, decoding
  flags, coverage checks, probe comparisons, and chart creation. Verify complete-data hourly
  parity and preserve the source CSV. Save 14 figures as PNG and SVG under the ECE514 chart
  directory. See the [analysis record](tmp/tasks/notebooks/sensor-data-analysis-2026-10-10.md).

- Start bounded read-only reconciliation of retained Central Dagster history. Preserve all
  source claims and current copies. Retain the nonregular-entry failure, corrected reader's
  deadline failure, and verified 8,239-record metadata prefix. Full content recovery and safe
  destination containment remain open. See the
  [inventory record](tmp/tasks/storage/central-dagster-history-2026-10-10.md).

- Archive the recovered CVAT TLS handshake investigation with cause unknown after two natural
  checks pass. Preserve its failed Job, health schedule, and recurrence trigger. See the
  [closeout record](tmp/tasks/k8s/monitoring/cvat-tls-investigation-closeout-2026-10-10.md).

- Complete the optional CVAT cloud-copy shared-owner review. Keep existing exact-version read
  and privacy owners and serialized identities. Revisit only for a concrete consumer or policy
  change. See the
  [review decision](tmp/tasks/storage/recovery/cvat-cloud-copy-review-2026-10-10.md).

- Publish writable-home YOLO export instructions in the notebook. Preserve prepared shared
  inputs and select absolute dataset and image-list paths in the current kernel. Fresh image
  payload checks and the guarded Hub image deployment pass. Claim identities remain intact.
  Normal fixture cleanup is verified. See the
  [publication record](tmp/tasks/notebooks/yolo-home-export-2026-10-10.md).

- Close the media-report queue read gate after 18 natural evaluations pass the S3 lock-prefix
  read and report zero admissions. Retain both recent timeouts and their unknown cause. No
  queue or service mutation is needed. See the
  [qualification record](tmp/tasks/k8s/monitoring/media-report-queue-read-2026-10-10.md).

- Retain the corrected Central full-restore deadline failure and all 78 verified raw evidence
  files. All 37 completed comparison windows match. Complete parity remains open, and the daily
  schedule stays suspended. No replacement restore starts. See the
  [qualification record](tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

- Repair checkpoint files inside writable notebook directories and retain unreadable originals
  in timestamped backups. Copy accessible checkpoints and preserve publication rollback. Image
  publication, native authenticated notebook acceptance, and guarded Hub deployment pass.
  Existing user servers and all 52 claims are unchanged. See the
  [repair record](tmp/tasks/notebooks/checkpoint-access-2026-10-10.md).

- Retire nine pending tracker rows by explicit disposition. Preserve original requirements,
  reopening triggers, unknown causes, and all unfinished migration gates. Eight rows cover
  historical or optional work. One duplicates the existing SAM3 review. See the
  [backlog reset](tmp/tasks/storage/recovery/backlog-reset-2026-10-10.md).

- Launch guarded East report-copy batches after the original East deadline and Central resume
  failure. Preserve the retained selection, private versions, and exact downloaded comparison.
  Keep two bounded workers with the original configured aggregate transfer target. Hold further
  Central copies and keep all migration acceptance gates open. See the
  [batch record](tmp/tasks/storage/regional-s3-report-batches-2026-10-10.md).

- Launch an isolated Central full-data restore and captured-prefix comparison fixture. The
  restore command fails on inherited CLI organization scope. Full restore and query parity
  remain unqualified. Preserve the original claim and full history with read-only mounts. Bound
  the Job to one hour with zero retries and verified private evidence export. Keep daily full
  backup suspended until qualification and historical preservation pass. See the
  [qualification record](tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

- Close the September 14 Ceph investigation by disposition with cause unknown. Preserve the
  original OOM, Job creation gaps, and failed restart evidence. Record current application and
  Central metadata recovery separately. Keep full-backup qualification and current S3 queue
  recovery open. See the
  [closeout record](tmp/tasks/k8s/monitoring/ceph-incident-closeout-2026-10-10.md).

- Qualify Central Influx metadata access, a fresh snapshot, and isolated metadata startup on
  the retained claim. Preserve all 192 historical snapshots outside normal retention. Resume
  the three metadata schedules with bounded delayed-start windows. Stage and independently read
  back a separate full backup while its daily schedule stays suspended. Keep full-data restore
  and query parity open. See the
  [qualification record](tmp/tasks/storage/influx-central-metadata-recovery-2026-10-10.md).

- Close the historical combined credential inventory investigation with cause unknown. Keep the
  helper unqualified for reuse and collector recovery hardening open. Correct the maintained
  collector helper path. Preserve all executable sources and credential evidence. See the
  [closeout record](tmp/tasks/security/credential-inventory-closeout-2026-10-10.md).

- Record one report-copy checkpoint after other completed work. The saved East and Central
  resume Jobs remain active. Central logs contain more signature failures. Hold further retries
  for a concrete corrective change and preserve existing destinations. Full parity stays open.
  See the
  [checkpoint](tmp/tasks/storage/regional-s3-report-resume-2026-10-10.md#later-checkpoint).

- Close the historical PurpleAir DNS investigation by disposition with cause unknown. Preserve
  original and recent failure logs, record natural collection acknowledgments, and keep
  deployment settings and exclusions intact. Reopen for current delivery or integrity failures,
  or useful DNS capture. See the
  [closeout record](tmp/tasks/sensors/purpleair-dns-closeout-2026-10-10.md).

- Qualify the existing CA-scoped adapter for one authenticated Python 3.14 Kubernetes SDK read.
  Reject the default strict client, retain certificate and hostname verification, and record
  the CA's zero-serial parser warning separately. Keep native guarded mutations. See the
  [qualification record](tmp/tasks/k8s/sdk-tls-qualification-2026-10-10.md).

- Keep GIS typechecking runnable after a Homebrew Python update removes the unversioned
  framework executable. Preserve the existing default when present and explicit runtime
  overrides. Verify all typecheck groups. See the
  [repair evidence](tmp/tasks/storage/regional-s3-report-resume-2026-10-10.md#validation-repairs).

- Add a guarded Central report-copy resume through the original immutable copy script. Verify
  retained names and metadata before writes, preserve full downloaded comparison, and qualify
  inputs with a read-only preflight. Launch the bounded resume and preserve its identities.
  Keep the original East and failed Central Jobs intact. See the
  [resume record](tmp/tasks/storage/regional-s3-report-resume-2026-10-10.md).

- Record the original Central report-copy Job's terminal failure and retained error evidence.
  Keep the original East Job active, existing copies intact, and full migration qualification
  open. See the
  [terminal checkpoint](tmp/tasks/storage/regional-s3-report-copy-2026-10-09.md#october-10-terminal-checkpoint).

- Share repeated same-day source-member records in the direct-ODM transfer tests. Return fresh
  nested fixtures while preserving explicit collision, retry cleanup, shell doubles, and
  source-retention checks. Runtime source stays unchanged. See the
  [fixture record](tmp/tasks/dev/odm-source-fixtures-2026-10-10.md).

- Reconcile six Timescale controller generations with a bounded read-only inventory. Preserve
  all 61 saved claims, current Pod references, and zero-replica fixtures. Close actor
  investigation by disposition with explicit reopen criteria. See the
  [identity record](tmp/tasks/storage/recovery/timescale-controller-identities-2026-10-10.md).

- Resolve operational Dagster instance ConfigMaps from both active Deployment mounts. Require
  the expected name before release work, retain identity and data patch guards, and bound
  command waits to 60 seconds. Verify both helpers without a release. See the
  [selection record](tmp/tasks/storage/dagster-instance-selection-2026-10-10.md).

- Restore real isolated nightly payload installation coverage with seven verified local wheels.
  Preserve dependency resolution and both installed CLI checks without a live package index.
  Reject changed wheel bytes before installation. See the
  [validation record](tmp/tasks/storage/nightly-offline-install-2026-10-10.md).

- Close the natural ChirpStack retention gate. Verify all three scheduled runs, unchanged
  installed programs, exactly five eligible local deletions, and preserved retained backups.
  Keep aged regional deletion and broader recovery gates open. See the
  [qualification record](tmp/tasks/storage/recovery/chirpstack-pruner-natural-qualified-2026-10-10.md).

- Audit maintained S3 write and copy paths against the retained regional conditional PUT
  controls. Document content checks, version identity, client flags, and separate ownership
  requirements. Preserve all source code and production objects. See the
  [audit record](tmp/tasks/storage/recovery/s3-conditional-write-audit-2026-10-10.md).

- Record one bounded post-schedule ChirpStack check. The archive and core backups completed,
  while the service-state backup remains active. Preserve all old files and the open retention
  gate. See the
  [checkpoint record](tmp/tasks/storage/recovery/chirpstack-pruner-natural-2026-10-10.md).

- Reconcile 180 archived links to 63 retired paths as historical text. Preserve every date,
  path, recorded fact, and other link. Verify no remaining missing relative target. See the
  [closeout record](tmp/tasks/dev/legacy-changelog-links-2026-10-10.md).

- Bound the retained Qdrant East restart scan and preserve its first-page timeout. Record
  terminal exit 137, remove only owned test resources, and retain all 52 claims and production
  routing. Complete parity and clean shutdown remain open. See the
  [attempt record](tmp/tasks/storage/qdrant-east-restart-parity-2026-10-10.md).

- Complete the guarded concurrent Map audit index repair and original 1000-row history query.
  Verify index identity, received-time ordering, both sources, and unchanged query deadlines.
  Remove the completed repair Job and preserve source resources. See the
  [repair record](tmp/tasks/k8s/monitoring/alert-audit-history-repair-2026-10-10.md).

- Remove one prohibited punctuation mark from the local sensor summary header. Preserve every
  other byte and all device data.

- Qualify native restores of the three scheduled writer-aware alert-audit archives. Match all
  table fingerprints, preserve the UTC verification contract, and remove the isolated runtime
  and reader Job. Keep production outage and key escrow gates open. See the
  [fresh restore record](tmp/tasks/k8s/monitoring/alert-audit-fresh-restore-2026-10-10.md).

- Synchronize the node-review ConfigMap with all 52 maintained node records and five missing
  profiles. Verify mounted input hashes and the exact deadline report. Preserve workload
  placements and three overdue SAM3 exclusions. See the
  [synchronization record](tmp/tasks/k8s/monitoring/node-review-config-closeout-2026-10-10.md).

## 2026-10-09

- Add private exact-version CVAT cloud copies with complete hashing, regional readback, and
  retained receipts. Verify all 217 East objects and a matching encrypted database/backend
  bundle. Qualify the East-only restore with all 414 frames, annotation write, and dataset
  export. Remove the four owned fixtures. Track Central self-redirects and unrelated Timescale
  controller identity replacements. See the
  [cloud recovery record](tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md).

- Complete the isolated CVAT application restore with matching database and backend hashes,
  nine-task annotation parity, 17 decoded frame reads, and a verified dataset export. Remove
  all four fixture resources and preserve production resources. Track the missing regional
  cloud files and conditional authentication-rule response error. See the
  [restore record](tmp/tasks/storage/recovery/cvat-application-restore-2026-10-09.md).

- Add bounded read-only audit queries for the independent archive and retained Map history.
  Preserve the original fields and CLI defaults. Make the installed-nightly-payload import test
  independent of package downloads. Verify 377 archive rows. Keep Map history qualification
  open after query and concurrent-index deadlines. Preserve the empty invalid index and add its
  repair task. See the
  [history record](tmp/tasks/k8s/monitoring/alert-audit-history-2026-10-09.md).

- Restore Qdrant to a new durable East claim with complete bootstrap vector and payload parity.
  Verify sampled readback after normal Pod replacement without snapshot access. Preserve the
  complete-scan timeout and production handoff gates. See the
  [staging record](tmp/tasks/storage/qdrant-east-durable-staging-2026-10-09.md).

- Close the recovered MCP search-latency investigation after direct, public, and connected
  search/fetch checks. Preserve the unknown historical cause and reopening criteria. See the
  [MCP closeout record](tmp/tasks/mcp/search-latency-closeout-2026-10-09.md).

- Qualify natural ChirpStack core and service-state backups with independent full West and East
  ciphertext checks. Verify local aged-file removal and deploy maintained timestamp retention
  cutoffs on Studio without running deletion. Keep escrow, regional pruning, and application
  outage gates open. See the
  [qualification record](tmp/tasks/storage/recovery/chirpstack-natural-backups-2026-10-09.md).

- Verify the next natural alert-audit backups in all three regions through full encrypted
  archive readback, receipt checks, and privacy checks. Close the freshness follow-up while
  keeping restore and outage gates open. See the
  [scheduled backup record](tmp/tasks/k8s/monitoring/alert-audit-natural-2026-10-09.md).

- Launch separate Central and East Jobs for the full Dagster report prefix. Preserve source
  data and bounded retries. Keep full parity and recovery reads open. See the
  [copy progress record](tmp/tasks/storage/regional-s3-report-copy-2026-10-09.md).

- Verify the Scout fallback resources are absent and canonical public reads match saved
  content. Preserve the unknown deletion actor, initial connection error, and broader outage
  gates. See the [retirement record](tmp/tasks/map/scout-fallback-retirement-2026-10-09.md).

- Move the completed TimescaleDB handoff and backlog closeout records into
  `tmp/tasks/storage/`. Rebase their links and preserve the recorded evidence and remaining
  recovery gates.

- Retire two recovered historical node and snapshot investigations under the bounded-work
  request. Keep their exclusions, evidence, unknown causes, and independent recovery gates.
  Consolidate duplicate CronJob inventory requirements into the existing selector-owner task.
  See the [closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-09.md).

- Deploy shared alert-audit writer settings and role-aware replica alarms. Qualify native
  encrypted exports and private readback in all three destinations while East is writer. Return
  West to normal, restore backup schedules, and preserve all 112 claims. Keep natural scheduled
  backup and broader outage gates open. See the
  [qualification record](tmp/tasks/k8s/monitoring/alert-audit-continued-2026-10-09.md).

- Move 62 task records from project folders to `tmp/tasks/` and update their references. Keep
  maintained guides with their owners. Document the task-note lifecycle and add a Dagster guide
  for reusable configuration and storage behavior. Preserve cited evidence, commands, and open
  gates. Leave the active TimescaleDB and backlog closeout records in place until owner
  closeout.

- Add a service directory to the main README and prominent access links to service docs.
  Include ThingsBoard, InfluxDB, PostGIS setup, ChirpStack, CVAT, notebooks, storage, MCP, and
  monitoring. Record the absent Coder application and broken anonymous dashboard routes.
  Preserve database access boundaries.

- Stop the isolated TimescaleDB return fixture through its guarded operator setting. Verify
  seven retained test rows, clean database shutdown from a read-only claim probe, empty
  endpoints, and absent Pods. Preserve all 112 original claims and production database
  settings. Record the retained fixture claim and restart constraint in the
  [handoff record](tmp/tasks/storage/timescaledb-handoff-drill-2026-09-30.md#october-9-fixture-winddown).

- Put clickable map webapp and field-workspace links at the top of the map docs and main
  README. Link the user guide's entry points directly to the deployed routes.

- Close the verified CVAT backend migration and independent file backup scope. Keep unfinished
  application restore checks in a separate task. Retire 18 historical outage investigations
  under our bounded-work request. Preserve their evidence, unknown causes, node holds, and
  reopening criteria. Keep recurring defects and production recovery gates open. See the
  [closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-09.md).

- Verify Central and East recovery reads while the test client blocks West. Check complete
  sampled logs, both approval archives, exact and older versions, and independent West writes.
  Remove all six test versions. Retain Central HTTP 302 diagnosis and broader recovery gates.
  See the
  [client outage record](tmp/tasks/storage/recovery/regional-s3-read-drill-2026-10-09.md).

- Record partial CVAT application restore: all 69 SQL table hashes and 26 backend files match.
  Preserve the open frame and export checks after we stop the drill. Remove all four disposable
  resources. Production CVAT is unchanged. See the
  [backend backup record](storage/recovery/cvat-backend-backup.md#october-9-partial-application-restore).

- Deploy label text prompts in the SAM3 interactor and native frontend control. Verify separate
  instance masks through CVAT's production API, including region-of-interest bounds and
  unchanged annotation state. Preserve click-only inference and restore the parked GPU state.
  Keep native browser acceptance open after an access-policy approval block. See the
  [acceptance record](tmp/tasks/yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md).

- Verify natural CVAT regional backups, the next East Dagster copy, three-region TimescaleDB
  monitoring, and the next scheduled Studio checksum audit. Recover fresh Pacific file access
  and the complete H4 memory log. Correct stale task and monitoring records. Preserve open
  application restore, raster quality, source reconciliation, and node-review gates. See the
  [verification record](tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

- Separate direct-ODM Job tests into processor, transfer, and shared Kubernetes suites.
  Preserve test bodies and parameter cases. Keep one fresh approved-entry helper for both ODM
  suites. Document download execution and source retention checks in the test guide.

- Separate sensor notebook document rendering from suite definitions and file generation. Give
  exploration and export templates, stable cell IDs, and cleared execution state one direct
  owner. Preserve generated bytes, write order, unexpected-file rejection, and both command
  entrypoints. Document ownership and generator failure behavior.

- Use the shared streaming file digest owner in semantic launcher media and candidate stages.
  Remove the duplicate storage function. Include the shared package in the Dockerfile and
  maintained build context. Preserve file digests and read errors. Record the separate bundle
  work needed before consolidating standalone historical scripts.

- Separate semantic candidate validation and dirt derivation from CVAT review operations. Give
  markers, packed arrays, and full pre-import verification one direct owner. Preserve worker
  commands, candidate bytes, publication order, and sealed-task reuse. Document both owners and
  add focused candidate checks that also pass against the frozen implementation.

## 2026-10-08

- Separate semantic launcher Job construction from reconciliation. Give the five stage
  manifests and runtime input settings one direct owner. Preserve commands, pinned inputs,
  resource requests, mounts, stage ordering, and original worker specifications. Add focused
  submission and shell-selector tests. Document source ownership and the test inventory. Record
  the intermittent local Dagster test deadline failure separately without changing its limit.

- Separate persisted watchdog state checks from host checks. Give upload deadlines, encrypted
  backup receipts, checksum audits, tolerant state reads, and process liveness one direct
  owner. Move their tests and package the owner in the deployment bundle. Preserve check order,
  result fields, thresholds, and private restart observations. Update the ChirpStack ownership
  guide and test inventory.

- Protect index checkpoints with atomic, synchronized writes and preserve the damaged nightly
  checkpoint before recovery. Include running init sidecars in pod resource records. Add
  database memory headroom through managed updates and parallelize full East Dagster receipt
  verification. Verify a fresh West audit backup and recover the Influx standby warning. Retain
  the engine recurrence task and natural schedule qualification. See the
  [health recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md).

- Scope the read-only CVAT source share to the server and import worker. Pass each permission
  initializer its caller's mounts and preserve its existing resources. Reject chart drift
  before writing templates. Deploy seven guarded worker patches and verify Ready Pods, fresh
  application canaries, source access, and preserved claims. See the
  [worker mount record](tmp/tasks/storage/recovery/cvat-worker-mounts-2026-10-08.md).

- Verify CephFS WebDAV and Mac mount access with exact file hashes and disposable writes. Align
  the installed wrapper with the maintained source and correct its restart instructions.
  Preserve mount settings, cache, credentials, other connections, and original claims. Keep the
  transient cause investigation separate. See the
  [mount recovery record](tmp/tasks/storage/recovery/cephfs-webdav-recovery-2026-10-08.md).

- Add bounded encrypted CVAT backend captures and exact-version regional readbacks. Preserve
  file metadata, require ciphertext-hash names, and enable immutable daily Jobs with scoped
  retention and failure, freshness, and deadline checks. Verify independent regional restores
  and CVAT file access with numeric ownership. The post-recovery aggregate passes. Retain the
  coordinated application restore gate. See
  [backend backups](storage/recovery/cvat-backend-backup.md).

## 2026-10-07

- Verify scheduled artifact copies and fresh destination-only readbacks. Central compares
  24,200 logs and two archives. Both regional readers verify the two archive hashes, and both
  buckets retain versioning. Preserve the missing East log limit, active schedules, and
  separate report-copy and West-outage tasks. See the
  [natural copy record](storage/regional-s3-artifacts.md#october-7-natural-schedule-qualification).

- Add isolated native PostgreSQL recovery fixtures with guarded identity, cleanup, and
  hostname-verified SQL checks. Refresh the sanitized regional inventory and sampled production
  copy checks. Qualify retained-history recovery, expired-history reseeding, credential
  rotation, and controlled fixture promotion and return. Preserve the SouthEast expiration hold
  and all production claims. See the
  [qualification record](tmp/tasks/storage/thingsboard-isolated-recovery-2026-10-07.md).

- Verify media worker recovery after the Map writer returned. The retained photo job succeeded
  in one attempt. Fresh read-only queue queries and natural watcher ticks confirm zero pending
  work and the expected idle replica counts. The fixed immutable image passes its source
  checksum and 24 isolated five-second idle polls. Preserve the queue, media, and Dagster scale
  owner. See the
  [production qualification](k8s/monitoring/incidents/2026-10-02-media-worker-recovery.md#october-7-production-qualification).

- Add a database-backed Dagster application check and freshness checks for 105 approved fields
  across 25 active devices. Retain the existing schedules and 240-minute field limit. Deploy
  the two immutable health images and verify natural scheduled runs. Qualify the scheduled
  Dagster East copy with 91,688 matching files and zero differences. Enable its 30-hour
  freshness rule and verify healthy evaluations. See the
  [monitoring record](k8s/monitoring/incidents/2026-10-07-application-field-monitoring.md).

- Qualify the independent alert audit partition and guarded West-to-East handoff. Require
  actual writer shutdown and fresh promotion tokens. Verify two East receiver endpoints and
  exact prepared-record readback in 3.86 minutes after ownership proof. Retain the normal West
  writer, receiver protocol, images, and credentials. Add the
  [handoff procedure](k8s/monitoring/alert-audit-failover.md) and
  [drill record](k8s/monitoring/incidents/2026-10-03-alert-audit-recovery.md#october-7-regional-handoff-qualification).

- Reconcile all 45 retained direct-ODM candidates against the recovered West catalog. Explain
  all 14 differences with saved plans and catalog audit rows. Verify the original snapshot,
  current source hashes, and access to 13 current products. Preserve the failed H4 approval and
  strict restore gate. Keep recovery activation open. See the
  [reconciliation record](tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md).

- Separate ChirpStack replay log batch outcomes from cumulative ledger counts. Preserve the
  flat fields, status command, and watchdog metrics. Add enabled and disabled regressions with
  actual ledger keys. Build with an isolated virtual environment and deploy only the Studio
  replay worker. Verify natural batch logs, healthy operation, and preserved runtime settings.
  Keep ThingsBoard verification retries in a separate cause task. See the
  [replay contract](sensors/CHIRPSTACK.md#durable-local-archive-live).

- Require hostname-verified PostgreSQL TLS for the canonical Field Capture API and schema
  migration. Move schema DDL to an explicit Job and require its matching completion before
  deployment. Verify correct and rejected hostnames, migration, and production startup with the
  existing image. See the
  [TLS record](k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md#october-7-canonical-field-capture-tls).

- Complete the West compute placement audit with 23 normal controllers, 38 Ready Pods, and 25
  normal CronJob templates. Verify natural file Jobs and preserve all original claim
  identities. Keep regional recovery and incident investigations separate. See the
  [placement closeout](tmp/tasks/storage/west-compute-preference-2026-10-01.md#october-7-placement-closeout).

- Copy and verify CVAT backend files on West, retain the Pacific claim, and verify independent
  encrypted regional snapshots. Deploy the existing-claim Helm support and switch CVAT, YOLO,
  SAM3, and both probes to West. Restore CVAT workers and verify application canary operations.
  Require supported West GPUs for both notebook profiles and verify actual CUDA execution. Keep
  remaining migration gates open. See the
  [backend cutover record](tmp/tasks/storage/west-primary-file-migration.md#october-7-backend-recovery-and-west-cutover).

- Align the main, notebook, and YOLO guides with the West shared-media claim. Replace export
  extraction into read-only storage with a runnable notebook-home procedure. Select the copied
  YAML in the current kernel and resolve dataset and image-list paths. Track the packaged
  notebook repair and image publication separately. Keep CVAT backend and notebook acceptance
  open. See the [home export procedure](notebooks/README.md#prepare-a-yolo-export).

- Recheck CVAT backend reads from Pacific with a passing West control on the same Hawaii node.
  Retain the CSI mount failure and complete scoped S3 backup listings. Preserve all claims and
  production settings. Keep backend migration and authenticated notebook acceptance open. See
  the
  [source qualification record](tmp/tasks/storage/west-primary-file-migration.md#october-7-backend-source-qualification).

- Resume the sorter after verified node reboot and fresh West media and PostGIS preflight.
  Preserve its schedule, images, resources, and claim. Reproduce the Pacific backend mount
  blocker with a passing West control. Verify natural West sorting of all 91 sets and fresh
  report readback. Complete the unchanged repository gate rerun. Retain the original timeout
  for cause investigation. Keep CVAT and notebook application acceptance open. See the
  [resume record](tmp/tasks/storage/west-primary-file-migration.md#october-6-sorter-resume-and-paired-backend-check).

## 2026-10-06

- Repair YOLO and SAM3 home storage with dictionary volume overrides. Verify all 19 generated
  profiles and preserve shared mounts, images, resources, and credentials. Reload Hub revision
  34 and verify its generated specifications. Keep authenticated restart persistence open
  pending CVAT backend recovery. Preserve the sorter hold until runtime termination is
  verified. Retain the fresh backend probe's CSI mount failure and the separate CVAT TLS-health
  deadline failure. See the
  [home storage repair](tmp/tasks/storage/west-primary-file-migration.md#october-6-notebook-home-storage-repair).

- Move notebook shared-media defaults and both probes to West. Reload the live Hub with three
  claim changes. Verify fresh shared-media reads and complete natural intake-plus-sorted sync.
  Record the existing YOLO/SAM3 home-mount gap as a priority follow-up. Keep backend recovery,
  YOLO/SAM3 full-profile acceptance, and sorter termination proof open. See the
  [notebook migration record](tmp/tasks/storage/west-primary-file-migration.md#october-6-notebook-shared-media-defaults-and-natural-mirror-acceptance).

- Complete the shared-media claim switch through UniFi Studio access and a verified S3 writer
  freeze. Reconcile 68 later additions and move 14 paused consumers to West. Verify production
  HTTPS WebDAV, Studio readback, and fresh UID 1000 reads. Restore source writers and resume
  sync and health schedules. Keep the sorter held for old runtime termination proof. Add
  sorted-media refresh under the existing mirror Lease. Keep CVAT backend recovery, notebook
  profiles, and natural-run acceptance open. See the
  [shared-media cutover](tmp/tasks/storage/west-primary-file-migration.md#october-6-shared-media-cutover-through-unifi).

- Archive the failed West staging Job. Verify all 243,126 sorted files and reproduce 94 missing
  intake artifacts. Reconcile all 196 additions from the refreshed source inventory with
  overwrite protection and downloaded-content checks. Preserve production consumers, claims,
  and file pauses. Keep writer freeze and cutover open pending verified Studio access. See the
  [staging reconciliation](tmp/tasks/storage/west-primary-file-migration.md#october-6-staging-failure-and-additive-reconciliation).

- Move historical Pod and node investigations to Maintenance Tasks. Place old writers, retired
  services, and inactive storage recovery under Cleanup and Recovery. Put active West
  shared-file migration before its dependent placement closeout. Preserve task states,
  evidence, and cleanup guards. Retain both recent PurpleAir investigations as maintenance
  follow-ups. See [TODO.md](TODO.md).

- Recover the deleted PurpleAir Pod identity and historical startup state. Record a Pending
  container on Humboldt and a separate fatal hardware condition. Verify current dry-run startup
  with zero sink writes. Preserve the failed Job. Start bounded read-only capture for a
  recurrence. Keep the cause open. See the
  [startup evidence](k8s/monitoring/incidents/2026-10-06-purpleair-startup-failure.md).

- Publish both sensor reader images with the Flux CSV parser fix. Verify real numeric and
  string tables in both images. Reproduce the old image failure on the same response. Update
  both live API Deployments and maintained image consumers. Verify health, authentication, and
  preserved resource configuration. See the
  [release record](k8s/monitoring/incidents/2026-10-06-flux-reader-release.md).

- Capture the PurpleAir DNS error on Fiona with the deployed collector image. Verify bounded
  Fullerton source and DNS controls, then complete smaller DNS loops on both nodes. Keep
  Chase02 comparison open because remediation taints block normal admission. Preserve
  production settings, exclusions, and file pauses. Archive and remove six terminal diagnostic
  Jobs with identity guards. Record the separate retained deadline failure. See the
  [DNS diagnosis](k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md).

- Qualify the full S3 fence scope with all 217 exact CVAT keys and both media prefixes.
  Preserve existing statements in a 25,219-byte production candidate. Verify West accepts the
  longer test policy with 238 expected denials and a usable neighboring private key. Remove the
  test bucket. Preserve production policy, source writers, claims, and file pauses. Keep bulk
  content checks and cutover open. See the
  [full-scope qualification](tmp/tasks/storage/west-primary-file-migration.md#exact-production-scope-qualification).

- Qualify an isolated S3 write fence with existing tenant credentials through both West
  endpoints. Verify 21 expected denials while reads and unrelated writes still work. Confirm
  the same signed PUT succeeds before and after the fence. Remove all three test buckets,
  including owned versions and multipart uploads. Preserve the production policy, all workload
  specs, claims, source writers, and the file pause. Keep content checks and cutover open. See
  the
  [S3 fence qualification](tmp/tasks/storage/west-primary-file-migration.md#october-6-isolated-s3-write-fence-qualification).

- Record successful intake and sorted copy phases with downloaded-content checks still active.
  Verify current Studio and Dagster activity, source prefixes, and installed wrapper parity.
  Validate guarded Dagster stop patches by server dry-run while preserving live replicas. Keep
  all claims, schedules, writers, and the Pacific pause unchanged. Record final quiescence and
  content checks as open gates. See the
  [source-writer preflight](tmp/tasks/storage/west-primary-file-migration.md#october-6-source-writer-preflight).

- Add bounded start deadlines to maintained and paused live file CronJobs. Allow daily sync and
  sorter starts up to one hour late and hourly health starts up to five minutes late. Validate
  deadline-only patches with UID, resource-version, suspension, and concurrency guards.
  Preserve all claims, schedules, runtime deadlines, and file pauses. Keep staging, writer
  termination, cutover, and natural sorter and sync proof open. See the
  [bounded start deadlines](tmp/tasks/storage/west-primary-file-migration.md#october-6-bounded-start-deadlines).

- Verify deployed and maintained filesystem-health paths on the West candidate with fresh
  read-only Jobs. Both pass the unchanged 500 GB threshold. The later probe reports 7,332.06 GB
  available. Preserve all 48 claim identities, production specs, and file pauses. Record absent
  sync Lease, no current original-claim Pods, and missing missed-execution deadlines. Keep
  fencing, final content proof, and guarded resumption open. See the
  [candidate health and resume preflight](tmp/tasks/storage/west-primary-file-migration.md#october-6-candidate-health-and-resume-preflight).

## 2026-10-05

- Verify an isolated WebDAV write cycle on the West candidate with existing authentication.
  Reject unauthorized writes and verify create, read, rename, list, and delete operations.
  Confirm exact 1 MiB readback from a fresh UID 1000 Pod on another West node. Remove only the
  verified test file and directory, then archive and remove the successful probe Jobs. Preserve
  all production specs, claim identities, and the Pacific pause. Keep bulk verification and
  cutover open. See the
  [isolated write qualification](tmp/tasks/storage/west-primary-file-migration.md#october-5-isolated-webdav-write-qualification).

- Verify authenticated WebDAV reads from the West candidate with a fresh UID 1000 read-only
  Job. Reject missing and invalid credentials. Match complete CVAT and ranged intake reads
  against S3 bytes. Archive successful completion and CSI evidence, then remove the temporary
  Job with identity guards. Preserve all claims, paused controllers, and routing. Keep bulk
  staging and cutover open. See the
  [WebDAV qualification](tmp/tasks/storage/west-primary-file-migration.md#october-5-authenticated-webdav-qualification).

- Recheck the original Pacific shared-file claim with read-only Jobs on two West nodes. Both
  fail at their 180-second deadlines with CSI mount errors. Matching West-candidate controls
  pass fresh directory and 64 KiB sample reads as UID 1000. Both samples match an independent
  S3 range read. Preserve failed source Jobs, all original claims, and the Pacific pause. Keep
  bulk verification, cutover, and natural sorter and sync proof open. See the
  [paired checks](tmp/tasks/storage/west-compute-preference-2026-10-01.md#october-5-paired-file-recovery-checks).

- Add a read-only S3 inventory comparison CLI for West file migration. Report added, removed,
  and changed keys with exact input hashes. Reject invalid or incomplete inventories. Keep
  source metadata checks separate from destination content proof. Document final reconciliation
  commands and paused consumer dependencies. Detect six added intake compute-log objects in a
  live checkpoint. All sorted-object identities match. Bulk staging and cutover remain open.
  See the
  [reconciliation gate](tmp/tasks/storage/west-primary-file-migration.md#source-reconciliation-gate).

- Provision an independent 10 TiB West shared-media candidate. Verify fresh UID 1000 writes,
  directory reads, and exact readback from a second West node. Inventory 8.13 TB of intake,
  canonical sorted media, and 217 referenced CVAT files. Verify all CVAT files by downloaded
  content, then start additive intake and sorted staging with full content checks. Register the
  staging manifest under the existing Hartford exclusion profile. Preserve original claims and
  the Pacific pause. Copy completion and consumer cutover remain open. See the
  [migration progress](tmp/tasks/storage/west-primary-file-migration.md#october-5-west-qualification-and-staging).

- Recheck West placement at 21:24 Pacific: 23 controllers have 38 Ready West Pods, and 25
  normal CronJob templates retain West placement. Verify 24 retained successful Jobs on West.
  Preserve the Pacific file pause and all 108 claim identities in the two audited namespaces.
  Keep file recovery and natural sorter and sync proof open. Record a separate PurpleAir
  failed-attempt diagnosis after its successful retry. See the
  [checkpoint](tmp/tasks/storage/west-compute-preference-2026-10-01.md#october-5-late-execution-checkpoint).

- Audit West placement for 23 normal service controllers with 38 Ready Pods and 25 normal
  CronJob templates. Verify 11 retained successful Jobs on West and zero deployed node reviews
  due. Remove the local sensor CSV from tracking and unpublished history, keep its local bytes,
  and exclude it from Git and Prettier. Shorten the remaining placement task to its paused
  file-execution requirements. Preserve the Pacific file pause and independent regional copies.
  See the
  [placement audit](tmp/tasks/storage/west-compute-preference-2026-10-01.md#october-5-evening-placement-audit).

- Reseed the native ThingsBoard third PostgreSQL instance from the healthy primary after
  replica `-4` loses required WAL. Confirm its process stopped, retain both old claims, and
  complete a fresh base backup to replacement `-5` on Stanford. Verify matching system ID and
  timeline, active WAL retention, streaming, and sampled zero replay gaps. Preserve the
  primary, healthy replica, and all 59 original namespace claim identities. See the
  [replica recovery](k8s/monitoring/incidents/2026-10-05-native-replica-reseed.md).

- Remove four recovered monitoring failures and recover the East alert-audit backup after a
  node-specific verified-TLS SQL timeout. Exclude only that node from the East schedule. Verify
  a full retry and the next natural encrypted backup in object storage. Review all 28 overdue
  node records with bounded probes and retain their placement restrictions. Verify the mounted
  checker with zero due records and remove recovered review failures. Preserve all 109 PVC
  identities and the database and filesystem holds. See the
  [tenant cleanup](k8s/monitoring/incidents/2026-10-05-tenant-cleanup.md).

- Exclude LACCD from alert email and both archive deadman schedules after sandbox RPC EOF
  failures. Apply guarded CronJob and review ConfigMap patches. Preserve West preference and
  all other settings. Verify three natural runs on other West nodes and all 106 PVC identities.
  Keep node repair separate from this mitigation. See the
  [placement record](k8s/monitoring/incidents/2026-10-05-laccd-monitoring-placement.md).

- Qualify c1703 with a full maintained PurpleAir collector run and exact 25-field sink parity.
  Apply its scoped image and module reconciliation, 1 CPU/2 GiB resource floor, and exclusion
  release. Verify API readback, the mounted review payload, and a natural 25-field collector
  run on West. Correct the verification query route and shared Flux CSV table-header handling.
  Four regression cases, 66 focused tests, and the 4,654-test gate pass with 38 skips. Keep 28
  node reviews and the Pacific pause open. Track packaged-reader publication separately. See
  the [PurpleAir review](k8s/monitoring/incidents/2026-10-05-purpleair-node-review.md).

- Remove c5226 from the ThingsBoard backup exclusion after separate-day checksum and archive
  readback. Retain c5930 for review by October 12 because its original image-pull path remains
  unqualified. Both read-only probes verified the latest 539,933,430-byte natural backup.
  Verify scoped live patches and their mounted payload on West. Preserve claim identity,
  retention, and the Pacific file pause. Keep 29 reviews due. See the
  [backup review](k8s/monitoring/incidents/2026-10-05-shore-backup-review.md).

- Review sixteen scheduling-blocked node exclusions and retain them until the October 12
  recheck. Six read-only West heartbeat probes pass after correcting an older-image harness
  call. Keep 31 reviews due and preserve the Pacific file pause. Update fourteen deployed
  review records and verify their mounted native-checker payload. See the
  [node review](k8s/monitoring/incidents/2026-10-05-node-review.md).

- Close the stale Qdrant/MCP outage task after fresh public HTTP and native MCP checks. Verify
  original claims, West colocation, and the latest scheduled East snapshot. Keep independent
  writer fencing, East routing, and paused filesystem execution proof open. See the
  [recovery record](k8s/monitoring/incidents/2026-10-04-qdrant-mcp-recovery.md).

## 2026-10-04

- Verify fresh exact-template reference ingestion and Influx metadata restore executions.
  Ingestion skipped 744 unchanged PDFs with zero failures. The restore recovered one org, three
  users, six tokens, and four buckets. Archive and remove both recovered failure records and
  the two failed ingestion Pods. Preserve the H4 product failure and Pacific file pause. Record
  the [nightly Job recovery](k8s/monitoring/incidents/2026-10-04-nightly-job-recovery.md).

- Repair Influx field metadata on 28 primary shards and 25 standby shards after fresh full
  rollback restores and scoped rehearsals. Preserve TSM hashes and original claims. Restore
  264,684 source-qualified standby field records and verify all 55,515,098 valid historical
  records plus recent live data across both user buckets. Reproduce a native query duplicate
  during bulk replay and verify exact parity after the affected cache drains. Preserve this
  mitigation and the separate engine-fix follow-up. Fix maintained metadata-restore placement
  after fresh CSI evidence and verify a completed execution. Resume all five schedules, confirm
  healthy databases and unchanged PVC identities, and remove temporary recovery workloads after
  archiving evidence. Record the
  [Influx recovery](k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md).

- Recover Qdrant and MCP on their original West claims under our instruction to assume the old
  terminating processes are dead. Verify the green 18,602-point collection, authenticated
  public HTTP and native MCP search/fetch, and a fresh checksum-verified East snapshot. Archive
  and clear the recovered snapshot failure and completed recovery checks. Restore original
  restart schedules, verify a natural pair restart and repeat application checks, and preserve
  the Pacific file pause. Record the
  [West recovery](k8s/monitoring/incidents/2026-10-04-qdrant-mcp-recovery.md).

- Clear 32 more completed Jobs and their 33 Pods across three passes after saving available
  evidence. Remove the recovered PurpleAir Error Pod with its completed owner. Review the four
  remaining failed Jobs, verify current Qdrant connection refusal, and keep retries blocked by
  their unresolved recovery work. Preserve all 109 PVC identities, controller settings, the
  Pacific file pause, and Ready control Pods. Record the
  [failed workload follow-up](k8s/monitoring/incidents/2026-10-04-completed-failed-followup.md).

- Pause Pacific CephFS consumers at our request. Scale nine active file Deployments to zero,
  retain two already at zero, suspend five schedules, and archive and remove nine
  Pacific-consuming Jobs plus two autoscaler Jobs. Preserve all 109 PVC identities. Reverse
  database shutdown requests after we exempt block-only replicas and verify all four Ready
  again. Record seven remaining terminating file Pods and independent Studio sync evidence in
  the [winddown record](k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md).

- Reaffirm West as the default for all active primary storage. Classify CVAT and shared-media
  Pacific mounts as unfinished migrations. Split West migration from legacy Pacific recovery
  and record copy, cutover, and mirror-outage requirements. Validate candidate West claim
  definitions through server dry-run. Record the CVAT source-read timeout without claiming
  provisioning, file parity, or production migration.

- Review the remaining Pods against live events, node status, owners, routing, and native
  PostgreSQL replication. Confirm prolonged Pacific mount failures and unavailable-node
  termination. Identify the missing native ThingsBoard replica and preserve all live resources
  during this inspection. Record current ages, stable restart counts, and recovery decisions in
  the [remaining Pod review](k8s/monitoring/incidents/2026-10-04-remaining-pods.md).

- Remove 92 more completed Jobs and their 73 Pods after saving available logs. Reconcile and
  remove all 15 suspended Jobs plus four obsolete failed imagery Jobs against durable outputs
  and current source holds. Clear one recovered alert-email failure after a later scheduled
  success. Retain both H4 failures and unresolved dependency failures. Verify unchanged PVC
  identities, CronJob specifications, and Ready Dagster control Pods. Record the
  [cleanup decisions](k8s/monitoring/incidents/2026-10-04-completed-suspended-cleanup.md).

- Audit all Pods and Jobs in the two main namespaces and the retained Coder database. Clear ten
  terminal scheduled failures after saved evidence and later completed runs. Verify their
  dependent Pods are absent and all 106 main-namespace PVC identities are unchanged. Record
  every non-complete Job and affected Pod. Prioritize Qdrant/MCP and Pacific filesystem
  recovery. Qualify a fresh read-only Influx metadata restore while preserving the original
  weekly timeout for diagnosis. Keep unavailable-node writers and unfinished imagery work. At
  our request, save all 456 available Dagster step Pod logs and clear 459 completed step Jobs.
  Verify zero matching Jobs or Pods remain, unchanged PVC identities, and Ready Dagster control
  Pods with their original identities. Preserve the existing executor TTL.

- Activate the independent West Map replacement on timeline 4 under our recovery instruction.
  Verify application writes, canonical routing, regional replay, and owned test cleanup.
  Restore both ingestion Pods and drain the retained Studio packet backlog. Match 16,252 outage
  packets and 152 post-resumption packets on all three copies. Preserve the original writer and
  claims for separate recovery. Include replacement claims in disk alerts.

- Record the original Map writer shutdown request and renewed West/East reachability checks.
  Verify identity, replay position, catalog, and sampled uplinks on all three standbys. Qualify
  the separate West replacement through verified TLS. Keep promotion and replay pending
  positive shutdown or fencing proof. Track the canonical field-capture TLS configuration gap.

## 2026-10-03

- Preserve bounded, redacted native-export diagnostics and both process statuses when an audit
  backup fails. Pin verified image package versions. Keep the intermittent East failure open
  after successful same-node retries and 100 held-snapshot export tests.

- Activate independent hourly encrypted audit backups for West, Central, and East. Verify
  private readback, three isolated native restores, the Studio-held recovery key, and three
  natural scheduler runs. Retain 720 complete pairs per region. Verify the new freshness alert
  and four existing audit alerts with healthy, inactive live evaluations.

- Activate a client-connection quarantine for the original unavailable Map writer. Preserve
  manager access, metrics, and outbound stop reconciliation. Qualify its port filtering on
  disposable compute. Queue normal termination with the original grace period and identity
  guards; record that the intended dry run issued a real request. Keep writer recovery blocked
  until actual shutdown or storage isolation is proven.

- Deploy independent audit alarms for missing regional targets, stopped East replication,
  replay lag, and low or unverified WAL space. Verify four healthy, inactive live rules and
  replay 27 metric-loss, threshold, short-failure, and recovery cases with actual Prometheus
  evaluation. Keep writer promotion guarded.

- Prepare an independent authenticated alert audit database and receiver. Verify exact writes,
  duplicate handling, TLS, namespace transport, and persistence across a normal primary
  restart. Qualify a native read-only East copy and writes during a stopped mirror, then verify
  catch-up. Bound retained WAL and add regional scrape targets. Preserve Map claims and
  notification ownership.

- Restore the cluster alert bridge through the independent audit endpoint. Verify 17 actual
  SMTP-accepted records on West and East, natural scheduled success, and retained sender state.
  Qualify an authenticated public audit path and deploy the Studio monitor after Teleport
  reconnection. Verify a natural healthy run, exact audit writes, and retained notification
  state. Verify an encrypted off-host snapshot through an isolated native restore, with exact
  counts and fingerprints for both source tables.

## 2026-10-02

- Restore the full West Influx backup through a scoped missing-CSI exclusion. Confirm normal
  replacement of the never-started Job, full backup completion, and independent read-only
  verification. Match removed-shard warnings to empty manifest groups. Resume the original
  schedule and preserve the source, claim, resources, and retention.

- Add an independent East ODM state backup during the Pacific storage outage. Verify the
  142-file archive through a separate read-only restore. Retain the required catalog check,
  record 14 candidate mismatches, and keep approval activation blocked. Preserve old claims.

- Fix and deploy the media worker startup call. Qualify the image with real PostGIS idle and
  synthetic-photo checks. Production reaches its unavailable database and remains unready.
  Preserve media jobs and retain the Map writer recovery task.

- Restore public Scout reads through the East standby with verified TLS and read-only
  transactions. Verify fresh West database startup, catalog and sampled uplink readback, and
  TLS on independent claims. Keep Map writes blocked until the old writer confirms shutdown and
  exclusive ownership is proven.

- Install a guarded CNPG stop request for the unreachable Map writer. Stage a fresh read-only
  West copy from East on independent block claims. Preserve original claims and packet retries.
  Keep writes blocked until exclusive writer ownership and database recovery are verified.

- Restore 1,581 retained Studio packets across 25 devices with exact database readback. Verify
  all 13,820 approved public readings. Deploy fair sink selection across batches and verify
  newly captured packets through both databases and the public API. Preserve Map retries until
  safe writer recovery.

- Recover the ThingsBoard cache on a new West block claim with persistence readback. Preserve
  the canonical Service and older claims. Restore both stateless Influx proxies. Exclude the
  Fresno node missing the CephFS driver from two backup schedules, then verify a new snapshot
  and separate readback. Keep Map writer recovery open.

- Audit current alerts and service behavior. Confirm degraded field telemetry, Map database
  workflows, notification delivery, and backup execution. Preserve alerts and failed Job
  evidence. Record cache recovery, independent alert auditing, and application-freshness gaps.

- Restore STAC catalog reads through the East standby during the West database node outage.
  Disable PgSTAC cache writes, verify database TLS, and use a database-backed readiness probe.
  Keep writer routing and all database claims unchanged. Track West recovery and replica
  catch-up before returning catalog reads.

- Verify natural sorter admission on West, then capture its startup deadline failure and the
  continuing sync mount failure. A fresh read-only Pod on the WebDAV node mounted the Pacific
  claim but stalled on a directory read. Expand the recovery task to cover usable filesystem
  reads. Preserve the live Jobs, claim, and placement rules.

- Verify natural reference-ingest admission and completion on a West GPU node. All containers
  exited zero. The indexer skipped 744 unchanged PDFs and reported zero failures. Clear the
  reference placement blocker while retaining the remaining sorter and sync proof.

## 2026-10-01

- Recheck West job placement. The natural sync reached West but stalled before initialization
  with CephFS mount errors. Record failed health Jobs and another unschedulable GPU probe. Keep
  placement proof open and add focused CephFS and West snapshot-check follow-ups.

- Prefer West for reference ingest, S3-to-CephFS sync, free-space health, and nightly sorting.
  Keep node exclusions and resource needs. Three placement probes reached West, and the real
  free-space health Job passed there. Reference ingest still needs GPU admission proof.
- Verify all 86,381 files in the East Dagster copy against the unpublished source receipt.
  Publish that exact receipt under lock, check it from a fresh East-only Pod, and enable the
  daily schedule. Track S3 reports, retained Central history, West outage reads, and the first
  scheduled runs as separate tasks. Add failure and deadline alerts for the Dagster copy.
- Fix the regional S3 copy check to use the source file list captured at the start of each run.
  New West log objects arrived during the first transfers and caused the East check to fail
  after 17,253 files matched. Correct an archive filename check, then pass both regional copies
  and destination-only log and archive readback. Enable the Central and East schedules.

## 2026-09-30

- Deploy timestamped Dragino FPort 3 codecs and the archive sink guard. Store 40 SE01 gap
  candidates in separate ThingsBoard and InfluxDB series with source identity and estimated
  time. Canonical replay and `0x31` requests remain blocked without source-time proof.
- Qualify the Influx full restore and raw-uplink archive against source data. Track primary
  field-metadata repair, standby parity, and ChirpStack regional recovery as separate tasks.
- Close the verified West-primary recovery foundation. Track incomplete Dagster and regional
  artifact copies, production writer fencing and failover, and recovery targets as separate
  follow-up tasks.
- Move Qdrant and MCP together to West compute. The safe restart now stops and starts both Pods
  in order, verifies that they are Ready on the same node, and uses a Job marker and serialized
  retries to recover after interruption. Read an East snapshot while the West Qdrant Service
  had no endpoints.
- Add a daily full Qdrant snapshot on East CephFS. Verify checksum, collection counts, and
  sampled vector search in an East-only restore before enabling the schedule.
- Prove an isolated TimescaleDB West-to-East handoff, mirror-outage catch-up, and return
  through a fresh West claim. Align promoted database credentials before accepting TLS Service
  access.
- Restore the YOLO and SAM3 Mypy gate with scoped import typing, concrete SDK and OpenCV types,
  and checks for missing marker keys. The focused Mypy run passed all source groups.
- Register eight SAM3 Job hostname lists with review dates. Keep the three existing node
  exclusions until the affected workloads pass bounded node tests.
- Pin the SAM3 helper and CVAT semantic launcher Python base images to registry digests. Update
  two raster test fixtures for the current Affine warning and correct the direct ODM test's
  diagnostics mount assertion. Read the alert bridge and reference-ingest node lists from the
  registry in their tests.
- Align the Dagster export contract test with the reviewed coverage defaults used by run
  configuration and operator schemas.
- Extend the Dagster East artifact copy and readback deadlines after the first 51.8 GiB copy
  timed out before publishing its 85,472-file receipt. Keep the daily schedule suspended
  pending a completed retry and East-only readback.
- Scope Dagster East checksum checks to receipt files. The retry copied 86,381 paths but failed
  before receipt publication; East path parity passed, and full hash readback remains open.
- Recheck regional S3 access. The existing namespace credential authenticated to West, Central,
  and East. Create versioned tenant buckets in Central and East, copy and compare both approval
  archives, and pass Central and East archive readback. Deploy suspended regional log and
  approval copy schedules while the remaining readback is in progress.
- Add the Central and East S3 copy schedules to CronJob failure, 30-hour freshness, and
  near-deadline alerts. Verify the updated rules through the live Prometheus API.
- Confirm the full Mac Studio checksum audit after the July 3 path alignment: 506,094 raw and
  242,892 sorted files matched S3 with zero differences. The cluster deadman reported no failed
  checks after the audit completed.
- Restore the repository formatting checks for three map records, an archive backup record, and
  three tests. The full lint gate remains blocked by the tracked YOLO Mypy errors.

## 2026-09-29

- Deploy the selected ChirpStack backup retention: seven UTC days on Mac staging, 30 on East
  CephFS, and 90 on versioned West S3. Require a complete current set before Mac and West
  pruning, and a recent verified set before East pruning. A live East no-op Job and Mac/West
  no-op checks passed; an isolated East fixture removed five expired files. Aged production
  deletion and the next natural Mac run remain open.
- Create a dedicated 100 GiB East CephFS claim and a suspended, versioned Dagster artifact copy
  schedule. A West-to-East mount probe and two-run fixture passed. The first full copy is in
  progress; East-only readback and schedule activation remain open.
- Exclude 22 historical `327.6` disconnected-probe readings from InfluxDB standby repair and
  valid-data parity under the selected quality policy. Preserve their source evidence; no
  sentinel was written or deleted. Full valid-data parity and promotion remain open.
- Copy the ChirpStack age recovery identity to the Mac Studio with mode 0600 and a matching
  SHA-256. An independent 1Password escrow copy remains a manual step.
- Check eight candidate SE01 history and normal uplink pairs against ThingsBoard. All 24
  sampled soil values occur at the normal uplink time, while embedded history times are 26 to
  936 seconds later. Require source-time and event-identity proof before replay decisions.
- Repair 18 historical frame counters and 18 valid SE01 soil values on the InfluxDB standby.
  Restore a dedicated prewrite backup, verify the source and physical destination, rehearse the
  write in isolation, and confirm the live query and TSM/WAL deltas. Leave full valid-data
  parity open; the selected policy excludes 22 invalid sentinel values.
- Capture a fresh West InfluxDB full backup without pruning older snapshots. Restore it in an
  isolated Pod and confirm the July and August readings hidden by the live field metadata. The
  live field-file hashes still match the isolated repair rehearsal; production remains
  unchanged.
- Reject an East ChirpStack backup copy as a complete daily set when its newest raw, core, and
  Redis/MQTT files come from different UTC days. Keep completed files and surface the mismatch
  through the existing Job-failure alert. A manual Job from the deployed CronJob verified the
  September 29 matching-day set; a local shell test rejected a mixed-day set.
- Extend the isolated ChirpStack East-backup recovery check to its PostgreSQL integration. Two
  retained gateway frames decoded as uplinks, added two native archive rows, and produced one
  broker-observed downlink command. Remove the isolated stack after verification.
- Confirm the raw-uplink archive is still capturing on the Mac Studio. A read-only check found
  302,034 application events and 341,563 gateway frames with fresh capture times and no empty
  raw payloads; the archive container is healthy. Keep retention and regional failover open.
- Extend TimescaleDB role, lag, and volume alert rules to the Pacific replica. Its live Patroni
  endpoint and storage metrics passed preflight; the three-region rules passed 30 PromQL
  checks. The new Pacific metrics Service yielded fresh Prometheus series, and all ten
  expressions evaluated empty before the rule was created. Prometheus loaded all ten alerts
  with healthy, inactive evaluations.
- Restore the East ChirpStack core, Redis, and two broker backups into one isolated application
  stack. The matching ChirpStack image served 11 applications and an eight-device list that
  matched PostgreSQL. Size one daily set at 0.751 GiB; 90 sets exceed the current East claim's
  free-space floor. Keep the West outage and original MQTT session checks open.
- Run the maintained PurpleAir collector image and command in a source-only Job on the excluded
  Nebraska node. It returned a 25-field sample with no sink writes. Keep the live schedule and
  exclusion pending a full sink check and drift reconciliation.
- Run full backup deadman and node-review Jobs on Nebraska Shore. Both passed from their
  deployed templates. Retain its shared monitoring exclusion pending separate-day and
  remaining-path checks.
- Release Cisco2 only from the archive-heartbeat exclusion after separate-day authenticated
  reads and a full archive deadman Job on that node. The deployed CronJob and registry match
  the maintained files, and a full Job from that CronJob passed on Cisco2. Retain shared
  monitoring and Dagster health exclusions pending their untested paths.
- Check the historical Northwestern CoreDNS address from that node and a control. The old IP
  timed out from both; all direct DNS Service queries passed. Tenant-visible metrics identified
  16 current ready CoreDNS Pods. Direct UDP and TCP reads passed to every Pod from both nodes.
  A full archive deadman Job on Northwestern reported a healthy heartbeat. Release only its
  archive-heartbeat exclusion. The deployed CronJob and registry match the maintained files,
  and a full Job from that CronJob passed on Northwestern. Retain shared monitoring and
  database-template exclusions. Full backup deadman and node-review Jobs also passed there on
  September 29. Keep that shared exclusion pending separate-day and remaining-path checks.
- Restore East-only Redis and both MQTT broker files into isolated services and verify client
  reads, writes, subscriptions, and new QoS 1 session replay after restarts. Add a bounded,
  hash-checked Pod file transfer after a direct large `kubectl exec -- cat` exited zero with a
  short result. The original `ihv-chirpstack` session expired on restore; real client recovery
  and a West outage test remain open.
- Retain Ry GPU-15's exclusions after its full CVAT cycle passed but a 15-hour node trace
  showed eight Ready interruptions. Retain Nebraska c5038 after a `NoSchedule` remediation
  taint returned. Keep their October 1 reviews due.
- Release only Great Plains Cisco2 from the CVAT autoscaler node exclusion after separate-day
  Redis and scale reads and a full zero-work autoscaler Job on that node. Deploy the narrow
  release and pass a full Job from the live CronJob on Cisco2. Retain monitoring,
  archive-heartbeat, and Dagster health exclusions pending their untested active paths.
- Prove full writable ThingsBoard PostgreSQL backups on the two Nebraska Shore nodes retained
  in the backup exclusion. Fresh Pods passed dump checksum and archive-list readback, and the
  probe files were removed. The updated review registry is deployed, and a Job from its live
  CronJob reported zero due records. Keep c5930 excluded pending separate-day pull evidence and
  c5226 pending a separate-day mount.
- Add a daily encrypted Mac backup for Redis and both ChirpStack MQTT brokers. Manual files
  passed private West readback, complete East copy and readback, and isolated East-only service
  loads. Require all three latest state files from the same UTC day in the East copy Job. The
  Mac watchdog now checks raw, core, and service-state backup receipts in one backup heartbeat;
  its first live check and a subsequent cluster deadman Job passed. The first natural hourly
  East state copy then checked all three files. Keep natural Mac runs, identity escrow,
  retention, notification delivery, and live recovery open.
- Add a daily encrypted backup for the ChirpStack core PostgreSQL database. A manual run passed
  private West S3 byte readback and an off-host restore with matching table counts. Extend the
  East ciphertext copy to include this database. An East-only readback and off-host restore
  matched every table count and digest from the first restore. The first natural hourly East
  copy checked both backup types. Keep Redis, Mosquitto, the first natural Mac core run, key
  escrow, and retention open.
- Let the canonical Map PostgreSQL TLS health Job schedule outside West while preferring West.
  Full Jobs passed on East and Pacific. Keep the suspended native reload check West-pinned.
- Release USD from only the archive heartbeat deadman schedule after its September 28
  authenticated read and a full September 29 Job. Keep shared monitoring and Dagster health
  exclusions.
- Release NYU from only the archive heartbeat deadman schedule after two days of authenticated
  reads and a full Job on that node. Keep shared monitoring and Dagster health exclusions.
- Release Haosu-07 from its sole CVAT autoscaler exclusion after separate-day dependency probes
  and a full forced Job passed. Keep natural placement and active import or scale-write checks
  open.
- Exclude Hartford from the CVAT autoscaler after a natural Job stalled pulling its image and
  failed its 300-second deadline. The next natural Job passed on another node. Keep node-side
  startup diagnosis and path qualification open.
- Release USD from only the 50m CVAT autoscaler exclusion after two days of Redis and scale
  reads. Keep its monitoring and Dagster health exclusions until their paths pass.
- Restore the first natural daily ChirpStack archive dump from its East CephFS copy on an
  isolated workstation. Its ciphertext hash matched the Mac receipt. Bounded counts and ordered
  fingerprints of both raw tables matched the live database. Remove the temporary Pod and
  restore.
- Complete Cisco1 CVAT, Dagster health, and archive heartbeat Jobs with a longer startup
  budget. Keep all three exclusions until separate-day and active-work checks pass.
- Release Ry16 from only the 50m CVAT autoscaler exclusion after two days of Redis and scale
  reads. Keep the monitoring and Dagster health exclusions because their normal CPU requests
  could not schedule. Active import and scale-write behavior remain untested on this node.
- Release Shore from only the archive heartbeat deadman schedule after two days of
  authenticated reads. The first natural Job and a full Job on Shore passed. Keep the other
  monitoring and stateful exclusions until their own paths are checked.
- Repeat the read-only CVAT and Dagster health paths on USD and Mizzou, plus Dagster health on
  NYU, on a second day. All five Jobs completed on their target nodes. Keep exclusions because
  no health script saw an active run Pod and Mizzou's Ready condition changed again today.
- Reproduce the primary's hidden July and August rows by placing its field files into a
  consistent, isolated full-backup restore. Replacing or rebuilding those files restored all
  checked queries with unchanged TSM hashes. Keep production repair gated on a current rollback
  copy, source parity, and a maintenance check.
- Exclude Patternlab from the two archive deadman schedules after repeat containerd start
  failures. The deployed CronJobs and node-review registry match the maintained files; the
  first natural Jobs completed on another node. Keep Patternlab diagnosis and backup-alert
  delivery open.
- Isolate the Influx hidden-row cause in a private live-file copy. Rebuilding shard 53 and 90
  field metadata exposed exact July restore counts and August soil values; restoring the
  original files hid them again with unchanged TSM hashes. Keep production repair gated on a
  consistent rollback copy and source parity.
- Verify the first natural Mac Studio daily ChirpStack archive backup. The LaunchAgent exited 0
  after a fresh encrypted dump, private West S3 upload, and full byte readback. Its dedicated
  deadman then reported a healthy heartbeat. The next natural East copy and separate reads
  without West credentials, including one on East compute, matched the Mac receipt. Keep key
  escrow, retention, alert delivery, and West-outage recovery open.
- Reproduce July and August hidden-row reads in a network-isolated copy of the primary's live
  files. Rebuilding the copied shard indexes and then the full `ihv` series/index state did not
  reveal those rows; keep production index changes blocked.
- Match all 89,010 disputed July Dragino values in the primary's read-only TSM/WAL export to
  ThingsBoard and the standby. Keep the primary query/index discrepancy open; preserve both
  copies.
- Match all 36 August 15–16 source sensor values to a read-only primary TSM/WAL export at exact
  frame times. A narrow Flux query still hides soil values; keep index diagnosis and live
  repair open.
- Check the 18 missing standby frame identities against a fresh live read. Stage 36 valid frame
  and soil points with original timestamps and tag shapes in a review-only plan. Keep sentinel
  policy and live repair open.
- Exclude the same failing RBD mount node from the West metadata snapshot schedule after its
  07:00 UTC Job stalled before container startup. Keep the existing one-node registry profile.
  The next natural run completed on another West node and stored a verified snapshot.
- Find all 18 missing standby frame counters in the primary's August 15–17 data. Stage their
  exact nanosecond timestamps and original tags as a review-only artifact. Keep the primary
  sensor read defect and the guarded standby repair open.
- Match all 23,710 August 3–17 standby Dragino sensor rows to ThingsBoard by device, frame
  counter, key, and value. Identify 18 absent standby frame-counter pairs and 36 checked sensor
  values. Stage a read-only source artifact and flag 18 disconnected-probe sentinel values;
  keep live repair and primary index diagnosis open.
- Decode all 1,077 retained SE01 FPort 3 archive frames without sink writes. Record two
  identical duplicate observations and the embedded-time offset from archive arrival. Align the
  pure history decoder's conductivity scale with a paired FPort 2 measurement. Keep bulk
  history requests blocked while clock policy and dual-sink replay remain open.
- Add a pure SDI-12 unit 4–6 history decoder for the deployed raw, battery, and UV keys at
  embedded timestamps. Tests wrap retained FPort 2 bytes in constructed history entries. Reject
  unknown profiles, invalid response lengths, and malformed UV readings before sink replay.
- Split saturated ThingsBoard history reads before Milesight replay planning or verification.
  Fail when a one-millisecond window still reaches the row limit.
- Reject stored-value and duplicate-row conflicts in the timestamped ThingsBoard history
  planner before a replay can skip an existing key and timestamp.
- Emit canonical flattened `data_*` soil keys from the pure SE01 history decoder at each
  embedded timestamp, ready for both sink reconciliation paths.
- Match all 89,010 disputed July Dragino rows on the running Influx standby to their
  ThingsBoard source key, device, timestamp, and value. Preserve those rows and investigate why
  the primary hides them. Early August does not have exact source parity yet.
- Scope West Influx snapshot-check scheduling away from one node whose backup RBD mount
  repeatedly stalled before the watchdog could start. A fresh Job and the next natural run
  passed on another West node; the latter verified 192 snapshots. The deployed node registry
  reported no due reviews. Keep the backup writer and database placement unchanged, and review
  the affected node mount path by October 1.

## 2026-09-28

- Parse SDI-12 FPort 3 history entries at their embedded timestamps, retaining the vendor's
  battery, version, and exact sensor response bytes. The pure parser passes the first two
  vendor example entries and rejects malformed frames. Keep live history requests disabled
  until device-specific decoding and both timestamp-safe sink paths are complete.
- Start the full Mac Studio checksum audit after the Tailscale file move completed with 9,816
  files and zero errors. The installed LaunchAgent reports `running`; retain the checksum alert
  until its full content report passes.
- Restore the September 29 Influx backup in isolation. It contains four August 17 points that
  the standby lacks. A destructive delete on the disposable copy reproduced the primary's
  bounded query result, but the August 11 canonical rebuild reported equal replicas after a
  14,212,738-line reload. A second restore with the same shard 58 TSM bytes and Influx image
  returned 2,812 early-August DS18B20 rows that the live primary hides. Preserve live history
  while testing the index-state hypothesis and canonical source.
- Review the last 12 overdue node exclusions. Nine current-image Dagster dependency Jobs and
  two local Kaniko scratch builds passed. A West A100 Dagster Job never scheduled at its 4 CPU
  request. Retain all paths pending active workload checks or capacity and stability rechecks;
  the deployed registry and a fresh review Job report zero overdue records.
- Extend Influx standby parity checks. Disjoint August windows show a 46,506-record standby
  count excess across three Dragino measurements. A full-month primary query hides valid
  DS18B20 rows that shorter windows return. An August 17 row comparison found four primary
  points missing from standby. Keep promotion blocked and validate by bounded ranges.
- Review two Nebraska Shore backup exclusions. The pinned PostgreSQL image started from cache
  on c5930, and a read-only mount of the live backup claim succeeded on c5226. Keep both
  excluded pending fresh-pull, separate-day mount, and full backup checks; 12 records remain
  due.
- Review `ry-gpu-16`: a bounded CVAT dependency read passed, while monitoring and Dagster
  health Jobs timed out unscheduled for lack of CPU. Keep all three exclusions; 14 records
  remain due.
- Find the same 89,013 July records on the running Influx standby that appeared only after
  backup restore. Keep standby promotion blocked until its historical parity is verified.
- Test an isolated Influx series delete followed by a new write to the same key. Its July TSM
  removed the deleted value, so the live restore discrepancy remains open.
- Capture a West Fullerton recurrence with field-capture `NodeNotReady`, replacement recovery,
  and a Calico sandbox deletion timeout. Retain its five exclusions while the node has a
  remediation taint; 15 node records remain due.
- Review Hartford's monitoring image startup. Its bounded Job failed during image pull before
  the workload check ran, repeating the earlier failure. Keep four excluded paths pending
  diagnosis and direct checks; 16 node records remain due.
- Review Pitt's monitoring and Dagster health exclusions. Both bounded Jobs failed during image
  pulls before their workload checks started. Keep the exclusions for node-side diagnosis and a
  path-specific recheck; 17 node records remain due.
- Review NYU's monitoring and Dagster health exclusions. Both Jobs completed on the node;
  monitoring now has two days of evidence. Keep Dagster health excluded until a separate-day
  check covers its active run path; 18 node records remain due.
- Review USD's monitoring, CVAT, and Dagster health exclusions. All three bounded Jobs
  completed on the node. Keep the exclusions until CVAT and Dagster health pass on a separate
  day; 19 node records remain due.
- Review Mizzou's three excluded workload paths. Authenticated monitoring, CVAT Redis and scale
  reads, and full Dagster health checks completed on the node. Keep its exclusions because
  Ready changed today and the CVAT and Dagster paths need another day; 20 node records remain
  due.
- Size the East ChirpStack backup claim against the 10 GiB free-space floor. At the current
  dump size, 40 GiB holds 152 copies if size stays flat. No deletion policy is active.
- Record a later Ready transition on West Fullerton. The current tenant Pod and event snapshots
  show no IHV workload on that node or matching interruption event; keep the cause open.
- Review Nebraska Shore and Clemson monitoring exclusions with completed, authenticated deadman
  reads. Shore has its first workload-path pass after a prior scheduling failure; Clemson has a
  separate-day pass but logged an NVIDIA module fallback. Retain both for the specified repeat
  or scoped release; 21 other node records remain due.
- Review Great Plains Cisco1 with current CVAT, Dagster health, and archive deadman probes. All
  three Jobs expired during delayed image startup. A monitoring heartbeat read completed only
  after its Job failed. The Pods later terminated normally. Keep its exclusions and recheck
  startup by October 1; 23 other node records remain due.
- Inspect the discrepant Influx backup shard archive. It contains only its TSM file; the live
  TSM index still contains keys for all five measurements exposed only after restore. Lost
  delete or index state is a stronger explanation, but exact restore fidelity remains open.
- Review Nebraska's PurpleAir exclusion with the current deployed collector. The image passed a
  pull and start check, and a source-only dry run completed without sink writes. Its container
  ran 131 seconds; the maintained CronJob image and command also differ from live. Retain the
  exclusion and review that drift and latency by October 1. Twenty-four other records remain
  due.
- Review Northwestern's monitoring exclusion after separate-day checks. The node remained Ready
  since September 17; 80 normal and 80 TCP DNS lookups and an authenticated archive heartbeat
  read passed on September 28. Retain its exclusion pending the original CoreDNS endpoint path
  and a scoped release that avoids an unplanned database rollout. Review by October 1; 25 other
  node records remain due.
- Restore the latest West Influx full backup into an isolated Pod. Its 17 warning IDs match
  empty undeleted shard groups; all 85 archived shards restored and four buckets opened. Four
  sampled historical windows match live counts. One July window has 89,013 extra restored Flux
  records in five measurements absent from live. A simple isolated delete and restore fixture
  matched its source, so exact restore fidelity remains open for the live case.
- Capture the recurring reference-ingestion failure before Pod evidence expires. Both scheduled
  Pods completed setup, then failed to start the indexer on Patternlab. An email-bridge init
  container later failed there with the same containerd message. A one-off ingestion Job
  completed on another node with 744 PDFs skipped and zero failures. Scope a temporary node
  exclusion to those two CronJobs. The first natural email-bridge run with the exclusion
  passed. Keep the node cause and next scheduled ingestion run open.
- Add a tenant-owned East CephFS copy for encrypted ChirpStack archive dumps. Copy two West
  objects without deleting completed East files. A separate read-only Job without West
  credentials verified both full SHA-256 values and byte counts. A natural hourly run passed on
  East compute. Restore the first ciphertext from an East-only Pod on an isolated workstation;
  raw-table counts and fingerprints match. Add a 10 GiB free-space floor to the hourly Job.
  Keep retention and West-outage tests open.
- Split the Mac archive backup heartbeat from aggregate archive health. Add a dedicated cluster
  deadman and Prometheus rule so a backup failure can alert while the checksum audit remains
  unhealthy. The new heartbeat, scheduled Job, and inactive Prometheus rule passed live checks.
  Keep alert-delivery proof open.
- Record encrypted archive backup failures in owner-only state. Add a separate Mac watchdog
  check for failed, missing, invalid, or overdue backup receipts. Deploy it on the Studio; the
  check passed live and the cluster deadman still reported only the checksum audit. The 36-hour
  deadline enters the existing local transition and cluster deadman state. Keep backup alert
  delivery proof open while the aggregate checksum alert fires.
- Encrypt a consistent ChirpStack archive dump before writing to the Studio external volume.
  Copy it privately to versioned West S3, verify complete byte readback, and restore it on a
  separate workstation with matching raw-table fingerprints. Install a daily backup LaunchAgent
  with internal encrypted staging; macOS denies its access to the removable volume. A manual
  LaunchAgent run completed a fresh dump and S3 readback. Keep natural scheduled-day proof, key
  escrow, retention, and alert-delivery proof open.
- Restore the live ChirpStack archive database into an isolated PostgreSQL container. All
  295,331 application events and 333,864 gateway frames at the dump snapshot matched full
  raw-table fingerprints. Remove the probe.
- Preserve leading-zero decimal source text in ThingsBoard with an exact prefixed companion.
  Deploy the replay image on the Mac Studio; both old SenseCAP deliveries settled after direct
  readback verified all source values. The deadman now reports only the separate checksum audit
  failure. Keep a full audit pending until the Tailscale file move finishes.
- Capture the live archive backlog and checksum-audit alerts. Two retained SenseCAP deliveries
  have a leading-zero payload mismatch in ThingsBoard; keep exact verification and retries. The
  targeted July 3 path repair still needs a full checksum-audit confirmation.
- Fix inclusive raw ThingsBoard reads by widening the API query and filtering to the requested
  interval. The known ATMOS exact point now reads back live; focused tests and both reviews
  pass.
- Capture the September 28 scheduled node-review failure with its Pod termination, events, and
  logs. The checker found 44 overdue exclusions. The September 14 cause remains undetermined
  because its Pod evidence expired. Separate-day CVAT dependency probes passed on both Haosu
  nodes, and a disposable Map claim passed a fresh-Pod PostGIS readback. Keep node
  qualification open. A later condition readback supported retaining seven nodes. One briefly
  recovered, but a scheduled probe never started before PLEG failed again. Four more Ready
  nodes retained blocking taints and stayed unscheduled in bounded probes. A fifth taint
  cleared before deployment. Later CVAT reads passed on that node and a recovered Nebraska
  node. Nebraska also started monitoring and Dagster health probes, while Ry lacked CPU to
  schedule those workload paths. Retain both exclusions for a short recheck. Review the two
  Haosu and Map nodes with their separate-day probes. Keep Haosu-15 excluded while its current
  `CPUFailed=True` condition remains; keep the other two excluded pending sustained CVAT and
  production PostGIS checks. Tusk passed a full read-only Dagster health script with no active
  run Pods. Great Plains Cisco2 passed CVAT, Dagster health, and authenticated deadman reads;
  retain both exclusions for separate-day path checks. Another 26 overdue records need review.
- Exclude oblique video frames from all orthomosaic trials. Retire the July 13 B North and May
  29 Cb video raster candidates; retain their sources and held trial evidence as context.
- Screen the private July 24 Ca–Cc raster along all three outer boundaries and in three
  spectral windows. Reconcile 18 omitted Green cameras; keep the raster held for gaps and
  source checks.
- Screen December 16 H4 COG memory on masked source fixtures and launch a private, instrumented
  full-grid retry with a bounded COG cache. Keep the public COG held until terminal validation.
- Check all three August 4 sorted RGB sets against the retained ODM image list. All 1,954
  frames were selected; keep the southern Big 4 clip held for source or reconstruction review.
- Recheck the separate-stage ODM local PVC probe against the live StorageClass and tenant RBAC.
  An operator-provisioned NVMe PV or provisioner is still needed; track the cross-Pod proof.
- Recheck the July 27 weak band windows and August 11 position points at exact coordinates.
  Alternate matches improve relative position evidence but leave band and cross-date review
  open; keep the private mosaic unpublished.
- Screen the private July 27 composite at 105 route points. Green matches throughout, but 22
  NIR and four RedEdge points and local position variation need review; keep the public hold.
- Build and verify a private July 27 disjoint COG from the exact Big 1 and Big 2–4 trial
  rasters. Native Big 1–4 coverage is at least 99.998%; keep the public hold for full-route
  spectral and position checks.
- Compare both July 27 raster pieces with August 11 road and building landmarks. The sampled
  visual offsets support a private disjoint composite test; keep public quality gates open.
- Screen July 27 Big 1–2 source links. The held match graph has no early-to-later track edges;
  closest native Green pairs do not verify shared ground. Keep the combined raster held.
- Align the six July 3 Studio photo/MRK files with their S3 I copies. Remove six duplicate live
  S3 F keys after byte and version checks; retain the 15 F video and mission-log files.
- Complete the isolated July 27 early Big 1 ODM trial. Every Big 1 boundary pixel is valid, but
  it has no shared valid pixels with the held Big 2–4 raster; keep the public hold and
  investigate source coverage across the join.
- Complete the corrected May 27 Big 2 two-source batch. Public STAC has one derived COG item
  linked to both physical sources; absolute accuracy remains unverified.
- Register May 27 Big 2's two physical source folders after controller v8 found neither in the
  catalog. Keep the virtual mission folder out of source records; retry derived registration.
- Record the May 27 Big 2 visual position review against the selected source manifest. Its
  quality checks pass for visual use; absolute accuracy remains unverified.
- Review the corrected May 27 Big 2 mosaic: 99.99979% native boundary pixels are valid, and
  sampled rows and supported spectral matches pass. Keep catalog registration pending the
  source-position review and deployment.
- Fix the direct-ODM registration path type exposed by the May 27 Big 2 controller. Its
  processor and COG passed, but catalog registration remains held for quality review.
- Review July 24 Ca–Cc's private processor result. All uploads match, but 10 of 170 sampled Cb
  sites have no pixels near omitted camera positions; keep the product private.
- Diagnose the December 16 H4 corrected COG trial's terminal failure: the mask scan passed,
  then COG creation exceeded 32 GiB. No trial output was uploaded; keep the public hold.
- Review the first checksum audit's failed terminal state. Raw bytes match; six sorted local F
  files match the reviewed S3 I copies by hash. Track local path alignment after nightly
  upload.
- Verify July 27 early Big 1 source transfer: all 2,325 selected files match. Full ODM
  processing has started; keep its raster and public quality gates open.
- Start an isolated full ODM trial for July 27's early Big 1 source after live S3, node disk,
  ConfigMap, and empty-output checks. Keep raster and public quality gates open.
- Trace the July 27 Big 1 gap to the omitted early `1158_001` group. Of its 465 camera centers,
  452 lie inside Big 1; all 2,325 source images were excluded from the connected trial.
- Reject the isolated July 27 full-route raster: native Big 1 coverage is zero. The two sampled
  joins improve, but the public quality hold remains until a new candidate covers Big 1–4.
- Verify the July 27 full replacement Job and its isolated upload. All 17,833 output files
  passed the downloaded-content check; keep raster quality review open.
- Rerun the July 13 B North held native-resolution trial with corrected frame poses and the
  same ODX settings. Valid pixels rise slightly, but edge tearing and lower-row warp remain.
- Correct July 13 B North video trial links to selected source-frame times. Recheck the sparse
  path and nearby return pairs; hold old dense rasters until corrected input poses are tested.
- Limit both May 29 Cb SW2–SW3 edges to verified roof matches and rebuild the path. Both trials
  still fail; keep the raster hold and camera/control checks open.
- Test both existing May 29 Cb SW2–SW3 roof pairs as separate graph edges. Each worsens the
  full-route path; keep the Cb raster hold and isolate landmark matches for the next trial.

## 2026-09-27

- Test four May 29 Cb cross-pass edges supported by a shared building roof. The six-pass model
  loses its turn jumps but still fails the SRT path limit, led by SW3 placement.
- Repeat May 29 Cb's full revisit-pair screen with selected-frame poses. Eight new pairs have
  strong COLMAP matches beyond the old distance filter; keep their identity review open.
- Correct May 29 Cb's 108-frame and 765-frame SRT links, then rebuild their pose-filtered
  sparse models. The local revisit fits, but the full six-pass path still fails its gates.
- Correct May 29 Cb's two 6 fps sparse-trial SRT links using selected source-frame times.
  Recompute their path fits; keep the full-interval and July 13 timing audits open.
- Screen May 25 Big 3's third D video and reconstruct a bounded return-lane pair across the
  second and third files. Keep full-route geometry, calibration, and crop selection open.
- Check same-day May 25 D-camera metadata. The 640 px video focal setting has conditional
  support from stills and SRT, but video crop and distortion remain unverified.
- Correct May 25 Big 3 video frame-to-SRT timing from selected source PTS. Recheck the first
  two-pass model and two more return lanes; keep camera, full-route, and raster reviews open.
- Refine the May 25 Big 3 two-pass camera model. Independent calibration remains open.
- Reconstruct two May 25 Big 3 D-video windows in one bounded sparse model. Shared points
  connect the passes; the later timing correction supersedes the original SRT path residuals.
- Screen May 25 Big 3's nadir D video and SRTs. A bounded RGB window has local overlap and
  GPS-linked frames; keep the full raster held pending full-route geometry and crop review.
- Verify May 27 Big 2's spectral-only metadata completion and record the live processor start.
  Keep raster and public checks open.
- Submit the isolated July 24 Ca–Cc four-band ODM diagnostic to a private output prefix and
  retain its approval, Job, Pod, and submission audit in S3 while processing runs.
- Add a private node-local ODM diagnostic owner that requires matching metadata, preserves the
  failed approval state, and keeps processor output outside public derivatives.
- Review the July 24 Ca–Cc full-source metadata hold and verify the four-band preflight while
  retaining the paired RGB files at source.
- Submit a fresh July 24 Ca–Cc metadata preflight because the old cache lacks current family
  and RTK evidence; keep the processor diagnostic pending its terminal review.
- Deploy the node-local ODM shared-log builder to the Dagster runtime and verify the running
  builder's one-volume, two-mount manifest.
- Stream node-local ODM processor logs to the shared scratch claim so written output survives
  loss of the local workspace.
- Review all February 8 Cc selected-source RTK headers, add RGB and spectral source summaries
  and visual reviews to the two live STAC items, and retain unverified absolute accuracy.
- Deploy the sorted-ODM registration accuracy guard in the Dagster runtime and verify its
  behavior on the running daemon after an image-only rollout.
- Add `unverified` absolute-accuracy status to both manually published February 8 Cc STAC items
  and guard future manually authored sorted-ODM reports against missing status.
- Screen two adjacent return intervals against the July 13 B North video trial. Neither
  supplies a reliable shared-point link; keep both partial rasters unpublished.
- Inspect May 29 Cb turn matches and restore two SW2–SW3 links excluded by the SRT proximity
  filter. All resulting six-pass paths still fail the geometry gate; keep raster holds open.
- Verify all 7,360 July 27 selected images after download with zero differences across three
  sources; the isolated full ODM processor has started. Keep output and raster checks open.
- Launch an isolated full July 27 Big 1–4 ODM replacement after fresh source, disk, and
  ConfigMap checks. Keep the public raster held until terminal output and native quality pass.
- Close the July 27 connected-source OpenSfM trial after the Job's terminal upload check found
  16,206 matching S3 files and zero differences. Keep the replacement raster and public quality
  hold open.
- Test each large turn edge in the May 29 Cb sparse graph. Removing the 121–122 edge loses one
  frame and worsens the path; removing the 351–352 edge splits the model. Keep full geometry
  and raster holds open.
- Reconstruct the full May 29 Cb oblique video interval and test two match-graph filters. All
  765 frames register in two models, but their camera paths miss timed SRT by 91.593 m and
  21.891 m RMS. Keep the Cb raster hold and isolate two turn jumps next.
- Verify the July 27 connected three-source OpenSfM geometry. All 220 added Green shots join
  the stable path, and the held pose jump does not recur. Keep full upload and raster review
  open.
- Screen all 765 frames in the May 29 Cb oblique interval and check the trial focal setting
  against same-day M3M stills. Keep native calibration, full sparse geometry, and raster holds
  open.
- Screen May 29 Cb frame pairs near two video paths. The strongest match has six inliers, so
  keep the cross-pass ground link and raster hold open.
- Repeat the May 29 Cb sparse trial on the opposite moving pass. Its 72 cameras fit the SRT
  path with the same fixed focal setting; keep native calibration and cross-pass checks open.
- Reconstruct a short May 29 Cb video pass with 72 frames. A fixed 640 px focal trial fits the
  timed SRT path; free calibration fails. Keep calibration, cross-pass, and raster checks open.
- Format three map review records for the repository lint gate and refresh the open YOLO type
  check task with the current error count. The remaining YOLO errors still block `make lint`.
- Sample May 29 Cb video frames at 3 and 6 fps with timed SRT poses. Verify a local 6 fps match
  chain, archive the evidence, and keep sparse geometry and cross-pass checks open.
- Define a sampled December 16 H4 native validity rule and verify a four-band masked COG on a
  transition window. Teach the coverage gate to read internal masks and add a guarded windowed
  full-grid scanner. Start an isolated full-source COG trial; keep terminal validation,
  replacement, and live approval repair open.
- Start an isolated two-source July 27 OpenSfM trial after verifying 1,252 complete image
  families. Retry on a node with measured local disk after the first two Jobs stopped before
  transfer; keep geometry review and public quality hold open.
- Complete the full July 27 `1308_003` source-only OpenSfM trial. All 517 Green shots form one
  component and the held 0387–0388 pose jump does not recur. Keep the combined raster held and
  stage the bounded two-source trial.
- Deploy and verify reviewed area reporting after scheduled unsorted intake. Full Dagster run
  `dd281510` succeeded, and S3 readback confirmed seven reviewed sets and one same-day group; a
  live PostGIS overlap check confirmed that union area counts overlap once.
- Reconcile the already applied September 18 M3M move queue against live S3 paths. All 35
  approved assignments are present after the reviewed July 3 F/I split; preserve two excluded
  upload fragments and remove the stale repeat-move task.
- Screen August 4 Big 4's held southern gap against the retained RGB source track. The closest
  shot centers recede across the gap, and one nearby frame is sharp; keep full-boundary
  coverage and optical verification open.
- Verify the completed raw half of the first Mac Studio checksum audit: 488,806 matching files
  and zero differences. Keep terminal sorted-report review open while the audit runs.
- Start an isolated full-source OpenSfM trial for the held July 27 Big-route geometry defect.
  Verify 517 complete `1308_003` image families and keep the trial outside the public catalog.
- Block the poorly performing YOLO26 semantic trial from restarting in CVAT. Its task-15
  predictions include frame-sized grape-cluster and vehicle masks, while the accepted training
  split has almost no cluster labels and no vehicle labels. Require reviewed approval for both
  semantic and instance checkpoint controls. Back up task `15`, remove the 5,633 trial masks,
  and verify that all 794 earlier shapes remain unchanged.
- Reconcile the terminal September acceptance manifest with live Jobs. Separate 50 completed,
  nine failed, and three excluded entries; keep orientation holds distinct from three
  nadir-screened processor failures. Do not restart the terminal v23 controller.
- Verify the first scheduled Mac Studio checksum audit started, wrote its state, and appeared
  as a separate watchdog check while nightly upload remained healthy. Keep terminal report
  review open.
- Plan a new F capture across the July 24 seam and western defect, with a bounded planning area
  and higher overlap targets. Keep field review, new source acquisition, and trial verification
  open.
- Repeat the held July 13 B North RGB trial with native-resolution frames. The raster retains
  torn margins and lower texture warp; a cross-date imagery match is inconclusive. Archive the
  trial and keep publication on hold.
- Run a held 36-frame July 13 B North RGB video trial through dense reconstruction. Measure
  native valid pixels and review the COG. Keep publication on hold for edge tearing, lower
  texture warp, and independent geometry review.
- Test bounded July 13 B North RGB video frames with timed SRT poses. Confirm strong 3 fps
  overlap and one 36-frame sparse reconstruction; keep georeferenced raster and valid-pixel
  checks open.
- Recover the May 27 Big 2 controller after its second node interruption. Resume the same
  running source transfer from durable state on a different node; keep processor, raster, and
  publication checks open.
- Register July 13 `DJI_202607131232_005` as one reviewed paired-video source with its B North
  and B South aircraft path, exact MP4/SRT assets, and no block alias. Verify sampled frames
  and GPS, and keep the frame-derived mosaic hold open.
- Restart the approved corrected May 27 Big 2 batch on the current Dagster image. Verify that
  the new controller submits its source-transfer Job and the durable state advances from
  `queued` to `odm_download_submitted`. Keep processor and product quality checks open.
- Deploy the reviewed video-scope policy and register July 3 clips 0003 and 0004 with their
  actual mixed and outside routes. Keep both block IDs empty, retire their review rows with
  audit history, and verify the live catalog and public STAC items against a guarded plan.
- Allow reviewed mixed and outside-block drone video routes to register without a false
  `block_id`. Require route segments and archived evidence, and expose the reviewed scope in
  public STAC metadata.
- Register three paired July 3 M3M videos with exact MP4 and SRT assets and timed aircraft
  paths. Verify all six streams yield a frame and their durations match subtitle telemetry.
  Keep the cross-block route and outside-block landing clip in explicit review without an F
  imagery-coverage claim.
- Split the July 3 `DJI_202607031255_005` photo family and MRK from its F-route video mission
  into the I sorted path without duplicate current objects. Correct the live I source URI and F
  product input path, preserve the product lineage and COG, and withdraw a video-based F
  coverage estimate from public metadata. Verify both public STAC items and S3 readback.
- Confirm that July 24 F's omitted 0118, 0149, and 0156 shots overlap eastern source frames but
  do not bridge the central 0087–0094 track gap. Keep the existing trials and publication hold
  pending overlapping source imagery.
- Record selected-source RTK solution and correction-age counts during direct-ODM preflight.
  Bind the uploaded summary to its source-byte manifest before future catalog registration.
  Hold flagged products until an operator reviews their position evidence for visual use.
  Deploy the Dagster runtime and verify both modality paths in the live daemon.
- Gate the standalone sorted-ODM registration path on the same uploaded source summary and a
  matching operator review for flagged sources before it opens the catalog. Deploy the runtime
  and verify the fixed RGB and flagged multispectral paths in the live daemon.
- Add an unverified absolute accuracy status to new sorted-ODM product contracts; verify the
  public catalog field on the next admitted product. Deploy and verify the Dagster image for
  both RGB and multispectral contracts.
- Define RTK publication treatment: review float and aged corrections, keep absolute accuracy
  unverified without surveyed checkpoints, and track position metadata as open work.
- Exercise the deployed COG coverage screen on both February 8 Cc products and correct the ODM
  resource guide. Keep scheduled-job validation and absolute accuracy open.
- Recheck the held March 25 D videos on the mounted S3 source paths and record the owner-side
  Nextcloud recovery step. Keep both folders and the surviving chunks on hold.
- Publish the February 8 nadir RGB mosaic for Cc after full native-pixel, row-shape, COG,
  source-lineage, S3, and live tile checks. Keep Cb unpublished and the mixed physical source
  on review hold.
- Verify the February 8 fixed-camera RGB trial's filtered-cloud geometry and local orthophoto.
  Complete its isolated S3 upload and full readback.

## 2026-09-26

- Block the February 8 RGB perspective trial before dense processing after its camera fit and
  sparse height check failed. Verify that a separate fixed-camera trial passes sparse geometry
  with all 399 shots, then start its isolated dense stage.
- Hold publication of the February 8 RGB trial after its sparse reconstruction placed most
  cameras below nearby points and stretched the camera focal fit. Archive the RGB and Green
  comparison for recovery.
- Register the February 8 physical Cb+Cc capture once at its exact source path. Keep its
  mixed-view hold, verify its live STAC item, and archive the registration payload.
- Screen the February 8 nadir source footprints against live Cb and Cc boundaries. Archive the
  reproducible estimate and record the physical-source catalog and Cc publication checks.
- Resolve each block in a grouped `BLOCKS` product path for the COG coverage gate. Deploy the
  updated Dagster image and verify the live Cb and Cc lookup for the February 8 trial.
- Verify all 1,995 selected February 8 nadir image headers and test 33 targeted RGB and Green
  image pairs. Complete separate RGB and spectral ODM metadata preflights and start isolated
  processor trials without changing the public catalog. Move cached-metadata verification to
  the ODM container after the first RGB transfer image proved to lack Python.
- Keep CVAT's serverless gateway responsive during long model calls and run two replicas. Retry
  YOLO26 semantic annotation from CVAT on July 24 stream-0 task `15` while preserving existing
  review shapes. CVAT completed 96 frames and added 5,633 candidate masks; all 794 earlier
  shapes matched the backup, every new RLE mask passed bounds and foreground checks, and 32
  sampled masks decoded. Stop the technical trial from CVAT after verification.
- Classify February 8 `DJI_202602081241_003` as 399 contiguous nadir and 298 oblique five-band
  families. Save the exact nadir selection and source review evidence. Keep the failed combined
  processor on hold pending a separate quality-gated trial.
- Accept the July 17 I360 CVAT candidates as-is, train an isolated 11-label YOLO26 semantic
  trial, and add a CVAT menu page to start and stop the model. Fix detector mask output for
  CVAT's bitmap converter. From CVAT, annotate two frames in task `19`; verify all 105 stored
  masks decode with valid bounds and pixels, then stop the model from CVAT. The trial's
  stream-1 mIoU is 0.00611, so its output remains unreviewed and the checkpoint is not
  promoted.
- Deploy a CVAT user-menu launcher for dense SAM3 video passes. The new sorted July 17 P I360
  trial inspected both camera streams and processed all 2,760 frames per stream on two A10
  workers. Pause and resume from CVAT preserved completed masks. Verify all 96 mask arrays,
  then import 86 and 76 candidate masks into CVAT review tasks `17` and `18`. Confirm both
  review jobs, all 11 labels, and sampled pixel matches. A repeat click reopens the completed
  run across launcher updates without duplicate work. Human review remains open.
- Complete the revised dense SAM3 pass on both July 24 P I360 streams. Verify every frame and
  revised class, import 780 and 755 candidate masks into CVAT tasks `15` and `16`, and check
  one stored mask per label and stream against its S3 source. Keep human review open.

## 2026-09-25

- Record that CVAT cannot yet launch the dense SAM3 video pass. Define the source, stream,
  progress, resume, verification, and review-task checks for a self-service CVAT workflow.
- Remove stale phase estimates and completed sensor inventory work. Give the iPhone, `_misc`,
  Dagster placement, and glasses telemetry reviews explicit follow-up steps.
- Remove completed raster proofs from the map tracker and keep the remaining processing,
  catalog, map, and derivative checks as open tasks.
- Replace the foundation and ingestion phase histories with live-data, extractor, publication,
  and event-intake tasks.
- Reduce the field-capture tracker to its open CILogon callback and live sign-in checks.
- Shorten the map priority tracker to open actions and explicit review steps. Record the May 27
  controller's node failure and release its abandoned queued S3 lock ticket.
- Admit the corrected May 27 Big 2 controller and restore its empty scratch approval from the
  verified S3 mirror. Queue processing behind the active media-report lock on a healthy node.
- Start a separate dense SAM3 candidate pass for grapevine trunks, support types, grape
  clusters, people, vehicles, and split dirt/ground cover on both sorted July 24 P I360
  streams. Create new CVAT review tasks and document the candidate-only label contract.
- Bound the revised SAM3 batch to 60-frame tracking windows after a crowded grapevine-trunk
  window exhausted one A10 GPU. Verify the failed segment on an A10, restart the 16-GPU batch,
  and document the difference between segment parallelism and single-window GPU memory.
- Complete dense SAM3 candidate masks for both streams of the sorted July 24 P I360 video.
  Verify every source frame and segment, then import sampled masks into six CVAT review jobs.
- Reconcile the live December 16 H4 COG with its failed recovery records. Locate the source
  orthophoto at its current path and document the missing validity mask before another retry.
- Repeat the large `kubectl exec` transfer with exact byte and SHA-256 checks. Preserve the
  unresolved truncation task because five current transfers passed without a cause.
- Check the public Scout timeout against live requests and database waits. Keep the incident
  open because its September 18 logs are no longer retained.
- Save a separate approved May 27 Big 2 processing candidate after full native source review.
  Record the stopped batch and cluster admission hold without claiming a new mosaic.
- Locate the August 4 Big 4 missing pixels inside the source raster grid along one edge of the
  held boundary clip.
- Check all native headers, MRK matches, and Studio-to-S3 bytes for six May and June mission
  sources. Admit a corrected May Big 2 pair in a dry run; retain the two existing paired
  mosaics.
- Publish the August 4 Big 1–3 boundary clips on one item. Hold Big 4 at 98.2623% native
  coverage while retaining the full mosaic and local clip for review.
- Publish and attach the August 11 Big 1–4 boundary COGs to one existing product. Verify native
  coverage, public tiles, and saved Big 4 browser rendering after an isolated retry.
- Publish and attach the July 20 Big 2, Big 3, and Big 4 boundary COGs. Verify native coverage,
  public tiles, one STAC product, and the saved Big 4 map view.
- Publish and attach the July 20 Big 1 boundary COG. Verify its native coverage, public tile,
  unchanged product count, and saved map view.
- Publish and attach the August 17 Big 4 boundary COG. Verify its native pixel count, public
  tile, unchanged STAC product count, and saved map view.
- Align CVAT source storage and seed creators with the live unsorted and sorted S3 roots. Fetch
  the moved I360 source from sorted S3, verify SAM3 through the recovered gateway, and document
  manual SAM3 and YOLO26 scaling.
- Publish and attach the August 17 Big 3 boundary COG with 100% native valid-pixel coverage.
  Verify its public tile, existing STAC item, and saved map view.
- Screen July 27 H4 camera heights against archived surface models. Keep salvage on hold until
  the vertical reference, model fit, and flight path can establish canopy clearance.
- Publish and attach the August 17 Big 2 boundary COG with 100% native valid-pixel coverage.
  Verify the existing STAC item, public tile, and saved map view.
- Publish and attach the August 17 Big 1 boundary COG. Verify native valid-pixel coverage,
  source and boundary identity, public tiles, one STAC item, and map view persistence.
- Add guarded boundary-clip attachment to the existing published raster item. Require
  caller-supplied source and boundary evidence, valid native-pixel counts, a matching public
  URL, and a unique clip identity.
- Add a lossless native-grid boundary COG writer with exact valid-alpha pixel counts and an
  immutable output path. Keep publication and catalog registration as separate steps.
- Add one-product map views for a full mosaic and its published boundary clips. Keep the view
  choice across reloads without increasing the raster count.
- Check native image overlap and capture settings for May 27, June 22, and July 20 mission
  candidates. Keep the oblique May source and the separate July sessions out of joint ODM work.
- Deploy the sorted set detector to the Dagster run launcher, daemon, and webserver. Confirm
  the image pull, live finding checks, ready Deployments, and webserver HTTP 200.
- Retire 1,174 copied Cd and H5 JPEGs from `images/` source folders. Rebind two RGB mosaic
  records to the real capture sets and clear the stale source IDs and gallery rows.
- Remove 3,933 December E source copies that the Studio backup sent to S3 again. Keep both
  canonical source sets and their distinct mosaic variants; clear the stale gallery rows.
- Retire the 28 exact duplicate August 7 files nested under the August 4 set from S3 and both
  Studio volumes. Keep the existing August 7 set and derived product. Remove the stale gallery
  entry and flag nested captures, conflicting media dates, and cross-set media copies in
  reports.
- Refresh the public August 4 gallery after validating all 3,107 sorted source identities. Date
  its then-nested 487-position capture August 7 and keep the parent 500-position plot separate.
- Publish and deploy the current Dagster image after registry recovery. Verify a fresh cluster
  pull, both service rollouts, and a live read-only replay of seven reviewed capture sets;
  close the return-flight coverage task after all nine boundary ratios match.
- Complete the isolated July 27 OpenSfM trial. All 71 Green shots reconstruct with a continuous
  camera path; keep the defective combined mosaic held pending wider-group diagnosis.
- Retry the July 27 OpenSfM trial on another node after the first Pod failed to pull rclone.
  Check all 355 downloaded images before reconstruction; keep outputs separate.
- Start an isolated OpenSfM trial on 71 complete July 27 `1308_003` families around the saved
  camera jumps. Keep its outputs separate from the held combined mosaic.
- Match native July 27 Green frames across a saved 458 m camera jump. Confirm substantial
  source-image overlap and retain the combined mosaic's public hold.
- Isolate the Dagster rollout blocker to GitLab's token service, which returned HTTP 503 from
  the local Mac. GitLab's health URL also failed from a cluster Pod. Keep rollout open.
- Decode the held July 24 F OpenSfM track graph. Confirm no direct central seam track and weak
  final-point links for all three omitted shots; retain the publication hold.
- Measure local spectral-band matches in two June multispectral COGs. Keep broader NIR
  alignment and ODM quality improvement open where stable matches or same-source comparisons
  are missing.
- Retire the duplicate August 11 standalone Big 4 item from the live catalog and public STAC.
  Keep the shared source, combined product, both COGs, and audit history.
- Hold the damaged July 27 combined orthomosaic in the live catalog and public STAC. Preserve
  its COG and audit history while removing the public raster asset.
- Compare the two held July 24 F terrain meshes with a USGS 3DEP DEM. Confirm a large western
  height defect in the reused 191-shot mesh and keep both trials out of publication.
- Project the July 24 F native Green frames through both saved reconstructions. Find thin
  central pair support at local terrain height and keep the isolated trials on quality hold.
- Hold direct-ODM catalog registration when a COG covers less than 99% of its assigned live
  boundary; retain a measured coverage report and validate the screen against June and H4 COGs.
- Correct the ODM quality record: current COG conversion and registration do not measure valid
  pixel coverage or band alignment.
- Trace all RGB inputs in four June ODM products to seven source folders and find 144 RTK float
  photos. Record the missing GCP and checkpoint evidence that prevents an absolute-accuracy
  claim.
- Hold direct-ODM RGB and multispectral publication when fewer than 90% of initial shots
  reconstruct or the result has more than one component. Live rollout remains pending.
- Review additional May 29 H4 and Cb video frames and retain the single held source with both
  links while its exact H4 viewing footprint remains unresolved.
- Trace July 27 combined-mission camera jumps through the saved OpenSfM match graph and name
  adjacent pairs for an isolated reconstruction review.
- Screen direct-ODM multispectral GPS errors before COG and catalog publication, with a durable
  review report and retryable S3 read failures.
- Find July 27 combined-mission geometry defects and large ODM camera-to-GPS differences;
  record a quality hold pending guarded public-map removal and reconstruction diagnosis.
- Compare the duplicate August 11 Big 4 orthomosaics and select the combined product for public
  catalog retention after a guarded live retirement.
- Check public COG and STAC delivery for five combined Big-route missions and sample their
  valid raster coverage within all four route boundaries.
- Record the current NRP OIDC and registry access blockers for the pending map rollout.
- Reconcile current S3 paths, filenames, and sizes for 21 held M3M sources without clearing
  their processing holds.
- Record July 27 H4 source flight settings and the unresolved canopy-clearance check before
  another reconstruction test.

## 2026-09-24

- Add a versioned direct-ODM input-family preflight and record the preserved June 26 B North
  RGB files separately from its 1,440 processed spectral images.
- Roll out the input-family guard to the West Dagster run launcher, daemon, and webserver.
- Reconcile twelve historical orthomosaic source links against physical capture folders and
  retire seven empty group source aliases.
- Replace 25 older orthomosaic source IDs with their existing physical source records across 23
  products.
- Reconcile the remaining nine orthomosaic products against physical captures and retire nine
  more empty group source aliases.
- Guard direct ODM registration against virtual group source records and unresolved physical
  input links.
- Roll out the source-link guard to the Dagster run launcher, daemon, and webserver.

- Check July 24 F native Green image matches independently against a connected comparison pair.

- Compare saved July 24 F Green feature matches across the held seam and missing cameras.

- Inspect native July 24 F Green frames and estimate camera support along the held mosaic seam.

- Compare the two isolated July 24 F terrain meshes and retained camera positions. The reused
  mesh has a deep western depression inside F, while the central seam remains on review hold.

- Roll out the corrected Dagster image with the ODM geometry guard to the West v2 run launcher,
  daemon, and webserver. Confirm both Pods are ready and the webserver responds.

- Pin the Dagster runtime to SQLAlchemy 2.0.52 and check the selected PostgreSQL driver during
  image build after a 2.1 image failed service startup. The prior live image was restored.

- Stop new versioned ODM jobs after point filtering when cloud spans greatly exceed the source
  GPS span. Record the decision and resume meshing only after the check passes.

- Compare completed June 1 CephFS and node-local ODM stage times. Confirm a post-policy
  node-local job used `--skip-3dmodel` and produced an orthophoto; retain the geometry guard as
  open work.

- Hold the historical March 25 F RGB orthomosaic for review. Its 140 oblique inputs and warped
  east texture make it unsuitable for nadir measurement. Keep the source and COG, and omit its
  raster asset from public map imagery.

- Complete the ODM source-orientation admission audit. The old batch controller is terminal;
  live Dagster services use the orientation-aware build. Record a separate quality review for
  the historical March 25 F product.

- Screen all 50 completed ODM candidate source groups. Two contain non-nadir RGB: June 26
  B-North has 230 RGB-only oblique captures, and the completed March 25 F run used 140 oblique
  photos among 141 inputs.

- Screen five completed ODM source groups for camera pitch. June 26 B-North has 230 oblique
  RGB-only captures; its 360 complete spectral families match nadir RGB.

- Verify May 25 Big 1's 2,930 selected images with a fresh metadata preflight after excluding
  the node that evicted the first attempt. All parsed pitches pass the nadir limit.

- Show Scout note titles on map labels and record cards, move workspace Sign out to the lower
  right, and add a close control. Add collapsible workspace sections, admin-only owner
  filtering, owner editing and deletion, and retained version history with recovery. Expand
  Active Layers with visibility and opacity controls for imagery, Scout, Boundaries, and
  Sensors. Roll out the auth, API, and frontend images, and assign the `joeording3` account the
  admin role. Verify the live workspace, public notes, layer controls, and full lint.

- Preflight failed node-local ODM entries with a fresh source download and token-specific
  orientation evidence before an explicit processor retry.

- Add an explicit low-resource orientation preflight for failed CephFS ODM entries. Keep the
  failed processor state and audit intact until an operator reviews the new metadata Job.

- Give orientation-aware ODM metadata Jobs a versioned identity. Refuse processor admission and
  explicit retries when an older metadata Job lacks that proof.

- Review the January 17 Cd companion as a separate source. All 298 RGB headers are oblique, so
  it remains excluded from ODM. Five one-second filename splits retain complete spectral
  capture sequences.

- Match every selected image to a parsed photo and check its pitch during the low-resource ODM
  metadata stage. Record unknown and non-nadir photos, hold the whole set before high-memory
  processing, and repeat the check when a processor uses the metadata cache.

- Derive a published ODM COG's catalog storage prefix from its S3 path when the product plan
  omits that field. Reject a declared prefix that does not contain the COG before registering
  its source, so a sorted alias cannot mislabel the derived record.

- Publish the reviewed July 3 P COG and register it against its actual unsorted native source.
  The public range, TiTiler, spatial, raster, and band checks passed. Correct the individual
  coverage lineage, remove the empty sorted alias, and retain the original batch plan and
  quality hold in recovery history. Fix registration of assigned unsorted sources so their
  catalog storage prefix follows the actual S3 path.

- Complete the isolated July 24 F undistorted-cache trial and verify 2,458 uploaded objects. A
  full raster audit found 96.873% valid F pixels, but 250 F rows are empty and a central
  featureless seam remains in all four bands. Keep the trial outside the public catalog.

- Review the July 3 P bounded ODM trial. Its terrain extent shrank from kilometres to about 292
  by 257 m, and a full raster audit found 99.735% valid P pixels with no empty P rows. Native
  window checks found at most a one-pixel relative band shift. Keep the trial isolated until
  canonical COG and public catalog checks pass.

- Start a third isolated July 24 F trial from the bounded 191-camera checkpoint. Rebuild its
  missing OpenSfM undistorted images from native inputs, verify every band NVM reference, and
  resume texturing. Keep its output outside published imagery pending a full quality review.

- Root-anchor the direct ODM upload filter so it omits only native source `images/` and retains
  nested OpenSfM undistorted images needed to resume texturing. The July 24 F 191-view reuse
  trial reached a bounded terrain mesh, then failed because its older checkpoint lacked that
  cache. Dagster image
  `sha256:a4f798b2261d34fa291a42b10e8683400a7baed10f8bbd4775b09514751bad67` is live in the
  webserver, daemon, and run launcher. The failed trial stays isolated while cache regeneration
  is investigated.

- Correct the July 24 F checkpoint reuse trial's shell preflight and launch a separate v2 Job.
  The first Job copied the saved inputs but stopped before ODM ran. Remove its 1,588 duplicate
  object versions after S3 readback. The replacement retains the 191-camera reconstruction and
  keeps all trial outputs outside the published path.

- Start a second isolated July 24 F ODM trial from the saved 191-camera reconstruction. The
  first bounded trial omitted six positions around its central smear; the saved checkpoint
  retains three of those six. Rerun point filtering and downstream stages with the reviewed
  boundary, keep both earlier outputs, and hold publication pending image-quality review.

- Review the isolated July 24 F bounded ODM trial. It finished with a 185 by 166 m terrain mesh
  and a four-band orthophoto, but retained only 188 of 194 camera positions. A full pixel audit
  found 94.959% valid coverage inside F. The central smear, west-edge gaps, and remaining low
  elevation keep the trial outside the published catalog.

- Split direct ODM metadata parsing into a 2-CPU, 16-GiB Job using the pinned ODM 3.6.2
  `dataset` stage. Record source SHA-256 hashes and the native metadata-cache hash before
  allocating full processor resources. Both shared and node-local processing verify the exact
  source bytes before reusing the cache; node-local retries can reuse a successful preflight. A
  live trial parsed all 665 May 25 Big 2 RGB images and saved 665 source hashes before removing
  its temporary source copies. A ten-image replay verified the byte hashes and loaded ODM's
  cached `images.json`. Dagster image
  `sha256:2e0b8277c880e76c465d33e8a83436d59ef47a5f547528f456f35f3f1b368e7a` is live in the
  webserver, daemon, and run launcher; both Deployments are ready.

- Start a separate July 3 P ODM trial with all 1,905 native images, a boundary containing the
  live P block, and `--skip-3dmodel`. Keep its outputs outside the published ODM path until
  geometry, valid coverage, row shape, and band alignment pass review.

- Diagnose the July 3 P orthophoto render OOM against its saved 381-camera reconstruction. The
  source still has all 1,905 native images. The terrain mesh extends far beyond the capture; a
  reviewed camera-margin boundary contains the live P block. Keep publication on hold while a
  separate bounded trial is prepared.

- Start an isolated July 24 F ODM trial with all 970 native images, a reviewed F block
  boundary, and `--skip-3dmodel`. The failed checkpoint remains intact. The trial writes
  outside the published ODM path and needs geometry and image-quality review before
  registration.

- Correct the June 26 B North product's individual coverage provenance from capture 004 to its
  approved input, capture 008. Preserve the historical plan, publish a corrected report, and
  verify the updated live catalog and public STAC item. Reject future single-source plans whose
  individual coverage evidence names another capture.

- Rechecked the excluded frontend node. It remains Ready but has the NRP reservation taint, so
  the direct image-pull probe remains unschedulable. Keep the workload exclusion pending a
  reservation-free pull check.

- Retry read-only PostGIS boundary queries after transient shutdown or connection timeout
  errors. The retry has five delays and leaves credential, SQL, and boundary-data errors
  visible. The September 10 and 11 unsorted run records confirm both transient connection
  errors. Dagster image
  `sha256:0ac1c7914d8db97087f30457702999ab845a01006f24e5a9983e333ca9e5f2b7` is live. An
  injected shutdown recovered on the second attempt. Run `1d0274d5-0e72-47a1-9ee8-1820f3db4987`
  completed 61 steps and published five fresh S3 artifacts; the reopened review JSON has 58
  rows.

- Prefer a valid, shared Mini filename date when a copy folder gives a conflicting day. The
  reviewed December 14 capture had copies under December 15 and January 8 folders; its stored
  video and photo metadata confirm December 14. The old copies are absent from current unsorted
  storage. Dagster image
  `sha256:93cebc322ac5a9cf3f1c72f91d0cb0f4da5489bf48322a4edad6c9b5f49f0da3` is live in both
  deployments and the run launcher; its date selector returns December 14 for both historical
  paths.

- Filter `(0, 0)` missing-GPS markers from sidecar parsing before intake counts and spatial
  assignment. A regression routes the June 8 Mini track with 630 zero pairs to `missing_gps`
  review. A June 1 Mini track keeps its 5,476 valid points despite 959 later zero pairs. Roll
  out the verified Dagster image to the webserver, daemon, and run launcher. Read both stored
  SRTs through the deployed parser to confirm the counts.

- Audit the missing March 25 M3M videos on the Mac Studio, S3, and Nextcloud. Confirm both
  complete MP4s are absent from live storage and this account's Nextcloud deleted files. The
  shared-folder owner's trash is inaccessible to this account. Keep both integrity holds and
  all three surviving chunks pending a verified complete recovery.

- Audit the May 25 Big 3 video-frame exports at their sorted source path. Confirm the 12,632
  TIFFs track the first F video, check all six video/SRT frame counts and timing, and inspect
  sample TIFF headers and pixels. Keep the source out of native multispectral ODM processing
  until a calibrated video-frame sample passes overlap and optical checks.

- Retire the duplicate December 13 E source catalog records and 3,933 duplicate current source
  versions after matching their inventories and checking representative object hashes. Retire
  inaccurate Cd and H5 source aliases. Give four distinct alternate COGs accurate product IDs
  and canonical lineage; verify the public catalog and unchanged COG URLs.

- Roll out the separate Dagster run-pod health CronJob manifest after verifying both pinned
  images, the runtime copy, Python module path, and `PYTHONPATH`. Its first scheduled run
  succeeded with the new images. Preserve the schedule, alert state, node exclusions, and
  failure history.

## 2026-09-23

- Bound Dagster Postgres connection attempts to five seconds. An isolated Pod on the affected
  Fullerton node reproduced the startup stall, then reached readiness through Dagster's retry
  with the timeout. Both live services are ready with the setting, and future run Pods inherit
  it. The lower-level cause of the first failed connection remains unknown.

- Recheck the excluded frontend node with an isolated image-pull Pod. A later NRP reservation
  taint prevented placement. Retain the exclusion and the open direct-pull check.

- Review the May 29 `DJI_202605291338_005` secondary H4 video pass against its telemetry and
  sampled frames. Preserve the proposed Cb association, unresolved H4 association, original
  source location, and processing hold.

- Reconcile January 7's 286 RGB photos with 260 MRK positions: 26 later RGB-only photos reset
  the sequence. Audit the two December 13 E folder pairs and live references. Preserve both
  source copies, all derived products, and the legacy Cd and H5 input aliases.

- Require a SHA-256-verified native-header review before approving a new joint ODM candidate.
  Check every source's full image count, band families, camera pose, capture identity, and MRK
  registration. Keep June 5 F and October 2 P on hold and preserve prior durable approvals.

- Rename the TiTiler image-preparation helper to cover band metadata and alpha validity. All
  five reader integration tests pass with the changed source in the pinned runtime.

- Separate the Dagster run-pod health CronJob manifest from the core service apply. Match the
  live Deployment environment order and verify equal parsed instance settings. Keep the live
  health CronJob running until its images and command receive an independent rollout review.

- Compare the retained June 17 joint and separate Big 2 orthomosaics at stable landmarks and
  against five other capture dates. Record spatially varying relative offsets, keep both
  products public, and defer absolute accuracy claims until surveyed control is available.

- Document the local ODM processor memory override, retry evidence, and completed storage
  migration in the orthomosaic quality guide.

- Add an optional local ODM process memory budget for a failed-job retry. Stream process output
  to Pod logs and keep the workspace log and exit code for the upload stage. The February 8
  retry reached its 320 GiB memory limit after the workspace-size repair. Deploy the verified
  runtime image. A 512 GiB retry stopped at its free-space guard on a low-disk node. Queue a
  second retry pinned to Fiona; it could not schedule its memory request. Queue a third retry
  on an audited high-disk node with 16 CPUs and matching ODM concurrency. The Job scheduled and
  passed its startup disk guard. Download finished, and ODM reached image matching. Processing
  and publication remain open.

- Complete verification of the four contribution-repair products. Confirm public delivery and
  exact source registration. Compare valid boundary pixels, local registration, and stretched
  overview previews. Retain the H5, Cd, and March 3 joint products beside their separate
  products. Retain the June 17 joint product beside the separate Big 2 product. Do not replace
  an existing product because the checks do not establish better registration or optical
  quality.

- Restore TiTiler band descriptions for multi-band and reordered reads. Preserve source pixel
  values, numeric statistics, expression results, and alpha validity. Deploy the adapter and
  verify corrected live labels with exactly unchanged numeric statistics.

- Reuse S3 connections for image extraction. Save embedded-GPS cache entries after each batch
  of 64 objects so interrupted scans retain completed work. Preserve extraction settings,
  source order, and full-object fallback. Verify deployed checkpoint recovery with 66 frames.
  Reexecute only the failed report step and merge. Both pass. Verify S3 publication of the
  391-part report and release of the retry lease.

- Use one image-reader helper to resolve the S3 endpoint and region for both header and full
  reads. Keep the existing client cache keys, environment defaults, and video path unchanged.
  Full validation passes 4,188 main tests and 147 Dagster tests, with five runtime-only skips.

- Allow an audited local ODM workspace budget above the default. Apply it to the volume and all
  container reservations. Reject invalid values and reduced budgets. Preserve processing
  settings and source selection. Deploy and verify both Dagster services and controller v20.
  Queue a suspended 656 GiB retry with a startup free-space check and normal capacity
  admission.
- Verify March 3 COG delivery and six exact native-patch matches across all five bands. Catalog
  registration contains all three sources and retains incomplete N coverage. June 17 starts
  downloading after the failed metadata-report run releases its lock.

## 2026-09-22

- Reject nonempty native-image exclusions outside root-only ODM downloads. Preserve the
  transfer Job name when exclusions are present. Keep workspace uploads and empty exclusion
  lists unchanged. Verify the packaged guard in both Dagster services and controller v18.
  Remove stale controller product-code overlays while preserving the queue and active Jobs.

- Check the four contribution-repair groups against the live queue and public catalog. H5 and
  Cd are published beside the separate products. March 3 completed reconstruction and is
  uploading; June 17 remains queued. March 3 retains the same 1,612 camera positions. Cd adds
  37 reconstructed positions without losing earlier positions. H5 retains the same positions.
  Patch checks find relative displacement and remaining distortion. Keep product replacement
  open.

- Fix the solar power table placeholder and format its documentation for repository checks.
  Preserve all calculations and assumptions. The full `make all` gate passes.

- Restore Vite development styles with a fresh nonce for each page. Keep the production CSP and
  static preview policy unchanged.

- Repair Scout attachments with public HTTPS upload URLs, complete signed headers, an exact
  page-policy host, and a browser upload CORS rule that preserves existing rules.

- Align map controls and restore hidden Active Layers panels. Center the vegetation-help text.
  Match the basemap button to navigation controls. Keep timeline labels within the control.
  Space timeline labels for the available width and align ticks with the slider thumb.

- Add group checkboxes to the Boundaries and Sensors menus. Put vineyard blocks in a separate
  Blocks container. Let users group sensors by block or sensor type, with persistent grouping
  and selections.

- Apply eight catalog coverage corrections and admit four same-day reconstruction groups.
  Include the omitted June 17 and March 3 sources, plus the reviewed H5 and Cd trials. Exclude
  F and P trials after complete native-header checks. Preserve existing products, raw folders,
  and all 58 earlier queue entries.

- Audit 152 native M3M set IDs against same-day tracks, actual ODM inputs, and published
  products. Confirm June 17 Big 3 and March 3 G processing gaps, June 1 and June 8 label gaps,
  and four older reconstruction candidates. Record repairs without changing production state.

- Correct imagery labels from route IDs and approved boundary associations. Add the August 11
  Big 3 completion source to its queued joint reconstruction, and recover five approved Big 1
  photo sets omitted from processing. Preserve raw folders and existing running jobs.

- Review ten remaining July and earlier M3M holds with 21 same-day companions. Record 18
  proposed associations and verify 52,636 source objects. Preserve incomplete March 26 and June
  3 coverage. Separate native and video estimates in the mixed July 13 set, and retain the July
  24 H4-video/H5-photo move hold.

- Review ten June 22–July 8 M3M captures with 17 same-day companions and 20 proposed
  associations. Verify 43,279 source objects. Preserve video, geometry-recovery, and fragment
  holds. Keep raw folders separate and report complementary Big route unions.

- Correct the temporary native-track review filter to retain passes across concave boundary
  edges. Rebuild two earlier reports: June 17 Big 3 is 93.79% and June 8 Big 3 is 96.94%.
  Withdraw the proposed June 8 catalog correction. No live catalog value was changed.

- Review ten June 12–19 M3M captures with five same-day companions. Record nine proposed sets,
  one assignment hold, and seven video processing holds. Verify source inventories and preserve
  the corrected June 17 Big 3 union.

- Review ten June 5–12 M3M captures with eight same-day companions. Record coverage estimates
  and five oblique-video processing holds. Preserve incomplete Cc tags and the June 8 Big 2
  group. Source files and catalog assignments remain unchanged.

- Complete the storage migration and retire 323,821 old keys while retaining original versions.
  Verify catalog references, all 65 public rasters, and zero-change Studio backup previews.
  Restore processing and backup schedules. New jobs use matching raw and published set paths.

- Parallel identity checks preserved 30,262 existing Studio upload approvals. Unload paused
  backup agents and validate their saved inventories before restoring schedules.

- Correct six standalone ODM/COG manifests and catalog product defaults to use matching
  published set paths. Preserve capture folders, reject retired mission output plans, and
  update path contracts and documentation. Unassigned catalog records use the actual intake
  root. Live reference changes remain part of the migration.

- Prepare matching raw and published set paths, normalize imagery boundary aliases, and exclude
  processing outputs from raw backups. Move Studio folders and start verified S3 copies. Live
  catalog and pipeline references are updated. Upload previews selected zero files. Original
  object versions remain available during old-key retirement.
- Disable the separate full 3D mesh in new direct-ODM jobs. Retain high-quality dense
  reconstruction, the orthomosaic surface, calibration, and resolution limits.

- Exclude three known oblique or mixed-view processing datasets from the active ODM batch. Stop
  the March 25 boundary experiment and preserve source files and execution history.

- Exclude downloaded Dragino HTML and upstream firmware clones from Prettier. Fix formatting in
  our research documents and preserve power formulas as literal text.

- Separate the Sunday checksum audit from nightly upload. Each has its own LaunchAgent and
  status. The read-only audit no longer holds the media inventory lock that ODM publication
  uses.

- Direct ODM now supports sequential download, processing, and verified upload on node-local
  scratch. Existing CephFS jobs retain their state. Local retries download fresh sources.

## 2026-09-19

- Accept 63 pending imagery sources and queue 42 native-image sources as 32 processing
  datasets. Preserve technical holds and all boundary associations. Verify six combined
  missions with capture metadata and overlapping image pairs.

- Review ten April–June captures with fourteen companions. Propose seven sets, retain three
  incomplete estimates and three assignment holds, and flag exported video frames before ODM.
  Hold the May 29 Cb video source pending review of its secondary H4 scan.

- Review ten March M3M captures with four same-day companions. Keep six proposed sets
  incomplete, hold four video-led sets, and flag two missing video counterparts for recovery.

- Review ten older M3M captures with three same-day sorted companions. Propose six boundary
  associations across five sets and hold five captures with unresolved coverage or viewing
  direction.

- Inspect the June 3 H4 nadir alignment. Extreme sparse outliers disappear, but fewer camera
  positions reconstruct. Start an isolated dense test and retain the publication hold.

- Complete the July 27 H4 high point-cloud comparison. Gaps decrease slightly, but distortion
  remains. Preserve the published mosaic. Identify mixed viewing angles in June 3 H4 and start
  a separate alignment recovery test with verified copies of downward-looking images.

- Expand ODM scratch storage to 4 TiB and admit three more approved downloads. Verify the
  repaired Big 4 sources and B North raster coverage. Start an isolated H4 quality comparison
  with automatic evidence collection.

- Separate active ODM and transfer admission in the ingestion recovery controller. Resume two
  failed datasets and hold two invalid meshes for inspection.
- Use dense RGB reconstruction and high point-cloud quality for new orthomosaics. Preserve
  multispectral calibration, increase processing memory, and extend processing deadlines.

## 2026-09-18

- Inspect July 27 H4 eastern source frames. Record sparse consecutive matches and wide capture
  spacing, with usable green-band detail. Preserve the overlap assumptions and unresolved
  recovery work. Keep published imagery unchanged.

- Test three ODM settings against an unchanged July 27 H4 multispectral control. More matching
  neighbors reduce gaps but retain severe distortion. More features increase gaps. Ultra
  quality loses positions. Keep the published mosaic and production settings unchanged.

- Accept 11 July 23–27 capture sets and review ten more sets plus two same-day companions under
  the 85% coverage policy. Preserve deferred moves and separate mixed-boundary sources.

- Lower operator area-coverage review to 85%, record twelve approved captures, and review ten
  more sets with same-day groups. Retain source identities and deferred move status.

- Title the page IHV Capture GPS Gallery and group captures by day, newest first. Keep date
  headings and counts in sync with filters and automatic refresh.

- Use GPS available, GPS absent, and No GPS in gallery filters and capture cards.

- Review ten more M3M captures and five same-day companions. Record six incomplete sets,
  complementary Big route coverage, capture gaps, and excluded return-flight segments.

- Record August 4 and August 11 route groups with individual and union coverage estimates.
  Exclude a nested August 7 fragment and retain all source files.

- Add an Imagery Sources gallery with per-capture GPS plots and automatic metadata-report
  updates.

- Activate the ODM image's GDAL environment for rendering and COG conversion. Add same-day
  photo-group inputs with collision checks and retained source and coverage provenance. Keep
  UgCS products in their canonical publication namespace. Read every STAC page in the map.

- Rename imagery grouping and sorting to Boundary. Remove redundant Block group prefixes and
  label UgCS routes with their source. Show available RGB and multispectral counts out of
  available published raster layers, matching the imagery header total. Prevent stale HTML
  after same-size frontend rebuilds with fixed timestamps.

- Add automatic carry of existing upload baselines after verified sorting moves. Retain copy
  identities, reject changed evidence, and preserve database backups and audit reports. Test
  persisted retries, copy-to-upload behavior, and the isolated image build payload.

- Apply 35 approved M3M assignments across 46,385 files and align Mac Studio folders. Preserve
  coverage estimates, same-day groups, three incomplete tags, and both held upload chunks.
  Publish the merged move history in S3 and WebDAV. Carry 26,339 existing upload baselines to
  verified destination paths and confirm zero repeat selections before resuming the uploader.

- Fix TiTiler masks for float ODM rasters with byte-valued alpha. Deploy the reader through a
  source-hashed ConfigMap and verify live statistics, previews, and map tiles. Preserve source
  COGs and add image-runtime regression tests.

- Finish July 13 source review and recheck same-day boundary groups across 56 reviewed M3M
  captures. Record ten new complementary groups and update eleven approved coverage statuses.
  Keep the 35 approved assignments unchanged, reject cross-date groups, and defer all moves.

- Record seven July 3 approvals and coverage reports for 35 deferred M3M sets. Review ten more
  captures with three pending assignments and seven mixed holds. Keep the F proposal incomplete
  at 89.993% and use unrounded coverage values to decide its planned status tag.

- Record six June 26 approvals and coverage reports for 28 deferred M3M sets. Review ten more
  captures with seven pending assignments, five incomplete proposals, and three mixed holds.
  Include 13 numeric boundary estimates and retain the deferred-move requirement.

## 2026-09-17

- Record the June 8 Big 3 approval and publish coverage reports for 22 deferred M3M sets.
  Review the next ten captures with numeric area estimates, six pending assignments, and four
  mixed holds. Mark four proposals incomplete and record three extra upload chunks.

- Record four route approvals and add GPS-footprint area coverage metadata and planned copy
  tags to all 21 deferred M3M sets. Tag five sets incomplete and retain seven partial sets in
  three groups whose footprint unions exceed 90%. Include individual and combined numeric
  coverage in HTML, CSV, and JSON review reports. Preserve separate captures and defer moves.

- Record four more approved M3M assignments with verified cloud reports. Keep the mixed July 24
  set on hold and continue the Big 3 and Big 4 route review.

- Record six approved M3M assignments for the deferred move queue. Prepare the next five
  smaller-flight reviews and confirm H5 photo positions in the mixed July 24 set.

- Recheck 19,793 M3M source files against the saved sorting review and confirm empty proposed
  destinations. Preserve deferred approvals and the source-review hold on media moves.

- Add Apogee UV-A and 15 PurpleAir environmental fields to the anonymous sensor API. Preserve
  separate PM channels and estimates, use private provider identities for stable public
  aliases, and exclude source IDs, location, firmware, and radio metadata.

- Extend anonymous sensor queries with 16 ATMOS weather fields and matric potential and
  temperature from all four matric sensors. Decode private packets, omit sensor error values,
  and preserve pagination through omitted packets. Record remaining public API coverage gaps.

- Add anonymous sensor queries against the InfluxDB standby with a dedicated bucket-read
  credential. Exclude device identifiers and raw metadata through fixed queries and an explicit
  response schema. Add public access instructions and sustained throttling, query failure, and
  metrics availability alerts through the existing IHV monitoring path.

- Reject South East CephFS and relocation of the RBD client after isolated bootstrap and replay
  failures. Verify crash recovery on the East CephFS control. Preserve production storage and
  keep South East expiration drills paused.

- Reject sparse WAL initialization as a sufficient South East mitigation after an isolated
  replica still waited in `WALSync` after 123 seconds elapsed. Preserve production settings and
  keep recovery drills paused for that copy.

- Reproduce South East RBD synchronization stalls on both Gatech nodes and fresh volumes.
  Restore the maintained regional selector. Keep storage repair and expiration drills open.

- Recheck tenant regional S3 access. Record unavailable East and Central portal access and
  West-only credential references. Keep independent artifact-copy deployment open.

- Register both direct-ODM backup jobs for failure, daily freshness, and deadline monitoring.
  Verify failure and recovery with real Prometheus rule replay.

- Add independent S3 and Pacific backups for direct-ODM approval and history files. Verify
  content hashes and isolated restores against the live PostGIS catalog. Bound each destination
  to 30 archive versions and verify tenant-owned S3 pruning.

## 2026-09-16

- Verify InfluxDB standby reconciliation recovery and zero current metadata drift. Retain the
  unproved timeout cause as a watch-only incident with endpoint capture steps.

- Record the September 17 archive backlog threshold failure, verified delivery completion, and
  recurrence evidence needed to identify the transport cause.

- Keep at least two ThingsBoard JavaScript executors and spread them across hosts. Record the
  West interruption evidence without attributing an unproved node cause.

- Add tenant-controlled TimescaleDB SQL readiness through a native sidecar and a ready-writer
  Service. Route the bridge and watchdog through ready endpoints. Preserve Patroni and
  replication endpoints. Verify denied-login removal and recovery in an isolated cluster.
  Declare both external physical slots in Patroni after the rollout exposed unmanaged-slot
  deletion. Restore streaming and verify the unchanged PVC and authenticated SQL routing.

- Review and deploy six retained-node evidence and review-date updates. Verify exact ConfigMap
  readback while preserving exclusion memberships. Keep separate-day qualification open.

- Audit 92 live workload templates across both namespaces, including init-container requests
  and admission defaults. Record 51 floor gaps, configuration owners, missing source contracts,
  and rollout requirements. Preserve larger allocations and track repairs separately.

- Extend retained-node qualification with Haosu Redis and read-only API checks, Map PVC write
  and reopen checks, and bounded registry layer reads. Explain the PostGIS locale warning and
  document its narrow qualification exemption. Retain exclusions pending separate-day checks
  and unresolved runtime-pull evidence. Record the four early retention reviews with September
  24 rechecks. Verify Nysernet's bounded recovery and isolate Hartford's image-startup stall
  from PVC and ConfigMap mounts.

- Recheck the enabled node-review schedule and successful manual Job. Keep scheduled-path
  verification open until September 21 at 16:00 UTC. The historical failure cause remains
  unknown. Readback at 05:34 UTC on September 17 confirmed the same schedule and manual result.

- Review 40 due node exclusions using incident history, node metrics, and bounded tenant Jobs.
  Retain each exclusion with its evidence, qualification requirement, and next review date.
  Record 21 startup/DNS passes, 19 unavailable placements, and 19 workload-specific passes.
  Retain two bounded image-pull results without claiming their cause. Preserve memberships.
  Synchronize all 44 registry records to the deployed ConfigMap and verify a manual review with
  zero due records.

- Audit node-review evidence and record deployed registry drift. Confirm 40 due reviews at
  September 17 UTC, missing historical execution records, and the pending September 21 run.
  Preserve exclusion policy and review dates while the investigation remains open.

- Remove measured CPU throttling from archive heartbeat checks. Raise the CronJob to the
  default 1 CPU and 2 GiB RAM allocation. A paired probe reduced import time from 170.27
  seconds to 1.56 seconds. The first normal checks completed in three seconds and one second.
  Preserve freshness thresholds and alert behavior.

- Verify reference-ingestion recovery and fresh-state PDF indexing with the deployed GPU image.
  Read back 20 parent/child vectors, verify the second-run skip, and remove the isolated test
  collection. Retain the unknown original cause as watch-only work. Document the ONNX warning
  disposition and the retained failed Job alert.

- Reorganize TODO by urgency and remove 36 completed tasks and subtasks after checking their
  changelog coverage. Retain all 54 open items, shorten completed rollout history, and separate
  core recovery, maintenance, conditional cleanup, watch-only incidents, and deferred CVAT
  work.

- Complete the Dagster West recovery checks recorded during the September 15 recovery. The
  normal direct-ODM run `abd62b39-31be-4485-ac53-5e0a8899d93e` passed with candidate records
  unchanged, and its original schedule resumed. The archive job verified 73,357 files and
  50,836,637,922 bytes. A second West node passed inventory and size checks and rehashed 35
  files totaling 819,603,213 bytes. Completeness against unavailable Central storage remains
  unproven.

- Export long sensor selections in daily batches with bounded memory and progress updates.
  Split timed-out batches and publish files only after the full selection succeeds. Use direct
  device filters and keep measurement discovery to a separate short interval. Request 20 GiB
  for new Sensor Data homes to hold large exports.

- Restore native ThingsBoard readiness to three of three on West. Retire only the stranded
  replica's ownership while preserving its Pod and claims. Verify the fresh replacement's
  quorum, TLS, replay, device parity, and read-only state with current sensor ingestion. Keep
  the retired-instance fence in the maintained manifest until physical cleanup is verified.

- Add and verify an independent West ThingsBoard database copy with separate claims and native
  cluster host separation. Confirm TLS streaming, replay, device parity, and rejected writes.
  Keep native-cluster recovery open because its third member remains stranded.
- Set default workload requests to at least 1 CPU and 2 GiB RAM unless a documented workload
  reason justifies less. Raise both Influx CPU requests and limits to 1 CPU while retaining
  existing memory budgets. Track the remaining workload audit.

- Release the reviewed Sensor Data notebook with one current copy refreshed on each launch.
  Repair unwritable checkpoint folders at startup and retain their backups. Clarify Hub
  sign-in, format selection, and the separate daily EM500 battery schedule.

- Review current service health and 12 hours of alerts. Sensors, Influx, Dagster, and
  monitoring pass live checks. Identify reduced ThingsBoard West database redundancy after a
  node became unreachable. Prioritize its recovery over handoff testing. Track
  reference-ingestion failure and distinguish recovered jobs, retained test records, and
  resource-sizing alerts.

- Add slope, label, coordinate, and altitude filters to sensor exports. Let notebook users
  choose output formats, defaulting to CSV. Split oversized Excel exports into numbered
  workbooks with repeated headers and preserved observation order. Discover measurements across
  a selected sensor type, with inferred dtypes and reporting device counts.

- Include slope, coordinates, label, and altitude in sensor exports. Add a notebook cell that
  lists a selected device's observed measurements and inferred dtypes for a date range.

- Verify isolated Timescale recovery after required WAL history expires. A fresh East copy
  recovered all six canary rows and received a seventh write. Verified TLS, rejected writes,
  replay, and complete canary parity passed. Production state and retention remained unchanged.
  All recorded fixture resources were removed. Production failover remains pending.

- Expand the sensor export notebook's filter guidance with date ranges, tuple syntax, exact
  matching, combined selections, and measurement discovery examples. Track the shared
  JupyterHub checkpoint permission repair separately from the completed single-user repair.

- Verify the independent Pacific TimescaleDB copy on Hawaii compute and a separate regional
  claim. SQL recovery, verified TLS, rejected writes, replay, and nonempty samples from both
  bridge streams passed. West remains healthy. Record another unchanged StatefulSet recreation
  with the original Pod and volume retained. Coordinated failover remains pending.

- Verify short TimescaleDB replica-link outage recovery. West committed writes and received
  newer sensor data while East replay stopped. Verified TLS streaming and canary parity
  returned after isolation was removed. Both database Pods and PVCs were retained, and test
  artifacts were removed. Extended-outage recovery and coordinated failover remain open.

- Deploy TimescaleDB metric discovery without database restarts. Both targets, required
  metrics, and volume statistics passed live checks. Keep the tested alert candidate disabled
  while core regional recovery takes priority. Full validation passed 3,977 main tests and 145
  Dagster tests.

- Deploy the East TimescaleDB startup correction. Spilo now preserves replication peer
  verification and stops startup if environment filtering fails. Live verified TLS, write
  rejection, WAL replay, and nonempty samples from both sensor streams passed. The independent
  volume and database identity were retained. West remained healthy. Track an unchanged
  StatefulSet recreation separately. Full validation passed 3,957 main and 145 Dagster tests.

- Start the East TimescaleDB standby with independent storage, verified TLS settings, and a
  distinct replication slot. Credentials and certificate were provisioned before the cluster.
  Full validation and both reviews passed. Bootstrap and parity verification remain pending.

- Activate TimescaleDB service TLS and the 4,096 MB replication-slot WAL limit. Authentication,
  rejected hostname and CA checks, committed writes, and retained identity and claims passed.
  Record the missing readiness probe for tenant-controlled repair before further hardening.

- Complete West placement for Kafka, ZooKeeper, Valkey, and TimescaleDB. All eight Pods passed
  region, readiness, zero-restart, and retained-storage checks. TimescaleDB preserved its
  database identity and passed transactional writes. Independent regional replicas remain
  pending.

- Require a successful Valkey PONG for startup and readiness. The prior TCP probe reported
  Ready while AOF data was still loading. The replacement became Ready after loading, retained
  the persistence canary, and preserved its claims with zero restarts.

- Guard each scheduled Dagster restart against concurrent deployment changes. Preserve
  annotations and desired counts, and reject changed identity, strategy, version, or replicas.
  The verification Job completed on West with preserved counts, fresh heartbeats, and report
  access.

- Derive regional PostgreSQL source hostnames from the primary namespace. Preserve existing
  generated manifests and cover all three regions with a different-namespace regression.

- Prepare the TimescaleDB source certificate mount and bounded replication-slot history.
  Preserve database identity and capacity. Production deployment and verification are pending.

- Issue namespace-owned TimescaleDB TLS certificates for verified regional replication. Verify
  isolated authenticated access, hostname and CA rejection, and automatic certificate reload
  with uninterrupted sampled writes. Production mounting remains pending.

## 2026-09-15

- Prepare West preference for ThingsBoard Kafka, ZooKeeper, Valkey, and TimescaleDB. Preserve
  quorum policy, host separation, database settings, and existing West data claims. Deployment
  and stateful recovery verification remain in progress. ZooKeeper passed West placement and
  quorum checks. Kafka member 0 is recovering on West before further member replacements.

- Prefer West compute for the Influx proxy and bridge, standby reconciliation, sensor feeds,
  node review, and Dagster schedules. Preserve storage, required exclusions, and commands.
  Verify proxy health, bridge progress, and five successful Jobs on West. Node-review execution
  remains pending.

- Limit ThingsBoard gateway Nginx to one worker for its 0.25-CPU container. Add a regression
  against host-sized worker pools after a West node exposed OOM exits. Same-node startup and
  production rollout passed. Both replicas run on West with one worker and zero restarts.

- Prefer Nautilus West for the sensor API and ThingsBoard application services. Preserve live
  replica counts and roll services in sequence while checking readiness and sensor freshness.

- Prefer Nautilus West for archive-deadman, alert-bridge, and ThingsBoard backup jobs. Preserve
  node exclusions and allow scheduling elsewhere when West is unavailable.

- Verify West-primary sensor services, Dagster, monitoring, and completed archive recovery.
  Record current service health, mixed compute placement, remaining alerts, and the ordered
  next steps. Distinguish service recovery from regional failover completion.

- Diagnose the Influx standby compaction warning as a stale gauge after successful compaction.
  Clear it with a graceful standby restart. Verify fresh zero queues, alert recovery, and all
  eight watchdog checks. Track the upstream recurrence fix separately and retain alert
  thresholds.

- Restore Dagster report storage on West and switch workers and WebDAV to the verified copy.
  Preserve old storage and configuration. Verify shared-file access and all daemon heartbeats.
  Cancel the blocked Central run and release its verified idle media lock so Studio uploads can
  resume. Recover the original direct-ODM approval and history from Pacific storage. Verify all
  44 published catalog products and retain the pre-existing H4 failure. Keep its schedule
  paused until a normal West batch run succeeds.

- Suspend Central-only Influx schedules during the storage outage. Preserve active West
  equivalents and prioritize West service recovery before further regional hardening.

- Deploy the independent Pacific ThingsBoard database copy on separate regional volumes. Verify
  TLS streaming, data parity, write rejection, unchanged existing clusters, and fresh metrics.
  All five regional alert rules are healthy and inactive. Keep failover rehearsals open. Record
  the remaining Influx compaction warning and the unavailable East S3 portal endpoint.

- Deploy guarded sensor migrations and read-only API startup checks. Retain Job identities
  across retries, verify committed API writes, and restrict bootstrap to installations without
  an API. Verify cluster cancellation and timeout/resume, then complete production migration
  and rollout. Both API replicas are ready and the verification event reached both regional
  database copies. Both reviews and all 4,078 tests passed.

- Add an external-user access guide for imagery, sensor data, storage, map, dashboard, PostGIS,
  JupyterHub, STAC, and MCP access paths.

- Replace the Dagster scale-down restart sequence with ordered deployment restarts. Preserve
  desired replica counts after timeouts and skip stopped services. Require the Recreate
  strategy and remove the restart account's scale permission. Verify a live restart, unchanged
  desired counts, no daemon overlap, application access, and fresh daemon heartbeats.

- Restore the Dagster webserver and daemon after the scheduled restart left both scaled to
  zero. Verify application access and all seven required daemon heartbeats. Storage-dependent
  schedule errors remain. Prioritize sensor and Dagster stabilization and pause CVAT work.

- Prepare the restricted CVAT metrics role and regional monitoring. Test role privileges and
  alert behavior before enabling the new replica alerts.

- Verify CVAT application-password access over trusted TLS and write rejection on both regional
  replicas. Remove the client test Pod. Identify the missing metrics role before alert rollout.

- Add maintained CVAT East and Pacific replica manifests with independent regional storage,
  verified TLS routes, source-compatible recovery settings, and managed node exclusions. Deploy
  both copies and verify protected-table parity, secure asynchronous streaming, distinct
  volumes, bounded source retention, and unchanged West writer routing.

- Build the CVAT replica image from the exact source digest with a permanent PostgreSQL
  account. Verify isolated operator startup, locale compatibility, and a write/read round trip.
  Remove the test resources. Physical replication remains unverified.

- Configure global OpenCode access to IHV through the existing proxy and Keychain credential.
  Verify the MCP connection and tool list. Preserve the other OpenCode settings. Record a
  follow-up for the live search that did not finish within 130 seconds.

- Prepare CVAT PostgreSQL source TLS and bounded WAL retention without changing application
  authentication. Add a TLS-only mode to the existing certificate reloader. Source rollout and
  independent replica verification remain pending. Issue and verify the namespace certificates.
  Diagnose the fresh-initialization password failure. Verify candidate TLS activation on an
  initialized disposable database, including password access and replication rejection cases.
  Verify isolated certificate rotation with 41 successful sampled writes and no database
  restart. Prepare a suspended source TLS monitor with public CA access and scheduled-failure
  coverage.
- Deploy CVAT source TLS and bounded WAL retention with the original database identity and core
  table hashes preserved. Verify live certificate replication and rejection without its
  certificate. Keep West placement and independent regional copies open.
- Verify the first scheduled CVAT TLS monitor run. Move the source to Nautilus West with
  retained data, application access, TLS, and replication authentication verified. Add upgrade
  checks that preserve TLS and refuse retired or redirected writers.
- Verify the CVAT server API and a read-only task query during the ClickHouse outage. Confirm
  analytics is disabled. Preserve the old analytics claim and record the active PostgreSQL
  replication gaps: no replicas, TLS off, and unlimited slot retention.
- Respect suspended schedules in generic CronJob freshness alerts. Keep overdue active
  schedules visible when suspension metrics are absent. Verify live recovery of the retired
  native check while Central and node-review alerts remain visible. Record the service
  assessment and Prometheus regressions. Reject a missing WAL row in the retired native metrics
  reader to fix the full type check.
- Separate sensor schema migration from API and backfill startup. Add a bounded migration Job
  that holds an advisory lock and commits DDL before statistics refresh. Gate deployment on
  that Job. The full gate and isolated cluster concurrency checks passed. Production migration
  and deployment remain pending.

- Add and rehearse writable sensor readiness and one reconnect after a read-only transaction.
  The cluster build, both reviews, 34 focused tests, and full gate passed: 3,851 main tests and
  144 Dagster tests. Both recovery paths passed through an isolated East-to-West Service
  change. Production rollout exposed migration locks that blocked writes during `ANALYZE`.
  Restore the prior deployment and verify fresh sensor writes. Fix migration startup before
  redeployment. Remove the owned rehearsal row, Pods, and Service.

- Complete the controlled Map database handoff through East and back to CNPG West. Verify
  identity, parity, replicated writes, TLS, and monitoring. Retain the retired native PVC and
  fence. Deploy the sensor rollout and PDB fixes; both replacement Pods connect to West. The
  full gate passed 3,846 main tests and 144 Dagster tests. Both reviews, live checks, scheduled
  health, and verifier cleanup passed. Automatic writable-readiness and reconnection remain
  open.

- Add and verify inactive self references for all three Map regional databases. CNPG requires
  these references to admit self-promotion. Roles and routing remain unchanged. Both reviews,
  three focused checks, and the full gate passed: 3,857 main tests and 144 Dagster tests.
  Prepared final West manifests pass server-side validation; 21 cutover tests pass.

- Verify canonical Map SQL/TLS, STAC, and sensor readiness from an independent East Pod. Add
  interrupted routing/cleanup recovery and post-retirement Pod/PVC checks. Twenty offline tests
  pass. Final manifest reconciliation and review remain before production cutover.

- Draft Map routing, write-probe, monitoring, and native-retirement commands. Add shared
  command locking, fixed replay targets, and promotion recovery from lost API responses after
  review. Fourteen offline tests pass. Final recovery and retirement checks remain open; no
  production roles changed.

- Add draft guarded Map promotion and return commands with durable request journals. Six
  offline guard tests passed. Production execution awaits the complete routing, application
  verification, recovery, and review procedure.

- Capture the controlled Map cutover procedure and recovery boundaries. Read-only preflight
  passed three-replica parity, STAC collections/search, and sensor readiness. Native West
  remains the writer. Both 14:00 UTC scheduled health Jobs passed with the three-minute limit.

- Verify four replication-path pairs through the new West Map copy. All eight source changes
  passed replay, catalog/sample parity, Pod/PVC identity, and routing checks. All replicas
  returned to the native writer, and final source/regional monitoring passed. Production
  promotion and failback remain separate requirements.

- Increase the total Map health Job deadline to three minutes. Image pull queueing exceeded the
  previous one-minute deadline. Connection timeouts remain unchanged. Both new Jobs passed with
  the deployed limit. Twenty-seven focused checks, both reviews, and the full gate passed:
  3,857 main tests and 144 Dagster tests.

- Deploy separate canonical Map certificate and native reload checks. Both verification Jobs
  passed, and live rules cover failures and stale successes. Database roles and routing stayed
  unchanged. Forty-six focused checks, both reviews, and the full gate passed: 3,857 main tests
  and 144 Dagster tests. Both first scheduled executions after the split passed at 13:45 UTC.

- Deploy and verify expected-role monitoring for regional Map promotion. Detect missing or
  invalid role labels, a read-only expected writer, and multiple writable databases, including
  the native writer. Fresh metrics and all ten loaded rules passed. Database roles and routing
  stayed unchanged. Sixty-five focused checks, both reviews, and the full gate passed: 3,856
  main tests and 144 Dagster tests.

- Deploy direct West return-source references for the East and Pacific Map replicas. TLS
  hostname verification stays enabled, and the native writer remains the active source. Live
  checks confirm both replicas remain read-only and stream from the native writer. Reparenting
  to the new West copy remains pending.

- Verify the separate West Map recovery replica. Bootstrap, database identity, catalog and
  sampled-data parity, replay, and TLS checks passed. Deploy its metrics Service and
  three-region alerts. Fresh metrics for all three regions and all seven loaded rules passed
  verification. Preserve the first sample-query timeout as watch-only evidence. The unchanged
  full verifier passed afterward. The original writer and claim remain unchanged. Fifty-six
  focused checks, both reviews, and the full gate passed: 3,835 main tests and 144 Dagster
  tests.

- Verify controlled production Map writer fencing and release. Both replicas replayed beyond
  the clean shutdown checkpoint while West stayed held. Explicit release preserved database
  identity, timeline, Pod, PVC, and routing. Before/after parity, source TLS health, and
  refreshed monitoring passed. Both reviews passed. Unreachable-writer fencing, promotion, and
  failback remain unproven.

- Verify the reverse Map replication path. East followed Pacific in 11.97 seconds and returned
  to West in 11.68 seconds. Receiver, sender, replay, read-only state, and unchanged East
  Pod/PVC identities passed. Parity passed in both phases, and final monitoring passed. Both
  script reviews passed. Production promotion and failback remain pending.

- Deploy alternate Map regional replication sources. Pacific followed East in 12.31 seconds and
  returned to West in 10.97 seconds. Receiver, sender, replay, and read-only checks passed with
  unchanged Pacific Pod/PVC identities. Parity passed in both phases. The full gate passed
  3,806 main tests and 144 Dagster tests. Both reviews passed. Production promotion and
  failback remain pending.

- Verify the persistent Map PostGIS startup guard on disposable West storage. The fence
  survived container and Pod restarts without a restart loop. Marker removal alone did not
  release the database. An explicit restart preserved three records and accepted a fourth.
  Twelve focused checks and the full gate passed: 3,805 main tests and 144 Dagster tests. The
  production rollout passed with unchanged database identity, PVC, and Service routing. Both
  replicas passed parity, TLS, and catch-up checks. Regional monitoring passed after
  reconnection. Production fencing, promotion, and failback remain pending.

- Deploy Map regional certificates for the existing writer hostname and shared replication
  trust. Both targets passed TLS identity, rejected credentials, read-only replication,
  retained-data parity, and monitoring checks with unchanged Pod UIDs. The full gate passed
  3,795 main tests and 144 Dagster tests. Both reviews passed. Production failover remains
  open.

- Verify the disposable Map pair during an actual replication-link partition. West committed
  three writes during 19.40 seconds of stalled East replay. Promotion refusal, catch-up, and
  test-data cleanup passed. All 143 retained records still matched. Control-plane access
  remained available, so unreachable-writer fencing remains unproven. Cleanup removed all 21
  owned resources and generated certificate requests. The borrowed CA and Issuer were
  preserved. Temporary relays stopped, and the private task kubeconfig was removed.

- Verify controlled return to West on the disposable Map pair in 27.40 seconds. East stopped
  cleanly before West promotion. All 143 records and canonical TLS writes passed. A temporary
  local relay restored API access after the default network route timed out. A fresh East
  standby matched all 143 records and restored read-only streaming from West.

- Verify controlled promotion on the disposable Map pair. West stopped cleanly before East
  promotion. Canonical TLS writes and all 141 records passed in a 30.43-second switch. Return
  to West and actual partition checks remain pending. A fresh West replica then matched all 141
  records and resumed read-only streaming from East.

- Verify expired-WAL recovery on the disposable Map pair. After 136 writes, the stale East copy
  reported missing history. A new East copy matched all 139 records and resumed streaming. The
  stale claim remains preserved. The writer Service selected West at this recovery checkpoint.

- Prepare and begin an isolated Map recovery rehearsal on dedicated West/East storage. Setup
  admission and both reviews passed. Recovery tests remain pending.

- Deploy native Map source WAL and sender metrics with six source alert rules. Validate source
  identity, storage, writes, TLS health, replica catch-up, and fresh metrics after the
  controlled rollout. The full gate and both reviews passed.

- Verify Map West writes during a 21.85-second disconnection of both regional replicas. Both
  replicas caught up after reconnection. Temporary policy and test-data cleanup passed.
  Extended outages and failover remain pending.

- Verify both Map physical replicas, including replay, catalogs, boundaries, sensor samples,
  credentials, and rejected writes. Deploy the missing CNPG metrics role and verify both
  replicas expose database metrics. Failover remains pending.

- Prepare Map replica monitoring for lag, receivers, disk pressure, missing metrics, and
  unexpected writers. Deploy the seven alert rules after live metrics and expression checks
  passed. Prometheus loaded all seven rules with healthy, inactive evaluations.

- Deploy source TLS, certificate reload, guarded roles, WAL limits, and the Map certificate
  monitor. Verify encrypted application access, writes, PostGIS, and a successful manual
  monitor job. The first scheduled check also passed. East and Pacific replica definitions
  preserve the source database and owner. Both Clusters now have bound regional claims and are
  bootstrapping. Remove a forbidden East toleration after Pod admission rejected it. Parity and
  failover remain pending.

- Build and verify the Map TLS reload image in an isolated cluster rehearsal. Verify
  application passwords, client-certificate replication, rejected access, and certificate
  rotation without a server restart. Both reviews and the full gate passed. Regional replicas
  and failover remain pending.

- Deploy namespace-owned Map PostGIS TLS Issuers and Certificates after the full gate passed.
  Verify the CA chain, server DNS names, client identity, validity, and key usages. Source TLS
  activation, monitoring, replication, and routing changes remain pending.

## 2026-09-14

- Verify a certificate-health prototype with local TLS tests and an existing cluster database.
  Verify cleanup of its disposable Pod and ConfigMap. Map TLS and monitoring integration remain
  pending.

- Verify isolated PostGIS writes, checkpoints, and readback on independent East and Pacific
  storage. Verify removal of both temporary Clusters and their four owned claims. Production
  replication and failover remain pending.

- Verify the current Map PostGIS image under CNPG with isolated storage and spatial SQL.
  Prepare namespace-owned TLS identities for regional replication. Track source extension
  definition drift separately; production database and routing changes remain pending.

- Test South East PostgreSQL on the alternate Gatech node with its existing volumes. Verify
  unchanged volume identities and observe the same WAL initialization wait after startup. The
  same guarded drill also stopped after four switches. Verify cleanup and subsequent data
  parity. Expiration and reseeding remain unproven.

- Deploy a longer sender timeout on regional PostgreSQL connections after observed South East
  replication disconnects. Verify new streaming sessions, connection settings, and data parity.
  Preserve the local timeout and quorum. A guarded drill still reproduced a South East timeout
  with WAL storage waits, then stopped and verified isolation cleanup. The underlying delay
  remains unresolved.

- Deploy independent ThingsBoard PostgreSQL replicas on Nautilus East and South East storage.
  Prefer local synchronous replication without requiring unavailable replicas, bound slot WAL
  retention, and deploy metrics and alerts. Verify West placement, remote read-only streaming,
  and shared-position data checks. A short outage of both remote links preserved West sensor
  writes and both replicas caught up after reconnection. Extended outage, reseed, and failover
  tests remain pending.

- Deploy and verify West placement and local scratch storage for Dagster services, with S3
  compute logs and a separate instance configuration. Preserve the existing pending run and
  worker PVCs. Verify S3 log readback from separate Pods without shared storage.

- Deploy a bounded worker approval-file probe so scheduled ODM does not mistake empty service
  scratch for missing approval. The live probe reports unavailable storage after 5.1 seconds.
  Worker regional migration remains pending.

- Deploy a service watchdog without backup mounts and separate regional snapshot checks and
  metadata restore drills. Verify all three West checks during Central maintenance. Keep backup
  mounts read-only and clean local restore files after failures.

- Record asynchronous regional replication as the accepted write policy. Keep primary writes
  available during mirror outages and require verified catch-up or full resync. Track
  retention, capacity limits, and recovery tests before implementation.

- Separate daily Influx full backups into West and Central jobs with independent mounts and
  alerts. Publish backups only after file checks. Verify West operation during Central
  maintenance and track pre-existing shard warnings separately.

- Split Influx metadata snapshots into independent West and Central jobs with separate alerts.
  Verify a fresh West snapshot while Central storage is unavailable.

- Document West as the preferred primary region, with independent regional copies and tested
  failover using existing tenant privileges, without required administrator intervention. Track
  migration, replica support, and recovery work as pending.

- Remove the default 5 GB GPS extraction exclusion. Use verified S3 trailer ranges for INSV
  videos in routine single and batch extraction, with full-file fallback for unsupported
  layouts.

## 2026-09-13

- Reuse valid embedded GPS caches before applying the media-size extraction limit. Keep the
  limit for uncached files. Recover GPS from 94 i360 videos in Kubernetes, rebuild affected
  sorted reports, and replace all 86 report-metadata gap cards with GPS maps.

- Generate a per-capture GPS image gallery for 434 M3M, Mini, and i360 sets. Show sampled
  tracks against current boundaries and label missing metadata without inferring locations.

- Record four approved M3M Big 2 assignments and three confirmed H2 assignments. Defer all
  further media moves until the source-by-source review is complete, as requested.

- Consolidate OFFICE captures into `IHV/SORTED/OFFICE/` in cloud storage and on Mac Studio.
  Shared destination builders and nightly reconciliation now use the top-level collection.
  Verify all 38 retained files and remove the old `BLOCKS/OFFICE` tree.

- Complete the local boundary folder migration through UniFi Teleport. Preserve file
  identities, delete 23 Finder metadata files, and restore two missing i360 files from verified
  cloud copies.

- Separate readable boundary labels from hyphenated folder names. Use `Big 1` and `B North` in
  displays, `Big-1` and `B-North` in paths, and `Ca-Cc` in both. Preserve canonical IDs and
  accept legacy folder spellings during scans and review. Deploy both consumers and verify the
  cloud migration of 57 capture sets and their folder markers.
- Verify explicit object tags after each copy, including retries, before deleting the source.
  The storage endpoint ignored replacement tags sent with copy requests.
- Delete Finder metadata during approved folder cleanup instead of archiving it. Remove and
  verify the 22 metadata files preserved by the boundary migration.

- Sort six reviewed M3M missions into Big 1/Still. Verify all 14,381 cloud files and record
  their moves for nightly local reconciliation. The active M3M backlog is now 153 sets.

## 2026-09-12

- Preserve full UGCS route names that contain a slash through copy planning, archive scans, and
  local reconciliation. Keep Big route identity separate from vineyard blocks.

- Finish the Mini review backlog: five OFFICE captures, one dated NO_GPS clip, and one personal
  photo. Correct the December capture dates, verify 15 retained cloud files, remove 12 verified
  duplicates, and update the cumulative move ledger. Align both local upload drives and the
  sorted archive after full duplicate-content comparisons.

- Sort seven reviewed July 20 Mini clips into H4. Verify all 21 cloud files, preserve each
  video and its sidecars, and update the nightly reconciliation ledger.

- Sort ten June 1 Mini captures into B North and OFFICE. Verify all 30 cloud files and update
  the nightly reconciliation ledger. Retain the GPS-dropout repair as an open task.

- Sort six Mini continuation clips and correct three June 2 folders to C High PG. Verify all 27
  cloud files and move the nine corrected local files under the Mac media lock.

- Sort 16 reviewed Mini captures into B North, F, P, and H4. Verify all 48 files and update the
  cumulative move ledger. Use the SRT date for the July 20 H4 capture.

- Move five approved Mini captures into the C High PG route archive. Verify all 15 files and
  update the cumulative move ledger. Keep each video and its sidecars together.

- Support reviewed M3M and Mini destinations under `SORTED/UGCS`. Preserve route identity
  through copy planning, archive discovery, and local upload reconciliation.

- Assign the two remaining July 23 glasses boundary-row clips to H4 after our review. Verify
  both moves and preserve the videos intact.

- Sort 23 glasses captures into approved H4, H5, and B North locations. Verify all 25 files and
  retain timestamp-match evidence in the approved move manifest.

- Defer two orphan glasses XMP files into the dated NO_GPS backlog in cloud storage and the
  local upload source. Recover sorted I360 telemetry for the remaining glasses review.

- Move Tom's two I360 exports without GPS into the dated NO_GPS backlog in cloud storage and
  the local upload source. Preserve their filenames and record the embedded date basis.

- Exclude the I360 June 9 MISC support tree from capture scans. Sort three reviewed captures
  into OFFICE, Ca, and B North. Consolidate five presentations under `_misc/presentations/` and
  move their local upload sources to prevent repeat uploads to the old paths.

- Sort three July 10 iPhone clips and their sidecars into approved blocks P and F. Verify all
  six destination files and retain the moves in the upload reconciliation ledger.

- Reject delayed archive watchdog observations before reporting recovery, even when their
  server receipt is fresh. Preserve the existing 180-second freshness limit.

- Read DJI GPS sidecars up to 8 MB in media review workflows. The former 4 MB limit skipped
  valid telemetry in 61 unresolved drone sets.

- Avoid two nodes with repeated CVAT autoscaler deadline failures and retain Job evidence
  longer. Size the nightly S3 mirror to one total CPU after reviewing observed demand.

- Approved legacy upload baselines record equal-size files with missing or different S3
  timestamps. Later file changes still trigger uploads, and Sunday audits verify the existing
  contents.

- Nightly uploads select files by size and time before transfer, cache remote timestamps, check
  metadata in parallel, and report transfer progress each minute. Full content checks remain in
  the Sunday audit.

- Retain the saved I360 GPS reference in scheduled intake scans so glasses matches survive
  after their reference media moves into sorted storage.

- Exclude the M3M camera support tree (`M3M/MISC/`) from automatic intake scans.

## 2026-09-11

- Keep the NO_GPS manual backlog out of automatic intake and preserve its paths during backup
  reconciliation. Prefer glasses XMP capture timestamps over conflicting video-container times.

- Compare size and modification time during nightly backups. Run a full read-only content audit
  after the Sunday 02:00 Pacific upload, with mismatch reports and transfer integrity checks.

- Read glasses XMP capture dates and retain timed I360 GPS samples. Match glasses captures
  without GPS to nearby samples within overlapping I360 tracks, with source provenance.

- Share Field Capture domain-error translation across HTTP operations. Preserve guarded scopes,
  original exception causes, stable 404 details, and route-specific upload statuses.

- Share the three containment storage-verification payloads through one standalone source.
  Preserve exact SQL, streamed fields, and failure boundaries. Send the source with each SSH
  request and include its shared owner in review snapshots.

- Share block-polygon fixtures across classifier, metadata-report, and split-candidate tests.
  Preserve exact coordinates, polygon order, and fresh mutable values for each call.

- Repair the containment review snapshot’s eight stale Python source paths. Read maintained
  sibling scripts and retain historical evidence, snapshot formatting, and digest output.

- Share transport-hardening origin inventory across both namespaces. Preserve resource queries,
  JSON traversal order, matching field paths, and exact output.

- Share synthetic delivery-validation payloads for the external monitor and archive watchdog.
  Preserve monitor identities, reason text, diagnostic details, and isolated delivery.

- Share packet-progress telemetry readback, profile verification, and report output. Preserve
  each start-time source, device order, query window, and report destination.

- Share private stderr persistence for containment storage and rotation failures. Preserve
  exact text, file truncation, mode-0600 tightening, and each caller’s failure sequence. Close
  the descriptor if permission tightening fails.

- Share fixed containment SSH arguments across seven callers. Preserve ordered connection
  options, caller-owned commands and timeouts, and isolated filename imports.

- Repair containment rotation, preflight, inventory, and ledger source paths after file moves.
  Keep operational bodies and remote payloads intact, with isolated source-loading checks.

- Share containment storage-verification launchers and read maintained diagnostic sources.
  Preserve report streaming, exit status, timeout, and private stderr file permissions.

- Share containment health assurance across both diagnostic entrypoints. Preserve service
  checks, report destinations, and credential checks, with synthetic trace comparisons.

- Share PurpleAir API fields and base URL across live requests, history, and cache validation.
  Preserve ordered URLs and let history planning import without live transport.

- Share read-only media content settings across cache and record option contracts. Preserve
  each view’s fields and verify assignment rejection plus minimal-object acceptance.

- Share validated source-edit preview and apply output across Python editing tools. Preserve
  diffs and write order, and support filename entrypoints without `PYTHONPATH`.

- Share repair-value queries and reports across collision and restoration diagnostics. Keep
  conflict detection and the restoration script’s additional completeness assertion.

- Share latest payload readback across fleet and rollout diagnostics. Preserve query windows,
  value comparisons, fleet assertions, and each script’s report order.

- Share Direct ODM read-only context fields across state owners. Keep narrow retry and
  registration views, with assignment rejection and minimal-context type checks.

- Share sensor payload canonicalization and multiset SQL across digest and detailed reads. Keep
  query filters and parameters, with real PostgreSQL checks using the shared test server.

- Share GDD fixed-history timewindow construction across dashboards and comparison widgets.
  Keep season bounds, aggregation, control visibility, and generated payloads unchanged.

- Repair reconciliation image packaging after package moves. Stage `ingestion` and copy current
  source roots, preserving report permissions and the non-root entrypoint.

- Use shared streaming SHA-256 file hashes for sensor recovery artifacts and reviewed reports.
  Preserve exact digests and approval guards without whole-file memory use.

- Share AWS CLI JSON retries between S3 audit and restoration verification. Keep five attempts,
  wait intervals, immediate parse failures, and each command’s error text.

- Share the durable-lock test fixtures and verification scenario with the installed-lock
  diagnostic. Preserve the three-day claim check and selected module imports.

- Share profile-sync argument validation across Dragino and Milesight commands. Preserve help
  text, dry-run defaults, and required snapshot/report paths before apply.

- Use the shared SSH report transfer for candidate-content verification. Keep its prepared
  input path, remote report path, inherited stderr, and nonzero-exit exception.

- Share byte-range sampling across S3 copy and content checks. Embed the same pure helper in
  the standalone remote verifier, preserving sample windows and zero-size behavior.

- Share candidate-scan command inputs and SSH report transfer. Keep each remote program, stderr
  policy, output-directory rule, and summary format.

- Repair the optional coverage instructions. Document the plugin setup, use the current S3
  metadata owner, and retain the separate Dagster test environment.

- Share the namespace cleanup resource-selection sequence. Preserve the resumed viewer reread,
  ownership and activity guards, service patch, and request order.

- Share namespace cleanup snapshots and deletion journals. Keep the resource selection guards,
  private snapshot mode, exact deletion preconditions, and action order.

- Share Atmos recovery telemetry comparison between replay and verification. Preserve numeric
  tolerances, exact timestamp matching, and report key order.

- Use the shared S3 ETag helper in four more recovery commands. Keep exact S3 fingerprint
  comparisons and the local-recovery MD5 case rule.

- Stop recurring archive schema changes from deadlocking replay with live inserts. Initialize
  once at startup, retry aborted schema transactions, and keep health probes read-only.

- Share recovery report reads and writes while keeping their diagnostics and temporary paths.
  Move S3 copy and verification mechanics out of the version-restoration command. Refresh the
  development failure-logging ConfigMap with the shared JSON helper.

- Enable bounded Dagster event rereads after reproducing lost terminal events from late
  PostgreSQL commits. Exclude a node that returned runtime EOF during service rollout.

- Share Python source paths with private-function, complexity, and forwarder-reference scans.
  Keep their test scopes, source decoding, and invalid-file rules.

- Confirm Prometheus recoveries against active rules after three missing-series polls. Defer
  recovery when rule reads fail. Deploy the bridge correction with its current runtime layout.

- Share tracked Python discovery across the audit, three analysis commands, and Mypy. Preserve
  their source filters and missing-file policies.

## 2026-09-10

- Reorganize retained code by subsystem and retire the root `scripts/` directory. Remove
  superseded edit scripts and source copies; keep logs and historical data in `tmp/`.
  Parameterize Prometheus, BM25, gateway terrain analysis, documentation edits, and Dagster
  admission diagnostics. Promote retained numeric, type-contract, and notebook checks to tests.
  Add preview commands for cron probes and retries, with exact recovery identities. Move unique
  SQL and Java diagnostics to sensor owners and remove duplicate query and source snapshots.
  Check diagnostics in their required Python environments. Build and publish seven images for
  the new layout and update manifest pins. Production workloads are not rolled out.

- Reproduce node-specific image pull and DNS failures with bounded probes. Record Ceph
  slow-operation and runtime evidence. Extend scoped placement exclusions for affected monitors
  and workers, and retain the unresolved platform repairs.

- Remove 29 obsolete objects from the IHV namespaces and preserve all persistent volumes.
  Repair the NodeODM Service selector. Give viewer Services Job ownership and reject empty Pod
  lists so stale viewer Services do not accumulate. Record the remaining gateway cleanup.

- Recover the PostgreSQL backup and exclude observed startup-failure nodes from four CronJobs.
  Suspend the empty legacy NodeODM Job and reduce PostgreSQL CPU to one core per instance.
  Preserve database memory and record unresolved platform evidence. Detect successful Dagster
  replacement Jobs whose original step never finished, so idle runs can fail promptly.

- Add Prometheus to the macOS validation dependencies so `promtool` can run the resource and
  database alert checks.

- Replace the archive verifier key and disable the exposed key after live storage checks.
  Change the exposed administrator password and verify access/refresh rejection. Record key
  expiration. Rotate 28 mapped device tokens and update their producers. Mark the undeployed
  RAK prototype inactive, replace its unused token and remove it as a task blocker.

## 2026-09-09

- Remove request URLs and headers from ThingsBoard gateway access logs and suppress
  credential-bearing device-route error logs. Deploy and verify the logging change. Move the
  local administrative client, archive destinations, Weather.gov and PurpleAir to the accepted
  shared HTTPS endpoint. Verify fresh archive storage after cutover; retain credential
  replacement work.

- Deploy the quad signed-margin parser repair and restore daily status polling. Require
  ThingsBoard source-storage verification before archive delivery succeeds; retry each missing
  write independently. Refresh device variables after integration cutover and preserve renamed
  device identity. Audit retained rejection and timeout logs against stored counters.

- Serve MapLibre module workers as JavaScript and return 404 for missing worker files. Restore
  the QGIS PostGIS LaunchAgent and document its loopback connection and restart policy.

- Diagnose two packet processing losses. Disable quad status requests as a mitigation and
  restore ATMOS frame 133150 with 28 stored values verified. Record permanent retry, parser,
  and timestamp-boundary fixes in the packet incident.

- Match sensor counter gaps against raw gateway receipts, native ChirpStack records, and both
  destination stores. Separate a quad processing rejection and an ATMOS delivery gap from RF
  candidates. Keep gateway-to-broker attribution open.

- Report fresh sensor counter gaps with inventory labels, blocks, and slopes. Identify 12
  likely RF-loss candidates and document measured ADR trial results and options without new
  hardware.

- Monitor sustained resource use for all running IHV pods. Add CPU, RAM, and GPU underuse
  alerts, CPU and GPU capacity alerts, and missing-metric alerts. Extend memory pressure alerts
  across both namespaces. Apply per-resource allocation exemptions and preserve cache.

- Size workloads from 72-hour usage. Increase Influx standby and S3 sync memory to 3 GiB. Give
  S3 sync 1 CPU. Reduce excess CPU for JupyterHub, Qdrant, PostGIS, and TimescaleDB. Reduce
  proxy and Qdrant memory while preserving measured database cache capacity.

- Increase the TimescaleDB memory limit from 8 GiB to 16 GiB and its request from 4 GiB to 16
  GiB. Preserve explicit database settings. Keep the resource patch in the repository and
  reassess idle capacity after historical replay finishes.

- Run the archive dead-man directly from the shared runtime image. Remove the second image pull
  and script-copy container after live startup delays. Retain the separate follow-up for the
  earlier CronJob scheduling gap.

- Account for active file cache in the TimescaleDB memory warning. Retain PostgreSQL shared
  memory, the missing-metric fallback, and the critical and OOM alerts. Add real PromQL replay
  cases for cache growth, memory pressure, missing metrics, and other workloads.

- Review the InfluxDB runtime client and retain its stateless JSON helper. Keep health checks
  without authentication and preserve the separate Flux request contract.

## 2026-09-08

- Add a public sensor export notebook with date, sensor-type, block, device, and measurement
  filters. Export canonical observations to CSV, JSON, and Excel without private credentials.
  Deploy a pinned Sensor Data image in JupyterHub and verify a complete notebook run with
  matching row counts in all three formats.

- Bound the Dagster run-slot wait after inventory admission to one hour. Keep twelve hours
  available for processing, reject delayed workers, and verify writer termination before
  releasing failed-run tickets.

- Install the durable nightly-upload lock on the Mac Studio. Verify installed file hashes, CLI
  startup, and report exclusion after the former upload lease deadline.

- Set execute permission on shell scripts in the shared failure-logging image. This fixes
  sorter startup failures and lets the S3 mirror start its logging wrapper. Add a regression
  that starts with non-executable source files and executes the result after image permissions.

- Keep Dagster reports in the run queue until the shared S3 inventory lock is available. Queue
  waiting no longer consumes Kubernetes processing deadlines.
- Require explicit release for nightly upload tickets. Failed uploads retain ownership until
  recovery confirms that all writers stopped.

- Retry Dagster step pods after five minutes of mount failure before container startup.
  Preserve active workers and use pod UID and resource-version checks for each deletion.
  Kubernetes retains ownership of retry limits and terminal failure decisions. Keep the
  four-hour processing limit for workers that start successfully.

- Fix nightly backup timeouts behind Dagster media reports. The uploader now waits up to 14
  hours for the S3 coordination queue, covering the production report lease of 13 hours. Keep
  explicit wait overrides, the six-hour local lock wait, and additive backup behavior. A
  clock-driven regression reproduces the prior timeout and verifies safe acquisition after
  expiry.

- Add Slack failure and recovery alerts with independent transition state and retry behavior.
  Load the incoming webhook from a Kubernetes Secret. Keep generic webhook credentials out of
  Slack requests. Record indefinite S3 failure-log retention and the live storage measurement.

- Complete the repository-wide em-dash cleanup in display labels, comments, shell text,
  manifests, QGIS labels, and notebook prose. Regenerate the Nerfstudio notebook from its
  source modules. Keep the exact PurpleAir dashboard lookup title to prevent duplicate
  provisioning. Record the historical-evidence and binary exceptions in `TODO.md`. Preserve
  runtime logic, dependency versions, resource limits, and unrelated working-tree changes.

- Split long sentences and clarify actors in thirteen maintained Markdown files. Preserve
  commands, identifiers, links, numeric values, and task states. The wider em-dash cleanup
  remains open.

- Split long instructions in the ThingsBoard upgrade runbook. Preserve commands, numeric
  limits, backup requirements, and rollback conditions.

- Clarify wording in the YOLO tasklist and monitoring coverage runbook. Preserve task states,
  commands, resource limits, and alert conditions.

- Clarify the security audit, ScaleODM reference, and map classification guide. Remove 135 em
  dashes from ten Markdown files, including the documented PurpleAir dashboard name. Keep
  executable commands and operational requirements intact.

- Document the InfluxDB runtime programs. Sixteen functions across `watchdog.py`,
  `reconcile_standby.py`, `snapshot_metadata.py`, `bridge.py`, and `metadata_payload.py` had no
  docstring. Each one now states its caller-visible contract, including the exit status of
  every program entry point. Behavior did not change.

- Parametrize two duplicated test pairs. `test_wrap_k8s_job_with_logging.py` repeated one
  14-statement body for each removed environment alias, and `test_k8s_failure_alert_audit.py`
  repeated an 8-statement body for each audit-required setting. Each merged test names its
  cases, so a failure still reports which rule broke. The two files drop 22 statements and 30
  lines, and every case still runs.

- Remove two dead failure-logging test helpers. `wrapped_command_failure_log_shell_args()` had
  no caller, and it was the only caller of `wrapped_command_failure_log_args()`. Both built
  persistence-helper argv that no test asserts on now.
  `tests/support/failure_logging_test_support.py` drops from 260 to 205 lines, and
  `tests/README.md` no longer claims the module holds persistence-helper expectations.

- Share one support module across the InfluxDB runtime programs. Added
  `sensors/influxdb/runtime/runtime_support.py` with the operator log line, the whole-second
  UTC stamp, and one InfluxDB HTTP API client. Removed three copies of the log line and both
  earlier clients.

  The client reports an error status with the start of the response body, and closes that
  response. An unclosed response leaked a file object that failed an unrelated test. It sends
  `Content-Type` only with a request body, so a standby reconciliation GET no longer declares a
  type it has no body for.

  The module reads no environment variable, because the bridge Deployment supplies
  `INFLUXDB_TOKEN` and the CronJobs supply `INFLUX_TOKEN`. Verified 46 complete runtime
  results, including unauthenticated reads, JSON writes, empty responses, and HTTP errors.

- Collect folder sidecars with one comprehension. Kept extension order and each glob's file
  order. Verified 129 complete candidate lists, including empty and missing folders, uppercase
  extensions, unrelated files, and matching directory names.

- Count unique sidecar coordinates only after the stationary-warning threshold. Avoided set
  construction for short tracks. Verified 216 complete warning lists across threshold lengths,
  coordinate counts, missing files, and truncation-boundary sizes.

- Share sidecar file loading before configured text parsing. Removed three read-and-parse
  wrappers. Kept CSV aliases, SRT pair policy, and unreadable-file handling. Verified 116
  complete file results, including malformed text and invalid UTF-8.

- Stream unlabeled GPS coordinate matches during sidecar parsing. Removed the intermediate
  regex result list. Kept pair order, coordinate bounds, and reversed-pair preference. Verified
  392 complete parsed point lists with mixed labels and separators.

- Iterate GPS percent checkpoints directly from a range. Removed the temporary list and
  clarified the final checkpoint rule. Verified 1,111 complete samples with empty inputs,
  nonpositive intervals, and intervals that do not divide 100.

- Deduplicate sampled GPS indices with ordered dictionary keys. Removed the intermediate index
  list and manual seen-set loop. Kept rounding, order, and limit handling. Verified 10,920
  complete index lists, including large sequence lengths.

- Call the shared GPS coordinate validator directly from ExifTool parsing. Removed the
  forwarding row helper. Verified 196 complete metadata results with invalid, zero, boundary,
  and nonfinite coordinates under varied sampling limits.

- Normalize accepted ExifTool camera values once. Reuse stripped make and model text when
  adding metadata. Kept existing-field precedence and blank-value filtering. Verified 196
  complete results across consecutive rows.

- Let the altitude sample constructor infer ExifTool references. Removed the duplicate call
  while preserving relative, GPS, then absolute altitude preference. Verified 500 complete
  metadata results with varied values and sampling limits.

- Let the altitude sample constructor infer sidecar references from raw tags. Removed duplicate
  inference calls from GPX and labeled-field parsing. Verified 320 complete sample lists across
  CSV, SRT, MRK, and GPX inputs with valid and invalid values.

- Stream altitude sample values into summary validation. Removed an intermediate value list.
  Kept finite-value filtering, arithmetic order, and provenance counts. Verified 585 complete
  summaries, including existing samples with nonfinite values.

- Remove redundant missing-value checks from altitude provenance counting. The existing
  truthiness filter omits both missing and empty strings. Verified 626 complete summaries,
  including mixed references and whitespace tags.

- Normalize altitude tags and references once with the shared text helper. Kept blank handling,
  explicit-reference precedence, and tag inference. Verified 486 complete altitude samples
  across valid and invalid values, tags, and references.

- Share the valid-sample append step across altitude input forms. Kept mapping and tuple
  parsing, invalid-value omission, and existing sample objects. Verified 1,464 normalized
  sample lists with mixed input forms.

- Check single altitude references by their count directly. Removed temporary sets and count
  summation. Kept positive-count validation and key normalization. Verified 2,160 reference
  checks with mixed, malformed, and matching counts.

- Select GPS summary endpoints directly from parsed records. Removed the temporary start and
  end point lists. Kept truthiness filtering and endpoint references. Verified 5,602 complete
  sidecar and embedded summaries.

- Derive extractor output totals from status counts. Removed the separate running counter. Kept
  malformed-row filtering and tool summaries. Verified 2,801 complete summaries with repeated
  outputs, missing fields, and mixed tools and statuses.

- Let the shared JSON loader handle missing dataset directories. Removed the repeated
  filesystem check from catalog listing. Verified 11 listing outcomes with absent and empty
  directories, fixture records, and malformed files.

- Match catalog queries without copying dataset data or building a comparison dictionary. Kept
  filter order and early returns. Verified 81 complete search collections across block, asset,
  time, and bounding-box filters. Source records stayed unchanged.

- Compare catalog query keys directly against the allowed-field tuple. Removed a temporary set.
  Kept lexical ordering of unknown-field errors. Verified 4,096 query outcomes across supported
  and unknown field subsets.

- Use the shared skipped-set helper directly in STAC registration. Removed the forwarding
  wrapper. Verified 540 full reports with skipped, invalid, and registered sets using a fake
  registrar, including selection limits and normalized identities.

- Validate required dataset fields from ordered pairs instead of a temporary dictionary. Kept
  missing-field messages and validation order. Verified 243 complete metadata results and
  missing-field messages.

- Assemble dataset enrichment directly from its four ordered sections. Removed the empty
  dictionary and repeated updates. Kept field order and shared geometry values. Verified 120
  complete enrichment payloads.

- Share STAC asset-row construction across primary, attached, and derived assets. Kept URL
  validation, optional media types, field order, and duplicate-name replacement. Verified 401
  complete item outcomes, including invalid published URLs.

- Select each STAC item's collection once and reuse its ID for the collection link. Verified 24
  complete items from dataset fixtures with published URLs and attached assets.

- Count planned derivative events without building a temporary list. Let the shared counter
  handle string conversion. Kept empty-value defaults and summary field order. Verified 3,457
  complete summaries with varied event states and values.

- Build I360 output rows with one constructor call over the ordered file policy. Kept paths,
  roles, content types, and publication order. Verified 225 complete derivative job lists
  across source classes, prefixes, buckets, and set IDs.

- Reuse the prepared review category order for suggested actions. Removed repeated sorting and
  deduplication in the action renderer. Verified 512 complete review queues across all category
  combinations.

- Sum review GPS points in one loop across sidecar, embedded, and capture geometry metadata.
  Removed the repeated geometry branch. Kept section order, defaults, and integer conversion.
  Verified 1,331 complete review queues and conversion errors.

- Prepare storage file mappings once per set for raw and sorted locations. Kept file order,
  duplicates, path rules, and skip reasons. Verified 576 complete manifests with empty and
  mixed file lists, varied paths, and candidate states.

- Removed intermediate copies from candidate review projection and readiness checks. Ready
  candidates still return as new mutable dictionaries. Review fields keep their order and
  shared values. Verified 225 outcomes with mutable, read-only, and malformed payloads.

- Read candidate status and reasons without copying the full payload. The reasons accessor
  still returns a new list. Kept malformed-payload defaults and the mutable-copy accessor.
  Verified 309 read outcomes with mutable and read-only mappings.

- Removed the redundant exact-path branch from copy-suffix selection. The basename fallback
  already covers that case. Verified 2,744 results across nested paths, exact matches,
  separators, Unicode names, and filename fallbacks.

- Shared optional review bullet formatting in one ordered loop. Preserved labels, suffixes,
  integer conversion, and zero-count omission. Verified 686 complete Markdown outputs and
  errors, including route-summary placement.

- Apply review-row cell escaping in one place. Kept column order, duplicate labels, route
  fallback, and preview limits. Verified 720 complete Markdown outputs with empty values,
  pipes, line breaks, and varied row limits.

- Reuse route IDs for big-route classification and grouping. Removed the single-use wrapper and
  repeated ID conversion. Kept route-type and naming checks. Verified 11,111 complete review
  summaries.

- Unpack runtime op configuration directly into the result. Removed the intermediate dictionary
  copy. Preserved override precedence, field order, and shared value references across 256
  configurations with mutable and read-only mappings.

- Derive ready-row totals from the review count. Removed one status scan. Source-set counts
  remain independent because a source can have both ready and review rows. Verified 11,111
  complete summaries with mixed and non-ready statuses.

- Share one review source frequency index for total and multi-row counts. Removed the separate
  unique-key set. Empty source IDs remain excluded. Verified 1,555 complete summaries with
  repeated and missing source IDs.

- Reuse indexed big-route source sets for the global review count. Removed the second row scan
  and boundary classification. Preserved cross-block deduplication and empty-source exclusion
  across 1,555 complete summaries.

- Removed the intermediate decision-row copy. Generated mappings now unpack directly into fresh
  sheet rows. Preserved column order, generated-field precedence, and stale ignore rows across
  510 complete decision sheets.

- Shared final intake payload assembly. Fresh and merged reports keep their own preparation
  steps and use one source, summary, and review-queue layout. Verified 1,170 complete
  serialized payloads, including duplicate set paths and review states.

- Apply report update mappings directly. Removed temporary dictionary copies before updates and
  unpacking. Preserved report isolation, replacement references, and override precedence across
  432 complete updates with mutable and read-only mappings.

- Shared set summary counts between fresh and merged intake reports. Each report keeps its own
  object-total calculation. Preserved defaults, flag counts, and field order across 682
  complete summaries.

- Removed the scanner parent-key adapter. The grouping call now uses the shared path helper
  directly. Preserved parent normalization, object order, totals, and sample slicing across
  1,036 complete sorted-media scans.

- Order split capture groups directly by cached values. Removed temporary key/value pairs from
  sorting. Preserved first-file ordering, stable ties, and duplicate-path behavior across 4,681
  complete file inventories.

- Reuse destination counts to find unassigned split media. Removed the duplicate path union and
  its traversal. Preserved overlap detection and output order across 3,905 complete assignments
  with repeated sections and destination blocks.

- Reuse prepared route sections for split footprint verification. Removed the second
  section-filtering pass. Media assignment and verification now share the same section list.
  Verified 624 complete plans with repeated sections and combination evidence.

- Normalize split destination blocks once in merge and planning selectors. Kept each selector's
  input rules, empty-value filtering, and output order. Verified 6,560 paired comparisons
  across repeated IDs, list and tuple inputs, and candidate flags.

- Reuse normalized identities to order merged records. Removed the second identity lookup and
  conversion. Preserved first-record precedence, copied rows, and unkeyed input order across
  22,621 complete results.

- Extract I360 job labels once for stage and dataset counts. Removed the temporary stage list
  and repeated metadata copies. Preserved empty-value handling and job counts across 1,807
  complete manifest summaries.

- Stream filtered merged findings into the shared counter. Removed temporary lists and
  duplicate string conversions. Kept malformed-entry and empty-value filters. Verified 1,755
  complete summaries, unchanged inputs, and cloned output rows.

- Stream metadata validation values into the shared counter. Removed temporary category and
  priority lists and duplicate string conversions. Verified 500 complete reports with varied
  roles, findings, paths, and metadata.

- Removed the intake grouping wrapper. The batch calls the shared helper directly. Grouping
  policy and batch logic stay the same. Verified the expanded syntax tree. Documented the order
  of capture paths.

- Discover metadata set paths directly in a set. Removed unused per-directory object lists and
  their grouping dependency. Preserved sorted unique paths and root-level exclusion across
  4,681 complete discovery comparisons.

- Select capped metadata-extractor media keys without a full sort. Preserved lexical key
  selection, listing order, duplicate objects, sidecars, and derivative filtering. Verified 700
  complete ordered inventories across bounded and unlimited configurations.

- Select bounded Nextcloud orphan samples without sorting every confirmed record. Preserved
  descending age and relative-path order, complete totals, and candidate observations. Verified
  384 complete filesystem audits, including tied ages and sample limits above and below the
  record count.

- Removed the duplicate Nextcloud audit-state existence check. The optional-state loader
  already handles missing and corrupt files. Verified 42 complete audit results, persisted
  state contents, and file modes across fresh, stale, and invalid cache states.

- Shared delivery-validation dispatch for failure and recovery alerts. Both transitions still
  use isolated state and run in order. Covered optional details, exit-code selection, and
  cleanup after sender errors. Regenerated the development failure-logging ConfigMap.

- Derived Nextcloud orphan byte totals from retained orphan records. Removed the parallel
  mutable counter. Totals still include every confirmed orphan before sample truncation.
  Verified 192 complete filesystem audits across age, confirmation, and prior-state cases.

- Reused each parsed prior restart count in the watchdog increase report. Removed the second
  lookup and conversion. Preserved baseline, replacement, and error behavior across 1,260
  complete check and state comparisons.

- Shared data-key Markdown rendering between global and per-dashboard inventory sections. One
  helper now owns bucket labels, order, and empty-list omission. Verified 1,029 complete
  Markdown outputs against the prior renderer.

- Collect dashboard data keys, alias IDs, titles, and navigation targets in one traversal.
  Removed repeated walks and their unused summary helpers. Alias names still resolve in the
  summary owner. Preserved empty alias IDs and whitespace strings; verified 2,500 complete
  nested summaries and one root walk.

- Collect authoritative repair keys in a set. Removed the duplicate list and final set
  conversion. The selector still validates every entry in report order and returns sorted keys.
  Verified 2,955 complete results and errors, including repeated and malformed entries.

- Removed the one-key payload wrappers from missing-key repairs. Queries now pass scalar values
  directly to the planner. The planner adds the selected key to each output record. Scalar
  filtering, duplicate handling, and record order stay the same.

- Removed unreachable conflict planning from PostgreSQL-to-ThingsBoard missing-key repairs. The
  sole caller already selects frames missing the key and supplied an empty value map. The
  planner now returns records directly; removed the unused map, conflict result, and diagnostic
  arguments. Preserved scalar filtering, timestamp alignment, and query policy.

- Separated payload-repair SQL and scalar read validation from reconciliation. The direct read
  owner preserves cursor lifetime, query parameters, packet identity, and diagnostics; the
  coordinator retains planning, approval, and post-write verification. Added read-boundary
  coverage and verified unchanged function bodies plus complete result and cursor traces.

- Removed two unused sorts from PostgreSQL payload-repair coverage checks. Unmatched frame sets
  are only counted in diagnostics. Preserved candidate order, conflict samples, and
  complete-coverage rejection; verified 4,096 complete planner results and errors.

- Shared sensor-store payload row collection between ThingsBoard and PostgreSQL readers. Kept
  each key mapping and null policy explicit while removing duplicate frame conversion and
  grouping. Preserved query text, parameters, row order, and repeated values.

- Reused the shared repair scalar classifier in sensor-store parity projection. Removed the
  duplicate type tuple while preserving null skipping, nested-value reporting, key order, and
  conflict checks.

- Removed the PurpleAir history-cache write wrapper. The historical command now uses the shared
  atomic JSON writer for both cache and report files. Kept cache validation in its direct owner
  and verified the download command persists a private, reusable cache.

- Moved PurpleAir firmware timestamp parsing to the existing shared value owner. Local
  collection and telemetry now use that owner directly. Removed the source export and the
  telemetry dependency on the HTTP source module; preserved timestamp formats and errors.

- Shared Weather.gov source request policy between station discovery and observation pages.
  Moved URL and header constants to the direct client owner, removed private imports from
  pagination, and included the client in collector image sources. Verified default request
  order, headers, and timeout through the shared transport.

- Consolidated Weather.gov temperature and humidity projection into ordered field/bound
  entries. Preserved inclusive limits and output field order. Verified 2,000 complete telemetry
  results across valid boundaries, invalid timestamps, nonfinite values, and malformed fields.

- Derived PurpleAir local metadata exclusions from the string-field mapping instead of a
  duplicate name list. Documented that string metadata does not satisfy the measurement
  requirement. Verified 1,824 complete telemetry results and errors across all numeric fields.

- Reused the shared strict-string normalizer in local and API PurpleAir telemetry. Preserved
  separate field mappings while removing repeated type checks and trimming. Verified 22,464
  complete telemetry result/error comparisons across decoded JSON value types. Added the text
  helper to collector image sources and verified isolated command imports.

- Shared PurpleAir replay batch iteration and retry totals between both telemetry sinks.
  Preserved sink-specific sizes and arguments, ThingsBoard-first execution, and fixed arguments
  within each batch's retries. Verified 225 complete replay reports and writer/delay traces
  across batch boundaries, partial writes, failures, and runtime-value changes during retries.

- Derived PurpleAir replay retry counts from the successful attempt index instead of a second
  counter. Documented the accounting rule and verified 2,592 complete result/error and write/
  delay traces, including partial batches, transport failures, and failed delays.

- Consolidated six PurpleAir dry-run credential guards into the environment reader. Disabled
  sink settings still return empty without reading credentials, while required values retain
  their original whitespace and errors. Verified 256 complete CLI, environment-read, and
  sync-call traces across missing credentials, dry runs, and handled failures.

- Consolidated the maintainability auditor's forwarding-statement check and removed a Unicode
  exception already covered by `ValueError`. Documented the call-statement rule. Complete
  reports remain identical across 4,134 production functions, 22 statement cases, and three
  source-read or parse failures.

- Removed redundant HTTP/URL exception subclasses from 19 catch policies in 16 GIS, dashboard,
  and ingestion modules. `OSError` already covers both classes. Removed unused imports while
  retaining narrower HTTP-specific branches. Verified unchanged module ASTs apart from catch
  entries and imports, plus 89 focused tests.

- Consolidated nearest-block suggestion updates into ordered column/coordinate-field pairs.
  Preserved existing-column guards and final block inference. Verified 32 complete row and
  call-trace comparisons, including missing columns, inference results, and failure stops.

- Shared the five-field PostGIS metadata projection used for renamed and newly appended sensor
  rows. Both merge paths now use one normalization policy. Verified 216 complete merged-row
  comparisons, including key order, shared EUIs, duplicate rows, and unchanged inputs.

- Reused one placeholder-name decision for inventory EUI hints and description updates.
  Documented when an existing description is preserved. Verified 270 complete overlay results
  across deployed identities, placeholder names, whitespace, and missing descriptions.

- Removed the one-field coordinate collector from sensor block inference. The caller now reads
  PostGIS coordinates directly, and docs distinguish automatic inference from per-field
  nearest-block suggestions. Verified 648 complete inference results across identity, existing
  block, missing-coordinate, conflicting-field, and multiple-block cases.

- Separated sensor inventory name normalization, family keys, and descriptions from workbook
  loading. Matching, reference lookup, and block inference now import the naming owner
  directly. Preserved moved function bodies and rule values, verified 210 complete inventory
  records, and confirmed matching and block inference import without the workbook loader or
  XLSX parser.

- Expressed UgCS source selection as two valid branches and one shared error path. Removed the
  redundant macOS-sidecar prefix check and documented the dot-prefix exclusion. Verified 108
  complete dispatch/error traces and 1,365 source-name decisions against the original.

- Removed the UgCS `decimal_text` forwarding API. Summary cells and segment coordinates now
  call the shared decimal formatter directly. Documented its owner and verified 4,016 exact
  cell comparisons, with all retained function bodies unchanged apart from the formatter name.

- Made external-monitor confirmation counts use explicit validation and one saved-count read.
  Documented that invalid counts restart at one. Verified 1,080 complete result and saved-state
  comparisons across prior statuses, malformed candidates, booleans, and thresholds.

- Selected earliest unsorted-intake filename and embedded dates with direct minima. Removed
  sorting and embedded-date deduplication that do not affect the selected date. Documented
  folder, filename, embedded, then S3 precedence and verified 4,112 complete date comparisons,
  including Pacific timezone conversion and invalid or missing evidence.

- Derived BM25 document frequencies from existing postings instead of a second accumulator.
  Corrected the module description to identify retrieval ranking as the score-fusion owner.
  Verified identical index state and 4,590 complete search results across empty corpora,
  repeated terms and IDs, query limits, and scoring parameters.

- Consolidated four watchdog service checks into ordered service/name pairs. Preserved the
  remaining check sequence and observation writes. Verified 21 complete result and call-trace
  comparisons, including failure stopping points, state payloads, and file modes.

- Made watchdog restart summaries use three explicit branches. Corrected the docstring to
  describe independent count-increase and container-replacement evidence. Added a combined
  replacement/increase assertion and verified 192 complete check/state comparisons.

- Removed redundant exception subclasses from six runtime handlers and dropped two unused
  imports. Verified that retained base classes cover the same exceptions, with unchanged
  bindings and handler bodies. Focused checks preserve watchdog, installation, backup,
  backfill, and pod-health behavior.

- Removed named internal-bucket exclusions already covered by the underscore-prefix rule in
  bridge discovery and standby reconciliation. Documented the shared rule and verified 2,340
  discovery comparisons, including duplicate names and explicit allowlists.

- Separated Influx bridge field conversion from sync orchestration and included the mapping
  module in the runtime image source list. Preserved both conversion bodies and tag policy.
  Verified 198 row, line-protocol, and error comparisons, real PostgreSQL recovery tests, and
  standalone image-layout imports.

- Reused validated quorum evidence and normalized broker policy in Kafka plan reports. Removed
  duplicate parsing and sorting while preserving validation order and approval hashes. Verified
  108 complete plan/error comparisons across valid and rejected cluster states.

- Separated Kafka command-output parsing and topic-state records from durability policy and
  approval hashing. Updated direct callers and ownership documentation. Preserved parser
  bodies, complete plan/error results, and generated mutation-script bytes.

## 2026-09-07

- Consolidated Dragino soil-profile dispatch around paired source anchors and target objects.
  Removed the unused soil-profile set and repeated hardening calls. Verified identical codec
  text, change labels, and errors across 105 cases, including already-hardened inputs.

- Selected filename timestamp bounds directly for set ordering and review-table cells. Removed
  full timestamp sorts while preserving each consumer's date filters and fallback rules.
  Verified 1,640 ordering-key and complete review-row comparisons without input mutation.

- Replaced slice-based pair iteration with standard iterators in spatial reports. Adjacent
  samples, neighboring sets, and GPS block transitions use `pairwise`. Route altitude checks
  use `combinations`. Preserved pair identity, order, and report behavior without repeated list
  slicing.

- Separated PostgreSQL payload-repair writes from ThingsBoard reconciliation orchestration.
  Preserved transaction handling, guarded SQL, batch serialization, and approval checks. Added
  batch-boundary and later-batch failure coverage that also passes against the original writer.
  Removed an unused reconciliation-source constant.

- Reused verified duplicate-cleanup inventory counts, sizes, and digests in saved plan
  evidence. Reduced successful inventory hashes from five to two per verification. Preserved
  complete evidence and error messages, and confirmed that later inventory changes still fail
  the check before deletion.

- Consolidated I360 Python build-context copies into one explicit relative-path list. Removed
  cache cleanup that cannot apply to a fresh context containing only explicit copies. Verified
  identical staged paths, file bytes, modes, and missing-source failure behavior.

- Moved inline I360 output validation into a packaged runtime module and updated the generated
  command, build context, and Dockerfile. Preserved the validation body and manifest bytes.
  Verified the isolated packaged CLI with real attachment decoding and added rejection checks
  for missing video, invalid projection, and source-count mismatch.

- Replaced repeated direct-ODM dataset-ID scans with one counting pass and reused the
  already-normalized asset class during candidate selection. Preserved sorted, unique duplicate
  error details, including normalized source-name collisions, with tests against both versions.

- Reused the shared sorted nonempty-string helper for review-table combination and route IDs.
  Removed the one-use best-fit coverage wrapper. Verified 729 complete row comparisons,
  preserving false-like values, whitespace-only IDs, duplicate removal, and coverage
  formatting.

- Reused the streaming SHA-256 helper in generated I360 stitched-output validation. The
  validator no longer loads the complete MP4 to hash it; the helper is already included in the
  runtime image. Added a generated-validator regression that rejects whole-file reads and
  verifies the complete manifest and digest across multiple read chunks.

- Bound shared page and document metadata once for child and parent paper chunks. Preserved
  level-specific token windows, chunk ID namespaces, and upsert order. Added eight focused
  cases that pass against both implementations, covering parent enablement, title fallback,
  complete chunk arguments, and batch-state propagation.

- Moved sensor-store frame reads into a direct ThingsBoard/PostgreSQL reader module. Parity
  auditing, mismatch classification, and both payload reconcilers now use that owner. Preserved
  both reader functions, including SQL, parameter order, decoding, and exceptions, and removed
  reader exports from the parity-audit surface.

- Bound common point-assignment review evidence once to the existing payload builder. Kept each
  branch's method, reason, and suggestions explicit. Verified 1,134 complete payload
  comparisons across all seven assignment methods, including unchanged input evidence.

- Separated sensor watchdog heartbeat routes and validation from application lifecycle and
  uplink ingestion. Shared authorization and bounded JSON parsing through one request owner.
  Preserved the complete route order, response contracts, thread-pool calls, and watchdog
  source. Added HTTP boundary checks that also pass against the original application factory.

- Simplified COLMAP and Nerfstudio provenance environment capture with explicit key lists.
  Removed repeated key/lookup pairs while preserving all 32 recorded fields and absent values.
  Verified identical complete manifests for empty, populated, and partial environments with
  deterministic dependency probes.

- Separated soil, matric, and CO2 dashboard generation checks into independent pytest cases.
  Preserved all input payloads and assertions, with fresh setup for each metric. A failure in
  one metric no longer prevents the other two cases from running.

- Shared persisted UI-state record validation across disclosure flags, vegetation indices, and
  RGB rendering choices. Kept each domain predicate explicit and retained valid record objects.
  Verified 99 decoder comparisons against the original implementation with real predicates,
  including malformed records, empty records, and inherited keys.

- Shared the dataset selector's immutable state traversal for visibility and rendering changes.
  Preserved current-state updates, rendering arguments, group selection, and the identity of
  untouched datasets. Verified 24 event and state combinations against the original handlers
  with mocked presentation and rendering dependencies.

- Replaced repeated Field Capture account-mode copy switches with one typed table for headings,
  descriptions, and submit labels. Kept the mode type in the account hook and preserved all
  displayed text and form behavior. Verified identical rendered markup across all five modes in
  idle and submitting states with mocked account state and UI primitives.

- Shared registry digest resolution across six runtime, Dagster, frontend, I360, MCP, and CVAT
  image builders. Kept probe arguments, package paths, digest validation, error wording, and
  probe failure statuses in the existing image-build helper. Preserved each builder's build
  sequence and exports, with local equivalence checks against the original code.

- Consolidated five GPS sidecar-format regressions into named parameter cases. Preserved
  fixture contents and filename casing while checking complete point lists, including the
  second lowercase-SRT point. Removed repeated media-file setup and parser calls.

- Shared Qdrant child/parent count query construction in one loop. Preserved exact filters,
  query order, startup retries, total-count fallback, and printed output. Added focused checks
  that pass against both the original and simplified command.

- Combined retained EM300-DI and EM500-PP profile-rollout evidence checks into explicit
  parametrized cases. Preserved device assignments, decoder hashes, cadence changes, rollback
  identity, and secret-key exclusions. Kept decoder and runtime-equivalence tests local to each
  device suite.

- Separated Dagster run-pod health policy tests from authentication and stale-invocation
  regressions. Shared the existing fake-kubectl runner and preserved all 14 tests, including
  current credential failures and suppression of obsolete invocations.

- Batched superseded container-version checks into one literal Git search, preserving every
  forbidden pattern and changelog exclusion. Separated build, installer, and publication
  regressions from dependency-version policy. Verified matching behavior against the original
  guard in temporary Git repositories.

- Shared sorted-mismatch conflict backup recording, copying, and verification between ordinary
  files and generated markers. Preserved backup keys, operation order, dry runs, and failure
  evidence. Moved preflight regressions into a focused suite and checked failures at both
  backup stages against the original implementation.

- Separated split-candidate route eligibility and field-precedence tests from section, overlap,
  and containment tests. Shared their geometry fixtures while preserving all test bodies,
  capture contexts, and helper behavior.

- Split spatial-assignment regressions into point-majority, route, and footprint suites. Moved
  launch/landing assignment checks beside the existing outlier tests. Shared only repeated
  capture contexts and boundary construction, preserving every test and assertion.

- Shared map dataset state updates between processing and publication. Kept matching
  timestamps, validation, catalog writes, and STAC refresh in one helper. Preserved product
  creation and publication audit order, including partial-write failures.

- Moved bridge PostgreSQL queries, watermarks, and repair checkpoints into `bridge_store.py`.
  The bridge keeps synchronization and commit timing. The watchdog reads stored progress from
  the storage module. Split metadata tests from bridge recovery tests and verified ordered
  repair pages with PostgreSQL.

- Shared the 17 canonical Dragino numeric field names across source selection, packet planning,
  and fleet serialization. Removed the duplicate schema and planner import from source
  selection. Kept numeric storage checks and rendering unchanged.

- Consolidated fleet-backfill numeric field rendering and field-name selection. Preserved
  storage checks, error causes, frame-counter integers, and string cleanup.

- Shared complete InfluxDB line rendering between PurpleAir and ChirpStack archive payloads.
  Preserved sorted tags and fields, scalar types, and each caller's timestamp precision.

- Moved InfluxDB per-hour repair into one helper. Added PostgreSQL tests for point budgets
  across hours, with existing retry and checkpoint tests retained.

- Removed the rule-engine actor initialization retry cap so temporary Kafka outages do not
  permanently disable ThingsBoard script rules. Replaced process-only readiness with an
  application-port check and a 30-second rollout stability window. Reproduced the failure and
  recovery against the deployed ThingsBoard libraries after tracing the incident to host
  reboots into newer kernels.

- Hardened the recovered InfluxDB runtime. Added target-scoped telemetry, state, and repair
  tables while preserving the legacy mirror. Each target replays its own retained history.
  Routed bridge queries and writes to primary. Added resumable repair caps, synchronous write
  checkpoints, shared raw Bolt validation, and persisted watchdog progress checks. Live Bolt
  payload checks passed for primary and standby. Deployed the pinned image to all four Python
  workloads. Both targets are advancing through historical replay, new snapshots passed on both
  pools, and all ten live watchdog checks passed.

- Added one command to update all 20 shared logging image references without changing workload
  structure. Renamed the shared runtime builder and reused its source-copy loop. Pinned eight
  restart application references to the existing tag's registry digest.

- Centralized workload node exclusions in `k8s/k8s/config/cluster-node-exclusions.json`. Added
  generated-manifest drift checks and a weekly review CronJob with evidence and deadline
  records. Preserved existing scheduling scopes and temporary retry overrides.

- Moved the remaining InfluxDB and shared failure-logging runtime scripts into pinned container
  images. Recovered five InfluxDB deployment owners and removed seven production source
  ConfigMaps after live checks. Kept development ConfigMaps available. Fixed macOS
  build-archive metadata and protected running cluster builds from edits to their shell source.

- Packaged the PurpleAir and Weather.gov collectors in one immutable image. Added an operations
  image for the CVAT autoscaler and Dagster health scripts. Removed their source-mount
  deployment paths.

## 2026-09-06

- Added optional HTTPS failure webhooks with separate transition state. Added a log-retention
  preview and apply command that preserves other S3 lifecycle rules. Its HTML and JSON reports
  count captured failure bundles per day. External delivery and retention activation remain
  pending destination and retention-period selection.

- Established a clean first-party Mypy baseline and added `make mypy` to `make lint`. Corrected
  consumer protocols, command signatures, JSON narrowing, and S3 client contracts. Added
  development typing dependencies and documented deployment-only import allowances. The
  parallel sorted-metadata merge now requires local output and publishes companions through
  `final_report_root`. It rejects an S3 output path before reads or writes and releases its
  lock. Verified with 1,010 Mypy source files, 2,904 general Python tests, and 95 Dagster
  tests.

- Cleared seven direct-ODM Mypy errors by making transition and publication protocols
  read-only. Frozen contexts and transition views now satisfy the consumer contracts. Execution
  dictionaries stay mutable, and runtime function bodies are unchanged. The wider baseline has
  113 errors in 59 files.

- Cleared 12 Mypy errors by accepting read-only polygon mappings and sequences in four geometry
  owners. Runtime function bodies are unchanged. Added immutable-input coverage for polygon
  lookup, hit counts, and nearest-block selection. The wider baseline has 120 errors in 62
  files.

- Cleared 13 Mypy errors by using the existing artifact-location type in five Dagster payload
  and output modules. Report locations can be local paths or S3 URIs. Runtime function bodies
  are unchanged. The wider baseline has 132 errors in 65 files.

- Cleared 14 Mypy errors by making report-option protocols read-only and accepting GPS batch
  results as mappings. Runtime logic and cache keys are unchanged. The wider baseline has 145
  errors in 70 files.

- Cleared 15 Dagster health Mypy errors with a static package import and local JSON value
  narrowing. Preserved the standalone CLI import and health decisions. The CLI test now runs
  copied files outside the repository. The wider baseline has 159 errors in 75 files.

- Added the standalone notebook directory to the Mypy import roots. Cleared 12 import errors
  without changing runtime imports or generated notebook bytes. All eight generator modules and
  six tests pass. The wider baseline remains at 174 errors in 77 files.

- Cleared the 15 InfluxDB Mypy errors across 37 modules. Preserved numeric conversion and
  timestamp behavior, corrected the shared optional-argument command type, and added gRPC
  typing support with scoped ChirpStack source analysis. Recorded the wider first-party
  baseline of 186 errors in 84 files.

- Rechecked the simplification and documentation audit. Closed both audit items and corrected
  the remaining undocumented-definition count and split-candidate test size. The three
  similarity candidates and five large test suites still do not justify a shared owner or
  split.

- Added sensor notebook runtime packages and pandas stubs to the development requirements.
  Scoped Mypy source analysis to the untyped InfluxDB client package. Both notebook modules now
  pass Mypy without suppressing missing imports. Documented the focused check and the remaining
  InfluxDB typing work.

- Moved the proposed vineyard vision workflow to `yolo/WORKFLOW_PLAN.md`. The YOLO README now
  focuses on deployed services and the maintained annotation workflow. Formatted planning
  examples and linked the current YOLO contract and canonical map rules.

- Shortened sentences and separated topics in `map/README.md`. Commands, inline code, links,
  and numeric tokens remain unchanged.

- Audited all 1,950 legacy sorting-report operations on the backup Mac. Current canonical S3
  and local files have matching paths and sizes totaling 97,152,489,746 bytes. The old
  destination trees are absent. Multipart ETags prevent a historical byte-identity claim for
  1,873 objects. Retained the report and changed no backup data or report inputs.

- Fixed lock-candidate reads when AWS CLI crashes on a null Ceph error message. The store
  requires an explicit HEAD 404 before treating the candidate as absent. Increased the bisync
  local wait to 12 hours to cover observed nightly upload durations.

- Removed three unused fixed-run Job manifests from `splat/scripts/`: `splat_stage_set.yaml`,
  `splat_train.yaml`, and `splat_upload_wait.yaml`. These early H4 manifests had no tracked
  callers. Removed their reference section from `splat/scripts/README.md`. The maintained scene
  submitter continues to use templates from `splat/k8s/jobs/`.

- Documented the local environment file contract. No document named the tracked `.env.example`
  template, so onboarding read the root README's `.env` guidance as the whole contract. That
  guidance covered only the GitLab and Coder keys, while the live file holds 39 keys across
  nine subsystems. The README now names the template, states which key families it covers, and
  warns that `dev/scripts/gitlab_push_https.sh` needs a `GITLAB_TOKEN` the template does not
  carry. Thirty of the 39 keys are already documented by the subsystem README that owns each
  one, which is where the repository's documentation boundary puts them. `EMBEDDING_MODEL` was
  the one gap that tracked code reads: `mcp/README.md` listed four `EMBEDDING_*` variables and
  omitted the one that selects the model, so it now lists it with its `BAAI/bge-base-en-v1.5`
  default. No tracked source reads the remaining eight keys; an operator holds them to create
  Secrets by hand. `NEXTCLOUD_SHARE` left the template, because no tracked source reads it
  either; the live archive watchdog reads `IHV_NEXTCLOUD_*` instead.

- Checked the remaining mechanical claims across the documentation. Every Kubernetes object
  named through a `kubectl` resource path, every container image tag, every `make` target, and
  every cluster hostname resolves to a tracked manifest, the Makefile, or a live service. No
  paragraph is duplicated between two documents.

- Moved change history out of the subsystem reference documents. Four documents recorded a
  dated event that the changelog did not hold. `map/EXTRACTION.md` said that, as of 2026-08-12,
  the checked-in definitions assemble 10 explicit named jobs, 20 assets, 3 schedules, and 1
  sensor, and that the latest scheduled sorted-media report contained 78,848 objects across 130
  sets with 0 extractor outputs. Those counts are still exact, checked by loading
  `ingestion.dagster.dagster_defs` in the isolated Dagster environment, so the document keeps
  them in the present tense and the report observation is recorded here. On 2026-08-14 all 13
  generated sensor notebooks executed top-to-bottom through the public InfluxDB route with
  non-empty live results, ranging from 335 rows for `SenseCAP-S2103-CO2-2` to 3,900 rows for
  the combined EM500 notebook, with the ATMOS notebook decoding 498 raw rows into 19 columns;
  that audit moved here out of `notebooks/sensor-notebooks/README.md`. The ThingsBoard exports
  `sensors/thingsboard/sensors_map.json` and `sensors/thingsboard/soil_sensors.json` left the
  tree, which `sensors/dashboard/README.md` recorded in two places that contradicted each
  other, so its stale `Export Alignment` subsection went away and its baseline section now
  names the export it actually uses. `notebooks/k8s/README.failure-logging.md` kept a
  `Live Rollout Status` section whose validation and restart-tools replacement this changelog
  already recorded, so that section became a plain runtime description.

- Corrected three reference-document claims that named a file the tree does not hold.
  `sensors/CHIRPSTACK.md` said twice that
  `sensors/chirpstack/reconciliation/dragino-interval-rollout.json` retains the 2026-08-20
  interval rollout evidence. That file was never tracked, so the prose now states the observed
  evidence and says the rollout has no checked-in artifact. `splat/README.md` offered
  `splat/k8s/secrets/image-pull-secret.yaml.example` and
  `splat/k8s/secrets/gitlab-registry-from-gitlab-credentials.secret.yaml` as starting
  templates. Neither exists, and `.gitignore` excludes the second, so both passages now point
  at the `kubectl create secret docker-registry` command that already stands beside them.

- Moved the `Future Enhancements` section of `k8s/FAILURE_LOGGING_IMPLEMENTATION.md` into
  `TODO.md`, which owns project tracking. The same document described the act of building the
  infrastructure rather than what runs, so its summary, component, and CronJob headings are now
  present tense.

- Audited the repository-level documentation against the tree. `README.md` said `make all` runs
  a PowerShell test phase, but `make test` runs no PowerShell at all: the tracked `.ps1` files
  are formatted and analyzed by PSScriptAnalyzer during `make format` and `make lint`. It also
  described `tests/` as sorter coverage, spelled ThingsBoard two ways in one file, and omitted
  six tracked top-level directories, including `sage/`, whose forwarder is live on the H02A
  node. The layout now names every tracked top-level directory, and the Sage forwarder has a
  workstream line and a Start Here link. Every other README claim was checked against the
  Makefile, `package.json`, `pyproject.toml`, `.gitignore`, `.vscode/settings.json`, and the
  two virtual environments, and held. `SECURITY.md` needed no change.

- Repaired every unresolved Markdown link in the tracked documentation. Seventeen links across
  nine files pointed at files that had moved. `CHIRPSTACK.md` now lives under `dashboard/`, so
  the root README, `TODO.md`, and two places in `sensors/dashboard/README.md` were still
  calling it a root document. `Field Capture Schedule.md` moved into `GIS/_archive/`, which
  broke the GIS README's top-level file list, the `field_capture/` README, the `metadata/`
  README, and the eight repository links inside the archived document itself. `TODO.md` also
  carried an absolute workstation path with a line number that no longer matched its subject,
  replaced by a repository-relative link to the Dragino and SenseCAP guardrails section. Two
  links in `splat/TODO.md` were written from the repository root instead of from `splat/`. All
  50 tracked Markdown files now resolve every relative link.

- Removed retired-module history from the remaining reference documents, applying the same rule
  as the `map/ARCHITECTURE.md` entry. Twenty statements across `map/README.md`,
  `mcp/README.md`, `splat/README.md`, `map/EXTRACTION.md`, `map/SORTING.md`, `GIS/README.md`,
  `storage/README.md`, and `sensors/dashboard/README.md` said that a module had been retired or
  was not a compatibility surface. Those that also carried a live rule keep it in the present
  tense, such as no GitHub image workflow may be added. No reference document now names a
  module a reader cannot find. `tests/README.md` keeps its mentions, because there the tests
  assert that each named module stays absent, so the sentence describes live coverage. Plans,
  runbooks, trackers, and `SECURITY.md` keep theirs too, because in those the retirement is the
  subject.

- Removed retired-module history from `map/ARCHITECTURE.md`. The document describes the current
  design, but 21 sentences recorded that a module had been retired or was not a compatibility
  surface. That belongs in this changelog, and the tests already enforce those absences
  directly, so the document was carrying the same fact a third time. Thirteen sentences went
  away and eight were rewritten in the present tense, because they also carried a live rule or
  a design reason: no direct two-way S3 agent runs, map ingestion owns no ScaleODM client, no
  macOS LaunchAgent or port-forward supervisor may run, and live-only spatial operations do not
  pretend the report-local backend supports them. The document is 20 lines shorter and every
  code reference in it now resolves.

- Routed every remaining inline `ThingsBoardSession` construction onto `probe_session()`.
  Eighteen seven-line literals across 13 test files became one call each, so the session class
  is now constructed in one place and a change to its fields lands in one file. The factory
  gained `token=None` for the three tests that wanted a headerless session, and a local
  `_session()` alias that forwarded to it with no arguments was inlined. Verified by evaluating
  each literal from the pre-adoption revision beside its replacement: every call builds an
  equal frozen session, and the same 82 tests pass.

- Removed a dangling row from the `tests/README.md` coverage table. It named
  `test_map_ingestion_s3_paths.py`, whose module and test went away when shared S3 URI handling
  was consolidated, so the row pointed a reader at a file that is not there. The table also now
  says that it indexes the principal suites rather than every file, because 316 of the 501 test
  files appear in it and a split family reads better from the notes below than from one row per
  part.

- Gave the last thinly documented shell scripts a usable header, and sharpened the `dashboard/`
  headers from the previous entry. Seven scripts over 40 lines carried three or fewer comment
  lines, and four carried none at all, including the 133-line map stack deploy that requires
  six pinned image digests. Each now records its purpose, usage, environment variables, side
  effects, and exit codes. No first-party shell script over 40 lines is left with three or
  fewer comments. No executable line changed across all 20 scripts, proved by comparing both
  revisions with comments and blank lines removed, and every script passes `bash -n` and
  shellcheck.

- Gave all 13 `dashboard/` shell scripts the repository's structured header. Each carried a
  single-line purpose comment, so an operator could not tell which environment variables,
  arguments, or exit codes a deploy script uses without reading it. Each now records its
  purpose, how to run it, the variables it reads, what it changes, and what each non-zero exit
  means. The remote deploy scripts name their SSH and credential variables, and
  `stage_from_backup.sh` records that `--replace` belongs only to an approved refresh. Header
  coverage across first-party shell scripts rises from 67 to 80 of 139. No executable line
  changed, proved by comparing both revisions with comments and blank lines removed, and every
  script still passes `bash -n` and shellcheck.

- Documented the shared test fixtures. Eighty-two module-level helpers across 46 test files now
  state what they build or record: the fake cursors and connections, the report and payload
  builders, the manifest loaders, and the block polygon fixtures. The rule applied was that a
  helper earns a docstring when more than one test uses it, or when it runs to eight lines or
  more. Function-local stubs and trivial context-manager methods were left alone, because a
  docstring there would restate the name. No logic changed in either pass, and the same 305
  tests pass. `tmp/document_tests.py` now takes a per-file mapping, so the same helper name can
  be documented differently in each suite.

- Closed the last of the test docstring gap. Fifty-one test functions across 17 files gain a
  summary, which brings every one of the 2,652 top-level test functions in the repository's 529
  test files to full coverage. Production code was already fully documented, so a failing check
  anywhere now names the contract that broke. No logic changed in any of the six passes:
  unparsing each touched file with docstrings stripped gives its pre-pass result.
  `tests/README.md` records the convention so new tests keep it.

- Documented the alert audit, upload watcher, and sensor contract tests. Thirty test functions
  across five suites now state which contract they protect: when an audit record is required
  before SMTP delivery, when the upload watcher refuses a truncated listing, which sentinel
  values the telemetry sanitizer drops, and which identity survives a replay. No logic changed,
  and the same 34 tests pass. 51 undocumented test functions remain across 17 files, none above
  five in one file.

- Documented the sensor pipeline tests. Twenty test functions across the Sage ChirpStack
  forwarder, the sensor ingestion repository, and the payload mismatch classifier now state
  which contract they protect. No logic changed, and the same 35 tests pass. 81 undocumented
  test functions remain across 22 files, none above six in one file.

- Documented the cluster monitor tests. Twenty-one test functions across the external cluster
  monitor, the IHV CronJob alerting rules, and the in-cluster production operations guard now
  state which contract they protect. The docstring pass now runs from one reusable
  `tmp/document_tests.py` and a JSON mapping, which fails if an entry matches no undocumented
  test or if a rendered line exceeds the line limit. No logic changed, and the same 21 tests
  pass. 101 undocumented test functions remain across 25 files.

- Documented the ThingsBoard and Kafka operations tests. Twenty-eight test functions across the
  native Kubernetes manifest suite, the Kafka topic durability suite, and the payload field
  reconciliation suite now state which contract they protect, scored 0.91 violations per 100
  words against the repository's 2.5 threshold. No logic changed: unparsing each file with
  docstrings stripped gives the pre-pass result, and the same 39 tests pass. 122 undocumented
  test functions remain across 28 files.

- Documented the ChirpStack local-archive test family. Production code already carried a
  docstring on every definition, but 44 test functions across nine archive suites did not, so a
  failure did not say which contract broke. Every test in the family's 13 files now states what
  it protects. No logic changed: unparsing each file with docstrings stripped gives the same
  result as before the pass, and the same 75 tests pass. 150 undocumented test functions remain
  across 31 files in other subsystems.

- Split the 503-line `tests/test_em500_co2_live_audit.py` by the audit each test protects: the
  status readback probe with its resume path, the RF-loss window with the DR2 extension audit,
  and local history integrity with its matching and resume rules. The largest of the three is
  194 lines. The fake ChirpStack client stayed with the status suite, the only one that uses
  it, so this split added no support module. All 15 definitions moved unchanged, proved by
  comparing unparsed ASTs, with the same 14 tests collected before and after.

- Split and documented the 515-line `tests/test_chirpstack_archive_watchdog.py`. Its 17 tests
  covered three owners at once, so the Compose-stack checks, the host and upload checks, and
  the watchdog command with its heartbeat and LaunchAgent contract each got their own suite.
  The watchdog configuration and the static command runner moved to
  `tests/support/chirpstack_watchdog_test_support.py`. Nine tests carried no docstring, and
  every definition now has one. The heartbeat test also dropped a redundant
  `__import__("json")` in favor of the module-scope import. Verified by stripping docstrings
  from both sides and comparing unparsed ASTs, with the same 24 tests collected before and
  after, including the eight parametrized data-check cases.

- Split and documented the 623-line `tests/k8s/test_prometheus_alert_email_bridge.py`. Its 16
  tests covered four owners at once, so the scoped Prometheus query and the deployed manifest
  each moved to their own suite and the bridge kept the transition, recovery, and outage
  coverage. The shared alert record became one documented `firing_alert()` fixture in
  `tests/support/prometheus_alert_test_support.py`. The suite had 23 undocumented definitions,
  including 13 of its 16 tests, and every definition now carries a docstring. Verified by
  stripping docstrings from both sides and comparing unparsed ASTs: all 19 top-level
  definitions keep identical logic, with 16 tests collected before and after.

- Split the 672-line `tests/test_json_helpers.py` along the line between what
  `common.io.json_helpers` does and who uses it. Decoding, file persistence, and report
  emission each became their own behavior suite. The 11 repository adoption manifests and their
  13 consumer tests moved to `tests/sensors/test_json_helper_adoption.py`, where one
  `repository_sources()` reader replaced the repository-root lookup and read loop that was
  written out 11 times, and `MAP_OBJECT_REPORT_READERS` gained full repository-relative paths
  so every manifest reads the same way. The behavior tests are byte-identical to the pre-split
  revision and every adoption assertion is unchanged, both proved by comparing unparsed ASTs.
  The same 36 tests are collected before and after.

- Split the 706-line `tests/test_dashboard_probe_thingsboard.py`, which became the largest
  first-party file after the InfluxDB split, into four per-owner suites covering REST transport
  and login, the dashboard-read client, inventory collection, and the command surface. The
  largest of them is 235 lines. The five identical `ThingsBoardSession` literals now call the
  new `probe_session()` factory in `tests/support/thingsboard_test_support.py`, which takes
  base URL, token, and auth mode as keyword arguments so the remaining 18 inline constructions
  can adopt it later. All 14 tests moved with no other change, proved by comparing unparsed
  ASTs against the pre-split revision. No first-party test file is above 700 lines now.

- Split the 724-line `tests/test_dashboard_probe_influxdb.py`, the largest first-party file in
  the repository, into five per-owner suites covering transport and auth, operator read-token
  rotation, Flux queries, bucket inventory, and variables. The largest of them is 196 lines.
  The canonical authenticated request context and the urllib response shape moved to
  `tests/support/dashboard_probe_influxdb_support.py`. All 23 definitions moved unchanged,
  proved by comparing unparsed ASTs against the pre-split revision, and the same 21 tests are
  collected before and after.

- Separated the audit acceptance rule from its retry policy. `record_delivery` was the last
  first-party function above thirty code lines at four levels of nesting. It drops to 24 code
  lines at two levels. The new `_send_audit_record` owns one attempt and its accepted status,
  and it records why the retry loop around it is safe. The record is idempotent, so a retry
  after an ambiguous failure cannot create a second delivery entry. No first-party function
  above thirty code lines now runs deeper than three levels. Outcomes, attempt counts, and
  sleep counts stay identical on 21 response sequences. The module is embedded in the
  failure-logging ConfigMap, so that manifest was regenerated.

- Separated the two modes in `apply_publish_report`. Its loop branched on the catalog-only flag
  every iteration, so both modes read as one body and the missing-record skip appeared twice.
  The body drops from 46 code lines to 25. The new `_retain_catalog_only` records that the
  dataset keeps its processing state, so the audit event is the only evidence the run
  considered it. The new `_publish_selected` records that a dataset the catalog no longer holds
  is skipped while every other transition failure propagates, which lets an orchestration layer
  stop the run. Reports and store calls stay identical on 96 combinations.

- Decomposed `assign_folder_media_set`. Its sampling loop did two different things depending on
  whether a sidecar was found, so neither path read on its own. It drops from 58 code lines to
  27, and the two paths now end the function separately. The new
  `_sampled_metadata_assignments` records why only a sample is read. Reading every file in a
  large folder set costs far more than the sample. The new `_improves_sidecar` names the
  replacement rule. A read that resolved a block, or that found any GPS points, beats the
  sidecar's interpolated value, and a read that found neither does not. Assignments, file
  reads, and the progress sequence stay identical on 96 combinations.

- Decomposed `apply_numeric_history`, the longest first-party function body left. It drops from
  59 code lines to 34. The new `_delete_measurements` records why both replicas are cleared
  before anything is written. A reload that stops part way must never leave a primary and a
  standby that disagree about which rows exist. It also records why the stop bound moves one
  millisecond past the window end, which is that the delete range excludes its end while the
  rebuilt window does not. The new `_delete_from_replica` records why it prints on both sides
  of the request. An operator watching a long destructive run can then tell a slow delete from
  a stalled one. Results and request order stay identical on 32 generated applies.

- Decomposed `parse_topic_descriptions`, the longest first-party function body left. It drops
  from 71 code lines to 11. The new `_scanned_descriptions` records why one pass collects both
  row kinds. They interleave, and a topic name joins them. The new
  `_require_matching_inventories` records why a mismatch is fatal. A partition row with no
  header, or a config inventory over a different topic set, means the two commands saw
  different state. Planning from that would read one topic's durability from another topic's
  numbers. The new `_topic_state` records that a separately captured config inventory outranks
  the described minimum ISR. A dynamic override does not always reach the describe output.
  Records stay identical on 35 generated descriptions.

- Brought `audit_sensor_store_parity` onto the shared ThingsBoard source index. The earlier
  consolidation found its callers by their shared failure message, and this audit reports a
  missing source instead of raising, so it kept a private index and its own `f_cnt` lookup.
  `ThingsBoardSourceIndex` now has both forms. Its `find` reports a miss, which an audit needs,
  because a device with no source is a finding rather than a reason to stop. Its `match` still
  requires one, which a reconciler needs, because it is about to read or write against that
  source. The audit loses 11 lines, and the boundary test now covers it, so the module cannot
  drift back to a private index.

- Decomposed `read_thingsboard_payload_values`, the longest first-party function body left. It
  drops from 76 code lines to 17. A forty-line canonical-encoding statement sat inside a cursor
  block, between the key lookup and the row collection. Neither the encoding rules nor the
  surrounding reads read well alone. The statement is now the `_CANONICAL_VALUE_STATEMENT`
  constant. The new `_selected_payload_key_ids` records why the dictionary comes first.
  ThingsBoard stores several raw key names under one canonical report key. The new
  `_collected_payload_values` records why it skips a null value. The statement returns null for
  a telemetry row that carries no value column at all. The query text matches apart from
  indentation, at 185 tokens on both sides, and the parameters stay equivalent.

- Decomposed `main` in the MCP chunk command, the longest first-party function body left. It
  drops from 77 code lines to 19. The new `_pages_by_source` records why a document is grouped
  before chunking, which is that chunks overlap across page boundaries. The new
  `_document_chunks` records why the pages are sorted first, which is that out-of-order pages
  would splice unrelated text through that same overlap. It also records that the first page
  supplies the document metadata, that a document with no recorded title falls back to one
  derived from its path, and that a source file that is gone reports no modification time
  rather than failing the run. The new `_parse_args` owns the options. Output records and the
  printed counts are unchanged on eight generated page sets.

- Extracted the Job branch of `status_details` in the cluster audit. It was the last
  first-party function at four levels of nesting, and only that one branch was deep. The new
  `_job_details` names the rule. A finished Job records its outcome as a condition, so the most
  recent true one is the answer. A Job still running has no true condition, so its pod counts
  describe it instead. A condition with no type is skipped, because it names no outcome. No
  first-party function now runs deeper than three levels. Details text is unchanged on 192
  generated resources, covering every kind, an unset condition list, a condition list that is
  not a list, a true condition with no type, and a false condition.

- Decomposed `_request_transcript`, the deepest first-party function left. It drops from 42
  code lines at four levels of nesting to 16 at two. The new `_transcript_or_retry_reason`
  names what the three status classes mean. A client error is the service refusing this
  recording, so the job fails immediately and never retries. A server error is usually a model
  still loading, so it becomes a retry reason. A success must still carry text, because a
  response without it cannot be stored. The new `_post_media` owns the request itself. Outcomes
  and request counts are unchanged on all 81 two-step response sequences, covering every status
  class, a body that is not JSON, a body with no text, a non-text transcript, and a transport
  failure.

- Shared the season backfill command-line options. The repository's own maintainability audit
  reported the two `_parse_args` functions in `backfill_block_gdd` and
  `backfill_ksts_daily_summary_gaps` at 0.878 similarity. Both were written earlier in this
  maintenance pass, so the audit caught a regression this pass introduced.
  `sensors.thingsboard.gdd_cli_dates` now owns `add_credentials_argument`,
  `add_season_window_arguments`, and `validate_season_window`. The credential option stays
  separate from the season options, so a command can place its own source-file options between
  them and keep its help output in its own order. Both commands print the same usage as before.
  The shared guard records why it exists. A day still in progress would publish a partial
  curve, and an apply with no report destination would mutate telemetry with nothing recording
  the change. The audit now reports one similarity candidate, which predates this pass.

- Closed the last forty-one production docstring gaps, across seventeen modules in `dashboard`,
  `scripts`, `map/field_capture`, `storage`, and `GIS`. No first-party definition outside the
  test suite is now undocumented. The new text records the reasons the code does not state. An
  archive reading outside its physical range is a station fault rather than weather. The
  external cluster monitor turns a raised check into a failing result, because an unreachable
  cluster is exactly what it exists to alert on. An upload name is reduced to its final
  component so it cannot direct a write outside its prefix. The archive deadman retries a
  server error but reports a rejected token immediately. The speech service loads its model
  before it reports ready, which keeps a cold start out of request latency. Two of the
  documented helpers are embedded byte-for-byte in the failure-logging ConfigMap, so that
  manifest was regenerated. The diff adds only documentation lines.

- Documented the `yolo` and `sage` modules, which closes every docstring gap in both.
  Thirty-four definitions had no docstring. Both model shims now record why they load lazily.
  The container becomes ready without waiting for a model the first request may never need.
  Both also record why the readiness flag is checked twice. A second caller already waiting on
  the lock must not load the model again. The YOLO26 shim records why a checkpoint without
  provenance is refused. The deployment must be able to say which training run produced the
  weights it serves. The Sage forwarder records why its MQTT session is durable and its
  acknowledgements manual. An uplink it has not published yet is redelivered rather than lost.
  It also records why an invalid uplink is discarded rather than redelivered, which is that
  redelivering it would stall the queue forever.

- Decomposed the two deepest first-party functions left, both in `mcp/src/ihv`. The function
  `upsert_embedded_chunks` drops from 58 lines at four levels of nesting to 20 at two. The new
  `_prepare_collection` creates the collection lazily and records why. Only the first embedded
  batch reveals the vector size. It also clears the document's prior points in that same step.
  A re-index then replaces a document rather than adding a second copy. The new `_batch_points`
  owns one batch. The function `refresh_bm25_index` drops from 52 lines at four levels to 20 at
  one. The new `_scrolled_docs` owns the paged scroll. It requests only the three payload
  fields BM25 needs, and no vectors. A full refresh therefore skips embeddings it will not use.

- Documented the `ingestion` modules. That closes every docstring gap in the package.
  Thirty-six definitions had no docstring. The spatial helpers now record the rules a reader
  cannot infer. A flight starts and ends at the home point, so those points describe transit
  rather than surveyed ground. Consecutive captures sit metres apart, so a much larger step
  means the aircraft moved between areas. Only the ends of a track are trimmed, and only while
  more than one segment remains. A field block beats a route boundary at equal coverage,
  because a block is the unit the vineyard is managed by. The lineage helpers record what
  separates an intentional split from a true duplicate, which is a marker written beside the
  files. They also record why an inventory comparison excludes those markers, which is that the
  tooling writes them. The diff adds only documentation lines. Mypy is unchanged.

- Documented the rest of `sensors/chirpstack`, which closes every docstring gap in the package.
  Twenty-seven definitions had no docstring, including the whole `_ProfileManager` protocol and
  every sensor-telemetry sanitizer. The sanitizer docs now name the sentinel each one removes
  and why it matters. A fixed 7.2 volt SDI-12 reading is a placeholder that reads downstream as
  a healthy battery, a 327.6 degree Dragino reading is a disconnected probe, and the TEROS-22
  and EM500 faults arrive as in-range numbers. The job settings record their own safety
  reasons. A secret is preferred from a file because that is what a Kubernetes mount provides,
  a planning run connects read-only so a coding mistake cannot write during a preview, and the
  approved report digest is configured separately so a report replaced after review cannot
  drive a mutation. Only documentation lines changed, apart from five protocol stubs whose
  `...` body became a docstring, and Mypy is unchanged at 58 errors.

- Decomposed `_apply_postgres_payload_repairs`, the deepest first-party function left. It drops
  from 59 lines at four levels of nesting to 27 at three. A thirty-line statement sat inside
  two context managers and a batching loop, so neither the query nor the batching read on its
  own. The statement is now the `_REPAIR_STATEMENT` constant, and the new `_apply_repair_batch`
  owns one batch. It records why a short result is a failure. The statement skips a row whose
  object already carries the key, so it can never overwrite a decoded value, and a short result
  therefore means the source moved since the plan was made. The helpers `_validated_scalar` and
  `_plan_selected_repairs` gained the docstrings they lacked. The query text is unchanged apart
  from indentation, and the existing tests for the applier and its concurrency guard pass
  unchanged.

- Documented the `sensors/chirpstack/local_archive` package. Thirty-one definitions across
  eleven modules had no docstring. The new text records the reasons behind the safety choices,
  which the code alone does not state. The MQTT message handler withholds the acknowledgement
  on failure, so the broker redelivers an uplink the archive never stored. The connect handler
  logs a refused connection rather than raising, because the client retries on its own. The
  watchdog treats an unreadable state file as no state, because it must keep checking. The
  restart check carries container IDs beside the counts, because a replaced container resets
  its count. The config editor works on text so operator comments survive. The stability clock
  restarts on an unusable or future timestamp, so a bad prior report cannot confirm an orphan
  early. The diff adds only documentation lines, and Mypy is unchanged at six errors.

- Documented the `ingestion/sensors` package. Thirty-three definitions across six modules had
  no docstring, including every FastAPI route handler. The route docs now state each route's
  status codes and why they exist. The preflight route answers because ChirpStack refuses to
  save an integration whose endpoint does not answer. The heartbeat read validates the stored
  payload again, so a heartbeat written before a contract change cannot report as healthy. The
  parsing helpers record the rules a reader cannot infer. A boolean is rejected in a numeric
  field because it means the producer sent the wrong field, a DevEUI is lowercased because the
  two stores disagree on case, and `_HistoricalUplink` exists because Influx returns one row
  per field. The diff adds only documentation lines, and Mypy is unchanged at its six
  pre-existing errors.

- Decomposed the KSTS daily-summary gap backfill, which held the longest and one of the deepest
  first-party functions left. `main` drops from 91 lines at three levels of nesting to 32 at
  one, and `_readback_mismatches` drops from 47 lines at four levels to 40 at two. The new
  `_value_matches` names the comparison rule. A provenance string must match exactly, and a
  temperature is compared as a float, because ThingsBoard returns a numeric reading as a
  string. The new `_parse_args`, `_known_ksts_dates`, `_gap_report`, and `_apply_gap_records`
  own the remaining four jobs. The module had no test of its own, so
  `tests/sensors/test_ksts_daily_summary_gap_command.py` adds seven. Mismatch lists are
  unchanged on 258 generated readbacks compared against the pre-refactor implementation.

- Decomposed `synchronize` in the HTTP integration sync, the longest first-party function left.
  It drops from 92 lines at three levels of nesting to 40 at one. The new `_apply_integrations`
  owns the create-or-replace mutation, the verification, and the rollback. It records why every
  mutation is remembered before verification runs, which is so any failure can put each
  application back exactly as it was. The integration-kind projection was written twice and the
  non-HTTP projection twice more. Both are now single owners, and `_non_http_kinds` records why
  it exists. This command owns only the HTTP integration, so every other kind an application
  carries must survive the apply untouched. Results and mutation calls are unchanged across 65
  combinations of application set, apply mode, kind drift, verification failure, and preflight
  status.

- Decomposed `prepare_profiles`, the longest first-party function left. It drops from 101 lines
  at three levels of nesting to 33 at one. The new `_plan_profile` owns the per-profile
  preflight. It records why both guards exist. An unexpected device means the change would
  reach a device nobody approved, and a pending downlink means a device would receive a command
  built by the decoder being replaced. The new `_write_original_snapshot` records that the
  snapshot is the only copy of the replaced decoders that survives the process. The new
  `_apply_hardened_profiles` records why the updates run before the read-back proof, which is
  so a decoder that did not persist is caught while every update is still reversible. The
  `_sha256` helper gained a docstring. Five guards had no direct test, so five were added for
  an unexpected device, a pending downlink, a missing snapshot path, an existing snapshot, and
  a plan-only run.

- Decomposed `backfill_window`, the longest first-party function left. It drops from 106 lines
  at three levels of nesting to 46 at two. The new `_existing_window` owns the reuse decision.
  It records why an empty prior window needs no source count. Window writes are atomic, so an
  empty window proves nothing landed. The new `_read_verified_window` owns the read. It
  compares the read against the earlier count. A window that changed between the two queries
  must not reach storage at the wrong size. The new `_persist_verified_window` owns the write
  and its recount. The reuse proof is now a `reusable_count` field, not a separate flag. That
  change also removed the unreachable `source_count is None` guard. A sweep over all 324
  combinations gives the same outcomes and the same repository calls. The combinations cover
  source count, read size, stored counts, refresh mode, and dry run.

- Decomposed `main` in the block GDD backfill, the longest first-party function left. It drops
  from 108 lines at three levels of nesting to 62 at one. The triad that records a failure
  reason, persists the report, and raises appeared four times and is now the single `_fail`,
  which records why the order matters. The report is written before the error propagates, so an
  operator reading the report file learns the reason without recovering the command output. The
  new `_parse_args`, `_write_plan_records`, and `_verify_written_plan` own the remaining three
  jobs. No test reached the command before, so `tests/sensors/test_block_gdd_command.py` adds
  six for failure persistence, a plan-only failure with no report path, per-device write
  progress, a stopped write, an exact readback, and a bounded mismatch report.

- Decomposed `execute_fleet_backfill`, the longest first-party function left. It drops from 112
  lines at three levels of nesting to 62 at one, and now reads as plan, apply, report. The new
  `_plan_backfill` holds every read that needs the open ThingsBoard connection, and records why
  they are grouped, which is so the caller can close that connection before a long Influx
  write. The new `_selected_targets` records that an unknown device name fails rather than
  silently backfilling a smaller fleet. The new `_apply_planned_points` records why the
  post-write audit exists, which is so a partially accepted write can never be reported as a
  complete backfill. `ChirpStackTarget` is imported through `fleet_backfill_sources`, because
  the existing boundary test keeps this module off `fleet_backfill_packets`. The telemetry-key
  read keeps its original position before the two Influx reads.

- Decomposed `audit_nextcloud_temp_files`, the longest first-party function left. It drops from
  119 lines at three levels of nesting to 48 at one. Seven loose accumulators became one
  `_TempFileScan`. The new `_scan_temporary_files` records the two-stage orphan rule. A chunk
  must first pass the age threshold, and it must then stay the same size and modification time
  for the confirmation period, which keeps a slow but live transfer out of the report. The new
  `_temporary_files` yields the chunks, and `_candidate_record` builds one record and records
  that the stability clock restarts whenever the size or modification time changed. Output is
  unchanged on 404 generated trees compared against the pre-refactor implementation, including
  every argument-validation path.

- Decomposed `classify_sensor_store_payload_mismatches`, the longest first-party function left.
  It drops from 132 lines at three levels of nesting to 40 at two. It now reads as preflight,
  per-device classification, report. The new `_reported_mismatches` yields only the devices
  parity actually flagged. The new `_matched_frames` holds the drift guard and records why it
  exists. A classification explains a reported mismatch against the current rows, so a drifted
  frame means the report no longer describes the sources. The new `_classify_device` and
  `_classification_report` own the remaining two jobs. The helper `_mismatch_keys` gained the
  docstring it lacked. No test reached the orchestrator before, so six now cover the parity
  guard, a drifted device, an unmatched device selection, the report totals, a device with
  nothing to explain, and a malformed mismatch list. Output is unchanged on 1,500 generated
  runs compared against the pre-refactor implementation.

- Gave the ThingsBoard source lookup one owner. Five sensor-store reconcilers each built the
  same DevEUI and name indexes from `read_thingsboard_devices`, and each repeated the same
  `ThingsBoard source is missing for` failure. Four also repeated the `f_cnt` key-dictionary
  read and its failure. The new `sensors.chirpstack.sensor_store_sources` holds both.
  `ThingsBoardSourceIndex.match` records why DevEUI is tried before the name, which is that a
  device can be renamed in ThingsBoard without its DevEUI attribute changing, and the name is
  the fallback for a device whose DevEUI was never recorded. `frame_counter_key_id` records
  that the frame reads join on the numeric key ID rather than the key name. The five callers
  lose 86 lines between them. The query text and both failure messages are unchanged, so no
  existing test fake needed a new query shape. Six tests cover the new owner, and one checks
  that no reconciler still builds a private index.

- Decomposed `reconcile_postgres_payload_fields`, the longest first-party function left. It
  drops from 150 lines at three levels of nesting to 68 at two, and now reads as preflight,
  per-device planning, report, write. `_ThingsBoardSources` replaces two loose device indexes
  and the frame-counter key, and its `match` records that DevEUI is tried first because a
  device can be renamed. `_plan_device` and `_key_records` own the two planning levels, and
  `_plan_device` records why two keys at one sink timestamp become one record.
  `_write_planned_records` owns the retrying write phase and records that the report is updated
  as batches land, so a stopped run still says what was written. The orchestrator had no direct
  coverage, and its six existing tests all cover helpers.
  `tests/sensors/test_reconcile_postgres_payload_orchestration.py` adds nine tests for the
  parity guard, both malformed-report rejections, the missing frame-counter key, a missing
  device source, timestamp merging, skipped non-scalar keys, a full apply, and a stopped write.
  One of those tests pins a contract the refactor nearly broke: device entries are checked as
  they are reached, so a device failure earlier in the report still surfaces before a malformed
  entry later in it.

- Decomposed the batched S3 embedded-GPS loader. `load_s3_embedded_gps_metadata_batch` drops
  from 59 lines at four levels of nesting to 24 at three. It was the deepest first-party
  function left, and its docstring now records the two-pass strategy. An image is tried from a
  header range first, and a video, a refused range request, and a header that carried no GPS
  all fall back to a full download. The new `_staged_header_ranges` and `_staged_full_objects`
  own the two download passes, and `_extract_batch` replaces the two copies of the extract and
  default-lookup step. The empty-metadata literal appeared six times in the module and is now
  the single `_empty_gps_metadata`. Results and download order are unchanged on 1,500 generated
  batches compared against the pre-refactor implementation.

- Decomposed the sorter KMZ placemark extractor. `extract_kmz_placemarks` drops from 63 lines
  at four levels of nesting to 20 at two. It was the deepest first-party function left. The new
  `_placemark_name_and_size` records why the largest coordinate list decides the geometry, and
  why tags are matched by suffix. The new `_unique_file_stem` records that sanitizing the name
  is what keeps a placemark from directing the write outside the output directory. The
  three-point polygon minimum is now the named `MINIMUM_POLYGON_POINTS`. One happy-path test
  covered the whole function, so `tests/ingestion/test_sorter_kmz_source.py` adds six direct
  tests for first-name selection, a nameless placemark, sanitizing and numbering, the polygon
  minimum, repeated names, and an archive with nothing usable. Output is unchanged on 2,625
  generated archives compared against the pre-refactor implementation, comparing the written
  KML bytes.

- Decomposed and documented the sorted-media set-relation rows. `_relation_rows` drops from 76
  lines at four levels of nesting to 28 at two. It was the deepest first-party function left,
  and one walk emitted two unrelated row kinds. The new `_combination_rows` yields the lineage
  markers a combination still needs, and records that more than one candidate can plan the same
  marker, which is why the identity set is shared across the whole report. The new
  `_duplicate_row` builds a set's duplicate-tracking row. Two patterns that repeated inside the
  walk now have one owner each: `_mappings` skips report entries that are not mappings, and
  `_sorted_paths` projects an optional path list. Every function in the module now has a
  docstring, where five private helpers had none. Output is unchanged on 3,003 generated
  reports compared against the pre-refactor implementation, including degenerate and
  wrong-typed report shapes.

- Decomposed the two Dragino numeric-artifact writers, which were the deepest first-party
  functions left. `_write_target_part` drops from 71 lines at four levels of nesting to 54 at
  three, and the row grouping it held inline is now `_timestamp_packets`. That generator
  records why a changed timestamp closes a packet, and it removed the duplicate flush call at
  the end of the stream. `assemble_numeric_artifact` drops from 64 lines at four levels to 53
  at two. `_write_parts` owns the concurrent workers and `_join_parts` owns the ordered
  concatenation, which records that the artifact bytes never depend on which worker finished
  first. The submitted futures were tracked in a dictionary whose target values nothing read,
  so they are now a list. A `_ByteSink` protocol replaces the `BinaryIO` annotation that did
  not describe the `gzip.GzipFile` destination, which removes the module's only Mypy error.

- Decomposed the S3 operation-lock acquisition. `acquire_operation_lock` drops from 84 lines at
  four levels of nesting to 61 at one. `_wait_for_turn` owns the polling loop and now records
  why the settle delay exists, which is so two callers that publish at nearly the same moment
  still agree on which server timestamp came first. `_live_candidates` owns expiry pruning and
  queue ordering, and records that a dead holder blocks the queue only until its lease runs
  out, and that a candidate with no token is skipped rather than deleted. `_new_lease`,
  `_leads_queue`, and `_queue_timeout` name the remaining steps. The release-on-failure
  boundary still covers every path that can fail after the candidate is published. The ten
  existing lock tests, which cover expiry removal, queue ordering, timeout, and release, pass
  unchanged.

- Gave the ChirpStack device-event stream a real type, and decomposed the Milesight rollout
  capture. `ChirpStackClient.stream_device_events` returned `object`, so four modules
  suppressed the resulting iteration and cancel errors. Mypy rejected those suppressions as
  unused while still reporting the underlying errors, so each site carried two errors instead
  of none. A `DeviceEventStream` protocol now states what a caller needs, which is iteration
  and cancellation. Across the five affected modules Mypy drops from 25 errors to 9, and the
  remainder are the missing `grpc` stubs tracked by the open baseline task. Seven
  `type: ignore` comments are gone, and none were added. `apply_feature_to_device` drops from
  89 lines at four levels of nesting to 57 at one. `_CaptureState` replaces the three flags and
  the partly-built report, so the report is now one literal with its original key order.
  `_capture_receipt` owns the stream lifetime and the deadline boundary, and `_record_event`
  owns the per-event rules. Four behaviors gained direct tests: the pending-downlink refusal, a
  fresh rejoin without a feature echo, an expired deadline, and a failure that is not the
  deadline. Each new test also checks that the stream is cancelled.

- Decomposed the primary-device replay command. `main` drops from 89 lines at four levels of
  nesting to 13 at one, and now reads as parse, validate, replay, report. `_ReplaySettings`
  replaces eight values threaded through one body, `_parse_args` and `_replay_settings` split
  parsing from validation, `_day_windows` names the one-day read bucketing, `_LineBatch` owns
  the batch flush rule, and `_counts_by_prefix` replaces the two copies of the report
  projection. One deliberate behavior change: a dry run no longer buffers the lines it will
  never write. It still renders every row, so an unsupported field type or a non-finite float
  still fails before any write. The buffer previously grew with the replay window and nothing
  read it. Five behaviors gained direct tests: day bucketing with a short final window,
  validation order and each rejection, batch flushing with a remainder, the dry-run buffer, and
  the report projection.

- Gave the InfluxDB bucket write one owner. Four modules built the `/api/v2/write` URL from a
  stripped base URL and an encoded org, bucket, and precision. Three of them then repeated the
  same accepted-status check, which raises on any status other than 204 and truncates the
  rejection body to 500 characters. `sensors.influxdb.write_transport` now owns both.
  `bucket_write_endpoint` builds the URL, and `write_bucket_lines` adds the nanosecond write
  and its accepted-status policy. The numeric-history mutation, fleet backfill, and
  primary-device replay call `write_bucket_lines`. The PurpleAir collector calls only
  `bucket_write_endpoint`, because it accepts every status below 400, and folding that into the
  shared writer would have turned a policy owner into a settings bundle. The ATMOS-41 backfill
  and the integration token probe keep their own calls, because they write to a ChirpStack
  integration endpoint rather than to a base URL. Two rejection messages gained the word
  `HTTP`, which makes all three read alike. The transport boundary test now checks that no
  bucket writer rebuilds the endpoint, and `bucket_write_endpoint` and `write_bucket_lines`
  have direct tests for the URL shape, the accepted status, and the truncated rejection body.

- Gave each maintainability analysis its own owner. `analyze_python_files` drops from 107 lines
  at four levels of nesting to 41 at none, and now reads as the four analyses it runs.
  `_parse_modules` keeps unreadable files out of the analysis, `_duplicate_groups` groups
  shared bodies, `_similar_pairs` and `_similarity_score` hold the same-name comparison, and
  `_module_metrics`, `_importers_by_module`, and `_imported_module_names` hold import fan-in.
  Each new helper records the reason for its threshold. A single-statement body is not
  duplication, a body under 120 characters matches on shape alone, and an import of `a.b.c`
  counts toward its parent packages. Verified by running the audit over the whole repository
  before and after. Every finding about the other 3,840 functions is byte-identical, and the
  only differences are the analyzer measuring itself.

- Gave the KMZ archive staging its own owner. `rewrite_kmz_doc` drops from 53 lines at five
  levels of nesting to 39 at two. `_stage_rewritten_archive` holds the reason the staging
  exists: it writes beside the destination so the final move stays on one filesystem, and it
  removes the staged file when the write fails, which lets one command name the same archive as
  both input and output. `_copy_archive_entries` owns the per-entry copy. Removed the
  `temp_path is None` guard and its `RuntimeError`. Reaching that line always means the staged
  path was assigned, so the branch could not run. `rewrite_kmz_doc` now documents the
  `ValueError` it raises. Four behaviors gained direct tests: a missing document, an in-place
  rewrite, a copy with no entry predicate, and a failed write that leaves neither a staged file
  nor an output archive.

- Gave the frame-matching search its own owner. `match_frame_identities` drops from 55 lines at
  five levels of nesting to 50 at two, and its docstring now records the arguments, the return
  shape, and the tolerance guard. `_nearest_unused_candidate` holds the rule that makes the
  match safe after a counter reset. It walks outward from the sorted insertion point, stops at
  the first ring with nothing inside the tolerance, and passes over an in-tolerance frame
  another source already claimed. `_ring` owns the two-sided step, and `_candidates_by_counter`
  owns the grouped candidate lists. A `_Candidate` named tuple replaces three-element tuples
  read by position. Four rules now have direct tests: the equal-distance tie goes to the
  earlier frame, the walk passes a claimed frame to reach a free one, the tolerance boundary is
  inclusive, and unclaimed candidates keep their input order. Output is unchanged on 6,324
  generated cases compared against the pre-refactor implementation.

- Decomposed `classify_matched_payload_values`, the deepest first-party function in the
  repository. It drops from 132 lines at five levels of nesting to 54 lines at none. No helper
  is deeper than two levels. The six loose counters became one `_MatchedFrameTally`.
  `_frame_outcome` names how the two stores compare for one packet pair. `_has_scalar` states
  the non-scalar value rule once instead of twice inline. `_classifications` and
  `_repair_decision` own the two report policies. Five behaviors were reachable only through
  the whole function and now have direct tests. They are bidirectional scalar gaps, ambiguous
  duplicate frame alignment, a ThingsBoard-only non-scalar value, the bounded sample list, and
  a paired frame that neither store holds. Output is unchanged on 4,081 generated cases
  compared against the pre-refactor implementation. The comparison includes an exhaustive
  single-pair value sweep.

- Split the failure-alert test suite by owner. `tests/test_send_k8s_failure_alert.py` was 822
  lines, the largest first-party file in the repository, and it covered the structured
  transition boundary, the package and ConfigMap runtime contract, per-module ownership
  boundaries, and end-to-end command delivery at once. All 20 tests move into
  `test_send_k8s_failure_alert_transitions.py` (296 lines), `_contracts.py` (139),
  `_packaging.py` (92), and `_command.py` (308). The audited SMTP environment now belongs to
  `tests/support/k8s_failure_alert_test_support.py` beside the in-memory state store. Verified
  by comparing unparsed ASTs against the pre-split revision: 20 collected tests before and
  after. One deliberate edit -- the private `_set_required_smtp_env` helper became the public
  `set_required_smtp_env`, with a typed `monkeypatch` parameter and a documented contract.
