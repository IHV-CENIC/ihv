# Eighth simplify/docs pass (December 18)

Goal: up to 25 slices. Prefer refactors at module scale: one owner for one concept that several
modules implement on their own, and deep modules in place of shallow families. The seventh pass
stopped when its candidates ran out, so this pass looks first at the code added since then: the
image pin tools, the node exclusion registry and the live drift report, the Mac landing and
Nextcloud push, and the map database retirement. Docs slices make the guides agree with the
code. Each slice keeps behavior on reachable paths, runs its focused tests, and gets its own
commit. The full suite runs at the end. Delete code only with our approval.

Baseline: `323f32b6a`. The Splat session edits `splat/` and `ingestion/workflows/` many times a
day, so this pass leaves those folders alone. Slices that change code in an image or a Mac
bundle go into the image list at the end of this file. We push with `-o ci.skip`, so no slice
rebuilds an image by itself.

## Evidence

- `dev/analysis/single_statement_duplicates.py` finds 7 one-statement groups, most of them in
  the kept SAM3 trial scripts. Function-level duplication stays low, so this pass looks for
  concepts that several modules own.
- Three read-only surveys covered the code added since December 15: the image and pin tools,
  the Kubernetes operations code, and the storage and Dagster code. We checked each claim in
  the code before we used it.

## Candidates

Status: `[ ]` open, `[/]` active, `[x]` done (commit), `[SKIP]` with the reason, `[WAIT]` with
the decision it needs.

1. [x] One owner for the digest checks in tests (slice 1). About 30 tests checked an image
       digest in their own way, from before `assert_pinned` existed. No image stages tests, so
       the December 15 blocker of the one-owner candidate does not apply to them.
2. [x] One list for the monitored CronJobs (slice 2). The stale rule wrote each name 3 times,
       once per branch, and the inventory test kept a fourth list by hand.
3. [x] Node exclusions of the semantic launcher from the registry (slice 3).
       `vision/semantic_launcher/jobs.py` wrote the `sam3-gpu` hosts itself, so the registry
       was not the only source of node exclusions.
4. [x] Docs that still described the deleted map database objects (slice 4).
5. [x] Delete the Certificate `map-postgis-native-server` and the client quarantine
       NetworkPolicy of `map-postgis-west`, live and in the repository. We approved this on
       December 18. No Pod, workload, or Cluster named the server Secret, and the policy
       selected no Pod. We deleted the Certificate (UID `7f78d81d`) and the policy (UID
       `7122f29d`) at 20:30 PT on December 18. cert-manager does not own the Secret
       `map-postgis-native-server`, so it stays until we decide. The CA and replication
       Certificates stay, because the recovery Clusters use them.
6. [SKIP] One owner for the Mac rclone file-list copy. `media_landing.py`, `nextcloud_push.py`,
   and `upload_metadata.py` each build a `--files-from-raw` copy. Blocker: they share only the
   temporary list file. Their flags differ on purpose: S3 upload concurrency, the
   `--backup-dir` hold of the push, `--no-check-dest` of the nightly, and the Nextcloud
   excludes. One owner would pass each flag through and add a module to two more Mac bundles.
7. [x] One owner for the landing ledger (slice 5). `media_landing.py` wrote the `landed` table,
       `nextcloud_push.py` read it with its own SQL and its own copy of the `landed:` prefix,
       and its test built a ledger through private helpers.
8. [x] Delete the one-off Dagster release helpers
       `ingestion/dagster/diagnostics/alerts/deploy.py` and `admitted_queue/deploy.py`. We
       approved this on December 18. Each read a release file under `tmp/` and rewrote the
       Dagster pins with its own regex, which `image_pins update` now does. Candidate 53
       records the module they left without a caller.
9. [x] Delete the scripts in `security/operations/` that nothing references. We approved this
       on December 18. A scan found 11 scripts that no tracked file outside the folder names,
       by path or by bare file name, and that no kept script imports. The tested scripts, their
       imports, and the README stay. A first scan matched only paths and picked 8 scripts that
       tests run by bare name. The full suite caught it before the push, and we restored them.
10. [x] `storage/README.md` drift (slice 6).
11. [WAIT] Merge the TLS reload module into the TLS service. Wait: the `--tls-only` TODO item,
    because the CVAT values name the module path.
12. [WAIT] Retire the Nextcloud temp-file audit. Wait: our decision, because the desktop client
    is quit but not uninstalled, and the audit walk also writes the sidecar state.
13. [SKIP] Build the S3 clients of the nightly upload and the mirror through
    `common/s3/client.build_s3_client`. Blocker: those sites count `total_max_attempts`, and
    the helper sets `max_attempts`, so a move changes the retry counts.
14. [SKIP] One owner for the four "publish a private archive and its receipt" paths. Blocker:
    their receipt, key, and retention formats differ, and each runs a live backup.

15. [x] Delete `sensors/diagnostics/rf_attribution/`, the 13 files of the September 9 RF
        attribution. We approved this on December 18. Their input
        `2026-09-09-sensor-rf-summary.json` is gone, and `read-sink.py` ran SQL in Pod
        `map-postgis-0`, which we deleted.
16. [x] Dead doc links to deleted records under `tmp/` that git history holds (slice 7).
17. [WAIT] Choose which records our docs may link to. Of the doc links into `tmp/` outside
    `splat/`, 38 reach a tracked record, 427 reach a record that exists only on this laptop,
    and 80 reach a record that no checkout or commit holds. Options: track each linked record,
    link only to tracked records, or keep local links. Wait: our decision. The 80 links then
    get the same rule.
18. [SKIP] Split `storage/scripts/landing/nextcloud_push.py`, 811 lines. Blocker: it has one
    role, the push, and docstrings make up much of its length. A split by database, transport,
    and report would add three modules to the Mac bundle for little locality gain.
19. [x] One place for each rule of the node exclusion registry (slice 8).
        `cluster_node_exclusions.py` wrote its hostname pattern, its profile name pattern, its
        64-bit integer check, and its ready node check two times each.
20. [SKIP] Split `k8s/nodes/cluster_node_exclusions.py`, 686 lines, into a placement module for
    the images and a tool module for marker render and review. Blocker: of 7 commits since
    October 15, only 1 changed the render code alone, and most changed placement, so a split
    would not save image builds. The CronJob of the weekly review and the operations image run
    the module path, so the split would also need a live apply and a build.
21. [x] One reader for the anonymous sensor API (slice 9). The export scripts, the notebook
        client, and the reporting snapshot each read its pages with their own requests,
        retries, and checks.
