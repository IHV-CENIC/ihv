# YOLO - Precision Viticulture Vision Workflow

End-to-end workflow from Insta360 video capture → extracted training images → auto-labeling →
model training → running analysis.

⸻

CVAT Cluster Deployment

CVAT Community is deployed in the `ihv-cenic` namespace for human review and correction of
vineyard image labels.

- URL: <https://cvat-ihv-cenic.nrp-nautilus.io/>
- Helm chart: `oci://registry-1.docker.io/cvat/cvat`, pinned to chart/app version `2.69.0`.
- Deploy/update: `yolo/scripts/deploy_cvat.sh`
- Configure S3 cloud storages: `yolo/scripts/configure_cvat_s3_cloudstorages.sh`
- Validate live state: `yolo/scripts/check_cvat.sh`

The deployment uses [k8s/cvat-values.yaml](k8s/cvat-values.yaml) for the chart overrides and
[k8s/cvat-ingress.yaml](k8s/cvat-ingress.yaml) for the HAProxy ingress. The backend data PVC is
`100Gi` RWX on `rook-cephfs-pacific` so the CVAT server and worker pods can share uploaded data;
Postgres, Redis, ClickHouse, and Kvrocks use RWO `rook-ceph-block` PVCs. Analytics is disabled,
but ClickHouse remains enabled because the `2.69.0` OCI chart fails template rendering when
`clickhouse.enabled=false`.

The S3 cloud-storage configuration creates these CVAT storage records in the `IHVCENIC`
organization workspace by default:

- `IHV_UPLOAD source (read-only)` -> `s3://ihv-cenic/IHV_UPLOAD/`
- `CVAT output` -> `s3://ihv-cenic/_cvat/`

The script reuses the namespace `s3-credentials` Secret, uses `CVAT_STORAGE_ORG=IHVCENIC` by
default, and writes `_cvat/.keep` to ensure the output prefix exists. CVAT does not expose a
per-cloud-storage read-only flag, so the source record is read-only by operational convention
unless the backing S3 credentials are replaced with a prefix-scoped read-only key.

The deploy script requires `kubectl`, `helm`, `openssl`, and `python3`. It creates the required
Kubernetes Secrets with generated passwords when they do not already exist, pulls the pinned chart
into a temporary directory, and patches the chart's `cvat-nginx` sidecar resources there so the
rendered Deployment satisfies the namespace admission policy.

The backend pods set `SMOKESCREEN_ENABLED=false` so CVAT can reach the trusted in-cluster RGW
endpoint from `s3-credentials`; with smokescreen enabled, CVAT's S3 status checks route through
the local proxy and fail or time out against the internal endpoint.

SAM3 model artifacts are mirrored from Hugging Face into the namespace S3 bucket by a Kubernetes
Job that runs inside `ihv-cenic`:

```bash
yolo/scripts/mirror_sam3_to_s3.sh
aws --endpoint-url https://s3-west.nrp-nautilus.io \
  s3 ls s3://ihv-cenic/models/sam3/ --summarize --human-readable
```

The script submits [k8s/sam3-mirror-job.yaml](k8s/sam3-mirror-job.yaml), which downloads
`facebook/sam3` in-cluster, verifies the large artifact SHA-256 hashes against Hugging Face
metadata, writes a small mirror manifest, and syncs the artifacts to
`s3://ihv-cenic/models/sam3/` using the existing `s3-credentials` Secret. The Hugging Face model
is gated, so the `huggingface-token` Secret must contain a token from an account that has accepted
the model terms. If the Secret is missing, the wrapper creates it from
`~/.cache/huggingface/token` or the `HF_TOKEN` environment variable before creating the Job.

