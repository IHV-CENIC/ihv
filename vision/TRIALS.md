# YOLO trial records

These records preserve specific inputs, methods, results, and limits from earlier work. Task
IDs, storage IDs, Job names, and S3 keys identify those trials. They are not defaults for a new
dataset. Use [README.md](README.md) for active methods and generic command syntax. Track
remaining work in [TODO.md](TODO.md). Dated observations do not prove current live state.

## Public-only transfer trials, November 18, 2026

The next experiments train on downloaded public labels, then examine transfer to IHV imagery
**before IHV fine-tuning**. They precede the larger reviewed-IHV program below. The 600-image
cohort is not a prerequisite for source-only training or exploratory IHV predictions.

Live storage checks confirmed the VineSet and bunch-condition archives and the canonical
PlantVillage raw-color grape subset. The earlier inventory counted about 9,500 trunk images,
10,000 bunch images, and 4,062 grape-leaf images. Augmentation and repeated representations
make those counts larger than the independent populations. Preparation records the selected
originals and actual split counts rather than treating all copies as new observations.

| Trial  | Public supervision                   | First model and transfer question                                                                                                                                                      |
| ------ | ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| PUB-01 | VineSet Pascal VOC trunk boxes       | A separate `YOLO26n` detector. Does it find visible vine trunks in IHV frames, including difficult views and support posts?                                                            |
| PUB-02 | Bunch-condition YOLO boxes           | A separate `YOLO26n` detector with optimal/damaged collapsed to `grape_cluster`. Does it find whole clusters in IHV imagery? These are not individual-berry labels.                    |
| PUB-03 | PlantVillage grape class directories | A `YOLO26n-cls` crop classifier with the four source classes. Do source label predictions transfer to reviewed IHV leaf crops? It does not locate leaves or confirm a field diagnosis. |

The initial budget is one seed, 17, and up to 30 epochs per model. Use 960-pixel detector
inputs and 224-pixel leaf crops, then retain the actual resolved runtime, batch size, and
stopping point. This is a first transfer screen, not the three-seed IHV fine-tuning comparison.

Keep the detectors separate. A source that labels trunks does not necessarily label clusters,
and vice versa. Merging those images into one exhaustively labeled two-class dataset would turn
unlabeled target objects into false background.

Use unaugmented RGB originals for the first detector baselines. Keep VineSet capture-number
groups together, with the Figueiredo filename family held out. Keep bunch capture-time groups
together instead of trusting the archive's augmented train/test folders. Check decoded-image
duplicates across groups. Record source-validation limits because these groups do not prove
independent vineyard sites or seasons.

Use one PlantVillage representation, with its physical-leaf mapping. Quarantine unmapped images
of classes that enter source validation/test. Keep an entire class training-only if too few
mapped physical leaves support independent splits. If a source class lacks validation/test
examples, report that gap and avoid a complete four-class accuracy claim. Keep source license
and attribution attached to each prepared dataset and model.

The transfer sequence is:

1. Freeze source manifests and splits, train, and retain source validation/test results.
2. Run the frozen weights on a fixed IHV sample without updating them. Record source capture,
   projection, frame/crop coordinates, thresholds, and predictions. Include empty scenes and
   difficult lighting, occlusion, and camera conditions.
3. Inspect overlays and crop predictions. Treat them as qualitative transfer evidence until
   independent IHV boxes and leaf references are reviewed. Leaf inference requires suitable
   crops, not whole vineyard scenes.
4. Measure IHV precision/recall, count errors, leaf-class confusion, and abstention where the
   references support them. Retain the unchanged source-only results before any fine-tuning.
5. Use failures to design a separate IHV adaptation trial. Reserve a new final holdout if these
   inspected images guide training or selection. Do not spend the sealed report-pilot test set
   on exploratory frame selection.

### Prepared sources and submitted runs

CPU preparation completed as `yolo-public-prepare-20261118-v2`. The initial CPU Job was
cancelled while pulling the larger training image. The corrected leaf preparation completed as
`yolo-public-leaf-prepare-20261118-v3`, with a separate `source-leaf-v2/leaf/` dataset prefix.
The earlier leaf preparation remains unused by training.

| Trial  | Training images | Validation images | Test images | Submitted GPU Job               |
| ------ | --------------: | ----------------: | ----------: | ------------------------------- |
| PUB-01 |             294 |                10 |         110 | `yolo-public-trunk-20261118-v1` |
| PUB-02 |             489 |                41 |         115 | `yolo-public-bunch-20261118-v1` |
| PUB-03 |           3,342 |               332 |         388 | `yolo-public-leaf-20261118-v1`  |

All three GPU Jobs were Pending at the recorded check. The scheduler reported no available
compatible GPU capacity. Submission is not completed training, and no source or IHV model
accuracy result is available yet. The small trunk validation portion is one capture-number
group, so checkpoint selection and source scores will need cautious interpretation.

The leaf split includes 423 healthy images in training and zero in validation/test. Its source
evaluation can assess the three represented disease classes, not healthy-leaf recall or full
four-class performance. Retain the class counts with every source score.

Each submitted Job checks a frozen prepared-archive SHA256:

- PUB-01: `cbae4e559ac42637802918eadca1d7aa74ad9353a67d7793c806d3f16d23eed8`.
- PUB-02: `b5adcd6260bbfa7cdc6e7949fab2e96cfbeb6f8e73c0e469982de50b4f607d8b`.
- PUB-03: `05666fb49bab3769ab390cbaee7921617336132e8480415c8784cafb66cd29da`.

The image-only IHV preflight also completed. It preserved 24 frames from the earlier July 17
archive, using both camera streams without their annotation labels. This is a qualitative
fisheye transfer screen from one capture, not an independent block/date benchmark. A viewed
frame contains useful trunk context but insufficient leaf detail for disease classification.
Fruit visibility and leaf-crop suitability need review. Do not infer those fields from an
unsuitable whole scene.

Dated inputs and evidence are under `tmp/tasks/yolo/public-transfer-2026-11-18/`. Prepared
data, runtime inputs, and experiment outputs use
`s3://ihv-cenic/_cvat/yolo/trials/public-transfer-20261118-v1/`. The `ihv-inputs/manifest.json`
records image lineage and hashes. The `runtime/` inputs retain the dated scripts and submitted
manifests. This prefix is separate from active CVAT models. No checkpoint is promoted by these
trials. Runtime training, IHV inference, and prediction review remain open in the execution
queue.

### Recovery status check, November 18, 2026

The initial trunk run saved 20 of its 30 planned epochs before the Job failed. The Pod and
application failure record were unavailable at this check, so its termination cause remains
unknown. The saved source-validation CSV reports precision 0.94326, recall 0.90, mAP50 0.96324,
and mAP50-95 0.54601 at epoch 20. These scores use only 10 public validation images from one
capture-number group. They are neither a completed source-test result nor IHV accuracy.

The initial leaf run failed allocating PyTorch shared memory. The cluster run stalled with the
same worker error before a saved epoch. Its container had the default 64 MiB `/dev/shm`. The
retry templates mount a dedicated 2 GiB memory volume there. This configuration change still
needs qualification by successful training.

All three version-2 Pods were rejected before their containers started on
`nautilus-ext-gpu01.fullerton.edu`. The device plugin reported a lost GPU while allocating
devices. The version-3 Jobs exclude that exact node through required node affinity. No shared
node configuration or unrelated workload was changed.

The latest submissions are `yolo-public-trunk-20261118-v3`, `yolo-public-bunch-20261118-v3`,
and `yolo-public-leaf-20261118-v3`. All were Pending at the latest check. Source dataset
hashes, seed, model sizes, input sizes, and 30-epoch budgets remain unchanged. Output goes to
each class's `attempt-v3/` prefix, preserving prior attempt artifacts.

The trunk continuation pins the saved epoch-20 checkpoint SHA256
`11aed9a1ce157122f681393a5c3f4608cb0bedd6c55aa316bb68b003ababe305` and the corresponding CSV
SHA256 `c4dfacc8d10c26493364edd2093e787d0e11b9a709b12801965394295e1ff5e3`. It checks that both
represent epoch 20 before resuming the remaining budget.

The earlier best-validation checkpoint was not archived. Recovery therefore compares the
available epoch-20 checkpoint, resumed final checkpoint, and any new best checkpoint using
source validation mAP50-95. It records every candidate's hash and score, then publishes
`selected.pt` before source-test scoring. This recovers a qualified choice among available
weights, not the missing historical winner. Future progress uploads retain both last and best
weights.

Recovery inputs and evidence are under `tmp/tasks/yolo/public-transfer-2026-11-18/retry-v2/`.
Version-3 runtime inputs are also retained under the experiment's `runtime/` prefix. Training
completion, resumed epoch count, checkpoint selection, source-test scores, and IHV prediction
review remain pending.

### Completed public baselines, November 18, 2026

All three version-3 training Jobs completed successfully. The dedicated shared-memory setup and
node exclusion supported actual training. The trunk continuation retained 30 CSV epoch records,
and the cluster model also reached epoch 30. Leaf training stopped at epoch 15 after 10 epochs
without improvement; its best checkpoint was from epoch 5.

These are held-out **public-source test** results, not IHV accuracy:

| Model           | Test images |      Precision |         Recall |          mAP50 |       mAP50-95 | Classification top-1 |
| --------------- | ----------: | -------------: | -------------: | -------------: | -------------: | -------------------: |
| Vine trunk      |         110 |         42.15% |         35.65% |         27.17% |          8.44% |       Not applicable |
| Grape cluster   |         115 |         91.98% |         97.46% |         97.10% |         78.01% |       Not applicable |
| Grape leaf crop |         388 | Not applicable | Not applicable | Not applicable | Not applicable |               99.23% |

