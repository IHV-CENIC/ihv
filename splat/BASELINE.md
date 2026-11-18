# Video 3DGS baseline qualification

The goal is a parameterized ingestion pipeline that produces verified splats from new captures.
The baseline is still unqualified. A completed experiment does not establish repeatable
pipeline execution. The next completion target is one parallel comparison through
reconstruction, training, export and preview. Preserve the other three running comparisons and
their artifacts.

## Implementation owners

The existing [ingestion pipeline](../ingestion/ARCHITECTURE.md) owns capture discovery and
execution orchestration. Reuse these owners when integrating qualified experiment results:

| Responsibility                                   | Existing owner                                                                                                                             |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Incoming and sorted capture triggers             | [Splat sensors](../ingestion/dagster/dagster_splat_sensors.py)                                                                             |
| Discovery, reconstruction and combination assets | [Splat assets](../ingestion/dagster/dagster_splat_assets.py)                                                                               |
| Versioned capture discovery                      | [Capture planning](../ingestion/workflows/splat_capture_planning.py)                                                                       |
| Baseline and joint worker requests               | [Workflow contracts](../ingestion/workflows/splat_workflow.py)                                                                             |
| Reviewed drone flight membership                 | [Flight registry](../ingestion/config/reviewed_splat_drone_flights.json)                                                                   |
| Kubernetes manifest construction                 | [Shared Job factory](../ingestion/kubernetes/kubernetes_job_manifest.py)                                                                   |
| Node health and process exclusions               | [Shared node policy](../k8s/nodes/cluster_node_exclusions.py)                                                                              |
| Native COLMAP commands                           | [Reconstruction helpers](images/colmap-runner/colmap_reconstruction_helpers.sh)                                                            |
| Training and export                              | [Trainer](images/splat-trainer/run_train.sh) and [dataset preparation](images/splat-trainer/nerfstudio_dataset_helpers.sh)                 |
| Scene configuration                              | [Scene defaults](configs/scene_defaults.yaml), [resource defaults](configs/scene_resources.yaml) and [COLMAP presets](configs/colmap.yaml) |

Experiment scripts under `tmp/` qualify behavior. They are not a second production pipeline.
Promote a proven change into its existing owner and update that owner's callers and tests. Do
not add another scheduler, Job factory, node list or recovery controller for Splat. The
[Dagster workflow guide](DAGSTER_VIDEO_WORKFLOW.md) describes the current planning scaffold. It
does not yet launch qualified video workers automatically.

## Baseline candidate

The initial data is P on July 24, 2026. Drone recordings 0006–0008 form one continuous
cross-grid RGB flight. Parallel and perpendicular direction trials remain independent
reconstructions. The full-flight reference cannot seed an accepted independent direction
comparison. Insta360 continuation groups retain the same block and capture day. Multispectral
imagery and separate drone mission variants remain excluded from the RGB flight.

| Control               | Candidate setting or rule                                                     | Status                                                    |
| --------------------- | ----------------------------------------------------------------------------- | --------------------------------------------------------- |
| Selection             | Native ODM motion threshold 10 pixels, or Adaptive tracked-point ratio 0.90   | Four-case comparison pending                              |
| Image resolution      | 1920 by 1080 RGB                                                              | Used by current comparisons                               |
| Frame limits          | Preserve all selected frames and original source indices                      | Used by comparisons, not integrated into Dagster requests |
| Evaluation            | Same physical captures across selectors, selected before reprojection         | Preserve 35 parallel and 101 perpendicular heldouts       |
| Reconstruction preset | Existing `balanced_video` with chronological neighbors and GPS proposals      | Feature and match checkpoints published                   |
| Camera coverage       | Existing 85% source and split coverage gate                                   | Required, not relaxed                                     |
| Global adjustment     | Prefer the qualified GPU solver with verified raw-coordinate restoration      | Isolated cycle passes, active comparisons still use CPU   |
| Training              | Splatfacto, 20,000 steps, `SO3xR3` camera optimization                        | Comparison training not started                           |
| Opacity culling       | `0.005`                                                                       | User prefers this full-flight reference visually          |
| Densification         | `reset_alpha_every=200`, `stop_split_at=18000`                                | Same values for all four pending trainers                 |
| GPU idle budget       | 300 seconds soft, 900 seconds hard                                            | User policy, not a five-second staging requirement        |
| Storage               | Node-local scratch for hot I/O, durable checkpoint publication between phases | Preserve existing shared storage and placement rules      |

