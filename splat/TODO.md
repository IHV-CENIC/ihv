# TODO — Gaussian Splatting on Nautilus (COLMAP → 3DGS)

**_DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH_**

keep all splat-specific files organized under the splat/ subfolder

This doc only tracks remaining work. Completed milestones are recorded in CHANGELOG.md.

## Current status (2026-01-09)

- S3 build context tarball uploaded:
  - `s3://ihv-splat-ordingj-e9076de2/buildctx/splat-buildctx-20260109-100327.tgz`
  - (Used for Kaniko build context to avoid in-cluster `git clone` auth friction.)
- Trainer image build submitted (Kaniko in-cluster, background):
  - First attempt OOMKilled (Kaniko at 8Gi): `build-train-20260109-102853`
  - Re-submitted with higher memory (Kaniko at 16Gi), but push failed (`RESUMABLE_BLOB_UPLOAD_INVALID`): `build-train-20260109-104055`
  - Re-submitted again with push retries enabled (`--push-retry=10`):
    - Job: `build-train-20260109-105619`
    - Image tag: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260109-105619`
- Switched push strategy to “Kaniko tarball + skopeo push” to avoid Kaniko push stalls; build job submitted:
  - Job: `build-train-20260109-113416`
  - Image tag: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260109-113416`
- Trainer image push confirmed working:
  - Image tag: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260109-120455`
- COLMAP image build submitted (same skopeo-based push flow):
  - Job: `build-colmap-20260109-125603`
  - Image tag: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260109-120455`
- COLMAP image push confirmed working:
  - Image tag: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260109-120455`
- H4 server-side run submitted:
  - Scene runner job: `scene-runner-h4-2026-01-07-20260109-231803`
  - COLMAP job is running: `colmap-sfm-h4-2026-01-07-20260109-231803`
  - S3 output prefix (from runner env): `s3://ihv-splat-ordingj-e9076de2/BLOCKS/H4/2026-1-7/splat/20260109-232136/`
- Helper: use `./splat/scripts/check_job.sh <job> <ns>` for a quick status/log tail without polling.

## Priority Tasks

- [x] mount S3 volume on local machine for easy file transfer (input images/video and exports/output)
- [x] build/push pipeline images in-cluster (Kaniko) to avoid local builds
- [x] update data folder hierarchy to add source, i.e. splat/data/BLOCKS/H4/2026-1-7/mini/; support ability to run stack on individual sources, or combine any/all sources under a particular block/date; update scene manifest format accordingly; sources at the moment will be 'm3m', 'mini', or '360'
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
