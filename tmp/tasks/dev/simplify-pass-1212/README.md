# Fifth simplify/docs pass (December 12)

Goal: up to 25 slices. Prefer refactors at module scale over small edits: one owner for one
concept across modules, a deep module in place of a family of shallow ones, or a package
boundary that matches ownership. Docs slices make the guides agree with the code. Each slice
keeps behavior on reachable paths, runs its focused tests, and gets its own commit. The full
suite runs at the end. Delete code only with our approval.

Result: 25 slices, all committed. The full suite, the Dagster suite, and `make lint` passed on
slice 25.

Baseline: `058a8104`. Commits use a private Git index, because other sessions share the working
tree. Slices that change code in an image or a Mac bundle go into the image list at the end of
this file.

## Evidence

- `package_graph.py` in this folder prints the two-way imports between packages. Run it from
  the repository root with `DEPTH=1` (top-level folders) or `DEPTH=2` (sub-packages).
- At depth 2 four two-way edges remain outside `ingestion/`: `dev.checks` and `dev.tools`,
  `sensors.chirpstack` and `sensors.influxdb`, `sensors.chirpstack` or `sensors.reconciliation`
  and `sensors.thingsboard` (mostly diagnostics), and `storage.s3` and `storage.scripts`.
- `test_owner.py DOMAIN` prints, for each flat test file, the source folder its imports, dotted
  strings, and paths name most often. `test_moves.py OWNERS DOMAIN OVERRIDES` turns that table
  and a file of manual owners into a mover map.
- Three read-only surveys (sensors/storage/security, ingestion/map/GIS/splat/yolo, and
  k8s/dev/common/tests/docs) give the candidates below.

## Candidates

Status: `[ ]` open, `[/]` active, `[x]` done (commit), `[SKIP]` with the reason, `[WAIT]` with
the decision it needs.

On December 12 we chose a target layout (see "Target layout" below). The candidates follow its
waves. Wave 1 splits folders that no manifest names. Wave 2 moves shared libraries down into
`common/`. Wave 3 moves code between domains. Wave 4 splits folders whose paths a CronJob, a
Mac installed copy, or a Dockerfile names. Wave 5 renames top-level folders and waits for our
choice.

### Wave 1: splits with no manifest paths

1. [x] `ingestion/sorting` (33 files): `mismatch/` (12), `metadata_report/` (7, with the
       per-set cache), `set_validation/` (5), `approval/` (4). Dagster stages the whole folder.
       A typing fixture names three modules. (slice 1)
2. [x] `sensors/dashboard/thingsboard` (42): `gdd/` (14), `soil/` (9, with the grouped layout
       and metric generation), `weather_station/` (3), `device_health/` (2). No image.
       (slice 2)
3. [x] `sensors/purpleair` (25): `historical/` (7), `provisioning/` (3), `atmos41/` (3). The
       collector image modules and shared modules stay at the root. (slice 3)
4. [x] `ingestion/media` (39): `capture/` (9), `extractor/` (6), `gps_evidence/` (7). The 12
       I360 modules stay, because the I360 media SDK image copies 6 and runs 2 by module path.
       They move in wave 4 (candidate 19). (slice 4)
5. [x] Tests mirror source sub-packages. `tests/ingestion` (slice 5), `tests/sensors` (slice
       6), `tests/k8s` with `tests/storage` (slice 7), and the other seven domains (slice 8)
       are done. Every test folder is a package, so names can repeat across folders.

### Wave 2: shared libraries into `common/`

6. [x] `storage/s3` to `common/s3`, with the `s3_` prefix dropped. `verified_s3_promotion` went
       to `ingestion/storage/`, which holds the other ingestion S3 operations. (slice 9)
7. [x] `map/postgres` runtime and JSON helpers to `common/postgres` as `runtime` and
       `json_adapter`. The TLS sidecar files stay in `map/`. (slice 10) Follow-up: the Dagster
       image still creates `/workspace/map/postgres/__init__.py`, because the webserver and
       daemon commands in `dagster.yaml` touch it. Remove both in one change with a Dagster
       deploy.
