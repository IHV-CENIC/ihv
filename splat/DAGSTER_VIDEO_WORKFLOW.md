# Video 3DGS workflow in Dagster

The ingestion definitions include `map_splat_workflow_job` in the `splat_workflow` asset group.
This scaffold writes capture plans and worker requests. It does not submit GPU Jobs or merge
splats. A successful Dagster run proves that the request reports were written.

## Capture discovery

The first asset reads sorted metadata reports and organized intake reports. Production
derivative planning also embeds its video candidates under `splat_workflow`. Two sensors start
planning after incoming derivative or sorted inventory materializations. Historical runs can
supply both report paths to include pending uploads.

Candidates require a shared local capture day and a shared field block. Membership can come
from a canonical path or positive GPS sample counts inside a field boundary. Those samples can
include transit footage. Disjoint GPS extents remain visible for review. Route names, GPS
extents and field membership do not prove visual overlap.

The user reports sensor-area flights since about May, at about 5–10 meters and a camera angle
of about 30 degrees. Most tracks follow rows. Some use cross-grid or perpendicular tracks.
Insta360 captures cover the sensor rows and two or three rows on either side. These are capture
context, not verified measurements for each file.

The initial altitude screen uses a maximum takeoff-relative height below 50 meters. Relative
height is not terrain clearance. Negative relative heights can occur below takeoff. Missing
altitude and higher flights stay in the list with execution holds. Pending sorting, missing
object identities and source review findings also produce holds. Backup folders and derivative
inputs are excluded.

Each block/day candidate includes all nominated drone and Insta360 source sets. Insta360 lens
pairs count as one clip. Native GPS endpoints and timing nominate recording continuations
within 20 meters and 15 minutes. Conflicting tracks and small timestamp overlaps require
review. Every clip remains an independent input. The plan preserves breaks between recordings.

## Reconstruction and combination

The second asset writes per-source baseline requests and joint block/day requests. When both
capture types have eligible sources, joint requests exclude sources with holds. Discovery
retains every nominated source, and requests list excluded source versions. Requests retain
source object keys, sizes, ETags, camera groups and a content-based identity. They require
source readback, panorama preparation, frame sampling, camera checks and exports. Evaluation
splits occur before panorama reprojection to keep duplicate views out of evaluation.

Request profiles are `splatfacto`, `odm_opensplat` and `infinisplat_v3`. All execution adapters
remain unqualified. These names select contracts, not installed trainers. ODM/OpenSplat
requests with Insta360 inputs retain a perspective-conversion hold. The existing
[scene workflow](ARCHITECTURE.md) owns COLMAP and trainer Jobs.

The third asset writes alignment and combination requests. It requires verified source splats,
a similarity transform, independent geometry checks and aerial-to-ground renders. A future
worker must transform Gaussian shape and view-dependent color correctly. Source splats remain
preserved. Publication stays withheld. Larger capture-date differences remain disabled until
same-day trials have positive results.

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
