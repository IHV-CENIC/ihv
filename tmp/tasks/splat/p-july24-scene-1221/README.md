# P July 24 scene run on the new Splat pins, December 21

We run one new scene end to end on the trainer and COLMAP pins of December 20, as the first
scene run on them. The P 2025-10-02 scene of run v7 stays retired, so the scene is new: the P
July 24 DJI Mini cross-grid flight.

## Profile

[p-2026-07-24-mini-cross-grid.yaml](../../../../splat/configs/scenes/p-2026-07-24-mini-cross-grid.yaml)
pins `splat-trainer@sha256:bcff448c…` and `colmap-runner-caspar@sha256:392a4c03…`. It uses
exhaustive matching, because the flight crosses its own path, and a 12,000 MiB GPU floor.

Job `splat-p0724-frames-1221` extracted JPG frames at 0.5 fps from the three MP4 files of the
flight into `_splat/BLOCKS/P/2026-07-24/mini/cross-grid/frames-0p5fps-v1/`: 433 frames (163,
163, and 107 from clips 0006, 0007, and 0008), 767,993,210 bytes, listed in `frames.sha256`
([frames-job.log](frames-job.log)).

## Run

`submit_scene.sh --server` with run ID `20261221-p0724-v1` ([submit-1.log](submit-1.log)):

| Stage      | Node                        | Time (PT)     | Result                       |
| ---------- | --------------------------- | ------------- | ---------------------------- |
| COLMAP GPU | suncave-13 (RTX 3090)       | from 16:39    | preflight passed, attempt 1  |
| Train GPU  | chi-dgx-node02.csuchico     | to 18:01      | passed on attempt 2 of 2     |
| COLMAP     | k8s-haosu-11.sdsc           | 18:01 – 18:33 | 3 models, 127 of 433 frames  |
| Train      | nautilus-it-gpu04.fullerton | 18:34 – 19:50 | 30,000 steps, export, upload |
| Runner     | pas.bois.net.internet2.edu  | 18:01 – 19:50 | `OK: completed`              |

The first train preflight found no West GPU of 12 GB before its deadline and stopped.
[watch-run.sh](watch-run.sh) saved the runner, COLMAP, and training logs and Job specs.

- COLMAP 4.2.1 with CUDA ran on the GPU. Feature matching took 14.5 min, and the mapper 2.2
  min. Only 1,382 frame pairs had verified matches. 418 frames are connected.
- The mapper made three models ([s3-outputs.txt](s3-outputs.txt)). Model 1 has 93 frames (52
  from clip 0006 and 41 from clip 0007) and 8,914 points. Model 0 has 19 frames and model 2 has
  15, from clips 0006 and 0008. The trainer takes the model with the most frames.
- The trainer logged `Enabling periodic checkpoints: interval=5000, max_num=3`, so the
  checkpoint flag fix of December 14 works in a scene run.
- Splatfacto trained 30,000 steps and exported 2,635,936 of 2,834,792 Gaussians (198,856 low
  opacity, none NaN) as `exports/splat.ply`, 653,713,722 bytes. The run prefix holds 41
  objects, 4,063,444,853 bytes.
- The point cloud export failed, as it did on the December 13 guarded run. Splatfacto has no
  normals output for it. The splat export does not depend on it.

## Result

The new pins run a scene from frames to an uploaded splat with no manual step. The splat itself
covers only 93 frames of two clips. At 0.5 fps the frames of this oblique flight sit too far
apart to match, so the mapper split them. The accepted P July 24 reconstructions used 2 fps
(1,670 frames). A rerun for content needs that rate, as the open task to rerun P July 24 at two
frames per second says. We did not review the splat in the viewer.
