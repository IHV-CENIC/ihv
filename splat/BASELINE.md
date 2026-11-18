# Video 3DGS baseline qualification

November 17 status: the four original comparison Jobs are absent. Historical metrics record
deadline failures for all four Job names. Their deleted Pod logs remain unavailable, while
saved model checkpoints and matched databases remain available. Recovery resumes the earlier
qualified ODM checkpoint. Registration recovery reaches 1,307 cameras and passes the unchanged
pixel and GPS checks after GPU refinement and CPU raw restoration. The newer 2,002-camera
Adaptive checkpoint passes pixel geometry but fails the GPS check. Keep it out of training. The
standard monitor now archives independent Job failures outside their workers. A real recovery
failure passes automatic S3 archive readback. See [TODO.md](TODO.md).

Recovery now advances each comparison independently. The 1,802-camera ODM perpendicular and
1,302-camera Adaptive perpendicular checkpoints pass full geometry audits and the GPS check.
Their GPS RMS errors are 2.24 m and 0.92 m. The earlier 902-camera Adaptive parallel checkpoint
also passes its full geometry audit and GPS check. Later checkpoints drift. The ODM parallel
retry completes at 1,309 cameras with zero negative-depth observations and 1.0332-pixel RMS
error. Its GPS check passes at 4.368 m RMS and 9.990 m p95. CPU preparation for its next GPU
refinement is submitted. The retry takes 798 seconds, including 560 seconds for input/output
geometry audits and database binding. The earlier shared-workspace write error remains
unexplained. A read-only probe reports 3.6 TiB available under the 4 TiB quota. No new
comparison splat has completed. See the
[recovery evidence](../tmp/tasks/splat/comparison-resume-20261117/).

The goal is a parameterized ingestion pipeline that produces verified splats from new captures.
The baseline is still unqualified. A completed experiment does not establish repeatable
pipeline execution. The next completion target is one parallel comparison through
reconstruction, training, export and preview. Preserve the other three comparison cohorts and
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
The [maintained feature checker](../ingestion/workflows/splat_feature_binding.py) owns exact
raw pixel binding. Existing recovery workers package this helper through their current
launcher. Dagster worker activation remains unqualified. Promote a proven change into its
existing owner and update that owner's callers and tests. Do not add another scheduler, Job
factory, node list or recovery controller for Splat. The
[Dagster workflow guide](DAGSTER_VIDEO_WORKFLOW.md) describes the current planning scaffold. It
does not yet launch qualified video workers automatically.

## Execution qualification for every phase

The [geometry audit](../ingestion/workflows/splat_geometry.py) and
[validation receipts](../ingestion/workflows/splat_validation_cache.py) now have maintained
ingestion owners. Existing registration and raw restoration workers package these helpers.
Automatic Dagster worker activation remains unqualified.

Validation receipts bind complete native model files, validator sources, runtime identity and
policy. Feature receipts also bind the normalized database. Geometry never reads that database.
A complete input-validation hit requires both receipts. File changes, policy changes, damaged
receipts and backend changes prevent reuse. Publication uses independent temporary files and
atomic replacement. Input or validator changes during a check prevent receipt publication. An
optional cache-write failure retains fresh results with an explicit error record.

Registration and raw restoration force fresh checks on changed output. Restoration can publish
a geometry receipt without transferring a database it never reads. The next registration worker
can reuse that receipt. GPS, coverage, calibration and training gates remain separate. The
cache does not approve training. All checks still require immutable staged inputs.

The real-model profile records 153.65 million calls in 117.7 seconds with profiling overhead.
Python projection arithmetic, track processing and packing dominate. A small compiled CPU
projection helper preserves every independent track check, hash, percentile and summation
order. The controlled single-core trial improves a fresh audit from 66.8 to 58.2 seconds. The
remaining Python track and sort work limits that gain. This is not a cross-host throughput
guarantee.

The final guarded native test matches every full-model metric and proof hash. Reused geometry
takes 1.83 seconds versus 65.77 seconds for a forced fresh checked audit. Reused feature checks
take 7.28 seconds, including full-file identity hashing. Both checks together take 9.11 seconds
with receipts versus 76.57 seconds when forced fresh in that Pod. Keep the hashing cost
visible. No GPU is allocated for validation. The qualified helper is 15,248 bytes and uses one
CPU core. The existing launcher selects it by an explicit qualified binary digest. The worker
verifies that digest and loads a private local copy. Cache-hit admission also verifies the
binary. See the [native evidence](../tmp/tasks/splat/validation-cache-geometry-20261118/).

