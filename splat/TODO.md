<!-- working-on: confirm updated colmap job works with CUDA COLMAP image (unordered + exhaustive) -->

# TODO — Gaussian Splatting on Nautilus (COLMAP → 3DGS)

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*RUN LONG SCRIPTS IN BACKGROUND\*\***

\***\*DON'T BE LAZY!\*\***

keep all splat-specific files organized under the splat/ subfolder

This doc only tracks remaining work. Completed milestones are recorded in CHANGELOG.md.

## Current status (2026-01-19)

- COLMAP runner rebuilt with EGL/GL deps + headless OpenGL envs; new tag:
  `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:20260119-212300`
- COLMAP job template now mounts `colmap-config-threads` and sets
  `COLMAP_CONFIG_PATH=/work/config/colmap.yaml` by default.
- Build context available via GitLab repo (`https://gitlab.nrp-nautilus.io/ihv-cenic/ihv.git`)
  for in-cluster Kaniko builds.

Helper: use `./splat/scripts/check_job.sh <job> <ns>` for quick status/log tails.

## Priority Tasks

- [/] confirm updated colmap job works with CUDA COLMAP image (unordered + exhaustive)
  - [x] increase COLMAP thread counts for unordered preset (sift/match threads = 8)
  - [x] add EGL/GL dependencies to colmap-runner for headless OpenGL
  - [x] rebuild colmap-runner via in-cluster Kaniko using GitLab repo
        (`gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:20260119-134614`)
  - [x] wire colmap-config-threads ConfigMap + COLMAP_CONFIG_PATH into colmap-sfm.job.yaml to
        avoid manual patching
  - [x] add COLMAP image/version log markers and optional verify_run image check
  - [ ] run a colmap-sfm job with unordered+exhaustive + GPU and verify logs with
        VERIFY_COLMAP_MATCHING=exhaustive, VERIFY_COLMAP_GPU=1, VERIFY_COLMAP_IMAGE=<tag>
  - Later: address TODO in splat/scripts/storage/blocks_prefixes.py (prefer ihv/blocks paths);
    unrelated to COLMAP CUDA verification.
- [ ] confirm trainer job works on this colmap run's outputs and its generated files are output
      to S3
- [ ] verify that jobs transfer files from s3 to fast block storage for processing and don't
      process directly in s3; verify that successful uploads back to s3 happen at the end of
      each job

- [x] Rebuild/push the colmap-runner image so the new copy behavior takes effect.
      (`gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:20260119-212300`)
- [/] Rebuild/push the splat-trainer image so it reads from the new colmap/ location. - Done:
  build-train-20260119-215351 - New tag:
  gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/splat-trainer:20260119-212300
- [x] Update your scene envs/templates to point at the new image tags; optionally set
      COLMAP_OUTPUT_DIR if you want a non-default path.

- [ ] update splat/README.md with exact, detailed commands for install/use; prune outdated
      info; add 'quick start' section with summary of commands to run end-to-end pipeline

- [x] mount S3 volume on local machine for easy file transfer (input images/video and
      exports/output)
- [x] build/push pipeline images in-cluster (Kaniko) to avoid local builds
- [x] update data folder hierarchy to add source, i.e. splat/data/BLOCKS/H4/2026-1-7/mini/;
      support ability to run stack on individual sources, or combine any/all sources under a
      particular block/date; update scene manifest format accordingly; sources at the moment
      will be 'm3m', 'mini', or '360'
- [x] add support for video inputs (extract frames, run COLMAP on frames, etc)

- [ ] fully-automated stack:
  - [ ] root s3 storage mounted on local machine (macOS) so all files accessible locally
  - [ ] launchagent script that mirrors a local folder (~/Documents/\_data/) to the s3 bucket;
        if there are new scenes, it triggers the colmap-splat pipeline for those scenes
        automatically
  - [ ] notification (email) when pipeline completes (success/failure)

- [ ] alternate colmap runner with GLOMAP instead of COLMAP
      (<https://github.com/colmap/glomap>)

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
