# Video 3DGS workflow in Dagster

The ingestion definitions include `map_splat_workflow_job` in the `splat_workflow` asset group.
This scaffold writes capture plans and worker requests. It does not submit GPU Jobs or merge
splats. A successful Dagster run proves that the request reports were written.

The [baseline record](BASELINE.md) owns the current experiment matrix, candidate settings and
integration status. Keep orchestration in the existing `ingestion/` assets and shared worker
owners. Native experiment scripts are qualification tools, not another production pipeline.

## Capture discovery

The first asset reads sorted metadata reports and organized intake reports. Production
derivative planning also embeds its video candidates under `splat_workflow`. Two sensors start
planning after incoming derivative or sorted inventory materializations. Historical runs can
supply both report paths to include pending uploads.

Candidates require a shared local capture day and a shared field block. Membership can come
from a canonical path or positive GPS sample counts inside a field boundary. Those samples can
include transit footage. Disjoint GPS extents remain visible for review. Route names, GPS
extents and field membership do not prove visual overlap.

`ingestion/workflows/splat_route_frames.py` selects the frames of a drone route whose camera
looks at sensor positions. It reads the position and gimbal angles of each DJI SRT record,
treats a level camera as transit, and joins the covering frames into clip intervals. It also
tells a file split from a recording break between clips.
[Qualification](../tmp/tasks/splat/route-frames-1213/README.md)

`map_splat_02_reconstruction` binds that selection to each drone request through
`ingestion/workflows/splat_route_binding.py`. It reads the `.SRT` sidecar next to each drone
`.MP4` from S3 and the sensor positions of the source blocks from the live PostGIS catalog.
Each request stores the result in `route_intervals`, keyed by source version. A drone request
without selected intervals gets the `route_intervals_required` hold. A missing sidecar, a block
without sensor positions, a route that never looks at a sensor and an unreadable sensor catalog
all give this hold. The binding runs after the optional prepared COLMAP screen, so that screen
keeps its own frame list.

We report sensor-area flights since about May, at about 5–10 meters and a camera angle of about
30 degrees. Most tracks follow rows. Some use cross-grid or perpendicular tracks. Insta360
captures cover the sensor rows and two or three rows on either side. These are capture context,
not verified measurements for each file.

The initial altitude screen uses a maximum takeoff-relative height below 50 meters. Relative
height is not terrain clearance. Negative relative heights can occur below takeoff. Missing
altitude and higher flights stay in the list with execution holds. Pending sorting, missing
object identities and source review findings also produce holds. Backup folders and derivative
inputs are excluded.

Discovery keeps RGB drone videos and excludes concurrent DJI multispectral or false-color
recordings. Excluded object keys remain in the evidence. A missing excluded multispectral
object does not hold an otherwise verified RGB source.

Each block/day candidate includes all nominated drone and Insta360 source sets. Insta360 lens
pairs count as one clip. Native GPS endpoints and timing nominate recording continuations
within 20 meters and 15 minutes. Conflicting tracks and small timestamp overlaps require
review. Every clip remains an independent input. The plan preserves breaks between recordings.

## Reconstruction and combination

The second asset writes a baseline per drone flight and assembled ground capture, plus a joint
request per flight and the eligible Insta360 sources. Distinct experimental missions stay
separate. A cross-grid flight retains both grid directions, even when its recordings have high
mutual overlap. File boundaries do not define flight variants.

The default `drone_flight_registry_path` reads
[`reviewed_splat_drone_flights.json`](../ingestion/config/reviewed_splat_drone_flights.json).
Each reviewed recording binds exact RGB object keys, sizes and ETags to current source
versions. Changed or missing recordings hold the affected flight. A `recording_continuation`
group requires a flight identity, matching camera and optical settings, and every chronological
recording link. Defaults allow a gap of at most two seconds and an endpoint distance of at most
ten meters. Direction and takeoff-relative height can change within the flight. The evidence
retains native telemetry hashes and explicit frame selections.

