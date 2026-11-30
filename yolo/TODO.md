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
  - [ ] Finish the reference review for the remaining semantic classes and uncertain rig
        boundaries. Compare hardware and trunk errors on other GPS-linked videos. Review all
        visible instances on the 22 pilot frames. Keep September captures in the test split.
        See the
        [GPS cohort trial](TRIALS.md#gps-linked-vineyard-review-cohort-november-19-2026).
  - [ ] Review training and validation proposals for trunks, fruit, posts, and irrigation
        hardware. Check the large canopy-as-fruit proposals, missed trunks, rim detections, and
        rig confusion. Add verified sprinkler positives before measuring sprinkler recall.
  - [ ] Build a reviewed IHV leaf-crop test with healthy and abnormal examples before measuring
        leaf transfer. SAM3 can propose leaf outlines and crops; the classifier predicts source
        disease classes. These are different roles. Do not classify whole vineyard scenes.

- [/] Add label text prompts to the interactive SAM3 workflow.
  - [ ] Finish native polygon conversion and click-only checks. Chrome controls timed out after
        successful text-prompt inference. Confirm preview cancellation and restore local tool
        settings. Use the
        [native text-prompt acceptance](TRIALS.md#sam3-text-prompts-october-9) as the
        reference.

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

- [/] Build the vineyard semantic-to-instance YOLO26 annotation pipeline.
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
    - [ ] Run the sampler Job and verify its S3 manifest plus all 178 PNGs, then create
          `vineyard-semantic-seed-i360-fisheye-20260717-images-v1` and wait for CVAT to report
          its frame count and jobs before starting labels.
    - [ ] Review and correct the candidate masks in CVAT tasks `13`–`16`, then export approved
          semantic labels. Keep the full per-frame S3 masks marked as unreviewed candidates.
    - [ ] Correct and expand the semantic labels across blocks and dates, then measure
          per-class accuracy on a disjoint holdout before approving another YOLO checkpoint.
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

- [ ] Add an explicit CVAT new-pass control for running a later SAM3 model revision on the same
      source and streams. A normal repeat click reopens the completed run.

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