8. [x] The GIS format primitives to `common/gis`: `coordinate_parsing`, `xml_namespaces`,
       `kml_tree_queries`, and `kml_polygon_geometry`. `gis_files` and `text_normalization`
       hold GIS decisions, so they stay in `GIS/common`.
       `tests/common/test_package_direction.py` guards `common/`. (slice 11)
9. [x] Sensor-only config: `service_urls`, `config_loading`, and `config_placeholders` are one
       module, `sensors/transport/service_config.py` (slice 12). [SKIP] `k8s/runtime` to
       `common/`. Blocker: `k8s/runtime` is the shared Kubernetes layer, with Python and shell
       helpers in one place. Moving the Python half splits that owner and changes seven images
       and a flat `/app/` copy, for little gain.

### Wave 3: moves between domains

10. [ ] `ingestion/sensors` (22 files) to `sensors/store/`. `migration_sessions.py` goes to
        `k8s/migrations/`. Coordinated: sensor-ingestion and reconciliation images, five
        manifests.
11. [WAIT] The sorter no longer stages `GIS/scripts` or `GIS/kmz` (slice 13). `GIS/scripts` is
    now `GIS/ugcs/` and `GIS/sensor_sheet/` (slice 14). Wait: our choice to keep or drop the
    GIS commands in the Dagster image.
    `test_dagster_list_leaves_out_only_code_that_cannot_import_in_the_image` says the image
    ships them for commands in its Pods.
12. [x] Alert delivery (12 modules) from `k8s/failure_logging` to `k8s/alerting/` (slice 15).
        Images: failure-runtime, s3-mirror, alert-audit-backup, sorter. Mac bundles change.
13. [x] Replay (slice 16, with the Dragino numeric family and family subfolders):
        `sensors/influxdb` fleet backfill and Dragino numeric history plus the chirpstack SE01
        and ATMOS replay modules to `sensors/replay/`. Ends the chirpstack and influxdb cycle.
        Reconciliation image stages 6.
14. [x] `sensors/influxdb/probe_depths*` to `sensors/inventory/` (slice 17).
        `kubectl_batch_api` to `ingestion/kubernetes/`.

### Wave 4: splits with manifest or installed paths

15. [/] `sensors/thingsboard` (75): `gdd/`, `weather_gov/`, `rule_chains/`, `upgrade_backup/`,
    `kafka/`, `apogee_uv/`. The client stays at the root. Slice 20 made `gdd/` (with KSTS),
    `rainfall/`, and `apogee_uv/`. Slice 21 made `rule_chains/`, `upgrade_backup/`, and
    `kafka/`. [WAIT] `weather_gov/`. Wait: the collector image stages it and a CronJob names
    it, so it moves with an image rebuild and pin.
16. [/] `sensors/chirpstack` (56): `milesight/` (26, done in slice 24). `sensors/influxdb`:
    `operator/` (12).
17. [/] `ingestion/odm` (58, done in slice 23): `direct/`, `sorted/`, `survey/`. [WAIT]
    `ingestion/dagster` (74): `health/`, `production/`, `sorted/`, `upload_watcher/`,
    `standalone/`, `review/`. Wait: `dagster.yaml` loads `dagster_defs` and
    `dagster_report_queue` by module path, so those two moves need a live apply with the image.
18. [WAIT] `storage/recovery` (47): `protection/` and `mirror/`. `k8s/monitoring`:
    `prometheus_bridge/`, `alert_audit/`, `external_monitor/`, `rules/`. Wait: the ODM state
    and CVAT backend backup CronJobs run their modules by path, so those moves need a live
    apply.
19. [/] `ingestion/catalog` (31, done in slice 22), `map/field_capture` (32), `splat/scripts`
    (33), `yolo/scripts` `cvat/`. `ingestion/media` I360 modules (12) to `i360/`, with an I360
    media SDK image rebuild and pin.

### Other candidates