P on July 24 groups recordings 0006–0008 as one cross-grid flight, following our correction and
full native telemetry. The recording gaps are 0.033 and 0.032 seconds; endpoint distances are
zero and 0.534 meters. All three have 3840 by 2160 RGB frames at 30000/1001 FPS and a constant
-35-degree gimbal pitch. The 0008 selection ends at 183 seconds, before its return climb. The
requests retain one complete-flight baseline, one ground baseline and one joint reconstruction.
Unknown flight relationships remain separate until reviewed.

An optional `drone_grouping_report_path` on `map_splat_02_reconstruction` supplies assessed
complementary-flight evidence. The JSON report contains `groups` and optional `policy`. Each
group binds exact `source_versions`, complete matching `parameters_by_source`, an
`evidence_uri`, `coverage_basis: camera_footprints`, every `pair_overlaps` measurement, the
`individual_block_coverage` fractions and `combined_block_coverage`. Required parameters are
camera, spectral mode, track pattern, gimbal pitch, height value and reference, focal length,
resolution and frame rate. Unknown or different settings keep recordings separate. Buffered GPS
tracks cannot establish camera coverage or terrain clearance.

Default thresholds require pair overlap at most 0.25, combined block coverage at least 0.8, and
a coverage gain of at least 0.1 over the largest individual coverage. The policy keys are
`max_mutual_overlap`, `min_combined_block_coverage` and `min_coverage_gain`; all three can be
set in the report. These are trial thresholds, not measured properties of the selected flights.
Groups require evidence for every pair. Conflicting groups remain separate. Each admitted
flight retains a baseline for comparison, and each combination request identifies its joint
reconstruction.

When both capture types have eligible sources, joint requests exclude sources with holds.
Discovery retains every nominated source, and requests list excluded source versions. Requests
retain source object keys, sizes, ETags, camera groups and a content-based identity. They
require source readback, panorama preparation, frame sampling, camera checks and exports.
Evaluation splits occur before panorama reprojection to keep duplicate views out of evaluation.

Request profiles are `splatfacto`, `odm_opensplat` and `infinisplat_v3`. All execution adapters
remain unqualified. These names select contracts, not installed trainers. ODM/OpenSplat
requests with Insta360 inputs retain a perspective-conversion hold. The existing
[scene workflow](ARCHITECTURE.md) owns COLMAP and trainer Jobs.

The third asset writes alignment and combination requests. It requires verified source splats,
a similarity transform, independent geometry checks and aerial-to-ground renders. A future
worker must transform Gaussian shape and view-dependent color correctly. Source splats remain
preserved. Publication stays withheld. Larger capture-date differences remain disabled until
same-day trials have positive results.

## Native preparation under qualification

Frame sampling targets two samples per second across the complete selected interval. The
per-video cap is unset by default. Set `max_frames_per_video` on `map_splat_02_reconstruction`
for a capped comparison. This setting changes the request identity. The sampler keeps original
frame indices and honors reviewed trims.

The existing frame extractor handles drone RGB. The MediaSDK adapter exports stabilized
Insta360 panorama samples with optical-flow stitching. It validates native output even when the
SDK returns success. Blank and identical sampled images fail. An explicit terminal-frame
exception permits only the missing final native frame; all interior samples remain required.
Cached samples can finish projection without repeating stitching, with object identity checks
before rebinding updated inventory metadata.

Six perspective views, at yaws 0, 45, 90, 180, -90 and -45 degrees, use known pinhole
intrinsics and relative camera rotations. A batch plan made before December 20 records no yaws
and keeps its four faces at 0, 90, 180 and -90 degrees, so it resumes only with those faces.
COLMAP can load their calibrated rig before matching, with fixed relative sensor poses. The
prepared manifest keeps physical capture membership for evaluation splits. Person masks use
pinned local Torchvision weights from the existing trainer stack. Mask artifacts retain input
hashes, detections, settings and static-pixel conventions for both COLMAP and Nerfstudio.

