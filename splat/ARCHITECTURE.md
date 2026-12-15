# Reconstruction architecture

Splat reconstructs an explicitly selected scene with COLMAP, then trains a Nerfstudio model
with separate Kubernetes Jobs. Scene configuration binds source selection, images, resources,
work paths, and durable output prefixes. Stage separation gives reconstruction and training
their own CPU, memory, GPU, and scratch budgets.

Use [the Splat guide](README.md) for setup, profiles, commands, and examples. The
[root architecture](../ARCHITECTURE.md) describes system relationships.
[Storage](../storage/ARCHITECTURE.md) owns durable copies and regional recovery policy.
[Ingestion](../ingestion/ARCHITECTURE.md) owns direct-ODM survey orchestration.

## Scene identity and submission

`SCENE_ID` names the selected reconstruction. `RUN_ID` separates its execution paths and
outputs. One scene can select one S3 prefix or several contributing sources. Input selection
and geometric acceptance remain explicit per-scene decisions.

[Scene environment loading](scripts/scene_env.sh) composes the selected profile, shared
defaults, resource defaults, and exports. It expands path templates after resolving the final
scene and run IDs. Multi-source configuration clears the single-source selection so an old
shell value cannot enter the new run. The [identity owner](scripts/scene_identity.sh)
normalizes S3 prefixes and makes bounded Kubernetes names, retaining a checksum suffix when
truncation is required.

[Scene submission](scripts/submit_scene.sh) composes configuration and rendered manifests.
Local submission and delegated server execution use the same child Job templates. Local mode
creates the workspace claim and waits for a required COLMAP stage before submitting training,
including when we skip the final completion wait. Server mode receives encoded manifests and
honors the same stage selection. Render-only mode produces manifests without synchronizing
Secrets or applying resources.

## Stage flow and resources

```mermaid
flowchart LR
    Scene[Scene profile and run identity] --> Render[Rendered stage Jobs]
    Sources[S3 source prefixes] --> Stage[Selected image staging]
    Render --> COLMAP[COLMAP reconstruction Job]
    Stage --> COLMAP
    COLMAP --> Model[Database, sparse models, logs on workspace]
    Model --> Dataset[Nerfstudio dataset preparation]
    Dataset --> Train[GPU training Job]
    Train --> Outputs[Checkpoints, config, metrics, exports]
    Model -->|configured upload| Durable[S3 run artifacts]
    Outputs -->|inline upload or CPU upload Job| Durable
```

The [COLMAP runner](images/colmap-runner/run_colmap.sh) acquires selected images, optionally
extracts video frames, validates inputs, and can downsample them. It runs feature extraction,
configured sequential or exhaustive matching, and incremental or global mapping. Optional
undistortion follows reconstruction. Invalid inputs retain a separate diagnostic location.
Database, sparse-model, version, and timing artifacts belong to the run.

The `splat.scripts.colmap_mapping_database` command takes a checkpointed feature database and a
new destination path. It creates a reconstruction database with empty descriptor and raw match
tables. The full feature database stays available for matching. The command verifies the
retained rows before publishing the derived file and reports their fingerprints.

The [SLAM runner](images/slam-runner/run_equirect_slam.sh) is a qualification stage for a whole
i360 video. It tracks the stabilized equirectangular panoramas in source-frame order with
stella_vslam, which has loop closure, and runs on CPU only. It writes TUM trajectories, the map
and a frame table that binds each pose to its source frame. GPS and stitch checks run
separately before any pose reaches training.

COLMAP has its own CPU, memory, ephemeral-storage, and GPU settings. Feature and matching
configuration must agree with the available GPU resources. Separating COLMAP from training does
not make every COLMAP profile CPU-only. The [Job template](k8s/jobs/colmap-sfm.job.yaml) owns
its resource placeholders.

The [trainer](images/splat-trainer/run_train.sh) has a separate GPU reservation. It reads the
selected reconstruction, prepares the training dataset, invokes Nerfstudio or a configured
custom command, and finalizes outputs. An optional CPU upload Job transfers artifacts after
training so GPU work and final transfer can have separate lifetimes. Profiles and manifests own
the actual resource quantities and stage controls.

Full i360 preparation can publish batches from one native source read. Set `--batch-size` to
enable batches and `--scratch-dir` to select local scratch. Each published batch contains a
complete view inventory and its own `prepared-source.json`. The root `prepared-batches.json`
records the full capture inventory after all batches pass. A retry verifies the media identity
and saved image digests before it reuses a batch.

## Workspace and dataset boundaries

