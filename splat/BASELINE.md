# Video 3DGS baseline qualification

[Current drone and i360 reproduction recipes](RECIPES.md) summarize the reference settings.

Current local reference, November 19: we accept corrected ratio 0.80 at both 4k and 8k, with
little visible difference. Keep 4k as the efficient default and 8k as an optional continuation.
Use supported views, repaired geometry and native loss masks. We also accept the first stitched
pair of distinct sections and requests the complete capture. The full capture now completes 100
native patches and CPU composition. Full-set visual review and automatic Dagster execution
remain open. See the corrected geometry, adjacent-patch and complete-capture sections below.

The central defect in the full composition traces to patch view selection. Continuous source
imagery and valid parent geometry exist there. Feature-count thresholds and camera spacing
leave the strip without enough selected training observations. The native three-view gate then
removes valid seeds. Adding 24 existing views to `x003-y016` restores 1,395 of 1,717 diagnostic
target points, compared with 243 in its original input. The unchanged 4k recipe produces
visibly continuous central rows at the same camera. Slower Gaussian movement and an
oversized-Gaussian display probe do not remove the original defect. Preserve those negative
controls and the accepted full artifact.

The existing patch planner now selects training views by spatially balanced three-view track
support. Evaluation selection stays separate. Coverage estimates do not replace native
feature-binding, triangulation-angle, image-support or mask checks. A CPU qualification on the
two affected contexts takes 42.23 seconds. The targeted 71-view repair and the general 64-view
selector are distinct experiments; the latter has not yet been trained. Full-composition review
and repair of the neighboring context remain open. See the
[central artifact evidence](../tmp/tasks/splat/central-artifact-20261119/).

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
| Incoming and sorted capture triggers             | [Splat sensors](../ingestion/dagster/splat/sensors.py)                                                                                     |
| Discovery, reconstruction and combination assets | [Splat assets](../ingestion/dagster/splat/assets.py)                                                                                       |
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
raw pixel binding. No worker launcher packages it now: the November BA audit and
corrected-input ConfigMaps carried it until the November 19 cleanup, and the Dagster image
holds it without a caller. Dagster worker activation remains unqualified. Promote a proven
change into its existing owner and update that owner's callers and tests. Do not add another
scheduler, Job factory, node list or recovery controller for Splat. The
[Dagster workflow guide](DAGSTER_VIDEO_WORKFLOW.md) describes the current planning scaffold. It
does not yet launch qualified video workers automatically.

## Execution qualification for every phase

The [geometry audit](../ingestion/workflows/splat_geometry.py) and
[validation receipts](../ingestion/workflows/splat_validation_cache.py) now have maintained
ingestion owners. The COLMAP runner image packages the geometry audit and checks it at build
time. No worker packages the validation receipts now. Automatic Dagster worker activation
remains unqualified.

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
| Opacity culling       | `0.005`                                                                       | We prefer this full-flight reference visually             |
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
| Full-flight lower culling 20k   | Opacity threshold only                                     | Our preferred visible result, poor measured quality remains     | Candidate culling setting                  |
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