Automatic annotation support can use a standalone Nuclio Helm release in the `ihv-cenic`
namespace. The release name is `cvat-nuclio`, which provides the dashboard service name
`cvat-nuclio-dashboard` expected by CVAT. The standalone values live in
[k8s/nuclio-namespace-values.yaml](k8s/nuclio-namespace-values.yaml). They disable CRD creation,
disable Helm-managed Nuclio RBAC to avoid RBAC escalation in the namespace, use Kaniko builds, use
the `gitlab-registry-push` Secret, and keep the controller scoped to the target namespace.
The wrapper applies [k8s/nuclio-namespace-rbac.yaml](k8s/nuclio-namespace-rbac.yaml) separately
with explicit verbs for the namespace resources Nuclio functions need, avoiding the wildcard RBAC
rules that the upstream chart cannot grant under this namespace account.
Deploy it with:

```bash
yolo/scripts/deploy_nuclio_namespace.sh
```

The Nuclio Kubernetes platform still depends on cluster-scoped Nuclio CRDs for function/project
objects. If those CRDs are missing, the controller and dashboard pods run from the namespace-scoped
Helm release and `GET /api/versions` works, but function APIs such as `GET /api/functions` fail
until a cluster admin applies the CRDs:

```bash
yolo/scripts/render_nuclio_crds.sh | kubectl apply -f -
```

After the CRDs exist, rerun `yolo/scripts/deploy_nuclio_namespace.sh`; it will apply
[k8s/nuclio-crd-rbac.yaml](k8s/nuclio-crd-rbac.yaml) so the `cvat-nuclio` service account can
read and manage Nuclio function/project custom resources in `ihv-cenic`.

The CVAT subchart overlay remains available in [k8s/cvat-nuclio-values.yaml](k8s/cvat-nuclio-values.yaml).
When `CVAT_ENABLE_NUCLIO=1` is set, the deploy script passes
`--set-string nuclio.controller.namespace="${NAMESPACE}"` to Helm and keeps
`nuclio.rbac.crdAccessMode=namespaced`, so the Nuclio controller watches only the Helm release
namespace.

Because this namespace cannot run privileged Docker-in-Docker or mount the node Docker socket, the
repo also includes a custom SAM3 shim that exposes only the Nuclio dashboard endpoints CVAT calls:
`GET /api/functions`, `GET /api/functions/{id}`, and `POST /api/function_invocations`. The service
loads the mirrored SAM3 model from `s3://ihv-cenic/models/sam3/`, serves the function as
`pth-facebookresearch-sam3`, and returns CVAT mask shapes directly.

Build and deploy the shim image with:

```bash
eval "$(yolo/scripts/build_sam3_shim_image_in_k8s.sh)"
IMAGE="${SAM3_SHIM_IMAGE}" yolo/scripts/deploy_sam3_shim.sh
```

Then point CVAT at the shim instead of Nuclio:

```bash
CVAT_ENABLE_SAM3_SHIM=1 yolo/scripts/deploy_cvat.sh
```

The shim deployment is defined in [k8s/sam3-shim.yaml](k8s/sam3-shim.yaml), and the CVAT
serverless environment overlay is [k8s/cvat-sam3-shim-values.yaml](k8s/cvat-sam3-shim-values.yaml).
The shim deployment uses a `Recreate` rollout strategy because the SAM3 model cache PVC is
`ReadWriteOnce`; only one GPU pod can attach it at a time.
This path is intentionally narrow: it supports the CVAT interactor flow for SAM3 while leaving the
full Nuclio CRD-based deployment path available for general serverless functions later.

YOLO JupyterHub Profile

The shared `ihv-cenic` JupyterHub now includes a `YOLO` profile for Ultralytics training and
inference. The profile uses the image built from
[../notebooks/Dockerfile.yolo-jupyterhub](../notebooks/Dockerfile.yolo-jupyterhub), requests one
GPU, and mounts the two shared data volumes used by the labeling workflow:

- `/home/shared/ihv-data` -> `ihv-data-cephfs`, read-only IHV field data mirrored from S3
- `/home/shared/cvat-data` -> `cvat-backend-data`, read-only CVAT backend shared data

Build and publish the profile image:

```bash
kubectl -n ihv-cenic delete job build-yolo-jupyterhub --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/build-yolo-jupyterhub.job.yaml
kubectl -n ihv-cenic wait job/build-yolo-jupyterhub \
  --for=condition=complete --timeout=45m
```