The `balanced_video` COLMAP preset uses 1920-pixel images, 16,384 SIFT features, guided
matching and 20 sequential neighbors. A 16,384-match limit and one matching worker bound GPU
memory. Optional `COLMAP_EXTRA_PAIRS` supplies loop or cross-source match proposals, which
still require geometric verification. `COLMAP_MASK_PATH` and `COLMAP_RIG_CONFIG` select masks
and calibrated rigs. `COLMAP_CAMERA_PARAMS` supplies an initial intrinsics prior. The runner
detects COLMAP 3 and 4 option families and disables CUDA in CPU-only allocations. Matching
stops on a reported initialization failure even when COLMAP returns exit status zero.

GPU bundle adjustment also requires a GPU-enabled Ceres library. The original COLMAP 4.0.4
image has CUDA feature extraction but CPU-only Ceres. Build `Dockerfile.gpu-solvers` through
the existing image builder to compile pinned Ceres, cuDSS and headless COLMAP sources. This
variant supports the SIFT reconstruction path and disables ONNX, GUI and CGAL features. The
build checks both dense and sparse CUDA solver support without allocating a GPU. Native device
execution and reconstruction quality remain separate promotion checks. The solver recipe
defaults to a pinned internal runtime base. Override `COLMAP_BASE_IMAGE` for another compatible
base. `COLMAP_GPU_ARTIFACT_DIR` can select a mounted recovery directory for compiled Ceres and
complete solver archives before runtime-image assembly.

`COLMAP_BASE_IMAGE` selects this solver image when building the existing runner. GPU mapping is
the shared default: `COLMAP_MAPPER_USE_GPU=1`, with a positive `COLMAP_GPU_COUNT`. The
checked-in scene pins the qualified GPU solver runner. Use that runner for new scenes. The
runner rejects a missing capability probe or a reported CPU fallback. Explicit CPU jobs must
set both `COLMAP_MAPPER_USE_GPU=0` and `COLMAP_GPU_COUNT=0`. Staging, compilation and checks
that do not use CUDA keep zero GPU allocations. `run_colmap_mapping` accepts an existing
matched database without repeating extraction or matching. `COLMAP_MAPPER_INPUT_PATH` selects a
retained pose model. `COLMAP_MAPPER_IMAGE_LIST` restricts a new incremental reconstruction to
the listed image names while reusing cached features and pair matches. Use one name per line,
relative to the image root. An absent, empty or whitespace-only file stops the run. Leave the
setting empty to use all database images. Direction comparisons must use independent mapping
outputs and restrict each training dataset to its selected images. Use
`COLMAP_SNAPSHOT_FRAMES_FREQ` and `COLMAP_SNAPSHOT_PATH` for periodic persistent snapshots.
`COLMAP_MAPPER_TIMEOUT_SECONDS` stops a CPU mapper at that many seconds after its shell
started. The best snapshot then goes to `COLMAP_MAPPING_HANDOFF`, and the mapper exits with
status 4. `COLMAP_MAPPER_NUM_THREADS` sets the mapper CPU thread count. These controls also
pass through the existing scene configuration and Job renderer. GPU mapping promotion currently
targets incremental mode. Keep CPU and GPU resource allocations separate in the Dagster worker
path.

`run_colmap_pair_matching` adds explicit image pairs against cached features. It uses the same
matching policy as the full reconstruction path and does not run extraction or mapping.
Preserve chronological capture order when proposing these pairs. Split labels must not separate
neighboring train and evaluation frames in the matching order.

The shared model selector accepts both flat resumed models and numbered model directories. It
reads registered-camera counts from legacy output and COLMAP 4 logs. Workers must use its
selected path rather than assume `sparse/0`.

The trainer backports the public `packaging.version` import for Torch's legacy extension
loader. This retains the qualified Torch/CUDA family and current Setuptools. Both trainer build
stages use the same repair helper. `BASE_TRAIN_IMAGE` selects an existing base for the thin
trainer build. Set `BUILD_TRAIN_BASE=0` when reusing a cached base. Native CUDA-extension
compilation and device checks remain required before training.

