# Changelog

## Unreleased

- **Extended documentation-review cleanup for GIS KMZ references**: Updated `GIS/README.md` to
  point at the current `IHV 2026-05-26.kmz` export and removed stale references to the older
  nonexistent KMZ filename. Verified the slice with focused README path checks and markdown
  diagnostics.

- **Extended documentation-review cleanup for local env guidance**: Replaced nonexistent
  `.env.example` and `mcp/.env.example` copy instructions in `README.md`, `scripts/README.md`,
  and `mcp/README.md` with direct guidance to create the needed local `.env` files from the
  documented variables. Verified the slice with focused README searches and markdown
  diagnostics.

- **Extended documentation-review cleanup for manifest helper paths**: Corrected the stale
  `python/submit_scene_manifest.py` entry in `splat/scripts/README.md` so the documented helper
  name now matches the current script location. Verified the slice with focused README path
  checks and markdown diagnostics.

- **Extended documentation-review cleanup for splat README command paths**: Corrected the
  `extract_video_frames.py` and `submit_gpu_smoke.sh` command paths in `splat/README.md` so the
  documented commands now match the current script locations. Verified the slice with focused
  README path checks and markdown diagnostics.

- **Extended documentation-review cleanup for push relay helpers**: Corrected
  `push_image_from_pod.sh` path guidance in `splat/README.md` and `splat/scripts/README.md`,
  and clarified the shared helper description in `scripts/README.md`, so the docs now point at
  the real `./scripts/push_image_from_pod.sh` relay helper. Verified the slice with focused
  README path checks and markdown diagnostics.

- **Started documentation-review cleanup for shared wait helpers**: Corrected `wait_job.sh`
  path guidance in `splat/scripts/README.md` and clarified the shared helper role in
  `scripts/README.md` so the docs now point at the real `./scripts/wait_job.sh` helper.
  Verified the slice with focused markdown diagnostics.

- **Improved shared job-inspection shell readability**: Updated `scripts/check_job.sh` with
  clearer comments around namespace parsing, timeout/default status semantics, and non-wait
  success handling, and refreshed the matching `scripts/README.md` entry to describe the
  helper's pod/log triage output. Verified the slice with focused `bash -n`.

- **Improved local image upload shell readability**: Updated
  `splat/scripts/upload_local_images.sh` with clearer comments around local source resolution,
  temporary AWS config/profile setup, endpoint override handling, and ordered JPEG sync
  filtering. Verified the slice with focused `bash -n`.

- **Improved additional shared helper shell readability**: Updated `splat/scripts/common.sh`
  with clearer comments around secret source-namespace resolution, bootstrap-before-sync
  behavior, staged-manifest apply expectations, and the shared apply-plus-wait job flow.
  Verified the slice with focused `bash -n`.

- **Fixed splat check-job helper references**: Corrected stale `splat/scripts/check_job.sh`
  guidance across `splat/scripts/submit_scene.sh`, `splat/images/build_images_in_k8s.sh`,
  `splat/README.md`, `splat/scripts/README.md`, and `splat/TODO.md` so the live docs and shell
  output now point at the real shared helper path, `./scripts/check_job.sh`. Verified the shell
  slice with focused `bash -n`.

- **Improved standalone Nerfstudio runner shell readability**: Updated
  `splat/scripts/run_nerfstudio_standalone.sh` with clearer comments around mounted-helper
  fallback behavior, EXIT-trap status reporting, provenance writes, and env-driven Nerfstudio
  argument expansion. Verified the slice with focused `bash -n`.

- **Improved scene cleanup shell behavior and readability**: Updated
  `splat/scripts/cleanup_scene.sh` to remove upload and scene-runner Jobs alongside the
  existing COLMAP/train cleanup paths, clarified the config/namespace fallback comments, and
  refreshed the matching `splat/scripts/README.md` description. Verified the slice with focused
  `bash -n`.

- **Improved scene-submit shell readability**: Updated `splat/scripts/submit_scene.sh` with
  clearer comments around local-versus-server manifest staging, delegated runner behavior,
  optional build-context uploads, and local wait-mode/job-name setup. Verified the slice with
  focused `bash -n`.

- **Improved Nerfstudio submit-wrapper shell readability**: Updated
  `splat/scripts/submit_nerfstudio_job.sh` with clearer comments around S3 prefix
  normalization, shared namespace/secret bootstrap, RBAC validation, and rerun behavior.
  Verified the slice with focused `bash -n`.

- **Improved Nerfstudio viewer-wrapper shell readability**: Updated
  `splat/scripts/submit_nerfstudio_viewer_job.sh` with clearer comments around the shared
  bootstrap path, run-ID derivation, dataset-prefix fallback, and rerun behavior. Verified the
  slice with focused `bash -n`.

- **Improved viewer-exposure shell readability**: Updated
  `splat/scripts/expose_nerfstudio_viewer.sh` with clearer comments around job resolution,
  temp-manifest staging, and the render/apply flow. Verified the slice with focused `bash -n`.

- **Improved shared splat shell-helper flow comments**: Extended `splat/scripts/common.sh` with
  clearer commentary for in-cluster kubeconfig setup, secret-sync fast paths, wait-helper
  fallback selection, and the render/apply lifecycle used by staged Job helpers. Verified the
  slice with focused `bash -n`.

- **Improved splat verification shell readability**: Updated `splat/scripts/verify_run.sh` with
  clearer comments around the env-toggle snapshot, per-stage verification flow, and
  compatibility log-marker checks. Verified the slice with focused `bash -n` and file-scoped
  diagnostics.

- **Improved shared splat shell-helper readability**: Cleaned up misleading indentation in
  `splat/scripts/common.sh` and clarified the cross-namespace RBAC branch for secret-sync
  permissions. Verified the slice with focused `bash -n`.

- **Expanded typed indexer entrypoint docstrings**: Updated
  `mcp/src/ihv/indexer_entrypoint_helpers.py` with fuller documentation for the shared
  extension-resolution, config-building, discovery, and runtime-delegation flow. Verified the
  slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorter reporting test docstrings**: Added the missing module docstring plus helper
  and top-level test docstrings to `tests/test_sorter_reporting.py`. Verified the slice with a
  focused `pytest` run covering that file.

- **Expanded GPS sidecar test docstrings**: Added the missing module docstring and documented
  the regression tests in `tests/test_gps_sidecar.py`. Verified the slice with a focused
  `pytest` run covering that file.

- **Expanded sensor-sheet test docstrings**: Added module, helper, and test-function docstrings
  to `tests/test_enrich_sensor_sheet.py`. Verified the slice with a focused `pytest` run
  covering that file.

- **Expanded sorter runtime test docstrings**: Added the missing module docstring to
  `tests/test_sorter_runtime.py`. Verified the slice with a focused `pytest` run covering that
  file.

- **Expanded GPS seam test docstrings**: Added helper and class docstrings to
  `tests/test_gps_seam_detection.py`. Verified the slice with a focused `pytest` run covering
  that file.

- **Expanded experimental Helm validator shell comments**: Added the missing purpose and usage
  header to `splat/_wip/validate_helm_splat_argo.sh`, then reran the focused shell-header scan
  to confirm no immediate top-of-file comment gaps remain in the scanned first-party shell
  paths. Verified the slice with focused `bash -n`.

- **Expanded splat env-helper shell comments**: Updated `splat/scripts/storage_env.sh`,
  `splat/scripts/load_yaml_env.sh`, and `splat/scripts/scene_env.sh` with fuller shell-style
  documentation for secret decoding, YAML env loading, and scene-template expansion behavior.
  Verified the slice with focused `bash -n` and file-scoped diagnostics.

- **Expanded sorter reporting-path test docstrings**: Added test-function docstrings to
  `tests/test_sorter_reporting_paths.py`. Verified the slice with a focused `pytest` run
  covering that file.

- **Expanded ThingsBoard sync test docstrings**: Added module and function docstrings to
  `tests/test_sync_thingsboard_device_blocks.py`. Verified the slice with a focused `pytest`
  run covering that file.

- **Expanded mapping and KMZ test docstrings**: Added module and function docstrings to
  `tests/test_generate_device_block_map.py` and `tests/test_normalize_ihv_kmz.py`. Verified the
  slice with a focused `pytest` run covering both files.

- **Expanded subprocess helper docstrings**: Updated `mcp/src/ihv/subprocess_helpers.py` with
  fuller shared command-runner documentation and added module/function docstrings to
  `tests/test_subprocess_helpers.py`. Verified the slice with a focused `pytest` run covering
  that file.

- **Expanded dashboard test docstrings**: Added module and test-function docstrings to
  `tests/test_thingsboard_import_dashboard.py`,
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, and
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`. Verified the slice with a
  focused `pytest` run covering those three files.

- **Expanded MCP video indexer docstrings**: Updated `mcp/src/ihv/video_indexer.py` with fuller
  Google-style documentation for the shared video indexing entrypoint and its per-path
  processing helper. Verified the slice with focused `python -m py_compile` and file-scoped
  diagnostics.

- **Expanded MCP server wrapper docstrings**: Updated `mcp/src/ihv/mcp_server.py` with fuller
  Google-style documentation for the FastMCP server builder, MCP tool wrappers, tool allow-list
  validation, and the CLI entrypoint. Verified the slice with focused `python -m py_compile`
  and file-scoped diagnostics.

- **Expanded MCP indexing runtime docstrings**: Updated `mcp/src/ihv/indexing_runtime.py` with
  fuller Google-style documentation for indexer state loading/persistence, shared run/path
  result dataclasses, config builders, and the shared indexing loop/entrypoint helpers.
  Verified the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Refreshed Hub restart email blocker evidence**: Re-checked the live `ihv-cenic` namespace
  and confirmed that `jhub-hub-restart-email` is still absent, no reusable SMTP-related Secret
  or ConfigMap settings exist in the namespace, and the JupyterHub hub resources expose no
  reusable relay configuration. Documented the blocker path in `TODO.md` and kept the task
  blocked pending real SMTP credentials.

- **Expanded MCP server-config docstrings**: Updated `mcp/src/ihv/mcp_server_config.py` with
  fuller Google-style documentation for access, transport, and server config dataclasses plus
  the environment loaders that build the shared MCP runtime settings. Verified the slice with
  focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP retrieval runtime docstrings**: Updated `mcp/src/ihv/retrieval_runtime.py`
  with fuller Google-style documentation for retrieval configuration, normalized
  payload/candidate records, score-fusion helpers, and the shared search/fetch runtime methods
  used by the MCP server. Verified the slice with focused `python -m py_compile` and
  file-scoped diagnostics.

- **Expanded MCP chunk-utility docstrings**: Updated `mcp/src/ihv/chunk_utils.py` with fuller
  Google-style documentation for source-path normalization, chunk/document ID generation,
  chunk-record assembly, and sliding-window grouping. Also relaxed the local `sort_key`
  callback annotation so file-scoped diagnostics stay clean. Verified the slice with focused
  `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP Qdrant helper docstrings**: Updated `mcp/src/ihv/qdrant_helpers.py` with
  fuller Google-style documentation for payload factories, collection lifecycle helpers, and
  the batched embedding/upsert flow. Verified the slice with focused `python -m py_compile` and
  file-scoped diagnostics.

- **Expanded MCP chunk-model dataclass docstrings**: Updated `mcp/src/ihv/chunk_models.py` with
  fuller Google-style attribute documentation for the shared page, code, image, video, and
  normalized chunk records used across retrieval indexers. Verified the slice with focused
  `python -m py_compile` validation.

- **Expanded sorter set-date record docstrings**: Updated
  `scripts/ihv_sorter/set_date_resolution.py` with fuller Google-style attribute documentation
  for the exported `SetDateInfo` record that carries final date provenance through sorter
  outputs. Verified the slice with focused `python -m py_compile`; file-scoped diagnostics only
  reported the module's existing unresolved sibling-import warnings.

- **Expanded sorter shared-model docstrings**: Updated `scripts/ihv_sorter/models.py` with
  fuller Google-style attribute documentation for file assignments, media sets, S3 discovery
  context, report output paths, input context, and the exiftool runtime record. Verified the
  slice with focused `python -m py_compile` validation.

- **Expanded i360 metadata summary helper docstrings**: Updated
  `scripts/ihv_sorter/build_i360_embedded_table.py` by extracting the scan/write pipeline into
  named helpers with fuller Google-style documentation for metadata scanning, row assembly, and
  CSV output. Verified the slice with focused `python -m py_compile` validation.

- **Expanded MCP page-chunking and embedding helper docstrings**: Updated
  `mcp/src/ihv/page_chunking.py` and `mcp/src/ihv/embeddings.py` with fuller Google-style
  documentation for page segmentation, chunk assembly inputs, embedding runtime configuration,
  and `fastembed` constructor kwargs. Verified the slice with focused `python -m py_compile`
  validation.

- **Expanded MCP chunking and auth utility docstrings**: Updated
  `mcp/src/ihv/artifact_chunking.py` and `mcp/src/ihv/mcp_server_auth.py` with fuller
  Google-style documentation for artifact-specific chunk builders, request authorizer behavior,
  and middleware request handling. Verified the slice with focused `python -m py_compile`
  validation.

- **Expanded sorter date-cache and seam helper docstrings**: Updated
  `scripts/ihv_sorter/set_date_cache.py` and `scripts/ihv_sorter/set_report_ranges.py` with
  fuller Google-style documentation for cache-entry bookkeeping, candidate collection side
  effects, and the range/seam summary helpers used in set reports. Verified the slice with
  focused `python -m py_compile` validation.

- **Expanded MCP tunnel and restart-validation helper comments**: Updated
  `mcp/scripts/ngrok_tunnel.sh` and `mcp/scripts/validate_mcp_restart_cronjob.sh` with fuller
  shell-style documentation for ngrok port selection, SSE usage notes, restart-validation
  arguments, and local command prerequisites. Verified the slice with focused `bash -n`
  validation.

- **Expanded MCP macOS LaunchAgent helper comments**: Updated
  `mcp/scripts/install_launchagent.sh`, `mcp/scripts/uninstall_launchagent.sh`, and
  `mcp/scripts/macos_bootstrap.sh` with fuller shell-style documentation for LaunchAgent
  install/uninstall flows, bootstrap env overrides, and wrapper-level failure modes. Verified
  the slice with focused `bash -n` validation.

- **Expanded macOS storage wrapper comments**: Updated `storage/macos/run-s3-mount.sh`,
  `storage/macos/run-cephfs-mount.sh`, and `storage/macos/run-nightly-upload.sh` with fuller
  shell-style documentation for LaunchAgent entrypoints, env-file ownership, and wrapper-level
  failure modes. Verified the slice with focused `bash -n` validation.

- **Expanded sorter launch helper comments**: Updated `mcp/scripts/sort_unsorted_common.sh`
  with fuller shell-style documentation for template/input validation and ConfigMap
  `--from-file` assembly. Verified the slice with focused `bash -n` validation.

- **Expanded storage mount and upload helper comments**: Updated
  `storage/scripts/mount_s3_rclone.sh`, `storage/scripts/mount_s3_s3fs.sh`, and
  `storage/scripts/upload_ihv_data.sh` with fuller shell-style documentation for backend mount
  dispatch, config-path/config-file handling, macOS mount-path guidance, and the upload
  volume-verification guard. Verified the slice with focused `bash -n` validation.

- **Expanded MCP indexing script docstrings**: Updated `mcp/scripts/embed_chunks.py` and
  `mcp/scripts/extract_papers.py` with fuller module and CLI entrypoint documentation for the
  extract-and-embed indexing steps. Also fixed one adjacent slice-formatting issue in
  `embed_chunks.py`. Verified the slice with focused `python -m py_compile` and file-scoped
  diagnostics.

- **Expanded sorter runtime docstrings**: Updated `scripts/ihv_sorter/runtime.py` with fuller
  Google-style documentation for the CLI argument parser and runtime/input resolution helpers.
  Also aligned the module's sibling imports to the package-relative pattern already used in the
  sorter package so file-scoped diagnostics stay clean. Verified the slice with focused
  `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP utility docstrings**: Updated `mcp/src/ihv/result_formatting.py` and
  `mcp/src/ihv/file_discovery.py` with fuller Google-style documentation for retrieval result
  envelopes, missing-result helpers, and extension-based file discovery utilities. Verified the
  slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorter discovery and assignment helper docstrings**: Updated
  `scripts/ihv_sorter/scan_discovery.py` and `scripts/ihv_sorter/gps_assignment_sets.py` with
  fuller Google-style documentation for media discovery helpers and the progress-tracker
  protocol used during GPS assignment. Also fixed one adjacent slice-formatting issue in the
  discovery helper and aligned the assignment-set module to the sibling relative-import pattern
  already used in the sorter package. Verified the slice with focused `python -m py_compile`
  and file-scoped diagnostics.

- **Expanded STAC helper docstrings**: Updated `map/ingestion/stac.py` with fuller Google-style
  documentation for the catalog query model, STAC item/collection builders, and lower-level
  bbox/time/query helpers. Also tightened `_normalize_bbox()` to return an explicit
  fixed-length tuple so file-scoped typing stays aligned with the declared signature. Verified
  the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded ingestion Dagster asset docstrings**: Updated `map/ingestion/dagster_defs.py` with
  fuller Google-style documentation for the catalog-store helper, Dagster asset entrypoints,
  and definitions loader. Also normalized the optional Dagster import to the repo's existing
  `import-not-found` ignore pattern so file-scoped diagnostics stay clean when Dagster is not
  installed. Verified the slice with focused `python -m py_compile` and file-scoped
  diagnostics.

- **Expanded ingestion CLI docstrings**: Updated `map/ingestion/cli.py` with fuller
  Google-style documentation for the parser builder and CLI entrypoints that drive local
  dataset registration, publishing, and report generation commands. Verified the slice with
  focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded ingestion store and pipeline helper docstrings**: Updated `map/ingestion/store.py`
  and `map/ingestion/pipeline.py` with fuller Google-style documentation for local catalog JSON
  helpers, review-reason helpers, STAC snapshot helpers, and review-note/asset-id utilities.
  Also tightened the local STAC collection typing boundary used by the pipeline path. Verified
  the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded dataset contract helper docstrings**: Updated `map/ingestion/contracts.py` with
  fuller Google-style documentation for the required-field, enum, timestamp, and bbox
  validators that normalize map dataset records. Verified the slice with focused
  `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorted-media metadata report docstrings**: Updated
  `map/ingestion/metadata_report.py` with fuller Google-style documentation for the S3 report
  builder, sidecar parsing helpers, filename metadata extraction, and summary helpers. Verified
  the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP and sorter entrypoint helper docstrings**: Updated
  `mcp/scripts/run_mcp_server.py`, `mcp/scripts/smoke_mcp_sse.py`, and
  `scripts/ihv_sorter/kmz_source.py` with clearer module and entrypoint documentation,
  including a tiny documented wrapper around the repo-local MCP server launcher. Verified the
  slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorted-media scan docstrings**: Updated `map/ingestion/s3_scanner.py` with fuller
  Google-style documentation for the S3 scan helpers, grouping logic, and serialization
  routines. Verified the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded prefix and count utility docstrings**: Updated `map/ingestion/prefixes.py` and
  `mcp/scripts/qdrant_counts.py` with fuller Google-style documentation for S3 prefix building
  and Qdrant collection count reporting. Verified the slice with focused `python -m py_compile`
  and file-scoped diagnostics.

- **Expanded dev utility and test bootstrap docstrings**: Updated
  `scripts/dev/gitlab_registry_diagnose.py`, `scripts/dev/check_k8s_resource_ratio.py`, and
  `tests/conftest.py` with fuller Google-style documentation for the registry diagnostic
  helpers and the pytest import bootstrap. Verified the slice with focused
  `python -m py_compile`, CLI `--help` smoke checks, and file-scoped diagnostics.

- **Expanded Nextcloud and job-retry utility docstrings**: Updated `scripts/retry_k8s_job.py`,
  `scripts/list_nextcloud_share.py`, and `scripts/nextcloud_share.py` with fuller Google-style
  helper docstrings and a direct-script safe import path for the Nextcloud listing CLI.
  Verified the slice with focused `python -m py_compile`, a `--help` entrypoint smoke check,
  and file-scoped diagnostics.

- **Expanded Python utility docstrings for GIS and registry maintenance scripts**: Updated
  `scripts/compare_sensor_locations.py`, `scripts/update_csv_locations.py`, and
  `scripts/dev/check_registry_access.py` with clearer module/function docstrings and extracted
  the CSV rewrite flow into named helpers for maintainability. Verified the slice with focused
  `python -m py_compile` validation and file-scoped diagnostics.

- **Expanded splat workflow wrapper comments across verification and preflight helpers**:
  Updated `splat/scripts/verify_run.sh`, `splat/scripts/submit_nerfstudio_job.sh`,
  `splat/scripts/run_nerfstudio_standalone.sh`, and `splat/scripts/scene_gpu_preflight.sh` to
  clarify bounded-name compatibility lookups, ConfigMap asset packaging, standalone runner
  fallbacks, and GPU preflight retry behavior. Verified the slice with focused `bash -n`
  validation and file-scoped diagnostics.