Deploy the profile by upgrading JupyterHub with [../notebooks/config.yaml](../notebooks/config.yaml):

```bash
helm upgrade --cleanup-on-fail --install jhub jupyterhub/jupyterhub \
  --namespace ihv-cenic \
  --version=4.3.3 \
  --values notebooks/config.yaml
```

Then spawn the `YOLO` profile and open
[../notebooks/yolo_training_inference_workflow.ipynb](../notebooks/yolo_training_inference_workflow.ipynb).
Export CVAT tasks in YOLO format, unpack them under `/home/shared/cvat-data`, and set
`YOLO_DATASET_YAML` to the export's `data.yaml` when the default
`/home/shared/cvat-data/yolo-dataset/data.yaml` path is not used.
The deployment also tracks
[../notebooks/yolov8_custom_object_detection_workflow.ipynb](../notebooks/yolov8_custom_object_detection_workflow.ipynb)
and
[../notebooks/ultralytics_yolov8_quickstart_workflow.ipynb](../notebooks/ultralytics_yolov8_quickstart_workflow.ipynb)
as dry-run-safe YOLOv8 reference notebooks for custom CVAT exports and quick JupyterLab smoke
checks.

The same shared JupyterHub also includes a `SAM3` profile for notebook-side SAM3 experiments.
The profile uses the image built from
[../notebooks/Dockerfile.sam3-jupyterhub](../notebooks/Dockerfile.sam3-jupyterhub), requests one
GPU, mounts `/home/shared/ihv-data` and `/home/shared/cvat-data`, and exposes the namespace
`huggingface-token` Secret at `/home/shared/huggingface/HF_TOKEN` for gated
`facebook/sam3` access. Spawn the `SAM3` profile and open
[../notebooks/sam3_training_inference_workflow.ipynb](../notebooks/sam3_training_inference_workflow.ipynb).
The notebook defaults `SAM3_MODEL_DIR` to `/home/shared/ihv-data/models/sam3`, falling back to
Hugging Face Hub access through AutoModel/AutoProcessor when the mirrored model files are not
present on the CephFS mirror yet.

Build and publish the SAM3 profile image:

```bash
kubectl -n ihv-cenic delete job build-sam3-jupyterhub --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/build-sam3-jupyterhub.job.yaml
kubectl -n ihv-cenic wait job/build-sam3-jupyterhub \
  --for=condition=complete --timeout=45m
```

Validate the image, mounts, and token secret:

```bash
kubectl -n ihv-cenic delete pod sam3-jh-env-check --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/check-sam3-jupyterhub-env.pod.yaml
kubectl -n ihv-cenic wait pod/sam3-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/sam3-jh-env-check
```

To create the first admin user, run:

```bash
BACKEND_POD="$(
  kubectl -n ihv-cenic get pod \
    -l app.kubernetes.io/instance=cvat,tier=backend,component=server \
    -o jsonpath='{.items[0].metadata.name}'
)"
kubectl -n ihv-cenic exec -it "${BACKEND_POD}" -c cvat-backend -- \
  python manage.py createsuperuser
```

0. Overall Pipeline

Insta360 X5 / i360 vineyard video ↓ 360 video export / stitching ↓ Perspective image extraction
↓ Frame filtering + metadata assignment ↓ Auto-labeling / assisted labeling ↓ Human review +
correction ↓ Train YOLO segmentation / detection models ↓ Validate on held-out vineyard dates
and locations ↓ Run model on new weekly captures ↓ Aggregate results by row, block, date, and
location ↓ Generate vineyard state reports and maps

⸻

1. Capture the Raw Vineyard Video

Goal: Capture repeatable, high-quality imagery that can be compared week to week.

Field Capture Guidelines

For each site/location, extract from metadata:

- Capture date
- Block
- Camera height
- Camera orientation
- Direction of travel
- Approximate speed

2. Export or Stitch the Insta360 Video

Goal: Convert the raw Insta360 footage into a standard video format that can be processed.

Typical Output

stitched_video.mp4

Keep this file linked to the original .insv or Insta360 source file.

Recommended Folder Structure