22. [x] One ThingsBoard database setting for the two replay CLIs (slice 14). `dragino_numeric`
        and `fleet` each carry the same five `--tb-*` options, four `tb_*` fields, and one
        connect call. The map owner `open_postgres_connection` does not fit: it adapts UUID
        columns, and the replay code reads device IDs as text. The reconciliation copy uses the
        primary host, a read-only session, and a secret file on purpose.
23. [WAIT] Choose the exclusion rule of the public export. The export reads the published
    device map, which already passes `sensor_inventory_policy.py`. Its own list adds the
    retired RAK12027 seismic sensor, which the shared policy keeps. Wait: our choice to exclude
    RAK12027 on every surface or only in the export. The eight path constants of the map are
    CLI defaults, so one shared constant would save one line in each module.
24. [x] One owner for the events of a failed Job (slice 10). The sweeper and the alert-driven
        archive each wrote the events of a Job bundle, and only the sweeper kept the events of
        deleted Pods.
25. [x] One GitLab API v4 GET in `k8s/dev/` (slice 11). `check_registry_access.py` and
        `gitlab_registry_v4_client.py` made the same project and repository calls with two GET
        helpers.
26. [x] kubectl calls that bypass `common/io/kubectl.py` (slice 12). Five maintained modules
        that run with the repository on the path now use the owner. The diagnostic records
        under `*/diagnostics/` and `security/operations/`, the scripts that run by path, and
        the SAM3 trial script keep their own calls.
27. [x] Merge the three shallow CVAT shim support modules, and the twin `app.py` of the SAM3
        and YOLO26 shims (slice 13). The two `app.py` files stay as the image entry points, and
        each now gives only its model key, title, and function.
28. [x] `notebooks/README.md` lists two notebooks at the folder root, but they are in
        `workflows/` (slice 15). The contents list now names each subfolder and its role.
29. [x] Guarded S3 changes in `ingestion/review/` and `ingestion/sorting/mismatch/`. The AWS
        CLI path checks the lineage marker by size only (slice 16). The two transports stay
        apart: the review path uses boto3, and the correction path uses `aws s3 sync`.
30. [SKIP] One template for the five Deployment-restart CronJobs. Blocker: a template adds a
    render step before apply, and our December 16 choice keeps manifests literal.
31. [SKIP] One owner to copy a CronJob template into a pinned Job. Blocker: the alert retry and
    the native probe change different fields on purpose.
32. [SKIP] One owner for "pinned upstream source plus patch". Blocker: two copies with
    different inputs, and one is a manifest-driven tool with receipts.
33. [x] Delete `notebooks/k8s/notebook-cephfs-pvc.yaml`. We approved this on December 18. It
        was a byte copy of `storage/k8s/notebook-cephfs-pvc.yaml`, and every doc and notebook
        names the `storage/` copy. The live claim does not change.
34. [x] One owner for the YOLO26 `model.json` record (slice 17). The provenance writer, the
        detector shim, and the semantic launcher each spelled the record fields, and the two
        readers each checked them.
35. [x] Failure bundle files and the CI image receipt by hand (slice 18). The alert archive and
        the failed-Job sweeper wrote `job.json` in two more formats than the capture, and the
        two image pipeline modules wrote their receipt 8 times by hand.
36. [x] One InfluxDB admin flow (slice 19). `rotate_operator_read_token.py` and the PurpleAir
        provisioning each look up a bucket and build an admin context, and
        `public_api/provision.py` has its own urllib client.
37. [x] One reader and writer for `.env.local-archive` (slice 20). The ChirpStack archive
        install, its config render, and the cutover each read or rewrite the file, and each
        sets its mode after the write.
38. [x] (slice 24) One tolerant state read and run-state record for the Mac agents. The
        landing, the push, and the watchdog each read state the same way, and the landing and
        the push build the same record.
39. [x] One temporary Git repository fixture in `tests/dev/` (slice 21). Seven tests build one,
        and only six clear the outer Git variables.
40. [x] Checked S3 reads and uploads in the semantic launcher (slice 22). Two modules read an
        optional JSON object, and two upload and then check the size.
41. [x] (slice 23) The Apogee UV device lookup. Two modules page through every device, although
        `thingsboard_reference_device.find_device` reads one name.
42. [x] (slice 26) The `--postgres-*` options of the two sensor backfill commands. We chose
        option A on December 18: the commands read the `POSTGRES_*` variables, and the options
        go.
43. [x] (slice 25) The JSON reads and writes of `sensors/reporting/` through the shared owners.
44. [ ] Four recovery scripts write their report without `write_recovery_report`.
45. [ ] Private UTC-now stamps in three sensor modules.
46. [ ] One SHA-256 file helper in the alert-audit-backup image.
47. [SKIP] One builder for the CVAT `task create` command. Blocker: the two copies share only
    the argument list, and the gain is small.
48. [SKIP] One option set for the two seed task creators. Blocker: their defaults and checks
    differ, and the gain is about four lines each.
49. [SKIP] One ffmpeg runner. Blocker: the speech-to-text error faces users, the launcher error
    faces operators, and they ship in different images.
50. [SKIP] One dotenv parser. Blocker: a strict parser can break the ChirpStack commands that
    read the shared `.env`.
51. [SKIP] One option set for the Milesight capture commands. Blocker: about four lines each.
52. [ ] The backfill report merger cannot run where it must run. It calls
        `require_incluster_runtime`, but `reconciliation-sources.list` does not stage it, and
        the backfill Job keeps its reports in an `emptyDir` that goes with the Pod. Stage the
        merger, and give the Job reports a place that stays, or delete the merger with our OK.
53. [x] Delete `ingestion/dagster/diagnostics/instance_configmap.py` and its test. We approved
        this on December 18. The two release helpers of candidate 8 were its only callers. The
        Dagster build of `312cda6d8` still holds it, and the next build drops it.

## Progress

- Slice 1: 10 checks only asked for `@sha256:` in an image of a tracked manifest. We removed
  them, because `test_each_image_that_our_files_set_names_a_digest` checks each such image. A
  scan of the 257 tracked YAML files found that the global rule saw each container image except
  the anchored image in `k8s/monitoring/cluster-node-review.yaml`. The scan now reads the image
  after an anchor name. 29 checks that matched an image name in a substring or a regex now call
  `assert_pinned`, which checks the exact name, the tag family, and a full digest. The push
  pipeline test now takes the Caspar base from the pipeline settings, so no test repeats a
  digest apart from the qualified failure runtime. Two code references were split over two
  string parts, so `image_pins` could not see them. Each is one line now, as other modules
  write them. With them, the report shows a second `colmap-runner` digest in use: the Caspar
  base `472bfc27e343` and `splat/images/colmap-runner/Dockerfile.gpu-solvers` at
  `9db7cff03da9`. A probe that changed the NodeODM image to a tag failed its converted test. A
  probe that changed the image of a manifest with a removed check failed the global rule. The
  same 423 tests passed before and after, and 750 image pin, push pipeline, and ODM tests
  passed.

