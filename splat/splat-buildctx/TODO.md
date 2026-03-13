# TODO — Gaussian Splatting on Nautilus (COLMAP → 3DGS)

**_DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH_**

keep all splat-specific files organized under the splat/ subfolder

This doc only tracks remaining work. Completed milestones are recorded in CHANGELOG.md.

## Priority Tasks

- [ ] mount S3 volume on local machine for easy file transfer (input images/video and
      exports/output)
- [ ] build/push pipeline images in-cluster (Kaniko) to avoid local builds
- [ ] update data folder hierarchy to add source, i.e. splat/data/BLOCKS/H4/2026-1-7/mini/;
      support ability to run stack on individual sources, or combine any/all sources under a
      particular block/date; update scene manifest format accordingly; sources at the moment
      will be 'm3m', 'mini', or '360'
- [ ] add support for video inputs (extract frames, run COLMAP on frames, etc)

## Container images

- [ ] COLMAP runner: include required libs (e.g., CUDA) for COLMAP features/plugins
- [ ] Trainer: save checkpoints periodically
- [ ] Trainer: export final artifacts to /work/out (beyond Nerfstudio defaults, if desired)

## Kubernetes manifests

- [ ] Storage: document recommended sizes per scene
- [ ] COLMAP Job: add node affinity if beneficial (region/locality)
- [ ] Trainer Job: add tolerations/affinity only if required

## 6) Performance work

- [ ] Add sequential vs exhaustive matching switch
- [ ] Add image downscale option for SfM
- [ ] Add optional “skip SfM if outputs already exist” logic (include -force re-run override)
- [ ] Profile I/O:
  - [ ] time S3 download/upload
  - [ ] time COLMAP phases
  - [ ] time training phases
- [ ] Tune default requests/limits based on typical scene sizes

## 7) Reliability & ops

- [ ] Add checkpointing strategy:
  - [ ] COLMAP partial outputs
  - [ ] training periodic checkpoints
- [ ] Add retry strategy:
  - [ ] safe retries for upload/transient failures
  - [ ] avoid rerunning COLMAP if not needed
- [x] Add log collection structure under /work/logs
- [x] Add “debug job” manifest that mounts PVC for inspection

## 8) Documentation

- [ ] Fill in README install/use sections with exact commands
- [ ] Add “common issues” section (OOM, no GPU, bad matches, slow S3)
- [ ] Add example scene manifest and example run

## 9) (Optional) Workflow engine

- [x] Evaluate whether Argo Workflows is available/allowed in your namespace
- [ ] If yes:
  - [x] Implement an Argo workflow DAG for the two stages
  - [ ] Add artifact tracking
  - [x] Add step-level retries