The feature-binding speedup passes a native differential benchmark on 24,851,507 feature rows
from the 1,309-camera checkpoint. On identical scratch inputs in one single-core Pod, the
original checker takes 21.404 seconds without profiling. The maintained bulk checker takes
3.117 seconds at the median of two runs. This is a 6.87-fold speedup for feature binding.
Complete result dictionaries and proof hashes match. The checker uses only the standard library
and bounds binary processing to 65,536 rows per chunk. SQLite still returns one image's feature
blob at a time. Peak benchmark memory is 205 MiB. Exclude the profiled first reference run from
performance claims. All 308 Splat tests pass, including 26 feature-binding controls. Both
reviews pass. See the
[benchmark evidence](../tmp/tasks/splat/validation-performance-20261118/).

The feature-binding benchmark does not establish a whole-cycle speedup across different hosts.
The receipt and geometry qualifications above extend this work without dropping changed-output
checks. Both reviews, 53 focused controls and the merged full gate pass. That gate verifies
6,845 main tests and 171 Dagster tests, with nine skips.

Before worker activation, verify each actual process, including nested tools. Record the exact
image and binary build, supported CPU/GPU backends, effective command, all thread pools and
applicable scaling measurements. Use container CPU affinity, CPU sets and quota when sizing
thread pools. Host CPU count alone does not establish the container's capacity. After
execution, record phase wall time, CPU seconds, peak memory, GPU activity, I/O and useful
throughput. Requalify after build, command, allocation or data-scale changes. The existing
ingestion requests now carry this evidence requirement. Automatic execution enforcement remains
unqualified because the worker adapters are not yet active.

| Phase                                         | Current evidence or required next check                                                                                                                                            |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Source staging and checkpoint publication     | CPU-only allocation and verified copies. Measure transfer throughput and queue/startup separately.                                                                                 |
| Video extraction and image normalization      | Existing comparison normalization uses eight isolated workers with one FFmpeg thread each. Audit decoder build and extraction worker settings before new captures.                 |
| Insta360 stitching and perspective projection | Existing stitching owner remains required. Verify SDK/backend capabilities and FFmpeg thread controls. Parallel view scaling remains unqualified.                                  |
| Feature extraction and matching               | Reuse published GPU-stage receipts and exact source bindings. Recheck native backend execution and batch memory at changed input scales.                                           |
| Registration and local adjustment             | Native mapper receives explicit thread count. Live eight-thread process loads reference BLAS/LAPACK. Test its small-problem multithreading threshold before changing the build.    |
| Global adjustment                             | Qualified Caspar GPU cycle uses one GPU. Preserve CPU preparation and raw restoration as separate allocations.                                                                     |
| Geometry validation and cache preparation     | Native reprojection audit and exact feature binding remain mandatory. Python audit time is measured separately from native solving.                                                |
| Training, export and combination              | Retain qualified trainer image/extension identities and full-flight references. Verify each actual phase's GPU/CPU use before admitting new comparisons. Combination remains held. |

The reusable CPU preflight reads Linux process affinity and the visible cgroup-v2 quota. It
records a conservative CPU-bound thread budget and rejects unavailable or invalid quota
information. The recovery worker checks its explicit solver thread count against that budget
before staging. Native probes confirm a 64-CPU host can expose only one allowed CPU to a
one-CPU container, or eight allowed CPUs to the eight-CPU trial. This does not establish the
best thread count, physical-core scaling or limits outside the visible cgroup mount. Other
worker adapters still need this preflight when they become active.

The three-minute registration trials retain all selected images, solver iterations and quality
gates. Two threads add 37 cameras and pass the pre-refinement GPS check. Eight threads add 78
cameras, but fail the unchanged GPS bound. On that same eight-CPU host, removing the
small-problem multithreading threshold adds 74 cameras with similar mean CPU use and also fails
the GPS check. Do not promote that override. The earlier two-thread trial used another host, so
it does not establish a causal scaling comparison. Retain its accepted 1,307-camera candidate
for GPU refinement. The
[performance record](../tmp/tasks/splat/execution-performance-20261117/) retains exact
commands, loaded-library identities, resource budgets and phase timings.

