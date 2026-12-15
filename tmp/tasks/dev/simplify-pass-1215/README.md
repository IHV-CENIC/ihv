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
  the Mac support and watchdog code ourselves.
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
6. [WAIT] One build flow for the six in-cluster image builders. Each builder repeats its
   settings, name, Job, context, digest, and export steps. The image input hash covers these
   scripts, so the next build pipeline rebuilds each image once. Wait: our decision on that
   rebuild.
7. [x] The shared-media record format (slice 3). Six mirror modules took the control-folder
       names and the JSON-line row helpers from `shared_media_verification.py` (694 lines), and
       two of them used its private helpers. `shared_media_records.py` now owns those names and
       helpers with public names. The verification module keeps the proof merge, the relay, and
       the readers (604 lines). s3-mirror image.
8. [ ] Split `k8s/nodes/cluster_node_exclusions.py` (653 lines) by role. The operations image
       runs the file alone, so its Dockerfile and the review CronJob must change too.
9. [x] The `storage/macos` file table in `storage/README.md` named 19 of 32 files (slice 2). It
       now names the ChirpStack backup agents and scripts, the checksum audit, the bisync
       template, and the two mirror scripts.

### Deletion candidates (need our approval)

- The image-archive publisher path: `push_image_from_pod.sh`, `publish_image_archive.sh`,
  `publish_image_directory_chunks.sh`, its Dockerfile and source list, and the
  `push-image-from-pod` Job and RBAC. Since `84613d01` on December 13, Kaniko pushes each image
  itself, and no build writes the image tar that this path reads.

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

## Images and Mac bundles with changed code

- s3-mirror (slice 3): the image copies the new `shared_media_records.py` next to the other
  mirror modules.
- No Mac bundle: slice 1 keeps the installed Mac files the same, so the Mac needs no reinstall.
