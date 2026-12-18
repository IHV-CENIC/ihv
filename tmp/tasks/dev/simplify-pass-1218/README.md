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
5. [WAIT] Delete the Certificate `map-postgis-native-server` and the client quarantine
   NetworkPolicy of `map-postgis-west`, live and in the repository. The deleted StatefulSet was
   the only user of the Certificate, and the policy selects a deleted Cluster. Wait: our OK for
   each live object.
6. [SKIP] One owner for the Mac rclone file-list copy. `media_landing.py`, `nextcloud_push.py`,
   and `upload_metadata.py` each build a `--files-from-raw` copy. Blocker: they share only the
   temporary list file. Their flags differ on purpose: S3 upload concurrency, the
   `--backup-dir` hold of the push, `--no-check-dest` of the nightly, and the Nextcloud
   excludes. One owner would pass each flag through and add a module to two more Mac bundles.
7. [x] One owner for the landing ledger (slice 5). `media_landing.py` wrote the `landed` table,
       `nextcloud_push.py` read it with its own SQL and its own copy of the `landed:` prefix,
       and its test built a ledger through private helpers.
8. [WAIT] Delete the one-off Dagster release helpers
   `ingestion/dagster/diagnostics/alerts/ deploy.py` and `admitted_queue/deploy.py`. Each reads
   a release file under `tmp/` and rewrites the Dagster pins with its own regex, which
   `image_pins update` now does. Wait: our OK.
9. [WAIT] Delete the scripts in `security/operations/` that nothing references. Wait: our OK,
   because the README says that the folder keeps the September workflow.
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

15. [WAIT] Delete `sensors/diagnostics/rf_attribution/`, the 13 files of the September 9 RF
    attribution. Their input `2026-09-09-sensor-rf-summary.json` is gone, and `read-sink.py`
    runs SQL in Pod `map-postgis-0`, which we deleted. Wait: our OK.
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

## Images and Mac bundles with changed code

| Slice | Image or bundle                               | Change                                                         |
| ----- | --------------------------------------------- | -------------------------------------------------------------- |
| 1     | Dagster (`ingestion/odm/`)                    | `batch_transfer_jobs.py` writes its init image on one line.    |
| 3     | `cvat-semantic-launcher`                      | GPU Jobs read the node list. The Deployment already mounts it. |
| 5     | Mac `media-landing` and `nextcloud-push`      | Both use the ledger through `landing_ledger.py`.               |
| 8     | Dagster, `cvat-semantic-launcher`, operations | `cluster_node_exclusions.py` keeps each rule in one place.     |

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
