<!-- working-on: verify the H4 trainer rerun starts with the rebuilt trainer image and completes on the existing run id -->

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

- COLMAP runner rebuilt with EGL/GL deps + headless OpenGL envs; canonical pullable tag:
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix2`
- COLMAP job template now mounts `colmap-config-threads` and sets
  `COLMAP_CONFIG_PATH=/work/config/colmap.yaml` by default.
- Build context available via GitLab repo (`https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git`)
  for in-cluster Kaniko builds.
- H4 scene defaults now point at
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260417-rebuild4`, and the
  train-only rerun for `20260416-205244` has been recreated with that tag.

Helper: use `./splat/scripts/check_job.sh <job> <ns>` for quick status/log tails.

## Priority Tasks

- [/] Split modules >500 lines; Identify all opportunities to simplify/refactor/remove
  redundant/overlapping functions across the codebase (include tests and dev tools/scripts) to
  reduce complexity and improve maintainability; update callsites to the new simplified flow
  and remove the old code, including any related tests, without creating/preserving
  fallbacks/shims/aliases/wrappers for removed/consolidated functions; small refactors have
  largely been exhausted, and existing ones are likely due to complexity boundaries; focus on
  larger refactors that may touch multiple files/modules; include css, tests and dev
  tools/scripts; prioritize larger refactors that touch multiple files/modules for maximum
  impact; consider complexity implications when deciding whether to inline small helpers, try
  to combine related ones, or split large ones; ensure that all refactors are well-tested and
  that the test suite remains comprehensive and robust throughout the process; update
  documentation to reflect the new code structure and any changes in functionality or usage
  patterns; this is a major effort that may require multiple passes and careful attention to
  detail to ensure a clean, modern codebase without legacy artifacts.
  - [/] code quality audit - goal is to ensure there are no
    legacy/compatibility/migration/fallback shims/surfaces in the codebase and everything is
    aligned directly; update stale references to proper locations and cleanup deprecated code;
    if there is any legacy/compatibility code that cannot be removed immediately, clearly mark
    it as such and document the plan for its removal; if there are any references to
    legacy/compatibility code in documentation, update it to reflect the current state and
    remove any mentions of legacy/compatibility code; ensure that all documentation is
    up-to-date and accurately reflects the current implementation; tests that rely on
    legacy/compatibility code should be updated to use the modern implementation, and any tests
    that are no longer relevant due to the removal of legacy/compatibility code should be
    removed; this audit should be thorough and systematic, covering all code, documentation,
    and tests to ensure that there are no lingering references to legacy/compatibility code and
    that the project is fully aligned with the modern implementation.
  - [/] redundant/overlapping functions across the codebase; update callsites to the new
    simplified flows and remove the old code, including any related tests, without
    creating/preserving fallbacks/shims/aliases/wrappers for removed/consolidated code;
    identify all opportunities to simplify/refactor/remove redundant/overlapping functions
    across the codebase if they reduce complexity and improve maintainability especially in
    areas that have grown organically without refactoring; update callsites to the new
    simplified flow and remove the old code, including any related tests, without
    creating/preserving fallbacks or shims for removed/consolidated functions; prioritize
    larger refactors that touch multiple files/modules for maximum impact; consider complexity
    implications when deciding whether to inline small helpers, try to combine related ones, or
    split large ones; ensure that all refactors are well-tested and that the test suite remains
    comprehensive and robust throughout the process; update documentation to reflect the new
    code structure and any changes in functionality or usage patterns; this is a major effort
    that may require multiple passes and careful attention to detail to ensure a clean, modern
    codebase without legacy artifacts; this will be a long and ongoing effort, but it is
    essential for improving the maintainability and quality of the project; do not rush this
    process, take the time to thoroughly review and test each refactor to ensure that it is
    successful and does not introduce new issues; don't skip refactors just because they are
    large or touch multiple modules - these are often the most valuable opportunities for
    improvement, so approach them methodically and with a focus on quality and maintainability.

- [x] validate the Nerfstudio cache after preprocessing so a partially written `images_4` tree
      fails before `ns-train` - Added a post-process dataset completeness check so partial
      `images*` caches now fail fast, clear the incomplete tree, and surface the missing frame
      details before training starts.

