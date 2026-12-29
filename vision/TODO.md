# YOLO - Tasklist

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Notes

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Priority Tasks

- [x] Group annotation app code and operations guides by owner. See the
      [CVAT guide](cvat/README.md), [Label Studio guide](label-studio/README.md), and
      [move record](../tmp/tasks/vision/app-directory-layout/README.md).

- [WAIT] Train public-only models from the downloaded labeled datasets, then evaluate on IHV
  data before IHV fine-tuning. See
  [public transfer trials](TRIALS.md#public-only-transfer-trials-november-18-2026). Wait: the
  subtasks below.
  - [x] Compare frozen YOLO trunk/cluster detections with independent SAM3 text prompts on the
        same 24 IHV frames. Labels are not a prerequisite for this comparison. Save masks,
        overlays, one-to-one box agreement, counts, and disagreement cases. Treat neither model
        as reference truth. See
        [the comparison trial](TRIALS.md#sam3-comparison-on-unlabeled-ihv-frames-november-18-2026).
        On December 5 the CPU resume completed all 24 frames under `sam3-cpu-comparison-v2/`.
        Create reviewed references with trunks, posts, shadows, people, and fruit before
        measuring accuracy. [Resume](TRIALS.md#cpu-resume-and-overlay-review-december-5-2026)
        and [side-on trial](TRIALS.md#side-on-video-comparison-november-19-2026)
  - [x] Review the untouched predictions from both detectors on the 24 IHV fisheye frames.
        Check trunk misses, support-post confusion, and cluster localization. Keep the frames
        out of fine-tuning. Add fruit views, reviewed leaf crops, and other block and date
        groups before claiming broader accuracy. On December 5 both models missed many visible
        trunks and all tilted ones. Each put one candidate on a rusty stake. All three YOLO
        cluster boxes were false positives, and most SAM3 cluster masks sat on visible fruit.
        [Overlay review](../tmp/tasks/yolo/sam3-review-1205/README.md)
  - [WAIT] Finish the reference review for the remaining semantic classes and uncertain rig
    boundaries. Compare hardware and trunk errors on other GPS-linked videos. Review all
    visible instances on the 22 pilot frames. Keep September captures in the test split. See
    the [GPS cohort trial](TRIALS.md#gps-linked-vineyard-review-cohort-november-19-2026). Wait:
    human corrections in CVAT tasks 26–28.
  - [WAIT] Review training and validation proposals for trunks, fruit, posts, and irrigation
    hardware. Check the large canopy-as-fruit proposals, missed trunks, rim detections, and rig
    confusion. Add verified sprinkler positives before measuring sprinkler recall. Wait: human
    correction of the draft masks in CVAT tasks 38 and 39.
  - [WAIT] Build a reviewed IHV leaf-crop test with healthy and abnormal examples before
    measuring leaf transfer. SAM3 can propose leaf outlines and crops; the classifier predicts
    source disease classes. These are different roles. Do not classify whole vineyard scenes.
    Wait: expert healthy and abnormal leaf references.

- [x] Add label text prompts to the interactive SAM3 workflow.
  - [x] Finish native polygon conversion and click-only checks. Confirm preview cancellation
        and restore local tool settings. All four passed on December 7, and task `13` kept its
        saved annotations. [Browser checks](TRIALS.md#sam3-text-prompts-december-7)

- [x] Upgrade the CVAT, YOLO, and SAM stack to the newest stable versions. On December 6 we
      chose the newest stable versions. Upgrade in this order, so each step has one cause for a
      regression: CVAT, the SAM3 shim packages, Ultralytics, then the YOLO base image. All
      version steps are done, and on December 20 we deleted the acceptance task `42` after an
      S3 backup. [Decisions](../tmp/tasks/dev/decisions-1220/README.md)
  - [x] Recheck official stable releases. Align the CVAT chart, server, UI, and CLI versions.
        Check compatible Ultralytics, Transformers, PyTorch/CUDA, and SAM checkpoint versions.
        Evaluate SAM 3.1 for video tracking and preserve the image annotation workflow. On
        December 5 the proposed targets are CVAT 2.84.0 for all six parts, Ultralytics 8.4.227,
        and torch 2.15.0 with transformers 5.26.0 for the SAM3 shim. SAM 3.1 has no
        transformers support, so it stays a separate trial for the dense video worker. On
        December 7 only Ultralytics had moved, to 8.4.228.
        [Version research](../tmp/tasks/yolo/stack-versions-1205/README.md)
  - [x] Step 1: move the CVAT chart, server, UI, `cvat-cli`, and `cvat-sdk` to 2.84.0. Rebase
        the text-prompt patch, rerender the database scripts, and build candidate images in
        Kubernetes. The candidate digests are pinned. The 19 migrations passed on a throwaway
        copy of the live database in 20 seconds, with unchanged counts.
        [Step 1 evidence](../tmp/tasks/yolo/cvat-284-1207/README.md)
  - [x] Back up the CVAT database and record the rollback images and Helm values. A rollback
        after the 2.74.0 user-model migration needs the database dump. The rollback images and
        Helm revision 41 values are recorded. A coordinated East backup finished at 02:10 UTC
        on December 7, immediately before the rollout. It captured 69 tables and 515 cloud
        objects.
  - [x] Deploy the import autoscaler from a new `ihv-operations` image. CVAT 2.77.0 and later
        retry a failed import from `rq:scheduled:import`. The old autoscaler could park the
        worker while a retry waited there. The CronJob runs `ihv-operations@sha256:78810d20`
        (CI job 206957) since 01:45 UTC on December 7.
  - [x] Roll out 2.84.0 with `deploy_cvat.sh`. Verify Helm revision 42, the migrations, and the
        task 13 annotation digest. Then verify imports, exports, YOLO inference, SAM3
        click/text prompts, and native review controls. Helm revision 42 runs 2.84.0 since
        02:16 UTC on December 7 with 0 unapplied migrations. All acceptance checks passed, and
        tasks `13` and `41` kept their annotation digests.
        [Rollout and acceptance evidence](../tmp/tasks/yolo/cvat-284-1207/README.md)
  - [x] Delete CVAT task `42`, which the import acceptance made. It holds one test frame and
        one test polygon. On December 20 we approved the delete. Save a CVAT task backup to S3
        and verify it first. At 07:24 UTC on December 20 the backup went to
        `_backups/cvat_tasks/v1/` and its readback matched. The task was deleted at 07:25 UTC.
        [Record](../tmp/tasks/yolo/cvat-task42-delete-1220/README.md)
  - [x] Pin the `cvat/server` and `cvat/ui` base images by digest at the next CVAT build. Both
        Dockerfiles use only a version tag. Both now pin the digest that the 2.84.0 builds
        used. [Digest evidence](../tmp/tasks/yolo/cvat-284-1207/base-digests.md)
  - [x] Document that the semantic frontend build needs the local `aws` CLI. Its context is too
        large for the ConfigMap fallback, and the build failed with `RequestEntityTooLarge` on
        December 7. The upload helper already reports the missing CLI before the fallback.
  - [x] Step 2: move the SAM3 shim to torch 2.15.0, torchvision 0.29.2, transformers 5.26.0,
        accelerate 1.16.0, `huggingface-hub` 2.6.0, `kernels` 0.19.1, and numpy 2.5.5 on Python
        3.14.10. Turn off Hub kernel downloads and pin the `facebook/sam3` revision. Repeat the
        task 13 canary. The parked deployment uses `cvat-sam3-shim@sha256:1a35292d` since 04:01
        UTC on December 7. Its 317 canary masks match the old image, and the CVAT check passed.
        [Step 2 evidence](../tmp/tasks/yolo/sam3-step2-1207/README.md)
  - [x] Move the SAM3 mirror Job to Python 3.14.10 and `huggingface-hub` 2.6.0 before its next
        run. The S3 mirror already holds the pinned revision, so the shim does not need a run.
  - [x] Step 3: move Ultralytics to 8.4.228. Set `nms`, `iou`, `max_det`, and `retina_masks` in
        the shims, because 8.4.142, 8.4.208, and 8.4.228 changed their defaults. The parked
        YOLO26 shims use `cvat-yolo26-shim@sha256:f62cf43b` since 04:18 UTC on December 7. Its
        76 semantic canary shapes on task `13` match 8.4.104, and the CVAT check passed.
        JupyterHub Helm revision 52 runs `yolo-jupyterhub@sha256:6a86ac8a` since 04:08 UTC.
        [Step 3 evidence](../tmp/tasks/yolo/ultralytics-step3-1207/README.md)
  - [x] Step 4: move `yolo-jupyterhub` and the YOLO26 shim to the newest `cuda13` Jupyter base,
        `quay.io/jupyter/pytorch-notebook:cuda13-2026-12-07` (Python 3.14.10, torch
        2.14.1+cu130). The parked YOLO26 shims use `cvat-yolo26-shim@sha256:84818885` since
        07:44 UTC on December 7. Its 76 semantic shapes on task `13` match the Step 3 image,
        and the CVAT check passed. JupyterHub Helm revision 53 runs
        `yolo-jupyterhub@sha256:3b8211ac` since 07:41 UTC, and its env check passed.
        [Step 4 evidence](../tmp/tasks/yolo/cuda13-step4-1207/README.md)
  - [x] Remove the 8.4.121 predict settings from the YOLO26 shim. On the GPS YOLO scorecard the
        8.4.229 defaults give the same boxes as the pinned values, and the live semantic class
        map of task `13` does not change. The default `retina_masks=True` gives instance masks
        at the frame size. On an RTX 2080 Ti node both task `13` replies are byte-identical to
        the Step 6 image. The parked shims use `cvat-yolo26-shim@sha256:16e64b1e` since 11:34
        UTC on December 7, the gateway discovered the semantic model, and the parked CVAT check
        passed. [Evidence](../tmp/tasks/yolo/predict-defaults-1207/README.md)
  - [x] Step 5: move the web packages to the newest releases. On December 7 these are fastapi
        0.165.2, starlette 1.10.0, uvicorn 0.55.0 (uvloop 0.23.0, httptools 0.9.0, websockets
        17.4, `python-dotenv` 1.2.4), and Pillow 13.0.0. Pillow 13 is a major release. The
        shims call only `Image.open` and `convert("RGB")`. The four images went live one at a
        time, and the last one at 08:33 UTC on December 7.
    - [x] SAM3 shim: move fastapi 0.141.1, uvicorn 0.52.3, and Pillow 12.3.0 to the newest. On
          one RTX 2080 Ti its four task `13` replies are byte-identical to the Step 2 image.
          The parked shim uses `cvat-sam3-shim@sha256:732ed7bb` since 07:54 UTC on December 7.
          Its health, versions, and functions probes passed, and the gateway listed it.
          [SAM3 evidence](../tmp/tasks/yolo/sam3-step5-1207/README.md)
    - [x] YOLO26 shim: move fastapi 0.141.1 and uvicorn 0.54.0 to 0.165.2 and 0.55.0, with
          `opentelemetry-api` 1.46.1. Its base already supplies Pillow 13.0.0. Its two task
          `13` replies are byte-identical to the Step 4 image on the same RTX 2080 Ti node. The
          parked shims use `cvat-yolo26-shim@sha256:c655a416` since 07:49 UTC on December 7,
          and the CVAT check passed.
          [YOLO26 evidence](../tmp/tasks/yolo/yolo26-step5-1207/README.md)
    - [x] Gateway: move the base from Python 3.14.7 to Python 3.15.2
          (`python:3.15.2-slim-trixie`), with the 20 exact versions of commit `bace996e`. Both
          gateway Pods use `cvat-serverless-gateway@sha256:073a0736` since 07:55 UTC on
          December 7. A semantic detector call through the gateway returned the 76 task `13`
          shapes, byte-identical to the Step 5 canary, and the CVAT checks passed.
          [Gateway evidence](../tmp/tasks/yolo/gateway-step5-1207/README.md)
    - [x] Launcher: move from Python 3.12.14 on Debian 12 (ffmpeg 5.1.9) to the gateway base,
          Python 3.15.2 on Debian 13 (ffmpeg 7.1.6), with 48 exact versions. `media.py` names
          the limited output range, because ffmpeg 7.1 keeps the full range of the camera
          source. The rebuilt image passed the segment comparison: two segments decode
          identically, the others average 78 and 87 dB, and all 12 samples match. The launcher
          used `cvat-semantic-launcher@sha256:9c5fa740` from 08:22 to 08:33 UTC on December 7.
          Its reconciler read the saved runs without an error, and the CVAT check passed. Each
          saved run keeps its launcher digest, so the registry must keep the old images.
          [Launcher evidence](../tmp/tasks/yolo/launcher-step5-1207/README.md)
    - [x] Remove the kubernetes 36 token workaround in `kubernetes_runtime.py`. Client 37.0.3
          stores the in-cluster token under `BearerToken`, so the workaround did nothing. In
          the cluster, the rebuilt image listed Jobs and ConfigMaps with the launcher service
          account. The launcher uses `cvat-semantic-launcher@sha256:0f706c45` since 08:33 UTC
          on December 7. Its reconciler reads the saved runs without an error, and the CVAT
          check passed.
  - [x] Step 6: after Step 5, move to the releases that appeared during the upgrade. The newest
        `cuda13` tag is still `cuda13-2026-12-07`, so the base does not change. The SAM3 shim
        stays on Python 3.14.10 until torchvision ships a Python 3.15 wheel. On December 7
        torch 2.15.0 has one, but torchvision 0.29.2 does not.
        [Step 6 evidence](../tmp/tasks/yolo/step6-1207/README.md)
    - [x] Notebook: move Ultralytics 8.4.228, OpenCV 5.0.0.93, boto3 1.43.74, and
          `python-dotenv` 1.2.3 to 8.4.229, 5.1.0.95, 1.44.19, and 1.2.4. JupyterHub Helm
          revision 54 runs `yolo-jupyterhub@sha256:cf285e36` since 08:31 UTC on December 7. Its
          env check passed, and `/hub/health` returned 200.
    - [x] YOLO26 shim: move Ultralytics 8.4.228, OpenCV 4.11.0.86, polars 1.43.0, and
          `nvidia-ml-py` 13.610.43 to 8.4.229, 5.1.0.95, 2.2.0, and 13.615.71. PyPI yanked
          polars 1.43.0, and the notebook already ran polars 2.2.0. On the RTX 2080 Ti node of
          the Step 5 canary, both task `13` replies are byte-identical to the Step 5 image. The
          parked shims use `cvat-yolo26-shim@sha256:78581a5d` since 08:48 UTC on December 7,
          the gateway discovered the semantic model, and the parked CVAT check passed.
  - [x] Deploy the `core-services` host exclusion for the API server in `cvat-values.yaml` with
        the upgrade. Helm revision 42 applied it, and the server moved from `fiona8-1` to
        `k8s-haosu-07`.

- [x] Move the CVAT semantic worker to the December 7 SAM3 image, because we chose the newest
      stable versions. `GPU_IMAGE` now pins `sam3-jupyterhub@sha256:28c38cc1` (CUDA 13, Python
      3.14), the SAM3 profile image. The runtime archive `sam3-runtime-2345a4ad` needs no
      rebuild, but it imports `pkg_resources`, which Setuptools 82.0.0 removed. The worker now
      installs `setuptools==81.0.0`. On one segment the new image matched the old image with a
      mean IoU of 0.9967 over 11 labels. The launcher `99871c17` runs since 14:11 UTC on
      December 7. [Evidence](../tmp/tasks/yolo/semantic-worker-sam3-1207/README.md)

- [WAIT] Remove the `setuptools==81.0.0` pin from the semantic GPU worker in
  `vision/cvat/semantic_launcher/jobs.py` when the SAM3 runtime no longer imports
  `pkg_resources`. Build the runtime archive from that commit, and repeat the one-segment
  comparison before the move.
  [Finding](../tmp/tasks/yolo/semantic-worker-sam3-1207/README.md#finding) Wait: an upstream
  SAM3 commit without the import. At 03:15 UTC on December 9, `main` at `931158ed` still
  imports it in `sam3/model_builder.py`. At 19:58 UTC on December 10, `main` is still
  `931158ed`. At 03:22 UTC on December 13, `main` at `e5c4f025` still imports it.

- [WAIT] Deploy [Label Studio Community](https://labelstud.io/) on Nautilus for the YOLO
  annotation workflow. On December 20 we chose a pilot, compared with CVAT on the same images.
  [Decisions](../tmp/tasks/dev/decisions-1220/README.md) Wait: the annotation pilot below.
  - [x] Select and pin stable application and Helm chart versions. Configure persistent
        storage, PostgreSQL, HTTPS, authentication, resource limits, and backup/restore. Label
        Studio 1.23.2 runs from plain manifests in West at
        <https://labelstudio-ihv-cenic.nrp-nautilus.io>. Open sign-up is off. A drill cluster
        restored the WAL archive with the same rows on December 20.
        [Pilot record](../tmp/tasks/yolo/label-studio-pilot-1220/README.md)
  - [x] Connect the required S3 source paths with read-only access. Our only S3 key can write,
        and Label Studio stores the key of a source storage in its database. Put a read-only
        gateway in the namespace in front of S3, and give Label Studio only the gateway key.
        `rclone serve s3 --read-only` shows only `IHV/SORTED` and `_cvat/seed`, and only the
        Label Studio Pod reaches it. Project 1 resolves `s3://` task URIs through it. Import
        task lists, and do not sync its storages.
        [Gateway](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#read-only-s3-gateway)
  - [x] Delete the restore drill cluster `label-studio-postgres-drill-1220`. It is hibernated,
        and its deletion also deletes its 2 GiB claim. We deleted it with our approval at 00:20
        UTC on December 22. It held only its restore of the December 20 base backup, which
        stays in the WAL archive with no retention rule.
        [Delete](../tmp/tasks/dev/alert-fixes-1221/README.md#drill-delete)
  - [x] Configure image classification and leaf/grape instance segmentation. Connect SAM3
        through a Label Studio ML backend with text, click, and box prompts. Document model
        startup, shutdown, and GPU resource use. Project 1 uses
        `vision/label-studio/config/leaf-cluster-instances.xml`, and project 2
        `IHV leaf-crop classification` uses `leaf-crop-classification.xml` and has no tasks
        yet. The SAM3 shim serves the backend. On December 20 Label Studio connected it, and
        one live click returned a `leaf` polygon of 75 points. Box and text prompts pass the
        unit tests. `vision/README.md` documents the start, stop, and GPU use.
        [Backend test](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#sam3-ml-backend)
  - [WAIT] Run a representative annotation pilot. Verify mask editing, separate instances,
    label mapping, and COCO/Ultralytics YOLO segmentation exports through a training data load.
    Record any mask-to-polygon conversion and edition limits. Preserve existing CVAT tasks and
    annotations. Try one live box prompt and one live text prompt. Tasks 2 to 13 hold 12 images
    of three seed flights. Live clicks and boxes answered 12 of 12. Each answer now gets its
    own region IDs, and an API edit moved a vertex and deleted a region. The built-in COCO and
    YOLO exports lose the labels, so `vision/label-studio/tools/export_instances.py` converts
    the JSON export. Ultralytics 8.4.229 loaded its YOLO labels and converted its COCO file to
    the same labels. Click polygons cover canopy patches, not one leaf, and the smallest
    cluster gives 1 mask pixel at 640 px.
    [Annotation pilot](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#annotation-pilot)
    Wait: the subtasks below.
    - [x] Rerun the live text prompts on image `af07d249`. Text prompts answered 1 of 12 on the
          old image, because the concept post-processing ran out of GPU memory. On December 21
          they answered 10 of 12 with 12 to 103 `leaf` polygons each, and the shim logged no
          error. Clicks took 2.8 s and boxes 1.7 s at the median.
          [Pilot record](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#live-prompts-on-image-af07d249)
    - [WAIT] Check in the editor that two smart clicks on one image give two polygons and that
      a vertex drags. Wait: our check in the browser, with the shim started.
    - [WAIT] Annotate and train leaf and grape cluster instances on 1,024 px tiles, our
      decision of December 20. `vision/label-studio/tools/tiles.py` cuts 35 tiles with 256 px
      overlap from an M3M frame. Gateway bucket `tiles` shows them, and the shim reads their
      CephFS copy after the nightly sync. On December 21 project 3 got one tile per pilot
      frame. On tiles, text prompts gave 1,325 `leaf` polygons with a median of 580 px, and 84%
      are under 1,500 px, the size of one leaf. On whole frames the median was 100,498 px.
      Clicks still return canopy patches, and six dense tiles reached 184 to 187 of the 200
      SAM3 queries. Most of those polygons score under 0.3 but still outline real leaves, and
      many leaves get none. On December 22, 512 px sub-tiles of seven tiles kept 4.1 to 14
      times as many text polygons, with 990 instead of 95 at a score of 0.3 or more and half
      the median area. On May 29 tiles they outline most leaves that the 1,024 px answer
      missed, and some cover crop. On July 15 tiles they still outline groups of leaves. A GPU
      fault on the shim's node failed 5 of the 9 sub-tiles of tile 23. On December 28 we chose
      512 px text pre-annotation: the text prompts run on the nine 512 px sub-tiles of each
      1,024 px tile, and the polygons go back onto the 1,024 px tile, where annotation and
      training stay. Wait: our seed annotation in project 3.
      [Label Studio guide](label-studio/README.md#leaf-and-cluster-tiles),
      [sub-tile test](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#512-px-sub-tile-test),
      [sub-tile result](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#512-px-sub-tile-result)
      - [ ] Give the text pre-annotation of each tile the nine 512 px sub-tiles, and merge
            their polygons onto the 1,024 px tile. Keep each polygon of an overlap in the
            sub-tile whose center is nearest its box center, as the December 22 `compare` did.
            [Decision](../tmp/tasks/dev/decisions-1228b/README.md#decisions)
      - [x] Keep the SAM3 shim off nodes with a failed GPU. On December 22
            `k8s-chase-ci-07.calit2.optiputer.net` lost GPU 0 with Xid 79 during a shim
            session, and six prompts failed. Since commit `444a07c4d` the shim is a target of
            profile `sam3-gpu`. As we decided on December 28, the registry record of the node
            now holds `sam3-gpu`, which adds it to the lists of the SAM3 and YOLO26 shims,
            speech, and the SAM3 i360 Jobs. Registry `8da19f5f1` is published, and the live
            lists of the parked shims and speech hold the node since 01:38 UTC on December 29.
            [Record](../tmp/tasks/dev/decisions-1228b/README.md#live-lists-of-8da19f5f1-december-29)
      - [x] Cut the tiles in a repo stage that imports `vision.label_studio.tiles` from an
            image. The Dagster image runs it as `python -m vision.label_studio.cut_tiles`. Its
            dry runs give the same bytes as all 420 pilot tiles and 72 sub-tiles.
            [Decision](../tmp/tasks/dev/code-analysis-1220/README.md#tile-orphans-of-december-20),
            [check](../tmp/tasks/yolo/label-studio-pilot-1220/README.md#tile-stage-check)

- [WAIT] Build the vineyard semantic-to-instance YOLO26 annotation pipeline. Wait: the subtasks
  below.
  - [WAIT] Create, review, and export the first block/date-disjoint semantic seed dataset
    before launching YOLO26m-sem training. Use CVAT task `6` for the 180 rectilinear M3M RGB
    seed images across three flights. Keep the direct-video I360 tasks `7` and `8` parked. Use
    the frame sampler for I360. Wait: the subtasks below.
    - [x] Run the sampler Job and verify its S3 manifest plus all 178 PNGs. All 178 are
          3840-by-3840 RGB, numbered without a gap, and pass a PIL check. Each PNG shows one
          lens of stream 0, so the manifest value `raw-dual-fisheye` is inaccurate.
          [Run record](../tmp/tasks/yolo/i360-sampler-1205/README.md)
    - [x] Create `vineyard-semantic-seed-i360-fisheye-20260717-images-v1` from the 178 PNGs and
          wait for CVAT to report its frame count and jobs before starting labels. CVAT task
          `41` has 178 frames in 3 jobs (`52`–`54`) at quality 100. Its first and last frames
          have the same byte sizes as the S3 PNGs.
          [Run record](../tmp/tasks/yolo/i360-sampler-1205/README.md#cvat-task)
    - [WAIT] Label the 178 raw-fisheye frames in CVAT task `41` with the semantic profile, then
      review and export them with the seed. Wait: human annotation in CVAT task 41.
    - [WAIT] Review and correct the candidate masks in CVAT tasks `13`–`16`, then export
      approved semantic labels. Keep the full per-frame S3 masks marked as unreviewed
      candidates. Wait: human correction in CVAT tasks 13–16.
    - [WAIT] Correct and expand the semantic labels across blocks and dates, then measure
      per-class accuracy on a disjoint holdout before approving another YOLO checkpoint.
      Expansion to 22 visits and holdout scoring are done. Wait: the train and validation
      corrections in CVAT tasks 38 and 39.
  - [WAIT] Use reviewed semantic predictions as priority regions and candidate masks, not as
    direct instance labels. Record uncertainty. Select samples across block, date, lighting,
    and growth stage for the next review cycle. Wait: a checkpoint trained on reviewed semantic
    labels.
  - [WAIT] Define the separate YOLO26m-seg instance-label contract for operational objects such
    as individual vines, trunks, grape clusters, trellis posts, and disease regions. Require
    manual review of every instance mask before it enters the instance-training split. Wait:
    the label freeze below.
    - [x] Make the CVAT semantic exporter take a versioned label profile. `--labels` selects a
          `vision/config/*.cvat-labels.json` file, the task labels must equal it, and the
          manifest records its path and SHA-256. The default stays the 11-label v2 profile.
    - [x] Add an instance-mask exporter that writes YOLO segmentation polygons from accepted
          CVAT masks under a versioned instance profile. Start the draft profile from the
          detector's five `INSTANCE_LABELS`. Keep each CVAT mask as one instance.
          `cvat_instance_export_to_yolo` rejects a mask with separate parts and counts filled
          holes. `vineyard-instance-v1-draft.cvat-labels.json` is the draft profile.
    - [x] Make both CVAT exporters check every mask before they write a file. Today a failed
          export keeps the images and labels it already wrote, and the empty-directory check
          then stops the next run. Both exporters now write into a staging folder that gets the
          dataset name only after both exports and the manifest succeed.
    - [WAIT] Freeze the instance label names and the review rule with the domain reviewer. The
      pilot plan names `grape_cluster` and `vine_trunk`, and the detector uses `trunk`. Also
      decide whether an occluded object with separate parts stays one instance, whether holes
      stay filled, how to label an object one pixel wide, and whether the export keeps the CVAT
      `occluded` flag. Wait: the domain reviewer.
  - [WAIT] Validate semantic and instance checkpoints by block and capture date, never by
    adjacent video frames. Promote only the measured checkpoint that meets per-class review
    thresholds. Wait: candidate checkpoints.
  - [WAIT] Deploy the promoted YOLO26m-seg checkpoint as a fixed-label, unattended CVAT
    detector through the supported direct serverless-shim route. Retain model provenance, label
    map, threshold, and checkpoint digest beside every batch annotation result. Before the
    deploy, check that its instance polygons use frame coordinates. Since December 7 the shim
    uses the Ultralytics default full-size masks. Wait: a promoted checkpoint.

- [ ] Pilot YOLO26 monocular depth on existing Insta360 X5 footage. Run `yolo26s-depth.pt`
      alongside the current cluster masks as an optional output. Start with the existing
      detector and weights.
  - [ ] Use GPS-linked, side-on rectilinear frames. Record the field of view, projection, and
        pixel-to-ray mapping. Stretch each full perspective frame to the depth model input and
        map the output back to the original mask coordinates. Check the same preprocessing if
        exporting to mobile.
        [Side-on trial](TRIALS.md#side-on-video-comparison-november-19-2026),
        [iOS input fix](https://github.com/ultralytics/yolo-ios-app/releases/tag/v8.9.16),
        [Flutter input fix](https://github.com/ultralytics/yolo-flutter-app/releases/tag/v0.6.16)
  - [ ] Save depth maps and mask overlays. Compare cluster counts with and without depth
        filtering against reviewed counts. Report opposite-row false positives, missed
        target-row clusters, and duplicate counts on held-out rows and capture dates.
  - [ ] Spot-check near and far targets with a tape or rangefinder, then fit scale with about
        50 to 150 measured reference frames. Convert off-axis range readings to camera-axis
        depth. Compare raw and calibrated depth error against field measurements and check
        repeatability across passes on separate rows and dates. Track exported-model agreement
        with Python as a separate metric. Ultralytics reports 4% to 46% scale differences
        across its example camera and dataset setups.
        [Depth calibration and mask fusion](https://docs.ultralytics.com/tasks/depth/)
  - [ ] If field checks support the required accuracy, test size normalization across weekly
        captures and measure the visible extent of clusters and canopy. Use reference
        measurements before reporting berry dimensions. Where camera poses are available, test
        whether depth improves cluster association and deduplication across overlapping views
        and repeat passes.

- [x] Add an explicit CVAT new-pass control for running a later SAM3 model revision on the same
      source and streams. A normal repeat click reopens the completed run. **Run a new pass**
      starts a separate run only after a finished run and only for a changed revision. The
      launcher runs it from image `5a8ad901` since December 4.

- [ ] Add `vision/label-studio/tools/ls_client.py`, a Label Studio REST client for login,
      projects, and storage connect and sync. It replaces the client code in 6 task scripts.
      [Survey](../tmp/tasks/dev/tmp-audit-1222/README.md#code-to-promote)

## Scout-report trial execution

All trials below remain planned. Use the protocol, proposed targets, and result-record rules in
[TRIALS.md](TRIALS.md#planned-scout-report-trials-november-18-2026).

- [WAIT] **CVYO-00:** Agree report fields and expert references. Assemble the reviewed
  600-image cohort and 20 surveyed segments. Version the pilot label profiles, implement
  compatible exports, and freeze independent split groups before training. Wait: the domain
  reviewer agrees the report fields and expert references. The export part is the
  instance-label contract task above.
- [WAIT] **CVYO-01:** Compare selected-label text, fixed natural-language prompts, and
  box-assisted SAM3 proposals on 60 validation images. Measure correction time and
  accepted-mask quality. Wait: the CVYO-00 cohort and timed human reviewers.
- [WAIT] **CVYO-02:** Train the core scene-segmentation baseline with three seeds. Measure
  canopy and ground coverage against the frozen SAM3 baseline. Select on validation data only.
  Wait: the 360 reviewed training images.
- [WAIT] **CVYO-03:** Compare IHV-only and public-initialized cluster/trunk instance models.
  Review instance masks, qualify public-data transfer, and measure counts after deduplication.
  Wait: at least 1,000 reviewed cluster masks and 500 reviewed trunk masks.
- [WAIT] **CVYO-04:** Compare visible-symptom crop classifiers with and without public
  pretraining. Keep visual findings separate from confirmed causes and retain unsupported
  fields as unknown. Wait: expert-reviewed crops from at least 30 abnormal and 30 normal vines.
- [WAIT] **CVYO-05:** If fruit detail and expert references permit, compare visible
  color-change estimates for Pinot Noir. Measure error and abstention without equating color
  with maturity. Wait: expert color references.
- [WAIT] **CVYO-06:** Freeze the candidates, score sealed test sets, and compare
  evidence-linked reports with the scout on 400 m. Expand to 800 m only after the applicable
  targets pass. Wait: frozen candidates and a scout baseline on 20 surveyed segments.