20. [ ] One Prometheus API client for the external monitor and the alert query (the WAL check
        and diagnostics client differ, RISKY).
21. [ ] Media-file suffix sets: one leaf module of named base sets in `ingestion/contracts/`.
        Callers keep their own sets (they differ, RISKY to merge).
22. [x] One owner for the YOLO vineyard labels (slice 18) (4 copies match the CVAT label JSON).
23. [SKIP] Dragino codec merge (`dragino_codec_safety` and `dragino_history_codec`). Blocker:
    the local archive image and the Mac archive deploy stage only `dragino_history_codec.py`. A
    merge would ship the live hardening code to the archive host.
24. [x] `dev.checks` and `dev.tools` cycle (slice 19): move `normalized_python` into
        `python_source_facts`.
25. [x] Docs (slice 25): the layout tables in `README.md` and `ARCHITECTURE.md` (`glasses/`,
        `dev/images/`), `dev/README.md:27`, `common/README.md`, `tests/README.md` support list,
        the registry diagnostics project path. Do this after the moves.
26. [SKIP] Move `ingestion/deploy/runtime-images.env` to `ingestion/config/`. Blocker: the
    Dagster source list stages `ingestion/config/`, so a pin there would rebuild Dagster on
    every pin commit. The pins stay in `ingestion/deploy/`, outside every build context.

### Wave 5: top-level renames (WAIT)

27. [WAIT] `yolo/` to `vision/`, `splat/` to `reconstruction/`, `GIS/` to `gis/`. Wait: our
    choice, and a notice to the other teams. [REORG.md](../../../../REORG.md) (`6fecadf6`)
    keeps the familiar top-level paths.

### Deletion candidates (need our approval)

- `ingestion/kubernetes/splat_training_image.py`: only its test uses it.
- `sensors/influxdb/dragino_numeric_codec_types.py`: only its test uses it.
- `dev/tools/list_py_sizes.py`: nothing names it.
- The `MCP_IMAGE*` exports in `k8s/images/build_support_image_in_k8s.sh:170-173`.

## Target layout

Every domain uses the same inner shape: `README.md`, concept sub-packages with no name
prefixes, `k8s/` for Kubernetes files, `config/` for shared settings, and `diagnostics/` for
tools that production code never imports. These folder names follow
[REORG.md](../../../../REORG.md), which another session added on December 12. Imports go one
way: `common`, `k8s`, `storage`, `sensors`, `ingestion`, `GIS`, `map`. `common/` holds building
blocks with no domain rules. Tests mirror the source sub-packages.

## Progress

- Repair `c159f227`: the pin file left the `ingestion/` root for `ingestion/deploy/`. The
  project layout test missed the first location, because it lists files from the Git index.
  From here on, checks run against a private index that holds the slice.
- Tool `cef6f22b`: `dev.tools.move_python_modules` moves modules and rewrites references.
- Slice 1: `ingestion/sorting` split into four subfolders. Baseline 2,891 focused tests. After:
  3,567 focused and `tests/dev` tests, 1,929 sensors tests, 167 Dagster tests, and the Mypy
  gate passed. Review skipped: a mechanical rename by the tested tool, and the moved files
  changed only in import lines and docstring references.

- Slice 2: `sensors/dashboard/thingsboard` split by dashboard. The mover flagged two soil
  commands that read `__file__`. Their `parents[3]` root became `sensors/` one level deeper, so
  they now use `parents[4]`, and a new test checks their default files (red with the old
  depth). Four source-text assertions named old modules. One was negative and passed without
  checking anything. They now name the new modules. 2,962 sensors, GIS, dev, and common tests
  and the Mypy gate passed.

- Tool `d20a20e0` and the next tool commit: the mover adjusts `parents[N]`, reports old names
  left in strings, comments, and docs, splits mixed imports, and skips the recorded audits in
  `tests/fixtures/operational_evidence/`.