The overlap settings are estimates, not guaranteed three-dimensional overlap percentages. These
are experiment settings. They are not accepted defaults for unseen captures. Record resolved
parameters, source versions, image digests and helper versions with every run. Changing
resources alone does not invalidate completed extraction or matching.

## Experiment matrix

| Experiment                      | Controlled change                                          | Current evidence                                                | Decision                                   |
| ------------------------------- | ---------------------------------------------------------- | --------------------------------------------------------------- | ------------------------------------------ |
| Full-flight 20k reference       | Original settings                                          | Trained and exported, poor image quality                        | Retain as reference                        |
| Full-flight lower culling 20k   | Opacity threshold only                                     | User's preferred visible result, poor measured quality remains  | Candidate culling setting                  |
| Full-flight fixed poses 5k      | Camera optimizer disabled, shorter diagnostic budget       | Trained and exported                                            | Diagnostic only                            |
| ODM parallel                    | Native ODM selection, parallel direction                   | CPU reconstruction running, no trained output                   | Pending                                    |
| Adaptive parallel               | Adaptive selection, parallel direction                     | CPU reconstruction running, no trained output                   | Pending                                    |
| ODM perpendicular               | Native ODM selection, perpendicular direction              | CPU reconstruction running, no trained output                   | Pending                                    |
| Adaptive perpendicular          | Adaptive selection, perpendicular direction                | CPU reconstruction running, no trained output                   | Pending                                    |
| GPU adjustment handoff          | Phase-separated CPU registration and GPU global adjustment | One dense cycle passes, longer CPU continuation fails GPS check | Integration incomplete                     |
| Guided ratio 0.75               | Guided descriptor threshold, with fresh 0.80 control       | Small native test rejects eight traced outlier links            | Full trial pending, no default change      |
| Ground and joint reconstruction | Prepared Insta360 rig, then drone alignment                | Ground reconstruction is disconnected                           | Whole-source training and combination held |

The
[comparison recovery state](../tmp/tasks/splat/distance-frame-sampling-2026-11-14/run-recovery.md)
contains current artifact identities, snapshot counts and fix adoption. The
[comparison configuration](../tmp/tasks/splat/distance-frame-sampling-2026-11-14/comparison.json)
contains the resolved native experiment settings. The four comparisons are not the four
matching batches in the guided-ratio trial. The three current preview models are earlier
full-flight outputs.

## Integration gaps and acceptance

The current ingestion worker contract still specifies two frames per second and a 500-frame
cap. The four comparison workers use uncapped overlap selection instead. Parameterize that
policy through the existing ingestion assets and request identity before calling it integrated.
Do not introduce a second configuration loader or silently change existing request identities.

The four live comparison mappers explicitly disable GPU bundle adjustment. The isolated GPU
cycle passes raw-coordinate restoration and trajectory checks. A longer continuation fails
trajectory checks and remains held. Resolve the bounded registration interval before adopting
that handoff in active ingestion workers. Preserve complete feature and match databases while
replacing only the affected reconstruction phase.

A baseline becomes accepted after its existing ingestion path can complete these checks:

1. Resolve versioned sources and parameters without manual script edits.
2. Reuse valid published stages and resume after a worker failure without repeating earlier
   valid work.
3. Preserve native image, camera, track, source-coverage and trajectory checks.
4. Train, evaluate, export and verify the result in the existing preview.
5. Repeat with the same settings on another capture and report quality, runtime and resource
   use.

Visual quality remains an explicit acceptance decision until a measured quality threshold is
qualified. High camera registration alone does not prove a good splat. No complete comparison
splat or automatic incoming-video execution is claimed by this record. Follow
[TODO.md](TODO.md) for the active implementation task.