The camera-registration screen reads COLMAP text models before training. It checks each source
separately, including coverage of its train and evaluation captures. It also checks
virtual-view coverage, camera-center extent, point counts and median reprojection error.
Defaults require 85 percent source and split coverage, two training captures, one evaluation
capture, 100 points and median point error at most two pixels. All thresholds have CLI options.
A failed screen writes its report and returns a nonzero exit code. Passing this screen does not
prove geometric accuracy or splat quality; both remain explicit later checks.

The held-out stage [`splat_holdout_audit.py`](../ingestion/workflows/splat_holdout_audit.py)
checks a fixed-pose binary model before training. It rebuilds each point from training
observations only and scores each held-out view against those points. A held-out view passes
with at least 50 observations and a 90th-percentile error at most 4 px. A track counts when its
training views span three captures and two degrees and reproject within 2 px. The gate also
requires 85 percent admitted views in each direction, at most two missing views in a row, and
five of six passing held-out views in each held-out direction. Image names give each view's
direction, capture and split through the `--name-pattern` option. Every rule is a policy key. A
held gate writes its report and returns a nonzero exit code.

The seed fill stage [`splat_seed_fill.py`](../ingestion/workflows/splat_seed_fill.py) adds
ground seed points to a binary model before training. Splatfacto only clones and splits the
Gaussians that it starts with, so ground far from every seed can stay empty. The stage tests a
0.25 m lattice in world metres inside the context bounds. A lattice point gets a seed when it
is more than 0.45 m from every seed, has seeds in all four quadrants and at least 8 seeds
within 2 m, and at least 6 training views see it 16 px inside the image. The new point takes
the 10th percentile of the nearby seed heights and the median colour of the seeds at or below
the 25th percentile height. It has no track, so the screens and the loss masks do not change.
Run the stage after the camera-registration screen, because the screen needs a track for each
point. The `--geometry` file gives the similarity to world metres and the context bounds. Every
rule is a policy key. The stage stops with the model unchanged when it would add more than 25
percent of the seed count.

These native preparation checks do not qualify camera registration, splat training or live
Dagster execution. The active [run record](../tmp/tasks/splat/video-e2e-2026-11-13/README.md)
tracks those gates and the selected image digests.

## Run the scaffold locally

Use the isolated Dagster environment from the repository root. Supply complete report paths
that this process can read.

```python
from ingestion.dagster.dagster_defs import load_definitions

job = load_definitions().resolve_job_def("map_splat_workflow_job")
result = job.execute_in_process(
    run_config={
        "ops": {
            "map_splat_01_discovery": {
                "config": {
                    "report_paths": [
                        "tmp/sorted-media-metadata-report.json",
                        "tmp/organized-intake-report.json",
                    ]
                }
            },
            "map_splat_02_reconstruction": {"config": {"backend": "splatfacto"}},
        }
    },
    tags={"splat/output-root": "tmp/splat-workflow"},
)
assert result.success
```

Each run writes `discovery.json`, `reconstruction.json` and `combination.json` in its own
directory. Cluster runs use the existing Dagster S3 artifact root.
`MAP_SPLAT_HISTORY_REPORT_PATH` overrides the historical sorted report location. Sensors prefer
a published S3 report URI when materialization metadata provides one. Unreadable input reports
fail the run rather than silently dropping historical candidates.

The job reserves two CPUs and 8 GiB of memory, with a 16 GiB memory limit. This accounts for
decoding the full inventory. Native peak memory remains to be measured. No GPU is reserved by
this scaffold.

## Backend evaluation

