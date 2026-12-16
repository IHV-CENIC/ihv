# IHV - TODO Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Pending

### Urgent

- [x] Stop the Mac watchdog's Nextcloud check from alerting about every 20 minutes. From 13:56
      UTC on December 14, the check `nextcloud-temp-files` fails on six orphaned Nextcloud
      chunks (6 GiB) in `IHV-UPLOAD/_unsorted`. They are from four DJI video uploads in March
      and June that never completed. The old runner on `/usr/bin/python3` read zero files with
      the same code, and the audit walk drops read errors, so the chunks stayed hidden until
      the runner moved to `upload-venv` on December 14. Each bisync run defers the audit and
      reports `ok`, so each later audit sends a new failure, and the cluster dead-man repeats
      it. [Finding](tmp/tasks/dev/pass6-followups-1213/mac/watchdog-nextcloud-1214.txt) The six
      chunks moved to a holding folder on December 15, and the audit at 07:59 UTC found no
      orphaned chunk. That audit found 11 more chunk files. The audit at 13:59 UTC confirmed
      them, so the check fails again. The 11 files moved to the holding folder at 17:22 UTC.
      Done December 15: the audit at 19:59 UTC found no orphaned chunk, and the check passes
      from 20:01 UTC. [Chunks](tmp/tasks/storage/no-media-loss-1214/chunks/README.md)
  - [x] Decide what to do with the six chunks. On December 15 we chose to hold them, copy them
        to S3, and rebuild the March 25 video in the cluster. They are in
        `IHV-UPLOAD-HOLD/chunks/20261215T070137Z/` on both drives and in
        `_recovery/nextcloud-chunks/` in S3. The rebuilt video has the first 6:00.66 minutes,
        10,809 of 12,614 frames, and decodes with no error.
        [Rebuild](tmp/tasks/storage/no-media-loss-1214/chunks/README.md#rebuild-of-the-march-25-video)
  - [x] Decide where the rebuilt March 25 video goes. On December 15 we put it next to its
        `.SRT` in S3 as
        `IHV_UPLOAD/_unsorted/M3M/DJI_202603251254_002/DJI_20260325125705_0001_D_point0.rebuilt.MP4`.
        A full download matched the SHA-1 of the rebuild.
        [Placement](tmp/tasks/storage/no-media-loss-1214/chunks/README.md#placement-of-the-rebuilt-video)
  - [x] Decide what to do with the 11 chunk files from the three-tree audit. Ten are chunk 0 of
        five `.lrv` previews, on both drives, and their `.insv` originals are in S3. One is the
        first 1 GiB of the lost August 18 glasses video, and S3 holds a copy from 10:59 UTC on
        December 15. On December 15 we held all 11 in
        `IHV-UPLOAD-HOLD/chunks/20261215T172120Z/` on their own drives, with no change to size
        or SHA-1.
        [Files](tmp/tasks/storage/no-media-loss-1214/chunks/README.md#eleven-more-chunk-files)
  - [x] Decide whether to rebuild the start of the three June videos from their chunk 0. On
        December 15 a cluster Job rebuilt the first 139.8 seconds of each, 4,191 or 4,192
        frames, with no decode error. A full June 26 `F` reference passed the round trip first.
        [June](tmp/tasks/storage/no-media-loss-1214/chunks/README.md#june-chunks)
  - [x] Decide where the three rebuilt June videos go. On December 15 we put each in its flight
        folder in S3 `IHV_UPLOAD/_unsorted/M3M/`, with `.rebuilt` in the name. A full download
        of each matched the SHA-1 from the Job.
        [June](tmp/tasks/storage/no-media-loss-1214/chunks/README.md#june-chunks)
  - [x] Decide whether to remove the noncurrent S3 versions of the deleted `rebuilt/` and
        `rebuilt-3/` outputs, about 3.16 GB. On December 15 we chose to keep them.

<!-- working-on: Stop media loss on the Mac Studio -->

- [/] Stop media loss on the Mac Studio. Each lost original existed only in a two-way sync
  folder, and S3 never held it. We approved phases 1 and 2 on December 14: land new media in S3
  within 15 minutes, check every Mac Studio tree, and stop every sync and cleanup tool from
  deleting or replacing media. [Plan](tmp/tasks/storage/no-media-loss-1214/README.md)
  - [x] Land new media from both `IHV-UPLOAD` trees in S3 within 15 minutes, with a ledger, a
        state file, and a watchdog check. The agent runs on the Mac since 19:30 UTC on December
        14, and the `media-landing` check since 22:55 UTC.
        [Agent](tmp/tasks/storage/no-media-loss-1214/mac/landing-deploy.log),
        [check](tmp/tasks/storage/no-media-loss-1214/mac/watchdog-deploy.log)
  - [x] Check every Mac Studio tree: Nextcloud chunks on the NVMe and external drives, sidecars
        without media, media in a Trash, and new files in the holding folders. All four checks
        run on the Mac since 02:43 UTC on December 15, and launchd can list `~/.Trash`. The
        first three-tree walk at 07:59 UTC found only the 11 rows of
        [the findings doc](storage/recovery/media-sidecar-findings.md).
        [Deploy](tmp/tasks/storage/no-media-loss-1214/mac/sidecars-deploy.log)
  - [x] Make the pre-upload reconciler move verified duplicates into a holding folder. The code
        holds them in `IHV-UPLOAD-HOLD/reconcile/<run stamp>/` and never deletes. On the Mac
        since 18:43 UTC on December 14.
        [Deploy](tmp/tasks/storage/no-media-loss-1214/mac/holds-deploy.log)
  - [x] Make the generated `align_local_sorted_to_s3` move script hold byte-identical
        duplicates. The script moves them into `IHV-UPLOAD-HOLD/align/<run stamp>/` next to the
        source tree. Dagster writes it since 06:19 UTC on December 15. A script generated
        before then still deletes them.
        [Rollout](tmp/tasks/storage/no-media-loss-1214/dagster/README.md)
  - [x] Make bisync move deleted and replaced files into holding folders. The runner passes
        `--backup-dir1` and `--backup-dir2` for `IHV-UPLOAD-HOLD/bisync/<run stamp>/` on each
        volume. On the Mac since 18:43 UTC on December 14, and the first run exited 0.
  - [x] Replace the two-way Nextcloud client with a one-way rclone push from the Mac Studio.
        The push holds removed server files in a dated folder, and a server-only file raises an
        alert. The client is quit with both folders paused since 05:49 UTC on December 15. The
        second sync found both shares equal to the Mac, and `com.ihv.nextcloud-push` and the
        `nextcloud-push` watchdog check run since 06:49 UTC.
        [Review](tmp/tasks/storage/no-media-loss-1214/mac/nextcloud-push-review.md) and
        [deploy](tmp/tasks/storage/no-media-loss-1214/mac/nextcloud-push-deploy.log)
  - [ ] Find why Nextcloud answers 403 when it finishes a 3.5 GiB chunked upload. On December
        15 the first sync counted that error, but the file was whole on the server. A share
        sync that fails waits one day for its next attempt, and the watchdog check fails until
        then.
  - [ ] Alert when a daily sync replaces a server file version that the Mac never had. Today
        the sync holds the old server version of a changed file without an alert. The known
        paths need each version's size and modification time for this check.
  - [ ] Find why the server lists chunk-named pieces in place of a finished upload. It happened
        with client 4.0.8 in March and July, and with client 34.0.2 in August. The rclone push
        makes this less urgent.
  - [x] Keep the last audit result while an audit is deferred, so a deferral does not read as a
        recovery. The check now repeats the last verdict and adds the deferral reason.
  - [x] Fail the audit when a folder cannot be read. The walk now raises each listing error,
        except for a folder that a concurrent move removed.
  - [x] Deploy the fixed watchdog to the Mac with
        `sensors/chirpstack/deploy_local_archive_watchdog.sh`, and check that the next deferral
        keeps the failure. Deployed from `c943bc00` at 17:02 UTC on December 14. The bisync
        deferral at 17:15:22 UTC kept the failure, and no new failure alert went out.
        [Deploy](tmp/tasks/dev/pass6-followups-1213/mac/watchdog-nextcloud-deploy.txt)

- [x] Stop the nightly Splat discovery step from copying the whole reports prefix. Each
      `map_splat_workflow_job` run since November 27 failed in `map_splat_01_discovery`. The
      step reads one sorted media report, but `read_json_reports` copied the parent prefix with
      `aws s3 cp --recursive`. That prefix holds 136,557 objects and 755 GiB, so Kubernetes
      evicted the Pod at its 50 GiB disk limit. A single report now reads directly, and a batch
      copies only the requested names.
      [Finding](tmp/tasks/dev/splat-discovery-eviction-1213/README.md) The Dagster image
      `71bb0c0b`, pinned in `443eac18`, has the fix. So does `5de23696`, pinned in `e072e4e2`
      and applied at 02:16 UTC on December 14. Done December 14. The nightly run on `5de23696`
      passed all four steps at 03:38 UTC. Discovery took 38 seconds, and the Pod peaked at 1.97
      GiB.
      [Run](tmp/tasks/dev/splat-discovery-eviction-1213/README.md#nightly-run-of-december-14)

- [x] Retry a failed backup run automatically until it completes. Each daily backup CronJob has
      `backoffLimit: 0`, so a failed Pod ends the run, and the work waits up to 24 hours for
      the next schedule or a manual run. Give each backup that is safe to rerun a replacement
      Pod within its existing deadline. Keep a failed attempt from pruning older copies. Each
      backup that is safe to rerun now gets a replacement Pod, and the East writer keeps the
      proofs of each finished batch. The three live checks below remain.
  - [x] Retry the East mirror writer and reader up to 6 times. A new writer Pod loads the saved
        proofs and continues with the next unproven batch. Live on the CronJob and the manual
        Job from 01:47 UTC on December 10.
        [Retries](tmp/tasks/dev/backup-retries-1210/README.md)
  - [WAIT] Confirm the first replacement writer Pod after a failure. Check that it gets the
    destination lock, loads the saved proofs, and continues with the next unproven batch.
    Record the lock wait. Wait: the next failed East writer Pod.
  - [x] Remove the 45-minute East walk from the start of each writer attempt. The writer now
        walks East with 16 workers and reads each entry type from its listing. A probe read the
        whole East claim this way in 206 seconds.
        [Walk probe](tmp/tasks/dev/backup-retries-1210/README.md#east-startup-walk)
  - [x] Pin the mirror image `9841c3d2` with the new walk and the 30-minute batches on the East
        writer and reader. As we chose, the switch at 07:15 UTC on December 10 suspended the
        manual run after batch 6 saved its proofs, and held the CronJob schedule. The new
        manual run `ihv-data-mirror-east-manual-1210` started at 07:16 UTC.
        [Switch](tmp/tasks/dev/backup-retries-1210/README.md#east-switch)
  - [x] Read East file identities with 32 workers, not 8, in the proof load, the proof record
        after each batch, and the East reader. The proof load took 26.8 of the 48 minutes
        before the first batch of each writer attempt. A probe read 120 East identities each
        second with 8 workers and 390 to 510 with 32.
        [Identity reads](tmp/tasks/dev/backup-retries-1210/README.md#east-identity-reads)
  - [x] Build the mirror image with the 32 identity workers and pin it on the East writer and
        reader. Pipeline 97064 built `ihv-s3-mirror@sha256:12e1e709…` from `7834b68b`. A smoke
        Job read 32 workers in the image. At 12:26 UTC on December 10 a guarded patch pinned it
        on the suspended CronJob, and `resume-cron.json` now tests the new image.
        [Image](tmp/tasks/dev/backup-retries-1210/README.md#image-with-32-identity-workers)
  - [x] Record the proof load time of the first CronJob run with 32 identity workers, on
        `c0086a56`. The CronJob run at 10:13 UTC on December 11 loaded 1,018,519 proofs in 15.4
        minutes, against 26.8 minutes with 8 workers and the 7 to 9 minutes we expected. Its
        first batch started 30 minutes after the run, not 48.
        [December 11 run](tmp/tasks/dev/backup-retries-1210/README.md#cronjob-run-of-december-11)
  - [x] Record the startup time, the batch times, and the gaps between batches of
        `ihv-data-mirror-east-manual-1210`. By 15:38 UTC on December 10 it checked 29 batches
        of about 21 GB, at 22 MB each second on average. The East reads set the rate.
        [First batches](tmp/tasks/dev/backup-retries-1210/README.md#first-batches-of-manual-1210)
        and
        [batches to 15:38 UTC](tmp/tasks/dev/backup-retries-1210/README.md#batches-to-1538-utc)
        By 22:03 UTC it checked 1,123.9 GB. The large files after 19:27 UTC read at about 9 MB
        each second.
        [Batches to 22:03 UTC](tmp/tasks/dev/backup-retries-1210/README.md#batches-to-2203-utc)
        The run reached its deadline at 03:16 UTC on December 11, during a batch of 21.5 GB. At
        03:16:49 UTC the watcher unsuspended the CronJob, and its 10:13 UTC run continues from
        the saved proofs. The failure-logging wrapper saved the whole log to S3 at the
        deadline. [Deadline](tmp/tasks/dev/backup-retries-1210/README.md#deadline-at-0316-utc)
  - [x] Limit the work that a failure or a deadline loses. A batch now ends before its
        estimated read time passes 30 minutes: 10 milliseconds for each file plus 1 second for
        each 12 MB, from the measured batches. The source hashes of an unfinished batch are not
        saved, because that saves at most about 20 minutes for each failure.
        [Batch size](tmp/tasks/dev/backup-retries-1210/README.md#batch-size-by-read-time)
  - [x] Retry the other daily backups that are safe to rerun. The Dagster East and regional S3
        copies retry 6 times, Qdrant and the coordinated CVAT backup 2 times, and the CVAT
        backend backups once. The coordinated deadline is now 3 hours. Live from 03:05 UTC on
        December 10. The data-protection check reports a Job that passed on a retry.
        [Other backup retries](tmp/tasks/dev/backup-retries-1210/README.md#other-backup-retries)
  - [WAIT] Confirm the first retry of a daily backup other than the East mirror. Save the log
    of the failed Pod from the `retried` finding of the data-protection check. Wait: the first
    daily backup Pod that fails.
  - [x] Cut the repeated full reads in the Dagster East copy. The bulk copies compare size and
        modification time, so a run reads each file once on each side, not three times. A
        destination file with other bytes but the source size and time gets a second copy.
        [Reads](tmp/tasks/dev/dagster-east-reads-1210/README.md)
  - [x] Reuse the hashes of unchanged files from the last verified receipt in the Dagster East
        copy, as we chose on December 10. A daily run reads only the files whose destination
        size or time changed. Every seventh run reads every file on both sides.
        [Hash reuse](tmp/tasks/dev/dagster-east-reads-1210/README.md#hash-reuse)
  - [x] Record the run time of the full Dagster East run on December 11. It read every file
        once on each side and took 2 hours 11 minutes, against 7 hours 42 minutes on December 9
        and 8 hours 6 minutes on December 10. It verified 149,106 files with 69.28 GiB.
        [December 11 run](tmp/tasks/dev/dagster-east-reads-1210/README.md#december-11-run)
  - [x] Record the run time of the first Dagster East run that reuses hashes. The run at 04:13
        UTC on December 12 took 22 minutes, against 2 hours 11 minutes for the full read. It
        read 787 destination files and verified 149,742 files.
        [December 12 run](tmp/tasks/dev/dagster-east-reads-1210/README.md#december-12-run)

- [x] Let the S3-to-CephFS retry take the lease of a Pod that ended. A lost Pod on December 10
      held the Lease through its retry and the next nightly run. The Lease code is in
      `ce7979a2`, and runtime `498566eb` runs it. A disposable Job took over the Lease of an
      absent Pod on December 12. The nightly sync on December 13 created the Lease at 02:00
      UTC, held it through the sync, and deleted it at 03:04 UTC.
      [Record](tmp/tasks/dev/s3-to-cephfs-fail-1211/README.md#nightly-run-december-13)

- [x] Make the CronJob manifests record the live suspend state. The East mirror manifest said
      `suspend: true` while the qualified schedule ran, so a plain apply or the mirror
      installer would have stopped it. The CVAT East backup had the same fault. Done
      December 14. The manifests now record the live state, and
      `k8s/jobs/apply_keeping_suspend.sh` keeps the live state of an existing CronJob and
      starts a new one suspended. Both deploy scripts use it, and `kubectl diff` against the
      namespace is empty. [Record](tmp/tasks/dev/cronjob-suspend-drift-1214/README.md)

- [WAIT] Create and verify daily East and Pacific mirrors of West ihv-data. Keep the West
  refresh and its writers active. Reuse the existing Pacific claim and paths. Retain replaced
  files and disable destination deletions. Keep each regional schedule suspended until its full
  receipt passes an independent destination-only readback. The CronJob run at 10:13 UTC on
  December 11 published the first full East receipt at 12:09 UTC, with 1,021,082 files and 8.94
  TB. The East reader passed it on December 12, and the East schedule is active again. The run
  of December 13 reused proofs and took 54 minutes. Wait: the reader check in the subtasks, and
  the Pacific repair.
  [December 11 run](tmp/tasks/dev/backup-retries-1210/README.md#cronjob-run-of-december-11)
  [Natural copy](tmp/tasks/dev/east-natural-copy-1205/README.md)
  - [x] Read the whole East receipt with an Indexed Job of 32 shards, and keep the writer
        schedule suspended until the reader Job ends, as we chose on December 10. Probes on an
        East node read 37 to 51 MB/s with 8 readers and 68 to 74 MB/s with 32, while the writer
        also read East. One read of the 8.9 TB receipt thus takes about 25 to 37 hours.
        [Read rate](tmp/tasks/dev/backup-retries-1210/README.md#east-read-rate-for-the-readback)
        The reader passed in 23 hours 46 minutes.
    - [x] Add `--shard-count` to the reader. Each Pod reads the receipt paths of its completion
          index, and a failed Pod repeats only its share, up to 3 times. Four Pods run at a
          time with 8 checkers each, and the Job deadline is 48 hours.
          [Shards](tmp/tasks/dev/east-readback-shards-1210/README.md)
    - [x] Build the s3-mirror image with the shards and pin it on the East writer and reader.
          Pipeline 97091 built `ihv-s3-mirror@sha256:c0086a56…` from `302199b8`. A smoke Job in
          the image copied 40 files and read them in 4 shards. At 17:13 UTC on December 10 a
          guarded patch pinned it on the suspended CronJob, and `resume-cron.json` tests it.
          [Pin](tmp/tasks/dev/east-readback-shards-1210/README.md#image-and-pin)
    - [x] Start the reader from a watcher when the manual run completes, with the digest of its
          receipt. The watcher unsuspends the writer schedule only after the reader Job
          completes, and it saves each shard Pod's log. From 17:15 UTC on December 10.
    - [x] Follow the CronJob run of 10:13 UTC on December 11 with a new watcher, because the
          manual run reached its deadline. If the run completes, the watcher holds the schedule
          with a guarded patch, starts the reader, and unsuspends the schedule after the reader
          Job completes. If the run fails, the schedule stays active. From 04:58 UTC on
          December 11.
          [Watcher](tmp/tasks/dev/backup-retries-1210/east-switch/cron1211_watch_v4.sh)
    - [x] Record the reader result: each shard's time and bytes, the failed indexes, and peak
          memory. Then confirm that the watcher unsuspended the CronJob. The reader Job
          `ihv-data-mirror-east-readback-1212` completed at 11:56 UTC on December 12. All 32
          indexes passed on their first Pod in 1.5 to 4.7 hours each, with no failed index.
          Resident memory peaked at 0.55 GiB in each shard. The watcher stopped at about 20:33
          UTC on December 11, so we applied the guarded resume patch at 17:40 UTC on
          December 12. The nodes no longer served the logs of 5 shards, and their Pods
          exited 0. [Result](tmp/tasks/dev/east-readback-shards-1210/README.md#result)
  - [SKIP] Retry the Pacific seed after a repair of Pacific Ceph. Do not recheck Pacific Ceph
    health until then. The Pacific retry ended at its 72-hour deadline at 01:40 UTC on December
    2, and its Pod is gone. At 03:17 UTC on December 3, Pacific Ceph still reported slow
    metadata I/O and five incomplete placement groups, as it has since at least November 30.
    Only a platform repair can clear incomplete groups. After the repair, verify that the
    destination lock is free before any new writer starts. Run the next retry on the original
    claims with one CPU and 2 GiB.
    [Retry end and health](tmp/tasks/dev/pacific-retry-end-1202-jHLagzzP/README.md),
    [client trace](tmp/tasks/dev/pacific-client-trace-0354-20261130-CxjiJWFQ/README.md), and
    [lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).
    Blocker: Pacific Ceph reports incomplete placement groups, and only a platform repair can
    clear them. The NRP admins have not answered.
  - [x] Qualify sustained throughput on both claims, relay storage, and exact reconciliation
        within the 20-hour daily limit. Verify an immutable source view or reconcile paths that
        change under the writer lock. Namespace access cannot create VolumeSnapshots.
        [Throughput check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md) and
        [source reconciliation](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md).
        The CronJob run of December 11 published the first full receipt in 1 hour 57 minutes,
        far within the limit. The reader passed on December 12. The run of December 13 took
        53.6 minutes. Its three source inventories and its receipt have the same 1,028,634
        files, so no path changed under the writer lock, and its checksums found 0 differences.
        [December 13 run](tmp/tasks/dev/east-writer-1213/README.md)
  - [x] Measure the first East CronJob run that reuses proofs. At 23:25 UTC on December 4 the
        live CronJob image changed from `16658f87` to `ihv-s3-mirror@sha256:09bf1032…` of
        `7f5fbb81`, and the schedule stayed active. The East writer and reader manifests pin
        it. Expect about 7 batches of 512 GiB in each 20-hour run, so the first receipt needs
        about three runs. Record peak memory against the 2 GiB limit, the time to the
        `reused-proofs` stage, and the two source inventories in each batch. Then size the
        writer CPU from that run. The December 4 early copy used 0.18 cores on average, 0.25 at
        p95, and 0.64 at peak of its 2-CPU request, so `IHVPodCPUUnderutilized` fired. The
        store load checks each stored destination file. Check that the second run after a
        receipt reads only changed files and that the independent reader passes.
        [Plan and pin](tmp/tasks/dev/east-natural-copy-1205/README.md) Job
        `ihv-data-mirror-east-29941093` started at 10:13 UTC on December 5 on image `09bf1032`.
        It reached `reused-proofs` at 11:18 UTC with 0 proofs, because the earlier image kept
        no store. Thus this run writes the first proofs, and the December 6 run is the first
        that reuses them.
        [Run](tmp/tasks/dev/east-natural-copy-1205/README.md#run-on-december-5) Batch 1 matched
        13,203 files and took 6 hours 54 minutes, so the run saves 2 batches, not 7.
        Destination checksums took 4 hours 39 minutes at about 33 MB/s. Peak memory was 1.78
        GiB working set and 1.52 GiB resident. CPU averaged 0.21 cores, 0.68 at p95.
        [Batches and projection](tmp/tasks/dev/east-natural-copy-1205/README.md#batches-1-and-2)
        The December 5 run reached its deadline at 06:13 UTC on December 6 after 2 batches
        matched. The December 6 run on `9d505b8a` reached `reused-proofs` at 11:14 UTC, 61
        minutes after its start, with 26,159 files and 1.11 TB. It matched 4 batches of 65,790
        files with 0 differences. It reached its deadline at 06:13 UTC on December 7, in the
        destination checksums of batch 5. Peak working set was 1.88 GiB of the 2 GiB limit,
        with page cache, and resident memory 1.35 GiB. CPU averaged 0.16 cores, 0.28 at p95.
        [Due waits](tmp/tasks/dev/waits-check-1206/README.md#east-natural-copy),
        [December 6 resources](tmp/tasks/dev/east-natural-copy-1206/east-resources-1206-run.txt)
        The December 7 run reused 91,949 files and 3.32 TB of proofs. It matched 3 batches of
        81,431 files with 0 differences, and its deadline stopped it in batch 4 at 06:52 UTC on
        December 8.
        [December 7 run](tmp/tasks/dev/s3-mirror-wrapper-1207/README.md#first-wrapped-run-december-8)
        The December 8 run reused 173,380 files and 4.98 TB of proofs. It matched 3 batches of
        241,363 files with 0 differences. Batch 4 held 518,661 small files, and the kernel
        stopped the writer for memory at 05:08 UTC on December 9.
        [Memory stop](tmp/tasks/dev/east-mirror-oom-1209/README.md) The December 9 run failed
        at 15:40 UTC in the comparison of its batch of 520,452 files. For two minutes at 14:54
        UTC another process filled the node's file table, and `rclone` could not open
        directories. The manual run `ihv-data-mirror-east-manual-1209` started at 15:43 UTC on
        image `38890a03`.
        [Failure](tmp/tasks/dev/east-mirror-oom-1209/README.md#december-9-failure) The manual
        run saved proofs for 532,588 more files before the switch, so 947,331 of 1,021,082
        files have proofs and 73,751 remain. The December 11 run published the first full
        receipt. Its peak working set was 2.24 GiB of 3 GiB, and its CPU averaged 0.13 cores,
        0.42 at p95, and 0.60 at peak of its 2-CPU request.
        [December 11 run](tmp/tasks/dev/backup-retries-1210/README.md#cronjob-run-of-december-11)
        The reader passed on December 12. The run of December 13 reused the proofs of 1,021,069
        files and checksummed only 7,565 changed files, 8.65 GB. It reached `reused-proofs` 43
        minutes after its start and ended after 53.6 minutes. Peak resident memory was 1.64 GiB
        of 3 GiB. CPU averaged 0.20 cores, 0.72 at p95, and 1.05 at peak, so the writer now
        requests 1 core with a 1.2-core limit.
        [December 13 run](tmp/tasks/dev/east-writer-1213/README.md) The December 14 run
        completed at 11:04 UTC with 1,030,450 files and 8.95 TB. We suspended the CronJob at
        17:40 UTC and started the reader `ihv-data-mirror-east-readback-1214` on its receipt
        `ebd3097b…`. A local watcher resumes the CronJob when the reader completes.
        [Reader](tmp/tasks/dev/east-reader-1214/README.md) The reader completed at 13:25 UTC on
        December 15. All 32 shards verified the 1,030,450 files and 8,945,685,345,241 bytes of
        the receipt with 0 differences, no source access, and no writes. The watcher resumed
        the CronJob at 13:28:42 UTC.
  - [x] Check the first run on image `38890a03`. The manual run matched 6 batches of at most
        100,000 files with 0 differences in 14 hours 2 minutes. Peak RSS was 1.31 GiB, below
        the 2.16 GiB of December 9. The gap after a batch took 8 seconds after a short batch
        and up to 21 minutes after a long batch. After batch 6, the proof record read 32,588
        destination identities at about 128 files each second.
        [Run end](tmp/tasks/dev/east-mirror-oom-1209/README.md#manual-run-end)
  - [x] Qualify the published destination-only memory reduction at the existing limit. Verify
        receipt and file checksums with no source access.
        [Readback memory checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md)
        All 32 shards of `ihv-data-mirror-east-readback-1212` passed. Resident memory peaked at
        0.55 GiB of the 2 GiB limit in each shard. Every saved result line reported no source
        access and no writes.
        [Result](tmp/tasks/dev/east-readback-shards-1210/README.md#result)
  - [x] Qualify the published readback metadata change from GitLab job 200062 on the full
        dataset. Verify the destination receipt without source access and record peak memory.
        The natural East reader pins `c0086a56`, which is built from later code with this
        change.
        [Published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
        The reader `ihv-data-mirror-east-readback-1212` verified the full receipt
        `e28455435ba0…` on December 12, with resident memory at most 0.55 GiB.
        [Result](tmp/tasks/dev/east-readback-shards-1210/README.md#result)

### Priority

- [WAIT] Decide whether the CNPG `postgres` containers get an active-file estimate in the
  memory alerts. On December 15 `IHVWorkloadMemoryCritical` fired for the ThingsBoard replica
  `thingsboard-native-postgres-1`. Its working set was 91.6% of the 16 GiB limit, but its RSS
  was 35 MiB and the estimate without active file cache was 6.0%. The September 9 incident kept
  the critical rule on the full working set. On December 16 it fired again for that replica, at
  91.6% and 6.1% without active file. It also fired for `thingsboard-native-kafka-1` from 06:19
  to 06:23 UTC, at 90.8% with 41% to 46% RSS, because the Kafka exemption covers only the
  warning. Wait: our choice between the paired Kafka estimate for these containers, and for the
  critical Kafka alert, and the current rule.
  [Audit](tmp/tasks/dev/alert-audit-1215b/README.md#decision-for-us),
  [December 16](tmp/tasks/dev/alert-audit-1216/README.md#alerts-that-recovered-since-the-last-audit)

- [ ] Find why the Splat runtime layer test once saw macOS `._` metadata entries in the layer
      tar. The full suite at `acdc9b70` failed it once, and no later run could reproduce it.
      Next step: on the next failure, list the attributes of the stager output before the test
      removes it. Constraint: change `splat/images/stage_runtime_layer.sh` only after a
      reproduction. [Evidence](tmp/tasks/dev/runtime-layer-appledouble-1215/README.md)

- [x] Size each in-cluster image build for the image it builds. The runtime, Dagster, and CVAT
      builders all render `splat/k8s/jobs/build-train-image.job.yaml`, so each Kaniko container
      requests the Splat training size of 4 CPU and 48 GiB. On December 13 the
      sensor-reconciliation build in pipeline #364 waited 2 hours for a us-west node with that
      much free space and failed at its 2-hour publish timeout. Its logs are in
      `s3://ihv-cenic/_logs/job/ihv-cenic/ihv-review-6066-209762/20261213T083743Z/`. Done
      December 13. Each size is 1.25 times the measured peak of the image, rounded up to 4 GiB,
      with an 8 GiB floor. Most images now ask for 8 GiB. STT and YOLO26 ask for 32 GiB, SAM3
      for 36 GiB, and Dagster for 12 GiB. The Splat trainer and the three GPU notebooks keep 48
      GiB. The next review pipeline rebuilds every image once.
      [Record](tmp/tasks/dev/kaniko-sizing-1213/README.md)

- [x] Append the code layers of the guarded Splat runtime without unpacking the base. Done
      December 14. For `Dockerfile.runtime`, `build_images_in_k8s.sh` renders
      `splat/k8s/jobs/build-runtime-image.job.yaml`. Its `stage_runtime_layer.sh` step writes
      the COPY files as one layer tar, and `crane mutate` appends it to the pinned base in the
      registry. The build from `97989d8a` ran in 56 seconds, where Kaniko took 5.7 minutes.
      crane found all 34 base layers in the registry and pushed one 35,685-byte layer. The CPU
      smoke Job passed on `splat-trainer@sha256:0a61db6e…`.
      [Record](tmp/tasks/splat/crane-append-1214/README.md)

- [x] Move the RUN steps of the guarded trainer runtime into a pinned runtime base. Done
      December 14. `Dockerfile.runtime-base` holds the gsplat wheel and the patches, and
      `splat/configs/image_build.yaml` pins it as `splat-trainer@sha256:103d0e97…`.
      `Dockerfile.runtime` only copies code, and the build script refuses any other parent for
      it. Static tests replace the build checks. The first runtime on it,
      `splat-trainer@sha256:c6804e6d…`, pushed 43 KB of code layers and passed a CPU smoke
      check. We expected Kaniko to skip the base unpack for a COPY-only build, but Kaniko 1.24
      unpacks for every COPY. The follow-up above removes the unpack.
      [Record](tmp/tasks/splat/runtime-base-1214/README.md)

- [x] Push in-cluster image builds directly from Kaniko, and remove the tar and publisher step.
      On December 13 a probe pushed a 4 GB layer of random data directly in 6 minutes 16
      seconds. Three changes made it work. `DOCKER_CONFIG=/kaniko/.docker` lets the slim
      executor read our registry secret. `--compressed-caching=false` stops the OOM kill at 8
      GiB. `GODEBUG=http2client=0` uses HTTP/1.1, which sent at 10.6 MB/s, and HTTP/2 sent at
      6.3 MB/s. Done December 14. `splat/k8s/jobs/build-train-image.job.yaml`,
      `splat/k8s/jobs/build-colmap-image.job.yaml`, and `k8s/jobs/build-support-image.job.yaml`
      now build and push in one Kaniko container. The first direct trainer build took 33.8
      minutes, and the tar route took 50.5. In that build, `--reproducible` took 28.5 minutes
      to download the 10 GB base again and push it as new blobs. The templates now omit it. The
      next build pushed in 35 seconds and sent only its 14 new layers. We deleted the probe
      tags `kaniko-push-probe:a3-1213` and `b3-1213`.
      [Record](tmp/tasks/k8s/kaniko-direct-push-1213/README.md)

- [x] Give the ThingsBoard Kafka readiness-probe test more time to start its client. In the
      full suite with `-n 8`, `test_kafka_readiness_probe_owns_the_client_process` failed once
      on December 13, because its client wrote no PID file within 2 seconds. Alone it passed
      four times. Done December 13. The test now waits up to the probe's own `timeoutSeconds`
      of 10. With a client that waits 3 seconds, the old test failed and the new test passed.
      The full suite then passed with `-n 8`.

- [x] Give the wait-job condition-watcher test more time to start its watchers. In the full
      suite with `-n 8`, `test_wait_job_finishes_and_reaps_both_condition_watchers[cancelled]`
      failed on December 13, because its two kubectl fakes did not both start within 2 seconds.
      Alone it passed four times. Done December 13. The test now waits up to 15 seconds. The
      limit stays below the 30-second sleeps of its kubectl fakes. With fakes that start 3
      seconds late, the old test failed and the new test passed. The full suite then passed
      with `-n 8`.

- [x] Alert when an IHV Deployment or StatefulSet stays below its replica count. The public
      `splat-review` viewer crash-looped from about 21:36 UTC on December 11 to 22:45 UTC on
      December 12, and no alert reached us. The new `IHVDeploymentUnavailable` and
      `IHVStatefulSetUnavailable` rules send a critical alert when a workload in `ihv-cenic` or
      `nrp-thingsboard` stays below its replica count for 30 minutes. They keep the last sample
      through kube-state-metrics scrape gaps of up to 25 minutes. The alert reconciler applies
      them. On December 12 we restarted the viewer and one ThingsBoard CoAP replica. Both had
      lost their port to a leftover process on `ry-gpu-06`. The viewer now prefers the West
      region instead of that host. [Incident](tmp/tasks/splat/review-crashloop-1212/README.md)

- [x] Keep long-running IHV services off `ry-gpu-06`, or record why we keep the node. At 03:42
      UTC on December 13 its containers restarted, and the old processes kept running. The
      Dagster webserver, CVAT ClickHouse, and ThingsBoard Valkey then failed in a loop until we
      replaced their Pods. The viewer and one CoAP replica failed the same way on December 12.
      The `dagster-services` profile in `k8s/config/cluster-node-exclusions.json` already
      excludes three hosts from the webserver.
      [Incident](tmp/tasks/dev/ry-gpu-06-restart-1213/README.md) Done December 13. NRP cordoned
      the node at 03:52 UTC, and no IHV Pod runs there. `ry-gpu-06.sdsc.optiputer.net` is now
      in the `core-services` and `dagster-services` profiles, with a review due on January 12.
      The sync added the host to 12 manifests. Each workload takes the exclusion at its next
      apply. The viewer keeps its region preference, which a test limits to regions.

- [x] Keep the result line of each mirror reader shard in its Pod status. On December 12 the
      nodes no longer served the container logs of 5 of the 32 finished shards of
      `ihv-data-mirror-east-readback-1212`, although their Pods remained.
      [Result](tmp/tasks/dev/east-readback-shards-1210/README.md#result) Done December 15. The
      Pod status of each of the 32 shards of `ihv-data-mirror-east-readback-1214` kept its
      result line. [Reader](tmp/tasks/dev/east-reader-1214/README.md)
  - [x] Write the verify result JSON to `/dev/termination-log` when the file exists, so the Pod
        status keeps it. A failed write prints a warning and does not fail the shard.
  - [x] Build the s3-mirror image and show the result in the Pod status. Pipeline 97451 built
        `4877d9b5` at 18:38 UTC on December 12. A smoke Job in East used the reader's user,
        read-only root filesystem, and dropped capabilities. Its Pod status held the result
        line of shard 3 of 4. [Smoke](tmp/tasks/dev/reader-termination-1212/README.md)
  - [x] Pin `4877d9b5` on the East reader and the East writer together, because
        `test_east_writer_saves_the_log_of_a_failed_copy` requires one image for both. The
        writer image also holds newer failure-logging files, so the move waits for the writer
        qualification run. The writer passed on December 13, and a writer smoke on `4877d9b5`
        exited 0. Live on the CronJob from 15:40:33 UTC on December 13.
        [December 13 run](tmp/tasks/dev/east-writer-1213/README.md)

- [x] Fix the two Map PostGIS tests that failed after `742c027e` moved the active East replica
      to the archive image `ihv-map-postgis:18.6-ihv.1`. Each replica may now run the pinned
      base image or the West writer's archive image, which is built on that base. A third image
      fails both tests. The live manifest is unchanged.

- [x] Retain Pod status and log-read errors in data-protection reports. The December 11
      follow-up saved logs and status for four Pods. Five Jobs had no Pods left to read.
      [Live check](tmp/tasks/dev/data-protection-check-1211/followup/report.json)

- [x] Pin the CILogon scopes of the hub. Chart 4.5.0 moved OAuthenticator to 17.6.0, which adds
      `profile` to the default scopes. Our CILogon client lacks it, so from 05:49 UTC on
      December 11 each sign-in failed with `Unrecognized scope "profile"`. Helm revision 62
      requests `openid`, `email`, and `org.cilogon.userinfo` only, from 17:05 UTC on
      December 11. The CILogon authorize page now answers 200.
      [Fix](tmp/tasks/dev/jhub-cilogon-scope-1211/README.md)

- [x] Repeat a lost registry digest lookup after an image build, so a short network fault does
      not fail a build whose image is already published. In pipeline 97200 on December 11, six
      of the seven failed builds published their image, and then their one digest lookup failed
      on a DNS fault or an unreachable network. `gitlab_registry.repeated_manifest_digest` now
      owns the retry that the push pipeline had, and the builders' CLI uses it too.
      [Failures](tmp/tasks/dev/pipeline-97200-failures/README.md)

- [x] Make the ChirpStack East copy print each file it copies, so a deadline stop leaves a
      trace. At 10:00 UTC on December 11 a 30-minute deadline stopped a run, and its saved
      stdout was empty. The copy now names each file before and after its copy. Live from 15:51
      UTC on December 11.
      [Progress lines](tmp/tasks/dev/chirpstack-east-progress-1211/README.md)
  - [x] Read the progress lines in the first run log. The 16:30 UTC run on December 11 printed
        the name count of each database and passed in 4.5 minutes. It found no new files, so it
        printed no per-file lines.
        [First run](tmp/tasks/dev/chirpstack-east-progress-1211/README.md#first-run)

- [x] Keep the JupyterHub proxy on West nodes, away from the `core-services` excluded nodes.
      The proxy had no node rule. From November 27 to December 11 it ran on known-West nodes
      for 25 of 71 hours. From 22:24 to 22:55 UTC on December 10 the hub could not reach it: a
      Missouri node went out for an upgrade, `ucm-fiona01` became unreachable, and the next
      Missouri node needed 25 minutes to start the container.
      [Outage](tmp/tasks/dev/jhub-culler-role-1203/README.md#log-before-the-december-11-restart),
      [regions](tmp/tasks/dev/jhub-proxy-west-1211/proxy-region-hours-14d.json) Revision 58 at
      04:45 UTC on December 11 started the proxy on the West node `cph-dgx-node6`.
      [Deploy](tmp/tasks/dev/jhub-proxy-west-1211/README.md)

- [x] Keep the JupyterHub hub off the `core-services` excluded nodes too. At 04:45 UTC on
      December 11 the redeployed hub started on `k8s-chase-ci-07`, which had 26 boots in seven
      days. Revision 60 at 05:05 UTC moved it to the West node `k8s-gpu-2.ucsc.edu`. It used
      `--force-conflicts` once, because a November 20 `kubectl patch` still owned the hub's
      required node affinity.
      [Hub move](tmp/tasks/dev/jhub-proxy-west-1211/README.md#hub-off-the-core-services-nodes)

- [x] Move the JupyterHub chart to the stable 4.5.0 release of December 9. It keeps JupyterHub
      5.5.5 and changes only the five image tags. The hub image updates kubespawner from 7.1.0
      to 7.2.1 and OAuthenticator from 17.4.0 to 17.6.0, which fixes advisory
      GHSA-6rxj-xhrq-cww6. That advisory affects only the OIDC, Google, and Auth0
      authenticators with `allow_all`, so our CILogon hub was not exposed. Helm revision 61 at
      05:49 UTC on December 11 restarted only the hub, which was out for about 50 seconds.
      [Upgrade](tmp/tasks/dev/jhub-chart-450-1211/README.md)

- [x] Fix the two Mypy errors in `storage/recovery/mirror/shared_media_mirror.py`, so
      `make lint` passes again. `ReadbackShard` is now a frozen dataclass with the same fields,
      so the fields no longer hide tuple methods. The full Mypy check passes on 1,299 files.
      The East writer and reader keep their pinned image `c0086a56` until the next mirror image
      build. [Mypy output and fix](tmp/tasks/dev/readback-shard-mypy-1210/README.md)

- [WAIT] Stop the WAL receipt check before its Job deadline, so a slow run keeps its log. On
  December 9 two runs at 18:36 and 20:36 UTC reached the 300-second deadline. Kubernetes
  deleted the Pods, so no log stayed, and each failure paged.
  [Time limit](tmp/tasks/dev/wal-receipt-time-limit-1210/README.md) The time limit is live from
  15:45 UTC on December 11. On December 14 at 06:10 UTC a run met two S3 TLS handshake timeouts
  and stopped at 240 seconds with its result line, and the check saved its log. Wait: the
  coordinated restart in the last subtask.
  - [x] Stop the run after 240 seconds with a result line, and limit each S3 request to 2
        attempts of at most 35 seconds. The live Job deadline is 600 seconds from 09:25 UTC on
        December 10, so a slow Pod start still leaves time for the run.
  - [x] Build `ihv-alert-audit-backup` with the time limit and pin it on
        `ihv-wal-archive-receipt-check` only. Pipeline 97199 built `35edb33c` from `7783b4ef`,
        and a guarded patch pinned it at 15:45 UTC on December 11. The first run passed at
        15:51 UTC in 39 seconds.
        [Build and pin](tmp/tasks/dev/wal-receipt-time-limit-1210/README.md#build-and-pin-december-11)
  - [x] Record the failed checks at 18:51 and 19:06 UTC on December 10. The Central alert-audit
        primary ran on `k8s-haosu-09`, which was not Ready from 18:55 to 19:06 UTC. The first
        run reached its Job deadline without a log, and the second found no archiver
        statistics. The primary started on another node at 19:17 UTC, and later checks passed.
        [Failures](tmp/tasks/dev/wal-receipt-time-limit-1210/fail-1851-1906/README.md)
  - [WAIT] Apply the `core-services` node exclusion to the Central alert-audit Cluster
    `ihv-alert-audit-postgres`. The manifest holds it from December 10, and `kubectl diff`
    shows only the new affinity. An affinity change restarts the single instance. Wait: the
    next coordinated restart of `ihv-alert-audit-postgres`.

- [x] Repair the markdownlint failure at `map/TODO.md:710`. Rule MD036 rejected the bold line
      `**DON'T WORK ON TASKS PAST THIS POINT**`, so `make lint` stopped there. We chose a
      disable comment. Prettier puts a blank line after an HTML comment, so a
      `disable-next-line` comment does not reach the bold line. An MD036 `disable` comment
      above the line and an `enable` comment below it keep the words unchanged.
      [Lint record](tmp/tasks/dev/map-todo-md036-1209/README.md)

- [x] Move the live backup CronJobs to build `2e09ce4c` one region at a time. From 08:15 UTC on
      December 9 `ihv-alert-audit-backup-west` uses it, and from 08:23 UTC
      `cvat-coordinated-backup-east` and `cvat-backend-backup-west` use it. The alert-audit
      West run passed at 09:11 UTC, and at 09:14 UTC the Central and East alert-audit backups
      moved. Their runs passed at 09:21 and 09:31 UTC. On December 10 the CVAT backend West run
      passed at 06:07 UTC and the coordinated run at 06:59 UTC. At 07:20 UTC the Central and
      East CVAT backend backups moved, and the server diff changed only their images. Do not
      run these backups by hand, because they prune older copies.
      [Rollout](tmp/tasks/dev/cvat-coordinated-1209/README.md#rollout-of-build-2e09ce4c) On
      December 11 the three CVAT backend runs passed at 06:07, 06:17, and 06:27 UTC with the
      same inventory, so the rollout ended.

- [WAIT] Confirm the first idle user server cull after the culler role fix. When a user server
  stays idle for one hour, check the hub log for the culler's delete request and a 2xx
  response. [Culler role](tmp/tasks/dev/jhub-culler-role-1203/README.md) Wait: a user server
  that stays idle for one hour. Prometheus shows no user server Pod from November 28 to 03:05
  UTC on December 9, and the culler polls every 10 minutes with HTTP 200. The hub restarts at
  03:00 UTC every second day and loses its log, so read the log before the next restart, at
  03:00 UTC on December 13. The restart on December 9 lost a log from a time with no user
  server.
  [Check](tmp/tasks/dev/waits-check-1209/README.md#hub-culler-log-at-the-december-9-restart) At
  02:40 UTC on December 11 the saved log still had no user server since 03:05 UTC on
  December 9.
  [Log check](tmp/tasks/dev/jhub-culler-role-1203/README.md#log-before-the-december-11-restart)
  At 18:21 UTC on December 12 the hub log since the 17:06 UTC upgrade on December 11 had one
  sign-in that opened the spawn page, but no server started. Prometheus showed no `jupyter-*`
  Pod in the 40 hours before. Read the log again before the 03:00 UTC restart on December 13.
  [Hub log](tmp/tasks/dev/waits-check-1212/README.md#jupyterhub-culler) At 02:59 UTC on
  December 13, before the restart, the log still had no user server. The culler polled 88 times
  since 18:21 UTC on December 12, all with HTTP 200. At 17:04 UTC on December 14 the log since
  the 03:06 UTC restart on December 13 had 228 culler polls with HTTP 200 and no user server.
  [Hub log](tmp/tasks/dev/waits-check-1214/README.md#jupyterhub-culler) We missed the read
  before the 03:00 UTC restart on December 15, but Prometheus showed no user server Pod in the
  12 hours before it, so the lost log had no cull. Read the log again before the 03:00 UTC
  restart on December 17.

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

- [x] Reduce the West ThingsBoard recovery copy to 8 GiB after its RBD pool recovers. Done
      December 13. The pool had 0 degraded groups of 1,024 from about 05:00 UTC. The copy
      peaked at 3.78 GiB of total memory and 1.09 GiB of working set in 14 days. CloudNativePG
      replaced its Pod in 50 seconds. It streams again with 0 lag on its two original claims,
      and the live diff is empty.
      [Record](tmp/tasks/dev/thingsboard-west-memory-1213/README.md)

- [WAIT] Make the ThingsBoard South-East copy a backup mirror too, and keep the hibernated
  mirrors current. We decided on December 13: East keeps running, South-East becomes a
  hibernated mirror like Pacific, and both mirrors stay current.
  - [x] Hibernate `thingsboard-postgres-south-east` and keep its claims. Remove it from the
        regional alerts. Done December 13. Its Pod stopped at 17:34 UTC, both claims stay
        Bound, and the regional alerts watch only East.
        [Record](tmp/tasks/dev/thingsboard-south-east-mirror-1213/README.md)
  - [x] Give each hibernated mirror the West WAL archive as a second WAL source. The primary
        keeps only about 4 hours of WAL. Done December 13. Woken for one minute, Pacific
        restored nine segments from the archive, streamed again with 0 lag, and hibernated
        again. [Record](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md)
  - [x] Write a daily job that wakes each hibernated mirror, waits until it streams, and
        hibernates it again. Done December 13. `sensors/thingsboard/mirror_refresh.py` runs
        from the CronJob `thingsboard-mirror-refresh`, and the CronJob alert rules watch it.
        Each mirror's readiness probe now uses the `streaming` strategy, so its Pod is Ready
        only when it streams. Run from the repository with a kubectl client, the module
        refreshed South-East in 172 seconds and hibernated it again.
        [Record](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md)
  - [WAIT] Check the first run of the CronJob `thingsboard-mirror-refresh`. We applied it at
    09:21 UTC on December 14, after the move to runtime `5774be45`, which ships
    `sensors/thingsboard/mirror_refresh.py`. The CronJob alert rules that name it are live from
    07:20 UTC on December 14.
    [Apply](tmp/tasks/dev/pass6-followups-1213/README.md#7-failure-runtime) The first run
    failed at 05:51 UTC on December 15. Pacific streamed after 1,142 seconds and hibernated
    again. South-East did not stream within 2,700 seconds, during the West Ceph outage.
    CloudNativePG holds the hibernation of a cluster that is not healthy (`WaitingForHealthy`),
    so South-East still replays WAL at about 3.6 segments a minute and hibernates when it
    streams.
    [Record](tmp/tasks/dev/thingsboard-mirror-refresh-1213/README.md#first-run-december-15)
    South-East streamed and hibernated at 07:07 UTC on December 15. The second run, on December
    16, timed out on South-East again, with no Ceph outage. South-East streamed after 5,318
    seconds and hibernated at 06:09 UTC, and Pacific needed 767 seconds. So the CronJob now
    passes `--ready-timeout-seconds 10800` with a Job deadline of 22,200 seconds, live at 15:33
    UTC on December 16. Manual Job `thingsboard-mirror-refresh-manual-1216` started at 15:33
    UTC. [Audit](tmp/tasks/dev/alert-audit-1216/README.md#mirror-refresh-timeout) The manual
    Job refreshed both mirrors and hibernated them again by 16:23:56 UTC: South-East after
    2,561 seconds and Pacific after 394 seconds. Wait: the run at 04:40 UTC on December 17.

- [x] Stop the running ThingsBoard Pacific replica and keep its claims as a data mirror. Done
      December 13. We decided that Pacific needs a data mirror for failover and backup, not a
      running copy. This replaces the task to qualify 8 GiB for that copy. The generator
      hibernates `thingsboard-postgres-pacific`, and the regional alerts no longer watch it.
      Its Pod stopped at 17:13 UTC, and both claims stay Bound. The fresh mirror is the West
      WAL archive and the daily base backups in the East bucket. The failover steps are in
      `storage/thingsboard-regional-postgres.md`. A copy of the archive on Pacific storage
      would wait on the Pacific Ceph repair.
      [Record](tmp/tasks/dev/thingsboard-pacific-mirror-1213/README.md)

- [WAIT] Review overdue node exclusions against their original workloads. Use standalone Jobs
  for diagnostics. Keep each hold until its workload passes. Track exact CronJob ownership when
  qualifying natural runs.
  [Reviewer and ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership)
  Wait: the December 18, 19, 22, and 23 reviews in the subtasks.
  - [x] Review the seven records kept on December 9. Done December 16. Copies on
        `gpn-fiona-mizzou-7` and `pas.hart2` started in 14 to 72 seconds, so Mizzou left the
        registry, and `pas.hart2` kept only its PurpleAir, S3 mirror and Hartford holds. The
        CVAT autoscaler selects us-west nodes only, so its holds on Mizzou, `pas.hart2` and
        `pas.minn` went too. The CVAT TLS check now avoids `k8s-haosu-03` and `k8s-haosu-07`,
        where it stalled at container start. 23 live CronJobs took the change at 17:00 UTC. The
        CNPG Clusters, `map-postgis` and `map-stac-api` take it at their next coordinated
        restart. [December 16 review](tmp/tasks/dev/node-review-1216/README.md)
  - [WAIT] Recheck `hcc-chase-shor-c4709`, which was not Ready at 10:55 UTC on December 16.
    Wait: December 19, 72 hours after that minute.
  - [WAIT] Review the five other records kept on December 16. Wait: their review date,
    December 23.
  - [x] Review the 23 rules kept on December 8 for a current fault by December 15. Done
        December 15. Each node still showed its fault, so all 23 rules stay.
        [December 15 review](tmp/tasks/dev/node-review-1215/README.md)
  - [WAIT] Recheck `nrp-01.laccd.edu`, which had 30 not-Ready minutes in seven days on
    December 15. Wait: December 19, when they leave the seven-day window.
  - [WAIT] Review the 22 other rules kept on December 15. Wait: their review date, December 22.
  - [WAIT] Review the 14 records kept on December 11. Each one still had a fault or did not
    meet the release rule. [December 11 review](tmp/tasks/dev/node-review-1211/README.md) Wait:
    their review date, December 18.
  - [WAIT] Review the 18 records due January 2. Their workloads have no copy that runs without
    side effects.
    [December 3 probes](tmp/tasks/dev/node-review-1202-Kp3sWq8z/health-probes-8x50uj/README.md#registry-result)
    Wait: their review date, January 2.
  - [x] Recheck the `starlightdtn108` and `gdc-mren-dtn` CoreDNS paths on December 11 with the
        Northwestern native Jobs. On December 4 `starlightdtn108`, and on December 8
        `gdc-mren-dtn`, could not reach the CoreDNS Pod on `ps-sdmz.southalabama.edu` over UDP
        or TCP, and the control node could.
        [December 4 check](tmp/tasks/dev/northwestern-dns-1204/README.md) and
        [December 8 check](tmp/tasks/dev/node-review-1208/README.md#gdc-mren-dtn-dns-probe) At
        05:02 UTC on December 11 both nodes still timed out to that Pod in all 10 rounds, and
        the control node passed all 450 checks. Their holds stay until December 18.
        [December 11 check](tmp/tasks/dev/node-review-1211/README.md#northwestern-dns-probe)
  - [x] Review the `core-services` profile on December 11 with a new seven-day boot count. Four
        of the moved services now share `exp-19-11.sdsc.optiputer.net`. Count
        `k8s-haosu-07.sdsc.optiputer.net` too. It booted 4 times in seven days, the last at
        10:59 UTC on December 4. In the next 80 minutes, two short-deadline Jobs on it failed
        while the node went not Ready. On December 5 three alert senders on it and two on
        `k8s-haosu-03.sdsc.optiputer.net` failed by deadline, after image pulls waited 1 to 9
        minutes in the node queue. [Failures](tmp/tasks/dev/haosu07-deadlines-1204/README.md)
        On December 11 `ucm-fiona01` booted 44 times in seven days, `ry-gpu-08` 33, and
        `k8s-chase-ci-07` 26, so the profile keeps its nine nodes. `exp-19-11` and
        `k8s-haosu-07` booted once each, so `k8s-haosu-07` does not join it. The hub now uses
        the profile too.
        [Boots](tmp/tasks/dev/node-review-1211/README.md#core-services-profile)
  - [WAIT] Apply the December 2 `gdc-mren-dtn.scidmz.northwestern.edu` exclusion to the five
    CNPG Cluster consumers at their next coordinated restart. An affinity change restarts their
    instances. On December 3 an affinity-only patch added the exclusion to the four CronJobs
    that lacked it. The `map-postgis` StatefulSet has zero replicas, so its repository template
    went live at 04:34 UTC with the exclusion and the `b1629f33` TLS sidecar. Watch that
    sidecar at its first scale-up.
    [Drift review](tmp/tasks/dev/node-review-1202-Kp3sWq8z/postgis-drift-1203/README.md) At
    18:45 UTC on December 7 the West writer `map-postgis-west-recovery-20261002` took the
    exclusion at its restart onto the archive image. The other live CNPG Clusters do not have
    it yet.
    [Rollout](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/wal-map-postgis-1207/README.md#writer-rollout-on-the-archive-image)
    Wait: the next coordinated restart of each other CNPG Cluster consumer.
  - [SKIP] Keep the Chase CI 01, Haosu-21, and Haosu-22 GPU holds while taints or GPU capacity
    block the original workload checks. At 22:34 UTC on December 3, all three still had the
    `nautilus.io/issue` taint, and Haosu-22 also had a `self-node-remediation` taint. At 07:45
    UTC on December 9 Chase CI 01 had no `nautilus.io/issue` taint, but it had the
    `nvidia.com/gpu=nodeshutdown` taint and 0 allocatable GPUs. Haosu-21 and Haosu-22 still had
    the `nautilus.io/issue` taint and 0 allocatable GPUs.
    [GPU rule review](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md) Blocker: the
    `nautilus.io/issue` taints and GPU capacity block the original workload checks. Only the
    platform can remove the taints.
  - [WAIT] Qualify production delivery and capture on `bak-hpc1.csub.edu`. The node was
    cordoned at 02:14 UTC on December 4, so its copies could not run.
    [CSU retry fixture](tmp/tasks/dev/csub-retry-nPJEGi/README.md) and
    [December 4 review](tmp/tasks/dev/node-review-1204/README.md#current-faults) On December 11
    it was no longer cordoned, but it had 13 not-Ready minutes in seven days, the last at 21:05
    UTC on December 10. [December 11 review](tmp/tasks/dev/node-review-1211/README.md) Wait:
    the December 18 review.
  - [WAIT] Qualify scheduled backend backup and coordinated cloud capture on Fullerton GPU 06.
    Namespace access cannot trace the link that drops full-size TLS segments. Keep the hold.
    Repeat the paired TLS Jobs monthly, and clear the hold only after the default attempts
    pass.
    [Paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md)
    Wait: the next monthly paired TLS check, about December 29.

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
    pass 0.20 in different minutes.
    [Replica check](tmp/tasks/dev/prom-replica-check-1202-gAsQqn7b/README.md)
    [Proxy deployment and failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md)
    and
    [public routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md).
    Wait: a replica mismatch in a later check. Namespace access cannot see the routing records.
  - [WAIT] Verify pending memory timers through exporter recovery. The guard requires fresh
    memory samples for every expected container under the same Pod UID.
    [Full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) Wait:
    the next kube-state-metrics exporter recovery. Namespace access cannot repair the exporter.

- [x] Keep the South-East InfluxDB claim `influxdb-standby-data` as a regional recovery copy.
      The daily job backs up the West primary to a separate directory on the claim. An isolated
      restore read all 98 archived shards and matched 979 source rows. The former standby files
      remain on the claim.
      [Restore check](tmp/tasks/dev/influx-south-east-20261211/verified.json)
  - [x] Verify the first natural `influxdb-backup-south-east` run at 04:17 UTC. The manual run
        from the same CronJob passed. The failure and backup age alerts include the schedule.
        The run at 04:17 UTC on December 12 passed in 61 seconds and printed
        `backup complete: 2026-12-12T041717Z verified`.
        [Run](tmp/tasks/dev/waits-check-1212/README.md#influxdb-south-east-backup)

- [x] Keep the CVAT frontend, workers, Nuclio, gateway, and import autoscaler on West. The
      public frontend and API checks passed. All public Ingress backends in both namespaces
      have ready West endpoints. Keep recovery and monitoring independent of West.
      [Ingress audit](tmp/tasks/dev/west-service-placement-20261211/ingress-placements.tsv)

- [x] Move the GitLab runner manager to West and verify the next CI Pod. Done December 11, and
      recorded December 13. The cutover script waited for job `208656`, and Helm revision 6
      moved the manager at 19:30 UTC. The next CI Pod, for job `208657`, ran on
      `rci-tide-cpu-01.sdsu.edu` in `us-west` and passed at 19:34 UTC. The live Helm values
      equal `k8s/ci/runner-values.yaml`, and later CI jobs such as `209696` passed on the same
      runner. [Runner move](tmp/tasks/dev/west-service-placement-20261211/runner-cutover.log)
      and
      [first West CI Pod](tmp/tasks/dev/west-service-placement-20261211/verified-west-ci-pod.json)

- [WAIT] Apply the West-first rule to the other persistent database Pods outside West. These
  ran on East, south-east, or Pacific storage on December 2: ThingsBoard PostgreSQL `east`,
  `pacific`, `south-east`, and `east-expiry-drill`, TimescaleDB `east` and `pacific`, CVAT
  PostgreSQL `east` and `pacific`, alert-audit PostgreSQL `east`, and the East and Pacific
  PostGIS recovery clusters. Replace each with a scheduled mirror and failover steps. The
  ThingsBoard `pacific` copy is hibernated since December 13, with the West archive as its
  mirror. A design on December 3 proposes WAL archiving to regional buckets and recovery
  drills, with a first trial on the alert-audit database that needs our approval.
  [Design](tmp/tasks/dev/west-first-inventory-1202-OkUgojHP/database-mirror-design.md) On
  December 4 the preparation found that the alert-audit image has no `barman-cloud` tools, so
  the trial first changes it to `ghcr.io/cloudnative-pg/postgresql:18.7-system-trixie`. Both
  databases use the `C` collation, so the C library change keeps index order. In-tree archiving
  ends in CloudNativePG 1.32.0, and its plugin needs an operator-namespace install. The archive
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
  PostGIS West began archiving on December 7. Wait: the remaining subtasks.
  - [x] Move public STAC to the West standby, then update the active East Map PostGIS replica
        to the archive image. The East replica kept both claims and replayed past the
        pre-restart WAL position. Public collection and search checks passed.
        [East restart](tmp/tasks/dev/cnpg-backup-qualification-1211/east-restart-verified.json)
  - [WAIT] Move the Map PostGIS regional recovery clusters to `ihv-map-postgis:18.6-ihv.1` at
    their next coordinated restart. The active East replica has the image. Apply it to Pacific
    and any retained replica when it returns to service. Wait: a coordinated restart of one of
    those replicas.
  - [WAIT] Delete the drill cluster `thingsboard-wal-drill-east` in `nrp-thingsboard` and its
    claims `thingsboard-wal-drill-east-1` (25 GiB) and `thingsboard-wal-drill-east-1-wal` (5
    GiB) on `rook-ceph-block-east`. The drill passed on December 7 and is hibernated. Wait: our
    approval for each object.
  - [WAIT] Delete the drill cluster `map-postgis-wal-drill-east` in `ihv-cenic` and its claims
    `map-postgis-wal-drill-east-1` (30 GiB) and `map-postgis-wal-drill-east-1-wal` (5 GiB) on
    `rook-ceph-block-east`. The drill passed on December 7 and is hibernated. Deleting the
    cluster also deletes both claims. Wait: our approval for each object.
  - [WAIT] Keep or delete the ThingsBoard base backup 1 objects under
    `thingsboard-native-postgres/base/20261207T173712/` in the archive path. That backup began
    in a segment that the archive does not have, so it cannot start a restore. Wait: our
    decision.
  - [x] Install staggered daily base backups for alert-audit, ThingsBoard, and Map PostGIS.
        Keep the existing East S3 destinations and leave expiry off.
        [Schedules and retention](storage/README.md#postgresql-base-backups)
  - [WAIT] Verify each first scheduled backup and measure restores from the fresh December 11
    backups. Alert-audit restored backup `20261211T182656` and matched 6,857 source events.
    Wait: the first scheduled runs and the fresh ThingsBoard and Map PostGIS restores. Keep the
    existing drill copies until the new restores pass and each deletion is approved.
  - [WAIT] Qualify a namespace-owned WAL archiver before CloudNativePG 1.32 removes in-tree
    `barmanObjectStore` archiving. A WAL-G Job backed up an isolated PostgreSQL fixture,
    streamed its WAL to East S3, and restored it to the chosen point. Wait: qualify failover,
    retained WAL limits, and recovery with the production cluster layout before cutover.
    [Probe output](tmp/tasks/dev/cnpg-backup-qualification-1211/walg-namespace-proof.log)

### Maintenance

- [x] Review [REORG.md](REORG.md) and recommend changes to the migration plan.
      [Local review](tmp/tasks/dev/reorg-review-1212/README.md)

- [x] Document the proposed IHV directory structure and migration plan in [REORG.md](REORG.md).

- [x] Move code out of the remaining live ConfigMaps. ConfigMaps carry only parameters, as the
      Kubernetes ConfigMap guidance describes. The December 9 survey found 55 code ConfigMaps.
      Six more held build contexts: two notebook Dockerfiles and four `buildctx-*` archives.
      All 61 are archived in
      [k8s/archive/configmaps/2026-12-09/](k8s/archive/configmaps/2026-12-09/README.md). The 56
      ConfigMaps outside Helm now hold only parameters or are gone.
      [Inventory](tmp/tasks/dev/configmap-code-inventory-1209/README.md)
  - [x] Stop the CVAT chart from rendering its three Redis and ClickHouse script ConfigMaps,
        and remove the `CVAT_DATABASE_SCRIPTS_IMAGE` rollback.
  - [x] Stop the JupyterHub chart from rendering `jupyterhub_config.py` and `z2jh.py` into the
        `hub` ConfigMap.
  - [x] Remove the legacy `ihv-image-runner-gitlab-runner` ConfigMap in the runner
        post-renderer.
  - [x] Build the code of the four repo sources into images: the Nerfstudio submit script, the
        regional S3 copy Job and its commands, the PostGIS writer guard, and the notebook build
        context sync.
  - [x] Stop the `k8s` upload mode of `splat/scripts/upload_buildctx_from_archive.sh` from
        putting a build-context archive into a ConfigMap. Archive and remove the four
        `buildctx-*` ConfigMaps that earlier uploads left in `ihv-cenic`.

- [x] Run a second simplify/docs pass of up to 25 slices. Prefer refactors that give one
      concept one owner across modules. Commit each slice after its focused tests pass. Run the
      full suite at the end. All 25 slices are pushed, and the full gate passed at `281bfea8`.
      [Plan](tmp/tasks/dev/simplify-pass-1209b/README.md)

- [x] Run a third simplify/docs pass of up to 25 slices. Prefer refactors at module scale: one
      owner for each concept across modules, and package boundaries that match ownership.
      Commit each slice after its focused tests pass. Run the full suite at the end. The
      candidates ran out after 17 slices. The full gate passed at `969e145b`: 8363 main tests,
      175 Dagster tests, and the npm and Mac shell checks. All 17 slices are pushed.
      [Plan](tmp/tasks/dev/simplify-pass-1210/README.md)

- [x] Run a fourth simplify/docs pass of up to 25 slices. The last three slices moved the
      shared GPS parsers, ThingsBoard dashboard commands, and planar polygon functions to their
      owners. The full gate passed on December 11 with 8,363 main tests and 167 Dagster tests.
      [Plan and results](tmp/tasks/dev/simplify-pass-1211/README.md)

- [x] Continue the fourth simplify/docs pass from slice 16 to at most slice 25. The ten slices
      moved shared contracts, helpers, and steps into the packages that own them. Two-way
      imports between ingestion folders fell from 15 to 3.
      `tests/ingestion/test_package_direction.py` and the leaf guard keep the new directions.
      The full gate at `72c39728` passed lint, 8,373 main tests, and 167 Dagster tests. The
      only failures were the two PostGIS tests, which `4a5a089e` fixed. Then `6cc20a3e`,
      `8ce17b97`, and `17336e4c` removed the last three cycles: media and sorting, catalog and
      spatial, and intake and sorting.
      [Plan and results](tmp/tasks/dev/simplify-pass-1211/README.md)

- [x] Build and pin the sorter, Dagster, and sensor-reconciliation images for the fourth
      simplify/docs pass. Pipeline 97347 at `1ee0a030` built all three. The sorter `702d48d3`
      and sensor-reconciliation `fa1c3708` passed smoke Jobs in the cluster. The Dagster
      `75f0a426` passed its published-image import check. The sorter CronJob and the Dagster
      webserver, daemon, and run launcher use the new digests from December 11. The
      reconciliation pin applies to the next on-demand Job.
      [Evidence](tmp/tasks/dev/close-open-items-1211/README.md#image-pins)

- [x] Move the sorter and Dagster image pins to a file outside their build contexts, so a pin
      commit does not rebuild the Dagster image. `ingestion/deploy/runtime-images.env` holds
      both pins. The sorter launchers read it when no caller sets `SORTER_IMAGE`.
      `render_dagster_manifest.sh` fills the three image fields in `dagster.yaml` for
      `kubectl diff` and `kubectl apply`. A pin edit leaves both input hashes unchanged.
      [Evidence](tmp/tasks/dev/runtime-image-pins-1212/README.md)

- [x] Run a fifth simplify/docs pass of up to 25 slices. Prefer refactors at module scale: one
      owner for each concept, deep modules in place of shallow families, and package boundaries
      that match ownership. Commit each slice after its focused tests pass. Run the full suite
      at the end. All 25 slices are committed, and the full suite passed on the last one. The
      plan lists the items that wait on our decisions and the images whose code moved.
      [Plan](tmp/tasks/dev/simplify-pass-1212/README.md)

- [x] Run a sixth simplify/docs pass of up to 25 slices. Prefer refactors at module scale: one
      owner for each concept that several modules implement on their own, and deep modules in
      place of parallel copies. Commit each slice after its focused tests pass. Run the full
      suite at the end. [Plan](tmp/tasks/dev/simplify-pass-1213/README.md)
  - [x] Land 11 slices and one repair, then stop when the candidates ran out. The full gate at
        `ce01398b` passed: 8,598 main tests, 309 Dagster tests, `make lint`, and the Mypy gate.
  - [x] Decide on the images, the Mac bundles, the folder splits, and the deletion candidate.
        We approved all of them on December 13. The follow-up item below owns the work.

- [x] Run a seventh simplify/docs pass of up to 25 slices. It stopped after 21 slices, because
      the candidates ran out. On December 16 we approved candidates 6, 16, and 20 and the
      deletions, and the next item carries them out. The closing full main suite passed 8,980
      tests on a rerun, and the Dagster suite passed 309.
      [Plan](tmp/tasks/dev/simplify-pass-1215/README.md)

- [WAIT] Review the ExifTool pin each quarter. Run `python3 -m dev.tools.check_exiftool_pin`.
  When CPAN has a newer production release, read its change notes for tags that our code reads,
  such as GPS, dates, and DJI or Insta360 tracks. Then set the new version and SHA-256 in
  `dev/install/install_exiftool.sh`, and build the Dagster and sorter images to qualify it.
  Wait: the next review, about March 16, 2027.

- [x] Carry out our December 16 decisions on the seventh simplify/docs pass.
      [Decisions](tmp/tasks/dev/simplify-pass-1215/README.md#december-16-decisions)
  - [x] Candidate 20: move the Mac Studio watchdog into `storage/scripts/mac_watchdog/` and
        `storage/macos/`, and redeploy it on the Mac Studio.
  - [x] Deletions: save the 3 live RBAC objects of the image-archive publisher, then delete
        them and the publisher files.
  - [x] Keep each manual sensor export and Weather.gov script that still works and duplicates
        no module. Delete the others.
  - [x] Candidate 16: keep package paths in the 4 flat-copy folders. Rebuild the InfluxDB
        runtime and s3-mirror images, and switch their 11 manifests to the new commands.
  - [x] Candidate 6: give the six in-cluster image builders one build flow.
  - [x] Pin an ExifTool release that stays downloadable. The Dagster build in pipeline 98142,
        the first run of the shared build flow, failed: SourceForge and exiftool.org keep only
        the 10 newest releases, and the pinned 13.59 is gone from both. It was a development
        release, so CPAN never had it, and BackPAN has no copy. So no Dagster, sorter, or I360
        MediaSDK image could build. The fix pins 13.68, the newest CPAN release, which BackPAN
        keeps for good. The installer tries CPAN, then BackPAN, and the I360 image now uses it
        too. Three upstream sources gave the same SHA-256 for 13.68. Changes since 13.59 that
        touch our inputs: timed GPS for more DJI models (13.60), DJI `NRSetting` renamed to
        `NoiseReduction` (13.61, which no code reads), and Insta360 X6 trailer patches (13.64).
        No cache keys on the ExifTool version, so a rebuild reprocesses no media. Pipelines
        98173 and 98185 built the Dagster and sort-unsorted images with the new pin. The
        deployed images keep 13.59 until their next rollout.

- [x] Check the December 16 runs of `qdrant-snapshot-east` at 03:43 UTC and
      `direct-odm-state-backup-east` at 04:31 UTC. Both failed on December 15 during the West
      CephFS stall. The snapshot found Qdrant down, because the Qdrant restart took it down
      seven times while `ihv-mcp` could not mount West CephFS. The ODM backup mounts West
      CephFS.
      [Logs](tmp/tasks/dev/pass6-followups-1213/alert-audit-backup/qdrant-snapshot-east-1215.log)
      Done December 16: Jobs `qdrant-snapshot-east-29956543` and
      `direct-odm-state-backup-east-29956591` both succeeded, and the stale alert of the ODM
      backup recovered at 04:37 UTC.

- [x] Do the work we approved after the sixth simplify pass: delete the unused urllib3 adapter,
      split `storage/scripts` and the `sensors/influxdb` notebook modules into subfolders,
      build, pin, and apply the images with changed code, and reinstall the Mac bundles. Done
      December 15. [Plan](tmp/tasks/dev/pass6-followups-1213/README.md)
  - [x] Delete `install_urllib3_service_account_ssl_context`, its marker, and its test.
  - [x] Split `storage/scripts` into subfolders by role: `nightly_upload/`, `preupload/`,
        `locks/`, `s3_mount/`, `s3_admin/`, and `regional_reports/`. The three ChirpStack
        readback tools moved to `chirpstack_readback/` on December 14, in the commit that
        builds the alert-audit-backup image, because the readback Job runs
        `archive_readback.py` by path from the pinned image.
  - [x] Split the sensor-notebook modules out of the `sensors/influxdb` root. The 12 generator
        modules moved to `sensors/influxdb/notebook_generation/`. The runtime modules stay,
        because saved notebooks in JupyterHub homes import them by path.
  - [x] Build, smoke-test, pin, and apply each image. Send the Splat session the live Dagster
        digest. All eight images are live. The 34 failure runtime consumers moved to `5774be45`
        at 09:19 UTC on December 14, and the 11 backup CronJobs moved to alert-audit-backup
        `60da3439` at 09:35 UTC.
        [Record](tmp/tasks/dev/pass6-followups-1213/README.md#8-alert-audit-backup)
  - [x] Reinstall the Mac monitor and ChirpStack watchdog bundles. Both run the pushed code
        from 03:12 UTC on December 14.
        [Record](tmp/tasks/dev/pass6-followups-1213/README.md#mac-bundles)
  - [x] Reinstall the Mac nightly-upload bundle. Done at 16:05 UTC on December 14. A plan-only
        upload selected 0 files, and a dry run of the pre-upload reconciler planned the same 2
        moves as the 10:00 UTC run.
        [Record](tmp/tasks/dev/pass6-followups-1213/README.md#mac-bundles)
  - [x] Record the first runs on failure runtime `5774be45` and alert-audit-backup `60da3439`,
        and the first nightly upload on the new bundle. All first runs passed, except two
        during the West CephFS stall from 02:00 to 06:08 UTC on December 15. The Qdrant East
        snapshot at 03:43 UTC found Qdrant down, and the ODM East backup at 04:31 UTC reached
        its 600-second deadline with no Pod. The nightly upload at 10:00 UTC passed and
        selected 0 files.
        [Runtime](tmp/tasks/dev/pass6-followups-1213/README.md#7-failure-runtime) and
        [backups](tmp/tasks/dev/pass6-followups-1213/README.md#8-alert-audit-backup)
  - [x] Move the old flat copies in `~/Library/Scripts/ihv/` on the Mac aside. First reinstall
        the upload-bisync runner, which still loads the flat
        `storage/scripts/local_operation_lock.py`. Done December 14. The runner reinstalled at
        17:32 UTC, and 44 entries (88 files) moved to a backup folder at 17:45 UTC. The import
        check and the next bisync run passed.
        [Record](tmp/tasks/dev/pass6-followups-1213/README.md#mac-bundles)

- [ ] Find what moves two files back each day, so the nightly pre-upload reconciler stops
      moving them again. On December 12, 13, and 14 it moved the same two files,
      `DJI_202512131639_004_Timestamp.MRK` and `DJI_20260219124908_0001_D_point0.MP4`, into
      `probably dupes - m3m/`. On December 15 the source of both moves was the quarantine
      folder of December 14, so the reconciler moves its own last quarantine copy again.
      [Record](tmp/tasks/dev/pass6-followups-1213/README.md#mac-bundles) and
      [moves](tmp/tasks/dev/pass6-followups-1213/mac/reconcile-moves-1215.log)

- [x] Finish the reorganization items that waited on our decisions. We chose to rename `GIS/`
      to `gis/` and `yolo/` to `vision/`, and to keep the name `splat/`. We cleared the live
      deploys that the waiting moves need. All subtasks are done. Done December 14. All six
      CVAT and ODM backup runs on alert-audit-backup `a3bd0770` succeeded, from the ODM East
      run at 04:31 UTC to the ODM S3 run at 09:11 UTC. The S3 run wrote 158 files and
      35,980,729 bytes in 57 seconds. [Runs](tmp/tasks/dev/followups-1212/backup-runs-1214/)
      [Plan](tmp/tasks/dev/followups-1212/README.md)
  - [x] Teach the file-move tool the edits we made by hand. `dev.tools.move_paths` now moves
        folders and any file type, and it does the edits we made by hand.
  - [x] Rename `GIS/` to `gis/`, then rebuild, pin, and deploy each image that copies it. Done
        December 13. Pipeline #366 built Dagster image `71bb0c0b` from `b4410c12`, which also
        has the split. Dagster runs it, and imports `gis` from `/workspace/gis`. We rolled back
        the first try with `7bff0892` from #365, because three SDSC West nodes could not pull
        it. [Deploy log](tmp/tasks/dev/followups-1212/dagster-deploy-1213.log)
  - [x] Rename `yolo/` to `vision/`, then rebuild, pin, and deploy each image that copies it.
        Done December 13. Pipeline #365 built the four CVAT images from `5b74fc23`. The gateway
        and the semantic launcher run the new digests and import `vision.*` from
        `/app/vision/`. The parked SAM3 and YOLO26 shims have the new digests at 0 replicas.
        The launcher also moved to West, as `bff35c29` asks. The CVAT server keeps its pin,
        because the two files that its image copies did not change.
        [Deploy log](tmp/tasks/dev/followups-1212/cvat-deploy-1213.log)
  - [x] Split `ingestion/dagster/`, then apply `dagster.yaml` and pin the new image. Done
        December 13. Pipeline #366 built operations image `deec137f` and Dagster image
        `71bb0c0b` from `b4410c12`. We pinned both and applied `dagster.yaml` and the run-pod
        health CronJob together. The upload watcher reads its mounted
        `upload_watcher/scaling.py`, and the 17:50 UTC health run passed both checks. Drift
        is 0. [Deploy log](tmp/tasks/dev/followups-1212/dagster-deploy-1213.log)
  - [x] Split `storage/recovery/`, then apply the backup CronJobs and pin the new images. Done
        December 13. Pipeline #365 built alert-audit-backup image `a3bd0770` from `5b74fc23`.
        The 11 backup CronJobs in `alert-audit-backup.yaml`, `cvat-backend-backup.yaml`,
        `cvat-coordinated-backup.yaml`, `wal-archive-receipt-check.yaml`, and
        `odm-state-backup.yaml` run it, with their suspend states kept. Drift is 0. The
        alert-audit and WAL receipt runs on it succeeded. One Central run failed because its
        unchanged init image took 15 minutes to pull. The s3-mirror commands keep their paths,
        so its new image needs no manifest change.
        [Deploy log](tmp/tasks/dev/followups-1212/alert-audit-backup-1213.log)
  - [x] Move the weather.gov collector to `sensors/thingsboard/weather_gov/`, then pin its
        image. Done December 13. Pipeline #365 built collectors image `0e4640e1` from
        `5b74fc23`. A smoke Job without credentials qualified it: only the new module imports,
        and its CLI help exits 0 through the failure harness. The CronJob runs that image, and
        its 03:15 PST run wrote 93 KSTS records. The move had rewritten the module names of the
        two older qualification entries, so we restored them.
        [Evidence](tmp/tasks/dev/followups-1212/weather-gov-1213/)
  - [x] Remove the Dagster `map/postgres/__init__.py` touch with the next Dagster deploy. Done
        December 13. The commands without the touch run live with image `75f0a426`. Commit
        `766efb31` allows this, because no Dagster module imports `map.postgres`.

- [x] Check whether `ry-gpu-08` still fails image pulls. On December 13 it failed three Dagster
      image pulls, while the other SDSC West nodes recovered. If it still fails, add it to the
      core-services and dagster-services exclusion profiles with a review date, as `c220de37`
      did for `ry-gpu-06`. [Deploy log](tmp/tasks/dev/followups-1212/dagster-deploy-1213.log)
      Done December 13. It still stalls on some pulls. A fresh 140 MB pull made no progress for
      5 minutes before the kubelet canceled it, and the retry took 4.9 seconds. The node was
      already in `core-services` and `dagster-runs`. We added it to `dagster-services`, and the
      sync added it to the Dagster webserver and daemon. Each takes the exclusion at its next
      apply. [Probes](tmp/tasks/dev/ry-gpu-08-pull-1213/README.md)

- [x] Strip macOS metadata from the build contexts of three builders.
      `k8s/images/build_support_image_in_k8s.sh`,
      `vision/scripts/build_cvat_runtime_image_in_k8s.sh`, and
      `map/scripts/build_i360_media_sdk_image_in_k8s.sh` now archive with `COPYFILE_DISABLE=1`
      and exclude `._*` and `.DS_Store`, as the Dagster and runtime builders do. A test checks
      the archive line of every image builder. A sorter context built on the Mac now matches
      the clean worktree.
      [Evidence](tmp/tasks/dev/runtime-image-pins-1212/README.md#follow-up-builder-tar-flags)

- [x] Update the sibling `mcp` repo when its `IHV_REF` moves past `056b6938`, which moved the
      Kubernetes shell libraries to `k8s/`. MCP `782aecd` moves `IHV_REF` to `1271ef52`, which
      also moved the review image pipeline to `k8s/images/`. It changes the two
      `kubectl_runtime.sh` lines, the `manifest_rendering.sh` path, and the `k8s.images`
      imports. The MCP tests and the plans for all three MCP images pass against a clean IHV
      checkout at `1271ef52`. Both commits are on their remotes.
      [Evidence](tmp/tasks/dev/close-open-items-1211/README.md)

- [x] Give the five remaining `storage/scripts/align_local_sorted_to_s3_*` modules names that
      match their only user, the Mac nightly pre-upload reconciler. Done December 14.
  - [x] Merge the five modules into
        `storage/scripts/preupload/preupload_reconcile_sorted_plan.py`.
        `preupload_reconcile_sorted.py` runs the plan, and the installer copies the new file. A
        plan is always a move, so `MovePlan` lost the other action names, the optional fields,
        and the skip branch of the retired manual command. The plan CSV and the plan counts
        stay the same. The review-action plan and moves files keep their
        `align_local_sorted_to_s3_` names.
  - [x] Run the Mac installer again, so the nightly upload gets
        `preupload_reconcile_sorted_plan.py`. Done at 16:05 UTC on December 14 with
        `storage/macos/install.sh --only-nightly`. A dry run of the reconciler ran the sorted
        alignment from the new module and passed. The installer does not remove old files, so
        the five old modules and `align_local_sorted_to_s3_folder_structure.py` stay on the Mac
        with the other flat copies. Nothing imports them.

- [x] Rebuild and pin the images that hold code from the December 9 simplify pass. Each slice
      kept behavior, so the running images stay correct until then. The
      [image map](tmp/tasks/dev/simplify-pass-images-1209/README.md) lists each image, the
      three Mac installations, and the slices that changed them. Rebuild
      `ihv-alert-audit-backup` only after the rollout of build `2e09ce4c` ends. The second pass
      ended at `0709f692` on December 10, and `b078e4d8` narrowed the Dagster and sorter lists.
      Build one image for each push, and pin each image's consumers before the next build.
      Restart Dagster only outside its writer runs.
      [Rebuild record](tmp/tasks/dev/simplify-rebuild-1210/README.md) Done December 15, when
      the last first runs on `498566eb` were recorded.
  - [x] Pin the CVAT semantic launcher `e16af528` from pipeline 97094, and remove its
        `SEMANTIC_WORKER_SOURCE` setting. Live from 17:25 UTC on December 10, and `/healthz`
        answers 200.
  - [x] Pin the sensor-store reconciliation image `687352cf` from pipeline 97098 in
        `sensors/config/runtime-images.env`. Its two Job templates run only on demand.
  - [x] Pin the collectors image `e9980625` from pipeline 97099 on the PurpleAir Deployment and
        the weather.gov CronJob. Live from 17:50 UTC on December 10.
  - [x] Record the first weather.gov run on `e9980625`. The 18:15 UTC run wrote 108 of 109
        observations, the same pattern as the old image.
  - [x] Pin the sorter image `0310908c` from pipeline 97100 as the `SORTER_IMAGE` default, and
        install it on `ihv-sort-unsorted-nightly` at 17:59 UTC on December 10.
  - [x] Record the first nightly sorter run on `0310908c`. The 09:00 UTC run on December 11
        passed from 09:00:18 to 09:02:14 UTC. Its Pod was gone by 15:40 UTC, so only the Job
        status stays.
  - [x] Pin the influx runtime image `29f39360` from pipeline 97102 on the three watchdog
        CronJobs in `nrp-thingsboard`. Live from 18:13 UTC on December 10. The bridge needs our
        approval.
  - [x] Record the first watchdog runs on `29f39360`. All three passed at 18:37 UTC on
        December 10.
  - [x] Pin the operations image `e6df87c7` from pipeline 97104 on the consumers whose files
        changed: the three regional S3 report Jobs, the standalone Nerfstudio Job, and the
        `ihv-cluster-node-review` CronJob, live from 18:25 UTC on December 10.
  - [x] Record the first node review run on `e6df87c7`. The 16:00 UTC run on December 14 passed
        from 16:00:22 to 16:00:56 UTC on `rci-tide-cpu-05.sdsu.edu`, and it found no due node
        or process review. [Run](tmp/tasks/dev/node-review-e6df87c7-1214/README.md)
  - [x] Pin the next operations build on `map-dagster-run-pod-health`. A failed GraphQL request
        now names its error class, for example `TimeoutError`, and still hides the host.
        Pipeline 97458 built `cf84a471` from `99ed7814`. A guarded patch moved only the
        operations container at 22:04 UTC on December 12, and the 22:10 UTC run passed. The
        init container stays on `322a63b4` until the move to `498566eb` below.
        [Pin](tmp/tasks/dev/run-pod-health-pin-1212/README.md)
  - [x] Qualify the failure runtime `322a63b4` from pipeline 97106. The rclone, Python, and
        digest sender probes passed, and no message went out.
        [Qualification](tmp/tasks/dev/failure-runtime-qualify-1210/README.md)
  - [x] Move every failure runtime consumer to `322a63b4` with
        `k8s.images.update_failure_runtime_image` and guarded live patches. `edd81226` pins the
        38 references, and MCP `1e2ac4d` pins its two restart senders. The 34 live objects
        moved in five groups from 05:55 to 15:44 UTC on December 11, and all 34 read back on
        `322a63b4`. The first runs of Groups 1 to 3 passed, except the ChirpStack archive
        dead-man, which reports the Mac delivery backlog as before.
        [Move](tmp/tasks/dev/failure-runtime-qualify-1210/move/README.md)
  - [x] Record the first runs on `322a63b4` of the daily copies, the CVAT backend backups, the
        sorter, and the restart senders. On December 12, nine of ten first runs passed: the
        S3-to-CephFS copy, both regional S3 copies, the Dagster artifact and Qdrant East
        copies, the CVAT backend West and East backups, the JupyterHub proxy restart, and the
        sorter. The CVAT backend Central image pull ran out of time. On December 13 all eight
        restart senders passed from 02:00 to 05:07 UTC, and the CVAT backend Central backup
        passed at 06:17 UTC.
        [First runs](tmp/tasks/dev/failure-runtime-qualify-1210/move/first-runs-1212/summary.txt)
        [December 13](tmp/tasks/dev/failure-runtime-qualify-1210/move/first-runs-1213/summary.txt)
  - [x] Move the other live failure runtime consumers to `498566eb`, which passed the wrapper,
        digest, and Lease probes on December 12. Guarded patches moved the 32 live objects in
        five groups from 08:15 to 08:24 UTC on December 13. All 34 live consumers then read
        back on `498566eb`, and MCP `c0f4c95` pins its two restart senders. The frequent first
        runs passed, except the ChirpStack archive dead-man, which reports the Mac delivery
        backlog as before. [Move](tmp/tasks/dev/failure-runtime-move-498566eb-1213/README.md)
  - [x] Record the first runs on `498566eb` of the weather.gov run, the digest, the hourly and
        daily backups, the daily copies, the sorter, and the restart senders. Groups 1, 3 and 5
        passed. In group 2 only the ChirpStack archive dead-man failed, with the Mac delivery
        backlog as before. In group 4 the proxy restart passed on `498566eb`, and the other
        restart senders first ran on `5774be45` after the move of December 14. Seven passed on
        December 15. The Qdrant restart failed because `ihv-mcp` could not mount West CephFS
        during the stall. `map-postgis-restart` stays suspended.
        [Groups](tmp/tasks/dev/failure-runtime-move-498566eb-1213/README.md#groups)
  - [x] Move the backup CronJobs that run `ihv-alert-audit-backup@sha256:2e09ce4c…` to
        `35edb33c` one region at a time, as with `2e09ce4c`. Do not run the backups by hand,
        because they prune older copies. Guarded patches moved the three alert-audit backups on
        December 11, the CVAT backend West, coordinated East, and East backups on December 11
        and 12, and the CVAT backend Central backup at 07:57 UTC on December 13. Each region's
        first run passed with the same result fields, and Central's first run is at 06:17 UTC
        on December 14. The repository now pins `35edb33c` on all seven.
        [Rollout](tmp/tasks/dev/alert-audit-35edb33c-1211/README.md#step-4-cvat-backend-central-and-east)
  - [x] Pin the Dagster image `bd2a78ca` from pipeline 97108 on the webserver, the daemon, and
        the run Jobs. Live from 19:26 UTC on December 10. The first Pods landed on the unstable
        node `k8s-haosu-09`, so the `dagster-services` profile now excludes it. The
        `dagster-runs` profile now excludes `ry-gpu-08`, where four run Pods failed with
        `exec format error`. [Dagster](tmp/tasks/dev/simplify-rebuild-1210/README.md#8-dagster)
  - [x] Record the first Dagster run Job on `bd2a78ca`. The `map_direct_odm_batch_job` run
        `03d0fcfb` ran on `exp-19-09` from 21:20 to 21:23 UTC on December 10 and passed.
        [First run](tmp/tasks/dev/simplify-rebuild-1210/README.md#8-dagster)

- [x] Find why the first ChirpStack East copy after the Mac delivery stops at its deadline. On
      December 3, 11, and 13 the 09:30 UTC run stopped at 30 minutes. On December 13 it stopped
      in its reads of the 1.38 GB Mosquitto backup, which take less than 6 minutes at the 8
      MiB/s limit. [Finding](tmp/tasks/sensors/chirpstack-east-deadline-1213/README.md) Closed
      December 14 without a cause, because the stop did not recur. The 09:30 UTC run passed in
      8 minutes 9 seconds, and its 15 rate lines show 8 MiB/s through the Mosquitto copy and
      re-read. The rate lines stay live, and the daily data-protection check reports a later
      stop with its log.
  - [x] Print one dated `rclone` rate line each minute for each read. The wrapper saves them
        with a stopped run. Live from 11:11:57 UTC on December 13, and the 11:30 UTC run
        passed.

- [x] Let the ChirpStack East copy use the newest UTC day that has all three dumps. An extra
      Mac archive backup at 03:40 UTC on December 14 wrote a December 14 integration dump while
      the other two were from December 13, so the 04:30 to 08:30 UTC runs failed and alerted.
      The copy now verifies the newest UTC day that has both dumps and all three service-state
      files, and the 2-day freshness limit for East retention reads that day. Live from 16:54
      UTC on December 14. The first run at 17:30 UTC on December 14 passed with set
      day 20261214. [Change](tmp/tasks/sensors/chirpstack-east-complete-day-1214/README.md)

- [WAIT] Daily: run the data-protection Job check with `--log-dir`. Record each new failed or
  late Job in its task, with the saved logs. The check sends no message. Earlier checks:
  [December 10](tmp/tasks/dev/data-protection-check-1210/README.md),
  [December 10 afternoon](tmp/tasks/dev/failed-jobs-1210-pm/README.md),
  [December 11](tmp/tasks/dev/data-protection-check-1211/README.md),
  [December 12](tmp/tasks/dev/data-protection-check-1212/README.md),
  [December 13](tmp/tasks/dev/data-protection-check-1213/README.md) and
  [December 14](tmp/tasks/dev/data-protection-check-1214/README.md). The December 15 check at
  11:30 UTC found 7 failed Jobs and no late Job. One East alert-audit backup lost DNS, and two
  WAL receipt runs stopped at their limits. Later runs of both passed. The Qdrant snapshot
  failed because the Qdrant restart retried seven times while `ihv-mcp` could not mount West
  CephFS. The December 16 snapshot item owns that follow-up.
  [Check](tmp/tasks/dev/data-protection-check-1215/README.md) The December 16 check at 16:50
  UTC found only the known manual East mirror failure. No data-protection Job failed after
  December 15. The CVAT TLS check and the failed-Job archive reached their deadlines on
  `k8s-haosu-03` and `k8s-haosu-07` during container start, so the TLS check now avoids both.
  [Check](tmp/tasks/dev/data-protection-check-1216/README.md) Wait: the December 17 run, after
  the Mac Studio backup at 09:20 UTC.

- [WAIT] Recover the full SRT sidecars of B-North clip 0005 from July 23,
  `DJI_20260723141823_0005_{D,F}_point187.SRT`. Both copies in
  `IHV/SORTED/BLOCKS/B-North/2026-07-23/m3m/DJI_202607231342_008/` stop at 1 MiB, and the `_D`
  sidecar ends inside record 2,834 of about 3,865. A listing of all 1,984,876 objects in the
  bucket found no other copy. The missing records cover the return and landing, so the Splat
  frame selection loses no sensor pass. Wait: an original copy from the flight's SD card or
  upload computer, which only we can supply.
  [Record](tmp/tasks/splat/route-frames-1213/README.md#truncated-sidecar)

- [x] Warn when a DJI SRT sidecar is cut short. The sorter warned only at a 4 MiB multiple, so
      it missed the two 1 MiB B-North sidecars of clip 0005 on July 23. It now warns at any 1
      MiB multiple and when a DJI sidecar ends inside its last record. The warning comes with
      the next sorter build.
      [Record](tmp/tasks/splat/route-frames-1213/README.md#truncated-sidecar)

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

- [WAIT] Repeat the alert-audit create-only PUT in code if Central read timeouts recur. On
  December 3 one Central run failed after three 30-second read timeouts. Botocore's own retry
  handler ends a timeout after three requests, so the retry hook cannot extend it. The HTTP 412
  check makes a repeated create safe.
  [Read-timeout limit](tmp/tasks/dev/alert-audit-day-1203/README.md#longer-wait-for-central-http-503)
  At 22:21 UTC on December 4 one Central run stored and verified its archive, then failed the
  anonymous privacy check with a refused connection. That check repeats only HTTP 503. The next
  two runs passed. If this recurs, also repeat a refused connection in that check.
  [Log](tmp/tasks/dev/data-protection-check-1205/README.md) Wait: another Central read timeout
  or refused connection failure.

- [WAIT] Wrap the Central InfluxDB snapshot and check CronJobs if a started command loses its
  log again. 17 active CronJobs run no failure-logging wrapper, so the failed-Job sweeper is
  their only capture. A deadline failure deletes the running Pod, so the bundle keeps only
  events. In the seven days to December 4, 8 of 54 deadline failures started their command and
  lost its log. Seven were Central InfluxDB Jobs during the December 3 mount stall. Every
  failure since the sweeper started on December 2 has a bundle. A wrapper needs a new S3
  credential in `nrp-thingsboard` and a grace of about 42 seconds, up from 30.
  [Audit](tmp/tasks/dev/unwrapped-cronjobs-1204/README.md) Wait: another started command that
  loses its log.

- [WAIT] Move the JupyterHub chart to its first stable 5.x release, so the hub and the user
  servers run the same major version. The December 7 notebook images run JupyterHub 6.2.0 in
  the user server, and the hub runs 5.5.5. A local test passed that pair, and only a version
  warning differs.
  [Version check](tmp/tasks/dev/jupyter-profile-move-1207/README.md#hub-and-single-user-versions)
  If the chart's two hub Python files change, the deploy script stops. Then update the copies
  in `notebooks/hub_chart_scripts/` and their `NOTICE`, rebuild the operations image, and pin
  its new digest. Remove the schema overlay when the new hub image ships the string version.
  Wait: a stable chart with JupyterHub 6. On December 7 the chart repository lists only 5.0.0
  development builds with JupyterHub 6.2.0. Check the repository once a week. At 17:05 UTC on
  December 11 it still listed only 5.0.0 development builds, the newest
  `5.0.0-0.dev.git.7653.h13bce12d`. The newest stable chart is 4.5.0 with JupyterHub 5.5.5,
  which the hub runs.

- [x] Confirm the owner's admin access at the first sign-in after Helm revision 57. Since that
      revision, only the CILogon `sonoma.edu` domain rule admits the owner. The owner signed in
      at 17:12 UTC on December 11 on revision 62 and opened `/hub/admin`. The hub database
      gives that user the admin flag and the `admin` role.
      [Sign-in](tmp/tasks/dev/jupyterhub-admin-users-1207/README.md#first-sign-in)