- Slice 3: `sensors/purpleair` split by job. The `check` lines found a positive source-text
  assertion and a `-c` import string that named old modules. Both now name the new modules.
  4,297 sensors, GIS, dev, common, and k8s tests and the Mypy gate passed.
- Slice 4: `ingestion/media` split by job. The I360 modules stay, so the I360 media SDK image
  keeps its inputs. Two docstrings grew past the line limit with full module paths and were
  rewrapped. 6,110 ingestion, common, storage, sensors, dev, map, and GIS tests, 167 Dagster
  tests, and the Mypy gate passed.
- Repair `7a386671`: the YOLO build context test failed on HEAD. `353f2c5c` from another
  session put `--exclude` options before `-czf`, and the test's fake `tar` copied `$2`. It now
  copies the argument after the short `f` option.
- Slice 5: `tests/ingestion` mirrors its source folders. A scratch owner script ranked each
  test's imports, dotted strings, and paths by source folder. We placed about 20 unclear tests
  by name and docstring. The mover ran 5 minutes without finishing, because 228 moves made more
  patterns than `re` caches. A stem check before the patterns cut that to 10 seconds.
  Collection held 8,421 tests before and after. The full main suite (8,412 passed, 9 skipped),
  167 Dagster tests, and the Mypy gate passed. Review skipped: the tested mover made the moves,
  the collected test count did not change, and the full suite passed.
- Slice 6: `tests/sensors` mirrors its source folders. `test_owner.py` now ranks folders across
  every domain, and `test_moves.py` cuts a folder at its first `k8s` or non-package part. The
  table sent 21 tests to other domains. Four went back to `sensors/`, one went to a different
  domain, and one more moved out by hand, so 18 tests left `tests/sensors/`. Each moved file
  matched its pre-move blob after the mover's own rewrite, so no edit from another session came
  in. A clean worktree of the slice tree collected the same 8,427 tests as HEAD and passed the
  full main suite (8,418 passed, 9 skipped) and 167 Dagster tests.
- Slice 7: `tests/k8s` and `tests/storage` mirror their source folders. `test_moves.py` no
  longer moves a folder up when it holds no Python file, so a test of `k8s/jobs/*.sh` goes to
  `tests/k8s/jobs/`. We placed 20 tests by hand, mostly where a shared client outweighed the
  test's subject. Each moved file matched its pre-move blob after the mover's rewrite. A clean
  worktree collected the same 8,427 tests and passed the full main suite (8,418 passed, 9
  skipped) and 167 Dagster tests.
- Slice 8: the last seven domains mirror their source folders. 258 files moved, and 82 went to
  the domain they exercise, including the new `tests/security/` and `tests/sage/`. The mover
  adjusted `parents[N]` text inside the fixture strings of its own test, so that file went back
  to its base blob. Follow-up: `adjust_file_parents` should skip string literals. The first
  worktree run also failed `test_mcp_budget_allows_healthy_multichunk_publication[2]` with
  exit 124. That test has a margin of 1.3 s under the scaled 2 h budget, so load from 8 workers
  can use it up. It passed 3 of 3 runs alone and in the second full run. Follow-up: widen that
  margin. The second worktree run collected the same 8,427 tests as HEAD and passed the full
  main suite (8,418 passed, 9 skipped) and 167 Dagster tests.
- Slice 9: `storage/s3` moved to `common/s3`. The mover rewrote 110 files. We edited five forms
  by hand: the sorter's folder COPY, the Mac installer's folder and its `storage/` file loop,
  the folder list in the sorter test support, and the old COPY assertion. Five source lists
  were sorted again. The focused set passed (6,102 passed, 9 skipped) except
  `test_forwarding_report_runs_as_a_standalone_script`, which reads tracked paths from the
  shared index. The clean worktree run checks it.
- Slice 10: `map/postgres/postgres_json.py` and `postgres_runtime.py` moved to
  `common/postgres/`. The mover rewrote 44 files. By hand we removed the `map/postgres` package
  marker from five images, the reconciliation `COPY map/`, and two explicit copies that a
  `common/` copy covers. We also fixed the `tests/common/s3` package docstring from slice 9.
