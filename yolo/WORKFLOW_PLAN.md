# Vineyard Vision Workflow Plan

This document retains the proposed capture-to-report workflow from the original planning
outline. Sections 0 through 20 describe candidate stages, example layouts, labels, models, and
outputs. They do not establish deployed behavior or replace the current dataset contract.

Use [README.md](README.md) for the deployed CVAT services, operator commands, and maintained
semantic-to-instance workflow. Use [TODO.md](TODO.md) for implementation status. That workflow
starts with the reviewed YOLO26m-sem semantic contract before separate instance training. The
model and label examples below remain planning options.

Map ingestion owns canonical storage paths, extraction, sorting, spatial assignment, and
catalog publication. See [asset sources](../map/ASSET_SOURCES.md),
[extraction](../map/EXTRACTION.md), and [sorting](../map/SORTING.md). The example directory
layouts below describe training artifacts, not replacements for those canonical paths. Map
product planning remains in [MAP.md](../map/MAP.md).

## 0. Overall Pipeline

The pipeline has ten stages:

1. Insta360 X5 / i360 vineyard video
2. 360 video export and stitching
3. Perspective image extraction
4. Frame filtering and metadata assignment
5. Auto-labeling and assisted labeling
6. Human review and correction
7. Train YOLO segmentation / detection models
8. Validate on held-out vineyard dates and locations
9. Run the model on new weekly captures
10. Aggregate results by row, block, date, and location, then generate vineyard state reports
    and maps

---

## 1. Capture the Raw Vineyard Video

Capture repeatable, high-quality imagery that can be compared week to week.

### Field Capture Guidelines

For each site/location, extract from metadata:

- Capture date
- Block
- Camera height
- Camera orientation
- Direction of travel
- Approximate speed

## 2. Export or Stitch the Insta360 Video

Convert the raw Insta360 footage into a standard video format that can be processed.

### Typical Output

```text
stitched_video.mp4
```

Keep this file linked to the original .insv or Insta360 source file.

### Recommended Folder Structure

```text
processed_video/
  site_A/
    block_01/
      2026-06-24/
        stitched_360.mp4
```

At this stage, the video may still be equirectangular 360 video. That is fine. The next step
converts it into normal perspective views.

---

## 3. Extract Perspective Views from the 360 Video

Do not train directly on full 360 equirectangular frames. Instead, extract normal camera-like
views.

### Recommended Views

| View                     | Purpose                        |
| ------------------------ | ------------------------------ |
| Left-facing canopy       | Leaves, clusters, symptoms     |
| Right-facing canopy      | Opposite side of row           |
| Forward-facing           | Row context, gaps, navigation  |
| Downward / trunk-zone    | Weeds, soil, trunk, irrigation |
| Optional fruit-zone crop | Clusters and berries           |

### Example Output

```text
frames/
  site_A/
    block_01/
      2026-06-24/
        left/
        right/
        forward/
        down/
```

### Recommended Sampling Rate

Start with:

1 frame every 1 second

Or, better, if GPS or distance tracking is available:

1 frame every 0.5–1.0 meter

Do not extract every video frame. It creates too many near-duplicates.

### Frame Naming Convention

Use descriptive names:

```text
siteA_block01_2026-06-24_t000125_left_000312.jpg
siteA_block01_2026-06-24_t000125_right_000312.jpg
siteA_block01_2026-06-24_t000125_down_000312.jpg
```

Each image should encode:

- Site
- Block
- Date
- Timestamp
- View direction
- Frame number

---

## 4. Create a Metadata Index

Every image should have a row in a metadata table.

### Recommended File

```text
metadata/frame_index.csv
```

### Example Columns

| Column               | Example                                         |
| -------------------- | ----------------------------------------------- |
| `frame_id`           | `siteA_block01_2026-06-24_t000125_left_000312`  |
| `image_path`         | `frames/site_A/block_01/2026-06-24/left/...jpg` |
| `raw_video_id`       | `insta360_raw_001`                              |
| `site`               | `site_A`                                        |
| `block`              | `block_01`                                      |
| `row`                | `row_12`                                        |
| `date`               | `2026-06-24`                                    |
| `timestamp`          | `00:01:25`                                      |
| `view`               | `left`                                          |
| `latitude`           | optional                                        |
| `longitude`          | optional                                        |
| `distance_along_row` | optional                                        |
| `variety`            | Pinot Noir                                      |
| `growth_stage`       | fruit set                                       |
| `notes`              | cloudy, post-leaf-pull                          |

