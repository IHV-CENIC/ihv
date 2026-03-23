<!-- working-on: testing the splat stack -->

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

## Current status

- [x] Run the H4 sample splat pipeline and verify Gaussian splat PLY export.
- [x] Confirm PLYs open correctly and document any block-specific fixes.

- COLMAP runner rebuilt with EGL/GL deps + headless OpenGL envs; canonical pullable tag:
  `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/colmap-runner:20260317-colmapfix2`
- COLMAP job template now mounts `colmap-config-threads` and sets
  `COLMAP_CONFIG_PATH=/work/config/colmap.yaml` by default.
- Build context available via GitLab repo (`https://gitlab.nrp-nautilus.io/ihv-cenic/ihv.git`)
  for in-cluster Kaniko builds.

Helper: use `./splat/scripts/check_job.sh <job> <ns>` for quick status/log tails.

## Priority Tasks

- [/] testing the splat stack:
  - [ ] run a fresh CUDA-enabled COLMAP job
    - copy images jpgs from
      s3:ihv-cenic/IHV_UPLOAD/\_sorted_data/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/ to
      local scratch for processing
    - [ ] use spatial and exhaustive matching
    - [ ] when finished, copy inputs/outputs to
          s3:ihv-cenic/\_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/
  - [ ] run splat job on those outputs (copy to pod local scratch); verify it completes
        successfully and outputs to
        s3:ihv-cenic/\_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/; verify logs for
        COLMAP version, matching type, GPU usage, etc.

- [/] confirm updated colmap job works with CUDA COLMAP image (unordered + exhaustive)
  - [x] increase COLMAP thread counts for unordered preset (sift/match threads = 8)
  - [x] add EGL/GL dependencies to colmap-runner for headless OpenGL
  - [x] rebuild colmap-runner via in-cluster Kaniko using GitLab repo
        (`gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:20260119-134614`)
  - [x] wire colmap-config-threads ConfigMap + COLMAP_CONFIG_PATH into colmap-sfm.job.yaml to
        avoid manual patching
  - [x] add COLMAP image/version log markers and optional verify_run image check
  - [ ] run a colmap-sfm job with unordered+exhaustive + GPU and verify logs with
        VERIFY_COLMAP_MATCHING=exhaustive, VERIFY_COLMAP_GPU=1, VERIFY_COLMAP_IMAGE=TAG_VALUE
    - attempted runs `20260316-174646` and `20260316-175132` submitted cleanly but hit
      `ImagePullBackOff` with `insufficient_scope` pulling
      `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:*`; default scene
      configs were temporarily switched to `ordingj/ihv-splat`, but the canonical target is
      `ihv-cenic/ihv`; canonical rebuild `build-colmap-20260316-205637` failed because
      `splat/images/colmap-runner/Dockerfile` still copied the moved extractor from the stale
      path `scripts/extract_video_frames.py` instead of
      `scripts/python/extract_video_frames.py` - rerun `build-colmap-20260316-212754` from the
      uploaded S3 build context proved the Dockerfile fix works, but the final `skopeo` push
      still fails with `401                   insufficient_scope` on
      `repository:ihv-cenic/ihv/colmap-runner:pull,push` - follow-up probe
      `registry-push-probe` showed the same push denial even with `gitlab-registry-push`
      rebuilt from `gitlab-git-credentials`; rerun `build-colmap-20260316-224511` with the
      `ihv-cenic` password-backed registry secret published
      `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/colmap-runner:20260317-colmapfix2`, and a
      fresh pull test completed successfully - rerun `20260317-ptest1` proved the earlier
      `No images found` failure is gone, but the next blocker is
      `/opt/splat/bin/run_colmap.sh: line 479: rsync: command not found` during the
      local-scratch copy step; rerun `20260317-ptest3` with
      `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/colmap-runner:20260317-colmapfix4` fixed
      the staging order and got through S3 download -> PVC staging -> local scratch copy.
      Follow-up validation found `0` in-container `ffmpeg` decode failures across all `202`
      JPGs, and reduced `colmap feature_extractor` runs succeeded for both the `9` `1920x1080`
      JPGs and a `9`-image `5280x3956` control subset, so that low-resolution tail is not the
      trigger by itself. The runner now preflight-validates images and moves unreadable files
      aside before COLMAP. Rerun `20260318-ptest4` exposed a validator bug where `ffmpeg`
      consumed stdin inside the `find -print0` loop and truncated a later filename during the
      quarantine `mv`; rebuilt image
      `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/colmap-runner:20260318-colmapfix6` added
      `-nostdin`, and rerun `20260318-ptest5` completed the full P-block COLMAP stage
      successfully and uploaded artifacts to
      `s3://ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260318-ptest5/`.
- [ ] confirm trainer job works on this colmap run's outputs and its generated files are output
      to S3
  - Trainer retries against `20260318-ptest5` exposed two trainer-side issues after COLMAP had
    already succeeded: the trainer reused a shared dataset directory and symlinked
    `${NS_DATASET_DIR}/images` back to the source inputs before `ns-process-data`, which wrote
    generated `frame_*.JPG` files into `/work/input/20260318-ptest5/images` and polluted later
    retries; then, after moving to a run-scoped dataset dir, the trainer still chose
    `sparse/0`, which is only the 9-image subset for this run. The current fixes are checked in
    under [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
    and [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml), and rebuilt
    into `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/splat-trainer:20260319-trainfix2`.
    Operationally, `/work/input/20260318-ptest5/images` was remapped to a clean 193-image set
    derived from the primary sparse model while the polluted directory was preserved under
    `/work/input/20260318-ptest5/images_polluted_backup`.
- [ ] verify that jobs transfer files from s3 to fast block storage for processing and don't
      process directly in s3; verify that successful uploads back to s3 happen at the end of
      each job

- [x] Rebuild/push the colmap-runner image so the new copy behavior takes effect.
      (`gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260119-212300`)
- [/] Rebuild/push the splat-trainer image so it reads from the new colmap/ location. - Done:
  build-train-20260119-215351 - New tag:
  gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260119-212300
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
