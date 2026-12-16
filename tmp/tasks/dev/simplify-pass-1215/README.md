# Seventh simplify/docs pass (December 15)

Goal: up to 25 slices. Prefer refactors at module scale over small edits: one owner for one
concept that several modules implement on their own, and deep modules in place of shallow
families. Most new code since the sixth pass is in the Mac media landing and Nextcloud push,
the watchdog checks, the Splat workflow steps, and the image and node tooling, so this pass
looks there first. Docs slices make the guides agree with the code. Each slice keeps behavior
on reachable paths, runs its focused tests, and gets its own commit. The full suite runs at the
end. Delete code only with our approval.

Baseline: `acdc9b70`. Commits use a private Git index, because other sessions share the working
tree. Slices that change code in an image or a Mac bundle go into the image list at the end of
this file. We push with `REVIEW_IMAGE_FILTER=no-build`, so no slice rebuilds an image by
itself.

## Evidence

- `dev/analysis/cross_name_similarity.py` and `single_statement_duplicates.py` find little
  function-level duplication: 21 similar pairs and 7 one-statement groups, mostly in kept trial
  scripts.
- A read-only survey of `k8s/`, `sensors/`, `security/`, `dev/`, and `map/` gave candidates 4
  to 7 and the deletion candidate. Two other surveys stopped at the usage limit, so we surveyed
  the Mac support and watchdog code ourselves. After the reset, a survey of `ingestion/`
  (without `ingestion/workflows/`), `vision/`, `gis/`, `notebooks/`, and the InfluxDB and
  ThingsBoard code gave candidates 10 to 16. We checked each claim in the code before we used
  it.
- The Splat session edits `splat/` and `ingestion/workflows/` many times a day, so this pass
  leaves those folders alone.
- Baseline at `acdc9b70`: 7,330 main tests passed, 9 were skipped, and 2 failed. 309 Dagster
  tests passed. Repair `26d21987` fixed the node-exclusions failure from three Job records. The
  runtime layer failure did not come back, and a priority TODO item records it.

## Candidates

Status: `[ ]` open, `[/]` active, `[x]` done (commit), `[SKIP]` with the reason, `[WAIT]` with
the decision it needs.

1. [x] Mac payload source lists (slice 1). The installer named each payload file twice: in a
       `cp` line and in a completeness check. `storage/macos/payloads/<agent>.list` now names
       each payload, and `dev/tools/source_closure.py` takes the import-closure helpers from
       the image list test, so one test keeps the image lists and the Mac lists closed under
       imports.
2. [SKIP] The watchdog and external monitor deploy lists use the same list form and check.
   Blocker: each deploy script names its files once, and
   `test_declared_deployment_bundle_imports_without_repository_sources` already imports the
   shipped watchdog bundle. A list file would only move the names.
3. [SKIP] One sourced library for the Mac agent runners: the env file load, the Python 3.11
   lookup (four copies), and the rclone S3 settings (two copies). Blocker: each runner must
   start alone. The landing runner falls back through several Python paths, so it keeps the
   no-media-loss copy running when the venv breaks. A sourced library is one more installed
   file that each runner needs before it can start.
4. [SKIP] Node-exclusion placement built outside its owner: `retry_jobs._exclude_node` and the
   Dagster run config build their own hostname `NotIn` rule. Blocker: the retry adds one host
   to a Job that `constrain_job_nodes` already shaped, so a second owner call would add a
   second registry rule and change the Job. The Dagster run config uses another key format.
5. [SKIP] One image reference owner for the digest-pin checks (about 20 copies with different
   patterns). Blocker: each copy is a one-line pattern check in its own context. About eight
   images would have to stage one more module for it.
