# YOLO trial records

These records preserve specific inputs, methods, results, and limits from earlier work. Task
IDs, storage IDs, Job names, and S3 keys identify those trials. They are not defaults for a new
dataset. Use [README.md](README.md) for active methods and generic command syntax. Track
remaining work in [TODO.md](TODO.md). Dated observations do not prove current live state.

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
storage ID. See [M3M seed creation](README.md#create-an-m3m-image-seed-task).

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

[k8s/i360-fisheye-frame-sampler.yaml](k8s/i360-fisheye-frame-sampler.yaml) retains the exact
source, scratch paths, frame step, expected count, and output prefix. These settings describe
one capture. The tracked TODO still requires execution and verification of the manifest and all
178 PNGs before claiming this seed complete. The image creator itself accepts another prepared
frame set through explicit parameters.

### Two-stream H.265 proxy plan

[k8s/i360-two-stream-transcode.yaml](k8s/i360-two-stream-transcode.yaml) targeted the same
3840-by-3840 source when CVAT's OpenH264 cached-chunk limit prevented direct use. Its indexed
Job assigned one 32-CPU/16-GiB worker per stream. Each worker fetched the source to shared
scratch and encoded a 2880-by-2880 H.265 (`hvc1`) proxy. Lanczos resizing was the deliberate
pixel change. X265 used `lossless=1` after resizing, and AAC audio was copied.

The plan required at least 1.5 TiB free on the shared 4 TiB scratch PVC. Uploads used 32
concurrent multipart requests. Worker scratch was removed only after successful publication.
The planned output keys, relative to the CVAT output storage, were:

- `proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006_stream0_2880_h265_lossless.mp4`
- `proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006_stream1_2880_h265_lossless.mp4`

[k8s/cvat-i360-transcode-benchmark.yaml](k8s/cvat-i360-transcode-benchmark.yaml) defined a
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

The retained manifests are
`k8s/sam3-i360-p-20260724-{prepare,stream-publish,dense,refine}.yaml` and the two
`segment0-stream{0,1}.yaml` files. The fixed-source verifier is
[scripts/verify_sam3_i360_p_dense.py](scripts/verify_sam3_i360_p_dense.py). Its `--partial`
option reports an incomplete run. The review importer is
[scripts/import_sam3_i360_p_review_masks.py](scripts/import_sam3_i360_p_review_masks.py). Its
task and stream arguments select destinations within this specific trial's S3 layout.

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

The retained manifests are the `k8s/sam3-i360-p-20260724-v2-*.yaml` files. The fixed-source
verifier is [scripts/verify_sam3_i360_p_v2.py](scripts/verify_sam3_i360_p_v2.py). The review
importer uses `--version v2` with a task ID and stream index. It still reads this trial's fixed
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
[training-data preparation](README.md#prepare-reviewed-training-data).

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
[the acceptance record](../tmp/tasks/yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md). That
ignored record is unavailable in a fresh checkout. Remaining checks are tracked in
[TODO.md](TODO.md).

## SAM3 Pending investigation, October 30

The same Pod shown in the report was created at 1:22:43 PM Pacific and assigned to
`gpu-09.nrp.mghpcc.org` at 2:29:33 PM. It waited 66 minutes 50 seconds for node assignment.
Model sync completed, the image pulled, and the Pod became ready at 2:35:50 PM, 6 minutes 17
seconds after scheduling. It retained zero restarts. No deployment, scale, or restart change
was needed during the investigation.

The unchanged active-SAM3 health check passed. Earlier scheduler events were unavailable, so
the exact resource or placement blocker remained unknown. GPU exhaustion was not proved. The
documented 15-minute rollout wait had been shorter than the scheduling delay.

See [startup troubleshooting](README.md#troubleshoot-sam3-startup) to capture events during
another delay. The detailed local investigation is
[SAM3 Pending record](../tmp/tasks/yolo/sam3-pending-2026-10-30/README.md).