- Slice 11: four GIS format helpers moved to `common/gis/`. The mover rewrote 46 files. It
  missed three paths that tests build from parts, such as `REPO_ROOT / "GIS" / "kmz" / ...`. We
  fixed them by hand. Follow-up: the mover could report a split path join that ends in a moved
  file name.
- Slice 12: the three sensor-only config modules merged into
  `sensors/transport/service_config.py`. The mover moved `config_loading` and its test. We
  merged the other two modules and the import lines of four callers by hand.
- Slice 13: the sorter image dropped `GIS/scripts/` and `GIS/kmz/` and two build checks. The
  closure test still matches the sorter list. We also fixed two test guide rows that slices 11
  and 12 left stale. The guide gives paths relative to `tests/`, and the mover rewrites only
  full paths. Follow-up: teach the mover that form.
- Slice 14: `GIS/scripts` split into `GIS/ugcs/` (11) and `GIS/sensor_sheet/` (10), with
  shorter names. The mover rewrote 37 files. By hand we fixed the Dagster folder copies, the
  Dagster closure test, the GIS direction test, four retired-name guards, one split path, three
  docstrings, the GIS guide prose, and 11 test guide rows.
- Slice 15: 12 alert modules moved to `k8s/alerting/` with shorter names, and 11 tests and one
  test helper followed. Two Prometheus bridge tests moved to `tests/k8s/monitoring/`. The mover
  rewrote 61 files and kept the old names as import aliases, so we renamed the aliases by hand.
  We also fixed the sorter closure prefix, one baked-sender fixture path, one packaging table,
  and two source guards. We added a direction test for `k8s/alerting`. No live manifest names
  an alert module, and each image or Mac bundle ships the shell callers and the modules
  together. Follow-up: the mover keeps old bound names as aliases after a rename.
- Slice 16: 23 history repair modules moved to `sensors/replay/` in four family subfolders, and
  8 tests followed. We added the Dragino numeric family, because its planning and artifact
  modules import the fleet backfill. Without it the move would make a new cycle. The mover
  rewrote 42 files. By hand we renamed the old-name aliases in six tests, fixed six source
  guards and one retired-path guard, re-sorted the reconciliation list, and replaced 21 bare
  file names in two sensor guides. We added a direction test, and `sensors/influxdb` now
  imports no `sensors/chirpstack` module.
- Slice 17: `probe_depths` and `probe_depth_record` moved to `sensors/inventory/`, and
  `kubectl_batch_api` moved to `ingestion/kubernetes/`. The mover stops at an import line with
  a `noqa` comment, so we changed that line by hand first. The public API Dockerfile copied
  several files to one folder in one line, so we gave `probe_depths.py` its own COPY line. A
  copy of that layout imports the server and finds the depth file. The Dagster list now also
  stages `sensors/inventory/__init__.py`. Follow-up: teach the mover to keep a trailing comment
  on an import line.
- Slice 18: `yolo/cvat/vineyard_labels.py` owns the semantic and instance label sets. The shim
  and the launcher import it, and `FINAL_LABELS` is gone. Its test moved the two profile checks
  from the export tests, added the dataset check, and scans `yolo/` for another copy. The trial
  script copy stays (TRIALS.md). One Dagster build-context test failed once under `-n 8` in the
  shared checkout and passed alone, while another session edited Dagster files.
- Slice 19: `normalized_python` and its docstring stripper moved into
  `dev/tools/python_source_facts.py`. The preservation check gained the repository's root
  bootstrap, so its documented by-path command still works. Its two normalization tests moved
  to the owner's test file. A direction test keeps `dev/tools` free of `dev.checks`. No image
  stages these files.
- Slice 20: `sensors/thingsboard/` gained `gdd/` (GDD and KSTS, 16 modules), `rainfall/` (3),
  and `apogee_uv/` (4). Their tests moved to mirrored folders, and the block dashboard test
  moved to `tests/sensors/dashboard/thingsboard/gdd/`. A direction test keeps the root modules
  free of the three folders. Rolling rainfall still reads the ATMOS 41 device ID from the GDD
  calendar contract, and the test names that one exception.