- Slice 2: the recording rule `ihv:cronjob_success_window_seconds` now names each CronJob once,
  with its window, and `IHVCronJobLastSuccessStale` compares each age with that window. The
  windows rest on `ihv:cronjob_present:group`, which has a series for a CronJob with a creation
  time or a last success, as the old branches did. Two rules that record one name fail the
  `promtool` lint, so the windows are one rule joined with `or`. The coverage table is now the
  checked list: a test requires the same CronJobs and windows in the table and the rule, and
  the hand list of 50 names is gone. That test found 3 gaps. `map-dagster-restart` was missing
  from the run-failed rule, which the table says covers every CronJob except the failed-Job
  sweeper. The table had no rows for the two data mirrors and the three alert-audit backups,
  which `IHVAlertAuditBackupStale` watches. A compare with the 57 live CronJobs found one more:
  `qdrant-snapshot-east` runs daily and no rule watched it. It now has a 30-hour window and the
  run-failed and near-deadline rules. A `promtool` replay gave each of the 47 old windows an
  age 60 seconds past it and 60 seconds inside it: all 47 fired and none fired early. Four
  probes failed the new test: a dropped table row, a changed age, a dropped run-failed name,
  and one CronJob in two windows. The 475 monitoring tests passed before and after. Neither
  newly watched CronJob had a failed Job, and both last successes were inside their windows. We
  applied the rule at 17:21:32 UTC. At 17:22, Prometheus held 48 window series, the group rules
  were healthy with no error, and no stale or run-failed alert fired. Of the 57 live CronJobs,
  the 9 without a window are the 4 with dedicated rules, the 3 alert-audit backups with
  `IHVAlertAuditBackupStale`, `ihv-reference-ingest-nightly` with run-failed and near-deadline
  rules only, and the suspended one-off ODM CronJob.

- Slice 3: GPU Jobs of the launcher now get their excluded hosts from `constrain_job_nodes`
  with the `sam3-gpu` profile. The seven SAM3 Job manifests use the same profile. The launcher
  reads the published list from ConfigMap `ihv-node-exclusions` at each Job. A list change thus
  needs a publish and no launcher build. A scan found no other run-time Job builder with fixed
  hosts. The other `NotIn` sites take a retry or operator avoid list.

  The Dagster test checked the reader mount of its daemon and webserver. It also checked that
  its image list does not stage the registry. One support function now runs that check over
  each tracked manifest and each image source list, and the test fixes the 3 reader
  Deployments. The Dagster test keeps the run launcher form, with its Dagster field names.

  The launcher test reads the hosts from the registry, then from a published list with one more
  host. A missing list stops the Job. Six probes each failed a check. They dropped the
  variable, used a `subPath` mount, restored the fixed hosts, left the module out of the
  Dockerfile or the source list, or staged `k8s/config/`.

  The focused tests went from 311 to 314, and the 11 Dagster Pod tests passed. No launcher Job
  existed. We applied the Deployment at 17:33:28 UTC with its current image, which ignores the
  variable. The new Pod read the mounted list with the same 2 `sam3-gpu` hosts, and its health
  check passed. In that Pod, the new placement code ran under the image's Python 3.15.2 and
  gave the same two expressions as the old code. The new code waits for a launcher build in the
  image table.

- Slice 4: five docs and two manifest comments named the deleted map objects as live. The QGIS
  check command read StatefulSet `map-postgis`, and it now reads the writer Cluster. The
  architecture table gave `map-postgis` a PVC. The failure-log example in `k8s/README.md` now
  names StatefulSet `qdrant`. The map README and the replication guide now say that Cluster
  `map-postgis-west` is gone, and that its client quarantine selects no Pod. The guide no
  longer asks us to replace native health checks, because they retired with the native writer.

  The guide linked to the October 11 retirement record, which the October 17 cleanup deleted.
  The guide now names commit `00c2f42ef`, which holds that record. A search for the same fault
  found 305 more such links, which candidate 16 holds. Of the `externalClusters` entries of the
  three map Clusters, only `map-postgis-west` points at a missing Service. The others use the
  live regional aliases. The existing TODO wait holds that removal.

  The live writer still excludes 5 hosts that the December 18 node review released. That drift
  was there before this slice, and the live list is the stricter one. It waits for the next
  coordinated restart. `read-sink.py` stays, because its folder is a deletion candidate.

- Slice 5: `storage/scripts/landing/landing_ledger.py` owns the landing ledger. It creates the
  tables, records seed and landed versions, keeps the tree marks, and gives the push its two
  reads. The `landed:` source prefix is now private to it, so the writer and the reader cannot
  disagree. Before, each module kept its own copy of the prefix. The SQL text is the same,
  including the schema, which an AST compare showed. The push test builds its ledger through
  the public writer now, not through private helpers of `media_landing.py`.

  Three new tests check the contract between the writer and the reader. The reader sees each
  landed version with its tree, in record order and then path order, and never a seed. The
  newest record time counts seeds, as the first push mark needs. The reader cannot write, and
  it never creates a missing ledger. Four probes each failed a check: a changed prefix in the
  writer, a read-write reader, a reader that counts seeds, and a payload list without the
  module. The landing, push, watchdog, and payload tests went from 264 to 267.

  `media_landing.py` went from 553 to 491 lines. Both Mac payload lists stage the new module,
  so each bundle stays whole. The live ledger is on the Mac Studio, so this laptop could not
  compare the old and new reads on real rows. The new code waits for a redeploy of both
  bundles.

- Slice 6: the scripts table of `storage/README.md` had no row for `landing/`, and the
  LaunchAgent table had no row for `com.ihv.nextcloud-temp-audit.plist`. The table's intro
  still said that the folder held only the mounts and the nightly agent. Two new tests now hold
  each table equal to the tracked entries of its folder. A row such as `payloads/<agent>.list`
  counts as its folder. A probe that dropped either new row failed its test.

  The push's dry-run text and docstring said that a dry run can run before the cutover, which
  ended on December 15. They now say that it reviews a sync at any time. The docstring of
  `watchdog_state_checks.py` now names all its users. The 267 landing, push, watchdog, and
  payload tests passed before and after.

