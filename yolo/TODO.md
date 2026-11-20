# YOLO - Tasklist

## Notes

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Priority Tasks

- Working on: Compare public-only YOLO and SAM3 predictions on unlabeled IHV images.

- [/] Train public-only models from the downloaded labeled datasets, then evaluate on IHV data
  before IHV fine-tuning. See
  [public transfer trials](TRIALS.md#public-only-transfer-trials-november-18-2026).
  - [x] Prepare source manifests, remove augmented copies, and group duplicates before
        splitting. Retain the frozen dataset hashes and corrected physical-leaf grouping.
  - [x] Train separate VineSet trunk and bunch-condition cluster detectors. Both version-3 Jobs
        completed at epoch 30. Retain selected checkpoint hashes, source tests, and the
        qualified trunk recovery selection. Keep prior failed attempts.
  - [x] Train a canonical PlantVillage grape-leaf crop classifier. The version-3 Job completed
        with early stopping at epoch 15 and best epoch 5. Healthy source leaves remain
        training-only, so their recall is unevaluated. All selected checkpoint hashes passed
        storage verification. No model was activated in CVAT.
  - [/] Compare frozen YOLO trunk/cluster detections with independent SAM3 text prompts on the
    same 24 IHV frames. Labels are not a prerequisite for this comparison. Save masks,
    overlays, one-to-one box agreement, counts, and disagreement cases. Treat neither model as
    reference truth. See
    [the comparison trial](TRIALS.md#sam3-comparison-on-unlabeled-ihv-frames-november-18-2026).
    The original CPU run stopped after 9 of 24 frames. The observer captured Pod eviction
    through a node `NoExecute` taint. Retain those outputs and the prepared, unsubmitted
    resume. The first GPU failure has no retained cause, and its retry expired unscheduled. The
    two-frame CPU pilot passed. The user identified a shadow predicted as a trunk and requested
    another video with the camera already facing across the row. The six-frame July 24 block P
    pilot `sam3-yolo-side-on-20261119-v2` completed with both frozen YOLO models and SAM3.
    Artifact checks and qualitative overlay review pass. YOLO misses visible trunks and
    mistakes a person for a cluster. SAM3 still misses visible trunks. Create a small reviewed
    reference set with trunks, posts, shadows, people, and fruit before measuring accuracy. See
    [the side-on trial](TRIALS.md#side-on-video-comparison-november-19-2026).
  - [ ] Save untouched IHV predictions and review false positives and misses. Quantitative IHV
        accuracy requires reviewed references. Keep these images out of IHV fine-tuning. The
        fixed 24-frame fisheye preview is one capture. Add suitable fruit views, reviewed leaf
        crops, and other block/date groups before claiming broader IHV performance. Both
        detectors saved predictions for all 24 frames. Review is incomplete. Inspect trunk
        misses and support-post confusion, and cluster box localization around fruit. The
        public trunk test is much weaker than its small validation group.
  - [x] Prepare the GPS-linked trunk and cluster review pilot. See
        [the GPS cohort trial](TRIALS.md#gps-linked-vineyard-review-cohort-november-19-2026).
        The 22 images from seven videos and 959 SAM3 proposals pass storage checks. Review all
        visible instances and record recurring errors. Keep the September captures for test.
  - [x] Build semantic masks on the same 22 GPS-linked frames with a shadow class. CVAT tasks
        29 to 31 contain 106 verified proposals. See the
        [semantic shadow trial](TRIALS.md#gps-semantic-shadow-trial-november-19-2026).
  - [x] Test automatic cleanup on the 22-frame semantic pilot. Review four oversized sprinkler
        removals, recurring camera-edge flags, and shadow crop differences. See the
        [label cleanup audit](TRIALS.md#semantic-label-cleanup-audit-november-19-2026).
  - [x] Add `camera_rig` to the GPS semantic pilot. Seed seven frames and verify CVAT tasks 32
        to 34. See the
        [camera rig trial](TRIALS.md#semantic-camera-rig-trial-november-19-2026).
  - [x] Complete the targeted rig and hardware review on 22 frames. Correct the selected
        sprinkler, pipe, and large shadow masks. See the
        [reviewed hardware pilot](TRIALS.md#gps-hardware-and-shadow-review-november-19-2026).
  - [ ] Finish the reference review for the remaining semantic classes and uncertain rig
        boundaries. Compare hardware and trunk errors on other GPS-linked videos.
  - [x] Assemble 120 GPS-linked images across 22 visits. Verify the 80 training, 20 validation,
        and 20 test images in CVAT tasks 38 to 40. Keep visits and capture dates within their
        splits. See the
        [expanded cohort](TRIALS.md#expanded-gps-semantic-cohort-november-19-2026).
  - [x] Generate SAM3 drafts on all 98 new images. Verify 438 imported masks on the 84 new
        training and validation images. Keep the 14 new test images clear for independent
        labeling and store their proposals with the frozen run.
  - [x] Finish the 20 test references and score the frozen SAM3 masks. Separate the 14 new
        source-only frames from the six carried frames. See the
        [test accuracy trial](TRIALS.md#gps-semantic-test-accuracy-november-19-2026).
  - [x] Score the public YOLO detectors and SAM3 instance boxes on the 14 GPS test frames with
        source-only labels. See the
        [box scorecard trial](TRIALS.md#gps-yolo-and-sam3-box-scorecard-november-19-2026).
  - [ ] Review training and validation proposals for trunks, fruit, posts, and irrigation
        hardware. Check the large canopy-as-fruit proposals, missed trunks, rim detections, and
        rig confusion. Add verified sprinkler positives before measuring sprinkler recall.
  - [ ] Build a reviewed IHV leaf-crop test with healthy and abnormal examples before measuring
        leaf transfer. SAM3 can propose leaf outlines and crops; the classifier predicts source
        disease classes. These are different roles. Do not classify whole vineyard scenes.

- [x] Define scout-aligned CVAT/YOLO goals and trials from the vineyard report. The
      [November 18 plan](TRIALS.md#planned-scout-report-trials-november-18-2026) records
      independent evaluation, proposed pilot targets, budgets, and report acceptance. The
      experiments remain planned. Follow the execution queue below.

- [x] Separate active README methods from dated trial records. Document reusable seed-import
      and export arguments in [README.md](README.md). Preserve specific inputs and outcomes in
      [TRIALS.md](TRIALS.md).

- [/] Add label text prompts to the interactive SAM3 workflow.
  - [x] Forward the selected label through CVAT's existing interactor API. Preserve separate
        masks, confidence filtering, polygon conversion, and the click-only mode.
  - [x] Check the text and example backend through the HTTP contract with model doubles.
  - [x] Build and deploy both images. Verify real GPU inference through CVAT's interactor API,
        including crop bounds, confidence values, and unchanged annotation state. See
        [SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md](../tmp/tasks/yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md).
        Restore the parked replica count.
  - [x] Verify the native label switch, selected-label request, separate mask previews, and
        confidence filtering in the authenticated Chrome session. Saved annotations are
        unchanged.
  - [ ] Finish native polygon conversion and click-only checks. Chrome controls timed out after
        successful text-prompt inference. Confirm preview cancellation and restore local tool
        settings.

- [ ] Upgrade the CVAT, YOLO, and SAM stack after SAM3 text-prompt acceptance is complete.
  - [ ] Recheck official stable releases. Align the CVAT chart, server, UI, and CLI versions.
        Check compatible Ultralytics, Transformers, PyTorch/CUDA, and SAM checkpoint versions.
        Evaluate SAM 3.1 for video tracking and preserve the image annotation workflow.
  - [ ] Back up CVAT data and record rollback images. Build candidate images in Kubernetes.
        Preserve annotations, cloud storage paths, model provenance, and parked replica counts.
  - [ ] Verify imports, exports, YOLO inference, SAM3 click/text prompts, and native review
        controls before production rollout. Record the final versions and acceptance evidence.

- [ ] Deploy [Label Studio Community](https://labelstud.io/) on Nautilus for the YOLO
      annotation workflow.
  - [ ] Select and pin stable application and Helm chart versions. Configure persistent
        storage, PostgreSQL, HTTPS, authentication, resource limits, and backup/restore.
        Connect the required S3 source paths with read-only access.
  - [ ] Configure image classification and leaf/grape instance segmentation. Connect SAM3
        through a Label Studio ML backend with text, click, and box prompts. Document model
        startup, shutdown, and GPU resource use.
  - [ ] Run a representative annotation pilot. Verify mask editing, separate instances, label
        mapping, and COCO/Ultralytics YOLO segmentation exports through a training data load.
        Record any mask-to-polygon conversion and edition limits. Preserve existing CVAT tasks
        and annotations.

- [x] Restore the repository `make lint` type check for YOLO. The September 27 errors are
      superseded by the October 9 aggregate and fresh repository lint verification. Optional
      dependency, SDK, assignment, argument, annotation, and controller response checks pass.
      See
      [task-status-verification-2026-10-09.md](../tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

- [x] Audit CVAT, SAM3, and YOLO S3 paths and manual scaling after the sorted/unsorted
      reorganization.
  - CVAT storage `1` targets `IHV_UPLOAD/_unsorted/`, storage `3` targets `IHV/SORTED/`, and
    storage `2` targets `_cvat/`. The new M3M creator lists verified March and July sorted
    flights; historical task `6` remains unchanged. The May 27 source is absent from S3.
  - The I360 jobs now fetch the verified sorted Cc source from S3. SAM3 start, gateway
    discovery, stop, and parked CVAT health passed live. Both YOLO checkpoints and provenance
    files remain unstaged, so their services stay at zero.

- [/] Build the vineyard semantic-to-instance YOLO26 annotation pipeline.
  - [x] Establish the YOLO26m-sem semantic-label contract and a reproducible training,
        prediction, and review workflow for canopy, ground/soil, sky/road, and optional
        trellis-row area. Train and infer on the same recorded representation. Use raw-I360
        fisheye when deployment receives fisheye frames. Use paired rectilinear crops/tiles
        when both training and inference use projection.
  - [x] Integrate the semantic workflow with CVAT through the direct serverless-shim route.
        Stage a checkpoint and provenance manifest before advertising reviewed semantic regions
        as a detector. Keep the labels as review candidates. Preserve the existing SAM3
        interactor while CVAT discovers both services from its configured endpoint.
  - [/] Create, review, and export the first block/date-disjoint semantic seed dataset before
    launching YOLO26m-sem training.
    - Live preflight on 2026-07-25 found zero shapes, tracks, and tags in CVAT task `test`; its
      only task label is `SAM3 test mask`. Neither `vineyard-semantic/` on `cvat-backend-data`
      nor a YOLO semantic dataset/checkpoint under `s3://ihv-cenic/_cvat/` exists yet.
    - Created CVAT task `6` (`vineyard-semantic-seed-m3m-202603-202605-202607-v1`) from 180
      rectilinear M3M RGB images: 60 evenly selected images for each of the March, May, and
      July flights. It has the four semantic scene labels, uses image quality 100, and has one
      60-image job per flight.
    - Paused the direct-video raw-I360 seed attempt: CVAT tasks `7` and `8` had zero data,
      jobs, or annotations. Its former 10-second liveness probe interrupted task `7`. Task `8`
      then blocked in CVAT's high-resolution video decoder without reading additional source
      bytes. The importer remains healthy at 4 CPU/8 GiB with its import-only 60-second,
      five-failure liveness window, but it is not the chosen extraction path.
    - [x] Implement the standalone raw-I360 fisheye frame sampler. It fetches the sorted source
          from S3, selects every 300th stream-0 frame, writes 178 lossless PNGs plus source
          metadata to the `_cvat/seed/i360/` S3 prefix, and verifies the published count. The
          CVAT creator imports those explicit remote PNG paths from cloud storage `2` with the
          semantic labels and 60-frame jobs.
    - [ ] Run the sampler Job and verify its S3 manifest plus all 178 PNGs, then create
          `vineyard-semantic-seed-i360-fisheye-20260717-images-v1` and wait for CVAT to report
          its frame count and jobs before starting labels.
    - [x] Run dense SAM3 semantic candidates on both streams of the sorted July 24 P I360
          capture. Both Jobs completed; the verifier checked 28,159 frames per stream and all
          64 segments. CVAT tasks `13` and `14` each contain 96 review images and three jobs,
          with 373 and 377 `auto` masks, respectively. Pixel read-back passed for all four
          labels on a late frame in each stream.
    - [x] Run a second dense pass on both July 24 P I360 streams for pole, fence post,
          grapevine trunk, pipe, grape cluster, human, vehicle, and ground cover; derive dirt
          from the earlier bare-soil candidate. Keep overlapping support classes for human
          review. The GPU batch completed `16/16` shards, the dirt Job completed `64/64`
          segments, and the segment-29 pilot completed. The full verifier checked all 28,159
          frames in each stream for every revised class. CVAT review tasks `15` and `16` have
          780 and 755 `auto` masks. Both have 96 images and three unassigned `new` jobs. One
          stored mask per label and stream matched its S3 candidate pixel for pixel. Repeat dry
          runs proposed zero additional masks. The masks remain unreviewed candidates.
    - [ ] Review and correct the candidate masks in CVAT tasks `13`–`16`, then export approved
          semantic labels. Keep the full per-frame S3 masks marked as unreviewed candidates.
    - [x] Accept the July 17 trial candidates in CVAT tasks `17` and `18` as-is. Jobs `19` and
          `20` are at the completed acceptance stage. The accepted exports contain 12 images
          and 86 masks for stream 0 and 12 images and 76 masks for stream 1. The dense S3 masks
          remain unreviewed candidates. This acceptance does not record visual corrections.
    - [x] Test YOLO26 semantic automatic annotation from CVAT with no operator steps during the
          task. The 11-label technical checkpoint came from those two accepted exports. It is
          staged with a digest and is not promoted. Its stream-1 mIoU was 0.00611, so it cannot
          establish field accuracy. The CVAT menu started the model and showed Ready; native
          automatic annotation mapped all 11 labels on task `19`. Job `21` now has 105 masks
          across its two frames. All 105 masks decoded with valid full-image bounds and
          nonempty foreground pixels. The same CVAT page stopped the model and showed 0/0
          ready. The masks remain candidates for human review.
    - [x] Run the staged YOLO26 semantic trial on CVAT task `15` after manual edits. A gateway
          liveness restart interrupted the first attempt at 26% without saving partial shapes.
          Move blocking inference forwarding off the gateway event loop and deploy two gateway
          replicas. Retry from CVAT with **Clean previous annotations** off. CVAT completed all
          96 frames and added 5,633 `auto` masks. All 794 original shapes, including 14 manual
          and one semi-automatic shape, matched the pre-run backup. All new RLE masks had valid
          bounds and nonempty foreground; 32 sampled masks decoded at 1536 × 1536 pixels. Stop
          the trial from CVAT and verify 0/0 ready. The new masks require human review; this
          technical checkpoint is not promoted.
    - [x] Diagnose the September 26 YOLO false positives and block reuse of its trial
          checkpoint from CVAT. The 12-frame training split has 3,401 labeled cluster pixels
          and no labeled vehicle pixels. On task `15`, 83 predicted cluster masks and 19
          vehicle masks each cover more than a quarter of a frame. The checkpoint remains a
          technical trial; both semantic and instance controls now require reviewed approval to
          start.
    - [x] Remove the 5,633 YOLO trial masks from task `15` after a private S3 backup and
          checksum readback. Task `15` again has 794 shapes; all 794 pre-existing shapes match
          the backup exactly. The CVAT model page shows the semantic trial parked and its Start
          button disabled.
    - [ ] Correct and expand the semantic labels across blocks and dates, then measure
          per-class accuracy on a disjoint holdout before approving another YOLO checkpoint.
    - [x] Let an organization owner or maintainer launch and follow a dense SAM3 pass from CVAT
          without `kubectl` or repository scripts. The action must use the selected source,
          streams, and label profile. It must show preparation, GPU progress, failures, and
          resume state. It must create review tasks and import candidates only after count and
          checksum checks pass. Test this flow on a new source through the CVAT UI before
          calling it ready.
      - On September 26, the CVAT menu launched run `333b4e505dd61d3881f4` for both streams of
        the sorted July 17 P I360 video. Inspection found 2,760 frames in each stream;
        preparation sealed four segments and 12 review images per stream. The UI set two A10
        workers, paused the GPU Job after canopy masks were sealed, and resumed it. Both
        replacement workers reused completed masks. The full verifier checked all 96 mask
        arrays. CVAT tasks `17` and `18` have one `new` review job each, with 86 and 76 `auto`
        masks. Both tasks have all 11 labels; sampled canopy and dirt masks matched stored S3
        pixels. A repeated launch from CVAT reopened the same run without duplicate work.
        Repeating the launch after a launcher update also reopened the completed run without
        starting another preparation Job.
    - [x] Documented the authenticated CVAT CLI setup, credential rotation, organization
          routing, routine task commands, seed-task idempotence, and asynchronous-import
          verification.
  - [ ] Use reviewed semantic predictions as priority regions and candidate masks, not as
        direct instance labels. Record uncertainty. Select samples across block, date,
        lighting, and growth stage for the next review cycle.
  - [ ] Define the separate YOLO26m-seg instance-label contract for operational objects such as
        individual vines, trunks, grape clusters, trellis posts, and disease regions. Require
        manual review of every instance mask before it enters the instance-training split.
  - [ ] Validate semantic and instance checkpoints by block and capture date, never by adjacent
        video frames. Promote only the measured checkpoint that meets per-class review
        thresholds.
  - [ ] Deploy the promoted YOLO26m-seg checkpoint as a fixed-label, unattended CVAT detector
        through the supported direct serverless-shim route. Retain model provenance, label map,
        threshold, and checkpoint digest beside every batch annotation result.

- [x] make Insta360 `.insv` source files task-ready in CVAT: register the MP4 container MIME
      type and expose the authoritative IHV CephFS source hierarchy read-only to the server and
      workers

- [x] We launched the yolo-jupyterhub container and the notebooks aren't visible in the
      jupyterhub interface; investigate and fix
  - The rebuilt and published image packages all three tracked workflows in
    `/usr/local/share/ihv-notebooks`. Its single-user startup command links that directory to
    `/home/jovyan/ihv-notebooks` for JupyterLab. The live baseline-resource smoke Pod verified
    every notebook, required package, `jupyterhub-singleuser`, and both data mounts.
  - There was no live single-user YOLO Pod to stop and respawn. Respawn existing user servers
    once to load the immutable image contents. The profile always pulls `latest`.

- [x] Add a CVAT source-stream selection and deterministic extraction workflow for multi-stream
      MP4 and Insta360 inputs.
  - Keep CVAT upstream. Let an organization owner or maintainer select a video under
    `IHV/SORTED/` or `IHV_UPLOAD/_unsorted/` in the CVAT workflow. List its `ffprobe` video
    streams and show a preview for each stream. Let that user select one or both streams and a
    label profile.
  - Run extraction in a bounded Kubernetes Job from the selected S3 source to CVAT-owned
    writable storage. Record the source identity, stream index, `ffprobe` metadata, command
    profile, output digest, and CVAT task ID in a manifest. Reuse a matching verified output.
  - Start the dense video SAM3 pass from the same CVAT workflow. Show queued, preparing,
    running, verifying, importing, ready for review, and failed states. Expose safe pause,
    resume, and parallel worker controls without requiring cluster commands.
  - Create one review task per selected stream. Check every source frame and mask artifact
    before import. Keep dense masks marked as unreviewed candidates until human correction. A
    repeated launch must resume the same run and must not duplicate tasks or annotations.
  - Prove the workflow on a fresh dual-stream source using only the CVAT UI. Confirm the
    selected S3 path, both frame counts, review task links, imported label IDs, and recovery
    after a worker interruption.
  - The September 26 sorted July 17 P I360 trial met these checks in run
    `333b4e505dd61d3881f4`. CVAT links to tasks `17` and `18`. Each has 12 frames and one `new`
    review job. The masks remain unreviewed candidates.

- [ ] Add an explicit CVAT new-pass control for running a later SAM3 model revision on the same
      source and streams. A normal repeat click reopens the completed run.

- [x] Reduce CVAT's idle resource footprint without weakening active annotation capacity.
  - Helm revision 21 keeps the server and persistent chunk/export workers at the 1-CPU/2-GiB
    baseline. The single import worker uses 4 CPU/8 GiB. The default two concurrent 36-frame
    chunks for a 3840x3840 I360 video OOM-killed its former 2-GiB process. Its 10-second
    liveness check can time out while decoding. A post-Helm, import-only patch permits a
    60-second check and five failures without weakening the other workers. The server's
    colocated nginx sidecar fits within the full Pod's 1 CPU/2 GiB request and 1.2 CPU/ 2.4 GiB
    limit. The `.insv` startup hook uses the standard MIME registry without importing CVAT
    before Django is ready. SAM3 stays at zero until explicitly scaled for an annotation
    session.

- [x] Keep task pages readable while a large CVAT video import is still assigning its media
      type.
  - CVAT 2.69's `data/meta` handler left its local `media` variable undefined during this
    transient state, returning HTTP 500 even though the import RQ worker remained healthy. The
    tracked startup hook now returns valid empty metadata only for that exact state and
    preserves DRF action routing. Server-only Helm revision 21 rolled the API without
    interrupting the active import worker.

- [x] deploy CVAT to cluster in ihv-cenic namespace; see
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      and
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      for reference

- [x] mirror sam3 from <https://huggingface.co/facebook/sam3> to
      s3:/ihv-cenic/\_cvat/models/sam3 and wire into cvat deployment; refer to
      <https://docs.cvat.ai/docs/administration/community/advanced/installation_automatic_annotation/>
  - [x] mirrored SAM3 in-cluster to `s3://ihv-cenic/_cvat/models/sam3/`
  - [x] retired the standalone native builder assets after replacing the dashboard API with the
        direct serverless gateway
  - [x] kept the deployed CVAT/SAM3 workaround as the active annotation path
  - [x] closed the native Nuclio cutover follow-up; revisit it only if cluster support is added
  - [x] moved the canonical model prefix to `s3://ihv-cenic/_cvat/models/sam3/` and retained
        versioned delete markers at the former `models/sam3/` keys
  - [x] restored the tracked shim source, image Dockerfile, deployment manifest, and CVAT
        serverless endpoint configuration
  - [x] mounted `ihv-data-cephfs` and `cvat-backend-data` read-only in the shim, synchronized
        the model directly from S3 to node-local storage, and excluded incompatible pre-sm_75
        GPUs
  - [x] validated CVAT-to-shim discovery and a live box-prompt SAM3 mask invocation

- [x] create a YOLO container and jupyter notebook for training and inference; add to the
      ihv-cenic jupyterhub deployment
  - [x] configured it to mount the CVAT and IHV CephFS volumes for data access
  - [x] built and published `yolo-jupyterhub:latest` in-cluster
  - [x] deployed the profile through the live `jhub` Helm release
  - [x] validated the image packages and mounted paths with `pod/yolo-jh-env-check`
  - [x] referred to
        <https://docs.ultralytics.com/integrations/jupyterlab#how-do-i-handle-common-issues-when-working-with-jupyterlab-and-yolo26>
        and update/enhance the notebook with anything useful for training and inference
  - [x] added this notebook <train-yolov8-object-detection-on-custom-dataset.ipynb> to the
        JupyterHub deployment. Confirm all dependencies are installed and the notebook runs
        successfully
  - [x] added this notebook
        <https://www.kaggle.com/code/glennjocherultralytics/ultralytics-yolov8-notebook> to the
        JupyterHub deployment. Confirm all dependencies are installed and the notebook runs
        successfully

- [x] create a SAM3 container and jupyter notebook for training and inference; add to the
      ihv-cenic jupyterhub deployment
  - [x] configured it to mount the CVAT and IHV CephFS data paths for data access
  - [x] mounted the namespace `huggingface-token` Secret for gated
        <https://huggingface.co/facebook/sam3> access
  - [x] built and published `sam3-jupyterhub:latest` in-cluster
  - [x] deployed the profile through the live `jhub` Helm release
  - [x] validated the image packages, AutoModel/AutoProcessor imports, mounted paths, and token
        file with `pod/sam3-jh-env-check`

## Scout-report trial execution

All trials below remain planned. Use the protocol, proposed targets, and result-record rules in
[TRIALS.md](TRIALS.md#planned-scout-report-trials-november-18-2026).

- [ ] **CVYO-00:** Agree report fields and expert references. Assemble the reviewed 600-image
      cohort and 20 surveyed segments. Version the pilot label profiles, implement compatible
      exports, and freeze independent split groups before training.
- [ ] **CVYO-01:** Compare selected-label text, fixed natural-language prompts, and
      box-assisted SAM3 proposals on 60 validation images. Measure correction time and
      accepted-mask quality.
- [ ] **CVYO-02:** Train the core scene-segmentation baseline with three seeds. Measure canopy
      and ground coverage against the frozen SAM3 baseline. Select on validation data only.
- [ ] **CVYO-03:** Compare IHV-only and public-initialized cluster/trunk instance models.
      Review instance masks, qualify public-data transfer, and measure counts after
      deduplication.
- [ ] **CVYO-04:** Compare visible-symptom crop classifiers with and without public
      pretraining. Keep visual findings separate from confirmed causes and retain unsupported
      fields as unknown.
- [ ] **CVYO-05:** If fruit detail and expert references permit, compare visible color-change
      estimates for Pinot Noir. Measure error and abstention without equating color with
      maturity.
- [ ] **CVYO-06:** Freeze the candidates, score sealed test sets, and compare evidence-linked
      reports with the scout on 400 m. Expand to 800 m only after the applicable targets pass.