Two completed diagnostic splats are available in the existing local viewer:
[parallel 23k](http://127.0.0.1:63100/?model=parallel23k) and
[perpendicular 20k](http://127.0.0.1:63100/?model=perpendicular20k). Both finish native
training, held-out evaluation and Gaussian export. Local readback verifies byte counts, SHA-256
hashes, Gaussian properties and complete binary PLY payloads before publication. Original
reference PLY hashes remain unchanged. No new browser instance opens.

| Direction     | Saved checkpoint step | Held-out frames | Exported Gaussians |   PLY bytes | PSNR |  SSIM |
| ------------- | --------------------: | --------------: | -----------------: | ----------: | ---: | ----: |
| Parallel      |                23,000 |              28 |          3,000,924 | 744,230,746 | 8.64 | 0.108 |
| Perpendicular |                19,999 |             101 |          2,080,882 | 516,060,330 | 9.84 | 0.104 |

The parallel run exceeds its intended 20k target before the resume-bound repair. It keeps its
23k label. Perpendicular stops at step 19,999 after 20,000 total steps. An exact 20k parallel
comparison remains open. Both quality scores remain poor. The held-out views differ, so these
metrics do not rank the directions on matched cameras. Visual acceptance remains open.

Initial poses come from the original completed full-flight reconstruction. Native image
deletion derives copies without another SfM solve. Exact retained poses, source-image hashes
and complete native geometry checks pass. The parent model, RGB files, original three PLYs and
independent dense cohorts remain. These outputs do not qualify independent reconstruction or
automatic incoming-video execution through Dagster.

| Direction     | Original selected frames | Retained solved cameras | Train | Held out | Seed points |
| ------------- | -----------------------: | ----------------------: | ----: | -------: | ----------: |
| Parallel      |                      345 |                     330 |   302 |       28 |     197,415 |
| Perpendicular |                    1,013 |                   1,010 |   909 |      101 |     626,728 |

All 15 missing parallel and 3 missing perpendicular parent poses stay explicit in manifests.
Subset checks use the retained solved-camera cohort. Parallel retains 28 of 35 original
held-out poses. Complete retained-cohort registration does not prove full source coverage. The
independent dense comparisons retain their 85% source and split gate.

Both runs use opacity culling 0.005, SO3xR3 camera optimization and original image resolution.
CPU workers verify source and model hashes around native cache creation. The existing cache
owner saves exact native uint8 image and camera tensors. GPU workers check the same manifest,
source inventory, model and cache binding. No height filter or point cap is introduced.

The first direction workers exhaust 11 GB cards during densification. Their 3k and 2k
checkpoints and CPU exports remain. The maintained checkpoint repair preserves Parameter
identity, restored optimizer momentum and subsequent Gaussian growth. Both trainer image
sources apply it. A second repair preserves the total resumed iteration target. Native CPU
controls exercise the actual loop and final-save method. Exact-target retries finalize the
saved step without another optimizer step. Over-target retries fail before finalization.
Scheduler settings remain unchanged.

Both review axes and all local checks pass: 6,899 main tests and 171 Dagster tests, with nine
existing skips. Native controls pass for the repaired workers. New image publication and
production ingestion adoption remain separate tasks.

The shared Job resource owner accepts named NVIDIA resources while preserving its default. The
placement owner applies process exclusions to positive NVIDIA requests and limits in main and
init containers. Capacity discovery includes effective init-container requests. CPU-only
workers warm runtime and inputs before GPU admission. The corrected worker generator parses and
renders both cases with unchanged native resource requirements and all resume repairs.

The completed training uses a 48 GB RTX 8000. Perpendicular reserves four CPU cores, limits CPU
to 4.8 cores and uses four native threads. Its Job takes 44 minutes 50 seconds, including
startup, evaluation and export. Recorded peak GPU memory is 48,398 MiB. Async allocator
reservations do not establish a minimum VRAM requirement for another card.

Parallel evaluation runs separately on an 11 GB 2080 Ti and reuses the completed CPU export.
Only 614m CPU was available in that pool. The worker requests 500m, limits CPU to 600m and uses
one native thread. The Job finishes in 4 minutes 46 seconds, but mean GPU use is only 1.1%.
This is an availability fallback, not an efficient default. Profile parsing, checkpoint reads,
metrics and PNG encoding before changing phase boundaries or resource profiles.

Perpendicular cache loading exceeds the 300-second soft idle limit, then begins training before
the 900-second hard limit. One unused CPU-only image pull remains cold for over thirty minutes.
Its evidence is saved before cancellation, with zero GPU allocation. Improve local scratch,
input loading and image staging through the existing owners. Preserve the shared fault policy
and process-specific exclusions when changing nodes.

See the [delivery and qualification record](../tmp/tasks/splat/shared-pose-direction-20261118/)
for native results, exact hashes, manifests, failed attempts, runtime controls and viewer
receipts. Keep visual review, equal-iteration comparison and ingestion integration open.

## Central-blob review and next controlled test

Our review on November 18 finds similar central blobs in both completed direction splats. The
tests inherit the suspect SfM geometry, so they do not isolate point correspondences from
training behavior. Do not accept these outputs as a geometry repair.

The CPU descriptor replay is rerun against the retained source bytes. At ratio 0.80, all eight
traced depth-outlier links pass guided matching. At 0.75, none pass, while 164 of 185 reference
links remain. Native matching on one completed 10,109-pair shard gives different counts: the
fresh 0.80 control retains two traced links and 167 references; 0.75 retains none and 149. Keep
these results distinct. Neither demonstrates a complete splat repair.

A fresh read-only PVC audit finds complete matching receipts for shards 1 and 3, with
incomplete attempts for 0 and 2. Only the original-geometry fixed-pose retriangulation is
complete. Recover missing stages rather than repeating the completed matching or image
preparation.

The first controlled test keeps raw matches, descriptors, pairs, poses, intrinsics and training
settings fixed. Rebuild points from each fresh guided-matching branch with native
`point_triangulator --clear_points 1 --refine_intrinsics 0`. Audit point depths and fresh
control examples before training. If suspect geometry persists, test measured GPS position
priors and wider-baseline support separately. Surface-regularized training remains a later
alternative. Keep height filtering diagnostic. The
[primary-source research](../tmp/tasks/splat/floater-cause-2026-11-15/next-options-primary-sources-20261118.md)
records supported native controls, alternative trainers and limits. No new GPU trial starts as
part of this read-only investigation.

## Fast patch comparisons, November 18

Four smaller tests complete training, evaluation and Gaussian export through the existing
native phase owners. The [experimental profile](configs/training/fast-patch-diagnostic.yaml)
uses the existing YAML environment loader. No new ingestion or Dagster orchestrator is added.

The fixed cohort has 32 training views and four held-out views, split equally between verified
flight directions. Selection uses point co-visibility in a 24 by 18 metre horizontal patch and
spatially diverse camera positions. Native image deletion keeps 20,969 supported seed points.
It preserves all retained poses and known upper and below-ground outliers. No height filter is
applied. Full-capture coverage gates remain separate.

CPU workers prepare and verify the native half-resolution cache. Cached images measure 959 by
539 pixels after undistortion. The cache has 55.8 MB of uint8 pixels. The GPU worker stages
137.9 MB of inputs onto local scratch in 15.3 seconds. Final checkpoints, renders and exports
remain on the PVC.

All cases use seed 42, 2,000 steps, opacity culling 0.005 and the same held-out views. The fast
profile shortens refinement and stops splitting at step 1,000. Model resolution downscales are
zero, so short training uses the declared half resolution. Only camera refinement and scale
regularization differ within this matrix. Scale regularization keeps its native ratio of ten.

| Camera refinement | Scale regularization |  PSNR |  SSIM | LPIPS | GPU worker seconds | Peak GPU MiB |
| ----------------- | -------------------- | ----: | ----: | ----: | -----------------: | -----------: |
| SO3xR3            | off                  | 13.83 | 0.226 | 0.734 |                311 |          880 |
| off               | off                  | 14.50 | 0.305 | 0.652 |                276 |          876 |
| SO3xR3            | on                   | 13.69 | 0.232 | 0.729 |                298 |          880 |
| off               | on                   | 14.35 | 0.302 | 0.646 |                271 |          894 |

Worker times use container start and exit, excluding queue time. Every run stops at checkpoint
1,999 and produces all four held-out renders. Full export hashes, PLY payloads, viewer
coordinate composition and local HTTP delivery pass. Checkpoint hashes remain in the trial
record. The existing viewer now includes focused patch views. No new browser is opened.

Fixed cameras have the best PSNR and SSIM. Fixed cameras with regularization have slightly
better LPIPS. These scores do not establish a clear regularization benefit. Held-out renders
show recognizable rows with blur. Free-view blob improvement and visual acceptance remain open.
Do not increase quality solely because image scores improve.

The 11 GB worker requests 500m CPU and 4 GiB host RAM. Its CPU limit is 600m with one native
thread. The runtime confirms the container quota. Peak GPU memory stays below 0.9 GiB. Mean GPU
use across all phases is about eight percent. The longest observed zero-use span is 84.2
seconds, below the idle thresholds. Small tests expose startup cost, so profile native imports,
compilation and repeated phase setup before increasing CPU reservations.

Native CLI validation, exact input checks, all four end-to-end worker runs and both review axes
pass. The maintained change is experimental configuration and records. Focused validation
covers that scope. New trainer image publication, production Dagster adoption and
incoming-video automation remain unqualified.

The full geometry repair advances separately. All four matching shards now have complete 0.80
and 0.75 receipts with verified geometry bytes. The final shard reuses its accepted 0.80
control. Both fixed-pose point rebuilds are submitted as CPU-only Jobs with four native
threads. They use the maintained geometry auditor and its qualified compiled projection helper.
Their output audits remain required before repaired-geometry training.

See the [fast-test record](../tmp/tasks/splat/fast-iteration-20261118/) for exact selection,
parameters, profiles, native results, artifact hashes, viewer links and repeat instructions.

## Our review and clean overlay controls, November 18

We find all four fast patch trials good and see little difference between them. Use fixed
cameras without scale regularization as the simpler, faster control for further tests. This
accepts the fast profile for iteration. It does not accept the full-flight geometry.

The fast cohort differs from the larger direction cohorts in several ways. It mixes both flight
directions in 36 selected views and starts with 20,969 supported points. The direction cohorts
have 330 or 1,010 views and 197,415 or 626,728 seed points. The fast profile also uses a
shorter refinement schedule and half-resolution training from the start. All four fast trials
inherit the original SfM model. They do not yet isolate view selection, point support, mixed
angles or training schedule as the reason for their appearance. No height filtering is used.

We describe parallel 3k as mostly a point cloud with many stray points. Perpendicular 2k is low
fidelity. These intermediate exports remain diagnostics. Parallel 23k looks good on the end
past the road, but its center remains bad. Perpendicular 20k looks acceptable on the downslope,
but remains bad near the flight path. Preserve this spatial pattern as the target for the next
geometry comparison.

We also find the camera path visible in Trained splat mode. The overlay started enabled
independently of the reference selector. The maintained [review modules](review/README.md) now
hide it initially and clear it when selecting Trained splat, including the reference-error
fallback. The checkbox can still enable it explicitly. The generated reviewer links to these
modules instead of keeping another source copy. Versioned module imports bypass the older
cached controls. Native verification uses the existing Chrome tab and confirms the checkbox is
cleared after leaving the combined view. No browser instance or tab is created, and no PLY is
changed.

Both fresh point reconstructions complete with all 1,348 solved cameras, zero negative-depth
observations and maximum pose delta below 1e-12. Ratio 0.80 produces 994,036 points at pixel
RMS 1.2491. Ratio 0.75 produces 853,020 points at RMS 1.2107. Both reject all eight traced bad
feature tracks, so that observation alone does not establish an advantage for 0.75. Broader
stray geometry and free-view appearance remain unqualified.

The same 36-view subsets and CPU image caches are prepared for both rebuilt models through the
existing owners. They contain 22,944 and 19,815 seed points. Source-pixel identity and camera
normalization checks precede GPU admission. No larger quality run is submitted from this
review. See the [review record](../tmp/tasks/splat/review-feedback-20261118/USER-REVIEW.md).

## Controlled scope scaling, November 18

Use the accepted local recipe to find the largest clean, affordable training unit. Grow its
extent gradually. If larger units degrade, test overlapping neighboring units before adding a
tiled assembler. Keep the source pose solution shared within one continuous flight. Independent
drone and i360 captures still require verified alignment through the existing combination
owner. No alignment or Gaussian-merging adapter is qualified yet.

The first scaling trial doubles nominal selection area from 24 by 18 metres to 33.94 by 25.46
metres. It retains all original 36 views, then adds 32 training views. The resulting cohort has
64 training views balanced between flight axes and the same four held-out views. Source images,
calibration and original SfM geometry stay fixed. Native subset checks preserve source poses
and both known suspect tracks. No height filter is used.

Training grows from 2,000 to 4,000 steps, keeping expected visits per training image at 62.5.
Warmup, refinement cadence, split cutoff, SH progression, active means decay horizon and
checkpoint cadence scale with training views. Alpha reset remains every five refinements. Fixed
cameras, no scale regularization, half resolution and opacity culling 0.005 stay fixed. The
native CPU CLI accepts the exact profile. The selector replays the original cohort exactly and
preserves it as a strict subset of the expanded cohort.

| Measure               | Small fixed control | Twice-area trial |
| --------------------- | ------------------: | ---------------: |
| Training views        |                  32 |               64 |
| Held-out views        |                   4 |           Same 4 |
| Supported seed points |              20,969 |           38,465 |
| Training steps        |               2,000 |            4,000 |
| Matched PSNR          |             14.5039 |          14.4552 |
| Matched SSIM          |              0.3049 |           0.3115 |
| Matched LPIPS         |              0.6522 |           0.6339 |
| GPU worker seconds    |                 276 |              339 |
| Peak GPU memory, MiB  |                 876 |            1,076 |

The expanded worker stages 263.1 MB on local scratch in 32.4 seconds. Its native training phase
takes 170 seconds. The longest observed zero-use span is 54.1 seconds. All required source
checks, shared-pixel comparisons, four held-out renders, checkpoint and PLY hashes, binary
payload checks and viewer delivery pass. The GPU releases before CPU readback. The native phase
owners, shared placement policy and canonical environment loader are reused. No new ingestion
orchestrator or production deployment is added.

The common training pixels, held-out pixels and intrinsics match exactly. The native parser
normalizes each selected extent separately; verified transforms restore the shared reference
frame for review. Scope, seed support and normalization remain coupled. This is a practical
scaling result, not proof of one isolated cause. Central image scores show no obvious collapse
at twice the area. We subsequently accept this local preview; larger captures and remaining
full-flight blobs stay outside that acceptance.

We accept the expanded preview and ask to improve quality at the same extent. Pause further
area growth and neighboring-patch tests. Retain the overlap plan for later: use shared poses
and explicit overlap, measure seam agreement and duplicate opacity, then review separate
aligned layers before choosing trimming, blending or joint overlap refinement.

The next experiment retains all 68 views, source geometry and the 4,000-step schedule. Change
only native input downscaling from two to one. Prepare caches on CPU, then stage both qualified
datasets on local scratch. Evaluate the final checkpoint at full resolution and against the
accepted half-resolution cache. The latter preserves the old evaluation cameras and pixels for
fair image-score comparison. Preserve all checkpoints for later training continuation.

Keep CPU preparation, GPU idle guards, failure records and dynamic process exclusions. Reuse
the existing native and ingestion owners. The shared pose solve remains its own prerequisite.
Current source grouping must continue to separate flight variants and capture dates.

See the [scaling trial](../tmp/tasks/splat/scope-scaling-20261118/) for its exact selection,
profile, common-pixel proof, runtime measurements, artifact hashes and viewer URL.

## Fixed-area quality trials, November 18

We ask for better quality on the accepted twice-area patch. Keep its 64 training views, four
held-out views, 38,465 original seed points, fixed cameras and reference frame. No area growth
or height filtering is applied. The
[accepted local quality profile](configs/training/fast-patch-quality.yaml) uses the existing
YAML environment loader and native phase owners.

The first quality trial changes only native input downscaling from two to one. Training images
increase from 959 by 539 to 1919 by 1079 pixels after undistortion. The 4,000-step schedule,
seed, opacity policy and refinement cutoff stay fixed. CPU preparation verifies unchanged
source models, manifests, split order and byte-identical camera poses. Both qualified datasets
are staged on local scratch. The final checkpoint is evaluated at full resolution and against
the original half-resolution cache. Keep both metric sets; only the latter is directly
comparable with the control.

The 4k full-resolution trial completes native training, both evaluations, Gaussian export and
verified delivery to the existing reviewer. It exports 282,324 Gaussians. The worker takes 568
seconds, peaks at 1,710 MiB GPU memory and has a longest observed zero-use span of 70.1
seconds. Its matched PSNR rises from 14.4552 to 14.6243, while SSIM falls from 0.3115 to 0.3044
and LPIPS changes from 0.6339 to 0.6358. These scores do not establish an overall quality gain.
Renders still show blur relative to source RGB.

The second trial continues the saved 4k model and optimizer state to 8k total steps. It keeps
area, cameras, image resolution, seed support and the means decay schedule fixed. The split
cutoff stays at step 2,000. Native CPU qualification precedes GPU admission, and the worker
confirms resume at step 4,000 and completion at step 7,999. The 4k checkpoint and preview
remain available.

| Input resolution | Total steps | Matched PSNR | Matched SSIM | Matched LPIPS |
| ---------------- | ----------: | -----------: | -----------: | ------------: |
| Half, control    |       4,000 |      14.4552 |       0.3115 |        0.6339 |
| Full             |       4,000 |      14.6243 |       0.3044 |        0.6358 |
| Full, continued  |       8,000 |      14.6390 |       0.3315 |        0.5752 |

The 8k result improves matched SSIM and LPIPS. PSNR changes only slightly. Full-resolution
scores show the same pattern relative to the full-resolution 4k result: PSNR 13.5517 versus
13.5488, SSIM 0.2298 versus 0.2122 and LPIPS 0.7400 versus 0.7912. Keep the two evaluation
resolutions separate. Four held-out images and these scores do not replace free-view review.
The 8k continuation exports 280,013 Gaussians. Its worker takes 550 seconds, peaks at 1,490 MiB
GPU memory and has a longest observed zero-use span of 146.4 seconds. Both outputs pass exact
PLY hashes, binary payload checks, common reference-frame checks and existing-viewer delivery.
The accepted control stays unchanged. No GPU remains allocated to either completed trial.

The first staging attempt fails because the full-resolution image link resolves through an
empty comparison-scene mount. The worker stops before training and releases its GPU. The
corrected dependency order passes the exact mount test on CPU. The retry stages both scenes,
821.4 MB total, in 58.6 seconds. Retain the failed Job and log with the successful retry.

See the [fixed-area quality record](../tmp/tasks/splat/quality-fixed-area-20261118/) for exact
profiles, source and checkpoint hashes, matched-pixel proof, renders and viewer links. No
production Dagster adoption or new ingestion orchestrator is included.

## Visual acceptance of the quality trials, November 18

We review both full-resolution outputs and say both look great. Accept the 4k output for faster
review and the continued 8k output as the quality reference for this local patch. No further
density or quality sweep is required to establish this accepted reference.

Keep the exact 68-view selection, original geometry, fixed cameras and full-resolution cache.
The 8k reference continues the accepted 4k checkpoint and optimizer state. Its total worker
time is 1,118 seconds across both stages, compared with 568 seconds for the 4k output alone.
Preserve both outputs, both checkpoints and the half-resolution control.

This acceptance covers the tested local patch. It does not qualify larger captures, other view
selections, drone/i360 alignment, Gaussian fusion or production Dagster adoption. We now
request complete captures through overlapping patches and stitched outputs. Keep the accepted
training extent and recipe while qualifying those separate gates through the existing ingestion
and native phase owners.

The later detached-region audit finds that this diagnostic cohort includes whole distant
frames. Six source camera GPS positions lie more than 20 m outside the nominal rectangle; two
diagnostic cameras lie about 43 m outside it. These frames belong to the same continuous
flight. Camera distance alone does not establish whether an oblique frame observes the patch.
The source subset also retains 80 seeds with only one independent camera despite two or more
observation entries. Small pixel residuals and valid track references do not establish reliable
depth for these points. The small remote fragment contains very deep trained geometry, with
similarly deep nearby source seeds. Its exact Gaussian ancestry remains unproved.

Keep the accepted outputs unchanged as references. Each future tile needs explicit context
bounds and an independent-view support audit after subsetting. The repeated-feature explanation
for deep points needs a controlled repair comparison; output cropping alone does not prove a
repair. See the [diagnosis](../tmp/tasks/splat/detached-regions-20261118/).

The exact selector replay reproduces both saved cohorts. It confirms that the four diagnostic
cameras each have zero modeled point observations inside the selection rectangle. They bypass
the normal support threshold. The two required bad points are 113.44 m apart, and neither is
inside either rectangle. Native image deletion retains 13,686 of the expanded cloud's 38,465
seeds outside the nominal rectangle. That rectangle guides camera selection; it does not crop
images or the seed cloud. Quality runs preserve these inputs. One of four held-out views also
has zero ROI support, so the aggregate matched image scores include distant context. Keep this
limit explicit when comparing the central patch. See the
[selection lineage and replay](../tmp/tasks/splat/detached-regions-20261118/subset-lineage/).

## Corrected local geometry, November 18

We accept the corrected ratio 0.80 full-resolution 4k and continued 8k outputs, with little
visible difference. Keep 4k as the efficient default. The corrected cohort removes forced
diagnostic cameras. Both repaired point models preserve the source poses and reject the eight
traced bad feature tracks. Normal co-visibility support selects 64 training and four held-out
views. Native admission replaces two weak fringe views, retaining 30 parallel and 34
perpendicular training views. Held-out views comprise one parallel and three perpendicular
views.

The [training-subset owner](../ingestion/workflows/splat_training_subset.py) prepares a native
derivative within explicit XY context. Each seed needs three independent retained training
cameras and a two-degree triangulation angle. Duplicate-image tracks are rejected. Each image
needs at least 50 retained points. Native loss masks restrict training to the convex pixel
support of retained context points, with an eight-pixel margin. There is no height cut. The
usual source-pose, native import, full reprojection and source-byte checks remain separate.

The 0.80 input has 15,245 points; the 0.75 input has 13,439. Their fitted local heights span
about 4 to 10 m below the flight plane. These are local SfM values, not surveyed AGL. Original
seeds inside the same XY rectangle extend 43.4 m below that plane. Corrected source support,
view selection and masks change together, so this does not isolate one repair's effect.

Reuse the [accepted quality profile](configs/training/fast-patch-quality.yaml), appending the
native parser argument `--masks-path input/masks`. Keep fixed cameras and the 4k refinement
schedule. An 8k continuation changes the total target and restores the saved checkpoint and
optimizer. It does not repeat input preparation or add 8,000 more iterations.

The delivered 0.80 4k result has 134,326 Gaussians and peaks at 1,592 MiB of GPU memory. Its
mean sampled GPU use is 23.52 percent, with a longest observed zero-use span of 54.111 seconds.
The native Gaussian file remains unchanged. Its raw quaternion parameters need not have unit
length; valid finite nonzero orientations must not fail an export audit for that reason.
Original accepted exports have the same convention.

The 8k continuation exports 133,560 Gaussians. On the same four held-out masks, mean PSNR
changes from 15.376 to 15.444 dB, a gain of 0.068 dB. This small measured change agrees with
our visual assessment. Preserve both checkpoints. The native worker peaks near 4 GiB of host
memory with zero OOM events; the smaller cache estimate alone is not its RAM budget. The
corrected 0.75 4k export also completes and is available for review as `corrected0754k`.

The viewer can use each trial's actual scoped seed file through `seedFile`. Other models keep
their existing point reference. The full-frame held-out scores include context excluded from
training and must not rank the corrected patch against old mixed-context outputs. Use the same
supported pixel domain for a quality comparison.

GPU placement also checks advertised resource names and namespace quota. The H100 quota is
zero. A device-plugin lost-GPU failure holds haosu-09 under the existing process-specific fault
registry. CPU-only prefetch prepares the pinned image on other compatible hosts before GPU
allocation. The remaining workflow and complete-set stitching gates stay open. See the
[corrected-patch evidence](../tmp/tasks/splat/corrected-patch-20261118/).

## First adjacent-patch composition, November 18

Two distinct sections now complete native training and composition. Reuse the accepted
corrected 0.80 4k export for the first section. Move the neighboring training context east by
16.97 m, retaining the same 33.94 by 25.46 m extent and 50% overlap. Its 64 training and four
held-out views pass normal admission without replacements. Twenty-four selected images are
shared with the reference cohort. Its 18,427 seeds pass the three-training-view and two-degree
checks. Both patches inherit the exact repaired source poses.

The neighboring 4k export has 112,561 Gaussians. It peaks at 1,560 MiB of GPU memory; mean
sampled GPU use is 40.82 percent and the longest observed zero-use span is 42.058 seconds.
CPU-only planning and native masked-cache preparation precede GPU allocation. Training stages
the verified inputs locally through the existing native owner.

The [composition owner](../ingestion/workflows/splat_composition.py) uses pinned SplatTransform
3.11.1 on CPU. It preserves means, orientation, size and SH3 directional color under the
shared-frame similarities. The two source files remain unchanged. Half-open XY ownership
retains 42,848 Gaussians from the first section and 32,542 from the neighbor. The
75,390-Gaussian output takes 9.35 seconds to compose. Frame composition agrees within 7.2e-15.
No height filter is applied.

This pilot owns a 33.94 by 12.73 m interior domain, about 432 square metres. Training context
extends beyond that domain. It is not complete block coverage. Native viewer inspection shows
aligned rows without an obvious break at the join in the overview. We accept the stitched pair
and request the full capture. Matched held-out seam evaluation remains open. Independent
controls check SH3 radiance, anisotropic covariance, source preservation, ownership and
concurrent publication. Keep complete-set execution and production Dagster integration
separate. See the [pilot evidence](../tmp/tasks/splat/stitch-pilot-20261118/) and
[tool contract](tools/README.md).

## Complete-capture patch qualification, November 19

All 100 planned trainable cells complete the corrected 0.80 recipe at 4,000 steps each. The
batch reuses the accepted pair and trains 98 new sections. It uses the reviewed continuous P
flight from July 24, with RGB frames from recordings 0006 through 0008. Shared source poses and
the repaired parent model stay fixed. No source videos, accepted exports or saved checkpoints
are replaced.

Training contexts remain 33.94 by 25.46 m with 50% overlap. Their disjoint output cores are
16.97 by 12.73 m. The preferred cohort has 64 training and four held-out views. Native
admission can replace unsupported views or remove extra views above explicit floors. The
training floor stays at 32. Four boundary cells retain fewer supported held-out views, with a
minimum of one. Seed support, triangulation, image support and loss-mask rules stay unchanged.
The registration screen uses the reviewed flight identity and retains clip identity in each
physical capture record.

The spatial plan has 100 trainable cells and 150 held cells. The trainable cores contain
682,409 of 697,639 support-qualified source points, about 97.8 percent. The output owns about
2.16 hectares. Its bounding rectangle contains 52 explicit unsupported cells. These counts
describe the reconstruction footprint, not verified coverage of the whole vineyard block. The
compositor requires reasons and a complete domain partition for declared gaps. It rejects
undeclared gaps and overlapping ownership. Gaussian tails are not clipped at core boundaries,
and no height filter is applied.

CPU preparation and caching precede GPU admission. Native workers stage their prepared inputs
locally, use the container CPU budget and retain the pinned GPU extension check. CPU-only image
prefetch expands the compatible pool through shared health and process rules. The batch uses
bounded input, cache and GPU queues. Two workers finish training but lose GPU availability
during evaluation. CPU checks verify their complete step-3999 checkpoints, and new workers
recover evaluation and export with zero additional training iterations.

The full CPU stage reads 2.86 GB of source splats and retains 3,067,960 Gaussians. It takes
84.8 seconds through the verified workspace export, and 111.3 seconds through S3 upload and
full-byte readback. It requests one CPU and 12 GiB of RAM; observed cgroup memory peaks near
8.0 GB. It reserves no GPU. The final file is 760,855,674 bytes. Native float32 normalization
rounding requires a small rigid-fit correction, bounded at 1e-6 and reported per source. The
largest actual correction is below 4.6e-8. Reflections and material shear remain errors.

Both the contiguous 33-patch preview and the full 100-patch export load in the existing browser
tab. They have 1,373,747 and 3,067,960 Gaussians respectively. Their source files, frame
transforms, ownership bounds, hashes and receipts remain available. Outer wisps remain visible
and need diagnosis; full-set visual acceptance remains open. Thirty focused controls, complete
Mypy and both final review axes pass. This does not establish automatic execution for incoming
captures. Promote the qualified adapters into the existing ingestion and Dagster owners next.
See the [complete run record](../tmp/tasks/splat/full-set-20261118/).