- Slice 7: 224 doc links in 58 files pointed at records under `tmp/` that a cleanup deleted.
  Each link now opens the record on GitLab at the last commit that held it, with its anchor. A
  script found that commit as the parent of the delete, checked that it holds the file and is
  on `origin/main`, and chose `blob` or `tree`. GitLab served a sample record at its
  12-character commit through `glab`. The rewrite left out `splat/`, the TODO trackers, and the
  CHANGELOG.

  The URLs are longer, so the prose linter counted one unchanged incident sentence as long. We
  split that sentence in two. The 189 tests that read an edited doc passed. The 80 links to
  records that no commit holds wait for candidate 17.

## Result

All 25 slices are on `main`, and the last one is `958addaab`. At that commit, the full main
suite passed with 9141 tests and 9 skips, and `make test-dagster` passed with 321 tests. The
two warnings come from a Splat test, and this pass leaves Splat alone. Candidates 44, 45, and
46 stay open for the next pass. The `[WAIT]` candidates need our decision.

## Rollout

On December 18 we approved the builds and installs in the table below. Commit `312cda6d8` went
to `main` without `ci.skip` at 04:34 UTC on December 19, and pipeline 98822 builds each catalog
image whose inputs changed.

- Mac media landing and Nextcloud push: at 04:36 UTC on December 19 the Mac checkout moved from
  `e53872760` to `312cda6d8`, and `storage/macos/install.sh --only-media-landing` and
  `--only-nextcloud-push` exited 0. Both agents were idle. Before the install we saved the
  payload, both plists, and the venv package list in
  `/Users/ihv/.local/share/ihv/backups/reinstall-20261218-landing-push/` on the Mac. After it,
  the 43 files of the landing, push, and nightly payloads match the checkout, both plists are
  unchanged, and 29 payload modules import. The first landing run at 04:41:51 UTC and the first
  push run at 04:46:52 UTC wrote `ok`. [Install log](mac/landing-push-install.log)
- The push code on the Mac dated from December 14. So the install also shipped two changes that
  waited for our approval: the debug log of each failed rclone command with a retry after one
  hour, and the `server_replaced` records. The push run at 04:46:52 UTC reported
  `server_replaced=0` for both shares. The two `TODO.md` items now record this.
- Mac external cluster monitor (the Mac alert bundle): `deploy_external_cluster_monitor.sh`
  exited 0 at 04:40 UTC. It synced the files of slices 10, 18, and 24 and a December 15 cleanup
  of `time_helpers.py`. The environment file has the same 21 keys and values, by digest, and
  the next runs passed all 5 checks. [Dry run](mac/monitor-dryrun-1218.txt)
- Mac watchdog: we approved its deploy on December 18, with the monthly log rotation and the
  `server_replaced` alert that it also ships. `deploy_mac_watchdog.sh` exited 0 at 04:52 UTC.
  The environment file has the same 31 keys and values, by digest, and the synced files match
  the Mac checkout. The first run moved the 751 MB watchdog log to
  `~/Library/Logs/ihv/archive/`, and the next run compressed it to 24.9 MB. The runs at
  04:52:44 and 04:53:48 UTC passed all 27 checks. [Dry run](mac/watchdog-dryrun.txt)
- ChirpStack archive image: we approved the build and the replay restart on December 18. We
  saved the overlay and the bundle in
  `/Users/ihv/.local/share/ihv/backups/archive-untried-first-20261218/` on the Mac and synced
  the 19 changed bundle files from `d1bf5b7fb`. `docker build` made
  `ihv/chirpstack-local-archive:untried-first-20261214` (`8131a1288e2a`), and its modules
  imported with no network. We installed the overlay, which changes only the two image tags,
  and recreated only `chirpstack-local-replay` at 04:55:09 UTC. Replay was healthy with 0
  restarts, each batch delivered its 9 claimed rows, and `delivered` rose from 2,780,787 to
  2,780,805. The archive writer still runs `sink-fairness-20261002`. The overlay names the new
  tag for it too, so its next recreate moves it.
- The replay recreate also removed a stopped container,
  `chirpstack-docker-chirpstack-local-replay-1-rollback-timeout-20261024`, which compose
  counted as a copy of the service. It was the October 24 rollback copy of replay, with a
  read-only file system, `tmpfs` for `/tmp`, and no volume. So it held no data. Each earlier
  image tag stays on the Mac for a rollback.
- The recreate also failed one deadman run. At 04:55:57 UTC the watchdog's `container-restarts`
  check saw the new replay container, and Job `ihv-chirpstack-archive-deadman-29960936` failed.
  The next runs passed. The failed Job stays in `nrp-thingsboard` for the alert audit.
- Dagster: the receipt of job 211902 names `312cda6d8` and
  `ihv-map-dagster@sha256:8e37ce9dfc01`. `kubectl diff` showed only the three image references
  of `dagster.yaml`, and we applied it at 04:57 UTC. Both Deployments rolled out, the Pods have
  0 restarts, and the daemon runs its sensors with no error. The migration Job, the database
  role Job, and the ODM resubmitter stay on the builds that we qualified them with.
- Pipeline 98822 passed all 31 jobs at 06:09 UTC, and each receipt that we used names
  `312cda6d8`. For each image we moved only the references to the build that runs live, with
  `image_pins update --from`, and `kubectl diff` showed only the image lines before each apply.
  The one other line was the `nrp.ai/username` annotation of `ihv-purpleair-sync`, which NRP
  admission writes to name the last editor.
- `cvat-semantic-launcher@sha256:66abb70b96a3`: the diff also moved the image variable of the
  GPU Jobs. No semantic Job was active. We applied it at 06:16 UTC, and the new Pod answers
  `/healthz` with 0 restarts.
- `cvat-sam3-shim@sha256:39f771553d63` and `cvat-yolo26-shim@sha256:dbeaf990e945`: we applied
  them at 06:16 UTC, and the three shim Deployments stay at 0 replicas.
- `ihv-operations@sha256:a435acfe2529`: of the consumers of this image, only the weekly node
  review CronJob in `nrp-thingsboard` runs `cluster_node_exclusions.py`, so only its pin moved.
  Its first run on the new build is on December 21 at 16:00 UTC. The Dagster queue reader, the
  hub chart scripts, TiTiler, the CVAT database scripts, the ZooKeeper startup, and the CVAT
  import autoscaler do not run the changed code, and they stay on `5cb177484e4b`.