- **Expanded operational helper comments across image push, job inspection, and mounts**:
  Updated `scripts/push_image_from_pod.sh`, `scripts/check_job.sh`,
  `storage/scripts/mount_s3_s3fs.sh`, and `mcp/scripts/install_sort_unsorted_cronjob.sh` to
  clarify the relay-job retry path, lightweight job inspection flow, s3fs credential handling,
  and CronJob asset/template rendering. Verified the slice with focused `bash -n` validation
  and file-scoped diagnostics.

- **Expanded storage bucket utility comments for one-off in-cluster jobs**: Updated
  `storage/scripts/create_s3_bucket.sh`, `storage/scripts/copy_s3_bucket.sh`, and
  `storage/scripts/set_public_read_policy.sh` to clarify the bounded run-id naming, the thin
  local-wrapper role around rendered Kubernetes Jobs, and the explicit confirmation step before
  applying a public-read policy. Verified the slice with focused `bash -n` validation and
  file-scoped diagnostics.

- **Expanded shared splat/storage helper comments for naming and secret bootstrap flows**:
  Updated `splat/scripts/common.sh` and `splat/scripts/storage_env.sh` to clarify bounded
  Kubernetes naming, in-cluster kubeconfig bootstrap, cross-namespace secret syncing, and the
  optional storage-secret loading behavior shared by the higher-level splat/storage scripts.
  Verified the slice with focused `bash -n` validation and file-scoped diagnostics.

- **Expanded shell helper comments across sorter, scene-env, and mount dispatch helpers**:
  Updated `mcp/scripts/sort_unsorted_common.sh`, `splat/scripts/load_yaml_env.sh`,
  `splat/scripts/scene_env.sh`, and `storage/scripts/mount_s3_local.sh` to explain the shared
  validation, YAML override, scene-template expansion, and backend-selection behavior that the
  higher-level wrappers depend on. Verified the slice with focused `bash -n` validation and
  file-scoped diagnostics.

- **Expanded Google-style docstrings and shell usage comments across shared helpers**: Updated
  `mcp/src/ihv/env_helpers.py`, `map/ingestion/sorted_paths.py`, `map/ingestion/classifier.py`,
  `mcp/src/ihv/subprocess_helpers.py`, `storage/scripts/blocks_prefixes.py`,
  `scripts/ihv_sorter/gps_sidecar.py`, `scripts/ihv_sorter/set_reports.py`,
  `scripts/ihv_sorter/orchestration.py`, `scripts/ihv_sorter/reporting_io.py`,
  `mcp/src/ihv/mcp_server_http.py`, `scripts/ihv_sorter/scan_discovery_sources.py`,
  `mcp/src/ihv/video_extract.py`, `map/macos/run-map-port-forwards.sh`,
  `mcp/scripts/validate_mcp_restart_cronjob.sh`, `storage/scripts/mount_s3_rclone.sh`,
  `splat/images/splat-trainer/nerfstudio_helpers.sh`,
  `splat/images/splat-trainer/pipeline_common.sh`, and
  `splat/images/colmap-runner/colmap_helpers.sh`, `mcp/scripts/macos_bootstrap.sh`,
  `mcp/scripts/install_launchagent.sh`, `mcp/scripts/uninstall_launchagent.sh`, and
  `mcp/scripts/ngrok_tunnel.sh`, `storage/scripts/trigger_s3_to_cephfs_now.sh`,
  `scripts/wait_job.sh`, `scripts/trigger_sort_unsorted_job.sh`,
  `splat/scripts/cleanup_scene.sh`, `storage/macos/run-nightly-upload.sh`, and
  `map/macos/install.sh`, `storage/macos/run-s3-mount.sh`, and
  `storage/macos/run-cephfs-mount.sh`, `storage/scripts/upload_ihv_data.sh`,
  `storage/macos/mirror.sh`, `storage/scripts/unmount_s3_local.sh`,
  `splat/scripts/submit_scene.sh`, `splat/scripts/expose_nerfstudio_viewer.sh`, and
  `splat/scripts/submit_nerfstudio_viewer_job.sh` to replace minimal helper docstrings and
  shell headers with the repo's fuller Google-style Args/Returns/Raises and purpose/usage
  comment format. Verified the pass with `tests/test_map_ingestion.py`,
  `tests/test_subprocess_helpers.py`, `tests/test_gps_sidecar.py`,
  `tests/test_sorter_reporting.py`, a direct `storage/scripts/blocks_prefixes.py --help` check,
  narrow `py_compile` validation for the HTTP/discovery/video slices, and focused
  `bash -n`/`sh -n` validation for all shell-comment slices.

- **Split the mixed block/slope dashboard into dedicated soil, matric, and CO2 views**: Updated
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py` and
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py` so the generator now emits
  `dashboard/thingsboard/soil_sensors_by_block_slope.json`,
  `dashboard/thingsboard/matric_sensors_by_block.json`, and
  `dashboard/thingsboard/co2_by_block.json`. Added `tmp/replace_thingsboard_dashboard.py` plus
  `tmp/compare_thingsboard_dashboard_exports.py`, replaced the live
  `Soil, Matric, and CO2 by Block/Slope` dashboard in place as `Soil Sensors by Block/Slope`
  (`0f8cb950-5981-11f1-8f07-39f8212df08f`), created `Matric Sensors by Block`
  (`809e06b0-59ec-11f1-8f07-39f8212df08f`) and `CO2 by Block`
  (`810be3b0-59ec-11f1-8f07-39f8212df08f`), removed the legacy tracked mixed export, and
  verified all three live exports still match the tracked JSON on the repo-controlled fields.

- **Removed CO2 series from `Soil, Matric, and CO2 by Block/Slope`**: Updated
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py`,
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`, and
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` so the dashboard keeps the same
  eight grouped block/slope widgets but now includes only soil and matric series. Re-imported
  the dashboard in place as `Soil, Matric, and CO2 by Block/Slope`
  (`0f8cb950-5981-11f1-8f07-39f8212df08f`) and verified the live export still matches the
  tracked JSON on the repo-controlled fields.

- **Grouped `Soil, Matric, and CO2 by Block/Slope` into eight block/slope widgets**: Updated
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py`,
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`, and
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` so the dashboard now renders one
  mixed sensor widget per block-group/slope pair instead of separate metric tiles. The layout
  now follows the tracked `Soil Sensors by Block` dashboard pattern, with grouped widgets for
  `B North / upslope`, `B North / downslope`, `F / upslope`, `F / downslope`,
  `Ca-Cc / upslope`, `Ca-Cc / downslope`, `P / upslope`, and `P / downslope`. Re-imported the
  dashboard in place as `Soil, Matric, and CO2 by Block/Slope`
  (`0f8cb950-5981-11f1-8f07-39f8212df08f`) and verified the live export still matches the
  tracked JSON on the repo-controlled fields.

- **Moved the macOS S3 mount workflow onto `/Volumes`**: Updated
  `storage/scripts/mount_s3_rclone.sh`, `storage/scripts/mount_s3_local.sh`,
  `storage/scripts/unmount_s3_local.sh`, `storage/macos/run-s3-mount.sh`, and
  `storage/macos/install.sh` so macOS S3 mounts now default to `/Volumes/<bucket>` for both the
  manual mount helper and the login LaunchAgent. The rclone helper now keeps its generated
  config under `~/.config/ihv` instead of the mount parent so `/Volumes` mounts remain
  writable, and the installer provisions the `/Volumes` mountpoint for launchd. Updated
  `storage/README.md`, `storage/macos/com.ihv.s3-mount.plist.tpl`, and `TODO.md` to match the
  new default workflow.