The trunk source-test result is substantially weaker than the earlier 10-image validation
result. The held-out Figueiredo filename family is a different source group from the training
images. Inspect that gap before claiming transfer or treating the earlier validation score as
representative. The cluster result is promising within its public source and grouped split; it
does not establish IHV fruit detection quality.

The leaf test contains 128 Black rot, 160 Esca/Black Measles, and 100 Leaf blight images. It
has zero healthy images. Its 99.23% top-1 result therefore covers those three represented
source classes; healthy-leaf recall and full four-class performance remain unevaluated. It is
not a diagnosis result on field foliage.

Recovery selection compared the epoch-20 trunk checkpoint and resumed best/last weights on
source validation only. The selected new best had validation mAP50-95 0.57528, versus 0.54487
for the recovered epoch-20 checkpoint. Source-test scoring followed that selection. The
selected checkpoints were read back from storage and matched these SHA256 values:

- Trunk: `db6a959b7b48cbeab4a92de6b36bc9a4d80684a0a3439beb71ce3231a67f0cb2`.
- Cluster: `f38e31a1676e71d6165e89982a3886e8a3d88b44f1846e0a33385faca0ea526d`.
- Leaf: `df41bcfcf7248142af6f134613704dfbdd2a947cb97b27a723c9b6fd0640f54e`.

Each model's `attempt-v3/result.json` retains the metrics and provenance, with `selected.pt` as
the selected model artifact. No checkpoint was activated in CVAT.

Both detectors saved overlays and predictions for all 24 IHV preview frames at confidence 0.25.
The trunk model emitted 31 boxes across 13 frames; the cluster model emitted three boxes across
three frames. These are raw prediction counts across repeated views, not unique vine counts or
accuracy measurements. A viewed trunk overlay finds foreground trunks but also needs review for
misses and possible support-post confusion. A viewed positive cluster overlay includes visible
fruit in a box that also covers a large foliage region. Review localization against independent
object boxes before using these predictions for measurements.

IHV accuracy remains unmeasured. Review the remaining overlays against independent boxes,
collect suitable fruit views, and prepare reviewed close-up leaf crops with healthy references.
Keep the fixed exploratory preview separate from the final report-pilot holdout if it guides
later training. Results, integrity checks, and sampled overlays are retained under
`tmp/tasks/yolo/public-transfer-2026-11-18/completed-status/`.

### SAM3 comparison on unlabeled IHV frames, November 18, 2026

Compare the frozen public-only YOLO models with independent SAM3 text-prompt predictions on the
same 24 IHV preview images. This first comparison does not require a large labeled IHV dataset.
Its outputs are model agreement, differences, and examples for human inspection. Neither model
is reference truth, so agreement cannot establish accuracy or a model winner.

Freeze `grapevine trunk` and `grape cluster` as the SAM3 prompts before inference. Use each
full source image without YOLO boxes or human clicks as SAM3 input. Keep the previously saved
YOLO boxes at confidence 0.25. SAM3 uses its mirrored Hugging Face weights and the pinned SAM3
notebook runtime. Preserve model-file versions, hashes, runtime versions, image hashes, and
prompt/threshold settings with the result.

The comparison uses these fixed rules:

- Primary SAM3 score cutoff 0.50 and binary-mask cutoff 0.50. Retain candidates from score 0.05
  and report sensitivity at 0.25, 0.50, and 0.75. YOLO and SAM3 confidence scores are not
  calibrated to each other, so equal numeric cutoffs would not establish equal operating
  points.
- Derive a tight box from each nonempty SAM3 instance mask. Compare those boxes with YOLO boxes
  in the original image coordinates. YOLO supplies no masks in these trials, so this is
  object-finding and box agreement, not a segmentation-IoU comparison.
- Use deterministic maximum-cardinality one-to-one matching at box IoU at least 0.50. Report
  matched pairs, model-only boxes, pair IoUs, and raw counts per frame and class. Do not rename
  model-only predictions as false positives or false negatives without reviewed references.
- Symmetric object agreement is twice the matched count divided by both models' total box
  count. If both return nothing, object agreement is undefined rather than perfect. Inspect
  matches, jointly empty frames, and disagreements because both models can miss the same
  objects.
- Keep repeated views within their original capture group. These are 24 views of one capture,
  not 24 independent vines or evidence of generalization across vineyard blocks.

Leaf classification needs a different test. SAM3 proposes leaf outlines; the public leaf model
classifies leaf crops. SAM3 disease-like text masks are not diagnoses or reference disease
labels. Use SAM3 for crop extraction where image detail permits, then inspect classifier
outputs separately. Small reviewed samples can establish a later accuracy check; the larger
report-pilot cohort remains a separate milestone.

The isolated GPU Job is `sam3-yolo-public-compare-20261118-v1`. Dated inputs, the frozen
24-frame plan, and seven passing matching-contract checks are under
`tmp/tasks/yolo/sam3-public-comparison-2026-11-18/`. Outputs use
`s3://ihv-cenic/_cvat/yolo/trials/public-transfer-20261118-v1/sam3-comparison-v1/`. No CVAT
annotations, service scaling, or trained YOLO weights are changed. The Job is queued with a
retained `FailedScheduling` condition at submission. GPU completion and comparison review
remain pending.

### Failed comparison attempt and logged retry, November 18, 2026

The first comparison Job later failed with `BackoffLimitExceeded`. Its Pod and events had
already been removed at inspection. No summary or progress object existed under its comparison
prefix, and the expected Job/Pod failure-log prefixes contained no bundles. The retained Job
does not identify a cause. Do not attribute this failure to GPU capacity, model code, or
dependencies without further evidence. No comparison result was produced.

The exact pinned SAM3 notebook image passed a CPU preflight as
`sam3-yolo-preflight-20261118-v3`. Imports of boto3, NumPy, Pillow, Torch, Transformers,
`Sam3Model`, and `Sam3Processor` succeeded. The runtime reports Torch `2.11.0+cu128` and
Transformers `5.15.0`. This qualifies imports only, not CUDA inference or model initialization.
It does not establish the historical failure's cause.

The new GPU Job is `sam3-yolo-public-compare-20261118-v2`. Its worker, model image, model
inventory, image plan, prompts, cutoffs, and matching method are unchanged except for an
isolated `sam3-comparison-v2/` output prefix. The retry mounts the pinned shared failure
runtime and runs through its Python logging wrapper. Command logs are redacted and persisted to
`_logs/job/ihv-cenic/sam3-yolo-public-compare-20261118-v2/` on failure. Alerts are disabled.
Command-only capture needs no Kubernetes service-account token.

A bounded local observer waits for CPU success before submitting that GPU Job. It retains
allowlisted Pod conditions, placement, and container termination details every 15 seconds.
Observation ends on completion, failure, or its timeout. A transient API failure can still stop
this observer; future revisions should retry within the deadline and retain bounded stderr. The
GPU Job itself continues independently after submission.

The CPU preflight passed, and the observer submitted the GPU retry. At the latest check it was
Pending with a retained `FailedScheduling` condition. The three completed YOLO models are
unchanged. Ten existing failure-wrapper tests, Python syntax, resource-ratio checks, server dry
runs, and both review axes pass. Actual GPU inference, comparison artifacts, and review remain
pending.

Diagnostic inputs, CPU logs, observer history, and verification records are under
`tmp/tasks/yolo/sam3-public-comparison-2026-11-18/retry-v2/`. The active observer writes
`pipeline-status.json` and `evidence/pod-history.jsonl` there. The retry's frozen inputs are
retained under its S3 `inputs/` prefix.

### Queue timeout and separate execution budget, November 19, 2026

The version-2 comparison failed with `DeadlineExceeded` at `2026-11-19T07:29:03Z` after its
three-hour Job deadline. The retained observer history contains 442 Pod samples: all Pending,
with no assigned node or started container. No progress, summary, or failure bundle was saved.
This attempt expired in the scheduling queue; it never ran comparison inference.

Resubmit as `sam3-yolo-public-compare-20261119-v3`. Keep the model image, frozen inputs,
prompts, thresholds, matching method, resource requests, and failure logging unchanged. Use a
24-hour overall Job deadline and a separate one-hour Pod deadline after kubelet acknowledgment.
The latter includes image pulling, initialization, and inference, while the longer overall
window permits more time to obtain a GPU. See the
[Pod deadline and StartTime definitions](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/).
Neither limit guarantees scheduling or successful inference.

Outputs use the isolated `sam3-comparison-v3/` prefix under the same public-transfer
experiment. Inputs and the bounded observer are retained in
`tmp/tasks/yolo/sam3-public-comparison-2026-11-18/retry-v3-2026-11-19/`. Resource-ratio and
server checks pass. GPU execution and comparison results remain pending. The three trained YOLO
checkpoints are unchanged.

An additional CPU pilot, `sam3-yolo-cpu-pilot-20261119-v1`, uses fixed positions 0 and 12 from
the same 24-frame plan. It preserves the prompts, model weights, score thresholds, and matching
method, but runs FP32 inference on eight CPU threads. Results are a two-frame first look, not
completion of the full GPU comparison or a cross-hardware speed benchmark. Outputs use
`sam3-cpu-pilot-v1/`. The Job has a 30-minute overall window and a 20-minute on-node limit. Its
wrapper retains failure logs. The pilot completed successfully, with 91.88 seconds of
comparison processing after model loading.

At the frozen primary cutoffs, the two pilot frames contained four YOLO trunk boxes and no SAM3
trunk masks, and zero YOLO cluster boxes versus three SAM3 cluster masks. There were no matched
pairs. At SAM3 score 0.25 there were 33 trunk candidates and one matched trunk pair. These
differences show sensitivity to thresholds and model outputs, not which model is accurate.
Scores are not calibrated across models. A pilot overlay was opened for inspection; it remains
unreviewed reference data.