- `ihv-failure-runtime@sha256:9d9ef59e399a`: 40 references in 31 files moved from
  `0421e1c4c6b2`, and 36 CronJobs and Deployments in `ihv-cenic` and `nrp-thingsboard` changed
  at 06:16 UTC. `ihv-purpleair-sync` rolled out, and its next cycle succeeded. The installer of
  `ihv-sort-unsorted-nightly` renders its whole template again, with the node exclusions. The
  rollout needed only the init image, so we changed that field with `kubectl set image`, after
  a server dry run showed that it was the only change. The sorter Job, the scene runner Job,
  and the failure log validation Jobs take the pin at their next submission. `ihv-mcp-restart`
  and `qdrant-restart` come from the `mcp` repository. On December 19 at 22:11 UTC we applied
  only those two CronJobs on `9d9ef59e399a`, after `kubectl diff` showed only their image
  lines, so the MCP Deployment and the Qdrant StatefulSet kept their Pods. The `mcp` commit is
  `59746ef`.
- The rclone, Python, and digest probes passed on `9d9ef59e399a` with every alert channel off,
  so `QUALIFIED_RUNTIME_IMAGE` in the image test names it.
  [Qualification](../failure-runtime-qualify-1219/README.md)
- `ihv-sensor-jupyterhub@sha256:029542ced1cb`: the live Helm values matched
  `notebooks/k8s/config.yaml`. A server dry run of the upgrade changed only the image of the
  sensor export profile in the hub values and the checksum that restarts the hub.
  `notebooks/scripts/deploy_jupyterhub.sh` made revision 65 at 06:18 UTC, and the hub ran again
  at 06:19 UTC with 0 restarts. No notebook server ran, so the next server of that profile
  starts on the new image.
- `ihv-sensor-store-reconciliation@sha256:9052a42ad4d9`: the pins of the backfill and
  reconciliation Jobs moved, and a server dry run of each Job passed. We start them on demand.
- `ihv-map-sensor-ingestion@sha256:35f590743cf1`: we did not deploy it. Its change affects only
  the import of the backfill, so the next pin of the sensor ingestion image takes it.

## Images and Mac bundles with changed code

| Slice | Image or bundle                                     | Change                                                                                       |
| ----- | --------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| 1     | Dagster (`ingestion/odm/`)                          | `batch_transfer_jobs.py` writes its init image on one line.                                  |
| 3     | `cvat-semantic-launcher`                            | GPU Jobs read the node list. The Deployment already mounts it.                               |
| 5     | Mac `media-landing` and `nextcloud-push`            | Both use the ledger through `landing_ledger.py`.                                             |
| 8     | Dagster, `cvat-semantic-launcher`, operations       | `cluster_node_exclusions.py` keeps each rule in one place.                                   |
| 9     | `sensor-jupyterhub` notebook image                  | `public_client.py` reads pages through `public_pages.py`.                                    |
| 9     | Public sensor API                                   | Docstring only, in `public_readings.py`.                                                     |
| 10    | `ihv-failure-runtime`                               | The alert capture writes `events.json` through `write_job_events`.                           |
| 12    | Dagster                                             | Docstring only, in `common/io/kubectl.py`.                                                   |
| 13    | `sam3-shim`, `cvat-yolo26-shim`                     | Both copy `cvat_shim.py` in place of three modules.                                          |
| 16    | Dagster                                             | The mismatch correction reads each lineage marker back.                                      |
| 17    | `cvat-yolo26-shim`, `cvat-semantic-launcher`        | Both stage `yolo26_model_record.py`. The shim checks the digest before it loads the weights. |
| 18    | `ihv-failure-runtime`, Mac alert bundle             | The alert archive and the sweeper write bundle files through `write_bundle_file`.            |
| 20    | ChirpStack archive image, Mac archive bundle        | Both stage `common/io/private_files.py`.                                                     |
| 22    | `cvat-semantic-launcher`                            | `storage.py` owns the optional record read and the checked upload.                           |
| 24    | Mac `media-landing`, `nextcloud-push`, and watchdog | Both agents stage `run_state.py`. All three read state through `load_json_object_or_empty`.  |
| 26    | `sensor-reconciliation`, `sensor`                   | The backfill commands and the reconciliation Job read `POSTGRES_*` through one reader.       |

- Slice 8: `cluster_node_exclusions.py` checked a hostname with its own pattern in the registry
  load and in Job placement, although `_HOST` holds that pattern. The profile name check also
  repeated `_NAME`. The selector check and the label match each tested a 64-bit integer, and
  node discovery and CPU placement each tested a ready node that is not cordoned. Each rule is
  now one pattern or one helper, and the CLI splits its comma lists in one place. The module
  docstring now names Job placement, which is most of the module.

  Probes found that no test gave a cordoned node or an uppercase hostname, so each copy of
  those rules was unguarded before. New tests give a cordoned node to discovery and to CPU
  placement, an uppercase hostname and an invalid profile name to the registry load, and an
  uppercase avoid host to placement. A probe that broke each shared rule then failed a test.
  The node tests went from 163 to 167. The images take the change at their next build.

- Slice 9: two read-only surveys looked at `sensors/`, `gis/`, `map/`, `notebooks/`,
  `ingestion/`, `common/`, `dev/`, `security/`, `k8s/`, and `vision/`. They gave candidates 21
  to 32. We checked each claim in the code before we used it.

  Three clients read the anonymous sensor API. Only `api_capture.py` retried a 429 or 5xx
  status, and only it checked the source, the echoed selection, the exact next offset, and the
  time of each reading. The notebook client `public_client.py` did none of that. The reporting
  snapshot retried any exception of the notebook client, also a contract error.
  `sensors/influxdb/public_pages.py` now owns the bounded read, one retry policy, the
  measurement catalog, and the page checks, through `http_transport.open_http_response`. It
  needs no third-party package, so the export scripts still need none. `api_capture.py` keeps
  its 7-day windows and its full-inventory field check, and the notebook client keeps its
  selection checks, its sensor filter, and its DataFrame. `public_measurements` stays as the
  name that our notebooks call.

  Three behaviors changed on purpose. The notebook client and the snapshot now get the retries
  and the checks of the export. The retries now also cover a connection that drops during the
  read. The snapshot no longer retries a contract error, which cannot pass on a retry. The
  notebook test server gave next offsets and fields that the real API never gives, so it now
  sends real pages. 13 new tests cover the retry policy and the page checks, which no test
  covered before. One probe removed the exact cursor check, and a test then looped forever,
  because a cursor that always reads offset 1 never ends the read. A new test gives a cursor of
  offset + 1, which advances but reads a reading twice. Each of 6 probes then failed a test.

  The focused tests went from 1003 to 1016. On the live API, the notebook client read 6 hours
  of temperature with a Pacific offset and 1 hour with metadata and quality, and the export
  wrote 45,056 weather readings for December 17. The notebook image needs a build, and its
  source list now stages the two new imports.