- **Combined `Ca` and `Cc` into one `Ca-Cc` soil widget**: Updated
  `tmp/generate_soil_sensors_by_block_dashboard.py`,
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, and
  `dashboard/thingsboard/soil_sensors_by_block.json` so `Soil Sensors by Block` can merge
  configured block groups into one rendered widget while still preserving the existing live
  layout baseline. Re-imported the dashboard in place as `Soil Sensors by Block`
  (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and verified the live export still matches the
  tracked JSON with the four-widget set `P`, `Ca-Cc`, `B North`, and `F`.

- **Preserved the live `Soil Sensors by Block` layout while adding quad soil sensors**: Updated
  `tmp/generate_soil_sensors_by_block_dashboard.py`,
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, and
  `dashboard/thingsboard/soil_sensors_by_block.json` so regeneration now preserves the current
  dashboard layout, removes matric series from `Soil Sensors by Block`, and adds quad soil
  devices from the numbered soil telemetry keys. Re-imported the dashboard in place as
  `Soil Sensors by Block` (`0f2c97f0-5981-11f1-8f07-39f8212df08f`), verified the live export
  still matches the tracked JSON on the repo-controlled fields, removed block `I`, and added
  quad-backed block `Ca`.

- **Updated `Soil Sensors by Block` to one graph per block**: Changed
  `tmp/generate_soil_sensors_by_block_dashboard.py` and
  `dashboard/thingsboard/soil_sensors_by_block.json` so each vineyard block now renders as one
  full-width graph containing all sensor datasources for that block, with sensor-prefixed
  legend labels. Re-imported the dashboard in place as `Soil Sensors by Block`
  (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and confirmed the updated live export still matches
  the tracked JSON on the repo-controlled fields.

- **Imported the new block-aware dashboards into live ThingsBoard**: Added
  `tmp/thingsboard_import_dashboard.py` plus `tests/test_thingsboard_import_dashboard.py`, then
  imported `dashboard/thingsboard/soil_sensors_by_block.json` as `Soil Sensors by Block`
  (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` as
  `Soil, Matric, and CO2 by Block/Slope` (`0f8cb950-5981-11f1-8f07-39f8212df08f`). Exported
  both new live dashboards back out and confirmed they still match the tracked JSON on the
  repo-controlled fields.

- **Consolidated the duplicate S3 URI parser helper**: Removed the second copy of
  `parse_s3_uri()` from `scripts/ihv_sorter/runtime.py` so the sorter now reuses the existing
  implementation in `map/ingestion/s3_scanner.py`. Added `tests/test_sorter_runtime.py` to keep
  the sorter-side re-export covered, and verified both the focused parse tests and the direct
  sorter `--help` entrypoint.

- **Created a mixed soil, matric, and CO2 dashboard artifact**: Added
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py` plus
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`, then generated
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` from the live soil-dashboard
  template, live telemetry inventory, and `dashboard/device_block_map.json`. The new export
  lays out fixed soil-moisture, matric-potential, and CO2 columns per canonical block/slope
  pair.

- **Created a block-grouped soil sensor dashboard artifact**: Added
  `tmp/generate_soil_sensors_by_block_dashboard.py` plus
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, then generated
  `dashboard/thingsboard/soil_sensors_by_block.json` from the live `Soil Sensors` export, live
  telemetry inventory, and `dashboard/device_block_map.json`. The new dashboard keeps the
  existing live widget schemas but reorders and retitles the widgets by canonical vineyard
  block.

- **Consolidated duplicate subprocess helper modules**: Removed the byte-for-byte duplicate
  `scripts/ihv_sorter/subprocess_helpers.py` module and pointed the sorter modules plus
  `splat/scripts/extract_video_frames.py` at the shared `mcp/src/ihv/subprocess_helpers.py`
  helper instead. Added one sorter-package bootstrap in `scripts/ihv_sorter/__init__.py` so
  direct sorter entrypoints still resolve the shared `ihv` package cleanly.

- **Validated the live Device Health dashboard baseline**: Confirmed the live ThingsBoard
  `Device Health` dashboard (`2fe6c2e0-562f-11f1-8f07-39f8212df08f`) already matches
  `dashboard/thingsboard/device_health.json` functionally, so no additional import write was
  needed. Updated the dashboard runbook notes to record the live dashboard ID and refreshed the
  ThingsBoard block-sync docs to reflect the current 25 matched devices / 1 unmatched
  verification result.

- **Completed storage cutover and retired the legacy Nextcloud mirror**: Verified fresh direct
  local uploads from `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` into `s3://ihv-cenic/IHV_UPLOAD/`,
  confirmed the earlier manual S3→CephFS Job `ihv-s3-to-cephfs-nightly-manual-lowmem2` retried
  through stale `.partial` cleanup errors and ended with `Sync complete.`, deleted the retired
  `ihv-nextcloud-mirror-nightly` CronJob plus its `ihv-nextcloud-mirror` ServiceAccount/lease
  RBAC from the live cluster, removed the legacy manual trigger and K8s manifests from the
  repo, and updated the storage docs/runbooks to the post-cutover state.

- **Canonical KMZ coordinates now sync into ThingsBoard and the block-map artifact**: Updated
  `tmp/generate_device_block_map.py` so `dashboard/device_block_map.json` carries canonical
  `latitude` / `longitude` values sourced from `GIS/IHV.kmz` (via `GIS/IHV Sensors.csv`) and
  prefers exact parent-row matches when multiple GIS rows share one live device, such as the
  `SE0X-LS-*` parent/child rows. The serialized artifact now omits internal matching-only
  fields (`gis_device_name`, `block_kind`, `resolution`) from the published lookup views and
  device lists, and normalizes placeholder `-` block/slope values to `null` in the artifact.
  Updated `tmp/sync_thingsboard_device_blocks.py` to write those canonical coordinates into
  live ThingsBoard `SERVER_SCOPE` attributes (`latitude`, `longitude`, `lat`, `lon`,
  `location_source`) alongside the existing block metadata, stop writing `block_source`, and
  delete previously synced legacy keys (`block_kind`, `block_resolution`, `block_source`,
  `gis_device_name`). The sync now also stops writing `label` as an attribute and instead sets
  the real ThingsBoard device entity `label` field by saving the full device entity through
  `POST /api/device`, and removes omitted managed keys such as `block` or `slope` when the
  current mapping no longer provides them.

- **Removed `Nearest block suggestion` from GIS sensor CSV**: Updated
  `tmp/enrich_sensor_sheet.py` and `tests/test_enrich_sensor_sheet.py` so enrichment no longer
  emits the `Nearest block suggestion` column. The script now keeps the per-source
  nearest-block columns (`Nearest block (thingsboard)` and `Nearest block (kmz)`) while
  dropping legacy suggestion-column output from regenerated `GIS/IHV Sensors.csv`.

- **KMZ device description normalization + CSV Fix expansion**: Extended
  `tmp/normalize_ihv_kmz.py` to normalize all device-point placemark descriptions in
  `GIS/IHV.kmz` to a consistent field template (`Device Name`, `Block`, `Label`, `Slope`,
  `Fix Quality`, `EUID`) while still preserving polygon/photo placemarks. Added
  `GIS/IHV Sensors.csv` lookup support (`--sensors-csv`) with KMZ description fallback for
  missing slope/fix/euid values, plus a malformed-KML fallback normalization path for KMZs that
  contain unbound namespace prefixes. Extended `tmp/enrich_sensor_sheet.py` to add a `Fix`
  column sourced from KMZ `Fix Quality`, preserve SE0X parent `sensor 2/3` averaging for parent
  `kmz coords`, and output separate `SE0X-LS-* Sensor 1-4` rows in addition to each parent row.

- **Normalized device placemarks in `GIS/IHV.kmz`**: Added `tmp/normalize_ihv_kmz.py` to
  rewrite SE0X placemark names into the `SE0X-LS-# Sensor n` pattern when needed, restyle all
  device point placemarks to reuse the same cross-icon style as `SE0X-LS-2 SOIL 1`, and leave
  polygon plus photo placemark styles untouched. Applied it to `GIS/IHV.kmz`; SE0X-LS-1, -2,
  and -3 retain parent placemarks, while SE0X-LS-4 currently has only the four child sensor
  points.

- **SE0X KMZ coordinate averaging for quad sensors**: Updated `tmp/enrich_sensor_sheet.py` so
  SE0X rows average KMZ `sensor 2` and `sensor 3` (including `SOIL 2` / `SOIL 3` naming
  variants) into a single canonical `kmz coords` point when both markers are present. Added
  focused coverage in `tests/test_enrich_sensor_sheet.py` and regenerated `GIS/IHV Sensors.csv`
  plus `dashboard/device_block_map.json` with the updated KMZ handling.

- **Regenerated live device block map artifact**: Re-ran `tmp/generate_device_block_map.py`
  with live ThingsBoard credentials after the `Label`/`label` schema migration and refreshed
  `dashboard/device_block_map.json`. The regenerated artifact contains `label` fields and no
  legacy `alias` keys.

- **Singleton restart safeguards, failure alerts, and CephFS sync scope fix**: Reworked
  `notebooks/k8s/jhub-hub-restart.yaml` and `mcp/k8s/qdrant.yaml` so the singleton JupyterHub
  Hub Deployment and Qdrant StatefulSet stay on the namespace `<72h` freshness cadence without
  using a bare `kubectl rollout restart` against ReadWriteOnce-backed storage. Both CronJobs
  now use an in-cluster Python API runner to scale the workload to 0, wait for pod termination,
  pause for a detach grace period, scale back to 1, and set `startingDeadlineSeconds` so
  re-enabling the schedules does not immediately backfill a missed run. The Hub restart job now
  also sends an SMTP failure email to `ordingj@sonoma.edu` when the optional
  `jhub-hub-restart-email` Secret is present, and the safe restart path was manually exercised
  successfully in-cluster with `jhub-hub-restart-manual-20260526-113921`. Updated
  `storage/k8s/s3-to-cephfs-cronjob.yaml` so the nightly CephFS mirror defaults to
  `S3_PREFIX=IHV_UPLOAD`, preserves that prefix on CephFS (`/data/IHV_UPLOAD/`), skips
  `.sync_*.db*` metadata files, and uses a lower-memory rclone profile (no `--fast-list`,
  `--checkers 8`, `--transfers 4`) after the first prefix-scoped manual validation OOM-killed
  at the old concurrency. Aligned the root README, storage runbook, notebooks docs, and TODO
  notes with the corrected local → `IHV_UPLOAD/` → CephFS flow and the safe scheduled singleton
  restart guidance.

- **GIS label naming alignment for ThingsBoard metadata**: Updated the GIS-driven device
  metadata pipeline to use `Label`/`label` instead of `Alias`/`alias` so the generated
  `dashboard/device_block_map.json` and `tmp/sync_thingsboard_device_blocks.py` attributes
  align with the current `GIS/IHV Sensors.csv` schema and dashboard label terminology. Adjusted
  focused unit tests and dashboard planning/runbook documentation to match.

- **GIS sensor CSV renamed and enriched**: `GIS/IHV Sensors.csv` (formerly
  `GIS/IHV Sensors - Sheet1.csv`) now carries complete `Block`, `Label`, and `Slope` columns
  for all instrumented sensors. Updated default CSV paths in `tmp/generate_device_block_map.py`
  and `tmp/enrich_sensor_sheet.py` to reference the new filename. The `euid` column replaces
  the old `Match with EUI` hint column in `generate_device_block_map.py`.

- **Device block map and ThingsBoard sync extended with label and slope**: Updated
  `tmp/generate_device_block_map.py` to read the `Label` and `Slope` columns from
  `GIS/IHV Sensors.csv` and include them in all three lookup indexes of
  `dashboard/device_block_map.json` (`by_device_name`, `by_dev_eui`, `by_block`). Updated
  `tmp/sync_thingsboard_device_blocks.py` to write `label` and `slope` as additional
  `SERVER_SCOPE` device attributes (present only when non-empty) and corrected `block_source`
  to reference `GIS/IHV Sensors.csv`. Options for InfluxDB enrichment (static `device_meta`
  bucket with Flux join vs. ingestion-side tags) documented in `dashboard/DASHBOARD.md`.

- **GIS sensor sheet provenance enrichment**: Added `tmp/enrich_sensor_sheet.py` to rewrite
  `GIS/IHV Sensors - Sheet1.csv` with authoritative `IDB Device Name` and `euid` values from
  `GIS/IHV-LoRaWAN devices.xlsx`, append workbook-only LoRaWAN devices that were missing from
  the CSV, refresh live `Thingsboard coords` from device attributes, and refresh `kmz coords`
  from `GIS/IHV 2026-03-25.kmz` point placemarks. The helper now also backfills `Block` for
  workbook-appended rows when the gathered coordinate evidence uniquely intersects one vineyard
  polygon in `GIS/BLOCKS`.

- **ThingsBoard block attribute sync helper**: Added `tmp/sync_thingsboard_device_blocks.py` to
  preview and optionally write normalized block metadata from `dashboard/device_block_map.json`
  into live ThingsBoard `SERVER_SCOPE` device attributes via the Attributes API. The helper
  writes `block`, `block_source`, optional `label` / `slope`, and canonical coordinate fields,
  and the dashboard runbook now documents the dry-run and `--apply` workflow.

- **Dashboard device/block mapping artifact**: Added `tmp/generate_device_block_map.py` to join
  `GIS/IHV Sensors - Sheet1.csv` block assignments with live ThingsBoard `device_name` and
  `dev_eui` attributes, and checked in `dashboard/device_block_map.json` with normalized
  lookups by device name, by `dev_eui`, by block, and an explicit unresolved placeholder list.
  Updated the dashboard runbook, project TODO, and map planning docs to treat that artifact as
  the canonical bridge between block labels and telemetry-facing device identities.

- **ThingsBoard device health dashboard export**: Added
  `tmp/generate_device_health_dashboard.py` to build `dashboard/thingsboard/device_health.json`
  from a fresh live `Soil Sensors` export and the live telemetry-key inventory. The generated
  dashboard stages fleet-wide charts for battery level, raw battery telemetry, battery voltage,
  RSSI, SNR, link margin, frame counter, and device status, and the dashboard runbook/TODO
  notes now track the checked-in export plus the remaining live-import validation step.

- **Storage upload hardening**: Updated `storage/scripts/upload_ihv_data.sh` to default to
  `/Volumes/ihv-cenic-nvme/IHV-UPLOAD`, verify the mounted volume root when `LOCAL_DIR` points
  inside that volume, and build the `aws s3 sync` command without empty-array `set -u` failures
  on macOS bash. Restored the historical default bucket destination to
  `s3://ihv-cenic/IHV_UPLOAD/` when `S3_PREFIX` is unset or blank. Updated
  `storage/macos/run-nightly-upload.sh` to export sourced env-file variables before `exec` and
  to prefer a co-installed `upload_ihv_data.sh` helper when run from `~/Library/Scripts/ihv`.
  Updated `storage/macos/install.sh` to install that helper and to scaffold
  `S3_PREFIX=IHV_UPLOAD`, aligned the storage README, cutover runbook, and TODO notes with the
  historical prefix-preserving upload path, and now excludes transient hidden `.~*` temp files
  plus `.sync_*.db*` local sync metadata files that should not be mirrored into S3.

- **Old Nextcloud mirror suspended**: Suspended the in-cluster `ihv-nextcloud-mirror-nightly`
  CronJob after verifying the direct local → S3 upload path. The legacy Nextcloud mirror
  manifest and manual trigger remain in the repo during the overlap window, but new scheduled
  Nextcloud → S3 runs are now disabled in the cluster.

- **Dashboard access and export inventory**: Added `dashboard/README.md` to document the
  required Thingsboard and InfluxDB access details, safe credential handling, the exported
  dashboard assets already tracked in git, and the static review notes for the current sensor
  dashboards. Added `dashboard/influxdb-credentials.secret.yaml.example` as the local template
  for URL, org, bucket, and token handoff plus
  `dashboard/thingsboard-credentials.secret.yaml.example` for Thingsboard URL, auth, and
  dashboard ID handoff. Added live InfluxDB inventory probes under `tmp/influxdb_inventory.py`
  and `tmp/influxdb_variables.py`, plus the tracked `dashboard/influxdb/VARIABLES` artifact for
  measurement tag keys and variable values. Added a live Thingsboard inventory probe under
  `tmp/thingsboard_inventory.py` plus a live dashboard-variable probe under
  `tmp/thingsboard_variables.py`, and added the tracked `dashboard/thingsboard/VARIABLES`
  artifact for entity aliases, widget keys, and dashboard links. Confirmed the
  `Iron Horse Vineyards` org plus the `_monitoring`, `_tasks`, and `ihv` buckets, confirmed
  InfluxDB dashboard variable coverage for `application_name`, `dev_eui`, `device_name`,
  `f_port`, and uplink `dr`/`frequency`, confirmed Thingsboard JWT login for a `TENANT_ADMIN`
  account plus seven live dashboards, confirmed live Thingsboard timeseries coverage for soil,
  weather, CO2, and battery-oriented widget keys plus map attributes `latitude`/`longitude`,
  and documented that the current exports cover soil plus ambient telemetry while
  battery/uplink health metrics remain candidates for a follow-up dashboard pass.

- **Storage cutover runbook**: Created `tmp/cutover-runbook.md` with the step-by-step operator
  guide to switch the active backup flow from `local → Nextcloud → S3` to
  `local → S3 → CephFS`: verify K8s components (CephFS PVC, WebDAV server,
  `ihv-s3-to-cephfs-nightly` CronJob), install and configure macOS LaunchAgents, run a dry-run
  and real upload from `/Volumes/ihv-cenic-nvme/IHV-UPLOAD`, trigger a manual S3 → CephFS sync,
  then suspend `ihv-nextcloud-mirror-nightly` after verification.

- **Map catalog audit history**: Added normalized `processed_date` dataset timestamps and
  first-class local catalog audit history that records source, action, previous state, and new
  state for dataset, asset, product, STAC, and review records.

- **Map pipeline documentation alignment**: Updated the map pipeline overview so raw S3 uploads
  are scanned by Dagster before sorting/tagging, metadata extraction feeds the canonical
  `_sorted_data/BLOCKS/...` organizer step, and sorted registration happens after files are in
  the canonical structure.

- **Map unsorted upload intake**: Added an unsorted S3 intake report for
  `s3://ihv-cenic/IHV_UPLOAD/_unsorted/` that groups upload sets, extracts object and filename
  metadata, classifies media, and proposes canonical `_sorted_data/BLOCKS/...` destinations.
  Exposed it through the CLI and Dagster as `unsorted-intake` / `map_unsorted_media_intake`.

- **Map unsorted extraction planning**: Extended the unsorted intake report with per-file
  extractor requirements for ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio, plus optional
  bounded GPS sidecar parsing for `.SRT`, `.GPX`, `.CSV`, `.MRK`, `.NAV`, and `.OBS` files.

- **Map local Quick Access LaunchAgent**: Added `map/macos/` with a `com.ihv.map-port-forwards`
  macOS LaunchAgent installer that keeps local `kubectl port-forward` access open for Dagster,
  stac-fastapi, and PostGIS. Added Quick Access links to `map/README.md`.

- **Map sorted-media ingestion scaffold**: Added an S3 scanner for
  `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/`, sorted-path parsing into dataset metadata,
  media-set classification, batch sorted-media registration through CLI/Dagster, and a fresh
  all-file metadata report that scans sorted objects directly instead of reusing
  `_test/unsorted_media_report.json`. Documented the in-cluster Dagster asset materialization
  path that writes the full sorted-media report to
  `/var/lib/map-ingestion/reports/sorted-media-metadata-report.json`.

- **Map sorted-media ingest priorities**: Promoted the next map ingestion tasks to top
  priority: scan `IHV_UPLOAD/_sorted_data/`, parse sorted S3 paths into dataset records,
  classify media sets, batch-register discoveries through Dagster, create fresh metadata
  reports, and write live pgSTAC/PostGIS records.

- **Map local STAC discovery**: Added local STAC collection/item generation to the map
  ingestion scaffold plus a search command and query contract for block, bbox, time range,
  modality, source, scale, asset class, and processing-state discovery before the live pgSTAC
  write path.

- **Map TODO plan alignment**: Revised `map/TODO.md` against the current `map/MAP.md` product
  plan, adding explicit map-first UX requirements, stac-fastapi catalog acceptance criteria,
  production Dagster ingestion lanes, notes/observations work, and MVP asset-discovery checks.

- **Cluster audit (2026-05-18)**: Audited all pods/jobs/deployments/CronJobs in `ihv-cenic`.
  Deleted stale Failed pod `ihv-cephfs-webdav-8476674875-79wss` (orphaned since 2026-04-27).
  Deleted `jhub-proxy-restart-29651160` job and its 7 OOMKilled pods. Fixed
  `jhub-proxy-restart` memory limit: raised to 256 Mi limit / 128 Mi request (hard limit
  equalled request, causing OOMKill) and re-applied. Added restart CronJobs for all
  long-running services that lacked one — `jhub-hub-restart` (`0 3 */2 * *`,
  `notebooks/k8s/jhub-hub-restart.yaml`), `cephfs-webdav-restart` (`0 4 */2 * *`,
  `storage/k8s/cephfs-webdav-restart.yaml`), `map-stac-api-restart` (`0 5 */2 * *`,
  `map/k8s/stac-api-restart.yaml`), `map-dagster-restart` (`0 5 */2 * *`,
  `map/k8s/dagster-restart.yaml`), `map-postgis-restart` (`0 6 */2 * *`,
  `map/k8s/postgis-restart.yaml`). Triggered an immediate hub restart (pod was 20 days old).
  Every deployment and statefulset in the namespace now has a bi-daily restart CronJob.

- **Map Dagster service scaffold**: Added `map/k8s/dagster.yaml` for an in-cluster Dagster
  webserver backed by a small PVC and ConfigMap-mounted map ingestion code/fixtures. Documented
  the ConfigMap refresh, apply, rollout, and port-forward commands in `map/README.md`.

- **Map Dagster ingestion scaffold**: Added `map/ingestion/` with dataset-contract validation,
  IHV S3 prefix helpers, local JSON catalog/event/review-queue writes, CLI-equivalent
  `register`/`assets`/`process`/`publish` commands, and optional Dagster definitions. Added
  fixture datasets for I360, drone RGB/video, drone multispectral, and sensor references plus
  focused pytest coverage.

- **Map stack documentation alignment**: Aligned `map/README.md`, `map/ASSET_SOURCES.md`,
  `map/SCHEMA.md`, `map/MAP.md`, and `map/TODO.md` with the planned S3 -> Dagster ->
  PostGIS/pgSTAC/InfluxDB -> stac-fastapi/TiTiler -> MapLibre/deck.gl/Pannellum/Cesium stack.
  The map backlog now distinguishes the existing PostGIS/pgSTAC scaffold from the remaining
  live-environment, ingestion, raster, 360, and 3D work.

- **Map PostGIS/pgSTAC scaffold**: Added local Docker Compose and `ihv-cenic` Kubernetes
  scaffolds for the map metadata stack. The scaffold pins PostGIS/PostgreSQL, pypgstac
  migration, and stac-fastapi-pgstac API versions; uses `ihv-cenic` for the database and user;
  and documents local compose plus cluster apply/smoke-test commands in `map/README.md`.

- **README scope audit**: Slimmed the root `README.md` into a project orientation page and
  moved workflow-specific guidance into focused `map/`, `scripts/`, `scripts/ihv_sorter/`, and
  `tests/` READMEs. Updated MCP/storage cross-links and expanded the markdownlint target set so
  the new maintained docs are checked.

- **Map planning asset alignment**: Updated `map/MAP.md` and `map/TODO.md` to plan around
  already collected IHV assets: Insta360 row video, drone RGB/video captures, drone
  multispectral imagery, InfluxDB sensor data, GIS block boundaries, and existing metadata
  exports. Added `map/ASSET_SOURCES.md` to capture map-specific source-of-truth rules while
  reusing existing GIS, sorter, and storage code for boundary handling, plus `map/SCHEMA.md`
  for the initial map dataset, spatial asset, sensor, time-query, and asset-state schema.
  Linked the new map planning docs from the root `README.md`.

- **JupyterHub UC Riverside IdP**: Added University of California, Riverside to the CILogon
  allowed IdP list in `notebooks/config.yaml` using EntityID `urn:mace:incommon:ucr.edu`, with
  `ucr.edu` as the allowed email domain.

- **JupyterHub shared IHV data volume**: Mounted the existing `ihv-data-cephfs` PVC read-only
  into every JupyterHub user pod at `/home/shared/ihv-data` via
  `singleuser.storage.extraVolumes` and `extraVolumeMounts` in `notebooks/config.yaml`, and set
  `NOTEBOOK_DATA_ROOT` to that path. Updated notebook and storage docs to describe the shared
  mount.

- **Local S3 backup first storage plan**: Revised the storage migration to
  `local → S3 → CephFS` instead of `local → CephFS → S3`. `upload_ihv_data.sh` now defaults to
  backing up `/Volumes/ihv-studio-ext` (`disk5s2`) to the existing `ihv-cenic` S3 bucket, with
  macOS volume verification and optional `S3_PREFIX`/`DELETE_REMOVED` controls. Renamed the
  cluster mirror to `storage/k8s/s3-to-cephfs-cronjob.yaml` with `ihv-s3-to-cephfs-nightly` and
  `storage/scripts/trigger_s3_to_cephfs_now.sh`. Updated the macOS installer to load
  `com.ihv.nightly-upload` for the local S3 backup.

- **Storage mirror RBAC cleanup**: The S3→CephFS mirror CronJob owns its dedicated
  `ihv-s3-to-cephfs-sync` ServiceAccount, Role, and RoleBinding instead of depending on the
  Nextcloud mirror RBAC. The existing `ihv-nextcloud-mirror-nightly` flow and manual trigger
  remain active until the new local S3 backup path is verified.

- **Indexer entrypoint wrapper-chain collapse**: Removed the two internal indirection layers
  (`resolve_file_extensions`, `run_discovered_indexer`, `run_indexer_entrypoint`) from
  `mcp/src/ihv/indexer_entrypoint_helpers.py` by inlining their logic directly into the single
  public function `run_typed_indexer_entrypoint`. All three callers (`indexer.py`,
  `image_indexer.py`, `video_indexer.py`) already imported only `run_typed_indexer_entrypoint`
  so no call sites changed. `__all__` updated to export only the one public function.

- **Remove `embed_texts_batched` dead code**: `embed_texts_batched` in
  `mcp/src/ihv/embeddings.py` had no callers outside the file. Removed the function and the
  now-unused `Iterable` import.

- **Replace `shutil_which` with `shutil.which`**: The manual PATH-scanning loop in
  `scripts/ihv_sorter/runtime.py` was a reimplementation of the stdlib `shutil.which`. Removed
  the custom function, added `import shutil`, updated the one call site in
  `resolve_exiftool_runtime`, and removed `shutil_which` from `__all__`. 69 tests pass.

- **Sorter set report base-record cleanup**: Consolidated the duplicated success/failure set
  report skeleton in `scripts/ihv_sorter/set_reports.py` behind shared base-record helpers,
  added direct regression coverage for failed-record defaults, and kept the focused reporting
  tests plus ruff clean.

- **Sort job CephFS mount**: Migrated the sort-unsorted K8s Job and CronJob from S3-download
  mode to direct CephFS read. The `ihv-data-cephfs` PVC is now mounted at `/cephfs` in sort
  pods; `--unsorted-root` receives a local path instead of an `s3://` URI. Renamed env var
  `S3_SOURCE_PREFIX` → `CEPHFS_SOURCE_PATH` across `sort-unsorted-job.yaml`,
  `sort-unsorted-cronjob.yaml`, `scripts/trigger_sort_unsorted_job.sh`, and
  `mcp/scripts/install_sort_unsorted_cronjob.sh`. Removed now-unneeded `--s3-endpoint-url`
  injection from the inline sort script. Updated `README.md` and `mcp/README.md` command
  examples. Fixed a separate bug where `media_set.source` was stored with its original
  filesystem casing (e.g. `M3M`) while comparison sites expected lowercase `m3m`, causing the
  Waypoint 1 row to be silently omitted from M3M sort reports. Regression test added. 62 tests
  pass.

## 2026-04-25

- **Storage folder reorganization**: Consolidated all field-data storage resources into a new
  top-level `storage/` directory. Moved S3/CephFS scripts from `scripts/storage/` →
  `storage/scripts/`, macOS LaunchAgent files from `scripts/launchagents/` → `storage/macos/`,
  Kubernetes manifests from `k8s/storage/` and `mcp/k8s/` (CephFS/S3 manifests only) →
  `storage/k8s/`. Fixed a pre-existing bug where storage scripts referenced
  `${root}/k8s/jobs/*.job.yaml` instead of the correct `${root}/splat/k8s/jobs/` path. Updated
  all internal path references in moved files (shell scripts, Python, K8s YAML, plist
  templates). Updated all documentation references in `README.md`, `mcp/README.md`,
  `notebooks/README.md`, and `notebooks/s3_ihv_cenic_workflow.ipynb`. Wrote comprehensive
  `storage/README.md` covering the full upload flow, all K8s manifests, scripts, and macOS
  LaunchAgent setup. Ruff and pytest clean (61 tests pass).

- **JupyterHub proxy nightly restart**: Added
  [notebooks/k8s/jhub-proxy-restart.yaml](notebooks/k8s/jhub-proxy-restart.yaml) to roll the
  shared `proxy` Deployment nightly at 02:00 UTC. The proxy is the configurable-http-proxy
  front door for the `ihv-cenic` JupyterHub and now follows the same restart-job pattern as
  MCP/Qdrant.

- **Start/end position rows in sort report**: Every set record now includes `start_position`
  and `end_position` entries (file name, lon, lat, block) derived from the first and last file
  assignments that have a per-file GPS point. For M3M sets where `waypoint_1.in_zone` is
  `true`, the start position skips the waypoint-1 shot and uses the next GPS-bearing file. The
  report text renders these as "Start position: lon, lat (Block) [filename]" and "End position:
  …" between the "Waypoint 1?" and "Destination" lines. Implemented via
  `build_set_position_records()` in `set_reports.py` and updated `reporting.py`. 11 new tests
  added; 61 tests total pass; `ruff check` clean. Verified in a live K8s sort job (103 sets,
  `s3://ihv-cenic/_test/SORTED_2026-04-25.txt`): start/end position lines appear correctly for
  all M3M sets with GPS metadata, with the right format, order, and block labels.

- **M3M waypoint-1 check in sort report**: For M3M folder-set image sets, the sort report now
  includes a "Waypoint 1?" row indicating whether the first file in the set has GPS metadata
  that falls within the expected waypoint-1 zone (the area between the H2 and I blocks,
  bounding box lon [-122.902, -122.896] lat [38.452, 38.458]). Reports `true`, `false`, or
  `false (no GPS)`. The check is independent of block assignment — the waypoint-1 GPS position
  is not used for block detection. Implemented via `first_file_gps_point()` in
  `gps_localization.py`, `is_in_m3m_waypoint1_zone()` + `M3M_WAYPOINT1_ZONE` in
  `set_reports.py`, and updated `orchestration.py` + `reporting.py`. 14 new tests added; 50
  tests total pass; `ruff check` clean.

- **Verified M3M GPS parsing live in K8s sort job**: Triggered sort job
  `ihv-sort-unsorted-20260424190844` against `s3://ihv-cenic/IHV_UPLOAD/_unsorted` using the
  updated `scripts/ihv_sorter/` (with the `subprocess_helpers.py` shim and M3M `.srt`/`.SRT`
  GPS fixes). Job completed successfully in ~178 minutes processing 411 sets (68 M3M). Of the
  68 M3M sets, 30 received block assignments (F, G, Cd, Cb, Cc, P, N, I, Ca, B_North); the
  remaining 38 UNKNOWN sets had routing notes of "UNKNOWN hits at least as common" or "No known
  block hits found" — neither is "No GPS hits found", confirming that GPS is now being
  extracted from M3M files for all sets. 9 GPS seams were detected across set boundaries.
  Report uploaded to `s3://ihv-cenic/_test/SORTED_2026-04-24.txt`. Job and ConfigMap cleaned
  up.

## 2026-04-24

- **Fix in-cluster `ModuleNotFoundError: No module named 'ihv'` in sort-unsorted job**: All
  Python files injected via ConfigMap (`scripts/ihv_sorter/*.py`) referenced
  `from ihv.subprocess_helpers import run_text_command`, but `mcp/src/ihv/` is never present
  in-cluster — only the `scripts/ihv_sorter/` tree is bundled. Fixed by adding
  `scripts/ihv_sorter/subprocess_helpers.py` (a slim copy of the two helpers needed in-cluster:
  `require_binary` and `run_text_command`) so it is automatically co-bundled with the rest of
  the sorter. Migrated `from ihv.subprocess_helpers` → `from ihv_sorter.subprocess_helpers` in
  all six affected files (`kmz_source.py`, `scan_discovery.py`, `gps_localization.py`,
  `gps_sidecar.py`, `set_date_cache.py`, `runtime.py`). Also fixed a companion bug in
  `scan_discovery.py` where
  `importlib.import_module("scripts.ihv_sorter.scan_discovery_sources")` used a root-relative
  module path that only resolves from the workspace, not in-cluster; corrected to
  `"ihv_sorter.scan_discovery_sources"`. All 36 tests pass; `ruff check` clean.

- **Launch nerfstudio config-viewer job for `note_test` training run**: Submitted
  `nerfstudio-config-viewer-note-test` Job against the saved checkpoint at
  `s3://ihv-cenic/IHV_UPLOAD/nerfstudio/note_test/` using `submit_nerfstudio_viewer_job.sh`.
  The completed training run (`nerfstudio-standalone-note-test`) produced the checkpoint that
  this viewer job stages and serves via `ns-viewer`. Expose the viewer with
  `splat/scripts/expose_nerfstudio_viewer.sh nerfstudio-config-viewer-note-test` to get a
  public `*.nrp-nautilus.io` URL. Also fixed resource defaults in
  `submit_nerfstudio_viewer_job.sh` to satisfy the cluster's
  `container-must-meet-memory-and-cpu-ratio` policy (max ratio 1.2): CPU request raised from 4
  → 5 cores (limit stays 6, ratio 1.2), memory request raised from 24Gi → 27Gi (limit stays
  32Gi, ratio ≈ 1.185).

- **Revise terminal-discipline skill** (`rules.instructions.md` §0.d): expanded with three new
  sub-sections — _Terminal Test Discipline_ (live/foreground/unpiped only; no background
  polling loops), _idle-terminal reuse_ (check for idle sessions before opening new ones), and
  _Terminal Failure Protocol_ (reassess → diagnose → alternate approach → escalate to user when
  options exhausted). Matching updates made to user memory `terminal-workflow.md`.

- **Fix M3M video GPS: include `.srt`/`.SRT` in per-file sidecar extraction**: DJI M3M videos
  are accompanied by a `.SRT` subtitle/telemetry file that carries the GPS track.
  `extract_sidecar_points` only looked for `.gpx` and `.csv` sidecars, so M3M GPS was never
  parsed and sets routed to `UNKNOWN`. Fixed by adding `.srt` (and its uppercase variant
  `.SRT`) to the per-file sidecar scan in `extract_sidecar_points` (`gps_sidecar.py`) and to
  the S3 sidecar download loop in `ensure_s3_media_local` (`gps_localization.py`). Added three
  tests in `test_gps_sidecar.py` covering lowercase SRT, uppercase `.SRT`, and the S3 download
  path.

- **Remove `scripts.ihv_sorter.field_extraction` dependency from `kmz_source.py`**: The
  `as_dict` helper was imported via a legacy
  `importlib.import_module("scripts.ihv_sorter .field_extraction")` dynamic import that
  bypassed ruff's E402 check. Since `as_dict` is a trivial type guard
  (`value if isinstance(value, dict) else {}`), inlined the check directly in
  `select_latest_kmz_key` and removed the `importlib` call. Simplified the `sys.path` bootstrap
  to a single entry (`_mcp_src`) now that the `scripts` path is no longer needed at module
  level.

- **Move `build_failed_set_report_record` to `set_reports.py`**: Relocated the failure
  placeholder record builder from `orchestration.py` to `set_reports.py` (renamed public) so
  that all set-record construction lives in one module. Updated the single callsite in
  `process_discovered_sets` to use `SET_REPORTS.build_failed_set_report_record`. Reduces
  `orchestration.py` from 538 to 490 lines (under the 500-line threshold). Removed the
  now-unused `datetime` import from `orchestration.py`.

- **Remove module alias re-exports from `orchestration.__all__`**: `orchestration.py` was
  exporting imported sub-module aliases (`GPS_ASSIGNMENT`, `GPS_LOCALIZATION`, `KML_BLOCKS`,
  `SCAN_DISCOVERY`, `SCAN_INVENTORY`, `SET_REPORTS`) as re-exports through `__all__`. The only
  external caller was `sort_unsorted_media_by_block.py` using `ORCHESTRATION.SCAN_INVENTORY`.
  Updated `_load_sorter_helpers()` to import `scan_inventory` directly and removed the
  sub-module aliases from `__all__`.

- **Fix missing `aligned_point_indices` import in `gps_assignment.py`**: The function was
  called but never imported, triggering an F821 undefined-name error from ruff. Added it to the
  `from ihv_sorter.gps_parsing import` line alongside `sample_points_at_percent_intervals`.

- **Fix E501 line-length violations**: Wrapped long docstring and function-signature lines in
  `mcp/src/ihv/mcp_server_auth.py`, `mcp/src/ihv/video_indexer.py`,
  `scripts/ihv_sorter/scan_inventory.py`, `tests/test_gps_sidecar.py`,
  `tests/test_sorter_reporting.py`, and `tests/test_subprocess_helpers.py`. All pre-existing;
  `ruff check` now exits clean with zero errors.

- **Add shell script header and function comments**: Added per-function comments to all
  undocumented functions in `scripts/storage/mount_s3_rclone.sh` (`resolve_rclone_bin`,
  `write_rclone_config`, `run_rclone_mount_command`, `mount_import_export_with_rclone`,
  `mount_root_with_rclone`, `mount_with_rclone`), `scripts/storage/mount_s3_s3fs.sh`
  (`mount_root_with_s3fs`), and `mcp/scripts/sort_unsorted_common.sh`
  (`sort_unsorted_validate_inputs`, `sort_unsorted_build_configmap_args`). All other project
  shell scripts already had purpose/usage header blocks.

- **Add Google-style docstrings to 25 identified gaps**: Added module docstring to
  `scripts/retry_k8s_job.py`; added function docstrings to `flush_current` in
  `mcp/src/ihv/chunk_utils.py`, `_index_image_path` in `mcp/src/ihv/image_indexer.py`,
  `_index_paper_path` and `_index_code_path` in `mcp/src/ihv/indexer.py`,
  `build_current_config` in `mcp/src/ihv/indexing_runtime.py`, `_assert_allowed_tools` in
  `mcp/src/ihv/mcp_server.py`, `__init__` and `on_request` in `mcp/src/ihv/mcp_server_auth.py`,
  two `build_response` closures in `mcp/src/ihv/mcp_server_http.py`, four `_build_payload`
  closures in `mcp/src/ihv/qdrant_helpers.py`, `_index_video_path` in
  `mcp/src/ihv/video_indexer.py`, `analyze_local_file` in
  `scripts/ihv_sorter/gps_assignment.py`, `parse_candidate` in
  `scripts/ihv_sorter/gps_localization.py`, `ensure_directory` and `sort_children` in
  `scripts/ihv_sorter/scan_inventory.py`, `emit_line` in `scripts/list_nextcloud_share.py`, and
  `__init__`, `_build_url`, `_request`, `_propfind` in `scripts/nextcloud_share.py`. All 6
  functions in `scripts/retry_k8s_job.py` also covered. Docstring check now reports 0 missing
  across `mcp/src/ihv`, `scripts/ihv_sorter`, and `scripts`.

- **Fix stale test-suite references in README.md**: Removed aspirational references to
  non-existent test files (`test_embedding_runtime_helpers.py`,
  `test_file_discovery_helpers.py`, `test_indexing_runtime_helpers.py`,
  `test_qdrant_helpers.py`, `test_retrieval_runtime.py`, `test_sort_unsorted_media_*.py`,
  `test_video_chunking.py`, `test_moved_module_coverage_*.py`, `test_helper_scripts_*.py`,
  `test_docstring_coverage.py`, `test_ihv_module_loaders.py`, `test_ihv_test_doubles.py`).
  Updated the Validation section to reference only the actual test files under `tests/`,
  updated the "Tests with coverage" command to use `tests/`, and updated the sorter regression
  paragraph to reflect the real test file locations.

- **Update READMEs with primary upload flow**: Added "Field data upload (primary flow)" section
  to [README.md](README.md), added CephFS data-plane infrastructure notes to
  [mcp/README.md](mcp/README.md), and updated the data-mirror description in
  [splat/README.md](splat/README.md). Documents the
  `local → ~/mnt/ihv-cephfs (rclone WebDAV, com.ihv.cephfs-mount) → S3 (K8s nightly CronJob ihv-cephfs-to-s3-nightly)`
  pipeline as the primary field upload path, with Nextcloud as a secondary mirror.

- **Remove emojis from scripts and docs**: Replaced all Unicode emoji/symbol characters (`✓`,
  `✗`, `⚠`) with plain-text equivalents (`[OK]`, `[FAIL]`, `[WARN]`) across
  `scripts/storage/unmount_s3_local.sh`, `scripts/storage/mount_s3_rclone.sh`,
  `scripts/storage/mount_s3_s3fs.sh`, `splat/scripts/extract_video_frames.py`,
  `splat/scripts/test/test_colmap_gpu.sh`, and corresponding `tmp/` build-context archive
  copies.

## 2026-04-22

- **Nerfstudio notebook repo-root detection**: Updated
  [notebooks/nerfstudio_standalone_workflow.ipynb](notebooks/nerfstudio_standalone_workflow.ipynb)
  and `tmp/gen_nerfstudio_notebook.py` so the notebook now honors `NOTEBOOK_REPO_ROOT` and
  searches common JupyterHub mount points before falling back to `Path.cwd()`. That keeps the
  standalone workflow working when the kernel starts in `/home/jovyan` instead of the repo
  checkout.

- **Nerfstudio notebook kubectl support**: Added `kubectl` to
  [notebooks/Dockerfile.nerfstudio-jupyterhub](notebooks/Dockerfile.nerfstudio-jupyterhub) and
  the inline Dockerfile in
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml),
  and taught [splat/scripts/common.sh](splat/scripts/common.sh) to derive the source namespace
  from the pod service account and bootstrap a temporary kubeconfig when kubectl starts inside
  JupyterHub without one. That lets the notebook submit the Nerfstudio Job and copy
  `s3-credentials` without a manual kubeconfig.

- **Nerfstudio notebook service-account mount**: Enabled
  [notebooks/config.yaml](notebooks/config.yaml) to mount the Nerfstudio profile's pod
  service-account token again so the shared kubectl bootstrap can create a kubeconfig inside
  JupyterHub instead of falling back to localhost.

- **Nerfstudio notebook kubectl fallback**: Added an on-demand kubectl downloader to
  [splat/scripts/common.sh](splat/scripts/common.sh) so the notebook submit and verify helpers
  still work if a live pod is briefly running an older image that did not include kubectl.
  Updated the notebook notes to describe the cache path used for that fallback.

- **Nerfstudio notebook image git support**: Added `git` to
  [notebooks/Dockerfile.nerfstudio-jupyterhub](notebooks/Dockerfile.nerfstudio-jupyterhub) and
  the inline Dockerfile in
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so the notebook container can clone the repo without relying on runtime package installation.

## 2026-04-21

- **Nerfstudio JupyterHub asset-path fix**: Updated
  [notebooks/Dockerfile.nerfstudio-jupyterhub](notebooks/Dockerfile.nerfstudio-jupyterhub) and
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so the image points JUPYTERLAB_DIR at `/usr/local/share/jupyter/lab`, matching the base image
  layout. Rebuilt the local image and reran the cluster Job successfully.

- **Nerfstudio JupyterHub registry push retry hardening**: Added `--debug` and
  `--retry-times=20` to
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so the skopeo init container can survive transient GitLab registry EOF or 5xx upload failures
  while publishing
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub:latest`.

- **Nerfstudio JupyterHub build Job retry hardening**: Updated
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  to retry pod-level failures and avoid `k8s-chase-ci-02.calit2.optiputer.net` after repeated
  secret-mount failures during the rebuild.

- **Nerfstudio JupyterHub version skew fix**: Bumped the notebook image and cluster Job to
  `jupyterhub==5.4.4` so the user image matches the Hub's patch version exactly and avoids the
  redirect-loop spawn failure.

## 2026-04-20

- **Shared haversine helper**: Removed the duplicate haversine implementation from
  [scripts/ihv_sorter/set_report_ranges.py](scripts/ihv_sorter/set_report_ranges.py) and had
  seam analysis reuse the public distance helper from
  [scripts/ihv_sorter/kml_blocks.py](scripts/ihv_sorter/kml_blocks.py). Updated
  [tests/test_gps_seam_detection.py](tests/test_gps_seam_detection.py) to exercise the shared
  helper directly.

- **Sorter module splits**: Split `scripts/ihv_sorter/gps_assignment.py` into low-level
  per-file helpers plus `scripts/ihv_sorter/gps_assignment_sets.py`, and moved the range and
  seam reporting helpers out of `scripts/ihv_sorter/set_reports.py` into
  `scripts/ihv_sorter/set_report_ranges.py` so both maintained sorter modules now stay below
  500 lines.

- **Scene GPU preflight split**: Extracted the GPU preflight helpers from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh) into
  [splat/scripts/scene_gpu_preflight.sh](splat/scripts/scene_gpu_preflight.sh), trimming the
  scene submitter below 500 lines while keeping the preflight retry/manifest logic reusable.

- **Exhaustive subprocess sweep**: Finished the remaining tracked command wrappers by switching
  [scripts/retry_k8s_job.py](scripts/retry_k8s_job.py),
  [scripts/ihv_sorter/kmz_source.py](scripts/ihv_sorter/kmz_source.py), and
  [scripts/dev/check_registry_access.py](scripts/dev/check_registry_access.py) over to the
  shared [run_text_command()](mcp/src/ihv/subprocess_helpers.py) helper. Extended
  [tests/test_subprocess_helpers.py](tests/test_subprocess_helpers.py) to cover the new call
  paths.

- **Subprocess helper consolidation**: Added a shared
  [run_text_command()](mcp/src/ihv/subprocess_helpers.py) helper for text-capturing subprocess
  execution, migrated the sorter and MCP command callsites to it, updated the splat frame
  extractor to reuse the shared helper, removed the old `run_process` / `run_quiet_command` /
  `run_logged_subprocess` wrappers, and added
  [tests/test_subprocess_helpers.py](tests/test_subprocess_helpers.py).

- **Sorter reporting helpers split**: Split the oversized
  [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) module into
  [scripts/ihv_sorter/reporting_paths.py](scripts/ihv_sorter/reporting_paths.py) for current
  date / output-path resolution and source payloads,
  [scripts/ihv_sorter/reporting_io.py](scripts/ihv_sorter/reporting_io.py) for progress / JSON
  / append helpers, and a trimmed reporting module that now only formats plaintext set reports.
  Updated the sorter callsites to use the new modules and added focused coverage in
  [tests/test_sorter_reporting_paths.py](tests/test_sorter_reporting_paths.py).

- **CephFS infrastructure for primary field-data storage**: Implements the
  `local → CephFS → S3` backup flow, replacing the planned S3→Nextcloud K8s CronJob approach.
  Nextcloud mirroring is handled externally by an existing local-folder sync utility and
  requires no K8s component.
  - **`k8s/storage/ihv-data-cephfs-pvc.yaml`** — 5 TiB `ReadWriteMany` CephFS PVC
    (`rook-cephfs-pacific`, namespace `ihv-cenic`); primary field-data store shared between the
    WebDAV server pod and the nightly sync CronJob.
  - **`mcp/k8s/cephfs-webdav.yaml`** — rclone WebDAV Deployment (1 replica,
    `rclone/rclone:1.69`, mounts PVC at `/data`) + ClusterIP Service + HAProxy Ingress exposing
    `https://cephfs-ihv-cenic.nrp-nautilus.io`; allows the macOS field machine to mount CephFS
    r/w over the network. Credentials from `cephfs-webdav-credentials` secret.
  - **`mcp/k8s/cephfs-webdav-credentials.yaml.example`** — scaffold for the
    `cephfs-webdav-credentials` secret (WEBDAV_USER, WEBDAV_PASS).
  - **`mcp/k8s/cephfs-to-s3-cronjob.yaml`** — nightly CronJob `ihv-cephfs-to-s3-nightly` at
    02:00 UTC; `rclone sync /data/ s3dst:ihv-cenic/` (full CephFS→S3 sync); reuses
    `ihv-nextcloud-mirror` ServiceAccount and lease-lock pattern (lease
    `ihv-cephfs-to-s3-lock`); credentials from `s3-credentials` secret.
  - **`scripts/trigger_cephfs_to_s3_now.sh`** — ad-hoc trigger for the CephFS→S3 CronJob.
  - **`scripts/launchagents/run-cephfs-mount.sh`** — wrapper script that sources
    `~/.config/ihv/upload.env`, obscures `WEBDAV_PASS` at runtime for `rclone` on-the-fly
    remote syntax, force-unmounts any stale mount, then `exec rclone mount :webdav:`
    `~/mnt/ihv-cephfs`.
  - **`scripts/launchagents/com.ihv.cephfs-mount.plist.tpl`** — LaunchAgent plist template for
    the CephFS mount; same `RunAtLoad/KeepAlive/ThrottleInterval` pattern as
    `com.ihv.s3-mount`.
  - **`scripts/launchagents/install.sh`** — updated to install `com.ihv.cephfs-mount`, create
    `~/mnt/ihv-cephfs`, add `WEBDAV_URL/WEBDAV_USER/WEBDAV_PASS` to the env file scaffold, and
    note that `com.ihv.nightly-upload` is superseded by the K8s CronJob after cutover.

- **macOS LaunchAgents for field upload machine**: New `scripts/launchagents/` directory with
  two plist templates and an `install.sh` setup helper for the `local → S3` flow.
  `com.ihv.s3-mount` (started at login, `KeepAlive` on crash) mounts `s3://ihv-cenic` at
  `~/mnt/ihv-s3` r/w via `rclone mount` using an on-the-fly Ceph S3 remote with
  `--vfs-cache-mode writes`. `com.ihv.nightly-upload` runs `upload_ihv_data.sh` nightly at
  02:00 via `StartCalendarInterval`. Both agents source credentials from
  `~/.config/ihv/upload.env` (created by `install.sh` as a stub if absent). `install.sh`
  performs a one-time setup: prerequisite check, scaffold env file (chmod 600), placeholder
  substitution (`@@REPO_ROOT@@`, `@@LOGS_DIR@@`) into `~/Library/LaunchAgents/`, and
  `launchctl bootstrap` load.

- **`scripts/upload_ihv_data.sh` — local → S3 upload script**: New general-purpose field-data
  upload script for the `local → S3 → Nextcloud` flow. Targets
  `s3://<S3_BUCKET>/IHV_UPLOAD/_unsorted/<UPLOAD_DATE>/<SOURCE>/` by default (no file-type
  filtering). Configurable via `UPLOAD_DATE` (default: today), `SOURCE` (default: `misc`), and
  `S3_ENDPOINT_URL`. Supports `DRY_RUN=1` mode. Uses the same Ceph-tuned AWS CLI config
  (path-style addressing, 1 GB multipart threshold) as `splat/scripts/upload_local_images.sh`.

When a hard GPS boundary is detected (non-adjacent blocks), the sorter now pinpoints the exact
seam within the transition range. Added `gps_point: tuple[float, float] | None` field to
`FileAssignment` (`models.py`) and populated it in `assignment_for_point`
(`gps_assignment.py`). New `_haversine_m` helper in `set_reports.py` computes great-circle
distance between GPS points. New `_locate_seam_boundary` scans all consecutive file pairs in
the boundary range, finding the largest timestamp gap (via mtime) and largest GPS distance jump
(via haversine); UNKNOWN-assigned files in the range are included.
`build_folder_gps_seam_summary` now accepts `media_files` and returns a `seam_analysis`
sub-dict with `timestamp_seam_before`, `timestamp_seam_after`, `timestamp_gap_s`,
`gps_seam_before`, `gps_seam_after`, and `gps_distance_m`. Report line in `reporting.py`
extended to surface seam analysis details. Added `conftest.py` for pytest PYTHONPATH setup and
new test suite `tests/test_gps_seam_detection.py` (18 tests, all passing).

- **Backup flow migration plan**: Planned migration from `local → Nextcloud → S3` to
  `local → S3 → Nextcloud`. Plan doc at
  [tmp/migration-plan-local-s3-nextcloud.md](tmp/migration-plan-local-s3-nextcloud.md).
  Breakdown: (1) new `scripts/upload_ihv_data.sh` for general local→S3 upload, (2) new
  `mcp/k8s/s3-to-nextcloud-sync-cronjob.yaml` reversing the rclone direction, (3) prerequisite
  NC write credentials secret, (4) parallel-run cutover steps, (5) retirement of
  `ihv-nextcloud-mirror-nightly` CronJob. Sub-tasks recorded in TODO.md.
- **Nerfstudio standalone workflow notebook**: Added
  [notebooks/nerfstudio_standalone_workflow.ipynb](notebooks/nerfstudio_standalone_workflow.ipynb),
  the interactive JupyterHub companion to the production standalone Nerfstudio Kubernetes Job.
  The notebook drives `splat/scripts/submit_nerfstudio_job.sh` directly so changes to the
  production script are immediately reflected. Sections: environment setup, repo detection,
  configurable run parameters, S3 credential loading, input-prefix verification, job
  submission, job name parsing, live status polling, output listing, and sample download. Added
  `tmp/gen_nerfstudio_notebook.py` as the generator script for the notebook.
- **Splat scene namespace flow cleanup**: Removed the redundant global `namespace` alias from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh); both dispatch paths now pass
  `${K8S_NAMESPACE}` directly to `submit_local_scene_runner` and `submit_server_scene_runner`.
- **`gps_parsing.py` module split**: Split the 660-line
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py) into three focused
  modules: [`kml_blocks.py`](scripts/ihv_sorter/kml_blocks.py) (KML polygon loading and spatial
  lookup), [`gps_sidecar.py`](scripts/ihv_sorter/gps_sidecar.py) (sidecar file discovery and
  exiftool GPS extraction), and a trimmed `gps_parsing.py` (GPS file format parsing and
  point-sequence sampling only). Updated callsites in `gps_assignment.py`,
  `gps_localization.py`, and `orchestration.py`. Added the source-pod-lifetime operational note
  to
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so it is recorded at the relevant callsite rather than only in the task list.