- [Splatfacto](https://docs.nerf.studio/nerfology/methods/splat.html) provides the existing
  COLMAP training baseline.
- [OpenSplat](https://github.com/WebODM/OpenSplat) accepts ODM/OpenSfM perspective
  reconstruction.
- [InfiniSplat v3](https://github.com/zju3dv/InfiniSplat/tree/main/InfiniSplat_v3) provides RGB
  and calibrated-pose inference candidates.
- [Horizon-GS](https://city-super.github.io/horizon-gs/) targets joint aerial and ground
  reconstruction.
- [SkySplat for Blender](https://github.com/kyjohnso/skysplat_blender) provides a drone-video
  workflow to review for headless use.
- [SkyAnchor](https://arxiv.org/abs/2609.13903) studies adding ground captures to an existing
  aerial scene.

InfiniSplat v3 documents panorama preparation and optional pose-conditioned inference. Its
[preparation guide](https://github.com/zju3dv/InfiniSplat/blob/main/InfiniSplat_v3/docs/prepare_data.md)
requires calibrated pinhole images, camera poses and matching intrinsics for pose mode.
Single-panorama view generation does not establish translation between recording positions. Its
[project license](https://github.com/zju3dv/InfiniSplat#license-and-project-use) requires
registration for organizational project use. Record that requirement before activation.
SkySplat for Blender is distinct from the satellite reconstruction project with the same name.

## Required qualification

Qualify exact worker images, source staging, stitching and frame preparation before GPU runs.
Compare drone-only, Insta360-only, joint reconstruction and separately aligned splats on one
same-day sensor area. Check recording breaks, source registration, scale, overlap and export
readback. Retain visual results before combining different capture days.

### Node placement

Scene submissions read `k8s/config/cluster-node-exclusions.json` through the shared policy
owner. Workers, GPU preflights and the delegated runner use the `dagster-runs` profile; image
builds use `ml-build`. Reasons and review dates remain in that registry. Exclusions from
unrelated workload profiles do not apply. Process-level compatibility scope is a pending
enhancement in `TODO.md`.

Set `COLMAP_ELIGIBLE_NODES` or `TRAIN_ELIGIBLE_NODES` to a comma-separated hostname pool. Leave
a pool empty to let Kubernetes choose among non-excluded nodes. Existing stage selectors,
affinity and resource requests also apply. `COLMAP_AVOID_NODES` and `TRAIN_AVOID_NODES` add
run-local exclusions. Preflight retries retain all failed hosts for that stage and carry them
into worker manifests. They do not change the registry. Builds accept `BUILD_ELIGIBLE_NODES`
and `BUILD_AVOID_NODES` through the same policy owner. Changing pools requires no image
rebuild. Warm and qualify a runtime on candidate hosts without a GPU allocation before adding
those hosts to a GPU training pool.

`TRAIN_GPU_MEMORY_MIB` sets the GPU memory need of the train stage in MiB. The policy owner
adds the selector `nvidia.com/gpu.memory Gt <need - 1>` to the trainer and to its GPU
preflight, so both run only on GPUs with at least that much memory. `scene_defaults.yaml` sets
12000, from the v7 peak of 8,941 MiB with headroom. A scene profile sets its own measured need,
and 0 removes the selector.

## Performance and Kubernetes execution contract

Prefer verified GPU implementations and useful parallel work. Resource requests must follow
measured phase behavior on representative inputs. A GPU-enabled solver flag, a CUDA context, a
successful build, or a node's advertised capacity does not establish useful acceleration.
Record wall time, effective CPU cores, throttling, GPU utilization and VRAM, bytes transferred,
scratch use, I/O waits, peak memory and checkpoint time for each phase. Compare quality and
coverage as well as throughput. Increase workers and resources together, then measure again.

Each adapter must declare its compute and storage behavior before activation:

| Phase                                                               | Placement and allocation                                                    | Working storage and handoff                                                             |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Ingest, inventory, verification, extraction planning                | CPU/I/O hosts, zero GPUs                                                    | Local scratch; fetch required sources once and retain source identities                 |
| Frame selection, stitching/projection, normalization, pair planning | CPU workers, or a separately qualified GPU implementation                   | Local media and metadata; preserve physical-capture splits and recording continuations  |
| Feature extraction and pair matching                                | Qualified GPU workers where measured faster                                 | Local feature databases; shard independent work with explicit merge and identity checks |
| Camera reconstruction and adjustment                                | Qualified accelerated backend; CPU allocation for CPU-bound implementations | Local SQLite and models; periodic durable pose snapshots                                |
| Image/data preparation                                              | CPU/I/O hosts, zero GPUs                                                    | Compare compact local inputs and bounded prefetch with full decoded caches              |
| Gaussian optimization and image rendering                           | Qualified GPU workers; scale within a scene only after a measured benefit   | Ready inputs, compiled extensions, bounded loading and reusable local data              |
| PLY serialization, reports and artifact publication                 | CPU/I/O hosts, zero GPUs when the exporter permits                          | Local output first, then one verified durable publication                               |

Use `k8s.nodes.cluster_node_exclusions.constrain_cpu_job_nodes` with a current node inventory
for bulk CPU work. It retains workload health exclusions and rejects accelerator reservations.
It excludes accelerator hosts, including hosts reporting zero usable devices. Setting a GPU
request to zero alone does not keep a Pod off scarce GPU hosts. Compute compatibility and
transient health remain separate decisions; a CPU placement rule is not a global node fault.
GPU submissions must also apply the current shared health registry and their qualified
runtime/hardware pool. Preserve region, architecture, storage and topology constraints.

Use node-local scratch for working video, repeated image access, SQLite, temporary tensors and
intermediate models. Use object storage or the selected PVC for source durability, immutable
checkpoints and completed artifacts. Pack large collections of small files when measurements
justify it. Bound transfer concurrency and in-flight buffers. Preserve explicit byte counts,
hashes and source manifests. Do not copy an entire flight when a phase needs only a prepared
subset or feature shard, and do not repeat bulk transfers for each downstream command.

A PVC describes a claim, not a performance guarantee. Node-local persistent volumes can retain
prepared data between Pods when verified capacity and topology permit. `emptyDir` belongs to
one Pod and cannot provide a cross-Job cache. CPU init containers in a GPU Pod still leave the
Pod's GPU allocation reserved during initialization. Do not use them to disguise a bulk staging
phase. Check actual local-volume availability, attachment behavior and failure recovery before
relying on a shared cache. Where transfer to a GPU host is necessary, use only prepared inputs,
measure the transfer cost and choose adequate I/O and scratch capacity. Keep bulk ingest and
filtering off scarce GPU hosts.

Size working sets from actual shapes and representation. For example, 8,804 RGB images at 1920
by 1080 require about 54.8 GB before metadata when decoded to uint8. Writing, verifying,
rehashing and rereading that cache can multiply I/O. Compare it against compressed local images
and bounded parallel loading before committing to that representation. A larger memory request
cannot cure serial I/O. A larger CPU request cannot accelerate a single serial worker.

Before GPU admission, finish downloads, dependency compilation, source verification and other
independent CPU preparation. Validate that the selected data path can feed compute within its
measured budget. Separate final serialization/publication from training. Record GPU phase start
and finish times and investigate sustained inactivity; preserve a checkpoint and release the
allocation rather than leaving a CPU-bound phase on it. Short initialization and
synchronization costs must remain visible in timing and scaling results.

Scale independent captures, flights, image/pair shards and spatial blocks before introducing
coupled distributed training. Shards require stable identities, duplicate/conflict handling,
rig and camera consistency, boundary overlap, deterministic assembly and the unchanged
registration/evaluation gates. Distributed ranks additionally require compatible devices,
collective-network qualification, coordinated checkpointing and whole-group recovery. Compare
multi-GPU jobs at matched training exposure and quality; more images per iteration change the
optimization budget. Wide-area nodes are not automatically a useful collective-training pool.

The current Ceres CUDA mapper and prospective Caspar, hierarchical/global, distributed SfM and
multi-GPU Gaussian adapters require separate representative qualification. Caspar's camera and
hardware restrictions must be checked before use; unsupported observations must never be
silently dropped. Keep the existing baseline and isolated trial outputs until geometry,
coverage, rendering quality, resource efficiency and restart behavior all pass. This contract
is an activation gate for Dagster execution adapters, not evidence that those adapters are
already active.