processed_video/ site_A/ block_01/ 2026-06-24/ stitched_360.mp4

At this stage, the video may still be equirectangular 360 video. That is fine. The next step
converts it into normal perspective views.

⸻

3. Extract Perspective Views from the 360 Video

Goal

Do not train directly on full 360 equirectangular frames. Instead, extract normal camera-like
views.

Recommended Views

View Purpose Left-facing canopy Leaves, clusters, symptoms Right-facing canopy Opposite side of
row Forward-facing Row context, gaps, navigation Downward / trunk-zone Weeds, soil, trunk,
irrigation Optional fruit-zone crop Clusters and berries

Example Output

frames/ site_A/ block_01/ 2026-06-24/ left/ right/ forward/ down/

Recommended Sampling Rate

Start with:

1 frame every 1 second

Or, better, if GPS or distance tracking is available:

1 frame every 0.5–1.0 meter

Do not extract every video frame. It creates too many near-duplicates.

Frame Naming Convention

Use descriptive names:

siteA_block01_2026-06-24_t000125_left_000312.jpg
siteA_block01_2026-06-24_t000125_right_000312.jpg
siteA_block01_2026-06-24_t000125_down_000312.jpg

Each image should encode:

- Site
- Block
- Date
- Timestamp
- View direction
- Frame number

⸻

4. Create a Metadata Index

Goal

Every image should have a row in a metadata table.

Recommended File

metadata/frame_index.csv

Example Columns

Column Example frame_id siteA_block01_2026-06-24_t000125_left_000312 image_path
frames/site_A/block_01/2026-06-24/left/...jpg raw_video_id insta360_raw_001 site site_A block
block_01 row row_12 date 2026-06-24 timestamp 00:01:25 view left latitude optional longitude
optional distance_along_row optional variety Pinot Noir growth_stage fruit set notes cloudy,
post-leaf-pull

This metadata table becomes the backbone of the whole system.

⸻

5. Filter Bad or Redundant Frames

Goal

Remove images that are not useful for training or analysis.

Filter Out

- Blurry frames
- Overexposed frames
- Underexposed frames
- Frames with camera obstruction
- Near-duplicate frames
- Frames with no vineyard content
- Transition frames

This can be partly automated.

Useful Automated Filters

- Blur score
- Brightness / exposure score
- Image similarity
- Camera motion score
- Duplicate detection

Recommended Folder Structure

frames_raw/ frames_filtered/ frames_rejected/

Do not delete rejected frames immediately. Move them aside so the process is auditable.

⸻

6. Define the First Label Set

Goal

Start with labels that are visually clear and agronomically useful.

For the first model, use a small, stable label set.

Instance Segmentation Labels

Use these for countable objects:

- grape_cluster
- damaged_cluster
- trunk
- cordon
- post
- missing_vine_gap

Semantic / Area Labels

Use these for coverage measurements:

- canopy
- fruit_zone
- weed_groundcover
- bare_ground
- yellow_leaf_area
- brown_leaf_area
- shadow
- sky_background

Later Disease / Pest Labels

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

⸻

7. Create a Seed Labeling Set

Goal

Create the first human-reviewed training set.

Do not label random frames only. Select a diverse seed set.

Include Images From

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

Recommended Starting Size

500–1,000 labeled images

Example First-Pass Split

300 canopy / row structure images 300 cluster-heavy images 200 weed / ground / trunk-zone
images 200 possible damage or anomaly images

⸻

8. Use Automated Labeling Assistance

Goal

Use foundation models and early YOLO models to reduce manual labeling time.

Recommended Assisted-Labeling Options

- SAM / SAM 2
- Grounding DINO
- Florence-2
- YOLO-World / YOLOE-style open-vocabulary detection
- Roboflow auto-label
- CVAT with SAM
- Label Studio with ML backend
- Supervisely

Practical Auto-Labeling Workflow

Select seed images ↓ Run auto-labeling prompts ↓ Generate boxes or masks ↓ Human reviews and
corrects labels ↓ Export clean YOLO-format labels

Example Prompts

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

⸻