## 2026-04-19

- **Fix Nerfstudio JupyterHub profile CrashLoopBackOff on spawn**: The
  `nerfstudio-jupyterhub:latest` registry image was missing the `jupyterhub` package entirely —
  the kaniko build job had been hitting disk-pressure failures on small cluster nodes and never
  successfully pushing the built image. The fix:
  - Updated `notebooks/Dockerfile.nerfstudio-jupyterhub` to `pip install jupyterhub==5.4.3` on
    top of the nerfstudio base image.
  - Rewrote `notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml`: kaniko builds with
    `--no-push --tarPath=/workspace/image.tar`, then a skopeo init container copies the tar to
    the GitLab registry. Kaniko's built-in push was abandoned because the GitLab JWT auth
    server only grants push scope to `ordingj`'s PAT — `ihv-cenic` PAT and deploy tokens only
    receive pull scope regardless of project role or PAT scopes configured.
  - Skopeo resources bumped to 4 Gi memory (needed to copy the ~5.5 GB image tar).
  - `ephemeral-storage: 20Gi` on the kaniko container so the scheduler picks a node with
    sufficient disk for the uncompressed layer cache + output tar.
  - Updated `kaniko-registry-config` cluster secret to use `ordingj` credentials.

## 2026-04-18

- **Nerfstudio notebook submit preflight**: Added a kubectl RBAC preflight to
  [splat/scripts/submit_nerfstudio_job.sh](splat/scripts/submit_nerfstudio_job.sh) so the
  notebook now fails fast with a clear profile/restart hint when it is still running under the
  default JupyterHub service account instead of the dedicated Nerfstudio one.