This metadata table becomes the backbone of the whole system.

---

## 5. Filter Bad or Redundant Frames

Remove images that are not useful for training or analysis.

### Filter Out

- Blurry frames
- Overexposed frames
- Underexposed frames
- Frames with camera obstruction
- Near-duplicate frames
- Frames with no vineyard content
- Transition frames

This can be partly automated.

### Useful Automated Filters

- Blur score
- Brightness / exposure score
- Image similarity
- Camera motion score
- Duplicate detection

### Filtered Frame Folders

```text
frames_raw/
frames_filtered/
frames_rejected/
```

Do not delete rejected frames immediately. Move them aside so the process is auditable.

---

## 6. Define the First Label Set

Start with labels that are visually clear and agronomically useful.

For the first model, use a small, stable label set.

### Instance Segmentation Labels

Use these for countable objects:

- grape_cluster
- damaged_cluster
- trunk
- cordon
- post
- missing_vine_gap

### Semantic / Area Labels

Use these for coverage measurements:

- canopy
- fruit_zone
- weed_groundcover
- bare_ground
- yellow_leaf_area
- brown_leaf_area
- shadow
- sky_background

### Later Disease / Pest Labels

Add these later after the basic pipeline works:

- powdery_mildew_suspect
- botrytis_suspect
- downy_mildew_suspect
- leafroll_suspect
- mite_damage_suspect
- sunburn
- shatter_poor_set

Use “suspect” for disease/pest classes unless the labels are confirmed by a human scout or
expert.

---

## 7. Create a Seed Labeling Set

Create the first human-reviewed training set.

Do not label random frames only. Select a diverse seed set.

### Include Images From

- Different sites
- Different blocks
- Different weeks
- Different lighting conditions
- Left and right views
- Different growth stages
- Healthy vines
- Weak vines
- Dense canopy
- Sparse canopy
- Visible clusters
- Few/no clusters
- Weed pressure
- Symptom examples

### Recommended Starting Size

500–1,000 labeled images

### Example First-Pass Split

- 300 canopy / row structure images
- 300 cluster-heavy images
- 200 weed / ground / trunk-zone images
- 200 possible damage or anomaly images

---

## 8. Use Automated Labeling Assistance

Use foundation models and early YOLO models to reduce manual labeling time.

### Recommended Assisted-Labeling Options

- SAM / SAM 2
- Grounding DINO
- Florence-2
- YOLO-World / YOLOE-style open-vocabulary detection
- Roboflow auto-label
- CVAT with SAM
- Label Studio with ML backend
- Supervisely

### Practical Auto-Labeling Workflow

Select seed images ↓ Run auto-labeling prompts ↓ Generate boxes or masks ↓ Human reviews and
corrects labels ↓ Export clean YOLO-format labels

### Example Prompts

- grape cluster
- vine trunk
- vine canopy
- yellow leaves
- weeds
- bare ground
- trellis post
- cordon

Auto-labels are not ground truth. They are suggestions.

Human review is especially important for:

- Disease symptoms
- Pest symptoms
- Sunburn
- Shatter
- Botrytis
- Powdery mildew
- Leafroll

---

## 9. Organize the Training Dataset

Create a clean dataset that YOLO can train from.

### Example YOLO Dataset Structure

```text
datasets/
  vineyard_yolo/
    images/
      train/
      val/
      test/
    labels/
      train/
      val/
      test/
    data.yaml
```

For segmentation, YOLO labels include polygon masks rather than just boxes.

### Example data.yaml

```yaml
path: datasets/vineyard_yolo
train: images/train
val: images/val
test: images/test
names:
  0: grape_cluster
  1: damaged_cluster
  2: trunk
  3: cordon
  4: post
  5: missing_vine_gap
  6: canopy
  7: weed_groundcover
  8: bare_ground
  9: yellow_leaf_area
  10: brown_leaf_area
```

---

## 10. Split the Dataset Correctly

Avoid misleading validation results.

Do not randomly split adjacent video frames across train/val/test. That will make the model
look better than it really is.

Instead, split by:

- Date
- Site
- Block
- Row
- Capture session

### Example Split

- Train: site A weeks 1-5, and site B weeks 1-5
- Validation: site A week 6, and site B week 6
- Test: site C week 6, and site A week 7

The test set should include data the model has not effectively “seen” through adjacent frames.

---

## 11. Train the First Model

Train a practical first segmentation model.

### Recommended First Model

YOLO26s-seg

### Benchmark Against