- [x] stop treating the trainer image as a one-shot full rebuild and split it into a cached
      base plus a thin repo-specific layer
  - [x] split the Dockerfile, add the base image path
  - [x] wire the build script to build base first and trainer second
    - Deferred: the 3dgrut subtree still has a large number of unrelated TODO/FIXME
      placeholders; they do not affect the trainer-image split and should be handled in a
      separate cleanup pass.
  - Verified on 2026-04-02: the in-cluster Kaniko path published
    `splat-trainer-base:20260402-trainer-cache` and `splat-trainer:20260402-trainer-cache`, and
    a pull-test job using `gitlab-git-ihv-cenic` printed `pull ok`.
    - [x] Create a reusable trainer base image that installs the expensive, rarely changing
          pieces once: CUDA base, Torch/Torchvision, Nerfstudio, and the exact NumPy/OpenCV
          pins that we already know are compatible. The current trainer Dockerfile is doing
          that work inline in Dockerfile:55, which is why every rebuild is expensive.
    - [x] Keep the final trainer image thin. It should mostly copy in the repo-specific runtime
          script and any small config files, then run the import sanity check. That way
          source-only changes do not force a full dependency reinstall.
    - [x] Make the build context minimal and stable. For trainer builds, continue using the S3
          tarball path, but keep it limited to the trainer Dockerfile and run_train.sh unless a
          new file is actually required. That keeps Kaniko from invalidating cache on unrelated
          repo churn.
    - [x] Use a pinned base image tag in the trainer build. Instead of rebuilding all
          dependency layers every time, publish something like a dated splat-trainer-base tag
          image first, then have the thin trainer image use that as its base. That is where the
          real speedup comes from.
    - [x] Keep the longer job deadline as a safety net, not the solution. The current build job
          deadline in build-train-image.job.yaml:1 can stay higher, but the goal is to get the
          actual rebuild under it by reducing dependency work, not by waiting longer.