- **Sorter video GPS regression coverage**: Added focused tests for
  [scripts/ihv_sorter/gps_sidecar.py](scripts/ihv_sorter/gps_sidecar.py) that lock in embedded
  GPS extraction for video files, including the ExifTool warning-exit case that affects M3M
  clips.

- **GPS nearest-block hint for UNKNOWN assignments**: When the sorter assigns a file as
  `UNKNOWN` (GPS metadata found but no point fell inside any block boundary), it now computes
  the nearest block polygon and the distance to it (in metres). The nearest block and distance
  are stored on `FileAssignment` (`nearest_block`, `nearest_block_dist_m`), included in the
  JSON report's `filename_chunks` for UNKNOWN ranges and in a per-set `nearest_unknown_block`
  summary field, and printed in the plaintext report as
  `Nearest block for unknown GPS: <block> (~<dist> m)`.
  - Added `haversine_dist_m`, `nearest_block_for_point`, and `nearest_block_across_points`
    helpers to `gps_parsing.py`.
  - Extended `FileAssignment` with optional `nearest_block` and `nearest_block_dist_m` fields.
  - Both UNKNOWN return paths in `gps_assignment.py` (`assign_file_to_block` and
    `assignment_for_point`) populate these fields; `expand_sampled_assignments` propagates
    them.
- **Repo cleanup and reorganisation**: Organised `tmp/` scratch workspace, added missing
  READMEs, and promoted reusable helpers to canonical locations.
  - Moved `tmp/Iron-Horse.qgs` → `GIS/qgis/Iron-Horse.qgs`.
  - Promoted `tmp/retry_k8s_job.py` → `scripts/retry_k8s_job.py` (generic k8s job retry
    utility).
  - Promoted `tmp/check_registry_access.py` → `scripts/dev/check_registry_access.py` (GitLab
    registry diagnostic tool).
  - Restored `GIS/_archive/BLOCKS/` → `GIS/BLOCKS/` so the `runtime.py` default `--kml-dir`
    path resolves correctly.
  - Added `GIS/README.md` documenting spatial assets, block KML directory, and QGIS projects.
  - Added `metadata/README.md` documenting embedded metadata tables and vendor SDK archives.
  - Updated `tmp/README.md` to reflect promotions and document previously undocumented scratch
    files (`watch_colmap.sh`, `check_h4_*.sh`, `manual_trainer_check.sh`,
    `monitor_trainer_build.sh`, `retry_trainer.sh`, `probe_registry_v2.py`,
    `sort_unsorted_configmap_patch.json`, `bin/`).
- **Nextcloud mirror verification**: Verified manual execution of the nextcloud mirror job
  successfully completes mirroring.
- **JupyterHub Nerfstudio spawn fix (blob corruption)**: Root cause of the `ImagePullBackOff` /
  `unexpected commit digest` spawn failure was a corrupted image layer in the GitLab registry
  from a previous failed push. Added
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml),
  a self-contained Kaniko build + skopeo-push Job that rebuilds and re-publishes the wrapper
  image to `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub:latest`.
  Corrected the wrong `ghcr.io` registry reference in
  [notebooks/README.md](notebooks/README.md) and added operator instructions for rebuild and
  recovery. The `tmp/kaniko-build-nerfstudio-jupyterhub.yaml` placeholder pod is documented as
  superseded.
- **JupyterHub Nerfstudio Profile Fix**: Fixed the
  `ghcr.io/nerfstudio-project/nerfstudio-jupyterhub` Dockerfile so the single-user server binds
  to `0.0.0.0` and avoids timeout errors on spawn.
- **Manual Nerfstudio exec pod**: Add
  [splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml](splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml)
  so the H4 image prefix can be staged into a long-lived official Nerfstudio pod and inspected
  interactively with `kubectl exec` without launching training.
- **Standalone Nerfstudio viewer ingress**: Add
  [splat/scripts/expose_nerfstudio_viewer.sh](splat/scripts/expose_nerfstudio_viewer.sh) and
  [splat/k8s/networking/nerfstudio-viewer.yaml](splat/k8s/networking/nerfstudio-viewer.yaml) so
  a running standalone Nerfstudio Job can publish its live viewer on a dedicated
  `*.nrp-nautilus.io` hostname while training continues.
- **Standalone Nerfstudio config viewer job**: Add
  [splat/scripts/submit_nerfstudio_viewer_job.sh](splat/scripts/submit_nerfstudio_viewer_job.sh)
  and
  [splat/k8s/jobs/nerfstudio-config-viewer.job.yaml](splat/k8s/jobs/nerfstudio-config-viewer.job.yaml)
  so operators can stage a saved Nerfstudio run tree from S3, optionally stage the matching
  dataset tree for configs that still point at `/scratch/workspace/dataset`, load its saved
  `config.yml`, and keep `ns-viewer` running independently of the training pod lifecycle.
- **JupyterHub Nerfstudio profile**: Add a new `Nerfstudio` singleuser profile in
  [notebooks/config.yaml](notebooks/config.yaml) and document it in
  [notebooks/README.md](notebooks/README.md) so the shared `ihv-cenic` hub exposes the
  standalone Nerfstudio notebook workflow directly in the spawn screen.
- **tmp workspace inventory**: Add a tracked [tmp/README.md](tmp/README.md) inventory, wire it
  into the root README and markdown linting, and document which `tmp/` entries are still
  active, reusable, or just scratch artifacts.
- **Repo path cleanup for moved scripts**: Align the sorter entrypoint, sorter job manifests,
  focused regression tests, and stale documentation links with the current `scripts/dev`,
  `scripts/ihv_sorter`, and `splat/scripts/python` layout.
- **Splat COLMAP undistort model selection**: Move the sparse-model chooser into the shared
  pipeline helper and have the COLMAP runner use the highest-registered-image sparse model for
  undistortion instead of the first directory on disk; add regression coverage for the
  runner-side selection path.
- **Artifact chunking helper consolidation**: Extract the shared prepared-item chunk assembly
  in [mcp/src/ihv/artifact_chunking.py](mcp/src/ihv/artifact_chunking.py) so the code, image,
  and video chunkers reuse one helper path, then validate the refactor with the focused
  chunking tests.
- **Markdown formatting workflow normalization**: Reformat
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml)
  and verify the workspace Prettier-on-save settings stay aligned with the repo's markdown
  linting scripts so `npm run format:check` and `npm run lint:markdown` both pass cleanly.
- **Splat skopeo push retry hardening**: Add `--retry-times=20` and `--debug` to the checked-in
  skopeo push commands in
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) and
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml),
  then extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) so the
  rendered manifests keep the transient-registry retry behavior permanent.
- **Splat GPU driver preflight**: Add a fast CUDA runtime preflight to scene submission so GPU
  jobs check `nvidia-smi` and `cudaGetDeviceCount` before the full run starts, and retry the
  preflight on a different node when the scheduler lands on an incompatible host.
- **Splat trainer image path alignment**: Update the rendered trainer manifests so the train
  job reads `/work/input/images`, matching the COLMAP stage's image staging path and avoiding
  the missing run-scoped directory that caused the H4 training job to fail.
- **Nextcloud mirror failure diagnosis**: Confirm the latest nightly mirror failure was driven
  by upstream Nextcloud `502 Bad Gateway` / `503 Service Unavailable` responses during
  `rclone sync`; the lease cleanup sidecar still deletes the Lease after failure, so the mirror
  regression is source-side rather than a stale-lock issue.
- **Sorter exiftool warning handling**: Teach the unsorted-media sorter to accept warning exit
  codes from ExifTool when it still emits parseable GPS or capture-date output, which keeps
  large Insta360 and M3M video files from falling back to UNKNOWN during nightly and manual
  runs.

## 2026-04-17

- **Nextcloud mirror lease cleanup on failure**: Update
  [mcp/k8s/nextcloud-mirror-cronjob.yaml](mcp/k8s/nextcloud-mirror-cronjob.yaml) so the mirror
  pod records its exit status, a small watcher sidecar deletes the Lease after a failed run,
  and [mcp/k8s/nextcloud-mirror-rbac.yaml](mcp/k8s/nextcloud-mirror-rbac.yaml) grants the extra
  `delete` verb needed for that cleanup path.

## 2026-04-16

- **GitLab registry diagnosis guardrail**: Add
  [scripts/dev/gitlab_registry_diagnose.py](scripts/dev/gitlab_registry_diagnose.py) plus
  focused tests in
  [tests/test_gitlab_registry_diagnose.py](tests/test_gitlab_registry_diagnose.py) to make
  GitLab API v4 the first stop for registry metadata checks and classify `/v2` Bearer
  challenges correctly; refresh [README.md](README.md) and [splat/README.md](splat/README.md)
  with the auth-handshake guidance.
- **Splat colmap runner path normalization**: Change
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh) and
  [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile) so the shared
  `pipeline_common.sh` helper is sourced from `/opt/splat/bin`, and update
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) to
  match the corrected layout.
- **Splat push relay retries**: Extend
  [splat/scripts/push_image_from_pod.sh](splat/scripts/push_image_from_pod.sh) to retry failed
  in-cluster relay jobs with bounded backoff and document the recovery flow in
  [splat/scripts/README.md](splat/scripts/README.md) and [splat/README.md](splat/README.md).

## 2026-04-14

- **Splat PVC-backed image tar staging**: Update
  [splat/images/build_images_in_k8s.sh](splat/images/build_images_in_k8s.sh),
  [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml), and
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) so
  the in-cluster Kaniko jobs can keep `/workspace/image.tar` at the same path while staging the
  actual tarball on a dedicated `image-tar` volume backed by an optional PVC via
  `IMAGE_TAR_PVC_NAME`; extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  coverage for both the default and PVC-backed render paths, and refresh
  [splat/README.md](splat/README.md) plus [splat/scripts/README.md](splat/scripts/README.md)
  with the new staging guidance.
- **Splat in-cluster image push relay**: Add
  [splat/scripts/push_image_from_pod.sh](splat/scripts/push_image_from_pod.sh) plus the
  companion manifests
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml)
  and
  [splat/k8s/rbac/push-image-from-pod.rbac.yaml](splat/k8s/rbac/push-image-from-pod.rbac.yaml)
  so finished Kaniko tarballs can be re-pushed entirely in-cluster when the original
  `skopeo-push` step stalls; extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  relay-manifest coverage and document the recovery path in [splat/README.md](splat/README.md)
  and [splat/scripts/README.md](splat/scripts/README.md) (`4 passed`).
- **Splat scene-runner memory ratio cleanup**: Update
  [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml) so the
  server-submitted COLMAP and train Jobs use `19660Mi` instead of the stale `19661Mi` limit,
  extend [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py)
  with a ratio-based server-render assertion on `runner.yaml`, and keep the targeted
  server-mode regression green (`1 passed`).
- **Splat COLMAP repo-clone build fix**: Update
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) so
  the repo-clone `stage-context` init container stages the helper files required by the current
  COLMAP Dockerfile, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with a
  focused regression check for the staged helper set, and keep the targeted build helper slice
  green (`5 passed`).
- **Splat build context source selection cleanup**: Update
  [splat/images/build_images_in_k8s.sh](splat/images/build_images_in_k8s.sh) so auto mode
  prefers the repo-clone build context whenever clone auth is configured and only falls back to
  S3 build-context tarballs when clone auth is unavailable or `BUILD_CONTEXT_SOURCE=s3` is
  requested, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  focused auto-selection coverage, refresh [splat/README.md](splat/README.md) and
  [splat/scripts/README.md](splat/scripts/README.md) to document the git-first behavior, and
  keep the focused build-wrapper regression slice green (`4 passed`).
- **Splat scene mode wrapper cleanup**: Remove the thin `submit_scene_local_mode()` and
  `submit_scene_server_mode()` wrappers from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the bottom-level mode
  dispatch directly to the shared runner helpers, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  updated mode-dispatch coverage, and keep the focused splat helper slice green (`57 passed`).
- **Splat scene local submission helper cleanup**: Add the shared `submit_local_scene_runner()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the remaining
  local staging, render-only, state-prep, submit, and completion flow through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared local-submission helper coverage, and keep the focused splat helper slice green
  (`57 passed`).
- **Splat scene optional buildctx helper cleanup**: Add the shared
  `submit_optional_buildctx_upload_job()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the remaining local and
  server `SUBMIT_BUILDCTX_UPLOAD_JOB` gates through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared optional-buildctx helper coverage, and keep the focused splat helper slice green
  (`56 passed`).
- **Splat scene server submission helper cleanup**: Add the shared
  `submit_server_scene_runner()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the remaining server
  manifest staging, optional buildctx submission, and tracking output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-submission helper coverage, and keep the focused splat helper slice green
  (`55 passed`).
- **Splat scene server manifest apply helper cleanup**: Add the shared
  `apply_server_scene_manifests()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the staged server
  `rbac.yaml` and `runner.yaml` applies through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-apply helper coverage, and keep the focused splat helper slice green
  (`54 passed`).
- **Splat scene render-only helper cleanup**: Add the shared `print_render_only_scene_output()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local
  render-only manifest output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared render-only helper coverage, and keep the focused splat helper slice green
  (`53 passed`).
- **Splat scene local pipeline submit helper cleanup**: Add the shared
  `submit_local_scene_pipeline_jobs()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local PVC apply,
  job summary, and staged job submissions through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared local-pipeline helper coverage, and keep the focused splat helper slice green
  (`52 passed`).
- **Splat scene local job state helper cleanup**: Add the shared
  `prepare_local_scene_job_state()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local wait-mode and
  staged job-name setup through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared local-job-state helper coverage, and keep the focused splat helper slice green
  (`51 passed`).
- **Splat scene server tracking message cleanup**: Add the shared
  `print_scene_runner_tracking_instructions()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the server-side job
  tracking output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-tracking helper coverage, and keep the focused splat helper slice green
  (`50 passed`).
- **Splat scene mode dispatch cleanup**: Add the shared `submit_scene_server_mode()` and
  `submit_scene_local_mode()` helpers in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the top-level mode
  dispatch through a single `case`, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  mode-dispatch helper coverage, and keep the focused splat helper slice green (`49 passed`).
- **Splat scene render wrapper cleanup**: Remove the thin `render_local()` and
  `render_server()` wrappers from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route staged manifest
  rendering through `render_scene_manifest_for_mode()` directly, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  updated render-mode helper coverage, and keep the focused splat helper slice green
  (`49 passed`).
- **Splat scene manifest list helper cleanup**: Add the shared
  `stage_submit_scene_manifests_for_mode()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and server
  manifest pair lists through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  mode-aware manifest staging coverage, and keep the focused splat helper slice green
  (`49 passed`).

## 2026-04-13

- **Splat scene optional staged job helper cleanup**: Add the shared
  `submit_optional_staged_scene_job()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local COLMAP and
  train job branches through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-optional-job helper coverage, and keep the focused splat helper slice green
  (`47 passed`).
- **Splat scene buildctx submit helper cleanup**: Add the shared
  `submit_staged_buildctx_upload_job()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and server
  build-context upload branches through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-buildctx-submit helper coverage, and keep the focused splat helper slice green
  (`47 passed`).
- **Splat scene render mode helper cleanup**: Add the shared `render_scene_manifest_for_mode()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route
  `render_local()` and `render_server()` through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-render-mode helper coverage, and keep the focused splat helper slice green
  (`45 passed`).
- **Splat scene perl replacement cleanup**: Add the shared `build_scene_render_perl_script()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and
  server renderers through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-perl-helper coverage, and keep the focused splat helper slice green (`43 passed`).
- **Splat scene render arg cleanup**: Add the shared `append_scene_render_sed_args_for_mode()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and
  server renderers through it, fix the rendered node-selector newline handling, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-render-arg coverage, and keep the focused splat helper slice green (`43 passed`).
- **Changed-file coverage cleanup**: Add dedicated branch-coverage suites in
  [tests/test_helper_scripts_splat_cli_branches.py](tests/test_helper_scripts_splat_cli_branches.py)
  and
  [tests/test_sort_unsorted_media_branch_coverage.py](tests/test_sort_unsorted_media_branch_coverage.py)
  so the changed splat CLI helpers plus sorter assignment/parsing/runtime/discovery modules
  clear the 80% changed-file threshold while keeping the repo-wide validation pass green.
- **Pytest discovery boundary cleanup**: Scope default pytest collection to [tests](tests) in
  [pyproject.toml](pyproject.toml) so vendored [splat/3dgrut](splat/3dgrut) suites with
  optional Torch dependencies do not block the repo's normal validation pass, and document the
  repo-wide `pytest -W error` workflow in [README.md](README.md).
- **Splat scene render helper cleanup**: Add the shared `render_scene_manifest_with_perl()`
  wrapper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local
  and server renderers through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-render-helper coverage, and keep the focused splat helper slice green (`21 passed`).
- **Splat scene manifest staging cleanup**: Add the shared `stage_submit_scene_manifests()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and
  server manifest staging branches through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  render-only staging-layout coverage, and keep the focused splat helper slice green
  (`21 passed`).
- **Splat scene submit input validation cleanup**: Add the shared
  `require_colmap_submission_inputs()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), reuse it across the local and
  server validation branches, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  submit-scene validation regressions, and keep the focused splat helper slice green
  (`21 passed`).
- **Splat scene submit apply/wait cleanup**: Add shared staged-manifest apply helpers in
  [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh) through them for local and
  server-side submission, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  staged-helper and `WAIT_FOR_JOBS=0` regressions, and keep the focused splat helper slice
  green (`21 passed`).
- **Splat scene render placeholder cleanup**: Consolidate the duplicated shared sed placeholder
  chains in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh) behind a common
  builder, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with a
  `RENDER_ONLY=1` regression, and keep the focused splat helper slice green (`21 passed`).
- **Splat shell escape helper cleanup**: Remove the duplicate sed-replacement escape helper
  from [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), align the shared escape
  logic in [splat/scripts/common.sh](splat/scripts/common.sh), extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`20 passed`).
- **Splat storage job bootstrap cleanup**: Add the shared `prepare_incluster_storage_job()`
  helper in [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh),
  [splat/scripts/storage/copy_s3_bucket.sh](splat/scripts/storage/copy_s3_bucket.sh), and
  [splat/scripts/storage/set_public_read_policy.sh](splat/scripts/storage/set_public_read_policy.sh)
  through the shared secret-sync plus run-id bootstrap flow, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`18 passed`).
- **Splat storage job staging cleanup**: Add the shared rendered-manifest apply/wait helpers in
  [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh),
  [splat/scripts/storage/copy_s3_bucket.sh](splat/scripts/storage/copy_s3_bucket.sh), and
  [splat/scripts/storage/set_public_read_policy.sh](splat/scripts/storage/set_public_read_policy.sh)
  through the shared staging flow, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`17 passed`).
- **Splat storage template-renderer cleanup**: Add the shared `render_placeholder_template()`
  helper in [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh),
  [splat/scripts/storage/copy_s3_bucket.sh](splat/scripts/storage/copy_s3_bucket.sh), and
  [splat/scripts/storage/set_public_read_policy.sh](splat/scripts/storage/set_public_read_policy.sh)
  through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`15 passed`).
- **Splat CLI bootstrap cleanup**: Add the shared file-path loader in
  [splat/scripts/cli_bootstrap.py](splat/scripts/cli_bootstrap.py), route
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py)
  through it instead of local `sys.path` mutation, and keep the focused splat helper slice
  green (`13 passed`).
- **Splat manifest env-builder consolidation**: Replace the repetitive extract/convert/env-dict
  assembly in
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)
  with a declarative manifest-to-env builder, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`13 passed`).
- **Splat subprocess helper extraction**: Move the reusable stderr logger and logged subprocess
  runner from
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py)
  into [splat/scripts/cli_utils.py](splat/scripts/cli_utils.py), keep
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) green,
  and preserve the focused splat helper slice (`12 passed`).
- **Splat submit-scene entrypoint alignment**: Route
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)
  through the shared `run_cli()` pattern used by the other splat Python CLIs, update
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat CLI slice green (`12 passed`).
- **Splat CLI entrypoint consolidation**: Add the shared CLI runner in
  [splat/scripts/cli_utils.py](splat/scripts/cli_utils.py), route
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py)
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py)
  through explicit parser plus handler entrypoints, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) and
  [tests/test_helper_scripts_test_support.py](tests/test_helper_scripts_test_support.py), and
  keep the focused splat CLI slice green (`12 passed`).