The full CPU Job `sam3-yolo-cpu-compare-20261119-v1` is running on the original 24 images. It
uses the same FP32 model, prompts, cutoffs, and matching rules, with eight CPU threads, a
two-hour overall window, and a one-hour on-node cap. Outputs use `sam3-cpu-comparison-v1/`. The
duplicate GPU retry was cancelled while still unassigned after the CPU route proved viable.
Full comparison completion and review remain pending.

### CPU resume and overlay review, December 5, 2026

Job `sam3-yolo-cpu-resume-20261205-v1` completed frames 9–23 under `sam3-cpu-comparison-v2/`.
It kept the frozen plan, model files, prompts, cutoffs, and matching rule. It first checked the
nine inherited frames against the plan. Those 36 files are byte-identical to the
`sam3-cpu-comparison-v1/` originals. Inference for 15 frames took 525 seconds on 8 CPU threads.

| Class at primary cutoffs | YOLO | SAM3 | Matched |
| ------------------------ | ---: | ---: | ------: |
| Trunk                    |   31 |   19 |       3 |
| Cluster                  |    3 |   49 |       0 |

A visual review of all 24 overlays found these patterns:

- Both models miss many visible trunks. YOLO boxes short lower trunk segments and misses the
  longest near trunks in 9 frames. SAM3 finds trunks in 6 frames, often the near trunks that
  YOLO misses.
- Neither model finds trunks in frames tilted 45° or more.
- Most support stakes get no box or mask. One YOLO box and one SAM3 mask sit on rusty stakes.
- All three YOLO cluster boxes are false positives: one person and two whole canopies. The SAM3
  cluster masks mostly sit at the canopy base on visible dark fruit, with 24 in one frame.

These are model disagreements on one capture, not accuracy. Reviewed references remain needed
before any accuracy claim. [Overlay review](../tmp/tasks/yolo/sam3-review-1205/README.md)

## Planned scout-report trials, November 18, 2026