- Slice 10: the failed-Job sweeper lists the namespace events once and keeps those of the Job
  and its Pods. A deleted Pod matches by its generated name, if its event is no older than the
  Job. The alert-driven archive asked for events by UID, and it knew only the UIDs of Pods that
  still existed. NRP deletes finished Pods within hours, so a late or retried alert capture
  lost the events that explain a failure. Its bundle also used other files: one `events-N.json`
  with a full API response for each UID.

  `k8s/failure_logging/k8s_failure_capture.py`, which owns bundle traversal, now owns the paged
  listing, the name match, and `write_job_events`. Both paths write `events.json` through it. A
  Job that is gone keeps its UID query for its own events, in the same file. No code reads the
  event files of a bundle. People read them through the readback Pod.

  The alert test gave a Job with no name or creation time, and listing pages with no
  `metadata`. Both now have the shape of the API. A new test gives the alert path the event of
  a deleted Pod, an event of an earlier Pod with the same name, and an event of another Job. A
  probe that kept only UID matches failed it. The import contract of the capture module now
  names its three new public functions. The failure logging and monitoring tests went from 690
  to 691. The failure-runtime image takes the change at its next build.

  A later commit wrote `events.json` through `write_json`. The slice 10 tests did not include
  `tests/common`, and its JSON writer contract found the direct `json.dumps` write.

- Slice 11: `check_registry_access.py` had its own GET, which returned the body of an HTTP
  error, and its own URLs with the old project path `ihv-cenic/ihv`. GitLab still redirects
  that path to project 6066, `ihv-cenic1/ihv`. `gitlab_registry_v4_client.py` had another GET,
  which raised on an HTTP error, so its three status checks could never run. One `v4_get` now
  returns the status and the decoded body for both cases, and both tools use it with the
  client's URL builders. The repository URL builder takes a project ID or a path. The access
  probe prints an error body as JSON, and it uses the canonical project path.

  Two new tests give `v4_get` an HTTP error and the lookup a failed project read. A probe of
  each failed its test. The registry tool and entrypoint tests went from 50 to 53. The access
  probe read project 6066 and 20 registry repositories live. No image or Mac bundle stages
  these tools.

- Slice 12: five modules ran kubectl through their own subprocess code: the ThingsBoard upgrade
  backup transport, the cluster audit, the admin access audit, the field-capture migration
  check, and the public sensor API deployment. Each now calls `run` or `run_json` in
  `common/io/kubectl.py`. The upgrade backup loses its `_run_checked`, and its two exec calls
  share one private helper. The admin access audit loses `_read_json`.

  The pass of December 13 skipped this change because a failed kubectl call raises another
  error type. Each caller now handles `KubectlError`. The backup command catches it in place of
  `RuntimeError`, and it still prints the exit status and all of the kubectl error text. The
  deployment catches it, writes all of the error text, and exits with status one. Before, it
  let kubectl write to the terminal. It now prints the report of each apply, but it does not
  show the warnings of a successful apply. The two audits already caught `CalledProcessError`,
  its base class. The migration check lets the error stop the command, as before. Its message
  now ends with the last line that kubectl wrote to standard error. The cluster audit reports
  an empty or non-object reply as malformed. The admin access audit treats an empty reply as a
  check that is not available, as before.

  The tests now fake the process runner of the owner, so they also run its command build and
  failure check. New tests give the backup command a forbidden read with two lines of error
  text, give the deployment a rejected dry run, give the access audit its two reads and an
  empty reply, and give the migration check its Job read. Seven probes each failed a test. The
  focused tests went from 576 to 582.

  The slice 12 baseline also found a slice 10 fault: `write_job_events` wrote JSON directly,
  and the JSON writer contract in `tests/common` failed. Commit 49ae2968d moved it to
  `write_json`.

- Slice 13: the two direct CVAT model shims, SAM3 and YOLO26, used three shared modules:
  `cvat_shim_contracts.py` (60 lines of types), `cvat_shim_http.py` (the app), and
  `cvat_shim_support.py` (the protocol helpers). An August change split them, but both images
  copied all three and no other code used them. They are now one module, `cvat_shim.py`, of 366
  lines. `cvat_shim_routes.py` stays apart, because the serverless gateway also uses it.

  The app settings had seven fields and a nested version class. Five of the values came from
  the model key in the same way, for example `SAM3_LOAD_ON_STARTUP`, logger `sam3_shim`, and
  version prefix `SAM3_SHIM` with label `sam3-shim`. The settings now take the key, the title,
  and the two function callbacks, and the module makes the five names from the key. The live
  names and the log text stay the same, because the failure label was already the key in both
  shims.

  The HTTP and support test files are now `test_cvat_shim.py`. Tests now read the default
  version label of both deployed apps, a version from the environment, and the logger name and
  message of a failed invocation. Four probes, one for each derived name, each failed a test.
  The vision and image tests stayed at 525. Neither shim runs now, so both images take the
  change at their next build.

- Slice 14: the fleet backfill and the Dragino numeric history rebuild each added the same five
  `--tb-*` options, kept four `tb_*` fields in their settings, and called `psycopg2.connect`
  with the same arguments. `sensors/replay/thingsboard_database.py` now owns the options and
  their read-replica defaults, a `ThingsBoardDatabase` of host, port, database, and user, and
  its `connect`. Both settings classes hold one `thingsboard` field. The password stays out of
  the settings: each command reads it from the variable that `--tb-password-env` names, as
  before. The Dragino `_connect_thingsboard` helper is gone. The reconciliation Job keeps its
  own connection, because it uses the primary host, a read-only session, and a password file.

  No test reached the options or the connect call before. A new test runs the `main` of both
  commands with the defaults and with all five options, and another pins the connect arguments.
  Three probes each failed a test. The replay and reconciliation tests went from 161 to 166. No
  image stages the changed modules. The two commands run only in our own in-cluster sessions.

  The first probe swapped two names and kept the file size. Its restore landed in the same
  second, so Python kept the bytecode of the probe, and the next two probes and a later run
  used it. We cleared the bytecode and ran the three probes again with
  `PYTHONDONTWRITEBYTECODE=1`. Each failed its own test. Later probes use the same setting.

- Slice 15: the contents list of `notebooks/README.md` named two notebooks as files at the
  folder root, and it did not name the eight subfolders. It now gives the role of each
  subfolder: the workflow and sensor notebooks, the profile images, the Helm values and Jobs,
  the deploy scripts, the unchanged Helm chart files, the dataset check, the diagnostics, and
  the sample file. The Sensor Data paragraph now names the source of the notebook that each
  launch copies as `sensor-data-export.ipynb`. A check of every file name that the notebook
  docs cite found no other missing file. The links to the `mcp` repository point outside this
  repository on purpose.