Recovery registration uses native cooperative time limits, rather than killing a whole capture
at an arbitrary wall time. The shared
[execution budget](../ingestion/workflows/splat_execution_budget.py) separates native
registration, finalization, measured staging/validation/publication overhead and scheduling.
Defaults allow 30 minutes for native finalization and three times measured overhead, with a
15-minute minimum. The default Job deadline rounds up to 15 minutes. Explicit deadlines cannot
truncate those allowances. These are conservative initial budgets, not progress-aware
extensions or completion estimates. Standard deadline and failure monitoring remains active.
Preserve periodic native snapshots and complete published checkpoints. Retire the old 24-hour
whole-cohort CPU comparison launchers rather than resubmitting them unchanged.

The GPU compute runner uses one continuous idle clock across initialization, staging, solving
and publication. Warn after 300 seconds and stop after 900 seconds without observed GPU
activity. Phase transitions do not reset that clock. Staging allows up to 900 seconds, while
productive solving allows 3,600 seconds. Scheduling, publication and cleanup have separate
allowances under a 135-minute outer Job cap. Monitoring faults interrupt the worker and reap
its native child. On a guard failure, container logs retain the typed cause and recent samples
without waiting for a failed PVC. Kubernetes CPU quantities remain separate from integer native
thread counts. This policy does not promote a fractional-CPU performance default. The corrected
native worker completes in 225 seconds with integer thread controls. Both reviews, five
accelerated runner controls and the full validation gate pass. The idle clock starts inside the
worker. Image pulls and volume mounts before container startup still need an allocation-level
guard through existing monitoring and ingestion owners.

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
| ODM parallel                    | Native ODM selection, parallel direction                   | Original worker absent, checkpoints retained                    | Pending                                    |
| Adaptive parallel               | Adaptive selection, parallel direction                     | Original worker absent, checkpoints retained                    | Pending                                    |
| ODM perpendicular               | Native ODM selection, perpendicular direction              | Original worker absent, checkpoints retained                    | Pending                                    |
| Adaptive perpendicular          | Adaptive selection, perpendicular direction                | Original worker absent, checkpoints retained                    | Pending                                    |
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

The recovered Adaptive parallel model has 0.925-pixel reprojection RMS but 10.04-meter GPS
trajectory RMS after proper similarity alignment. For the matched camera positions, the central
90-percent span is 173.1 meters along rows and 12.4 meters across rows in GPS. The aligned
model spans 167.4 and 33.6 meters, respectively. This is shape disagreement, not a translation
or uniform scale offset. The comparison mapper uses image-only adjustment. GPS matching
proposals do not impose position priors during that adjustment. Repeated texture, weak
cross-pass constraints and camera calibration remain hypotheses, not established causes. The
[shape diagnostic](../tmp/tasks/splat/recovery-monitoring-20261117/adaptive-shape-diagnostic.json)
retains the source hashes and method. No affine correction is admitted.

The current ingestion worker contract still specifies two frames per second and a 500-frame
cap. The four comparison workers use uncapped overlap selection instead. Parameterize that
policy through the existing ingestion assets and request identity before calling it integrated.
Do not introduce a second configuration loader or silently change existing request identities.

The original comparison mappers explicitly disable GPU bundle adjustment. The recovered ODM
cycle separates CPU registration, GPU adjustment and CPU raw restoration. Its 1,270 cameras
pass the unchanged GPS bounds: 4.24-meter RMS and 9.62-meter 95th-percentile error. GPU compute
finishes in 48.2 seconds and releases the GPU before CPU restoration. The rejected Adaptive
model and earlier failed continuation remain held. Qualify repeated bounded cycles before
adopting that handoff in active ingestion workers. Preserve complete feature and match
databases while replacing only the affected reconstruction phase.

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

## Shared-pose direction diagnostics, November 18

Two checkpoint previews are exported and hash-verified in the existing local viewer. The
parallel preview is step 3,000; perpendicular is step 2,000. These are incomplete diagnostic
runs. Neither is an accepted 20k comparison. Their initial camera poses come from the original
completed full-flight reconstruction. Native image deletion derives copies without another SfM
solve. Exact retained poses, source-image hashes and complete native geometry checks pass. The
parent model, RGB files, three prior PLY references and independent dense cohorts remain.

| Direction     | Original selected frames | Retained solved cameras | Train | Held out | Seed points |
| ------------- | -----------------------: | ----------------------: | ----: | -------: | ----------: |
| Parallel      |                      345 |                     330 |   302 |       28 |     197,415 |
| Perpendicular |                    1,013 |                   1,010 |   909 |      101 |     626,728 |

