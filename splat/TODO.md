# TODO - Gaussian Splatting on Nautilus (COLMAP → 3DGS)

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*RUN LONG SCRIPTS IN BACKGROUND\*\***

\***\*DON'T BE LAZY!\*\***

keep all splat-specific files organized under the splat/ subfolder

This doc only tracks remaining work. CHANGELOG.md records completed milestones.

## Current status

- COLMAP runner rebuilt with EGL/GL deps + headless OpenGL envs. Canonical pullable tag:
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix2`
- COLMAP job template now mounts `colmap-config-threads` and sets
  `COLMAP_CONFIG_PATH=/work/config/colmap.yaml` by default.
- Build context available via GitLab repo (`https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git`)
  for in-cluster Kaniko builds.
- H4 scene defaults now point at
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260417-rebuild4`, and the
  train-only rerun for `20260416-205244` has been recreated with that tag.

Helper: use `./k8s/check_job.sh <job> <ns>` for quick status/log tails.

## Priority Tasks

- [x] testing the splat stack:
  - [x] keep `/workspace/image.tar` on a dedicated optional PVC-backed `image-tar` volume for
        in-cluster image builds via `IMAGE_TAR_PVC_NAME`, so large tarball writes no longer
        depend on the build pod's local `emptyDir` while the existing skopeo and relay flows
        keep the same path
  - [x] align checked-in splat scene/storage defaults and README examples with the active
        `ihv-cenic` bucket so fresh validation renders target the documented P-block S3 paths
  - [x] add a reusable in-cluster image-tar relay recovery path for stalled `image-publish`
        builds via `k8s/push_image_from_pod.sh` plus the companion relay Job/RBAC manifests, so
        completed `/workspace/image.tar` artifacts can be re-pushed without routing the payload
        through the operator laptop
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
      s3:ihv-cenic/IHV/SORTED/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/ to local scratch
      for processing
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
  - [/] run splat job on those outputs (copy to pod local scratch). Verify it completes
    successfully and outputs to
    s3:ihv-cenic/\_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/. Verify logs for COLMAP
    version, matching type, GPU usage, etc. - Root cause found: retry runs were reusing a
    polluted staged image directory, so COLMAP scanned stale TIF/MP4/SRT files alongside the
    intended JPGs. `s3_sync_down` now clears the staging directory before each sync, and a
    regression test covers the cleanup behavior. - Fresh replay launched with RUN_ID
    `20260403-230752`. - On April 7, the namespace retained no `scene-runner`, `colmap-sfm`, or
    `train-3dgs` Jobs for this run. The replay was inactive. Pod
    `train-rerun-fast-chase-230752` ran `sleep infinity` and produced no training logs. Pod
    `train-manual-230752` failed with `DeadlineExceeded` and exit code `137`. Kubernetes killed
    it at the deadline after about six hours. October 9 namespace inventories retain none of
    these named replay Jobs or Pods. Recheck the retained dataset and output before selecting a
    new trial. - Investigation on 2026-04-07 found a false validation failure in the current
    replay. `ns-process-data` completed with 974 source images and 193 COLMAP-matched frames,
    and the generated Nerfstudio cache matches `transforms.json`. The failure occurs because
    `validation_output="$(validate_nerfstudio_dataset ... 2>&1)"` captures shell xtrace output.
    The validator treats non-empty trace text as an error even when validation succeeds. -
    Patched `splat/images/splat-trainer/run_train.sh` to disable xtrace around the validation
    capture. Relaunched the live pod, which now advances into training again. - Rebuilt the
    Nerfstudio cache in-pod from the cleaned source images. `images_2`, `images_4`, and
    `images_8` now each contain 193 frames, and `validate_nerfstudio_dataset` passes. - The
    trainer now prints a failure summary plus recent log tails from `${WORK_DIR:-/work}/logs`
    when `ns-process-data`, `ns-train`, or `TRAIN_CMD` fails, so the next replay should surface
    the blocker directly. - Fresh train-only rerun submitted for `20260403-230752`. The pod got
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
            `stream ID ... INTERNAL_ERROR`. The checked-in build jobs now use `mirror.gcr.io`
            plus Kaniko image-download retries. Rerun `build-colmap-20260326-165855` completed
            and published
            `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260326-colmapfix8`
      - [x] move the runner to stable COLMAP 4.0.4 using the immutable
            `colmap/colmap:20260427.6785` multi-architecture digest and verify its CUDA CLI
            before rebuilding the repo-owned runtime. Published digest
            `sha256:43ef980ecfe94abfe4134d7f8dada7e9e19e09c1eed72c3278ef3345245674b3` passed an
            exact-image GPU, AWS CLI, PyYAML, dependency, and helper smoke
      - attempted runs `20260316-174646` and `20260316-175132` submitted cleanly but hit
        `ImagePullBackOff` with `insufficient_scope` pulling
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv-splat/colmap-runner:*`. Default scene
        configs were temporarily switched to `ordingj/ihv-splat`, but the canonical target is
        `ihv-cenic1/ihv`. Canonical rebuild `build-colmap-20260316-205637` failed because
        `splat/images/colmap-runner/Dockerfile` still copied the moved extractor from the stale
        path `scripts/extract_video_frames.py` instead of
        `scripts/python/extract_video_frames.py` - rerun `build-colmap-20260316-212754` from
        the uploaded S3 build context proved the Dockerfile fix works, but the final `skopeo`
        push still fails with `401                   insufficient_scope` on
        `repository:ihv-cenic1/ihv/colmap-runner:pull,push` - follow-up probe
        `registry-push-probe` showed the same push denial even with `gitlab-git-ihv-cenic`
        rebuilt from `gitlab-git-ihv-cenic`. Rerun `build-colmap-20260316-224511` with the
        `ihv-cenic` password-backed registry secret published
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix2`, and
        a fresh pull test completed successfully - rerun `20260317-ptest1` proved the earlier
        `No images found` failure is gone, but the next blocker is
        `/opt/splat/bin/run_colmap.sh: line 479: rsync: command not found` during the
        local-scratch copy step. Rerun `20260317-ptest3` with
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix4`
        fixed the staging order and got through S3 download -> PVC staging -> local scratch
        copy. Follow-up validation found `0` in-container `ffmpeg` decode failures across all
        `202` JPGs, and reduced `colmap feature_extractor` runs succeeded for both the `9`
        `1920x1080` JPGs and a `9`-image `5280x3956` control subset, so that low-resolution
        tail is not the trigger by itself. The runner now preflight-validates images and moves
        unreadable files aside before COLMAP. Rerun `20260318-ptest4` exposed a validator bug
        where `ffmpeg` consumed stdin inside the `find -print0` loop and truncated a later
        filename during the quarantine `mv`. Rebuilt image
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260318-colmapfix6`
        added `-nostdin`, and rerun `20260318-ptest5` completed the full P-block COLMAP stage
        successfully and uploaded artifacts to
        `s3://ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260318-ptest5/`. -
        [x] confirm trainer job works on this colmap run's outputs and its generated files are
        output to S3
      - Trainer retries against `20260318-ptest5` exposed two trainer-side issues after COLMAP
        succeeded. The trainer reused a shared dataset directory and symlinked
        `${NS_DATASET_DIR}/images` back to the source inputs before `ns-process-data`. That
        command wrote generated `frame_*.JPG` files into `/work/input/20260318-ptest5/images`
        and polluted later retries. Then, after moving to a run-scoped dataset dir, the trainer
        still chose `sparse/0`, which is only the 9-image subset for this run. The current
        fixes are in
        [splat/images/splat-trainer/run_train.sh](images/splat-trainer/run_train.sh) and
        [splat/k8s/jobs/train-3dgs.job.yaml](k8s/jobs/train-3dgs.job.yaml), and in the rebuilt
        image
        `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260402-trainer-cache`.
        Remapped `/work/input/20260318-ptest5/images` to a clean 193-image set derived from the
        primary sparse model. Preserved the polluted directory under
        `/work/input/20260318-ptest5/images_polluted_backup`. - Final replay completed and
        uploaded outputs/logs to S3. The follow-up runtime fix now installs the missing
        OpenGL/Mesa libraries for `pymeshlab`, and the trainer now keeps point-cloud export
        enabled instead of bypassing it. - Current replay blocker observed in
        `/Users/josephording/mnt/ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260403-001246/logs/colmap/train.log`:
        `gsplat_cuda` fails to JIT-build because `cooperative_groups::labeled_partition` is not
        available in the CUDA toolchain used by the container. End-to-end completion requires a
        fix for that CUDA/gsplat compatibility mismatch. - Trainer compatibility fix applied:
        move the trainer stack back to CUDA 11.8 / cu118 to match the upstream gsplat notes and
        avoid the labeled_partition JIT failure. Rerun the replay on that stack and confirm the
        export set again.
      - The only currently usable artifact set in this output tree is `20260318-ptest5`, which
        has the full `colmap/`, `train/`, and `exports/splat.ply` outputs. Later runs reach
        training but fail before producing a usable export.
      - [x] verify that jobs transfer files from s3 to fast block storage for processing and
            don't process directly in s3. Verify that successful uploads back to s3 happen at
            the end of each job