This plan implements the vision goals in the
[IHV-CENIC Vineyard Data Analysis report](https://docs.google.com/document/d/1bQvjROnJy6dh29QKt2C_ILJaKQtkqzmzKNYvpvTP8lw).
Every trial below is **planned**. No training, annotation approval, or model promotion is
recorded by this plan. The November 18 check found no newer CVAT/YOLO training result in the
trial records or retained cluster Jobs. Backup, import, and infrastructure Jobs are not
training experiments. The September technical checkpoint was then the last documented YOLO
training result.

### Goal and first milestone

Produce block/date reports comparable to the consultant's reports, then cover more vineyard
with the same or better measured quality. Link findings to supporting evidence: imagery, sensor
readings, field observations, and source records. A mask score alone cannot qualify a scouting
report.

The first deliverable is a paired pilot report covering **20 surveyed row segments of 20 m**,
or 400 m of unique row length. Match existing imagery to scout visits where possible. New
paired captures should occur within 24 hours of the reference visit, with intervening work or
weather changes recorded. An unmatched capture cannot establish agreement with that visit.

The values below are proposed pilot targets, not achieved results or established agronomic
tolerances. Freeze the field definitions and targets with the domain reviewer before scoring.
Changing them creates a new protocol version and retains the earlier outcome.

| Output                              | Proposed pilot target                                                                                                                                                   |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Canopy and ground coverage          | Per-class IoU at least 0.75. Mean absolute coverage error at most 5 percentage points within the visible, labeled region.                                               |
| Visible cluster and trunk detection | Precision and recall each at least 0.90 at box IoU 0.50. Report each class and hard-condition stratum separately.                                                       |
| Reviewed instance outlines          | Mean mask IoU at least 0.75 for matched objects. Report missed and extra objects separately.                                                                            |
| Visible cluster count               | Mean absolute error at most 2 clusters per 20 m segment, after repeated-view deduplication. This is visible count, not total yield.                                     |
| Visible symptom flags               | Precision and recall each at least 0.90. Target at least 0.95 recall for expert-defined high-priority findings.                                                         |
| Visible color-change fraction       | Mean absolute error at most 10 percentage points against the agreed expert reference. Do not equate color alone with physiological maturity.                            |
| Report traceability                 | Every factual finding has a source reference, place, time, and measurement/observation status. No invented diagnoses, quantities, or missing readings.                  |
| Report agreement                    | Compare precision and recall with the adjudicated scout baseline. Proposed noninferiority margin: 5 percentage points. Report uncertainty and all high-priority misses. |
| Expanded coverage                   | After the matched pilot passes, analyze at least 800 m with the same quality targets. Measure unique usable row length, not image count or overlapping footage.         |

The small pilot provides descriptive estimates. It cannot establish statistical equivalence
across a season. A broader accuracy claim needs more independent block/date groups and a
sample-size plan based on observed variation. Missing classes or insufficient reference cases
remain unevaluated, rather than passing by default.

### Shared data, labels, and evaluation rules

Start with **600 rectilinear ground-view RGB images**: 360 training, 120 validation, and 120
sealed test images. Collect the training portion from at least six capture groups spanning
three blocks and three dates. Use at least two separate capture groups for validation. The test
portion should cover four block/date groups: two different blocks on two dates, with those test
blocks and dates absent from both training and validation. If that cohort is unavailable, keep
data assembly open rather than substituting adjacent frames or the other camera stream.

Use six representative test images for each of the 20 surveyed segments. Spread them across the
segment and available canopy views. Record what each view can actually observe. Frame sampling
alone does not establish complete segment coverage.

- Group whole source captures before splitting. Keep both streams, projections, crops, repeated
  views of the same vine, and augmentations together. Exclude duplicate physical scenes across
  splits, including public-data derivatives.
- Use one recorded projection, field of view, and image geometry for this first cohort. Keep
  raw fisheye and overhead drone images in separate experiments. Existing CVAT tasks `13`–`18`
  provide candidate references, not an independent test set or automatically valid masks for
  projected images.
- Double-label 60 training/validation images to resolve the annotation guide and reviewer
  disagreements. Create test references independently, seal them, and keep them outside prompt,
  threshold, checkpoint, and model selection.
- Proposed core scene classes are `canopy`, `bare_soil`, `ground_cover`, and `sky`. Keep object
  IDs for `grape_cluster` and `vine_trunk`. Store green/purple/mixed/unknown color as
  attributes, not new cluster classes. Distinguish vine trunks from support posts.
- Version the new pilot profiles before export. Do not overwrite the maintained scene or
  11-label candidate schemas. The current semantic converter checks exactly 11 labels. A
  configurable pilot-schema/export path is a prerequisite, not an existing capability.
- Keep uncertain, occluded, and unannotated pixels ignored at 255. Define overlap priority and
  background explicitly. Derive semantic maps from reviewed masks without discarding the
  original instances. Image class labels and boxes are not pixel-level truth.

Use validation data for all selection. Freeze all pilot arms before opening the test results.
CVYO-06 performs the sealed evaluations and reuses those predictions for report scoring. Record
per-class results and lighting, occlusion, color, camera, and date strata. Report denominators
and uncertainty by independent capture/segment group. If test errors enter training or guide
selection, retire that test version and collect a new holdout.

### Trial sequence

#### CVYO-00: Report contract and reviewed cohort

**Question:** Can our captures and reference observations support each proposed report field?

Create a crosswalk for block/variety, growth stage, visible symptoms, severity, canopy
condition, and suspected causes. Record each field's unit, denominator, spatial support,
source, and confirmation requirement. Unsupported fields stay absent or unknown. Define a
high-priority finding with the domain reviewer before labeling.

Assemble the 600-image manifest and 20-segment reference survey. Freeze the profile IDs,
projection settings, overlap rules, and train/validation/test group lists. Record source
hashes, parent captures, CVAT task/job IDs, label revisions, and reviewer decisions. Add the
required pilot export support through the existing converter and validation owners before
training.

**Exit:** Every selected image has source/location/time lineage and a split. Every report field
has an observable reference or an explicit exclusion. All masks are reviewed, and leakage,
geometry, label-map, and export checks pass. Do not reuse the as-is September trial acceptance
as evidence of corrected labels.

#### CVYO-01: SAM3 annotation-efficiency comparison

**Question:** Which prompt workflow produces accurate labels with the least correction time?

Use the same 60 validation images and unchanged SAM3 checkpoint. Compare selected-label text, a
fixed natural-language prompt map, and box-assisted proposals. Use the same starting state for
each arm and counterbalance reviewer order. Measure missed/extra objects, mask IoU, and active
human seconds per accepted mask. Keep dataset assembly and test images separate.

**Exit:** At least 25% lower median correction time than box-assisted labeling, with no worse
final label quality. Score accepted masks against an independent reviewer reference. Record
per-class failures even if no arm wins. This is an annotation trial, not SAM3 fine-tuning.

#### CVYO-02: Core scene segmentation baseline

**Question:** Can reviewed IHV labels produce useful canopy and ground measurements?

Train the pinned `YOLO26m-sem` architecture on the 360 training images and versioned four-class
pilot profile. Use 1024-pixel inputs, a maximum of 100 epochs, validation early stopping with
patience 20, and seeds 17, 29, and 43. Record resolved batch size, augmentation,
initialization, and runtime versions. Select each checkpoint by validation mIoU, then select
the candidate by validation results. Compare with the frozen SAM3 core-scene baseline on the
same validation images before the sealed test evaluation.

**Exit:** Meet the scene targets on validation and freeze the candidate for CVYO-06 test
scoring. Report the spread across seeds on validation. Coverage is the visible region's class
fraction, not a claim about unseen vines or an entire block. Unsupported target overrides in
the current training wrapper must be implemented and checked before submission.

#### CVYO-03: Cluster/trunk instances and public-data ablation

**Question:** Does public-data initialization improve IHV detection and crop extraction?

Review all visible target instances in the shared cohort. Target at least 1,000 cluster masks
and 500 trunk masks overall, including empty scenes. Require at least 100 test instances per
class for the initial comparison. Keep touching/occluded-object rules explicit.

Compare two `YOLO26m-seg` arms: IHV-only fine-tuning and public-data initialization followed by
the same IHV fine-tuning. Each fine-tuning arm uses 1024-pixel inputs, at most 100 epochs,
patience 20, and the same three seeds. Record the public initialization budget separately.
Select thresholds on validation data and keep the detector's box and mask metrics separate.

Use VineSet for vine trunks and bunch-condition data for clusters. Collapse optimal/damaged
bunch boxes to the object class without inventing disease or color labels. Filter TRIBE by
source and vineyard relevance, excluding forest trunks. Audit overlaps across all sources.
Boxes can initialize detection or guide reviewed masks. They cannot become ground-truth masks.
For box-only sources, qualify a compatible detector-to-segmenter backbone transfer and record
the transferred parameters. Train segmentation heads on reviewed masks. If that transfer is
unsupported, keep the public arm pending rather than feeding boxes to a mask-training task.

**Exit:** Meet detection, mask, and segment count targets on validation, then freeze the arm.
Record duplicate counts, missed clusters, support-post errors, and crop usefulness. Select
public initialization only if the validation gain justifies its added compute. Final acceptance
still requires the CVYO-06 sealed test targets.

#### CVYO-04: Visible-symptom crop classifier

**Question:** Can we flag observable abnormalities without overclaiming a diagnosis?

Create at least 400 reviewed training/validation leaf crops from their parent split groups. Use
a separate sealed crop test with at least 30 abnormal and 30 normal independent vines across
the held-out block/date groups. Additional crops of one vine do not increase the independent
sample count.

Start with normal versus visibly abnormal foliage. Add spotting, yellowing/reddening, and
necrosis attributes only with adequate expert agreement and test support. Compare IHV-only
initialization with a PlantVillage-derived classification pretraining arm, using the same
classifier, 224-pixel crop inputs, 50-epoch fine-tuning cap, patience 10, and three seeds.
Record pretraining work separately and remove source-family leakage.

**Exit:** Meet symptom targets on validation and freeze the arm for CVYO-06 test scoring.
Retain explicit case counts. Treat named disease, nutrient deficiency, and water-stress causes
as separate confirmation tasks. A crop classifier does not measure affected area. Severity
percentages need reviewed symptom-region masks or an independently validated extent method.
Sparse high-priority cases remain unevaluated.

#### CVYO-05: Growth-stage and visible color-change pilot

**Question:** Which phenology statements can the available imagery support?

Begin with expert-reviewed Pinot Noir cluster crops from the same split groups. Target 200
training/validation crops, plus ten test crops per surveyed segment where visible fruit
permits. Annotators record the visible berry denominator, color-change fraction, cultivar,
lighting, occlusion, and unknown status. Compare a simple color baseline with a crop classifier
using the same 224-pixel inputs, 50-epoch cap, patience 10, and three seeds. Freeze five
equal-width fraction bins before labeling, with the upper bin including 100%. Use their 10%,
30%, 50%, 70%, and 90% midpoints for the classifier's fraction estimate.

**Exit:** Meet the fraction-error target on validation and freeze the arm for CVYO-06 scoring.
Report abstention and usable coverage as well as error. Do not label green grapes unripe by
default, transfer the red-fruit rule to white cultivars, or call color a maturity measurement.
Use the term veraison only after the domain reviewer qualifies that interpretation. Defer this
field if image detail or reference agreement is inadequate.

#### CVYO-06: Evidence-linked report and coverage trial

**Question:** Do model outputs produce useful reports comparable to the consultant's findings?

Freeze the candidate models, evaluate their sealed test sets, and generate reports for the 20
matched segments. Use only fields that pass their recorded test targets. Retain failures and
excluded fields in the result. Aggregate detections using source time, route, and
physical-object identity so repeated views do not become extra vines or clusters. Retain the
raw predictions. Join sensor observations using verified location, source time, units,
freshness, and quality flags. Missing readings stay missing.

Have an independent reviewer score model and consultant reports without knowing their origin.
Adjudicate disagreements against the available field evidence rather than assuming either
report is always correct. Measure finding precision/recall, high-priority misses, severity and
count errors, false alerts per 100 m, unsupported statements, and review minutes per 100 m.
Target at most one false alert per 100 m and at least 25% less report-review time than the
manual pilot baseline. Report all unobservable fields and coverage gaps.

**Exit:** Meet the applicable output and report-agreement targets with complete traceability.
Then expand to 40 segments, or 800 m, and independently survey all 20 additional segments. Keep
the same targets. Record unique usable coverage, camera-side visibility, and quality by
block/date. New blocks, sensor types, activities, and crops enter versioned later trials rather
than inheriting the first pilot's accuracy claim.

### Execution order and retained result record

Start with CVYO-00 and CVYO-01. Run CVYO-02 next, then CVYO-03 and CVYO-04 as labels permit.
CVYO-05 is conditional on fruit detail and expert references. CVYO-06 can begin with qualified
scene/object fields, but cannot claim full consultant-report coverage while other fields remain
unevaluated. See [the execution queue](TODO.md#scout-report-trial-execution).

For every arm, retain the protocol version, status, hypothesis, cohort/split hashes, label-map
version, source licenses, CVAT export revision, code/image/checkpoint hashes, hyperparameters,
seed, Job identity, and resource/time use. Record validation selection, test case counts,
per-class metrics, uncertainty, failure examples, review decisions, and report evidence links.
Use `planned`, `labeling`, `training`, `evaluated`, `reviewed`, or `rejected` explicitly.
Export completion alone does not mean the model met a target. Keep model activation behind the
existing `reviewed_approved` provenance check.

## Side-on video comparison, November 19, 2026

We identified a possible trunk false positive over a ground shadow in the CPU pilot. We
requested another existing video with the camera facing across the row. Use the recorded camera
view without a new projection or FOV change.

Select block P source
`IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/VID_20260724_161356_00_001.insv`.
Existing prepared samples 25, 49, and 73 from both streams show the vine row from the side.
Select these six images before viewing model predictions. Verify each saved image hash. All six
hashes differ from the original 24-frame comparison. The first proposed cohort contained
duplicate frames. Its Job was cancelled and replaced before accepting results. The prepared
representation remains 1536-by-1536 raw fisheye from CRF-16 H.264 proxies.

Job `sam3-yolo-side-on-20261119-v2` reruns both selected public-only YOLO checkpoints on CPU.
It uses image size 960, confidence 0.25, and NMS IoU 0.7. An init container freezes these new
predictions before SAM3 comparison. Independent SAM3 text prompts, confidence sensitivity, mask
threshold, and one-to-one matching remain unchanged. No reference labels are used. Save new
plans, masks, overlays, progress, and results under
`_cvat/yolo/trials/public-transfer-20261118-v1/side-on-comparison-v2/`.

The original full CPU run stopped at 9 of 24 frames. The observer captured
`DisruptionTarget=True`, reason `DeletionByTaintManager`, and a `NoExecute` taint eviction.
This establishes the eviction mechanism, not its underlying node cause. Retain the nine saved
outputs. Keep the prepared raw-view resume unsubmitted while testing the requested video.

This pilot tests transfer to another capture. It cannot isolate the effect of orientation
because scene, light, and camera position also change. Agreement is not accuracy. Six repeated
views do not establish independent vineyard coverage. Review actual trunks, shadows, support
posts, and visible fruit before choosing the next data or training trial.

The Job completed all six images. Storage readback passed all image hashes, JSON records, 12
mask archives, mask bounds, and six overlays. Qualitative review covered all six overlays. No
reviewed reference annotations were created.

| Model and primary cutoff | Trunk candidates | Cluster candidates |
| ------------------------ | ---------------: | -----------------: |
| YOLO, confidence 0.25    |                0 |                  1 |
| SAM3, confidence 0.50    |                4 |                 11 |

The sole YOLO cluster box covers a person's head and upper body in frame 2. It is a clear false
positive. SAM3 trunk candidates in that frame cover visible vine stems, while other frames
still contain missed visible trunks. Its small cluster candidates need closer review before
acceptance. Lowering SAM3 confidence to 0.25 produces 89 trunk and 48 cluster candidates. Those
counts do not establish accuracy. No YOLO/SAM3 boxes match at IoU 0.5.

Changing the source view does not resolve the public-trained YOLO transfer problem in this
pilot. Next, review a small reference set with trunks, posts, shadows, people, and visible
fruit. Use those references to choose training examples and measure misses and false positives.
Keep this capture out of IHV fine-tuning while using it for evaluation.

Syntax, seven matching controls, resource ratios, server admission, and both code reviews pass.
The production code is unchanged, so no full repository suite is required for this dated
experiment. If the runner is reused, consolidate its recorded settings before extension. Retain
the
[inputs, overlays, and operational evidence](../tmp/tasks/yolo/side-on-comparison-2026-11-19/).

## GPS-linked vineyard review cohort, November 19, 2026

Select 22 frames from seven I360 videos in blocks P, F, and Cb. Use 13 training images, three
validation images, and six test images. Keep each video and block/date group in one split. The
test images come from two September 6 videos. Select frames before viewing their SAM3
predictions. Include glare, overcast light, exposed trunks, shadows, people, and irrigation
hardware. This small cohort starts label review and does not establish model accuracy.

Each source video has a matching camera LRV with timestamped embedded GPS fixes. Use the
original video's timestamp and extraction seek time to match the closest fix. The largest match
offset is 0.047 seconds. Record the source and GPS object identities, estimated frame time,
stream, GPS fix, split, and image hash. Coordinates locate the camera. They do not locate each
object in the frame. Keep the raw fisheye orientation and resize to 1536 by 1536.

Use separate SAM3 prompts for vine trunk, grape cluster, trellis post, irrigation line, and
sprinkler head. Generate individual masks at confidence 0.30 with a mask cutoff of 0.50. Keep
at most 32 proposals per class and frame and record the raw candidate count. A low or empty
count still requires review. Shadows, people, and trellis wire are background for these five
classes. The review guide describes object boundaries and ambiguous cases.

The published 22 images and manifest passed SHA-256 readback. The source identities passed
storage checks. The indexed CPU Job `sam3-gps-cohort-20261119-v1` writes per-frame masks,
proposal scores, previews, and model hashes under
`_cvat/yolo/trials/ihv-gps-cohort-20261119-v1/`. See the
[local cohort manifest](../tmp/tasks/yolo/gps-cohort-2026-11-19/plan.json) and
[review guide](../tmp/tasks/yolo/gps-cohort-2026-11-19/REVIEW.md).

The seven SAM3 shards completed. Storage readback decoded each nonempty mask and checked its
area and bounding box. The 22 preview files also passed readback. SAM3 saved 959 proposals. The
counts below describe proposed masks, with no corrections or accuracy claims.

| Class           | Proposals | Images with proposals |
| --------------- | --------: | --------------------: |
| Vine trunk      |       205 |                    20 |
| Grape cluster   |       122 |                     9 |
| Trellis post    |       433 |                    22 |
| Irrigation line |       152 |                    22 |
| Sprinkler head  |        47 |                    18 |

Review previews showed irrigation masks extending into shadows and some sprinkler proposals on
other objects. Four images exceeded the per-image trellis post proposal cap. Reviewers must add
missed targets and remove false detections. The pilot checks annotation rules and prompt
quality. It is too small to train or measure generalization across vineyard visits.

CVAT tasks [26](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/26),
[27](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/27), and
[28](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/28) contain 635 training, 115 validation, and
209 test proposals, respectively. The client recovered from a DNS lookup failure during the
first wait, then verified all frame names, label IDs, and encoded mask pixels. All proposals
have the CVAT `auto` source. Human corrections remain pending.

After pilot correction, expand to about 120 images across more GPS-verified visits. The source
scan found five more GPS-verified videos in Ca and Cb. Add further visits and prioritize close
fruit and hardware views alongside representative side-on scenes. Use at least two visits in
each evaluation split. Recheck proposal quality before expanding toward the 600-image trial.

## GPS semantic shadow trial, November 19, 2026

Reuse the 22 image hashes, GPS records, and capture splits from the instance pilot. Reuse those
SAM3 proposals for the five object classes. Run the same SAM3 model with the extra prompt
`cast shadow on the ground`, confidence 0.30, and mask cutoff 0.50. This trial treats shadow as
a visible patch of cast shade on the ground. Review dark materials and the fisheye border as
possible false positives.

Merge all masks from each class into one class region per image. The region may contain several
separate parts. Retain the visible object class when it overlaps a ground shadow. Mark pixels
claimed by two object classes as ignored. Unassigned pixels also use 255. The manifest records
both types of overlap. The previews show ignored conflicts in red. Make the new CVAT tasks
separately from the original instance tasks.

Save the class maps, previews, and lineage under
`_cvat/yolo/trials/ihv-gps-semantic-20261119-v1/`. Keep the same training, validation, and test
roles. Human review is required before using the masks as training labels. See the
[review guide](../tmp/tasks/yolo/gps-semantic-2026-11-19/REVIEW.md).

SAM3 saved 110 shadow proposals. The final maps have shadow pixels in 15 of 22 images. Ignored
foreground conflicts cover about 0.89% of all pixels. Visual review found ground shadows with
good coverage in some frames and visible shade without a proposal in frame 20. The inherited
irrigation proposal includes a camera pole in frame 0. A sprinkler proposal covers parts of the
sky and ground in frame 15. Correct these cases before training.

Storage readback verified all 22 class maps and previews. CVAT readback matched 106 class masks
across tasks [29](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/29),
[30](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/30), and
[31](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/31). The first four CPU shards completed 18
frames. The last shard stayed in image pull. Suspend the original Job and rerun its four frames
on a node with the image, using a separate output prefix. Verify the model hashes across all
five shards before merging the masks.

## Semantic label cleanup audit, November 19, 2026

Run a dry audit on the frozen 22-frame GPS semantic pilot. Save a proposed class map for each
frame. Rebuild the original maps from the frozen proposals and check exact pixel equality
before testing the rules. Keep the CVAT review tasks as they are.

Reject sprinkler masks with at least 10% image area. Also reject a mask that spans at least 80%
of each image dimension and covers at least 512 pixels in the upper 35% of the image. The rules
remove four of 47 proposals. Visual review confirms that the four masks cover broad scene
regions or the fisheye border. Two plausible small hardware proposals pass, but several small
camera-handle false positives also pass. Review the retained proposals. Pixel changes in the
proposed maps occur only inside the rejected masks.

Flag 47 irrigation candidates for lower-edge contact. Of these, 27 match a similar image
position at another time in the same video and lens. The flags include the known camera pole.
This rule checks recurrence in the image plane. Keep irrigation candidates for review because
real tubing can cross the lower edge.

Run the same SAM3 shadow prompt on rows 722 to 1535 of each original image. Save the crop masks
in full image coordinates. Compare the two passes within the crop and outside object masks.
Crop-only shadow candidates appear on 18 frames. Three had no original shadow pixels. Review
found visible shade among the new candidates on frame 19, with some thin shadows still missing.
Record both sides of the disagreement for review. The proposed maps retain the original shadow
proposals.

The five SAM3 shards completed. Check all 22 image hashes, both shadow plans, model hashes,
mask bounds, and coordinate alignment. Review the
[audit and maps](../tmp/tasks/yolo/gps-label-audit-2026-11-19/) and
[example overlays](../tmp/tasks/yolo/gps-label-audit-2026-11-19/evidence/review-examples.jpg).
The audit does not establish sprinkler recall or label accuracy on new captures.

## Semantic camera rig trial, November 19, 2026

Add `camera_rig` to the 22-frame semantic cohort. Mark visible boom, handle, clamp, and
attached cable. Exclude the operator, the rig's shadow, the fisheye border, and separate
vineyard hardware. Prioritize large shadows that cause trunk or hardware false positives. Fine
shadow boundaries have lower priority.

Visually select and merge the existing SAM3 masks that cover the rig. Trim uncertain endings
near the lens border in two frames. Seed seven images across both lenses, with four in
training, one in validation, and two in test. The other 15 images still need rig review. The
starter masks can omit uncertain parts. Treat them as proposals until review is complete.

The new class maps preserve all pixels outside the selected rig masks. Inside them, replace
121,147 irrigation line pixels, 4,860 sprinkler head pixels, and 5,605 ignored pixels. Check
real tubing in frame 0 and vineyard irrigation hardware in frame 19. Both comparison regions
retain their original labels. Retain the seven source selections and image hashes in the
[semantic manifest](../tmp/tasks/yolo/gps-camera-rig-2026-11-19/semantic-manifest.json).

Keep the original splits and store this version under
`_cvat/yolo/trials/ihv-gps-camera-rig-20261119-v1/`. All 22 class maps and previews passed
storage readback. Verify 109 class masks in CVAT tasks
[32](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/32),
[33](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/33), and
[34](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/34). Use the
[review guide](../tmp/tasks/yolo/gps-camera-rig-2026-11-19/REVIEW.md) to finish the labels.
Measure false positives on other GPS-linked captures after review.

## GPS hardware and shadow review, November 19, 2026

Correct the same 22 GPS-linked frames. Label visible camera rig parts in every frame. Use
visually selected SAM3 masks and hand-traced regions where the proposals miss the rig. Trim
uncertain parts near the fisheye rim. Treat ambiguous edges as pending review.

Inspect all 47 sprinkler proposals. Retain and trim one clear nozzle in frame 15. Remove the
other proposals from the sprinkler class, including four large scene masks. Several small
proposals cover camera controls, sensor enclosures, or irrigation fittings. Trace visible PVC
pipe in frames 18 and 19. Remove a tubing proposal that follows the camera edge in frame 18.
Add large visible ground shadows from the crop pass in frames 19 and 20.

The rig relabels 292,841 pixels that previously had tubing or sprinkler labels. Check two
existing tubing regions, one sprinkler nozzle, and both PVC regions. The tubing checks retain
those labels, and the nozzle and PVC checks pass. These are annotation checks. Training and
measuring hardware errors on additional captures remain future work. The other semantic classes
still require reference review.

Keep each capture in its original split. Publish the corrected maps and exact source records to
`_cvat/yolo/trials/ihv-gps-rig-review-20261119-v1/`. Verify the 22 maps and three CVAT tasks.
See the
[before and after overlays](../tmp/tasks/yolo/gps-rig-review-2026-11-19/evidence/review-preview.jpg).
Five unused Ca and Cb videos pass the embedded GPS check. Use the
[expansion source list](../tmp/tasks/yolo/gps-rig-review-2026-11-19/expansion-sources.json) to
start the 120-image pool. Select more independent visits and verify closer hardware views
before allocating the full batch.

## Expanded GPS semantic cohort, November 19, 2026

Select 98 new row views from 252 candidate stills and carry over the 22-frame hardware pilot.
Cover five blocks and 22 block/date visits. Favor side-on views, different light and canopy
conditions, visible fruit zones, and irrigation hardware. Include row-end views with people and
vehicles. Keep the single-lens fisheye orientation and resize to 1536 by 1536 pixels.

Match each new decoded time to an embedded GPS fix. The largest recorded difference is 33 ms.
The fix locates the camera. Keep each recording, visit, and capture date in one split. Blocks
can recur on different dates. Save hashes and source records under
`_cvat/yolo/trials/ihv-gps-expansion-20261119-v1/`. Check all 120 stored image hashes, then
verify the CVAT frame order and the exact readback of the 113 carried masks.

| Split      | Images | Visits | Carried images |                                             CVAT task |
| ---------- | -----: | -----: | -------------: | ----------------------------------------------------: |
| Training   |     80 |     10 |             13 | [38](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/38) |
| Validation |     20 |      6 |              3 | [39](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/39) |
| Test       |     20 |      6 |              6 | [40](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/40) |

Generate draft semantic masks with the pinned SAM3 model and seven text prompts. Use a proposal
score of 0.30 and a mask cutoff of 0.50. Reuse the image encoding across prompts. Check cached
and direct trunk inference on one training image. All 19 masks match. In a separate check on
that image, the `selfie stick` prompt reaches 0.75 mask IoU against the corrected rig region.
This is a prompt check on one training example.

Merge proposals within each class. Keep overlaps between foreground classes ignored and assign
shadows to the remaining pixels. Reject sprinkler proposals with oversized scene geometry. The
draft previews still show tubing labels on the fisheye rim, missed rig parts, and some fruit
masks over foliage. Flag hardware near the rim for review. A flagged mask can also contain real
hardware.

The job produced maps for all 98 new images and rejected 10 oversized sprinkler proposals.
Check the map hashes and per-class pixel counts on readback. Import 347 draft masks on the 67
new training images and 91 on the 17 new validation images. Verify the exact CVAT mask
readback, all 113 carried masks, and original image bytes on one new frame per split. Store the
14 new test proposals under `sam3-seed-v1/` without loading them into CVAT. Start review with
the
[hardware queue](../tmp/tasks/yolo/gps-expansion-2026-11-19/evidence/hardware-review-priority.csv),
which flags 71 of the 84 new training and validation frames.

The test dates are August 4 and September 6. Label the 14 new test images independently before
opening their stored SAM3 proposals. Finish the six test images carried from the pilot and
report the two groups separately. Review large shadows and check whether the model confuses
them or the camera rig with trunks and irrigation hardware. Keep obscure regions and uncertain
boundaries ignored. Use mask overlap and class confusion for semantic labels. Use independently
reviewed instances for detector precision and recall. This cohort supports a pilot comparison.
The report trial still calls for 600 reviewed rectilinear images.

## GPS semantic test accuracy, November 19, 2026

Finish the 20 test references in CVAT task 40. Verify 106 masks by exact readback. Trace the 14
new images from the source before opening their saved SAM3 predictions. Finish the other six
images with their prior rig, PVC, and selected shadow corrections. Record these two groups
separately. A single assistant review traced the visible regions and checked the overlays. Keep
ambiguous areas ignored. The hand-traced outlines give approximate mask boundaries.

Score the frozen SAM3 proposals with the same weights and prompts on both groups. Pool the
labeled pixel counts for each class. Score 98.3% of pixels in the new group and 98.7% in the
carried group. Use the new group as the main pilot result.

| Class           | New precision | New recall | New IoU | Carried IoU |
| --------------- | ------------: | ---------: | ------: | ----------: |
| Vine trunk      |         35.1% |       6.1% |    5.5% |       10.3% |
| Grape cluster   |          6.6% |      47.9% |    6.2% |        0.0% |
| Trellis post    |         25.2% |      18.9% |   12.1% |       11.9% |
| Irrigation line |         14.0% |      40.3% |   11.6% |        7.4% |
| Sprinkler head  |          0.0% |        n/a |    0.0% |        0.0% |

Cluster masks overlap visible fruit on all five positive frames in the new group. One of the
five shows a bunch held by the operator. A canopy-wide mask on frame 3 accounts for 72% of
cluster false-positive pixels. Trunk recall reaches 12.7% with a 6-pixel allowance for boundary
differences. Traced shadows account for 22% of trunk false-positive pixels.

The outer fisheye ring accounts for 30% of the irrigation-line false-positive pixels in the new
group. The model also labels camera hardware as tubing and sprinkler heads. It returns
sprinkler masks on 10 new frames and all six carried frames. The test has no confirmed
sprinkler positive, so sprinkler recall is undefined.

Store the reference and scoring bundles under
`_cvat/yolo/trials/ihv-gps-test-reference-20261119-v1/`. The
[accuracy report](../tmp/tasks/yolo/gps-test-reference-2026-11-19/REPORT.md) includes the full
metrics for both groups, per-frame counts, and example overlays.

## GPS YOLO and SAM3 box scorecard, November 19, 2026

Compare the frozen public YOLO trunk and cluster checkpoints with SAM3 on the 14 test frames
with source-only labels. Keep 65 trunk and 32 cluster reference boxes from five visits. Draw a
tight box around each earlier source trace in the original 1536-pixel image. Review the boxes
before opening new predictions. The trunk trace boundaries are approximate.

Use YOLO score 0.25 and SAM3 score 0.30. Use the two frozen text prompts and take a box around
each separate SAM3 mask. Match one-to-one by class and frame at box IoU of at least 0.50.
Exclude unmatched predictions when more than half of a box falls in a previously marked
uncertain region.

| Model and class | Matched | Extra | Missed | Ignored | Precision | Recall |
| --------------- | ------: | ----: | -----: | ------: | --------: | -----: |
| YOLO trunk      |       0 |     1 |     65 |       0 |      0.0% |   0.0% |
| SAM3 trunk      |      29 |   102 |     36 |      25 |     22.1% |  44.6% |
| YOLO cluster    |       0 |     4 |     32 |       0 |      0.0% |   0.0% |
| SAM3 cluster    |      15 |   108 |     17 |       6 |     12.2% |  46.9% |

At box IoU 0.25, SAM3 matches 38 trunks and 23 clusters. YOLO matches one trunk and zero
clusters. A canopy-wide YOLO box and a hat mistaken for fruit illustrate the cluster errors.
SAM3 matches several trunks and bunches but returns many extra boxes. At SAM3 score 0.50 and
box IoU 0.50, the match counts drop to eight trunks and six clusters.

Only one reference cluster is outside the August 4 block P visit. The operator holds that
cluster. SAM3 matches 14 of the 31 in-row clusters at IoU 0.50. Photos can include repeat views
of the same vine and fruit. Use fresh visits to judge transfer after model changes.

The [scorecard](../tmp/tasks/yolo/gps-box-scorecard-2026-11-19/SCORECARD.md) includes counts,
threshold checks, and reviewed examples. Store the frozen plan, predictions, and report under
`_cvat/yolo/trials/ihv-gps-box-scorecard-20261119-v1/`.

## M3M semantic seeds and source reorganization

The historical seed was CVAT task `6`, named
`vineyard-semantic-seed-m3m-202603-202605-202607-v1`. It imported 180 rectilinear M3M RGB
images: 60 evenly selected images from each of three March, May, and July flights. It used
quality 100, the four semantic scene labels, and one 60-image review job per flight. Background
remained unlabeled.

During the source-path audit, the March and July flights were found under `IHV/SORTED/BLOCKS/`.
The former May 27 key was absent from the inspected S3 inventory. The historical task remained
unchanged. The creator retained these replacement defaults:

| Setting             | Historical value                                                                     |
| ------------------- | ------------------------------------------------------------------------------------ |
| Task name           | `vineyard-semantic-seed-m3m-sorted-202603-202607-v2`                                 |
| March flight        | `IHV/SORTED/BLOCKS/G/2026-03-03/m3m/DJI_202603031411_002`                            |
| July flight         | `IHV/SORTED/BLOCKS/F/2026-07-15/m3m/DJI_202607151133_004`                            |
| Sampling            | Up to 60 evenly spaced RGB images per flight, 120 total when both have enough images |
| CVAT sorted storage | `3` in the audited installation                                                      |

The candidate May 29 prefix `IHV/SORTED/BLOCKS/Ca+Cb+Cc/2026-05-29/m3m/DJI_202605291431_007/`
contained 590 RGB images. It was not substituted for the missing May 27 source. These are
source-selection findings, not proof that the replacement task was created or its labels
reviewed.

For new sets, pass explicit task names, repeated `--flight` options, sampling limits, and the
storage ID. See [M3M seed creation](cvat/README.md#create-an-m3m-image-seed-task).

## I360 import and proxy trials

### Direct video import and sampled PNG alternative

The direct-video raw-I360 attempts in tasks `7` and `8` produced no data, jobs, or annotations.
The former 10-second liveness probe interrupted task `7`. Task `8` then blocked in the
high-resolution video decoder without reading more source bytes. The import worker's
4-CPU/8-GiB resources and longer liveness window did not qualify direct decoding as the chosen
seed path.

The standalone sampler instead targeted this sorted source:

`IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006.insv`

It was absent from CVAT's older server-file mount, so the Job fetched it from S3. The plan
selected every 300th frame from stream 0 and expected 178 lossless PNGs. It recorded source
metadata and published under `_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/`. The
image creator retained the task name `vineyard-semantic-seed-i360-fisheye-20260717-images-v1`,
output storage ID `2`, quality 100, and 60-frame review jobs.

[k8s/i360-fisheye-frame-sampler/](k8s/i360-fisheye-frame-sampler/) retains the exact source,
frame step, expected count, and output prefix. These settings describe one capture. The image
creator itself accepts another prepared frame set through explicit parameters.

The Job ran from 23:14 UTC on December 5 to 01:33 UTC on December 6. Its scratch was a 60 GiB
node-local emptyDir, so the 42 GB source did not use shared Ceph. Decoding took 2 hours 2
minutes at 0.24× speed. Stream 0 has 53,165 frames, so a 300-frame step gives 178 frames. All
178 PNGs are 3840 by 3840 RGB, are numbered without a gap, and pass a PIL integrity check. They
total 3.31 GB. Each PNG shows the single-lens fisheye of stream 0, so the manifest value
`raw-dual-fisheye` is inaccurate for the image content. The CVAT image task waits for the
`cvat-backend-server` restart. The [run record](../tmp/tasks/yolo/i360-sampler-1205/README.md)
holds the logs and checks.

### Two-stream H.265 proxy plan

[k8s/i360-two-stream-transcode/](k8s/i360-two-stream-transcode/) targeted the same 3840-by-3840
source when CVAT's OpenH264 cached-chunk limit prevented direct use. Its indexed Job assigned
one 32-CPU/16-GiB worker per stream. Each worker fetched the source to shared scratch and
encoded a 2880-by-2880 H.265 (`hvc1`) proxy. Lanczos resizing was the deliberate pixel change.
X265 used `lossless=1` after resizing, and AAC audio was copied.

The plan required at least 1.5 TiB free on the shared 4 TiB scratch PVC. Uploads used 32
concurrent multipart requests. Worker scratch was removed only after successful publication.
The planned output keys, relative to the CVAT output storage, were:

- `proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006_stream0_2880_h265_lossless.mp4`
- `proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006_stream1_2880_h265_lossless.mp4`

[cvat/k8s/cvat-i360-transcode-benchmark/](cvat/k8s/cvat-i360-transcode-benchmark/) defined a
three-second encode check per stream. Each worker downloaded the full 42 GB source before
encoding and removed its staged copy on exit. Two concurrent workers therefore needed two full
source downloads. These manifests preserve the plan, not a recorded completion result. New
dense candidate runs use the launcher's source-dependent preparation.

## July 24 P dense SAM3 trials

### Shared source and runtime

Both passes used:

`IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/VID_20260724_161356_00_001.insv`

The source had two 3840-by-3840 streams, each with 28,159 frames at 30000/1001 fps. Preparation
made lossy 1536-by-1536 H.264 inference proxies. Each stream had 32 segments: 900 frames in
segments 0–30 and 259 frames in segment 31. Both passes covered every proxy frame. The source
media remained separate.

The native SAM3 runtime used upstream commit `2345a4ad109ac29c569da749c91d84f10dc08c40`. Its
archive was `_cvat/tests/sam3/semantic-i360-p-20260724/runtime/sam3-runtime-2345a4ad.tar.gz`,
with SHA-256 `303277706b565f5839caaee7f4dccda9927886f0df87edbd31e569a7a847773c`. The checkpoint
was `_cvat/models/sam3/sam3.pt` in bucket `ihv-cenic`.

Each result paired a completion JSON marker with a Zstandard-compressed NumPy array. The array
shape was `[frames, 294912]`, dtype `uint8`, packing a 1536-by-1536 binary mask per frame in
row-major, big-endian bit order. Markers were published after upload-size checks. Matching
prompt and frame-count markers allowed interrupted shards to resume.

### Four-label pass, completed September 25

The candidate output root was `_cvat/semantic/i360-p-20260724-161356-001/`. Raw prompts were
`vines` for canopy, `bare soil` for ground/soil, `blue sky` for sky/road, and `row of vines`
for trellis-row. Raw `vines` masks were sparse on a complete test segment. CPU refinement
combined the raw canopy with green pixels inside the row mask. It preserved the raw data,
thresholds, and input hashes. Canopy and row candidates could overlap.

The GPU Indexed Job completed `16/16` shards. CPU refinement completed `64/64` segments. The
full verifier passed source metadata, markers, sizes, segment counts, and review images. Each
stream received 96 numbered review frames, three per segment.

| CVAT review task                                                | Images | Jobs      | Imported `auto` masks |
| --------------------------------------------------------------- | -----: | --------- | --------------------: |
| [13, stream 0](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/13) |     96 | `7`–`9`   |                   373 |
| [14, stream 1](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/14) |     96 | `10`–`12` |                   377 |

Jobs were `new` and unassigned at completion. Pixel readback passed for all four labels on a
late frame in each stream. This verified transfer and storage, not annotation accuracy.

The retained manifests are the `job.yaml` files in the
`k8s/sam3-i360-p-20260724-{prepare,stream-publish,dense,refine}/` folders and in the two
`segment0-stream{0,1}/` folders. Each folder also holds the shell scripts of its containers.
The fixed-source verifier is
[scripts/verify_sam3_i360_p_dense.py](scripts/verify_sam3_i360_p_dense.py). Its `--partial`
option reports an incomplete run. The review importer is
[cvat/scripts/import_sam3_i360_p_review_masks.py](cvat/scripts/import_sam3_i360_p_review_masks.py).
Its task and stream arguments select destinations within this specific trial's S3 layout.

The retained manifests of both passes mount their Python scripts from `sam3-semantic-i360-p-*`
ConfigMaps. Those ConfigMaps were removed on December 9, because ConfigMaps carry only
parameters. The manifests are records and cannot run again without a worker image. Git holds
each script that the Jobs ran. Three exact versions that git did not hold are in
[trials/sam3-i360-p-20260724](trials/sam3-i360-p-20260724/README.md).

### Revised 11-label pass, completed September 26

The second pass reused all 64 sealed proxy segments and wrote candidates under
`_cvat/semantic/i360-p-20260724-161356-001-v2/`. The original masks and tasks remained
available. The prompt map is
[vineyard-semantic-v2.prompts.json](config/vineyard-semantic-v2.prompts.json).

The eight new concepts covered ground cover, poles, fence posts, vine trunks, pipes, grape
clusters, humans, and vehicles. Dirt subtracted new ground cover from the first pass's
bare-soil candidate. Canopy reused `canopy_refined`, and sky reused `sky_road`. Result markers
retained both input hashes for derived dirt. These dependencies describe this second pass; the
current launcher computes its own complete label set for each new run.

The broad prompt `trunk` produced candidates where `grapevine trunk` produced none in the
pilot. Reviewers still had to remove support-post false positives. Overlapping pole, pipe, and
fence-post masks also required review.

A separate stream-0 segment-29 pilot used 120-frame tracking windows and a 128-object cap. A
crowded stream-0 segment-20 trunk window exhausted A10 memory at the earlier setting. The dense
retry used 60-frame windows and a 32-object cap and completed that window. More parallel shards
did not increase the memory available to one tracking window. The object cap could omit
objects, even though the output contained a mask for every frame.

All `16/16` GPU shards, `64/64` dirt segments, and the segment-29 pilot completed. The full
verifier checked every revised class across both streams, all 32 segments, and all 28,159
frames per stream.

| CVAT review task                                                | Images | Jobs      | Imported `auto` masks |
| --------------------------------------------------------------- | -----: | --------- | --------------------: |
| [15, stream 0](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/15) |     96 | `13`–`15` |                   780 |
| [16, stream 1](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/16) |     96 | `16`–`18` |                   755 |

The jobs were `new` and unassigned at completion. One stored mask for every label and stream
matched its S3 candidate pixel for pixel. Repeated dry runs proposed no additional masks. The
candidates still required human correction before export or training. No checkpoint was
promoted from this pass.

The retained manifests are the `job.yaml` files in the `k8s/sam3-i360-p-20260724-v2-*/`
folders. Each folder also holds the shell scripts of its containers. The fixed-source verifier
is [scripts/verify_sam3_i360_p_v2.py](scripts/verify_sam3_i360_p_v2.py). The review importer
uses `--version v2` with a task ID and stream index. It still reads this trial's fixed
candidate layout. Use the active launcher for another source, segment count, or output root.

## July 17 P launcher acceptance, September 26

The CVAT menu launched run `333b4e505dd61d3881f4` for both streams of:

`IHV/SORTED/BLOCKS/P/2026-07-17/i360/i360-2026-07-17-p/VID_20260717_152208_00_001.insv`

Each stream had 2,760 frames, four prepared segments, and 12 sampled review images. The UI
selected two A10 workers, paused GPU work after canopy masks were sealed, and resumed it.
Replacement workers reused completed masks. Verification checked 48 arrays per stream, 96
total.

| CVAT review task                                                | Images | Masks | Review job |
| --------------------------------------------------------------- | -----: | ----: | ---------- |
| [17, stream 0](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/17) |     12 |    86 | `19`       |
| [18, stream 1](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/18) |     12 |    76 | `20`       |

Each task contained all 11 labels and one initially `new` job. Independent readback matched
canopy and dirt masks to S3 pixels. A repeated launch reopened the same run without duplicate
work. Repeating after a launcher update also reopened the completed run without preparing it
again.

The two review jobs were later accepted as-is for a technical training trial. This acceptance
did not record visual corrections. Dense S3 masks remained unreviewed candidates. No reviewed
field checkpoint was promoted from this acceptance test.

## YOLO26 semantic training and annotation, September 26-27

### Training method and limits

The technical trial trained for two epochs on 12 accepted images from July 17 stream 0.
Validation used 12 images from stream 1 of the same capture. Its stream-1 mIoU was **0.00611**.
This tested conversion, training, checkpoint loading, and CVAT integration. It did not test
accuracy across blocks, dates, lighting, or growth stages.

The training data archive was `_cvat/yolo/trials/20260926-july17-accepted/dataset.tar`. The
checkpoint and `model.json` were staged at `_cvat/models/yolo26m-sem-vineyard-v2-trial/`. The
model record identified the checkpoint as `technical_trial_only`.

[k8s/cvat-yolo26-semantic-trial-train.yaml](k8s/cvat-yolo26-semantic-trial-train.yaml) and
[scripts/train_cvat_semantic_trial.py](scripts/train_cvat_semantic_trial.py) retain the exact
archive, publication prefix, training settings, and run identity. They are capture-specific
trial assets. The reusable export converter accepts separate ZIP paths and an empty output
directory through command-line arguments. See
[training-data preparation](cvat/README.md#prepare-reviewed-training-data).

### Native CVAT integration result

On September 26, the CVAT model page started the parked trial and showed **Ready**. Automatic
annotation on [task 19](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/19) mapped all 11 labels.
Job `21` received 105 masks across two frames, with 56 and 49 masks. All stored masks decoded
at 1536 by 1536 pixels with valid bounds and nonempty foreground. Sampled pixels read back as
set. The model page then stopped the service and showed **parked (0/0 ready)**. No person had
corrected or approved these predictions.

### Larger annotation run and rejected predictions

Task `15` then received task-level automatic annotation with **Clean previous annotations**
off. A gateway liveness restart interrupted the first attempt at 26% without saving partial
shapes. Moving blocking inference forwarding off the gateway event loop and deploying two
replicas allowed the retry to complete.

The retry added 5,633 `auto` masks across 96 frames. All 794 pre-existing shapes matched the
pre-run backup, including 14 manual and one semi-automatic shape. New masks had valid RLE
bounds and nonempty foreground. Thirty-two samples decoded at 1536 by 1536 pixels. At that
point, the task contained 6,427 shapes. The model returned to zero ready replicas.

Review found 891 `cluster` predictions. Eighty-three covered more than 25% of a frame; the
largest covered 1,654,724 pixels. The trial also produced 421 `vehicle` predictions, including
19 covering more than 25% of a frame. The training split had only 3,401 labeled cluster pixels
and no labeled vehicle pixels. Valid mask encoding did not establish valid object detection.

On September 27, the 5,633 trial masks were removed after a private S3 backup and checksum
readback. The backup key is `_cvat/backups/task15-yolo-trial-20260927/annotations.json.gz`. All
794 pre-existing shapes matched the saved records after removal. The failed masks remained in
the backup for diagnosis.

The trial was blocked from starting through CVAT. Both semantic and instance Start controls
require `validation_status: reviewed_approved`. New training needs corrected, broader labels
and per-class evaluation on a block/date-disjoint holdout before approval.

## SAM3 text prompts, October 9

The deployed backend and frontend added optional label-name text prompts to the interactor.
Text-only and example-assisted API calls returned separate instance masks. The original
click-only mode remained available. The feature used CVAT 2.73.0, Transformers 5.15.0, PyTorch
2.13.0+cu130, and the mirrored `facebook/sam3` checkpoint.

The SAM3 image digest was
`sha256:a0fcd9a99b94ae9c82c29a7264960096b8f8adf7ad4e4c9cf647ee9cf8341d9c`. The frontend digest
was `sha256:19e12941cbc6bc555dec205bd44f1db83e49017eb2e55fe665a9bd7f09f42dff`.

An isolated GPU canary on task `13`, frame 0 returned 114 nonempty masks for `leaf` text, 121
for text plus a click, and one for click-only mode. Production API checks returned valid
full-frame and cropped masks with confidence scores. Saved annotation JSON remained unchanged.
These checks established inference and response compatibility, not boundary accuracy.

The authenticated browser passed the label switch, selected-label request, separate mask
previews, and confidence filtering. The `canopy` request returned 78 masks. Confidence
thresholds of 0.5, 0.2, and 0.9 displayed two, thirteen, and one mask respectively. Saved
annotations retained 373 shapes and the same checksum. Browser controls then timed out. Native
polygon conversion, click-only checks, preview cancellation, and local tool-setting restoration
remained unfinished. The test restored SAM3 to zero replicas.

The detailed local evidence is in
[the acceptance record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md).
That ignored record is unavailable in a fresh checkout. The remaining checks passed on
December 7.

## SAM3 text prompts, December 7

The four open browser checks ran in job `7` of task `13`, frame 0, on the same CVAT 2.73.0
deployment. The SAM3 Pod was ready 4 minutes 18 seconds after the scale-up.

- **Click-only:** with text prompting off, one positive click sent no `text_prompts` key. SAM3
  returned one mask of the clicked vine.
- **Preview cancellation:** Esc removed the click-only preview and the 11 text-prompt previews.
  No object was added.
- **Native polygon conversion:** the `canopy` text prompt returned 80 masks in 40 seconds. At a
  0.5 filter, **Done** made 4 `canopy` polygon shapes. One Undo removed all 4.
- **Local tool settings:** the toggles went back to their defaults. The
  `startInteractingWithBox` key was removed, and a reload showed the original settings.

No check pressed **Save**, and auto save was off. Task `13` kept 373 shapes and the same
annotation digest. SAM3 went back to zero replicas, and the CVAT check passed. The detailed
local evidence is in
[the browser check record](../tmp/tasks/yolo/sam3-text-prompt-1207/README.md).

## CVAT 2.84.0 acceptance, December 7

Helm revision 42 moved CVAT from 2.73.0 to 2.84.0 from 02:11 to 02:16 UTC on December 7. A
coordinated East backup finished at 02:10 UTC. The 19 migrations left 0 unapplied, and the user
model is `iam.User`. Tasks `13` and `41` kept their annotation digests.

- **Export:** task `13` exported in CVAT 1.1 format.
- **Import:** a new one-frame task `42` imported one CVAT 1.1 polygon.
- **YOLO26 inference:** the semantic function returned 18 masks for task `13`, frame 0.
- **SAM3 prompts:** the rebased text-prompt switch works in the new **AI assistance** panel.
  Click-only sent no `text_prompts` key and returned 1 mask. The `canopy` text prompt sent
  `text_prompts: ["canopy"]` and returned 79 masks. Esc removed both previews.
- **Native review controls:** polygon conversion and **Done** made 2 `canopy` polygons. One
  Undo removed both. The local tool settings went back to their defaults.

No check saved annotations. All shims went back to zero replicas, and the CVAT check passed.
Task `42` stays until we approve its deletion. The detailed local evidence is in
[the rollout record](../tmp/tasks/yolo/cvat-284-1207/README.md).

## Ultralytics 8.4.228 YOLO26 shim, December 7

The new image `cvat-yolo26-shim@sha256:f62cf43b` runs Ultralytics 8.4.228. The old image ran
8.4.104. Both run Python 3.11.9, torch 2.2.2+cu121, and numpy 1.26.4. Both canaries used the
semantic deployment's Pod template on an NVIDIA GeForce RTX 2080 Ti and task `13`, frame 0.

- **Shapes:** both images returned 76 shapes in 9 labels, at the default threshold and at 0.5.
  The semantic shim does not use the threshold, so the two cases match.
- **Masks:** every shape matched a shape from the old image with IoU 1.0. The `dirt` masks
  gained one pixel, and the `pole` masks lost one pixel.
- **Settings:** the shim passes the 8.4.121 `nms`, `iou`, `max_det`, and `retina_masks` values,
  because 8.4.142, 8.4.208, and 8.4.228 changed those defaults.
- **Instance model:** no instance checkpoint is promoted, so the instance canary did not run.

The repinned semantic detector passed the gateway discovery and the parked CVAT check, and both
detectors are parked again. The detailed local evidence is in
[the Step 3 record](../tmp/tasks/yolo/ultralytics-step3-1207/README.md).

## SAM3 shim on torch 2.15.0, December 7

The new image `cvat-sam3-shim@sha256:1a35292d` runs Python 3.14.10, torch 2.15.0+cu132,
torchvision 0.29.2, and transformers 5.26.0. The old image ran torch 2.13.0+cu130 and
transformers 5.15.0. Both canaries used the deployment's Pod template on an NVIDIA A10 and task
`13`, frame 0.

- **Shapes:** each of the four cases returned the same shape count: 114 for the `leaf` text,
  125 for the `leaf` text with a click, 1 for a click only, and 79 for the `canopy` text with a
  click.
- **Masks:** all 317 non-empty masks matched a mask from the old image with IoU of at least
  0.9. The mean IoU per case was 0.9995 to 1.0.
- **Scores:** the top score of each case changed by at most 0.000004.
- **Runtime:** the image lists the same CUDA architectures, from `sm_75` to `sm_120`. It made
  no Hub or kernel download. It logs one new config deprecation notice for
  `memory_attention_rope_theta`.

The repinned deployment passed the CVAT check with SAM3 running, and SAM3 is parked again. The
detailed local evidence is in [the Step 2 record](../tmp/tasks/yolo/sam3-step2-1207/README.md).

## Ultralytics predict defaults, December 7

The YOLO26 shim passed the 8.4.121 `nms`, `iou`, `max_det`, and `retina_masks` values. This
trial compares them with the Ultralytics 8.4.229 defaults on the CPU, with torch 2.14.1+cu130.

- **GPS box scorecard:** the public trunk and cluster `YOLO26n` checkpoints ran on the 14 test
  frames at score 0.25 and image size 960. The pinned values reproduce the frozen 8.4.121
  predictions within 0.0007 pixels. The defaults give the same 5 boxes, so the
  [scorecard](#gps-yolo-and-sam3-box-scorecard-november-19-2026) rows do not change. This
  scorecard cannot show a difference: neither checkpoint uses the end-to-end head, and no frame
  has more than one box per class.
- **Semantic model:** the live `yolo26m-sem-vineyard-v2-trial` checkpoint gives the same 1536
  by 1536 class map on task `13` frame 0 with both settings.
- **Instance masks:** the default `retina_masks=True` gives masks at the frame size. The shim
  takes the polygon size from the mask, so the pinned `False` gives polygons at the model input
  size. No instance checkpoint is promoted, so no model output shows this yet.

The shim now passes no value for these four settings. The detailed local evidence is in
[the defaults record](../tmp/tasks/yolo/predict-defaults-1207/README.md).

## SAM3 Pending investigation, October 30

The same Pod shown in the report was created at 1:22:43 PM Pacific and assigned to
`gpu-09.nrp.mghpcc.org` at 2:29:33 PM. It waited 66 minutes 50 seconds for node assignment.
Model sync completed, the image pulled, and the Pod became ready at 2:35:50 PM, 6 minutes 17
seconds after scheduling. It retained zero restarts. No deployment, scale, or restart change
was needed during the investigation.

The unchanged active-SAM3 health check passed. Earlier scheduler events were unavailable, so
the exact resource or placement blocker remained unknown. GPU exhaustion was not proved. The
documented 15-minute rollout wait had been shorter than the scheduling delay.

See [startup troubleshooting](cvat/README.md#troubleshoot-sam3-startup) to capture events
during another delay. The detailed local investigation is
[SAM3 Pending record](../tmp/tasks/yolo/sam3-pending-2026-10-30/README.md).
