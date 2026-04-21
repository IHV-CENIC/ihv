# tmp Scratch Inventory

`tmp/` is the repo's scratch workspace for reusable one-off scripts, notebook staging
directories, generated build contexts, and dated debug artifacts. Most entries stay ignored on
purpose. This file documents the checked-in items that are still intentionally used plus the
top-level helpers worth reusing.

## Actively Used Inputs And Reports

- [analyze_drone_schedule_inputs.py](analyze_drone_schedule_inputs.py): refreshes the drone and
  i360 planning inputs referenced by
  [../GIS/Field Capture Schedule.md](../GIS/Field%20Capture%20Schedule.md).
- [IHV_doc.kml](IHV_doc.kml): KML source consumed by the drone-schedule analysis helper.
- [drone_schedule_inputs.json](drone_schedule_inputs.json): cached planning output refreshed by
  the helper above.
- [metadata_dumps](metadata_dumps): checked-in embedded metadata and ffprobe dumps used by
  [../scripts/ihv_sorter/build_i360_embedded_table.py](../scripts/ihv_sorter/build_i360_embedded_table.py)
  and the field-planning notes.
- [SORTED-i360-25-2026-03-06.txt](SORTED-i360-25-2026-03-06.txt) and
  [SORTED-interval-check.txt](SORTED-interval-check.txt): current i360 calibration reports read
  by the planning helper.
- [pvc_stage](pvc_stage), [pvc_export](pvc_export), and
  [notebook_scratch_export](notebook_scratch_export): notebook staging directories documented
  in [../notebooks/README.md](../notebooks/README.md).

## Reusable Operator Helpers

- [prepare_colmap_buildctx.sh](prepare_colmap_buildctx.sh): assemble a minimal COLMAP build
  context tarball under `tmp/`.
- [upload_splat_buildctx.sh](upload_splat_buildctx.sh): archive the current `splat/` tree and
  upload it with the checked-in build-context Job.

> **Promoted helpers** (no longer in `tmp/`):
>
> - `retry_k8s_job.py` → [`scripts/retry_k8s_job.py`](../scripts/retry_k8s_job.py)
> - `check_registry_access.py` →
>   [`scripts/dev/check_registry_access.py`](../scripts/dev/check_registry_access.py)

## Keep As Scratch

- [kaniko-build-nerfstudio-jupyterhub.yaml](kaniko-build-nerfstudio-jupyterhub.yaml): legacy
  placeholder pod used during initial development. Superseded by the canonical
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](../notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  Job; do not use this file directly.
- `watch_colmap.sh`: polling loop that tails a job's status and logs on an interval.
  Functionally superseded by `scripts/check_job.sh --wait`; kept here as scratch only.
- `check_h4_prefix.sh`, `check_h4_sources.sh`, `check_h4_status.sh`: one-off incident scripts
  for inspecting a specific H4-block S3 prefix and job set. Hardcoded paths and job names; not
  intended for reuse.
- `manual_trainer_check.sh`, `monitor_trainer_build.sh`, `retry_trainer.sh`: incident-specific
  trainer debug stubs. Hardcoded job names and paths; not intended for reuse.
- `probe_registry_v2.py`: one-off script for probing the container registry API directly.
  Superseded by `scripts/dev/check_registry_access.py` for ongoing use.
- `run_train_rerun_230752.sh`, `run_changed_coverage_apr13.sh`: dated run helpers tied to
  specific training sessions; kept for incident reference only.
- `sort_unsorted_configmap_patch.json`: a `kubectl patch` payload that embeds a full copy of
  `sort_unsorted_media_by_block.py` for a specific configmap update. Not the canonical script
  source — see `scripts/ihv_sorter/sort_unsorted_media_by_block.py` instead.
- `bin/`: local `kubectl` and `kubectl-oidc-login` binaries for developer workstations.
  Gitignored; do not commit these.
- Dated build-context archives and extracted directories such as `colmap-buildctx*`,
  `splat*-buildctx*`, `colmap-s3ctx-*`, and `splat-colmap-buildctx/` are generated debugging
  artifacts. Rebuild them instead of treating them as canonical inputs.
- Dated debug manifests and logs such as `*-debug*.yaml`, `scene-runner-*.log`, `sort_*.log`,
  `*_status.txt`, and `last_sort_unsorted_rerun_job.txt` are incident records, not reusable
  tooling.
- System and local test artifacts such as `.DS_Store`, `__pycache__/`, and
  `terminal_write_test*.txt` can be removed whenever they are no longer useful locally.

## Promotion Guidance

- Keep a helper in `tmp/` while it is tied to a single incident or operator workflow.
- Promote it into `scripts/` or `splat/scripts/` once it is reused across multiple tasks or
  referenced outside scratch-focused docs.
- `Iron-Horse.qgs` has been promoted to
  [`GIS/qgis/Iron-Horse.qgs`](../GIS/qgis/Iron-Horse.qgs).
- The current candidate for later promotion is
  [analyze_drone_schedule_inputs.py](analyze_drone_schedule_inputs.py), once the GIS planning
  workflow stops depending on hand-curated calibration inputs in nearby scratch files.