- **Splat frame-extraction subprocess cleanup**: Consolidate the repeated logged
  `subprocess.run(...)` boilerplate in
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`10 passed`).
- **Splat manifest accessor cleanup**: Consolidate the repeated dotted-path manifest lookup and
  submit-script resolution in
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`8 passed`).
- **Sorter report line builder consolidation**: Share the duplicated range-section builder
  logic in [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) across the
  filename and video chunk sections, extend
  [tests/test_sort_unsorted_media_reporting.py](tests/test_sort_unsorted_media_reporting.py),
  and keep the focused sorter reporting slice green (`11 passed`).
- **Sorter localized media wrapper cleanup**: Add the shared local-or-S3 media analysis helper
  in [scripts/ihv_sorter/media_analysis.py](scripts/ihv_sorter/media_analysis.py), route
  [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py) and
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py)
  through it, extend
  [tests/test_sort_unsorted_media_orchestration.py](tests/test_sort_unsorted_media_orchestration.py)
  and
  [tests/test_sort_unsorted_media_set_dates.py](tests/test_sort_unsorted_media_set_dates.py),
  and keep the focused sorter regression slice green (`33 passed`).
- **Sorter GPS sidecar wrapper cleanup**: Route both local and S3 folder-sidecar parsing
  through the shared parser in
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py), slim the S3 wrapper
  in [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py), extend
  [tests/test_sort_unsorted_media_orchestration.py](tests/test_sort_unsorted_media_orchestration.py)
  and
  [tests/test_sort_unsorted_media_main_flow.py](tests/test_sort_unsorted_media_main_flow.py),
  and keep the focused sorter regression slice green (`26 passed`).
- **MCP script bootstrap cleanup**: Centralize the repeated `mcp/src` `sys.path` bootstraps in
  [mcp/scripts/indexer_cli_framework.py](mcp/scripts/indexer_cli_framework.py), remove the
  duplicated startup blocks from [mcp/scripts/index_papers.py](mcp/scripts/index_papers.py),
  [mcp/scripts/index_code.py](mcp/scripts/index_code.py),
  [mcp/scripts/index_images.py](mcp/scripts/index_images.py),
  [mcp/scripts/index_videos.py](mcp/scripts/index_videos.py),
  [mcp/scripts/embed_chunks.py](mcp/scripts/embed_chunks.py),
  [mcp/scripts/extract_papers.py](mcp/scripts/extract_papers.py),
  [mcp/scripts/chunk_pages.py](mcp/scripts/chunk_pages.py),
  [mcp/scripts/run_mcp_server.py](mcp/scripts/run_mcp_server.py), and
  [mcp/scripts/upsert_points.py](mcp/scripts/upsert_points.py), extend
  [tests/test_indexer_cli_framework.py](tests/test_indexer_cli_framework.py), and keep the
  focused script regression slice green (`8 passed`).
- **MCP result-formatting wrapper cleanup**: Remove the final thin MCP search/fetch response
  wrappers from [mcp/src/ihv/result_formatting.py](mcp/src/ihv/result_formatting.py), wire
  [mcp/src/ihv/mcp_server.py](mcp/src/ihv/mcp_server.py) directly to the shared text-envelope
  plus lower-level formatter helpers, update
  [tests/test_result_formatting.py](tests/test_result_formatting.py), and keep the focused MCP
  formatting slice green (`5 passed`).
- **MCP indexer CLI wrapper cleanup**: Add shared parser-shell and parse→dispatch→summary
  helpers in [mcp/scripts/indexer_cli_framework.py](mcp/scripts/indexer_cli_framework.py) so
  [mcp/scripts/index_papers.py](mcp/scripts/index_papers.py),
  [mcp/scripts/index_code.py](mcp/scripts/index_code.py),
  [mcp/scripts/index_images.py](mcp/scripts/index_images.py), and
  [mcp/scripts/index_videos.py](mcp/scripts/index_videos.py) share the repeated CLI wrapper
  flow while keeping their artifact-specific flags, and keep the focused CLI slice green
  (`6 passed`).
- **MCP indexer orchestration cleanup**: Add a higher-level typed entrypoint helper in
  [mcp/src/ihv/indexer_entrypoint_helpers.py](mcp/src/ihv/indexer_entrypoint_helpers.py) so
  [mcp/src/ihv/indexer.py](mcp/src/ihv/indexer.py),
  [mcp/src/ihv/image_indexer.py](mcp/src/ihv/image_indexer.py), and
  [mcp/src/ihv/video_indexer.py](mcp/src/ihv/video_indexer.py) share the repeated config-
  builder plus `run_indexer_entrypoint(...)` wrapper flow, add direct helper coverage in
  [tests/test_indexer_entrypoint_helpers.py](tests/test_indexer_entrypoint_helpers.py), and
  keep the focused indexing slice green (`15 passed`).
- **MCP chunk builder cleanup**: Consolidate the repeated list/document/chunk-building flow in
  [mcp/src/ihv/page_chunking.py](mcp/src/ihv/page_chunking.py) and
  [mcp/src/ihv/artifact_chunking.py](mcp/src/ihv/artifact_chunking.py) behind the new shared
  source-item preparation and chunk-record builder helpers in
  [mcp/src/ihv/chunk_utils.py](mcp/src/ihv/chunk_utils.py), add direct helper coverage in
  [tests/test_chunk_utils.py](tests/test_chunk_utils.py), and keep the focused chunking slice
  green (`10 passed`).
- **Sorter subprocess runner cleanup**: Centralize the shared captured-text
  `subprocess.run(...)` boilerplate in
  [scripts/ihv_sorter/runtime.py](scripts/ihv_sorter/runtime.py), route the quiet exiftool,
  `find`, and AWS command callsites in
  [scripts/ihv_sorter/set_date_cache.py](scripts/ihv_sorter/set_date_cache.py),
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py),
  [scripts/ihv_sorter/scan_discovery.py](scripts/ihv_sorter/scan_discovery.py), and
  [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py) through the
  shared runner, and keep the focused sorter regression slice green (`31 passed`).
- **MCP server retrieval wrapper cleanup**: Remove the thin nested `_search_results()` and
  `_fetch_result()` forwarding closures from
  [mcp/src/ihv/mcp_server.py](mcp/src/ihv/mcp_server.py), wire the MCP tools and HTTP routes
  directly to the shared retrieval runtime methods, and keep the focused MCP server coverage
  slice green (`2 passed`).
- **Sorter scan-discovery dead wrapper cleanup**: Remove the unused local
  `collect_media_files()` wrapper and export from
  [scripts/ihv_sorter/scan_discovery.py](scripts/ihv_sorter/scan_discovery.py), keep the active
  `find`-based collection path intact, and keep the focused discovery + main-flow regression
  slice green (`8 passed`).
- **Sorter set-report wrapper cleanup**: Remove the single-use range, destination, stats, and
  set-created payload wrappers from
  [scripts/ihv_sorter/set_reports.py](scripts/ihv_sorter/set_reports.py), keep
  [tests/test_sort_unsorted_media_reporting.py](tests/test_sort_unsorted_media_reporting.py)
  aligned to the generic range and destination helpers plus the public set-record contract, and
  keep the focused reporting + orchestration regression slice green (`27 passed`).
- **Sorter set-date cache surface cleanup**: Move the public filtered cache loader onto
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py),
  centralize cache-entry mutation across
  [scripts/ihv_sorter/set_date_cache.py](scripts/ihv_sorter/set_date_cache.py) and
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py),
  remove the thin metadata-target and earliest-candidate wrappers, and keep the focused sorter
  set-date + orchestration regression slice green (`21 passed`).
- **Sorter folder-sidecar dispatch cleanup**: Remove the generic S3/local lambda dispatcher
  from [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py), share the
  ranked folder-sidecar candidate parsing flow across
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py) and
  [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py), and keep
  the focused sorter regression slice green (`23 passed`).
- **Repo-wide documentation coverage audit**: Fill the remaining docstring gaps in the
  Nextcloud, sorter, and indexing entrypoints plus the focused regression tests, then add
  [tests/test_docstring_coverage.py](tests/test_docstring_coverage.py) to enforce first-party
  Python docstrings and shell header comments.
- **Shell helper documentation slice**: Add missing top-of-file purpose/usage comments to
  [scripts/gitlab_push_https.sh](scripts/gitlab_push_https.sh),
  [mcp/scripts/install_sort_unsorted_cronjob.sh](mcp/scripts/install_sort_unsorted_cronjob.sh),
  and [splat/scripts/storage/mount_s3_rclone.sh](splat/scripts/storage/mount_s3_rclone.sh), add
  clarifying inline comments to the shared splat shell helpers, and extend the focused
  shell-script regression tests to keep that documentation contract covered.
- **Metadata/K8s helper docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/build_i360_embedded_table.py](scripts/ihv_sorter/build_i360_embedded_table.py)
  and [scripts/dev/check_k8s_resource_ratio.py](scripts/dev/check_k8s_resource_ratio.py), then
  extend the focused helper-script coverage assertions so the new documentation contract stays
  exercised.
- **MCP HTTP route-preparation helper**: Consolidate the shared auth-and-parse preamble in
  [mcp/src/ihv/mcp_server_http.py](mcp/src/ihv/mcp_server_http.py) so the search and fetch
  routes share one request-preparation helper.
- **MCP HTTP parsing wrapper consolidation**: Inline the thin search/fetch request parsing
  wrappers in [mcp/src/ihv/mcp_server_http.py](mcp/src/ihv/mcp_server_http.py) and trim the
  now-redundant helper tests so the HTTP routes parse their payloads directly.
- **Sorter shared field-extraction helper**: Move the repeated safe dict/text/int access logic
  out of [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) into
  [scripts/ihv_sorter/field_extraction.py](scripts/ihv_sorter/field_extraction.py), then update
  the set-date and KMZ helpers to use the shared module.
- **Sorter runtime/GPS/model docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/runtime.py](scripts/ihv_sorter/runtime.py),
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py), and
  [scripts/ihv_sorter/models.py](scripts/ihv_sorter/models.py) so the runtime, spatial lookup,
  and dataclass helpers are documented.
- **Sorter discovery/inventory docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/scan_discovery.py](scripts/ihv_sorter/scan_discovery.py) and
  [scripts/ihv_sorter/scan_inventory.py](scripts/ihv_sorter/scan_inventory.py) so the media
  discovery and inventory helpers are documented.
- **Sorter GPS localization docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py) so the S3
  localization and cleanup helpers are documented.
- **Sorter set-date cache docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/set_date_cache.py](scripts/ihv_sorter/set_date_cache.py) so the cache
  helpers, candidate builders, and dataclasses are documented.
- **Sorter set-date resolution docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py) so the
  date-resolution helpers and dataclass are documented.
- **Sorter GPS assignment docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py) so the core
  assignment helpers and progress protocol are documented.
- **Splat Blender docstring slice**: Add Google-style docstrings to the Blender addon in
  [splat/nerfstudio_blender.py](splat/nerfstudio_blender.py), covering the camera export and
  import operators plus the UI panels.
- **Splat Python docstring slice**: Add Google-style docstrings to the smaller splat Python
  utilities in
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py).
- **Splat helper doc comment pass**: Add descriptive comments to the shared COLMAP and trainer
  shell helper bundles in
  [splat/images/colmap-runner/colmap_helpers.sh](splat/images/colmap-runner/colmap_helpers.sh)
  and
  [splat/images/splat-trainer/nerfstudio_helpers.sh](splat/images/splat-trainer/nerfstudio_helpers.sh),
  continuing the splat documentation slice.
- **Sorter GPS dispatch helper**: Collapse the repeated S3-vs-local branching in
  [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py) behind one
  shared dispatcher and cover the refactor with focused orchestration tests.
- **Sorter S3 KMZ source migration**: Update the ad hoc and nightly sorter launch paths so the
  pod selects the newest `IHV*.kmz` object under `IHV_UPLOAD/GIS/IHV`, extracts the KML
  placemarks in-cluster, and keeps the focused helper-script regression slice green
  (`4 passed`).
- **Shared splat staging helper**: Collapse the duplicated image-input and local-scratch setup
  into `splat/images/splat-trainer/pipeline_common.sh`, then switch both the COLMAP and trainer
  entrypoints to the shared staging flow and cover it with a focused regression test
  (`9 passed`).
- **Splat docstring pass**: Add Google-style docstrings to the shared splat pipeline helpers
  and the KMZ helper module as the first documentation slice, then leave the remaining splat
  helper scripts for the next pass.
- **Shared sorter launcher helper**: Extract the duplicated sorter ConfigMap asset-packaging
  logic into `mcp/scripts/sort_unsorted_common.sh`, then have both sorter launchers source it
  and add direct regression coverage for the shared helper.

## 2026-04-12

- **Sorter set report docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/set_reports.py](scripts/ihv_sorter/set_reports.py) so the per-set routing
  and record builders are documented.
- **Sorter orchestration docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/orchestration.py](scripts/ihv_sorter/orchestration.py) so the entrypoint
  progress, discovery, reporting, and inventory helpers are documented.
- **Sorter reporting docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) so the plaintext and JSON
  report helpers are documented.
- **Sorter exiftool container**: Add `mcp/Dockerfile.sort-unsorted`, update the sorter Job and
  CronJob templates to use a configurable `SORTER_IMAGE`, document the local build tag flow in
  the README files, and keep the focused helper-script regression slice green (`3 passed`).
- **Sorter in-cluster launcher repair**: Update `scripts/trigger_sort_unsorted_job.sh`,
  `mcp/scripts/install_sort_unsorted_cronjob.sh`, `mcp/k8s/sort-unsorted-job.yaml`, and
  `mcp/k8s/sort-unsorted-cronjob.yaml` so the ad hoc and nightly sorter launch paths accept
  dated `GIS/*.kmz` exports, stage the split `scripts/ihv_sorter/*.py` helper package into the
  asset ConfigMap, keep the focused helper-script regression slice green (`2 passed`), and
  successfully relaunch the ad hoc in-cluster sorter as Job `ihv-sort-unsorted-20260412230702`
  in namespace `ihv-cenic`.
- **Sorter in-cluster import path fix**: Export `PYTHONPATH=/work/repo` in the ad hoc and
  nightly sorter pod entrypoints so `scripts.ihv_sorter.kmz_source` and the sorter entrypoint
  can import the shared helper package when they are executed by file path inside the pod.
- **Sorter destination-path builder split**: Move the duplicated `IHV_BLOCKS/...` path assembly
  out of the set-level and chunk-level destination helpers in
  `scripts/ihv_sorter/set_reports.py` into one shared builder, preserve the current folder-set
  and per-file destination contracts, and keep the focused sorter reporting slice green
  (`4 passed`).
- **Sorter sidecar candidate ranking split**: Move the duplicate keyword-based GPX/CSV/SRT
  sidecar ranking rule out of the local and S3 sidecar loaders in
  `scripts/ihv_sorter/gps_parsing.py` and `scripts/ihv_sorter/gps_localization.py` into one
  shared helper, preserve candidate ordering and cleanup behavior, and keep the focused sorter
  local + S3 sidecar tests green (`3 passed`).
- **Indexer config-builder factory split**: Remove the repeated `_build_current_config(...)`
  closures from the paper, code, image, and video indexers by routing them through one shared
  builder factory in `mcp/src/ihv/indexing_runtime.py`, preserve the current persisted
  index-config contracts, and keep the focused indexing helper + media coverage slices green
  (`7 passed`).
- **Retrieval search-candidate builder split**: Move the repeated vector-hit and BM25 candidate
  dict assembly in `mcp/src/ihv/retrieval_runtime.py` behind one typed shared helper, preserve
  the current search ranking and result payload contracts, and keep the full retrieval runtime
  test file green (`4 passed`).
- **Sorter S3 sidecar parser dispatch split**: Remove the duplicate suffix-based GPX/CSV/SRT
  parser dispatch from `scripts/ihv_sorter/gps_localization.py`, route S3 sidecar parsing
  through the shared `parse_points_file(...)` helper in `scripts/ihv_sorter/gps_parsing.py`,
  preserve candidate ordering and sidecar-download cleanup behavior, and keep the focused
  sorter main-flow slice green (`5 passed`).
- **Sorter AWS CLI helper split**: Remove the duplicate endpoint-aware AWS CLI base-command
  builder from `scripts/ihv_sorter/gps_localization.py`, route the sorter S3 download helpers
  through the existing shared helper in `scripts/ihv_sorter/runtime.py`, preserve the current
  sorter S3 download command contract, and keep the focused sorter main-flow slice green
  (`4 passed`).
- **Retrieval child-filter inline split**: Remove the pure config-forwarding wrapper around
  `build_child_chunk_filter(...)` in `mcp/src/ihv/retrieval_runtime.py`, inline the
  config-field callsites, preserve the current hierarchical query-filter behavior, and keep the
  focused retrieval runtime suite green (`4 passed`).
- **Indexer skipped-result split**: Move the repeated
  `IndexingPathResult(status="skipped", doc_id=None, chunks=0, error=...)` construction out of
  the image and video indexers into a shared helper in `mcp/src/ihv/indexing_runtime.py`,
  preserve the current extraction-failure error contracts, and keep the focused indexing
  runtime + media coverage slice green (`4 passed`).
- **Sorter range compression split**: Move the repeated contiguous-range accumulation and
  flush-on-boundary logic out of the file-name and label compression helpers in
  `scripts/ihv_sorter/set_reports.py` into one shared helper, preserve the existing filename
  chunk and video label range contracts, and keep the focused sorter reporting slice green
  (`4 passed`).
- **Sorter GPS parser dispatch split**: Move the repeated coordinate coercion and
  suffix-to-parser dispatch out of the GPX/CSV/SRT sidecar parsing flow in
  `scripts/ihv_sorter/gps_parsing.py` into focused shared helpers, preserve the current
  `(lon, lat)` tuple and sidecar discovery contracts, and keep the focused sorter orchestration
  slice green (`2 passed`).
- **Sorter report-line builder split**: Move the repeated typed-field extraction and
  singular/plural range-line formatting out of the filename chunk, video point chunk, and
  assignment evidence helpers in `scripts/ihv_sorter/reporting.py` into shared helpers, keep
  the plaintext sorter report contract stable, and preserve the focused sorter reporting suite
  (`8 passed`).
- **HTTP route auth guard split**: Move the repeated request-authorizer guard flow out of the
  `/health`, `/sse`, `/search`, and `/fetch` routes in `mcp/src/ihv/mcp_server_http.py` into a
  shared helper, preserve the existing HTTP auth and route-response contracts, and keep the
  focused MCP helper + server coverage slice green (`10 passed`).
- **Retrieval payload normalization split**: Move the repeated config-aware child-filter
  construction and Qdrant payload field normalization inside `mcp/src/ihv/retrieval_runtime.py`
  into focused shared helpers, keep the MCP-visible search and fetch payload contracts stable,
  and preserve the focused retrieval + MCP-server coverage slice (`6 passed`).
- **Chunk-record builder split**: Move the repeated normalized source/doc-id setup and
  `ChunkRecord` construction out of `mcp/src/ihv/page_chunking.py` and `artifact_chunking.py`
  into shared helpers in `mcp/src/ihv/chunk_utils.py`, keep the page/code/image/video chunk
  grouping behavior stable, and preserve the focused chunk-helper + moved-module coverage slice
  (`12 passed`).
- **Indexer path post-processing split**: Move the shared processed-result shaping and chunk
  upsert handoff out of `mcp/src/ihv/indexer.py`, `image_indexer.py`, and `video_indexer.py`
  into `mcp/src/ihv/indexing_runtime.py`, keep `mcp/src/ihv/indexer_entrypoint_helpers.py`
  focused on extension/config/discovery wrapper logic, preserve the paper/code/image/video
  indexing behavior, and keep the focused helper + moved-module coverage slice green
  (`16 passed`).
- **Indexer pipeline wrapper split**: Extend `mcp/src/ihv/indexer_entrypoint_helpers.py` so the
  paper/code/image/video indexers share the outer extension-resolution, index-config assembly,
  and discovery-to-runtime wrapper flow while keeping the public `index_*` signatures and
  module-level discovery patch seams stable for the focused moved-module coverage tests
  (`10 passed`).
- **Indexer entrypoint helper split**: Extract the repeated extension normalization,
  processed-result shaping, and discovery-to-runtime handoff out of `mcp/src/ihv/indexer.py`,
  `image_indexer.py`, and `video_indexer.py` into the new
  `mcp/src/ihv/indexer_entrypoint_helpers.py` module, keep the public `index_*` signatures
  stable, and extend the focused runtime/media regression slice (`15 passed`).
- **Indexer CLI framework split**: Extract the repeated repo-root bootstrap, argparse setup,
  max-file normalization, and summary-print flow out of `mcp/scripts/index_papers.py`,
  `index_code.py`, `index_images.py`, and `index_videos.py` into the new shared
  `mcp/scripts/indexer_cli_framework.py` helper, keep the operator-facing CLI entrypoints
  stable, and add direct regression coverage for the shared CLI surface (`5 passed`).