9. Organize the Training Dataset

Goal

Create a clean dataset that YOLO can train from.

Example YOLO Dataset Structure

datasets/ vineyard_yolo/ images/ train/ val/ test/ labels/ train/ val/ test/ data.yaml

For segmentation, YOLO labels include polygon masks rather than just boxes.

Example data.yaml

path: datasets/vineyard_yolo train: images/train val: images/val test: images/test names: 0:
grape_cluster 1: damaged_cluster 2: trunk 3: cordon 4: post 5: missing_vine_gap 6: canopy 7:
weed_groundcover 8: bare_ground 9: yellow_leaf_area 10: brown_leaf_area

⸻

10. Split the Dataset Correctly

Goal

Avoid misleading validation results.

Do not randomly split adjacent video frames across train/val/test. That will make the model
look better than it really is.

Instead, split by:

- Date
- Site
- Block
- Row
- Capture session

Example Split

Train: site A, weeks 1–5 site B, weeks 1–5 Validation: site A, week 6 site B, week 6 Test: site
C, week 6 site A, week 7

The test set should include data the model has not effectively “seen” through adjacent frames.

⸻

11. Train the First Model

Goal

Train a practical first segmentation model.

Recommended First Model

YOLO26s-seg

Benchmark Against

YOLO11s-seg YOLOv8s-seg

Use the same dataset and splits for all three.

Start with Object / Instance Segmentation For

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

⸻

12. Evaluate the Model

Goal

Measure whether the model is useful in real vineyard conditions.

Do not only look at mAP. Also look at agronomic outputs.

Technical Metrics

- Precision
- Recall
- mAP50
- mAP50-95
- Mask quality
- False positives
- False negatives
- Inference speed

Vineyard-Use Metrics

- Cluster count consistency
- Canopy area estimate
- Weed coverage estimate
- Gap detection accuracy
- Yellowing/damage area estimate
- Row-level trend stability
- Week-over-week consistency

Review Failure Cases

Create folders like:

evaluation/ false_positives/ false_negatives/ low_confidence/ disease_confusion/
lighting_failures/ occlusion_failures/

This becomes the input for the next round of labeling.

⸻

13. Run the Model on Historical Videos

Goal

Use the first trained model to auto-analyze your existing video archive.

Pipeline

Historical i360 videos ↓ Extract perspective frames ↓ Run trained model ↓ Save predictions ↓
Select uncertain frames for review ↓ Correct labels ↓ Add to training set

Save Model Outputs

model_outputs/ site_A/ block_01/ 2026-06-24/ detections.parquet masks/ annotated_images/
summary_by_frame.csv summary_by_row.csv

Each Prediction Should Include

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

⸻

14. Active Learning Loop

Goal

Improve the model efficiently over time.

Each week, review only the most informative images.

Prioritize Frames With

- Low-confidence predictions
- New growth stages
- New lighting conditions
- Unusual symptoms
- High model disagreement
- High NDVI/sensor mismatch
- Large week-over-week change
- Suspected disease or pest issues
- Rare classes

Suggested Weekly Review Amount

1–5% of extracted frames

Retraining Loop

Correct labels ↓ Add to training set ↓ Retrain periodically ↓ Version the model

Example Model Versions

vineyard_yolo26s_seg_v0.1_seed vineyard_yolo26s_seg_v0.2_added_week_3
vineyard_yolo26s_seg_v0.3_added_disease_suspects

⸻

15. Running the Model on a New Weekly Image Set

This is the production workflow.

Step A: Add New Video

raw_video/site_A/block_01/2026-07-01/video.insv

Step B: Export / Stitch Video

processed_video/site_A/block_01/2026-07-01/stitched_360.mp4

Step C: Extract Perspective Frames

frames/site_A/block_01/2026-07-01/left/ frames/site_A/block_01/2026-07-01/right/
frames/site_A/block_01/2026-07-01/forward/ frames/site_A/block_01/2026-07-01/down/

Step D: Filter Frames

Remove:

- Blur
- Duplicates
- Bad exposure
- Non-vineyard frames

Step E: Update Metadata