The persistent workspace carries staged inputs, the COLMAP database and models, processed
Nerfstudio data, outputs, and logs. Local scratch can accelerate image access and
reconstruction but disappears with its Pod. Required results must reach persistent storage
before that loss. RWX storage permits concurrent mounts. RWO storage requires submission and
recovery to respect its attachment constraints.

The scene Job templates use these default workspace areas:

```text
/work/input/images
/work/input/<run_id>/colmap/database.db
/work/input/<run_id>/colmap/sparse/
/work/train/<run_id>/nerfstudio/
/work/out/nerfstudio/
/work/out/exports/
/work/logs/
```

Work and scratch roots are configurable. Input staging, logs, and exports share locations under
the chosen work root. Nerfstudio adds its experiment, method, and timestamp hierarchy below the
output directory. A unique run ID alone does not isolate every path on a reused claim.
Workspace selection and writer ownership must account for those shared locations.

The [dataset preparation owner](images/splat-trainer/nerfstudio_dataset_helpers.sh) selects the
COLMAP sparse submodel with the most registered images. It materializes the chosen model and
image caches for Nerfstudio. A reusable completed dataset needs its marker, transforms, and
expected cache directories. Otherwise preprocessing runs again with the existing COLMAP model.
Validation checks referenced base images and downscaled caches before training. An incomplete
cache remains available for diagnosis.

The selected submodel establishes training input, not complete scene coverage or output
quality. Those acceptance checks require the actual scene and its expected results. A completed
image build or successful dataset conversion alone does not qualify training.

## Checkpoints and durable outputs

Nerfstudio training writes configuration, checkpoints, metrics, and logs. Optional exports
include a point cloud, Gaussian-splat PLY, and rendered video. Video export also needs its
camera-path configuration. The README owns checkpoint intervals, retention settings, export
switches, and their command examples.

COLMAP can copy checkpoints after phases or on a timer. Training can periodically upload
current outputs and logs. These background copies are best effort and can record a failure
while compute continues. A partial checkpoint copy does not qualify the final run. Required
final transfers and independent S3 readback remain separate acceptance evidence. Optional
exports and their upload can also log a failure while the runner continues. Verify the
requested artifacts after Job completion.

The [output owner](images/splat-trainer/nerfstudio_output_helpers.sh) records provenance and
failure context, uploads configured outputs, and guards run-scoped input cleanup. The
[shared pipeline helpers](images/splat-trainer/pipeline_common.sh) own upload settings, scratch
preparation, and checkpoint scheduling. Checkpoints, a dataset, exported artifacts, and
diagnostic logs have different recovery roles. A PLY header alone does not verify full
rendering, and a checkpoint's presence does not prove a successful resume.

S3 run prefixes provide durable artifact locations. Source and output prefixes have separate
configuration. Their selection must preserve source objects.
[S3 writer contracts](../storage/s3-write-contracts.md) own write and readback guarantees.
Selecting a prefix does not reserve it against another writer.

## Configuration, recovery, and qualification

Scene, image-build, standalone, storage, and viewer settings have separate configuration
owners. [Configuration guidance](README.md#configuration-ownership) describes profile selection
and override rules. Secrets enter through the selected namespace and runtime manifests. Scene
YAML contains settings and Secret names rather than credential values.

The shared [scene defaults](configs/scene_defaults.yaml) still select `rook-cephfs-pacific`.
The [regional storage policy](../storage/regional-storage-policy.md) requires West primary
storage. The [existing scene trial](TODO.md#priority-tasks) therefore retains West workspace
qualification before dataset admission. Profile selection must preserve existing claims and
their contents while a replacement is qualified.

Image publication, native CLI/runtime controls, dataset conversion, complete training, exports,
GPU diagnostics, and S3 readback establish different facts. Current qualification work remains
in [TODO.md](TODO.md). Architecture describes the maintained workflow and its limits. It does
not certify an unfinished trial or promote its images.

Retries require the retained run identity, paths, diagnostics, and verified stage result. Job
observation timeouts do not establish failure or authorize overlapping replacements.
Reconstruction reuse and train-only execution remain explicit selections. The checked-in
Argo/Helm experiments are future work under `_wip/`; direct stage Jobs own the current scene
submission path.

## Ingestion video requests

The [Dagster video workflow](DAGSTER_VIDEO_WORKFLOW.md) nominates same-day sensor-area drone
and Insta360 captures. It writes baseline, joint reconstruction and combination requests with
explicit source and alignment holds. Its execution adapters remain unqualified. These requests
do not replace scene selection, native image qualification or export readback.