- Slice 16: both guarded S3 paths write reserved lineage markers before they move media. The
  review path reads each marker back and compares the bytes. The sorted-mismatch correction
  compared only the size from `head-object`, so it accepted a marker with other bytes of the
  same length. `s3_transport.get_object_bytes` now reads a small object through
  `s3api get-object` into a private temporary file, and `verify_text_object` compares the
  bytes. The marker text already has one owner, `ingestion/contracts/set_lineage.py`. A merge
  of the two S3 owners would change the media-move path, so it stays out of this pass.

  Two new tests drive the AWS CLI seam: the planned bytes pass, and other bytes of the same
  size fail. A probe that compared only the length failed the second test. The sorting, review,
  and storage tests went from 307 to 309, and the Dagster mismatch tests pass. The Dagster
  image takes the change at its next build.

- Slice 17: the YOLO26 provenance writer, the detector shim, and the semantic launcher each
  spelled the fields of `model.json`, and the two readers each checked the same five fields.
  `vision/cvat/yolo26_model_record.py` now owns the field names, the file names, the approval
  value, the builder, and the field check. It imports only the standard library, so both
  runtime images stage it with no other repository code. The shim keeps its digest compare and
  its checkpoint checks. The launcher keeps its approval check and its own label source,
  `/profile/labels.json`. The trial training script keeps its own copy, because
  `vision/TRIALS.md` names it.

  Two behaviors changed on purpose. The shim now checks the record and the checkpoint digest
  before Ultralytics loads the weights. Before, it loaded the weights first. The launcher now
  reports a record that is not a JSON object as a mismatch. Before, its status call failed with
  an `AttributeError`. The shim also checked that the record labels are checkpoint classes.
  That check could not fail, because the record labels must equal the fixed labels, and an
  earlier check finds those in the checkpoint classes. So it is gone.

  No test covered the record checks of the shim before. 13 new tests cover the field check, the
  order of the shim checks, and an approved and a malformed launcher record. Four probes each
  failed a test: no digest compare, no label check, a launcher that lets a check error escape,
  and a renamed role field. The vision, image, and JSON writer tests went from 538 to 551. Both
  images take the change at their next build.

- Slice 18: three surveys of `sensors/`, of `map/`, `vision/`, `security/`, and `common/`, and
  of `k8s/`, `storage/`, `dev/`, and `ingestion/` gave candidates 34 to 51. About 30 maintained
  modules still write a JSON file by hand, so one sweep of all of them is too broad. This slice
  takes the failure bundles and the CI image receipt.

  A failure bundle got `job.json` in three formats. The capture wrote sorted keys, the sweeper
  wrote unsorted keys when the Job was gone, and the no-Pod alert wrote one line. The capture
  owner now has `write_bundle_file`, which writes every bundle file with sorted keys. The
  capture, the sweeper, and the alert archive use it for `job.json`, `pods.json`,
  `events.json`, `alert.json`, and `controller-event.json`. The two image pipeline modules now
  write their receipt through `write_json` and read it through `load_json_object`. The
  completion marker keeps its compact format, because a byte change there is out of scope.

  Two tests now hold the bytes of the sweeper and no-Pod `job.json` to the capture format. A
  new test keeps both modules on `write_bundle_file`, and the JSON writer contract lists the
  two image modules. Two probes failed a test: a one-line no-Pod `job.json`, and an owner
  without sorted keys. A probe that dropped one middle receipt save in the build reconcile
  passed, so no test covers that save. The change did not alter it. The failure, monitoring,
  image, and JSON helper tests went from 1036 to 1038.

- Slice 19: three commands act on InfluxDB with an operator token. The token rotation built its
  own admin context and took the only bucket that a name lookup returned, with no name check.
  The PurpleAir provisioning signed in with the configured credentials and then replaced the
  session header with the operator token. The public API provisioner had its own urllib client,
  listed all buckets and all authorizations with no filter, and found the bucket in that list.
  InfluxDB gives 20 buckets per page by default.

  `influxdb_auth.token_request_context` now builds a context for one given token with no
  sign-in, and `influxdb_api.resolve_bucket_id` finds one exact bucket with a server filter.
  The three commands and the new read token of the rotation use them. The provisioner now calls
  the standby through the shared API owner. It reads the organization by name and the
  authorizations of that organization only. Two behaviors changed on purpose. The PurpleAir
  provisioning with an operator token no longer signs in, so it works when the configured
  session credentials are absent. The provisioner no longer sets a 30-second timeout, like the
  other two commands, because the API owner has no timeout setting.

  No test reached `rotate()` or the provisioner before. 8 new tests cover the token context,
  the bucket lookup and its four refusals, a dry-run rotation with no sign-in, the PurpleAir
  operator-token path, and the provisioner calls. Four probes each failed a test: a PurpleAir
  sign-in with an operator token, a lookup with no name check, a provisioner that lists every
  authorization, and a rotation with an empty token. The InfluxDB and PurpleAir tests went from
  706 to 714. No image stages these commands.

- Slice 20: four writers put credentials in clear text into a file. The ChirpStack archive
  installer and its cutover wrote `.env.local-archive` and then set mode 0600, and so did the
  PurpleAir collector environment. Between the write and the mode change, the file had the
  umask mode. A failed write also left a partial file. Only the InfluxDB credentials writer was
  atomic. The installer read the archive environment in two loops, one with an owner-only
  check, and the cutover had its own owner-only check.

  `common/io/private_files.py` now writes each of these files through a temporary file that
  `mkstemp` creates with mode 0600 and one rename, and it holds the owner-only check.
  `installation_config.py`, which renders the archive environment, now also reads it and
  changes one value of it. Two behaviors changed on purpose. A file that repeats a key now
  stops the installer, because its value is unclear. Before, the password read took the first
  line and the API key read took the last. The InfluxDB error now says "credentials file is".

  7 new tests cover the mode under an open umask, a replace, a failed write, the owner-only
  check, the archive reader, the one-line replace, and the InfluxDB refusal, which no test
  covered before. Four probes each failed a test: a write and then a mode change, no repeat
  check, no owner-only check in the reader, and no refusal in the InfluxDB writer. The archive
  image and the Mac deploy stage the new module. The ChirpStack, PurpleAir, InfluxDB, and
  `common` tests went from 1372 to 1379.