Append new rows to:

metadata/frame_index.csv

Step F: Run Inference

Run the trained model on the new image set.

Example conceptual command:

yolo segment predict \
 model=models/vineyard_yolo26s_seg_v0.3.pt \
 source=frames_filtered/site_A/block_01/2026-07-01 \
 save=True \
 save_txt=True \
 save_conf=True

Step G: Save Prediction Outputs

model_outputs/ site_A/ block_01/ 2026-07-01/ predictions.csv predictions.parquet masks/
annotated_images/ summary_by_frame.csv summary_by_row.csv summary_by_block.csv

Step H: Aggregate Results

Summarize by:

- Site
- Block
- Row
- Row segment
- Date
- Canopy side
- View direction

Useful Summaries

- Cluster count per row segment
- Visible cluster area
- Canopy coverage percentage
- Weed coverage percentage
- Yellow/brown leaf area
- Missing vine / canopy gap count
- Damaged cluster count
- Disease-suspect count

Step I: Compare Against Previous Weeks

Generate change metrics:

- Canopy coverage change
- Cluster visibility change
- Weed pressure change
- Yellowing increase/decrease
- New damage detections
- New disease-suspect detections
- Fruit-zone exposure change

Example Output

Block 01, Row 12, west side:

- Canopy coverage: 64%, down 8% from last week
- Visible cluster count: 42, up 15% from last week
- Weed coverage: 18%, up 6% from last week
- Yellow/brown leaf area: 4.2%, up 2.1% from last week
- Recommendation: scout row segment 40–65 for stress or disease symptoms

⸻

16. Produce Vineyard Reports

Output Formats

Start with simple CSV summaries, then move to dashboards and maps.

Recommended Outputs

- Annotated images
- Row-level CSV reports
- Block-level CSV reports
- Weekly PDF report
- Interactive map
- Time-series dashboard
- Scouting priority list

Example Block Summary

Block Date Canopy % Cluster Count Weed % Yellowing % Damage Flags Scout Priority Block 01
2026-07-01 64% 842 18% 4.2% 12 High Block 02 2026-07-01 71% 611 9% 1.1% 3 Low Block 03
2026-07-01 58% 488 22% 3.8% 8 Medium

⸻

17. Human Review and Retraining

After each weekly analysis, select images for review.

Review Queues

- high_confidence_good_examples
- low_confidence_predictions
- possible_new_disease
- model_errors
- rare_classes
- large_week_over_week_change

Correct labels, then add them to the next training set.

Retrain When

- Every 2–4 weeks
- After 500–1,000 new corrected images
- When adding a major new class

⸻

18. Recommended MVP Workflow

For the first working version, keep it simple.

MVP Target

Analyze weekly videos for:

- Canopy coverage
- Visible grape clusters
- Canopy gaps / missing vines
- Weed pressure
- Yellow/brown leaf area
- Damaged clusters

MVP Model Setup

YOLO26s-seg instance segmentation: grape_cluster damaged_cluster trunk cordon post
missing_vine_gap Area segmentation: canopy weed_groundcover bare_ground yellow_leaf_area
brown_leaf_area

MVP Output

- Annotated images
- CSV of detections
- Summary by row
- Summary by block
- Week-over-week change report
- Scout priority list

⸻

19. Suggested Project Phases

Phase 1: Data Pipeline

raw i360 video → stitched video → perspective frames → metadata → filtered image set

Phase 2: Seed Labels

500–1,000 manually reviewed images basic vineyard labels YOLO segmentation format

Phase 3: First Model

train YOLO26s-seg benchmark YOLO11s-seg / YOLOv8s-seg evaluate on held-out dates and blocks

Phase 4: Historical Analysis

run model on existing videos auto-label high-confidence detections review uncertain frames
expand dataset

Phase 5: Weekly Production

process new weekly videos run model aggregate by row/block/date generate reports select review
images

Phase 6: Disease and Phenology Expansion

add disease-suspect classes add phenology classifier add cluster development metrics connect
sensor and vegetation-index data

⸻

20. Final Recommended Workflow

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
