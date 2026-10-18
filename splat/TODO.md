# TODO - Gaussian Splatting on Nautilus (COLMAP → 3DGS)

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*NEVER USE WAIT/SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

## Priority Tasks

- [/] run splat job. Verify it completes successfully and outputs to s3. Verify logs for COLMAP
  version, matching type, GPU usage, etc.
  - Root cause found: retry runs were reusing a polluted staged image directory, so COLMAP
    scanned stale TIF/MP4/SRT files alongside the intended JPGs. `s3_sync_down` now clears the
    staging directory before each sync, and a regression test covers the cleanup behavior.
  - Fresh replay launched with RUN_ID `20260403-230752`.
  - On April 7, the namespace retained no `scene-runner`, `colmap-sfm`, or `train-3dgs` Jobs
    for this run. The replay was inactive. Pod `train-rerun-fast-chase-230752` ran
    `sleep infinity` and produced no training logs. Pod `train-manual-230752` failed with
    `DeadlineExceeded` and exit code `137`. Kubernetes killed it at the deadline after about
    six hours. October 9 namespace inventories retain none of these named replay Jobs or Pods.
    Recheck the retained dataset and output before selecting a new trial.
  - Investigation on 2026-04-07 found a false validation failure in the current replay.
    `ns-process-data` completed with 974 source images and 193 COLMAP-matched frames, and the
    generated Nerfstudio cache matches `transforms.json`. The failure occurs because
    `validation_output="$(validate_nerfstudio_dataset ... 2>&1)"` captures shell xtrace output.
    The validator treats non-empty trace text as an error even when validation succeeds.
  - Patched `splat/images/splat-trainer/run_train.sh` to disable xtrace around the validation
    capture. Relaunched the live pod, which now advances into training again.
  - Rebuilt the Nerfstudio cache in-pod from the cleaned source images. `images_2`, `images_4`,
    and `images_8` now each contain 193 frames, and `validate_nerfstudio_dataset` passes.
  - The trainer now prints a failure summary plus recent log tails from
    `${WORK_DIR:-/work}/logs` when `ns-process-data`, `ns-train`, or `TRAIN_CMD` fails, so the
    next replay should surface the blocker directly.
  - Fresh train-only rerun submitted for `20260403-230752`. The pod got through the scratch
    copy and then failed inside `ns-train` while loading the cached 4x images, with
    `FileNotFoundError: /work/train/20260403-230752/nerfstudio/images_4/frame_00006.JPG`.