- Slice 21: seven `tests/dev/` modules each built a temporary Git repository. Six cleared four
  Git variables first, and `test_image_pins.py` cleared none. A run of the image pin tests with
  `GIT_INDEX_FILE` set wrote the temporary files `a.yaml` to `e.yaml` into that outer index,
  and one test failed. Git sets that variable for hooks, and our commits from a private index
  set it too. The four names also left out other repository variables, such as `GIT_PREFIX`.

  `tests/support/git_repository_support.py` now clears each variable that
  `git rev-parse --local-env-vars` names, and returns a factory that writes the files and
  stages them with `git add -f`. The `git_repository` fixture in `tests/dev/conftest.py` gives
  it to the seven modules. Under an outer `GIT_INDEX_FILE`, the 42 fixture tests now pass and
  do not create the outer index. The two image pin tests that read our real repository read the
  outer index, as Git directs. A new test sets an outer index and work tree and checks the
  staged names. A probe that kept the outer variables failed it. The `tests/dev` tests went
  from 375 to 376.

- Slice 22: in the semantic launcher, the controller and the review import each read an
  optional JSON record with their own missing-object check. The media publisher and the dirt
  candidate each uploaded a file and checked its stored length, with two error texts.
  `storage.py`, which already read and wrote the JSON records, now also owns
  `read_optional_json` and `upload_checked`. The four modules use them. The dirt candidate
  still derives again when its marker exists but its data object is missing.

  The dirt upload now reports "published object has a different byte count", as the media
  upload did. 3 new tests cover a missing record, another S3 error, the upload record and media
  type, and a stored length that differs. Three probes each failed a test: a read that hides
  every S3 error, an upload with no length check, and a dirt candidate that reuses a marker
  whose data object is missing. The vision tests went from 268 to 271. The launcher image takes
  the change at its next build.

- Slice 23: four local commands each found a ThingsBoard device that must exist. The Apogee UV
  backfill, the Apogee UV runtime audit, and the ATMOS 41 Influx backfill each read every
  device page, kept the exact name matches, and checked for one match and an ID. Each had its
  own error text. The PurpleAir comparison read one exact name through `find_device` and raised
  its own error for a missing device.

  `thingsboard_reference_device.require_device_id` now reads the one exact name and raises
  "ThingsBoard device ... does not exist" for a missing device. The four commands use it, and
  `replay_sources.resolve_device_id` is gone. ThingsBoard keeps device names unique in a
  tenant, so the old check for more than one match could not fail. 3 new test cases cover a
  found device, a missing device, and a device with no ID, and each case checks the one request
  path. Two probes each failed a test: an owner without the missing-device check, and a runtime
  audit that asks for another name. The `sensors` tests went from 1856 to 1859. No image runs
  these commands, so no image needs a build.

- Slice 24: the media-landing agent and the Nextcloud push agent each built the same six
  run-state fields, kept the last success the same way, and wrote the file owner-only. The
  watchdog reads those fields for its `media-landing` and `nextcloud-push` checks, but no
  module owned them. Both agents also had a private copy of the watchdog's `load_state`, which
  gives an empty object for a missing or invalid file.

  `common/io/json_helpers.py` now owns that read as `load_json_object_or_empty`. The two agents
  and seven watchdog modules use it, and the three copies are gone. The new
  `storage/scripts/landing/run_state.py` owns `finish_run`, which builds the state of one run
  and writes it unless the push runs dry. Both payload lists stage the new module. The push
  state now lists `dry_run` after the common fields. The watchdog reads each field by name, so
  the order does not change a check.

  The tolerant read tests moved to `tests/common/io/`. 5 new test cases cover the status, the
  reason, the last success, the field order, the file modes, a dry run, and one adoption list
  of the nine readers. Four probes each failed a test: a last success that moves on every run,
  a read that lets invalid JSON raise, a dry run that writes, and a landing payload without
  `run_state.py`. The `storage` and `common` tests went from 1486 to 1491. The three Mac
  bundles take the change at their next install.

- Slice 25: eight modules of the local sensor report tool read and wrote JSON by hand. Most
  reads and writes gave no encoding, so they used the encoding of the locale, and the writes
  with `ensure_ascii=False` keep unit symbols such as `°C` and `W/m²`. `fetch.py` rewrote its
  resume manifest in place after each measurement, so a stop during a write could leave a
  partial manifest, and `--resume` then fails.

  The eight modules now read through `load_json_object` and write through `write_json`, which
  use UTF-8. `verify.py` writes and prints its report through `emit_json_report`. The fetcher
  replaces its manifest through `write_json_object_atomically` in its own key order, so the
  manifest is now owner-only. A check showed byte-identical output for the other writes, stdout
  included. `prepare_sheets.py` keeps its own `workbook-input.json` write, because it refuses
  NaN values and `write_json` does not. The two JSON adoption lists now name the reporting
  modules. Two probes each failed the adoption test: a raw read in `assemble.py` and a raw
  manifest write in `fetch.py`. The reporting and `common/io` tests stay at 102. The tool runs
  only on the Mac, so no image needs a build.

  This is the last slice of the pass. Candidates 44, 45, and 46 stay open for the next pass.

- Slice 26: after the pass, we chose option A for candidate 42. The history backfill Job sets
  `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`,
  but `backfill_influx` and `merge_backfill_reports` read only the password and took the other
  four values from option defaults. With those defaults, the Job connected as user `ihv-cenic`
  to database `ihv-cenic`, whatever the Secret held. `map_postgres_settings` in
  `sensors/reconciliation/sensor_store/connections.py` now reads the five variables with the
  defaults of `connect_map_postgres`, which uses it too. Both commands lose their five
  `--postgres-*` options. A user is now required, and the password can also come from
  `POSTGRES_PASSWORD_FILE`. A dry run still needs no database.

  6 new tests cover the Job variables, the defaults, a missing user or password, and the
  destination of each command. Four probes each failed a test: a reader that ignores
  `POSTGRES_DB`, a default user, and each command with its old defaults. The focused tests went
  from 225 to 231. The `sensor-reconciliation` image takes the change at its next build.

  The focused run left out `tests/dev`, so the slice went to `main` with a gap in the sensor
  ingestion image. That image stages all of `ingestion/sensors/` and imports `backfill_influx`
  at build time, but it did not stage `connections.py`. The full suite found the gap in the
  source list test before any build. A fix commit adds `connections.py` to the list and to the
  Dockerfile. A copy of only the staged files imported the API, the backfill, and the merger.

  `merge_backfill_reports.py` refuses to run outside the cluster, but the image source list
  does not stage it, and the Job writes its reports to an `emptyDir`. Candidate 52 records
  this.