- **Sorter scan-discovery source split**: Extract the duplicated i360 / `m3m` / `mini` /
  generic source-routing logic out of `scripts/ihv_sorter/scan_discovery.py` into the new
  `scripts/ihv_sorter/scan_discovery_sources.py` helper module, keep the local filesystem and
  S3 discovery paths focused on enumeration, add direct regression coverage in
  `tests/test_sort_unsorted_media_scan_discovery.py`, and preserve the focused sorter
  discovery/orchestration validation slice (`19 passed`).
- **MCP server module split**: Extract the env/config parsing, request-auth/middleware flow,
  and HTTP request/route wiring out of `mcp/src/ihv/mcp_server.py` into focused
  `mcp_server_config.py`, `mcp_server_auth.py`, and `mcp_server_http.py` helper modules,
  retarget the focused MCP helper loaders/tests to the new helper home, keep `ihv.mcp_server`
  limited to server assembly and MCP tool registration, and preserve the focused MCP server
  validation suite (`7 passed`).
- **Retrieval runtime search/scoring cleanup**: Review `mcp/src/ihv/indexer.py`, defer
  indexer-specific changes because the module is already lean, then simplify
  `mcp/src/ihv/retrieval_runtime.py` by consolidating the dense-query fallback and normalized
  score-fusion paths behind shared helpers, extend `tests/test_retrieval_runtime.py`, and keep
  the focused retrieval + MCP-server runtime suite green (`6 passed`).
- **MCP server auth helper cleanup**: Consolidate the overlapping HTTP auth, API-key
  extraction, CIDR allowlist checks, and middleware access-control flow in
  `mcp/src/ihv/mcp_server.py` behind shared `MCPRequestAuthorizer` and
  `AccessControlMiddleware` helpers, add focused authorizer coverage in
  `tests/test_mcp_server_config_helpers.py`, and keep the focused MCP server suite green
  (`7 passed`).
- **Splat-train helper-script test split**: Replace the 494-line
  `tests/test_helper_scripts_splat_train.py` monolith with focused
  `tests/test_helper_scripts_splat_train_dataset.py` and
  `tests/test_helper_scripts_splat_train_runtime.py` modules at 108 and 131 lines, move the
  shared shell-fixture builders into the 200-line `tests/test_helper_scripts_test_support.py`,
  and keep the focused split suite green (`4 passed`).
- **Sorter runtime/reporting helper split**: Move the report-date selection, output-path
  disambiguation, output/progress path resolution, source payload shaping, and heartbeat JSON
  writes out of `scripts/ihv_sorter/runtime.py` into `scripts/ihv_sorter/reporting.py`,
  retarget the sorter entrypoint, orchestration layer, and focused reporting coverage to the
  new helper home, reduce `runtime.py` from 498 lines to 360, and keep the focused sorter suite
  green.
- **IHV test support module split**: Replace the 539-line `tests/test_ihv_test_support.py`
  monolith with focused `tests/test_ihv_test_doubles.py` and `tests/test_ihv_module_loaders.py`
  modules at 310 and 248 lines, retarget the focused tests and shared helper support modules to
  the new imports, delete the duplicate non-prefixed support files, and keep the full
  `tests/test_*.py` suite green.
- **Vendored Blender boundary note**: Exclude `splat/nerfstudio_blender.py` from the
  first-party oversized-module cleanup sweep because it is third-party vendored code and should
  remain unchanged.
- **Test filename cleanup**: Rename the shared first-party test-support modules under `tests/`
  so they begin with `test_`, retarget the focused test imports and README references to the
  new paths, and leave pytest's special `conftest.py` and `__init__.py` filenames unchanged.
- **Retrieval chunking module split**: Replace the 581-line `mcp/src/ihv/chunking.py` monolith
  with focused `chunk_models.py`, `chunk_utils.py`, `page_chunking.py`, and
  `artifact_chunking.py` modules at 85, 61, 136, and 194 lines, retarget the retrieval indexers
  and focused chunking coverage to the new imports, and keep the split suite green.
- **Helper-script coverage test split**: Replace the 1335-line
  `tests/test_helper_scripts_coverage.py` monolith with shared helper-script test support plus
  dedicated metadata, Nextcloud, scene-env, splat-build, and splat-train regression modules at
  189, 324, 54, 339, and 494 lines, keep the focused split suite green, and fix
  `splat/images/colmap-runner/run_colmap.sh` to source the shared pipeline helper from the
  current sibling `splat-trainer/` path.
- **Moved-module coverage test split**: Replace the 1984-line
  `tests/test_moved_module_coverage.py` monolith with shared moved-module coverage test support
  plus dedicated foundation, code-indexer, paper-indexer, MCP-server, and media regression
  modules at 424, 324, 256, 460, and 398 lines, while keeping the split suite green.
- **Sorter reporting test module split**: Replace the 1331-line
  `tests/test_sort_unsorted_media_reporting.py` monolith with shared sorter test support plus
  dedicated orchestration, set-date, reporting, and main-flow regression modules at 441, 214,
  425, and 294 lines, while keeping the focused sorter suite green.
- **Sorter set-date helper submodule split**: Replace `scripts/ihv_sorter/set_dates.py` with
  `scripts/ihv_sorter/set_date_cache.py` and `scripts/ihv_sorter/set_date_resolution.py`,
  retarget the sorter orchestration/report-record imports plus the focused sorter-reporting
  tests to the new helper surfaces, and reduce the oversized set-date helper into 324-line and
  306-line modules.
- **Sorter orchestration/output submodule split**: Move the remaining progress-tracking,
  inventory preparation, set-discovery, per-set processing, and final-output helpers out of
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/orchestration.py`, retarget the focused sorter-reporting tests to the
  extracted module surface, and reduce the main sorter entrypoint from 519 lines to 179.
- **Splat storage mount helper split**: Split `splat/scripts/storage/mount_s3_local.sh` into
  `splat/scripts/storage/mount_s3_rclone.sh` and `splat/scripts/storage/mount_s3_s3fs.sh`, keep
  `mount_s3_local.sh` as the sole operator-facing CLI/dispatch layer, preserve the focused
  storage mount regression suite, and reduce the entrypoint from 505 lines to 261.
- **Splat COLMAP/trainer shell helper split**: Extract the shared shell runtime scaffolding out
  of `splat/images/colmap-runner/run_colmap.sh` and `splat/images/splat-trainer/run_train.sh`
  into `splat/images/splat-trainer/pipeline_common.sh` plus the stage-specific
  `colmap_helpers.sh` and `nerfstudio_helpers.sh`, update the image Dockerfiles to copy those
  helpers into `/opt/splat/bin`, and reduce the entrypoint scripts from 867/888 lines to
  362/409 lines.
- **Sorter scan inventory/discovery submodule split**: Replace the former
  `scripts/ihv_sorter/scan.py` monolith with `scripts/ihv_sorter/scan_discovery.py` and
  `scripts/ihv_sorter/scan_inventory.py`, retarget the sorter entrypoint and focused
  sorter-reporting tests to the dedicated scan module surfaces, and keep the extracted scan
  helpers below the oversized-module threshold at 380 and 267 lines.
- **Sorter GPS helper submodule split**: Replace the former `scripts/ihv_sorter/gps.py`
  monolith with `scripts/ihv_sorter/gps_parsing.py`, `scripts/ihv_sorter/gps_localization.py`,
  and `scripts/ihv_sorter/gps_assignment.py`, retarget the sorter entrypoint and focused
  sorter-reporting tests to the new module surfaces, and keep every extracted GPS helper below
  the oversized-module threshold.
- **Sorter runtime/bootstrap module split**: Move the CLI argument parsing, S3/AWS input
  resolution, exiftool runtime selection, output/progress path shaping, and progress-heartbeat
  helpers out of `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/runtime.py`, retarget the focused sorter tests to the extracted runtime
  surface, and reduce the main sorter script from 972 lines to 510 lines.
- **Sorter GPS assignment module split**: Move the KML polygon parsing, point-to-block lookup,
  sidecar and exiftool GPS extraction, sample expansion, S3 media localization, and per-set
  block assignment helpers out of `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/gps.py`, retarget the focused sorter tests to the extracted GPS module
  surface, and reduce the main sorter script from 1,801 lines to 972 lines.

## 2026-04-11

- **Sorter scan/discovery module split**: Move the media-set discovery, local/S3 inventory
  normalization, inventory tree/diff generation, and persisted JSON report loading helpers out
  of `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into `scripts/ihv_sorter/scan.py`,
  update the sorter entrypoint to delegate scan preparation through that module, retarget the
  focused sorter tests to the extracted scan surface, and reduce the main sorter script from
  2,414 lines to 1,801 lines.
- **Sorter models and set-record module split**: Move the shared sorter dataclasses into
  `scripts/ihv_sorter/models.py`, move the per-set routing and report-record helpers into
  `scripts/ihv_sorter/set_reports.py`, update the sorter entrypoint to construct runtime
  objects from the shared models module and delegate set-record assembly to the extracted
  helper, and retarget the focused sorter tests to the new module surfaces.
- **Sorter report-output module split**: Move the plaintext report rendering, report file I/O,
  discrepancy aggregation, and JSON payload shaping helpers from
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into `scripts/ihv_sorter/reporting.py`,
  update the sorter orchestration to write both the heartbeat JSON and final reports through
  the extracted module, and retarget the focused reporting tests to the new helper surface.
- **Sorter set-date module split**: Move the set-date resolution and media-metadata cache
  helpers from `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/set_dates.py`, update the focused sorter tests to construct the moved
  dataclass from the extracted module, and keep the sorter bootstrap/type-check path clean so
  the split produces a real file-size reduction while preserving the existing report and cache
  behavior.
- **Sorter run-preparation helper cleanup**: Extract the include-source normalization, block
  context loading, inventory/change preparation, and set discovery branch in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so `main()` stays
  focused on the high-level run flow while preserving the current discovery, inventory, and
  focused sorter coverage behavior.
- **Sorter per-set loop helper cleanup**: Extract the discovered-set processing loop, per-set
  progress/report updates, and max-files-per-set trimming in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so `main()` stays
  focused on setup and final output while preserving the current report output, progress
  heartbeat behavior, and focused sorter coverage.
- **Sorter startup helper cleanup**: Extract the unsorted-root / S3 context resolution, startup
  path validation, and exiftool runtime selection in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so `main()` stays
  focused on the startup-to-processing handoff while preserving the current source-selection
  behavior, startup warnings, and focused sorter coverage.
- **Sorter final-output helper cleanup**: Extract the previous-report timestamp lookup,
  discrepancy-note collection, shared source payload shaping, and final JSON-report assembly /
  write path in `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so
  `main()` stays focused on the run sequence while preserving the current text/progress/JSON
  report outputs and focused sorter coverage.
- **Sorter report helper cleanup**: Extract the report payload shaping and plaintext rendering
  branches in `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so
  `build_set_report_record()` and `append_report_set()` stay focused on the high-level report
  flow while preserving the current JSON/text report schema and focused sorter coverage.
- **Sorter set-date helper cleanup**: Extract the set-date evidence collection, cached metadata
  lookup, and final precedence resolution in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so
  `build_set_date_info()` stays focused on the high-level flow while preserving cached S3
  metadata reuse and focused sorter coverage.
- **Sorter orchestration cleanup**: Extract the output-path resolution, progress tracking, and
  per-set assignment flow in `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into helper
  dataclasses/functions so the sorter entrypoint stays focused on the high-level run sequence
  while preserving report output and focused sorter coverage.
- **Repo-root helper cleanup**: Replace the remaining test-local repo-root declarations in
  `tests/conftest.py` and the helper-script tests with the shared `repo_path()` helper from
  `tests/ihv_test_support.py`.
- **Qdrant helper bootstrap cleanup**: Extend `tests/ihv_test_support.py` with a shared
  `qdrant_helpers.py` loader that returns both the loaded helper module and a recording fake
  Qdrant client type, then update the focused Qdrant helper tests and moved-module coverage
  tests to reuse that helper instead of reconstructing the same fake model/client wiring.
- **Thin test-loader forwarder cleanup**: Remove the last one-line loader wrappers from the
  focused indexing-runtime helper tests and script-coverage tests so they call the shared test
  support loaders directly instead of re-wrapping `load_indexing_runtime_source_module()` and
  `load_module_from_path()`.
- **MCP server loader cleanup**: Extend `tests/ihv_test_support.py` with a shared
  `mcp_server.py` loader, then update the focused MCP server config tests and moved-module
  coverage tests to reuse that shared FastMCP/Starlette/retrieval stub path instead of
  rebuilding the same loader map inline.
- **Stubbed test loader cleanup**: Extend `tests/ihv_test_support.py` with shared source-module
  loaders for `embeddings.py`, `qdrant_helpers.py`, `indexing_runtime.py`, and
  `retrieval_runtime.py`, then update the focused helper tests and moved-module coverage tests
  to reuse those helpers instead of keeping local stubbed loader wrappers.
- **Test path helper cleanup**: Extend `tests/ihv_test_support.py` with shared repo-root and
  `mcp/src/ihv` path helpers, then update the focused helper tests and broader coverage tests
  to reuse those helpers instead of re-declaring `REPO_ROOT` and repeated module-path joins.
- **Focused Qdrant helper test cleanup**: Extend the shared recording Qdrant test client with
  delete-log and per-instance missing-collection controls, then update the focused Qdrant
  helper tests to reuse that shared factory instead of defining another local fake client.
- **Retrieval Qdrant test fixture cleanup**: Extend `tests/ihv_test_support.py` with shared
  retrieval-oriented Qdrant client and hit helpers, then update the focused retrieval runtime
  tests and moved-module coverage tests to reuse the shared search/fetch stub factory instead
  of redefining those retrieval doubles inline.
- **MCP server test support cleanup**: Extend `tests/ihv_test_support.py` with shared fake
  request, response, redirect, tool-error, and `FastMCP` doubles, then update the focused MCP
  server helper tests and moved-module coverage tests to reuse the shared transport stubs
  instead of redefining them inline.
- **Fake embedder/client test fixture cleanup**: Extend `tests/ihv_test_support.py` with shared
  fake `TextEmbedding` and recording Qdrant-client factories, then update the moved-module
  coverage tests to reuse those helpers instead of redefining the same embedder/client test
  doubles inline across indexer, server, and video scenarios.
- **Qdrant test fixture cleanup**: Centralize the repeated Qdrant-related fake model/value
  classes in `tests/ihv_test_support.py`, then update the focused helper and moved-module
  coverage tests to reuse the shared fake types instead of redefining them inline.
- **Script test harness cleanup**: Extend `tests/ihv_test_support.py` to the remaining
  script-oriented coverage tests so they also reuse the shared dynamic module loader instead of
  keeping standalone `spec_from_file_location(...)` setup.
- **Subprocess helper cleanup**: Add `mcp/src/ihv/subprocess_helpers.py` to centralize shared
  binary lookup and process execution for shell-driven indexing utilities, then update the
  video indexer and focused coverage to reuse that helper path.
- **Test harness cleanup**: Centralize the repeated dynamic module-loading setup used by the
  focused `mcp/src/ihv` helper tests in `tests/ihv_test_support.py`, then update those tests to
  reuse the shared loader path instead of hand-rolling `spec_from_file_location(...)`.
- **Env helper cleanup**: Add `mcp/src/ihv/env_helpers.py` to centralize shared truthy/falsy
  boolean env parsing, then update the embedding runtime and MCP server to reuse the shared
  parsing path instead of carrying separate env-flag semantics.
- **MCP HTTP parsing cleanup**: Extract the shared GET/POST request parsing and `top_k`
  coercion for the MCP `/search` and `/fetch` HTTP endpoints into module helpers in
  `mcp/src/ihv/mcp_server.py` while preserving the existing response behavior.
- **MCP server config cleanup**: Extract the environment and access-control parsing in
  `mcp/src/ihv/mcp_server.py` into a typed server-config loader so `build_server()` and
  `main()` reuse one config path while keeping the transport behavior unchanged.
- **Index config cleanup**: Centralize retrieval index configuration signature assembly in
  `mcp/src/ihv/indexing_runtime.py`, then update the papers/code/image/video indexers to reuse
  the shared builder instead of hand-rolling their `current_config` dictionaries.
- **Payload factory cleanup**: Centralize the per-type chunk payload specializers in
  `mcp/src/ihv/qdrant_helpers.py`, then update the papers/code/image/video indexers to reuse
  the shared paper/code/image/video payload factory path instead of defining local closures.
- **Indexing entrypoint cleanup**: Centralize the shared config, context, loop, and summary
  boilerplate for retrieval indexers in `mcp/src/ihv/indexing_runtime.py`, then update the
  papers/code/image/video indexers to keep only their type-specific indexing functions.
- **Payload builder cleanup**: Centralize the shared chunk-payload base shaping in
  `mcp/src/ihv/qdrant_helpers.py`, then update the papers/code/image/video indexers to reuse
  that helper while keeping their type-specific metadata local.
- **Indexing loop cleanup**: Centralize the shared per-file indexing loop in
  `mcp/src/ihv/indexing_runtime.py`, then update the papers/code/image/video indexers to reuse
  the same skip, error, persistence, and processed/skipped/failed accounting flow.
- **Retrieval runtime cleanup**: Centralize the shared hierarchical search/fetch pipeline from
  `mcp/src/ihv/mcp_server.py` into `mcp/src/ihv/retrieval_runtime.py`, including child-only
  filtering, BM25 refresh, score fusion, reranking, parent deduplication, and parent payload
  fetch behavior.
- **File discovery cleanup**: Centralize the shared retrieval file-discovery rules in
  `mcp/src/ihv/file_discovery.py`, then update the code/pdf/image/video ingestion paths and
  focused coverage to use the shared ignore and extension-matching flow.
- **Indexing runtime cleanup**: Centralize the shared retrieval-indexer state-file lifecycle,
  config-change detection, embedder/client setup, and per-document state persistence in
  `mcp/src/ihv/indexing_runtime.py`, then update the papers/code/image/video indexers and
  focused coverage to use the shared path.
- **Qdrant batch upsert cleanup**: Centralize the shared batched embed-and-upsert loop in
  `mcp/src/ihv/qdrant_helpers.py`, then update the papers/code/image/video indexers to reuse
  that helper while keeping each indexer's payload-specific metadata local.
- **Qdrant helper cleanup**: Centralize shared Qdrant client/bootstrap logic in
  `mcp/src/ihv/qdrant_helpers.py`, including env-driven client construction, collection
  creation/reset, and document-point deletion, then reuse that helper across the retrieval
  indexers, MCP server, and `mcp/scripts/upsert_points.py`.
- **Embedding runtime cleanup**: Centralize shared `fastembed` runtime parsing in
  `mcp/src/ihv/embeddings.py`, including `EMBEDDING_*` env handling and `INVALID_PROTOBUF`
  cache cleanup/retry, then reuse that helper across the papers/code/image/ video indexers and
  the MCP server.
- **Sorter routing clarity**: Update `scripts/ihv_sorter/sort_unsorted_media_by_block.py` so
  folder-sidecar GPS tracks align across every file in a folder, polygon checks short-circuit
  on per-polygon bounding boxes before full point-in-polygon work, and ambiguous set summaries
  stay `UNKNOWN` with explicit routing notes instead of defaulting to an arbitrary block.

## 2026-04-10

- **Sorter progress + cache**: Update `scripts/ihv_sorter/sort_unsorted_media_by_block.py` to
  prefer filename dates and S3 `LastModified` for `Set created`, reuse embedded capture dates
  from a new S3 key + ETag media-metadata cache in `unsorted_media_report.json`, and emit a
  periodically refreshed `unsorted_media_progress.json` heartbeat that the sorter Job/CronJob
  uploads during long runs.
- **Notebook docs**: Document how to access the shared `ihv-cenic` JupyterHub, including the
  public URL, CILogon institution flow, available notebook profiles, and the moved
  `notebooks/config.yaml` Helm values path.
- **JupyterHub auth config**: Fix the malformed `hub.config.CILogonOAuthenticator.allowed_idps`
  mapping in `config.yaml`, then replace the UCSD placeholder hostname with the official
  CILogon/InCommon EntityID `urn:mace:incommon:ucsd.edu`, so Helm values parse correctly and
  the hub can start with the intended Sonoma and UCSD IdP restrictions.
- **Sorter retries**: Retry transient `aws s3 cp` failures in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py`, cleaning up partial local downloads
  between attempts so the nightly unsorted-media CronJob is less likely to fail on RGW
  `IncompleteRead` interruptions.

## 2026-04-03

