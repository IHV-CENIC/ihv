# TODO - Gaussian Splatting on Nautilus (COLMAP → 3DGS)

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*NEVER USE WAIT/SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

## Priority Tasks

- [ ] Qualify trainer publication and promote the qualified Splat images.
  - Build the thin trainer layer through `build_images_in_k8s.sh` against an explicitly
    selected base image. Use an explicit Git ref or a separately approved trainer archive. Use
    unique image tags and Job prefixes. Preserve current workloads and storage.
  - Check the published digest and run the trainer CLI from that exact image. Verify the
    current runtime scripts and configured work/scratch paths. Retain logs and image IDs.
  - Local regression tests confirm that invalid Git refs and failed base builds stop their
    dependent stages. Native failure controls remain unqualified.
  - After both images pass, update `COLMAP_IMAGE` and `TRAIN_IMAGE` together in `scene.yaml`
    and the three real scene profiles. They still reference the previous images. Render the
    scene Jobs before starting the separate dataset trial below.
  - Remove only qualification-owned Jobs after recording their UIDs. See the
    [native record](../tmp/tasks/splat/native-qualification-2026-10-19/README.md).

- [x] Qualify native COLMAP image build, publication, and runtime.
  - The user approved the exact archive and S3 destination on October 19. The canonical
    uploader succeeded. S3 readback matches all 21,081 bytes and SHA-256
    `285a8fb9ffb0c6463d25fb3cbb5a68d2239e16b31ccf3097cd61d7693ec1ce24`.
  - Build Job `qual-splat-colmap-20261019-20261019-000608` completed through the canonical
    builder using the approved S3 context. Image tag `parameterization-20261019` resolves to
    `sha256:9db7cff03da9f1dc9bf227bb2e76dffdc39b251bd8711d3b36e9b4a2e2084458`.
  - The digest-pinned runtime Job extracted one JPEG from a generated video. It reported COLMAP
    4.0.4 and AWS CLI 2.36.25. The runner shell check passed. No scene trial ran.
  - Both qualification Jobs and their Pods were removed with UID preconditions. Fresh tenant
    queries confirm that none remain. Existing workloads and claims were preserved.
  - The [native record](../tmp/tasks/splat/native-qualification-2026-10-19/README.md) retains
    the archive location, image reference, Job identities, logs, and cleanup evidence.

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

  - October 18 separates implementation closeout from native qualification. Local and server
    submission now use the same child templates and run paths. Local regressions cover archive
    imports, stage ordering, configured resource values, read-only rendering, and scoped
    cleanup. The tenant inventory contains no retained Splat replay Jobs or `splat-work` claim.
    Select an explicit dataset, isolated run paths, qualified images, and approved workspace
    storage before a new trial. Verify preprocessing, complete image caches, training, exports,
    S3 readback, GPU logs, and cancellation on that trial. Keep the original missing-frame
    failure open until the same dataset reaches training with every referenced cached image.

## Validation

- [ ] Find the cause of the local time limit failures in `tests/test_splat_scene_resources.py`.
      Keep the existing limits and test inputs. Check how long each step takes. Read the
      [failure record](../tmp/tasks/map/sensor-charts-2026-10-27/record/remaining-main.log) and
      [host record](../tmp/tasks/map/sensor-charts-2026-10-27/record/host-pressure.json) before
      changes.