6. [x] One build flow for the six in-cluster image builders. Each builder repeated its
       settings, name, Job, context, digest, and export steps. The image input hash covers
       these scripts, so the next build pipeline rebuilds each image once. We approved it on
       December 16. Done on December 16. See [December 16 decisions](#december-16-decisions).
7. [x] The shared-media record format (slice 3). Six mirror modules took the control-folder
       names and the JSON-line row helpers from `shared_media_verification.py` (694 lines), and
       two of them used its private helpers. `shared_media_records.py` now owns those names and
       helpers with public names. The verification module keeps the proof merge, the relay, and
       the readers (604 lines). s3-mirror image.
8. [SKIP] Split `k8s/nodes/cluster_node_exclusions.py` (653 lines) by role. Blocker: the file
   is one registry with one command line. The operations image and the Splat node policy script
   run it as one file. A split adds image files and changes the review CronJob command, and the
   interface does not get smaller.
9. [x] The `storage/macos` file table in `storage/README.md` named 19 of 32 files (slice 2). It
       now names the ChirpStack backup agents and scripts, the checksum audit, the bisync
       template, and the two mirror scripts.
10. [SKIP] One owner for Kubernetes Job create, adopt, and state reads (five modules). Blocker:
    the five owners differ in meaning. The ODM batch reads the failed and succeeded counts, and
    the semantic launcher reads the Job conditions. On a conflict, one returns no UID and
    another adopts the Job after a UID check. One owner would change one of these behaviors.
11. [x] One owner for the capture-kind suffix sets (slice 4). The intake classifier,
        `media_kind()`, and the extractor plan each listed the same video, image, and raster
        suffixes. `MEDIA_EXTENSIONS` listed them a fourth time.
12. [SKIP] The two exiftool GPS passes in `sorter/gps_exiftool.py` and
    `media/gps_evidence/embedded_local.py`. Blocker: the commands and parsers differ. They
    share only the accepted return codes and one length comparison.
13. [SKIP] The two per-set report caches. Blocker: the intake cache uses the shared report
    helpers for its load and write. Its path rule keeps its own hash and layout, so existing
    caches stay valid.
14. [SKIP] Hash compact JSON through `canonical_json_bytes`. Blocker: five small sites, and the
    helper refuses NaN where the copies accept it. Two of the sites are in images whose lists
    do not stage the helper.
15. [SKIP] One HTTP helper for the InfluxDB API, runtime, and rehearsal code. Blocker: the
    copies differ in behavior. The operator helper uses the sensors transport with TLS
    contexts. The runtime helper raises `RuntimeError` and returns `{}` for an empty body. The
    rehearsal helper raises `URLError` and returns `None`. Callers catch these errors.
16. [x] Keep package paths in the images that copy modules flat (s3-mirror, InfluxDB runtime,
        credential containment, notebook generation). Then 37 modules can drop the two-way
        import (`if TYPE_CHECKING or __package__:` and a flat `import`). On December 16 we
        chose all 4 folders in one slice: 21 modules, 2 image rebuilds, and 11 manifest
        commands. Done on December 16. See [December 16 decisions](#december-16-decisions).
17. [x] Remove the dead `"Z"` replacement before `datetime.fromisoformat` (slice 5). Python
        3.11 and later read a final `Z` themselves. Ruff rule FURB162 now guards it. Two files
        keep the replacement: the private sensor-export notebook, which readers can run on an
        older Python, and `splat_execution_budget.py`, which the Splat trainer image runs with
        Python 3.10.

18. [SKIP] One frame for the six watchdog state checks. Blocker: three checks pass on a missing
    file and three fail, the timestamp fields differ, and the archive check reads its status
    before its time. The shared part is about eight lines in each check.
19. [x] Split `ingestion/intake/` (29 flat files) by role (slice 6). The 18 unsorted intake
        modules are in `intake/unsorted/`, and the 4 split-candidate modules are in
        `intake/split_candidates/`. Their tests moved with them.
20. [x] Move the backup Mac watchdog (9 `watchdog_*.py` modules, its runner, and its plist) out
        of `sensors/chirpstack/local_archive/`, which also holds the MQTT archive service and
        its installer. The watchdog now checks the media landing, the Nextcloud push, the
        nightly upload, and the disk, not only ChirpStack. Wait: our decision, because the
        deploy installs each file under its repository path, so the move needs a watchdog
        redeploy on the Mac. Done on December 16. See
        [December 16 decisions](#december-16-decisions).
21. [SKIP] Split `ingestion/odm/direct/` (40 files) into batch, retry, and orthophoto folders.
    Blocker: the December 12 split made this folder, and the operations image stages
    `big_sets_tick.py` from it by path.
22. [x] Split `ingestion/sorter/` (41 flat files) by stage (slice 7). `scan/` holds the 7
        discovery and inventory modules, `gps/` the 5 GPS modules, `set_dates/` the 3 set-date
        modules, and `reports/` the 11 record and report modules. The run entry point and the
        shared modules stay at the top. Two tools that the sorter never runs moved to their
        owners: `postgis_boundaries.py` to `ingestion/spatial/` and
        `build_i360_embedded_table.py` to `ingestion/media/`.
23. [x] Use absolute imports everywhere (slice 8). `dev.tools.move_paths` reads only absolute
        imports, and slice 7 found a relative one that it missed. 83 relative imports in 37
        files now name their full repository path, and Ruff rule TID252 rejects new ones.
24. [x] Split `ingestion/review/` (23 flat files) by role (slice 9). `actions/` holds the 13
        review-action modules, with `workflow.py` as the entry point, and `table/` holds the 6
        review-table modules. The queue, the two decision parsers, and the report update
        helpers stay at the top.
25. [x] Split `map/field_capture/` (32 flat files) by layer (slice 10). `api/` holds the
        FastAPI application and 7 route and HTTP modules, `persistence/` holds the schema, the
        repository, and 10 record owners, and `stt/` holds the 3 speech-to-text modules. The
        entry points, settings, authentication, request contracts, S3 storage, and the media
        service stay at the top.
26. [x] Fix module names that the docs kept after earlier moves (slice 11). A scan of
        backticked `.py` names and dotted module names in tracked Markdown found 7 stale names:
        five `sorted_mismatch_*.py` files and `sorted_metadata_report_merge.py` from the
        December 12 sorting split, and `ingestion.sorted_split_media_assignment`, which merged
        into `sorted_split_candidate_plan` in October.
27. [SKIP] Gather the I360 stitch modules in `ingestion/media/i360/`. Blocker: the processor
    script that Dagster renders runs `python3 -m ingestion.media.i360_metadata_attachment` and
    `ingestion.media.i360_stitch_validation` inside the pinned Media SDK image, so a move
    breaks stitching until that image is rebuilt and repinned.
28. [SKIP] Split `k8s/nodes/cluster_node_exclusions.py` (653 lines). Blocker: the operations
    image copies it flat and runs it as a script, and the Splat scene policy runs it by path.
29. [x] Split `ingestion/spatial/` (30 flat files) by step (slice 12). `blocks/` holds the 3
        point-to-block lookup modules, `gis_reference/` the 4 KMZ reference modules,
        `assignment/` the 5 block-assignment modules, `footprints/` the 5 footprint and
        boundary-fit modules, and `capture/` the 4 capture-scope and set-relation modules. The
        KML loader, point normalization, boundary labels, and the standalone tools stay at the
        top.
30. [x] Split `sensors/reconciliation/` (20 flat files) by role (slice 13). `sensor_store/`
        holds the 8 sensor-store read and parity modules, and `thingsboard_repair/` holds the 3
        ThingsBoard repair modules. The image entry point, the four reconcile actions, and the
        PostgreSQL repair plan stay at the top.
31. [SKIP] Move the ThingsBoard telemetry and device modules into subfolders. Blocker: the
    `sensors/thingsboard/README.md` "Module folders" rule keeps the modules that every workflow
    shares at the folder root, and no root module imports a subfolder. The move would put
    shared modules inside one workflow folder.
32. [x] Check every ThingsBoard workflow folder in the direction test (slices 14 and 15).
        `test_family_import_direction.py` already held the README rule, but it named 6 of the 8
        folders. It now finds them on disk, and the diagnostics folder is an exempt caller.
33. [x] Split `sensors/chirpstack/milesight/` (25 flat files) by workflow (slice 16).
        `history/` holds 7 modules, `status/` 4, `dr2_pilot/` 8 with the RF audits, and
        `device_profiles/` 3. The fleet policy, the settings rollout, and the fleet command
        stay at the root. The Milesight direction test now also keeps each workflow folder to
        itself.

34. [SKIP] One derived help order for the ingestion CLI. Blocker: `COMMAND_ORDER` in
    `ingestion/commands/cli_command_registry.py` follows the workflow (`scan-s3`, then
    `ingest-sorted-s3`, then `metadata-report`), and each command group lists its commands
    alphabetically. The order is information, not a second copy.
35. [SKIP] Split `ingestion/sensors/` (21 flat files). Blocker: the reconciliation image stages
    the backfill modules by path, and two monitoring manifests and one Job run `check_schema`,
    `migrate`, and `backfill_influx` by module name.
36. [SKIP] Move the sensor notebook, export, and CSV analysis modules out of the
    `sensors/influxdb/` root. Blocker: the tracked sensor notebooks and the generated release
    notebook import them by module name, and readers keep notebook copies in their homes.
37. [SKIP] Move the 9 InfluxDB Kubernetes YAML files from the `sensors/influxdb/` root into its
    `k8s/` folder. Blocker: the node-exclusion registry and three incident records name their
    paths, and a move would rewrite those records.
38. [x] Move the 11 InfluxDB management API modules into `sensors/influxdb/management/` (slice
        17). No image stages them. Their 6 tests moved with them and lost the old
        `test_dashboard_probe_` names.

39. [x] Put two tests back with the modules they cover (slice 18). Slice 9 moved the
        decision-parser test into `review/actions/`, but it covers `review_decisions` and
        `review_sheet_decisions` at the `review/` root. Slice 6 left the glasses and i360
        matching test at the `intake/` root, but it covers `intake/unsorted/`.

40. [x] Move the two shared KML helpers into `gis/common/` (slice 19). Field-capture planning
        imported `kml_style_helpers` from `gis/kmz/`, and the UgCS route boundaries imported
        `kml_tree_mutations` from it. The Dagster image no longer copies `gis/kmz/`, and the
        GIS direction test now keeps each command folder to itself.

41. [SKIP] Split `vision/scripts/` into CVAT and SAM3 folders. Blocker: the folder is the
    vision operator command folder, and the runbooks name its shell commands by path. The SAM3
    trial scripts stay by our decision.
42. [x] Move the four ChirpStack application integration modules into
        `sensors/chirpstack/integrations/` (slice 20). The sensors folder table now names
        `milesight/`, `integrations/`, and `influxdb/management/`.

43. [SKIP] Move the Prometheus alert and failure-capture helpers in `k8s/monitoring/` into
    subfolders. Blocker: `failure_logging_asset_paths.sh` stages them for the failure runtime
    image and for the remote Mac launch agent, so a move needs a Mac redeploy. Two manifests
    run the digest and the email bridge by module name.
44. [x] Move `test_alert_audit_recovery.py` from `tests/k8s/nodes/` to `tests/k8s/monitoring/`
        (slice 21). It tests the alert-audit manifests in `k8s/monitoring/` and only imports
        the node-exclusion registry.

### Deletion candidates (need our approval)

- The image-archive publisher path: `push_image_from_pod.sh`, `publish_image_archive.sh`,
  `publish_image_directory_chunks.sh`, its Dockerfile and source list, and the
  `push-image-from-pod` Job and RBAC. Since `84613d01` on December 13, Kaniko pushes each image
  itself, and no build writes the image tar that this path reads.
- Old diagnostics with no reference outside the September incident notes:
  `notebooks/diagnostics/sensor_export/{run-notebook,verify-exports,prepare-hub-release}.py`
  and `sensors/thingsboard/diagnostics/weather_gov_investigation/`. The survey named 38
  diagnostics files, but tests read the ThingsBoard fleet recovery scripts and
  `startup/verify_retries.py`, and the README documents two release helpers.

## Progress

- Slice 1: four installer functions copied their payload files one `cp` at a time and then
  listed the same files again in a completeness check. `macos_install_source_list` now copies
  `payloads/<agent>.list` and names each missing file. Each list holds exactly the files that
  its function copied before, so the installed payloads stay the same. The closure helpers
  moved from `tests/dev/test_image_source_lists.py` to `dev/tools/source_closure.py`, and
  `tests/storage/macos/test_payload_source_lists.py` keeps each Mac list closed under imports.
  A probe that removed `json_helpers.py` from the landing list failed that test, and the
  landing installer test still passed. 483 Mac, storage script, image list, and dev tool tests
  and the Mypy gate passed. Review: we read the diff ourselves. The three installer tests that
  install and import real payloads cover the changed function.

- Slice 2: a docs slice. We read the header, schedule, and arguments of each of the 13 missing
  files before we wrote its row. `tests/README.md` also looked incomplete, but its coverage
  table is a chosen subset of 344 of 1,007 test files, not an index.

- Slice 3: a script moved the ten record helpers and the four names. A syntax-tree comparison
  showed that each moved function body is the same, apart from the new names. The mirror module
  lost its four alias lines. A flat copy of the six image modules printed the command help, as
  the image build check does. 1,038 recovery, image list, and image build tests and the Mypy
  gate passed.

- Slice 4: `metadata_file_contracts.py` owns the four capture-kind sets, and `MEDIA_EXTENSIONS`
  is their union with `.ply`, without the DJI `.lrf` proxy. The extractor plan names its one
  gap: it skips the Insta360 `.lrv` proxy. A new test pins the extractor tools for eight
  suffixes, with values that we took from the old code. 2,355 ingestion tests, 309 Dagster
  tests, and the Mypy gate passed.

- Slice 5: Ruff fixed 26 sites, and we removed the same step from `parse_rfc3339_ns` by hand.
  Both forms gave the same result for 15 edge cases on Python 3.14, including nanosecond,
  space-separated, and invalid stamps. Each changed site takes a string, or catches `TypeError`
  too. A check of each image base found the Splat trainer on Python 3.10 (its gsplat wheel is
  `cp310`), and its idle guard calls `api_time` on API server stamps. We kept that file and
  gave it a per-file ignore with the reason.

- Slice 6: `dev.tools.move_paths` moved the 22 modules and 18 tests and rewrote 71 files. Two
  references needed a hand edit: a test that reads the consumers' import lines, and one module
  name in `map/SORTING.md`. No manifest or script runs an intake module by path, and the
  Dagster image list names the whole `ingestion/intake/` folder. Dagster asset names stay the
  same. 8,966 main tests, 309 Dagster tests, and the Mypy gate passed.

- Slice 7: `dev.tools.move_paths` moved the 28 modules and 19 tests and rewrote 64 files. It
  does not rewrite relative imports, so `gps/assignment_sets.py` needed its four `from .`
  imports made absolute by hand. A test that reads the run module's import lines needed the new
  names. The CronJob and the manual Job still run
  `ingestion.sorter.sort_unsorted_media_by_block`, which stays in place, so the live manifests
  stay valid. The sorter image list names the moved files, and the build-context test imports
  the entry module from the staged list.

- Slice 8: a script resolved each relative import from the file's repository path, so the
  imported module stays the same in package mode. Ruff's own fix resolves against the `src`
  folders and would write `sorter.gps_assignment`, so the rule has no fix. 18 of the 37 files
  hold the converted imports in the package branch of a two-way import, which flat-copy images
  do not run. In `bridge_mapping.py` the import is for type checks only. The other 18 files
  always import as a package. Each runtime that imports in package mode uses the repository
  module names: the COLMAP runner (`PYTHONPATH=/opt/splat/python`), the sensor hub
  (`/opt/ihv`), the public API (`/app`), the sort-unsorted and Dagster images, and the
  nightly-upload Mac payload (`PYTHONPATH` is the payload root). One test pinned the old import
  text.

- Slice 9: `dev.tools.move_paths` moved the 19 modules and 13 tests and rewrote 58 files. Its
  `check` lines named Dagster metadata labels and payload keys such as `review_table`, which
  keep their names, and a historical baseline path in a test fixture. One module name in
  `ingestion/ARCHITECTURE.md` needed a hand edit. No manifest or script runs a review module by
  path, and the Dagster image list names the whole `ingestion/review/` folder.

- Slice 10: `dev.tools.move_paths` moved the 23 modules and 8 tests and rewrote 44 files.
  `api.py` became `api/app.py` and `persistence.py` became `persistence/ownership.py`, because
  a module and a package cannot share a name. The words `api` and `persistence` gave about
  1,500 `check` lines, so we searched for the unique old module names instead. The only
  leftovers are repository attribute names, such as `repository.media_jobs`, which keep their
  names. One test that reads the STT server's import lines needed the new names. The API,
  worker, and migration commands name `main`, `worker`, and `migrate`, which stay in place.

- Slice 11: a docs slice. The scan also found names that stay: database tables such as
  `gis.map_catalog_boundaries`, image paths, a file in an external team's repository, `tmp/`
  scripts, and finished TODO items that name removed files. We read each merged module before
  we moved its description.

- Slice 12: `dev.tools.move_paths` moved the 21 modules and 15 tests and rewrote 80 files. Most
  `check` lines named the `spatial_assignment` payload field, and one named the
  `gis_reference_archive` audit record kind. Both keep their names. Two tests that read import
  lines needed the new names. No Splat or workflow file changed, because the modules that
  `ingestion/workflows/` imports stay at the top of `spatial/`.

- Slice 13: `dev.tools.move_paths` moved the 11 modules and 6 tests and rewrote 40 files with
  no `check` line. The reconciliation image list names each package `__init__.py`, and the list
  closure test failed until we added the two new ones. The image `ENTRYPOINT` names
  `sensor_store_reconciliation_job`, which stays in place, so the CronJobs keep their
  arguments.

- Slice 14: we started to split `sensors/thingsboard/` and stopped, because its README keeps
  shared modules at the root. We then added a root-only direction test and a `recursive` flag
  for `forbidden_imports`. A probe import of `gdd` in `ts_kv.py` made the test fail.

- Slice 15: slice 14 missed `test_family_import_direction.py`, which already held the rule for
  the root and for sibling folders. We removed the slice 14 test and the flag. The family test
  now finds its folders on disk, so it checks `diagnostics/` and `weather_gov/` too. Only
  `diagnostics/weather_gov_investigation/` imported `weather_gov`, and diagnostics are exempt.

- Slice 16: `dev.tools.move_paths` moved the 22 modules and 9 tests and rewrote 34 files with
  no `check` line. One test built module paths from a folder and bare file names, so we added
  the folder by hand. We named the profile folder `device_profiles/`, because a folder named
  `profile/` would hide the standard `profile` module from a script that runs by path. The 8
  documented `python -m` commands in `sensors/CHIRPSTACK.md` now include the workflow folder.

- Slice 17: `dev.tools.move_paths` moved the 11 modules, 6 tests, and one test helper and
  rewrote 26 files with no `check` line. The `sensors/influxdb/` README now has a code folders
  section that states why the root modules keep their paths.

- Slice 18: a scan compared each test folder with the folders of the modules that the test
  imports. Most of its results were manifest tests that import shared helpers such as
  `k8s/nodes`, which is correct. Two results were our own misplacements from slices 6 and 9.

- Slice 19: only those two imports crossed between GIS command folders. After the move, no
  module that the Dagster image stages imports `gis.kmz`, so we removed its `COPY`, its list
  entry, and the contract pin. A KMZ tool edit no longer changes the Dagster input hash. The
  GIS direction test now finds its command folders on disk, so it also checks `gis.planning`. A
  probe import of `gis.kmz` in `gis/ugcs/route_points.py` made it fail.

- Slice 20: `dev.tools.move_paths` moved the 4 modules and 1 test and rewrote 14 files with no
  `check` line. Three operational evidence files use `application_integrations` in JSON keys,
  and the tool left them unchanged. A scan for modules that two sibling folders import found
  only layer dependencies, such as `sensors/thingsboard` transports and `ingestion/spatial`, so
  slice 19 was the only sideways case.

- Slice 21: the slice 18 scan compared imports only. A second scan also counted the repository
  paths that each test reads. It found one more misplaced test, and its other results were
  contract tests in `tests/dev` and two false positives from `import x as y` lines. A docs
  drift scan found no module name or path in the Markdown that fails to resolve.

## Closeout

We stopped after 21 slices, because the candidates ran out. Each remaining flat folder is
pinned in place by an image list, a manifest command, a Mac bundle, or the saved sensor
notebooks (candidates 20, 21, 35 to 37, 41, and 43), or it is one coherent role folder. Three
candidates wait for our decision: 6 (one build flow, which rebuilds every image once), 16
(package paths in the flat-copy images), and 20 (the backup watchdog move, which needs a Mac
redeploy). The deletion candidates also wait for our approval.

Most slices gave a flat folder role packages: `intake/`, `sorter/`, `review/`, `spatial/`, the
Field Capture service, the sensor reconciliation, the Milesight workflows, the InfluxDB
management tools, and the ChirpStack integrations. Slice 8 made every import absolute, so the
move tool can rewrite each one. Slices 15, 16, and 19 turned folder rules into direction tests
that find their folders on disk.

The closing full main suite at `9e38a80f` passed 8,977 tests, skipped 9, and failed 3. The 3
failures are the runtime layer test that sees macOS `._` entries only under full-suite load,
and its priority TODO item owns them. [Evidence](../runtime-layer-appledouble-1215/README.md) A
rerun at the same commit passed all 8,980 tests and skipped 9. The Dagster suite passed all 309
tests.

## December 16 decisions

We approved candidates 6 and 20 and chose all 4 folders for candidate 16. For the deletion
candidates, we archive what git history cannot restore and delete the rest. The manual sensor
export and Weather.gov scripts stay when they still work and duplicate no module.

- Candidate 20: the 11 watchdog modules are in `storage/scripts/mac_watchdog/`. The runner
  (`run-mac-watchdog.sh`), the LaunchAgent file, and the deployer (`deploy_mac_watchdog.sh`)
  are in `storage/macos/`. The LaunchAgent label, the installed runner, and the environment
  file keep their names. We redeployed from the slice worktree at 17:15 UTC. The preflight and
  the next two scheduled runs passed all 27 checks, and both heartbeats returned HTTP 204. The
  old watchdog copies stay unused in the bundle on the Mac. A new test checks that the
  ChirpStack archive image copies each module that its code imports. Before the move, that
  check found 13 missing imports, all from the watchdog modules in the archive folder.
- Deletion A: the 3 live RBAC objects matched their template in git with both namespaces set to
  `ihv-cenic`, and no Pod or Job used the ServiceAccount. Git history can restore them, so we
  deleted them at 17:19 UTC without an archive copy. The commit removes the relay, the two
  publisher scripts, the publisher Dockerfile and source list, the Job and RBAC templates, the
  3 tests that covered only this path, the `publisher` image in the push pipeline and the CI
  matrix, and the default image function. The `ihv-image-archive-publisher` image stays in the
  registry, because a rebuild from history would not give the same bytes.
- Manual scripts: we kept each script that still works and duplicates no module, and deleted
  the others. Git history keeps them.
  - Kept in `sensors/thingsboard/diagnostics/weather_gov_investigation/`: `check.py` (stored
    readings of the reference device), `destination.py` (the device that the sync token writes
    to), and `rules.py` (the profile and root rule chains). Each one only reads. This checkout
    has no ThingsBoard credentials file, so each run stopped at the shared credential load,
    after its imports.
  - Kept in `notebooks/diagnostics/sensor_export/`: `hub-inventory.py`, the read-only hub
    database listing, and `hub-server.py`, which tests read.
  - Deleted `verify.py` and `probe.py`. Both write to `tmp/weather-gov-investigation/`, which
    no longer exists. `probe.py` also changes the live rule chain.
  - Deleted `run-notebook.py`, because the export notebook no longer defines `output_dir`.
    Deleted `verify-exports.py` and `prepare-hub-release.py`, because their input folder
    `tmp/task-sensor-export/` is gone. Deleted `run-hub-notebook.py`, because it reads
    `sensor-data.json`, and the export notebook now writes only CSV by default.
- Candidate 16, code: the 21 modules import by package path only. The InfluxDB runtime image
  copies its modules to their package paths under `/app` and sets `PYTHONPATH=/app`. The
  s3-mirror image does the same under `/opt/ihv`. Both build checks import by module name. The
  rehearsal and notebook tests now run only the module command. A new test runs both s3-mirror
  commands from the listed files at their package paths. The 11 manifests kept their old
  digests and commands until the switch, so each one paired a command with the image that held
  it.
- Candidate 16, switch: pipeline 98142 rebuilt both images. Their build checks import the
  programs by module name. One commit pins the new digests in the 11 manifests, changes their
  commands to `python -m`, and moves the three `diagnostics/influx_runtime/` scripts to
  `runpy.run_module`. We applied the 7 InfluxDB manifests and the 2 mirror CronJobs at 18:22
  UTC. We did not apply the 2 readback Jobs, because an apply starts a full readback. The
  bridge rolled out with no restarts and forwarded new points. The first runs of the 6 InfluxDB
  CronJobs passed: both metadata snapshots stored a verified snapshot, the watchdog reported 8
  checks with no problem, both snapshot checks verified the newest snapshot, and the standby
  reconcile found no drift. A one-off Pod ran both mirror commands from the new image. The east
  mirror runs next at 10:13 UTC on December 17. A new test checks that each module a manifest
  runs with `python -m` is in its image's source list.
- Candidate 6: `k8s_image_build_common.sh` now owns the one build flow.
  `k8s_image_build_prepare` sets the shared defaults, the tag, the Job name, and the S3 key.
  Then it makes, uses, or exports the context archive. Each builder gives it one function that
  stages its context, and `k8s_image_pack_context` packs it. `k8s_image_build_publish` runs the
  shared upload, Job, and wait, and gets the digest. The runtime, Dagster, frontend, I360, and
  CVAT builders use both steps. The support builder uses only the first step, because it keeps
  its own Job template and its `SKIP_CONTEXT_UPLOAD` and `WAIT_FOR_COMPLETION` modes. The Splat
  builder keeps its own flow, because it builds up to three images from a Git or S3 context. We
  exported all 37 contexts before and after the change. 36 have the same members, modes, and
  bytes. The Dagster context holds its own builder, so only that file changed. A stubbed run of
  each publish path gave the same uploads, Job manifests, waits, digest lookups, and exports.
  The I360 builder can now export or take a prepared context. The runtime builder now stages in
  the system temporary folder, as the others do.
- Candidate 6, first build: pipeline 98142 ran the shared flow for all 31 catalog images and
  built 29 of them. The Dagster builder uploaded its context and started Kaniko, and then the
  ExifTool step got HTTP 404. SourceForge keeps only the newest ExifTool releases, and our pin,
  13.59, is gone. The sorter job failed before its build started, because its runner Pod stayed
  Pending. Neither failure came from the shared flow.
- ExifTool: the shared installer now downloads from CPAN, then from BackPAN, which keeps every
  CPAN release. The Dagster, sorter, and I360 MediaSDK images pin 13.68. Pipeline 98173 built
  the Dagster image
  (`ihv-map-dagster@sha256:9f58db02127c63942dd24fa7170c27922e1e9892cd51169cff7b372d52f5580d`),
  and its build check runs `exiftool -ver`. Pipeline 98185 built the sort-unsorted image
  (`ihv-sort-unsorted@sha256:764b5f203e54546d8ec09dd2a7b9af59765e4caabc6b553cf77c285f539c5689`).
  The deployed images keep 13.59 until their next rollout.

## Images and Mac bundles with changed code

- s3-mirror (slice 3): the image copies the new `shared_media_records.py` next to the other
  mirror modules.
- Dagster (slice 4): the image copies all of `ingestion/`, so its next build takes the new
  suffix owner.
- Slice 5 changes code in the Dagster, operations, sort-unsorted, sensor-ingestion, collector,
  reconciliation, ChirpStack local archive, InfluxDB runtime, public API, and sensor JupyterHub
  images, and in the four Mac payloads that stage `common/values/time_helpers.py`. The results
  stay the same, so no image or Mac payload needs a rebuild before its next routine one.
- Dagster (slice 6): the image copies the moved intake modules from their new paths.
- sort-unsorted and Dagster (slice 7): both images copy the moved sorter modules from their new
  paths, and their build checks test for `ingestion/sorter/scan/discovery_policy.py`. The run
  stays the same, so neither image needs a rebuild before its next routine one.
- Slice 8 changes import lines in the sort-unsorted, Dagster, COLMAP runner, sensor JupyterHub,
  public API, and InfluxDB runtime images and in the nightly-upload Mac payload. Each module
  imports the same modules as before, so none needs a rebuild or a reinstall before its next
  routine one.
- Dagster (slice 9): the image copies the moved review modules from their new paths. Its build
  check and `verify_dagster_image_in_k8s.sh` import `ingestion.review.actions.copy_requests`,
  so the verifier passes only on an image built from this commit or later. The push pipeline
  reuses an image only when its input hash matches, and the moved files change that hash, so it
  never runs the new verifier on an older image.
- Field Capture API and STT (slice 10): both images copy the whole `map/field_capture/` folder.
  The STT image `CMD` now names `map.field_capture.stt.server:app`, and the old image keeps its
  old `CMD` and its old files, so each image stays consistent. No manifest overrides that
  command, so neither image needs a rebuild before its next routine one.
- sort-unsorted and Dagster (slice 12): the sorter image list names the moved block and
  reference modules, and the Dagster build check imports
  `ingestion.spatial.footprints.boundary_fit`. The results stay the same, so neither image
  needs a rebuild before its next routine one.
- Sensor reconciliation (slice 13): the image list names the moved modules and the two new
  package files. The run stays the same, so the image needs no rebuild before its next routine
  one.
- Slice 16 changes no image or Mac bundle. The Milesight modules run only as local `python -m`
  commands, and no image list or manifest names them.
- Slice 17 changes no image or Mac bundle. No image list or manifest names the management
  modules, and PurpleAir provisioning and `public_api/provision.py` run locally.
- Dagster (slice 19): the image no longer copies `gis/kmz/` and copies the two helpers in
  `gis/common/`. Its build check now tests for `gis/common/kml_tree_mutations.py`. The runs
  stay the same, so the image needs no rebuild before its next routine one.
- Slice 20 changes no image or Mac bundle. No image list names the integration modules, and
  their two commands run locally.
- Candidate 20 (December 16): the ChirpStack archive image no longer copies the watchdog
  modules. The watchdog bundle on the Mac Studio is redeployed.
- Candidate 6 (December 16): every catalog image hashes `k8s_image_build_common.sh` and its
  builder as recipes, so the next push pipeline rebuilds all 31 catalog images once. The
  contexts stay the same, except that the Dagster context holds its changed builder. Pipeline
  98142 built 29 of them. Dagster and sort-unsorted build again with ExifTool 13.68.
- No Mac bundle: slice 1 keeps the installed Mac files the same, so the Mac needs no reinstall.