- YOLO11s-seg
- YOLOv8s-seg

Use the same dataset and splits for all three.

### Start with Object / Instance Segmentation For

- grape_cluster
- damaged_cluster
- trunk
- cordon
- post
- missing_vine_gap

Then either use semantic segmentation or YOLO-style segmentation for area classes:

- canopy
- weed_groundcover
- bare_ground
- yellow_leaf_area
- brown_leaf_area

---

## 12. Evaluate the Model

Measure whether the model is useful in real vineyard conditions.

Do not only look at mAP. Also look at agronomic outputs.

### Technical Metrics

- Precision
- Recall
- mAP50
- mAP50-95
- Mask quality
- False positives
- False negatives
- Inference speed

### Vineyard-Use Metrics

- Cluster count consistency
- Canopy area estimate
- Weed coverage estimate
- Gap detection accuracy
- Yellowing/damage area estimate
- Row-level trend stability
- Week-over-week consistency

### Review Failure Cases

Create folders like:

```text
evaluation/
  false_positives/
  false_negatives/
  low_confidence/
  disease_confusion/
  lighting_failures/
  occlusion_failures/
```

This becomes the input for the next round of labeling.

---

## 13. Run the Model on Historical Videos

Use the first trained model to auto-analyze your existing video archive.

### Pipeline

Historical i360 videos ↓ Extract perspective frames ↓ Run trained model ↓ Save predictions ↓
Select uncertain frames for review ↓ Correct labels ↓ Add to training set

### Save Model Outputs

```text
model_outputs/
  site_A/
    block_01/
      2026-06-24/
        detections.parquet
        masks/
        annotated_images/
        summary_by_frame.csv
        summary_by_row.csv
```

### Each Prediction Should Include

- frame_id
- class
- confidence
- mask_area
- bounding_box
- image_coordinates
- site
- block
- row
- date
- view
- model_version

---

## 14. Active Learning Loop

Improve the model efficiently over time.

Each week, review only the most informative images.

### Prioritize Frames With

- Low-confidence predictions
- New growth stages
- New lighting conditions
- Unusual symptoms
- High model disagreement
- High NDVI/sensor mismatch
- Large week-over-week change
- Suspected disease or pest issues
- Rare classes

### Suggested Weekly Review Amount

1–5% of extracted frames

### Retraining Loop

Correct labels ↓ Add to training set ↓ Retrain periodically ↓ Version the model

### Example Model Versions

```text
vineyard_yolo26s_seg_v0.1_seed
vineyard_yolo26s_seg_v0.2_added_week_3
vineyard_yolo26s_seg_v0.3_added_disease_suspects
```

---

## 15. Running the Model on a New Weekly Image Set

This is the proposed weekly workflow.

### Step A: Add New Video

```text
raw_video/site_A/block_01/2026-07-01/video.insv
```

### Step B: Export / Stitch Video

```text
processed_video/site_A/block_01/2026-07-01/stitched_360.mp4
```

### Step C: Extract Perspective Frames

```text
frames/site_A/block_01/2026-07-01/left/
frames/site_A/block_01/2026-07-01/right/
frames/site_A/block_01/2026-07-01/forward/
frames/site_A/block_01/2026-07-01/down/
```

### Step D: Filter Frames

Remove:

- Blur
- Duplicates
- Bad exposure
- Non-vineyard frames

### Step E: Update Metadata

Append new rows to:

```text
metadata/frame_index.csv
```

### Step F: Run Inference

Run the trained model on the new image set.

Example conceptual command:

```bash
yolo segment predict \
model=models/vineyard_yolo26s_seg_v0.3.pt \
source=frames_filtered/site_A/block_01/2026-07-01 \
save=True \
save_txt=True \
save_conf=True
```

### Step G: Save Prediction Outputs

```text
model_outputs/
  site_A/
    block_01/
      2026-07-01/
        predictions.csv
        predictions.parquet
        masks/
        annotated_images/
        summary_by_frame.csv
        summary_by_row.csv
        summary_by_block.csv
```

### Step H: Aggregate Results

Summarize by:

- Site
- Block
- Row
- Row segment
- Date
- Canopy side
- View direction

### Useful Summaries

- Cluster count per row segment
- Visible cluster area
- Canopy coverage percentage
- Weed coverage percentage
- Yellow/brown leaf area
- Missing vine / canopy gap count
- Damaged cluster count
- Disease-suspect count

### Step I: Compare Against Previous Weeks

Generate change metrics:

- Canopy coverage change
- Cluster visibility change
- Weed pressure change
- Yellowing increase/decrease
- New damage detections
- New disease-suspect detections
- Fruit-zone exposure change

### Example Weekly Comparison

Block 01, Row 12, west side:

- Canopy coverage: 64%, down 8% from last week
- Visible cluster count: 42, up 15% from last week
- Weed coverage: 18%, up 6% from last week
- Yellow/brown leaf area: 4.2%, up 2.1% from last week
- Recommendation: scout row segment 40–65 for stress or disease symptoms

---

## 16. Produce Vineyard Reports

### Output Formats

Start with simple CSV summaries, then move to dashboards and maps.

### Recommended Outputs

- Annotated images
- Row-level CSV reports
- Block-level CSV reports
- Weekly PDF report
- Interactive map
- Time-series dashboard
- Scouting priority list

### Example Block Summary

| Block    | Date       | Canopy % | Cluster Count | Weed % | Yellowing % | Damage Flags | Scout Priority |
| -------- | ---------- | -------- | ------------- | ------ | ----------- | ------------ | -------------- |
| Block 01 | 2026-07-01 | 64%      | 842           | 18%    | 4.2%        | 12           | High           |
| Block 02 | 2026-07-01 | 71%      | 611           | 9%     | 1.1%        | 3            | Low            |
| Block 03 | 2026-07-01 | 58%      | 488           | 22%    | 3.8%        | 8            | Medium         |

---

## 17. Human Review and Retraining

After each weekly analysis, select images for review.

### Review Queues

- high_confidence_good_examples
- low_confidence_predictions
- possible_new_disease
- model_errors
- rare_classes
- large_week_over_week_change

Correct labels, then add them to the next training set.

### Retrain When

- Every 2–4 weeks
- After 500–1,000 new corrected images
- When adding a major new class

---

## 18. Recommended MVP Workflow

For the first working version, keep it simple.

### MVP Target

Analyze weekly videos for:

- Canopy coverage
- Visible grape clusters
- Canopy gaps / missing vines
- Weed pressure
- Yellow/brown leaf area
- Damaged clusters

### MVP Model Setup

YOLO26s-seg instance segmentation:

- `grape_cluster`
- `damaged_cluster`
- `trunk`
- `cordon`
- `post`
- `missing_vine_gap`

Area segmentation:

- `canopy`
- `weed_groundcover`
- `bare_ground`
- `yellow_leaf_area`
- `brown_leaf_area`

### MVP Output

- Annotated images
- CSV of detections
- Summary by row
- Summary by block
- Week-over-week change report
- Scout priority list

---

## 19. Suggested Project Phases

### Phase 1: Data Pipeline

raw i360 video → stitched video → perspective frames → metadata → filtered image set

### Phase 2: Seed Labels

Prepare 500–1,000 manually reviewed images with basic vineyard labels in YOLO segmentation
format.

### Phase 3: First Model

Train YOLO26s-seg. Benchmark YOLO11s-seg / YOLOv8s-seg on the same split. Evaluate on held-out
dates and blocks.

### Phase 4: Historical Analysis

Run the model on existing videos. Auto-label high-confidence detections and review uncertain
frames. Expand the dataset.

### Phase 5: Weekly Production

Process new weekly videos and run the model. Aggregate by row/block/date and generate reports.
Select review images.

### Phase 6: Disease and Phenology Expansion

Add disease-suspect classes, a phenology classifier, and cluster development metrics. Connect
sensor and vegetation-index data.

---

## 20. Final Recommended Workflow

1. Capture repeatable Insta360 vineyard videos weekly.
1. Store raw videos permanently with field notes.
1. Export/stitch the 360 footage.
1. Extract left, right, forward, and down perspective frames.
1. Filter bad and duplicate frames.
1. Create a metadata index for every frame.
1. Select a diverse seed labeling set.
1. Use SAM/Grounding DINO/Florence-style tools for auto-label suggestions.
1. Human-correct labels in CVAT, Roboflow, Label Studio, or Supervisely.
1. Export YOLO segmentation labels.
1. Train YOLO26s-seg, with YOLO11s/v8s as baselines.
1. Evaluate on held-out dates, sites, and blocks.
1. Run the model over historical videos.
1. Use active learning to select uncertain or valuable frames.
1. Retrain periodically.
1. For each new weekly capture, repeat extraction, inference, aggregation, and reporting.
1. Track vineyard condition by row, block, and date.
1. Add disease, pest, phenology, and sensor-fusion layers after the core vision pipeline is
   reliable.