- Slice 21: `sensors/thingsboard/` gained `rule_chains/`, `upgrade_backup/`, and `kafka/`. The
  JavaScript transforms and the remote shell helpers moved with the modules that read them by
  sibling path. The helpers are streamed over stdin, so their new names never reach the
  cluster. The Makefile targets and the native validation script call the new module paths. No
  image stages these files.
- Slice 22: `ingestion/catalog/` gained `live/` (15 modules), `local/` (8), and `stac/` (4).
  The shared change-source label moved out of the old `catalog_audit.py` into the root
  `change_source.py`, which ended the cycle between the root and the filesystem layout. The
  mover chained two renames when `stac.py` became `stac/search.py` (it wrote
  `ingestion.catalog.stac.search.items`), and we fixed those imports by hand. A direction test
  keeps the adapters apart and lets only `catalog_backends.py` pick one.
- Slice 23: `ingestion/odm/` gained `survey/` (11 modules), `direct/` (38), and `sorted/` (6),
  in that layer order. The runner moved to the root, above both families. Two shared names
  broke the layers: the Big route rule (now the root `area_names.py`) and the RTK summary (now
  `sorted/rtk_summary.py`). The mover kept old names as aliases in 17 files, and a token-level
  script renamed them. The geometry guard is read by sibling file name, so that path changed by
  hand.
- Slice 24: `sensors/chirpstack/` gained `milesight/` (25 modules and the EM500 decoder file).
  The generic JavaScript decoder runner became the root `codec_runner.py`, because Dragino and
  TEROS 22 code reached into the Milesight decoder module for it. The pinned-decoder loader
  joined the profile contract, so the decoder module is gone. A file-list test, three test
  rows, and the `.gitattributes` and `.prettierignore` entries for the decoder needed hand
  edits. No image stages these files.
- Slice 25: the README folder table and the glasses paths in `README.md` and `ARCHITECTURE.md`
  match the tree, and a layout test now checks the table. The registry diagnosis help names
  `ihv-cenic1/ihv`. Every helper that `tests/README.md` names exists, so the support list
  needed no change. We did not add a full helper index, because it would be one more list to
  drift. `dev/README.md` and `common/README.md` had no stale paths.

## Images and Mac bundles with changed code

- Dagster: slice 1 (`ingestion/sorting/`), repair `c159f227` (script headers and the
  `dagster.yaml` comment), slice 4 (`ingestion/media/`).
- Slice 9 (`common/s3`): Dagster, sorter, Field Capture and Field Capture STT, alert audit
  backup, and CVAT semantic launcher. Mac: the nightly upload payload of
  `storage/macos/install_macos_support.sh`.
- Slice 10 (`common/postgres`): Dagster, sorter, sensor ingestion, reconciliation, Field
  Capture and Field Capture STT.
- Slice 11 (`common/gis`): Dagster and sorter.
- Slice 12 (`sensors/transport/service_config`): reconciliation.
- Slice 13 (sorter GIS staging): sorter.
- Slice 14 (`GIS/ugcs`, `GIS/sensor_sheet`): Dagster.
- Slice 15 (`k8s/alerting`): failure runtime, S3 mirror, alert audit backup, and sorter. Mac:
  the external cluster monitor and the ChirpStack watchdog bundles.
- Slice 16 (`sensors/replay`): reconciliation.
- Slice 17 (`sensors/inventory` probe depths, `ingestion/kubernetes`): public API, Dagster, and
  sorter.
- Slice 18 (`yolo/cvat/vineyard_labels`): YOLO26 shim and semantic launcher.
- Slice 20 (`sensors/thingsboard/apogee_uv/records`): reconciliation.
- Slice 22 (`ingestion/catalog`): sorter and Dagster.
- Slice 23 (`ingestion/odm`): Dagster and operations (the big-sets tick).
