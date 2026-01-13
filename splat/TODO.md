<!-- working-on: (none) -->

# TODO — Gaussian Splatting on Nautilus (COLMAP → 3DGS)

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS (<50 LINES) TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

keep all splat-specific files organized under the splat/ subfolder

This doc only tracks remaining work. Completed milestones are recorded in CHANGELOG.md.

## Current status (2026-01-13)

- Trainer patch image now compiles `gsplat` with CUDA extensions during build (fixes
  `CameraModelType`/`_C` load failures in `splatfacto`).
- Build context tarball is standardized as:
  - `s3://ihv-splat-ordingj-e9076de2/buildctx/splat-buildctx-latest.tgz`
- New trainer tag intended for H4 rerun:
  - `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260113-0000-gsplat9`
- In-cluster build job:
  - `build-train-20260113-020327` (namespace `ordingj`)
  - Kaniko build finished successfully; skopeo push is still in progress and may appear
    stalled.

Helper: use `./splat/scripts/check_job.sh <job> <ns>` for a quick status/log tail without
polling.

## Priority Tasks

- [x] mount S3 volume on local machine for easy file transfer (input images/video and
      exports/output)
- [x] build/push pipeline images in-cluster (Kaniko) to avoid local builds
- [x] update data folder hierarchy to add source, i.e. splat/data/BLOCKS/H4/2026-1-7/mini/;
      support ability to run stack on individual sources, or combine any/all sources under a
      particular block/date; update scene manifest format accordingly; sources at the moment
      will be 'm3m', 'mini', or '360'
- [x] add support for video inputs (extract frames, run COLMAP on frames, etc)

## Container images

- [x] COLMAP runner: include required libs (e.g., CUDA) for COLMAP features/plugins
- [x] Trainer: save checkpoints periodically
- [x] Trainer: export final artifacts to /work/out (beyond Nerfstudio defaults, if desired)

## Kubernetes manifests

- [x] Storage: document recommended sizes per scene
- [x] COLMAP Job: add node affinity if beneficial (region/locality)
- [x] Trainer Job: add tolerations/affinity only if required

## 6) Performance work

- [x] Add sequential vs exhaustive matching switch
- [x] Add image downscale option for SfM
- [x] Add optional “skip SfM if outputs already exist” logic (include -force re-run override)
- [x] Profile I/O:
  - [x] time S3 download/upload
  - [x] time COLMAP phases
  - [x] time training phases
- [x] Tune default requests/limits based on typical scene sizes

## 7) Reliability & ops

- [x] Add checkpointing strategy:
  - [x] COLMAP partial outputs
  - [x] training periodic checkpoints
- [x] Add retry strategy:
  - [x] safe retries for upload/transient failures
  - [x] avoid rerunning COLMAP if not needed
- [x] Add log collection structure under /work/logs
- [x] Add “debug job” manifest that mounts PVC for inspection

## 8) Documentation

- [x] Fill in README install/use sections with exact commands
- [x] Add “common issues” section (OOM, no GPU, bad matches, slow S3)
- [x] Add example scene manifest and example run

## 9) (Optional) Workflow engine

- [x] Evaluate whether Argo Workflows is available/allowed in your namespace
- [x] If yes:
  - [x] Implement an Argo workflow DAG for the two stages
  - [x] Add artifact tracking
  - [x] Add step-level retries