- **Splat scene server tracking message cleanup**: Add the shared
  `print_scene_runner_tracking_instructions()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the server-side job
  tracking output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-tracking helper coverage, and keep the focused splat helper slice green
  (`50 passed`).
- **HTTP route auth guard split**: Move the repeated request-authorizer guard flow out of the
  `/health`, `/sse`, `/search`, and `/fetch` routes in `mcp/src/ihv/mcp_server_http.py` into a
  shared helper, preserve the existing HTTP auth and route-response contracts, and keep the
  focused MCP helper + server coverage slice green.
- **HTTP request parser consolidation**: Extract the shared GET-versus-POST field lookup flow
  in `mcp/src/ihv/mcp_server_http.py` so search and fetch request parsing now share one helper
  while preserving the existing query fallback order, `top_k` coercion behavior, and HTTP route
  contracts (`8 passed`).
- **MCP config responsibility split**: Split the mixed access-control and transport settings in
  `mcp/src/ihv/mcp_server_config.py` into focused `MCPAccessConfig` and `MCPTransportConfig`
  loaders, add a shared request-authorizer builder in `mcp/src/ihv/mcp_server_auth.py`, and
  retarget `mcp/src/ihv/mcp_server.py` plus the focused MCP helper tests to the nested config
  boundary (`8 passed`).
- **Env parsing helper consolidation**: Move the duplicated raw integer, float, CSV, and
  embedding device-id environment parsing out of `mcp/src/ihv/embeddings.py` and
  `mcp/src/ihv/mcp_server_config.py` into shared parsers in `mcp/src/ihv/env_helpers.py`,
  remove the module-local wrapper helpers, and retarget the focused embedding/MCP helper tests
  to the shared parser surface (`22 passed`).
- **Retrieval/MCP result-formatting split**: Move the shared search/fetch payload shaping,
  missing-fetch payloads, and MCP text-response wrapping out of
  `mcp/src/ihv/retrieval_runtime.py`, `mcp/src/ihv/mcp_server.py`, and
  `mcp/src/ihv/mcp_server_http.py` into the new `mcp/src/ihv/result_formatting.py` module,
  while preserving the existing runtime, HTTP, and MCP response contracts (`9 passed`).
- **Chunking sliding-window helper split**: Move the duplicated token-target and overlap-carry
  loop out of `mcp/src/ihv/page_chunking.py` and `mcp/src/ihv/artifact_chunking.py` into the
  shared `mcp/src/ihv/chunk_utils.py` helper, keep `chunk_pages()` and `chunk_video_segments()`
  signatures stable, and preserve the focused chunking regression slice (`8 passed`).
- **Video extraction module split**: Move the ffprobe/ffmpeg/Whisper helpers, timestamp
  labeling, and transcript/keyframe segment builders out of `mcp/src/ihv/video_indexer.py` into
  the new `mcp/src/ihv/video_extract.py` module, keep `index_videos()` focused on orchestration
  and upsert flow, and preserve the focused video extraction/chunking/media regression slice
  (`7 passed`).
- **Unsorted media seam hints**: Teach `scripts/ihv_sorter/sort_unsorted_media_by_block.py` to
  flag folder sets whose GPS metadata spans non-adjacent blocks, and record the split boundary
  in both the plaintext and JSON reports.
- **Splat runner**: Add a configurable `COLMAP_SFM_MODE` branch so the COLMAP job can run
  either the existing incremental mapper or the global SfM path, and thread the new mode
  through scene envs, job templating, and the runner logs.
- **Splat README**: Add a quick-start section and clean up stale repo-root vs. `splat/`
  script-path assumptions in the Gaussian splatting runbook, keeping the install and submission
  examples aligned with the checked-in helper scripts.
- **Markdown linting**: Add markdownlint with a Prettier-compatible workspace config and a
  custom exception for the in-progress `[/]` TODO marker, plus npm scripts for linting and
  autofixing Markdown files.
- **Gitignore cleanup**: Untrack the generated splat trainer zip and scratch `tmp/` outputs
  that had been added to `.gitignore`, so future commits no longer carry those generated
  artifacts.
- **GitLab secret hygiene**: Redact the committed top-level GitLab secret export so the repo
  only keeps a safe example manifest, while preserving the current PAT-based helper/docs flow
  and the in-cluster secret naming conventions already used by the build scripts.

- **Flight planning refinement**: Remove the weekly sensor tier, collapse the plan from four
  tiers to three, and recompute the tier totals and cadence guidance from the updated schedule
  model.
- **Flight planning**: Add a GIS-backed drone flight schedule that combines the new sensor CSV,
  KMZ block styling, and acreage-scaled flight-time estimates into priority tiers, per-block
  estimates, and cadence options; add a reusable temp analysis helper for recomputing the plan.
- **Unsorted media dates**: Update `scripts/ihv_sorter/sort_unsorted_media_by_block.py` so each
  set report shows a metadata-first `Set created` date based on the earliest file in the set,
  preserves the filename-derived date as a hint, flags discrepancies larger than one day, and
  documents the new report fields in the root and MCP runbooks.

## 2026-03-14

- **Splat scene node selector block cleanup**: Add the shared `build_node_selector_block()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), reuse it for the
  COLMAP and train node-selector blocks, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  render-only node-selector coverage, and keep the focused splat helper slice green
  (`21 passed`).
- **Splat scene buildctx upload validation cleanup**: Add the shared
  `require_buildctx_upload_inputs()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), reuse it across the local and
  server buildctx submission branches, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  buildctx validation regressions, and keep the focused splat helper slice green (`21 passed`).
- **Notebook storage workflow**: Streamline the notebook CephFS guidance around the checked-in
  PVC and transfer-pod manifests, shorten the S3 <-> PVC and notebook <-> PVC copy flows, and
  remove the duplicated inline manifest-generation steps from the notebook docs.
- **Notebook training docs**: Add more explicit beginner-facing explanations for how Jupyter
  code cells map S3 bucket/key syntax to local file paths, what the Python file-operation cells
  are doing, and how notebook/local/Kubernetes command examples fit together.
- **Notebook tutorial flow**: Make the early notebook exploration cells more step-by-step for
  beginners and add a short glossary covering bucket, key, prefix, local path, PVC, pod, and
  CephFS.

## 2026-03-13

- **Notebook docs**: Move notebook-specific setup and Ceph S3 usage guidance into
  `notebooks/README.md`, add a CephFS-backed persistent notebook storage section, update the
  root README to point to the new notebook runbook, and remove the stale embedded notebook
  instructions from `splat/README.md`.
- **Notebook workflow**: Update `notebooks/s3_ihv_cenic_workflow.ipynb` to document
  `rook-cephfs`-backed persistent local storage and replace the old write-back-to-`ihv-cenic`
  examples with local CephFS staging flows.
- **Documentation**: Audit the root, MCP, and splat READMEs against the current repository
  layout; replace stale commands and links; add safe local `.env` examples/ignore rules for
  GitLab and notebook workflows.
- **Coverage**: Add focused regression coverage for moved `mcp/src/ihv` helpers and shared
  scripts, including BM25, chunking, code extraction, embeddings, PDF extraction, video
  indexing helpers, Kubernetes resource ratio checks, and Nextcloud helper/listing flows; push
  `image_extract.py`, `image_indexer.py`, `indexer.py`, `mcp_server.py`, and
  `build_i360_embedded_table.py` to the changed-file coverage target; add a reusable
  `tmp/coverage_summary.py` helper for reading JSON coverage reports.
- **GitLab push helper**: Fix `scripts/gitlab_push_https.sh` so it resolves the repository root
  correctly, reads the repo-local `.env`, reports the active GitLab user, and supports
  `VERIFY_ONLY=1` auth checks before pushing to `ihv-cenic/ihv.git`.
- **GitLab auth docs**: Document the macOS `osxkeychain` stale-credential failure mode where
  plain Git or VS Code can report `repository not found` for `ihv-cenic/ihv.git` even though
  the repo-local PAT is valid, and record the expected verify/fetch/pull troubleshooting path
  in `README.md`.
- **Validation**: Fix Ruff module-header violations after the `mcp/src` package move, add a
  shared pytest path bootstrap for `ihv` imports, and document the repo validation commands in
  `README.md`.
- **Unsorted media reporting**: Extend `scripts/ihv_sorter/sort_unsorted_media_by_block.py`
  with a persistent JSON snapshot that records the unsorted file/directory tree, diffs against
  the prior run, emits a plaintext change summary, and cleans up per-file S3 downloads after
  analysis; update the in-cluster sorter Job to reuse the previous
  `_test/unsorted_media_report.json` and publish the refreshed snapshot alongside the dated
  `SORTED_<date>.txt` report.

## 2026-03-12

- **MCP layout**: Move the remaining retrieval source package, ingestion helpers, env template,
  and Kubernetes manifests under `mcp/`, and update tooling/runtime references to the
  consolidated `mcp/src`, `mcp/scripts`, and `mcp/k8s` layout.
- **Sorter output**: Change the in-cluster unsorted sorter defaults so `SORTED_<date>.txt`
  publishes under bucket-root `_test/` instead of `IHV_UPLOAD/_unsorted`, avoiding deletion by
  the nightly Nextcloud mirror sync.

## 2026-03-10

- **MCP layout**: Move MCP-only Dockerfiles and helper scripts under `mcp/`, update runtime
  references, add `mcp/README.md`, and reduce the root README to a project-level overview.
- **MCP layout**: Move the remaining MCP-only local bootstrap helpers and combined Qdrant+MCP
  container assets under `mcp/` to make the operational layout strict.
- **Sorter launcher**: Harden `scripts/trigger_sort_unsorted_job.sh` log following by retrying
  while pods are still initializing, reducing false-negative exits caused by early
  `ContainerCreating` races.
- **Documentation**: Update unsorted sorter runbook defaults to publish reports under
  `IHV_UPLOAD/_unsorted` and document expected `SORTED_<date>.txt` output path (`README.md`).

## 2026-03-07

- **S3 local mounts**: Set explicit macOS `rclone mount --volname` defaults so Finder shows
  stable names like `ihv-cenic` instead of generated `s3{...}` labels; add CLI/env overrides
  for root and import/export mount names, and document usage in `splat/README.md`.
- **S3 local mounts**: Standardize local mount defaults to `~/mnt/ihv-cenic` (no hardcoded
  username paths) and add aggressive, configurable directory/stat caching defaults for both
  `rclone` and `s3fs` mount paths.
- **Kubernetes jobs**: Add an in-cluster unsorted-media sorter Job template and launcher script
  to avoid local mount bottlenecks by syncing from S3 in pod-local storage, running
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py`, and uploading `SORTED_<date>.txt` back
  to S3 (`mcp/k8s/sort-unsorted-job.yaml`, `scripts/trigger_sort_unsorted_job.sh`,
  `README.md`).
- **Sorter**: Add native `s3://` input mode to
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` so it can enumerate S3 keys and download
  only sampled media/sidecars on demand instead of requiring a full `aws s3 sync` first; wire
  the Kubernetes sorter Job to this mode.

## 2026-02-24

- **Nextcloud ingestion**: Add public-share WebDAV support and listing-only inventory script
  (`mcp/src/ihv/nextcloud_share.py`, `scripts/list_nextcloud_share.py`).
- **Kubernetes**: Add nightly Nextcloud→S3 mirror CronJob at 02:00 targeting
  `s3://ihv-splat-ordingj-e9076de2/IHV_UPLOAD/` (`mcp/k8s/nextcloud-mirror-cronjob.yaml`).
- **Kubernetes**: Add scoped RBAC + ServiceAccount for a Lease-based mutex that prevents
  overlap between scheduled and manual mirror runs (`mcp/k8s/nextcloud-mirror-rbac.yaml`).
- **Reliability**: Add `activeDeadlineSeconds` to force-stop hung mirror runs and keep
  `concurrencyPolicy: Forbid`.
- **Ops workflow**: Add CronJob-based ad hoc trigger helper and document single execution path
  (`scripts/trigger_nextcloud_mirror_now.sh`, `README.md`).
- **Documentation**: Add an operations runbook subsection for Nextcloud mirror monitoring,
  failure triage, and safe retries (`README.md`).
- **Cleanup**: Remove standalone mirror Job manifest so mirror runs are created from CronJob
  template only (`mcp/k8s/nextcloud-mirror-job.yaml`).
- **Storage config**: Switch active S3 target bucket from `ihv-splat-ordingj-e9076de2` to
  `ihv-cenic` in mirror config/docs and local env defaults.

## 2026-01-22

- **Documentation**: Confirm MCP restart CronJob configuration and close the TODO task.
- **Kubernetes**: Add a Qdrant restart CronJob (every 48 hours at 02:00) with scoped RBAC.
- **Kubernetes**: Add resource requests/limits for the Qdrant restart CronJob to satisfy
  Gatekeeper.
- **Kubernetes**: Bump kubectl image tags for restart CronJobs to a valid release.
- **Kubernetes**: Switch restart CronJobs to the official kubectl image registry and align
  resource ratios.
- **Kubernetes**: Call kubectl directly in restart CronJobs (image has no shell).

## 2026-01-21

- **Kubernetes**: Add an MCP restart CronJob (every 48 hours at 02:00) with scoped RBAC.
- **Video ingestion**: Add ASR + keyframe OCR/caption indexing with time-range chunking.
- **Image captions**: Enable optional BLIP-based captioning when dependencies are installed.
- **Splat docs**: Record H4 PLY header validation and note viewer verification guidance.
- **Security**: Tag `fetch` metadata as untrusted and document prompt-injection handling.
- **Security**: Add API key/CIDR access control and optional path prefix scoping.
- **Shell scripts**: Apply shfmt and resolve shellcheck warnings in splat and MCP helper
  scripts.

## 2026-01-20

- **Documentation**: Replace the splat RBAC RoleBinding heredoc example with a file-based
  manifest and apply command.
- **Splat RBAC**: Add gitlab RoleBinding and service-account token Secret manifests, and
  document the file-based Secret example.

## 2026-01-19

- **VS Code terminal**: Override macOS zsh profile/args in workspace settings to avoid the
  failing venv activation wrapper when launching integrated terminals.
- **VS Code terminal**: Run zsh without login args to avoid .zshrc failures killing the
  integrated terminal.
- **Documentation**: Reconcile README script examples and defaults (image indexing line
  continuations, embedding defaults, and `MCP_SSE_PATH` guidance).
- **Documentation**: Remove local MCP/Qdrant run paths and tailor README to Kubernetes-only
  deployment and ingress access.
- **S3 tooling**: Auto-detect the rclone binary (prefer official) in the bucket-root mount
  helper.

## 2026-01-15

- **Splat H4 defaults**: Updated the H4 scene env files to use the gsplat-enabled trainer image
  tag and explicitly enable Gaussian splat PLY exports.
- **Splat trainer**: Prefer `--steps-per-save` over deprecated logging flags to avoid
  `ns-train` argument errors during training.
- **Splat COLMAP runner**: Switched the COLMAP runner image to a CUDA-enabled prebuilt COLMAP
  base image (`colmap/colmap:20231022.10`).
- **Splat image builds**: Use the public ECR AWS CLI image in Kaniko build Jobs to avoid Docker
  Hub pull failures.

## 2026-01-13

- **Documentation**: Added verbose module/class/function docstrings across `mcp/src/ihv/` and
  module-level docstrings across Python entrypoint scripts, plus header comments for key
  shell/Kubernetes/Helm assets, to make the codebase easier to understand and maintain.

## 2026-01-10

- **Code ingestion**: Added support for indexing code repositories
  - New module `mcp/src/ihv/code_extract.py` for extracting Python symbols (functions, classes,
    methods)
  - Extended `mcp/src/ihv/chunking.py` with `CodeSymbolRecord` and `chunk_code_symbols()` for
    code-specific chunking
  - Added `index_code_files()` function in `mcp/src/ihv/indexer.py` to index code files into
    Qdrant
  - New script `mcp/scripts/index_code.py` for command-line code indexing
  - Code chunks include metadata: `language`, `module`, `repo_path`, `line_start`, `line_end`,
    `symbol_name`, `symbol_type`
- **Image ingestion**: Added support for indexing images via OCR and captioning
  - New module `mcp/src/ihv/image_extract.py` for extracting text from images via OCR
    (Tesseract) and optional captioning
  - Extended `mcp/src/ihv/chunking.py` with `ImageTextChunk` and `chunk_images()` for
    image-specific chunking
  - Added `index_images()` function in `mcp/src/ihv/indexer.py` to index images into Qdrant
  - New script `mcp/scripts/index_images.py` for command-line image indexing
  - Image chunks include metadata: `width`, `height`, `format`, `image_url`
  - Optional dependencies documented in `requirements.txt`: `Pillow` and `pytesseract`

## 2026-01-06

- Decide on embeddings: local `BAAI/bge-base-en-v1.5` with 768-dim vectors for the Qdrant
  collection.
- Decide canonical IDs: deterministic UUIDv5 for `doc_id`/`chunk_id`.
- Decide PDF chunking policy: ~900-token chunks with ~150-token overlap.
- Validate local Qdrant workflow and document detached Docker run command.
- Decide Qdrant collection: `ihv_chunks` with Cosine distance.
- Add initial PDF per-page text extraction script (`mcp/scripts/extract_papers.py`).
- Add chunking module + CLI to produce stable, overlap-aware chunks (`mcp/src/ihv/chunking.py`,
  `mcp/scripts/chunk_pages.py`).
- Add local embedding + Qdrant upsert scripts (`mcp/src/ihv/embeddings.py`,
  `mcp/scripts/embed_chunks.py`, `mcp/scripts/upsert_points.py`).
- Update Python dependencies for embeddings/Qdrant client (`requirements.txt`).
- Add incremental indexer to skip unchanged PDFs and delete/re-upsert changed docs
  (`mcp/scripts/index_papers.py`, `mcp/src/ihv/indexer.py`).
- Add MCP server exposing exactly `search` and `fetch` backed by Qdrant
  (`mcp/src/ihv/mcp_server.py`, `mcp/scripts/run_mcp_server.py`).
- Add hybrid retrieval in `search` by combining Qdrant vector hits with a lightweight BM25
  keyword scorer.
- Add optional reranking of top-N `search` candidates (enable with `RERANKING=1`).
- Rewrite README as a concise setup/tutorial for running Qdrant + indexing PDFs + connecting
  the MCP server from ChatGPT.
- Choose Local LAN as the initial deployment target and document the LAN URL shape for ChatGPT
  (`http://<lan-ip>:9291/sse`).
- Add `GET /health` endpoint and an SSE smoke test script (`mcp/scripts/smoke_mcp_sse.py`).
- Add `QDRANT_API_KEY` support across Qdrant clients and provide `mcp/.env.example` for
  deployment configuration.
- Add `doc_type` and `path` metadata to Qdrant payloads for future filtering.
- Add best-effort PDF metadata extraction and propagate `authors`/`year`/`language` into chunk
  payloads.
- Add a single-container Docker image that bundles Qdrant + the MCP server
  (`mcp/Dockerfile.combined`, `mcp/supervisord.conf`).
- Add Kubernetes manifests to run Qdrant as a persistent single-replica StatefulSet
  (`mcp/k8s/qdrant.yaml`) and document in-cluster usage.
- Add an MCP-only container definition (`mcp/Dockerfile`) plus Kubernetes
  Service/Deployment/Ingress manifests for exposing the MCP server in-cluster (`mcp/k8s/*`).
- Document how to create a public HTTPS tunnel for the MCP server via ngrok (plus a small
  helper script).
- Add a macOS LaunchAgent + bootstrap script to auto-start the MCP server and ngrok tunnel on
  login, and fix the ngrok helper invocation.

## 2026-01-08

- Add Ruff configuration (line length 95) and a dev requirements file for Python
  formatting/linting (`pyproject.toml`, `requirements-dev.txt`).
- Add Prettier configuration (print width 95) and npm scripts for formatting non-Python files
  (`.prettierrc.json`, `.prettierignore`, `package.json`).
- Align common Python linters with 95-char lines via `setup.cfg` (flake8/pycodestyle).
- Harden MCP SSE reliability behind HAProxy ingress by setting long server/tunnel timeouts
  (`mcp/k8s/ingress.yaml`).
- Add configurable Qdrant client timeouts via `QDRANT_TIMEOUT_SECONDS` (deployment env + client
  initialization) to fail fast on stalled requests (`mcp/k8s/mcp.yaml`,
  `mcp/src/ihv/mcp_server.py`).
- Add a GPU compatibility smoke-test Job for the splat trainer image and document Nerfstudio
  input/output expectations (`splat/k8s/jobs/gpu-smoke.job.yaml`,
  `splat/scripts/submit_gpu_smoke.sh`, `splat/README.md`).
- Add optional GitHub Actions workflow to build and push splat images on `splat-*` tags
  (`.github/workflows/splat-images.yml`).
- Add a template for Kubernetes registry imagePullSecrets for private registries
  (`splat/k8s/secrets/image-pull-secret.yaml.example`).
- Add a minimal kustomize base + example per-scene overlay for Argo workflow submissions
  (`splat/k8s/kustomization.yaml`, `splat/k8s/overlays/example-scene/*`).
- Add an optional Helm chart that installs an Argo GPU semaphore ConfigMap and a reusable
  `WorkflowTemplate` for the splat pipeline (`splat/helm/splat-argo/*`).
- Add a simple JSON scene-manifest format and a helper to submit per-scene Jobs from that
  manifest (`splat/scenes/example-scene.json`,
  `splat/scripts/python/submit_scene_manifest.py`).
- Record key software versions and run parameters into `/work/logs/versions.json` (COLMAP +
  trainer) and into trainer outputs under `/work/out/nerfstudio/metadata/versions.json`
  (`splat/images/colmap-runner/run_colmap.sh`, `splat/images/splat-trainer/run_train.sh`).
- Add optional separate S3 upload Job support in the manual submission script, and template the
  upload manifest (`splat/scripts/submit_scene.sh`, `splat/k8s/jobs/upload.job.yaml`,
  `splat/k8s/jobs/train-3dgs.job.yaml`).