- [x] testing the splat stack:
  - [x] keep `/workspace/image.tar` on a dedicated optional PVC-backed `image-tar` volume for
        in-cluster image builds via `IMAGE_TAR_PVC_NAME`, so large tarball writes no longer
        depend on the build pod's local `emptyDir` while the existing skopeo and relay flows
        keep the same path
  - [x] align checked-in splat scene/storage defaults and README examples with the active
        `ihv-cenic` bucket so fresh validation renders target the documented P-block S3 paths
  - [x] add a reusable in-cluster image-tar relay recovery path for stalled `skopeo-push`
        builds via `splat/scripts/push_image_from_pod.sh` plus the companion relay Job/RBAC
        manifests, so completed `/workspace/image.tar` artifacts can be re-pushed without
        routing the payload through the operator laptop
  - [x] align the server-side scene runner's embedded COLMAP/trainer memory limits with the
        policy-safe `19660Mi` value so `submit_scene.sh --server` stops emitting the Gatekeeper
        1.2 ratio warning
  - [x] trim the COLMAP job memory limit by 1 Mi so fresh submissions stop emitting the
        Gatekeeper 1.2 ratio warning at apply time
  - [x] add S3 sync include filters so the P-block validation scene downloads only COLMAP-ready
        RGB images instead of the full mixed M3M prefix - Fresh validation reruns
        `20260326-ptest7` and `20260326-ptest8` confirmed the checked-in scene config reaches
        the cluster, but they still ran the old
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260318-colmapfix6`
        image, so the new sync-filter logic in `splat/images/colmap-runner/run_colmap.sh` will
        not take effect until that image is rebuilt and published.
  - [x] run a fresh CUDA-enabled COLMAP job
    - copy images jpgs from
      s3:ihv-cenic/IHV_UPLOAD/\_sorted_data/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/ to
      local scratch for processing
    - [x] use unordered preset + exhaustive matching with CUDA COLMAP and confirm the live logs
          keep GPU SIFT enabled
    - [x] when finished, copy inputs/outputs to
          s3:ihv-cenic/\_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/
    - Verified rerun `20260327-ptest10` used image
      `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260326-colmapfix8`,
      processed `202` RGB images from local scratch, logged
      `Running COLMAP exhaustive matching`, kept GPU SIFT enabled
      (`NVIDIA device detected; keeping SiftExtraction/SiftMatching GPU flags`), uploaded
      outputs to
      `s3://ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260327-ptest10/`,
      and emitted no `download:` lines for `.TIF`, `.MP4`, `.SRT`, `.MRK`, `.nav`, `.bin`,
      `.obs`, or `.trinf` objects.
  - [/] run splat job on those outputs (copy to pod local scratch); verify it completes
    successfully and outputs to
    s3:ihv-cenic/\_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/; verify logs for COLMAP
    version, matching type, GPU usage, etc. - Root cause found: retry runs were reusing a
    polluted staged image directory, so COLMAP scanned stale TIF/MP4/SRT files alongside the
    intended JPGs. `s3_sync_down` now clears the staging directory before each sync, and a
    regression test covers the cleanup behavior. - Fresh replay launched with RUN_ID
    `20260403-230752`. - Live cluster check on 2026-04-07 found no `scene-runner`,
    `colmap-sfm`, or `train-3dgs` Jobs for this run in `ihv-cenic`, so the replay is not
    currently active. - Current pod `train-rerun-fast-chase-230752` is `Running` with
    `sleep infinity`, so it is idle and not producing training progress logs until it is exec'd
    into. - `train-manual-230752` is now `Failed` with `DeadlineExceeded` and exit code `137`;
    the pod lived for about 6 hours before Kubernetes killed it at the deadline. -
    Investigation on 2026-04-07 showed the current replay is hitting a false validation
    failure: `ns-process-data` completed with 974 source images and 193 COLMAP-matched frames,
    and the generated Nerfstudio cache matches `transforms.json`. The failure comes from
    `validation_output="$(validate_nerfstudio_dataset ... 2>&1)"` capturing shell xtrace
    output, so the non-empty trace text is treated as an error even when validation succeeds. -
    Patched `splat/images/splat-trainer/run_train.sh` to disable xtrace around the validation
    capture; the live pod was relaunched and is now advancing into training again. - Rebuilt
    the Nerfstudio cache in-pod from the cleaned source images; `images_2`, `images_4`, and
    `images_8` now each contain 193 frames, and `validate_nerfstudio_dataset` passes. - The
    trainer now prints a failure summary plus recent log tails from `${WORK_DIR:-/work}/logs`
    when `ns-process-data`, `ns-train`, or `TRAIN_CMD` fails, so the next replay should surface
    the blocker directly. - Fresh train-only rerun submitted for `20260403-230752`; the pod got
    through the scratch copy and then failed inside `ns-train` while loading the cached 4x
    images, with
    `FileNotFoundError: /work/train/20260403-230752/nerfstudio/images_4/frame_00006.JPG`.
    - [x] confirm updated colmap job works with CUDA COLMAP image (unordered + exhaustive)
      - [x] increase COLMAP thread counts for unordered preset (sift/match threads = 8)
      - [x] add EGL/GL dependencies to colmap-runner for headless OpenGL
      - [x] rebuild colmap-runner via in-cluster Kaniko using GitLab repo
            (`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv-splat/colmap-runner:20260119-134614`)
      - [x] wire colmap-config-threads ConfigMap + COLMAP_CONFIG_PATH into colmap-sfm.job.yaml
            to avoid manual patching
      - [x] add COLMAP image/version log markers and optional verify_run image check
      - [x] run a colmap-sfm job with unordered+exhaustive + GPU and verify logs with
            VERIFY_COLMAP_MATCHING=exhaustive, VERIFY_COLMAP_GPU=1,
            VERIFY_COLMAP_IMAGE=TAG_VALUE
      - [x] rebuild/publish the COLMAP runner with the new S3 sync-filter support, then rerun
            the P-block validation so the live logs show only RGB JPG/PNG inputs being synced -
            build job `build-colmap-20260326-162425` failed twice while Kaniko unpacked the
            Docker Hub base image `colmap/colmap:20231022.10` with
            `stream ID ... INTERNAL_ERROR`; the checked-in build jobs now use `mirror.gcr.io`
            plus Kaniko image-download retries; rerun `build-colmap-20260326-165855` completed
            and published
            `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260326-colmapfix8`
      - attempted runs `20260316-174646` and `20260316-175132` submitted cleanly but hit
        `ImagePullBackOff` with `insufficient_scope` pulling
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv-splat/colmap-runner:*`; default scene
        configs were temporarily switched to `ordingj/ihv-splat`, but the canonical target is
        `ihv-cenic1/ihv`; canonical rebuild `build-colmap-20260316-205637` failed because
        `splat/images/colmap-runner/Dockerfile` still copied the moved extractor from the stale
        path `scripts/extract_video_frames.py` instead of
        `scripts/python/extract_video_frames.py` - rerun `build-colmap-20260316-212754` from
        the uploaded S3 build context proved the Dockerfile fix works, but the final `skopeo`
        push still fails with `401                   insufficient_scope` on
        `repository:ihv-cenic1/ihv/colmap-runner:pull,push` - follow-up probe
        `registry-push-probe` showed the same push denial even with `gitlab-git-ihv-cenic`
        rebuilt from `gitlab-git-ihv-cenic`; rerun `build-colmap-20260316-224511` with the
        `ihv-cenic` password-backed registry secret published
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix2`, and
        a fresh pull test completed successfully - rerun `20260317-ptest1` proved the earlier
        `No images found` failure is gone, but the next blocker is
        `/opt/splat/bin/run_colmap.sh: line 479: rsync: command not found` during the
        local-scratch copy step; rerun `20260317-ptest3` with
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix4`
        fixed the staging order and got through S3 download -> PVC staging -> local scratch
        copy. Follow-up validation found `0` in-container `ffmpeg` decode failures across all
        `202` JPGs, and reduced `colmap feature_extractor` runs succeeded for both the `9`
        `1920x1080` JPGs and a `9`-image `5280x3956` control subset, so that low-resolution
        tail is not the trigger by itself. The runner now preflight-validates images and moves
        unreadable files aside before COLMAP. Rerun `20260318-ptest4` exposed a validator bug
        where `ffmpeg` consumed stdin inside the `find -print0` loop and truncated a later
        filename during the quarantine `mv`; rebuilt image
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260318-colmapfix6`
        added `-nostdin`, and rerun `20260318-ptest5` completed the full P-block COLMAP stage
        successfully and uploaded artifacts to
        `s3://ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260318-ptest5/`. -
        [x] confirm trainer job works on this colmap run's outputs and its generated files are
        output to S3
      - Trainer retries against `20260318-ptest5` exposed two trainer-side issues after COLMAP
        had already succeeded: the trainer reused a shared dataset directory and symlinked
        `${NS_DATASET_DIR}/images` back to the source inputs before `ns-process-data`, which
        wrote generated `frame_*.JPG` files into `/work/input/20260318-ptest5/images` and
        polluted later retries; then, after moving to a run-scoped dataset dir, the trainer
        still chose `sparse/0`, which is only the 9-image subset for this run. The current
        fixes are checked in under
        [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh) and
        [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml), and rebuilt
        into
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260402-trainer-cache`.
        Operationally, `/work/input/20260318-ptest5/images` was remapped to a clean 193-image
        set derived from the primary sparse model while the polluted directory was preserved
        under `/work/input/20260318-ptest5/images_polluted_backup`. - Final replay completed
        and uploaded outputs/logs to S3; the follow-up runtime fix now installs the missing
        OpenGL/Mesa libraries for `pymeshlab`, and the trainer now keeps point-cloud export
        enabled instead of bypassing it. - Current replay blocker observed in
        `/Users/josephording/mnt/ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260403-001246/logs/colmap/train.log`:
        `gsplat_cuda` fails to JIT-build because `cooperative_groups::labeled_partition` is not
        available in the CUDA toolchain used by the container. The pipeline does not complete
        end to end until that CUDA/gsplat compatibility mismatch is resolved. - Trainer
        compatibility fix applied: move the trainer stack back to CUDA 11.8 / cu118 to match
        the upstream gsplat notes and avoid the labeled_partition JIT failure. Rerun the replay
        on that stack and confirm the export set again.
      - The only currently usable artifact set in this output tree is `20260318-ptest5`, which
        has the full `colmap/`, `train/`, and `exports/splat.ply` outputs. Later runs reach
        training but fail before a usable export is produced.
      - [x] verify that jobs transfer files from s3 to fast block storage for processing and
            don't process directly in s3; verify that successful uploads back to s3 happen at
            the end of each job

- [x] Rebuild/push the colmap-runner image so the new copy behavior takes effect.
      (`gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260119-212300`)
- [x] Rebuild/push the splat-trainer image so it reads from the new colmap/ location. - Done:
      build-train-20260119-215351 - New tag:
      gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260119-212300
- [x] Update your scene envs/templates to point at the new image tags; optionally set
      COLMAP_OUTPUT_DIR if you want a non-default path.

- [x] update splat/README.md with exact, detailed commands for install/use; prune outdated
      info; add 'quick start' section with summary of commands to run end-to-end pipeline

- [x] mount S3 volume on local machine for easy file transfer (input images/video and
      exports/output)
- [x] build/push pipeline images in-cluster (Kaniko) to avoid local builds
- [x] update data folder hierarchy to add source, i.e. splat/data/BLOCKS/H4/2026-1-7/mini/;
      support ability to run stack on individual sources, or combine any/all sources under a
      particular block/date; update scene manifest format accordingly; sources at the moment
      will be 'm3m', 'mini', or '360'
- [x] add support for video inputs (extract frames, run COLMAP on frames, etc)

- [x] standardize splat build docs and helpers on SSH-only clone auth - [x] switch the
      in-cluster build helper and job templates to SSH-only clone access - [x] remove PAT/HTTPS
      clone references from the operator docs and build-context docs

- [/] alternate colmap runner with GLOMAP instead of COLMAP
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