All 15 missing parallel and 3 missing perpendicular parent poses stay explicit in manifests.
Subset checks use the retained solved-camera cohort. In particular, the parallel subset has 28
of the original 35 held-out poses. Do not confuse complete retained-cohort registration with
full source-selection coverage. The independent dense comparisons retain their 85% source and
split gate. The two diagnostic held-out sets differ, so their image metrics alone will not
provide a matched-view quality ranking.

Use the original 20k, opacity-0.005, SO3xR3 recipe and original image resolution. CPU workers
verify source and model hashes before decoding, after decoding and after cache creation. The
existing prepared-cache owner saves exact native uint8 image and camera tensors. GPU workers
check the same manifest, source inventory, native model and serialized-cache binding. No height
filter, point cap or lower-resolution replacement is admitted.

The first direction workers exhaust 11 GiB cards during densification. Saved checkpoints remain
valid. Existing CPU-only native export produces both previews. Local readback verifies complete
byte counts and SHA-256 hashes before adding viewer entries. The viewer applies the known
parser-coordinate transform and labels the intermediate checkpoints. No new browser instance
opens.

A separate native resume defect is reproduced: the pinned Splatfacto loader replaces Gaussian
Parameter objects after optimizers are constructed. Restored optimizer groups keep the old
references. The maintained trainer repair resizes each existing parameter's data instead.
Native CPU controls prove momentum restoration, successful Gaussian growth and a subsequent
optimizer step. Both image definitions apply the repair. The repaired GPU continuation passes
the previously failing growth operation at step 3,500, then reaches the physical VRAM limit at
about step 3,700. It does not complete 20k. The async allocator remains a diagnostic setting,
not a qualified memory-size guarantee.

Both code-review axes and all required local checks pass: 6,866 main tests, 171 Dagster tests,
with nine existing skips. The GIS type check uses the documented installed GDAL interpreter.
The repair is exercised through the actual controlled worker. A newly built image and a
complete automatic incoming-video run are not claimed.

GPU discovery previously queried only `nvidia.com/gpu` and regular-container requests. NRP also
advertises product-specific resource names. Init-container maxima also affect scheduling. The
corrected diagnostic lookup finds an untainted 48 GiB RTX 8000. CPU-only runtime and input
warming pass there. The existing eight-worker ordered reader warms 14.35 GB in 202.6 seconds
without reserving a GPU. The larger-card continuation passes 4k. Full 20k evaluation/export
stays open. Use the
[delivery and qualification record](../tmp/tasks/splat/shared-pose-direction-20261118/) for
manifests, exact digests, failure logs, native controls and viewer receipts.

The shared Job resource owner now accepts a selected NVIDIA resource name. The default remains
`nvidia.com/gpu`. The shared placement owner detects positive NVIDIA requests and limits in
main and init containers, so product resources retain process-specific fault exclusions. Both
review axes, 79 focused controls and all local checks pass: 6,892 main tests and 171 Dagster
tests, with nine existing skips. The rendered native requirements match the running RTX 8000
workers. Automatic product-resource discovery through ingestion remains a separate task.

The pinned native trainer counts `max_num_iterations` as additional steps after checkpoint
restore. The first larger-card parallel continuation therefore finishes at step 23,000. The
exact 20k checkpoint gate holds it before evaluation. Its durable checkpoint and completed
training log remain. Export and evaluation continue from that checkpoint without another
training pass. This output must retain its 23k label and intended 20k target.

The existing checkpoint repair owner now preserves the configured total iteration bound. Native
CPU controls exercise the actual training loop and native final save. Fresh and partial runs
stop at the target's last step. An exact-target retry finalizes that step without another
optimizer step. An over-target retry fails before finalization. Scheduler settings remain. Both
review axes and 23 focused controls pass. Full training, evaluation and viewer acceptance
remain separate checks for each output.

The completed parallel 23k diagnostic is exported and hash-verified in the existing viewer.
Its PLY contains 3,000,924 Gaussians and 744,230,746 bytes. Evaluation and visual acceptance
remain open. CPU-only export uses the declared final checkpoint instead of the config's old
resume step. Canonical native entrypoints avoid the diagnostic wrapper's annotation error.
The perpendicular worker keeps its active optimizer state and selects step 19,999 for later
phases. Its verified native cache loading exceeds five minutes before productive GPU training.
Profile and reduce that startup cost through the existing cache owner.
