# YOLO - Precision Viticulture Vision Workflow

**[Open CVAT](https://cvat-ihv-cenic.nrp-nautilus.io/)** ·
[Dense video launcher](https://cvat-ihv-cenic.nrp-nautilus.io/dense-video/). Sign in with a
CVAT account.

Deployed CVAT services and the maintained vineyard semantic-to-instance annotation workflow.

For the proposed capture-to-report roadmap and example training layouts, see
[WORKFLOW_PLAN.md](WORKFLOW_PLAN.md). Track implementation work in [TODO.md](TODO.md).

---

## Semantic launcher source ownership

`semantic_launcher/jobs.py` owns the five stage manifests and runtime input settings. It
constructs commands, resources, mounts, credentials, and indexed work without client
operations. `semantic_launcher/controller.py` owns Kubernetes and S3 client operations, stage
ordering, persisted controls, and terminal attempt state. The launcher routes and YOLO controls
read runtime settings from the Job owner directly.

`semantic_launcher/candidates.py` owns candidate markers, packed-array reads, dirt derivation,
and complete pre-import verification. `semantic_launcher/postprocess.py` dispatches derivation
and owns CVAT task imports, resume checks, and sampled pixel readback. It verifies all prepared
inputs before publishing the verification summary and making CVAT writes. Both media and
candidate stages hash files through `common/file_hashes.py`. The launcher Dockerfile and
maintained build context include that shared owner.

## CVAT Cluster Deployment

CVAT Community is deployed in the `ihv-cenic` namespace for human review and correction of
vineyard image labels.

- URL: <https://cvat-ihv-cenic.nrp-nautilus.io/>
- Helm chart: `oci://registry-1.docker.io/cvat/cvat`, pinned to chart/app version `2.73.0`.
- Deploy/update: `yolo/scripts/deploy_cvat.sh`
- Configure S3 cloud storages: `yolo/scripts/configure_cvat_s3_cloudstorages.sh`
- Configure the operator CLI token Secret: `yolo/scripts/configure_cvat_cli.sh`
- Authenticated operator CLI: `yolo/scripts/cvat_cli.sh task ls`
- Validate live state (CVAT plus SAM3 service discovery): `yolo/scripts/check_cvat.sh`

The PostgreSQL chart values select Nautilus `us-west`. Before changing resources, the deploy
script checks the existing source, claim, certificate, and writer routing. It preserves the
regional TLS overlay for the established source. It refuses incomplete TLS state, a source
scaled to zero, or routing to another writer. A new installation without retained resources
uses normal database setup. After the regional source is ready, deployment retains its enabled
TLS health monitor. See
[regional replication](../storage/cvat-postgres-regional-replication.md).

The deployment uses [k8s/cvat-values.yaml](k8s/cvat-values.yaml) for the chart overrides and
[k8s/cvat-ingress.yaml](k8s/cvat-ingress.yaml) for the HAProxy ingress. The backend data PVC is
`100Gi` RWX on `rook-cephfs-pacific` so the CVAT server and worker pods can share uploaded
data. The `ihv-data-cephfs-west-v1` claim is also mounted read-only at the CVAT server-file
path. Backend file consumers remain paused for source recovery. Follow the
[migration record](../tmp/tasks/storage/west-primary-file-migration.md) for backend cutover and
application acceptance. Current source media is under `/ihv-s3/IHV_UPLOAD/_unsorted/` or
`/ihv-s3/IHV/SORTED/`. Use the matching S3 cloud storage for a new task. The sorted July I360
source is
`IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006.insv`; it
is absent from CVAT's older server-file mount. The checkout-owned
[cvat_server/sitecustomize.py](cvat_server/sitecustomize.py) hook is baked into the custom
`cvat-server-ihv` image. It treats `.insv` as `video/mp4` without a runtime source ConfigMap
and preserves the original dual-fisheye footage without a lossy transcode. CVAT 2.73 handles
the former incomplete-import metadata edge case directly, so the old import-hook patch is no
longer carried. Postgres, Redis, ClickHouse, and Kvrocks use RWO `rook-ceph-block` PVCs.
Analytics is disabled, but ClickHouse remains enabled because the `2.73.0` OCI chart fails
template rendering when `clickhouse.enabled=false`.

The CVAT server uses the `jhub-hub-restart-email` Secret in the same namespace for
authenticated SMTP. The custom server image provides `ihv_cvat_email_settings`, and the Helm
override selects it only for the server. `deploy_cvat.sh` also sets Django's active Site domain
to the CVAT ingress host so invitation and account links use the public address. The SMTP
Secret must exist before deployment; rotating it requires a CVAT server rollout because
Kubernetes injects its values as environment variables.

For a 3840x3840 I360 video that exceeds the CVAT OpenH264 cached-chunk limit, run
`kubectl apply -f yolo/k8s/i360-two-stream-transcode.yaml`. Its indexed Job processes both
video streams concurrently when capacity allows, with one 32-CPU/16-GiB worker per stream. Each
worker fetches the verified sorted source from S3 into the shared scratch PVC. It publishes two
2880x2880 H.265 (`hvc1`) proxies to the `CVAT output` S3 storage. The Lanczos resize is the
only deliberate pixel change. X265 uses `lossless=1` afterwards and the original AAC track is
stream-copied.

The Job requires at least 1.5 TiB free on the shared 4 TiB scratch PVC before it starts. It
uses 32 concurrent S3 multipart requests for each upload. It cleans a worker scratch only after
its S3 publish succeeds.

The resulting S3 objects are
`proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006_stream0_2880_h265_lossless.mp4`
and
`proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006_stream1_2880_h265_lossless.mp4`
relative to the `CVAT output` storage prefix. Use
`kubectl apply -f yolo/k8s/cvat-i360-transcode-benchmark.yaml` first when a short concurrent
encode check is useful. Each benchmark worker downloads the full 42 GB source to the shared
scratch PVC before encoding three seconds and removes its staged copy when it exits. Budget for
two full source downloads if both workers run.

The S3 cloud-storage configuration creates these CVAT storage records in the `IHVCENIC`
organization workspace by default:

- `IHV_UPLOAD source (read-only)` -> `s3://ihv-cenic/IHV_UPLOAD/_unsorted/`
- `IHV sorted source (read-only)` -> `s3://ihv-cenic/IHV/SORTED/`
- `CVAT output` -> `s3://ihv-cenic/_cvat/`

The script reuses the namespace `s3-credentials` Secret, uses `CVAT_STORAGE_ORG=IHVCENIC` by
default, and writes `_cvat/.keep` so the output prefix exists. CVAT does not expose a
per-cloud-storage read-only flag. The source records are therefore read-only by operational
convention. Replace the backing S3 credentials with prefix-scoped read-only keys to enforce it.
The existing live storage IDs are `1` (unsorted), `3` (sorted), and `2` (output).

## CVAT Operator CLI

The operator CLI is pinned to `cvat-cli==2.73.0`, matching the deployed server. The wrapper
reads its dedicated API access token only from the namespace `cvat-cli-access` Secret and
exports it only to the child CLI process. It never writes a token to the repository or shell
profile.

Set it up and verify access with:

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
yolo/scripts/configure_cvat_cli.sh
yolo/scripts/cvat_cli.sh task ls --json
```

The configuration command intentionally revokes any previous `ihv-cvat-cli` token owned by the
configured CVAT user and replaces the Secret. Run it to bootstrap or deliberately rotate this
operator credential, not before every ordinary command.

Routine commands use the `IHVCENIC` organization by default:

```bash
# List tasks, then inspect one task's metadata without exposing a token.
yolo/scripts/cvat_cli.sh task ls
yolo/scripts/cvat_cli.sh task ls --json

# Target the personal workspace or a different CVAT organization.
CVAT_ORGANIZATION= yolo/scripts/cvat_cli.sh task ls
CVAT_ORGANIZATION=another-org yolo/scripts/cvat_cli.sh task ls
```

| Variable                                 | Default                    | Use                                                                 |
| ---------------------------------------- | -------------------------- | ------------------------------------------------------------------- |
| `NAMESPACE`                              | `ihv-cenic`                | Kubernetes namespace for the CVAT release and Secret.               |
| `CVAT_CLI_SECRET`                        | `cvat-cli-access`          | Secret containing the access token and server host.                 |
| `CVAT_ORGANIZATION`                      | `IHVCENIC`                 | CVAT workspace. Set it empty for the personal workspace.            |
| `CVAT_SERVER_HOST`                       | Secret value               | Override the CVAT endpoint used by the wrapper.                     |
| `CVAT_CLI_BIN`                           | `.venv/bin/cvat-cli`       | Use another compatible CLI executable.                              |
| `CVAT_CLI_OWNER` / `CVAT_CLI_TOKEN_NAME` | `ordingj` / `ihv-cvat-cli` | Select the owner and dedicated token refreshed by the configurator. |

The wrapper exits nonzero when the CLI is absent, the Secret is unavailable, or CVAT rejects
the request. Use the wrapper for all routine operations so credentials remain namespace-scoped.

The historical M3M seed is CVAT task `6`, created before the source reorganization. Its March
and July flights now live under `IHV/SORTED/BLOCKS/`; the former May 27 key is absent from
current S3. For a new seed task, the creator samples the two verified sorted flights through
cloud storage `3`:

```bash
./.venv/bin/python -m yolo.scripts.create_vineyard_semantic_seed_task --dry-run
./.venv/bin/python -m yolo.scripts.create_vineyard_semantic_seed_task
```

It creates `vineyard-semantic-seed-m3m-sorted-202603-202607-v2` in `IHVCENIC` with 120
lossless-source M3M RGB images: 60 evenly spaced images from each of the March and July
flights. The 60-image segments keep capture dates in separate CVAT jobs. To use a third flight
after verifying its exact sorted prefix, pass each desired prefix with a separate `--flight`
option and set a new `--task-name`. The candidate May 29
`IHV/SORTED/BLOCKS/Ca+Cb+Cc/2026-05-29/m3m/DJI_202605291431_007/` contains 590 RGB images; it
has not been substituted into the default seed. The task's four editable polygon labels in
[vineyard-semantic.cvat-labels.json](vineyard-semantic.cvat-labels.json) map directly to the
semantic dataset contract. Background remains unlabeled. It is idempotent by task name. Use
`--dry-run` to inspect the selected image count first.

Create the complementary raw-I360 fisheye seed task with:

```bash
kubectl apply -f yolo/k8s/i360-fisheye-frame-sampler.yaml
kubectl -n ihv-cenic wait --for=condition=complete job/i360-fisheye-frame-sampler --timeout=6h
./.venv/bin/python -m yolo.scripts.create_vineyard_i360_semantic_seed_task
```

The sampler fetches the original sorted `.insv` file from S3 into the shared scratch PVC. It
decodes every 300th frame from stream 0. It writes 178 lossless PNGs plus a manifest to
`s3://ihv-cenic/_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/`. The creator imports
that image set through the existing `CVAT output` S3 storage at quality 100 with 60-frame
review jobs. It never invokes the CVAT high-resolution video decoder. It uses the same four
semantic labels and is idempotent by task name. Do not mix its labels with rectilinear examples
unless the training split explicitly records and balances both representations.

### Dense SAM3 candidates for the July 24 P I360 video

The source is
`s3://ihv-cenic/IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/VID_20260724_161356_00_001.insv`.
It contains two 3840-by-3840 video streams with 28,159 frames each at 30000/1001 frames per
second. This run covers **every frame of both streams**. Its 1536-by-1536 H.264 proxies are
spatially reduced, lossy copies for SAM3 inference; they do not replace the sorted source. The
proxies are split into 32 approximately 30-second segments per stream. The expected split is
900 frames in segments 0 through 30 and 259 frames in segment 31; verify these counts against
the completed outputs.

The native SAM3 runtime is pinned to upstream commit `2345a4ad109ac29c569da749c91d84f10dc08c40`
in
`s3://ihv-cenic/_cvat/tests/sam3/semantic-i360-p-20260724/runtime/sam3-runtime-2345a4ad.tar.gz`
(SHA-256 `303277706b565f5839caaee7f4dccda9927886f0df87edbd31e569a7a847773c`). It uses the
mirrored `s3://ihv-cenic/_cvat/models/sam3/sam3.pt` checkpoint. Stage the worker scripts as
ConfigMaps, then apply the preparation, per-stream first-segment, dense, and refinement Jobs:

```bash
kubectl -n ihv-cenic create configmap sam3-semantic-i360-p-worker \
  --from-file=worker.py=yolo/scripts/sam3_dense_semantic_i360_p.py \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n ihv-cenic create configmap sam3-semantic-i360-p-refine \
  --from-file=refine.py=yolo/scripts/refine_sam3_i360_canopy.py \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-prepare.yaml
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-stream-publish.yaml
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-segment0-stream0.yaml
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-segment0-stream1.yaml
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-dense.yaml
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-refine.yaml
```

The preparation Job records the original frame counts, encodes both streams, and publishes a
manifest. The incremental publisher uploads only sealed segments so inference can start while
later segments are encoded. The GPU Jobs use one assigned A10 each; they do not set
`CUDA_VISIBLE_DEVICES`. The dense Indexed Job covers segments 1 through 31, with segment 0
handled by the two separate Jobs. Each class/segment result has a completion JSON and a
Zstandard-compressed NumPy array under
`s3://ihv-cenic/_cvat/semantic/i360-p-20260724-161356-001/candidates/stream<N>/segment-<NNN>/`.
Each array has shape `[frames, 294912]`, dtype `uint8`, and packs a 1536-by-1536 binary mask
per frame in row-major, big-endian bit order. A JSON marker is written only after its data
upload passes the size check. Jobs skip markers whose prompt and frame count still match, so an
interrupted shard can be rerun.

The raw SAM3 prompts are `vines` for `canopy`, `bare soil` for `ground_soil`, `blue sky` for
`sky_road`, and `row of vines` for `trellis_row`. These are **unreviewed candidates**. The raw
`vines` mask was sparse on a complete test segment. The CPU refinement keeps the raw masks and
writes `canopy_refined`, using the raw canopy mask plus green pixels inside the SAM3
`row of vines` mask. It records its exact thresholds and input hashes in the result JSON. The
refinement also publishes three numbered PNG review frames and overlays per segment under
`_cvat/semantic/i360-p-20260724-161356-001/review/stream<N>/`. Review the masks before using
them as YOLO training labels. The row and canopy candidates can overlap.

Check the pipeline with:

```bash
kubectl -n ihv-cenic get job \
  sam3-semantic-i360-p-prepare sam3-semantic-i360-p-stream-publish \
  sam3-semantic-i360-p-segment0 sam3-semantic-i360-p-stream1-segment0-retry \
  sam3-semantic-i360-p-dense sam3-semantic-i360-p-refine-dense
```

The two Indexed Jobs must reach `16/16` and `64/64`, respectively. Verify that the 64 result
segments contain 28,159 masks per class and stream and that each stream has 96 numbered review
frames. The verifier checks the source metadata, each result marker and data size, all segment
counts, and every review image. Use `--partial` to inspect a run still in progress:

```bash
./.venv/bin/python -m yolo.scripts.verify_sam3_i360_p_dense
```

The two review frame sets can then be imported through CVAT cloud storage `2` with the existing
I360 creator, using distinct task names:

```bash
./.venv/bin/python -m yolo.scripts.create_vineyard_i360_semantic_seed_task \
  --task-name vineyard-semantic-i360-p-20260724-stream0-review-v1 \
  --frame-prefix semantic/i360-p-20260724-161356-001/review/stream0/frames \
  --frame-count 96 --segment-size 32
./.venv/bin/python -m yolo.scripts.create_vineyard_i360_semantic_seed_task \
  --task-name vineyard-semantic-i360-p-20260724-stream1-review-v1 \
  --frame-prefix semantic/i360-p-20260724-161356-001/review/stream1/frames \
  --frame-count 96 --segment-size 32
```

Those CVAT tasks are review samples. The dense candidate masks remain in S3 with their
per-frame provenance. After each task reaches 96 images, import the sampled candidate masks as
editable `auto` annotations. The importer checks frame order, label IDs, source checksums, and
existing annotations so a partial import can resume:

```bash
./.venv/bin/python -m yolo.scripts.import_sam3_i360_p_review_masks \
  --task-id <stream0-task-id> --stream 0
./.venv/bin/python -m yolo.scripts.import_sam3_i360_p_review_masks \
  --task-id <stream1-task-id> --stream 1
```

These imports provide 96 review frames per stream; they do not mark the masks as reviewed or
import all 28,159 frames into CVAT. The full-resolution source and every-frame proxy masks stay
available in their S3 locations for review and later export.

The September 25 run completed both Indexed Jobs (`16/16` GPU shards and `64/64` refinement
segments), and the full verifier passed.
[Stream 0 task 13](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/13) has 96 images, jobs
`7`–`9`, and 373 `auto` masks.
[Stream 1 task 14](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/14) has 96 images, jobs
`10`–`12`, and 377 `auto` masks. The jobs are `new` and unassigned. Select the `IHVCENIC`
organization and clear assignee filters to see them in CVAT. The masks still require human
review before export or training.

### Revised vineyard labels for the July 24 P I360 video

#### CVAT launch status

Open the CVAT user menu and select **Dense SAM3 video**, or open the
[launcher](https://cvat-ihv-cenic.nrp-nautilus.io/dense-video/) directly. It is available to an
`IHVCENIC` organization owner or maintainer. Browse `IHV/SORTED/` or `IHV_UPLOAD/_unsorted/`,
select an MP4 or `.insv` file, and wait for its stream previews. Select one or both camera
streams and start the **vineyard 11 labels** profile. The source object, streams, and model
revision identify one run. Start it again to open its progress. An unfinished run also reopens
after a launcher update. A completed run also reopens after an update, so a repeat click does
not start duplicate preparation or review tasks. A new pass on the same source and streams
needs an explicit new-run control when the label or model revision changes. Source files stay
in their sorted or unsorted location. Results go under
`s3://ihv-cenic/_cvat/semantic/selfservice/runs/<run-id>/`. This prefix holds prepared
segments, all-frame masks, review images, and checksums.

The launcher shows preparation, GPU propagation, dirt derivation, import, and review-task
links. Each selected source stream gets one CVAT review task. Before import, the verifier
checks frame counts, checksums, and the shape of every decoded mask. The importer then checks
task labels, frame order, and pixel read-back. It reports **ready for review** only after these
checks pass. Review-task links appear only after all selected streams pass these checks. The
full-frame masks remain S3 candidates marked `unreviewed_candidate`. CVAT receives up to three
editable review frames per 30-second segment, including short final segments. Correct those
masks before any training export.

The commands below preserve the July 24 P run as a reproducible historical procedure. Its
legacy Job names and separate pilot do not belong to new launcher runs. CVAT's **Automatic
annotation** menu is for registered detectors; the dense video pass uses the user-menu action.

The second pass keeps the same 64 sealed proxy segments and both complete source streams. It
stores separate unreviewed masks under
`s3://ihv-cenic/_cvat/semantic/i360-p-20260724-161356-001-v2/candidates/`; the original
four-label masks and CVAT tasks remain available. The revised CVAT labels are `canopy`, `sky`,
`dirt`, `ground_cover`, `pole`, `fence_post`, `trunk`, `pipe`, `cluster`, `human`, and
`vehicle`. `trunk` means the **woody trunk of a grapevine**, not a tree trunk or a support.
`cluster` means a grape cluster. `pipe` includes visible irrigation pipe. `ground_cover`
includes grass or other low vegetation on soil; `dirt` is exposed soil. A pole, pipe, and fence
post may get overlapping candidate masks; reviewers decide the final labels. The broad model
prompt `trunk` produced vine-trunk candidates where `grapevine trunk` produced none in the
pilot, so reviewers must remove support-post false positives. The prompt map is recorded in
[vineyard-semantic-v2.prompts.json](vineyard-semantic-v2.prompts.json).

The GPU pass runs eight new SAM3 concepts. The `dirt` pass then subtracts the new
`ground_cover` mask from the first pass's `ground_soil` mask, preserving both source hashes in
each result. `canopy` uses the earlier `canopy_refined` candidate and `sky` uses the earlier
`sky_road` candidate. These masks may overlap; resolve that during review before exporting a
single-channel training mask. [The v2 dataset schema](vineyard-semantic-v2.dataset.yaml) is a
candidate contract and has no promoted checkpoint. The deployed YOLO26 semantic service still
requires its documented four-label reviewed-checkpoint contract.

To run or resume the revised dense pass, stage the current worker and prompt map, then apply
the GPU Job. Its indexed shards cover both streams and every segment except stream 0 segment
29, which is assigned to the separate pilot Job. The pilot and batch together cover all 64
segments. Each mask carries a completion marker; an interrupted shard skips completed masks
when the prompt and frame count match. The segment-29 pilot resets tracking every 120 frames
with a 128-object cap. The dense retry uses 60-frame windows and a 32-object cap after a
crowded vine-trunk window exhausted an A10 GPU at the earlier setting. Each marker records its
window size and prompt. This still produces one mask for every frame, but the cap can omit
objects within a window; reviewers must inspect and correct the candidates.

```bash
kubectl -n ihv-cenic create configmap sam3-semantic-i360-p-v2-worker \
  --from-file=worker.py=yolo/scripts/sam3_dense_semantic_i360_p.py \
  --from-file=prompts.json=yolo/vineyard-semantic-v2.prompts.json \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-v2-segment29-pilot.yaml
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-v2-dense.yaml
kubectl -n ihv-cenic get jobs sam3-semantic-i360-p-v2-segment29-pilot \
  sam3-semantic-i360-p-v2-dense
```

To change the GPU batch capacity while it runs, set the dense Job's `parallelism`. A value of
zero stops its active Pods; raising it resumes missing shards from completed mask markers. The
separate segment-29 pilot is controlled by its own Job. Reapplying a manifest cannot change an
existing Job's Pod template; delete a suspended or failed Job before recreating it with new
worker settings. At `parallelism: 16`, the batch uses up to 16 A10 GPUs at once: each indexed
Pod runs one group of segments on one GPU. This parallelizes the two video streams and their
segments; a single tracking window still runs on one GPU. The tested 60-frame, 32-object
setting completed the crowded stream-0 segment-20 trunk window after the earlier 120-frame
setting ran out of A10 memory. More GPUs for a single window would require a separate multi-GPU
worker and Pod configuration; increasing `parallelism` does not change that window's memory
limit.

```bash
kubectl -n ihv-cenic patch job sam3-semantic-i360-p-v2-dense \
  --type=merge -p '{"spec":{"parallelism":0}}'
kubectl -n ihv-cenic patch job sam3-semantic-i360-p-v2-dense \
  --type=merge -p '{"spec":{"parallelism":16}}'
```

The dirt Job can start while the GPU pass is running. Each worker waits for the matching
`ground_cover` marker, then derives `dirt`. After both Jobs complete, verify all 28,159 frames
in each stream:

```bash
kubectl -n ihv-cenic create configmap sam3-semantic-i360-p-v2-dirt \
  --from-file=derive.py=yolo/scripts/derive_sam3_i360_p_v2_dirt.py \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f yolo/k8s/sam3-i360-p-20260724-v2-dirt.yaml
kubectl -n ihv-cenic wait --for=condition=complete job/sam3-semantic-i360-p-v2-dirt \
  --timeout=24h
./.venv/bin/python -m yolo.scripts.verify_sam3_i360_p_v2
```

The revised CVAT review tasks are
[stream 0 task 15](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/15) and
[stream 1 task 16](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/16). Each task has 96 sampled
frames from the first pass. To recreate them in another CVAT environment, use output cloud
storage `2`, the same frame prefixes, new task names, and
[the v2 label file](vineyard-semantic-v2.cvat-labels.json):

```bash
./.venv/bin/python -m yolo.scripts.create_vineyard_i360_semantic_seed_task \
  --task-name vineyard-semantic-i360-p-20260724-stream0-review-v2 \
  --frame-prefix semantic/i360-p-20260724-161356-001/review/stream0/frames \
  --frame-count 96 --segment-size 32 \
  --labels-file yolo/vineyard-semantic-v2.cvat-labels.json
./.venv/bin/python -m yolo.scripts.create_vineyard_i360_semantic_seed_task \
  --task-name vineyard-semantic-i360-p-20260724-stream1-review-v2 \
  --frame-prefix semantic/i360-p-20260724-161356-001/review/stream1/frames \
  --frame-count 96 --segment-size 32 \
  --labels-file yolo/vineyard-semantic-v2.cvat-labels.json
```

After the verifier passes, import the candidate masks:

```bash
./.venv/bin/python -m yolo.scripts.import_sam3_i360_p_review_masks \
  --version v2 --task-id 15 --stream 0
./.venv/bin/python -m yolo.scripts.import_sam3_i360_p_review_masks \
  --version v2 --task-id 16 --stream 1
```

The September 26 run completed all `16/16` GPU shards, `64/64` dirt segments, and the stream-0
segment-29 pilot. The full verifier checked every revised class across all 32 segments and
28,159 frames in each stream. Task `15` now holds 780 `auto` masks in jobs `13`–`15`. Task `16`
holds 755 `auto` masks in jobs `16`–`18`. Each task has 96 images and three unassigned `new`
jobs. A stored mask for every label in each stream matched its S3 candidate pixel for pixel.
Repeat dry runs proposed zero additional masks for both tasks. This verifies transfer and
storage, not label accuracy. The masks still need human correction before export or training.

CVAT displays review jobs for human correction. The launcher shows progress for the dense GPU
and CPU work. Select the `IHVCENIC` organization and clear assignee/status filters to find the
review jobs. Do not export the candidate masks as approved training labels until the
corrections are complete.

CVAT imports the image data asynchronously for both creators, so a successful command means
CVAT accepted the task. Monitor `task ls --json` until its size and job count are nonzero. Both
package entrypoints route one typed request through `yolo.scripts.cvat_seed_task_client`. That
client owns initial exact-name lookup, lazy image materialization, and dry-run/create
selection. For S3 cloud storage, it sends full bucket keys as CVAT `server_files` with the
storage ID; the CLI's `remote` source accepts HTTP URLs only. It owns quality-100 cached
creation and post-create exact-name verification. The M3M creator lists sorted S3 imagery and
samples it while declaring its exact JSON fields and messages. The I360 creator retains its
explicit cloud-frame plan and numeric validation while declaring its own exact JSON fields and
messages. Neither forwards the client API.

The deploy script requires `kubectl`, `helm`, `openssl`, and `python3`. It creates the required
Kubernetes Secrets with generated passwords when they do not already exist. It pulls the pinned
chart into a temporary directory. It replaces the chart tag-only backend image join, so the
custom server remains pinned by digest. It patches the `cvat-nginx` sidecar resources there, so
the rendered Deployment satisfies the namespace admission policy.

The backend pods set `SMOKESCREEN_ENABLED=false` so CVAT can reach the trusted in-cluster RGW
endpoint from `s3-credentials`. With smokescreen enabled, the CVAT S3 status checks route
through the local proxy and fail or time out against the internal endpoint.

SAM3 model artifacts are mirrored from Hugging Face into the namespace S3 bucket by a
Kubernetes Job that runs inside `ihv-cenic`:

```bash
yolo/scripts/mirror_sam3_to_s3.sh
aws --endpoint-url https://s3-west.nrp-nautilus.io \
  s3 ls s3://ihv-cenic/_cvat/models/sam3/ --summarize --human-readable
```

The script submits [k8s/sam3-mirror-job.yaml](k8s/sam3-mirror-job.yaml). That Job downloads
`facebook/sam3` in-cluster and verifies the large artifact SHA-256 hashes against Hugging Face
metadata. It writes a small mirror manifest. It syncs the artifacts to
`s3://ihv-cenic/_cvat/models/sam3/` with the existing `s3-credentials` Secret.

Hugging Face gates the model. The `huggingface-token` Secret must therefore contain a token
from an account that accepted the model terms. When the Secret does not exist, the wrapper
creates it from `~/.cache/huggingface/token` or the `HF_TOKEN` environment variable before it
creates the Job.

## Start and stop SAM3 for CVAT

SAM3 is parked at zero replicas between annotation sessions. It needs one GPU, 4 CPUs, and 24
GiB of memory while running. After deploying CVAT, start it and wait for the model to load:

```bash
kubectl -n ihv-cenic scale deployment/cvat-sam3-shim --replicas=1
kubectl -n ihv-cenic rollout status deployment/cvat-sam3-shim --timeout=15m
SAM3_SHIM_REQUIRED=1 yolo/scripts/check_cvat.sh
```

The rollout waits for the GPU Pod, S3 model sync, and readiness probe. The check probes CVAT
and the SAM3 service from inside the cluster. If startup stalls, follow
[Troubleshoot SAM3 startup](#troubleshoot-sam3-startup) before trying again.

After the check passes, refresh the CVAT job page. SAM3 is an `interactor`, so it appears in
the Magic wand menu rather than task-level **Actions → Automatic annotation**:

1. Open a job with at least one task label.
2. Choose the Magic wand → **Interactors** tab.
3. Select `SAM3 Segment Anything`.
4. Click **Interact**.
5. Place positive/negative points or an optional box.
6. Finish the shape.

To find matching objects across the frame, select a short label such as `leaf`. Enable **Label
name as a text prompt** before clicking **Interact**. Click an example object, or draw its
bounding box. SAM3 uses the label and example box to return separate instance masks. Review the
masks with the existing confidence and polygon controls.

Positive and negative clicks refine the example mask. The adapter then uses that mask's
bounding box as the concept example. These clicks do not directly exclude other instances. Keep
text prompting off to use the existing single-object workflow. A selected region of interest
limits the search to that region. The first text request loads a second model on CPU. Only the
active model stays on the GPU, so mode changes can take additional time.

The frontend build verifies the CVAT 2.73.0 source archive hash and applies
[`cvat_ui/sam3-text-prompt.patch`](cvat_ui/sam3-text-prompt.patch). It runs the upstream
TypeScript check and production build. The existing user-menu plugin remains installed. Rebuild
both the `sam3` and `semantic-frontend` components with
[`scripts/build_cvat_runtime_image_in_k8s.sh`](scripts/build_cvat_runtime_image_in_k8s.sh)
before deployment. A UI refresh alone cannot add the backend capability. See the
[October 9 acceptance record](../tmp/tasks/yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md) for
the deployed images, GPU and production API checks, and the open native browser check.

When the session is finished, release the GPU and verify that CVAT still responds:

```bash
kubectl -n ihv-cenic scale deployment/cvat-sam3-shim --replicas=0
kubectl -n ihv-cenic rollout status deployment/cvat-sam3-shim --timeout=5m
yolo/scripts/check_cvat.sh
```

`deploy_cvat.sh` reapplies the parked zero-replica manifest. Start SAM3 again after any CVAT
deployment when we need an annotation session.

### Troubleshoot SAM3 startup

Run these commands while the Pod is Pending. Save the output before restarting or deleting the
Pod, because events expire:

```shell
kubectl -n ihv-cenic get pods -l app.kubernetes.io/name=cvat-sam3-shim -o wide
kubectl -n ihv-cenic describe pods -l app.kubernetes.io/name=cvat-sam3-shim
```

Read the **Events** section at the bottom of the description. A `FailedScheduling` event can
identify insufficient GPU, CPU, or memory capacity, incompatible node constraints, or
untolerated taints. The `NODE` column shows whether the Pod has a node assignment.

Copy the current Pod name from the first command. Replace `SAM3_POD_NAME` in the commands below
with that name. List retained events in time order:

```shell
kubectl -n ihv-cenic get events --field-selector involvedObject.kind=Pod,involvedObject.name=SAM3_POD_NAME --sort-by=.metadata.creationTimestamp
```

Watch for new events while startup continues. Press Ctrl+C to stop watching:

```shell
kubectl -n ihv-cenic get events --field-selector involvedObject.kind=Pod,involvedObject.name=SAM3_POD_NAME --watch
```

After node assignment, inspect events for volume, image, or container startup failures. When
the relevant container has started, inspect its logs:

```shell
kubectl -n ihv-cenic logs pod/SAM3_POD_NAME -c sync-sam3-model --tail=100 --timestamps
kubectl -n ihv-cenic logs pod/SAM3_POD_NAME -c shim --tail=100 --timestamps
```

Logs are unavailable before the relevant container starts. A rollout timeout does not cancel
the requested replica. A Pod can remain Pending beyond the 15-minute wait and start later.
Expired events cannot explain an earlier delay. Capture events during a recurrence to identify
the specific scheduling blocker.

## Scale dense SAM3 video runs from CVAT

The **Dense SAM3 video** launcher starts its own batch workers. It does not need the
interactive `cvat-sam3-shim` deployment above to be scaled up. A new run starts with four GPU
workers, each using one A10. Open **Runs and review tasks** in the launcher and set **GPU
workers** to 1, 2, 4, 8, or 16 to scale the active batch. This number is an upper limit. The
available GPUs and the number of four-segment shards set the actual count. A video with four
segments in each of two streams has two shards. A limit of eight still uses at most two GPUs.
The launcher saves this setting with the run. Completed Jobs release their GPUs automatically.

Select **Pause GPU** to stop scheduling and end active shard Pods. Completed class/segment
masks remain in S3. Select **Resume GPU** to continue. The worker reuses completed markers and
fills the missing masks. A failed stage shows recent error output and a **Retry** button. Retry
creates a new Job attempt for the same run. It keeps completed masks and CVAT review tasks.
After verification and import, open the task links to review the candidates. CVAT annotation
jobs appear after the review tasks are created.

The September 26 CVAT trial used the sorted July 17 P I360 video
`IHV/SORTED/BLOCKS/P/2026-07-17/i360/i360-2026-07-17-p/VID_20260717_152208_00_001.insv`. The
launcher processed all 2,760 frames in each stream and verified 48 mask arrays per stream. It
imported 12 sampled review frames per stream into
[task 17](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/17) and
[task 18](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/18). The tasks contain 86 and 76 `auto`
masks across one `new` review job each. All 11 labels are present in each task. An independent
readback matched canopy and dirt masks to stored S3 pixels in both streams. The full-frame
masks and CVAT shapes remain **unreviewed candidates** until a person corrects them; no YOLO
checkpoint was promoted from this run.

CVAT uses [k8s/cvat-serverless-gateway.yaml](k8s/cvat-serverless-gateway.yaml) as its one
Nuclio-dashboard-compatible endpoint. The gateway exposes the SAM3 interactor at
`cvat-sam3-shim:8070` when its Pod is ready. Its upstream request timeout is 120 seconds to
allow full-resolution SAM3 prompts to finish.

Its init container reads `_cvat/models/sam3/` through the namespace `s3-credentials` Secret
into node-local ephemeral storage. This avoids an RBD model-cache bottleneck during cross-node
startup. The running SAM3 process retains those S3 credentials and has read-only CephFS access
to `ihv-data-cephfs-west-v1` at `/data/ihv` and `cvat-backend-data-west-v1` at `/data/cvat`.

The direct YOLO26 services in [k8s/cvat-yolo26-shims.yaml](k8s/cvat-yolo26-shims.yaml) are
`detector` functions and start at zero replicas. The semantic trial uses the same 11 labels as
the accepted July 17 I360 CVAT tasks: canopy, sky, dirt, ground cover, pole, fence post, vine
trunk, pipe, grape cluster, human, and vehicle. Its checkpoint and `model.json` are staged at
`_cvat/models/yolo26m-sem-vineyard-v2-trial/`. The model creates masks for review. It does not
create instance truth. The instance service remains parked because no reviewed instance
checkpoint is staged at `_cvat/models/yolo26m-seg-vineyard/`.

### Run YOLO from CVAT

1. Open the CVAT user menu and select **YOLO models**.
2. Select **Start model** for a reviewed, approved vineyard checkpoint. Wait for **Ready**. The
   September 26 semantic trial is blocked because its predictions failed review.
3. Open a CVAT task with the 11 labels. Select **Automatic annotation** and choose the ready
   vineyard semantic model. Check the label mapping before we run it. Leave **Clean previous
   annotations** off when the task already has reviewed shapes; the detector adds candidates
   and preserves those shapes.
4. Open the annotation job and review the new masks. Return to **YOLO models** and select
   **Stop model** when the session is done.

The model page shows whether each checkpoint is staged and whether its service is ready. It
also reports a startup failure in CVAT. An owner or maintainer can start and stop the staged
semantic trial from this page. The instance model's Start button stays disabled until its
checkpoint and matching `model.json` carry `validation_status: "reviewed_approved"`. CVAT's
automatic annotation menu lists only ready models.

This semantic checkpoint is a **technical trial**, not a promoted model. It was trained for two
epochs on 12 accepted images from stream 0 and checked on 12 images from stream 1 of the same
July 17 capture. The stream-1 mIoU was 0.00611. That split tests data flow and model loading.
It does not test accuracy across blocks, dates, lighting, or growth stages. Keep its output as
review candidates.

The trial can no longer start in CVAT. Its task-15 output has 891 `cluster` masks. Eighty-three
cover more than 25% of a 1536 × 1536 frame. The largest covers 1,654,724 pixels. The trial also
made 421 `vehicle` masks. Nineteen cover more than 25% of a frame. The 12 training frames have
only 3,401 labeled `cluster` pixels and no labeled `vehicle` pixels. Do not treat these masks
as evidence of grape clusters or vehicles. CVAT enables **Start model** only for a semantic or
instance checkpoint with `validation_status: reviewed_approved`. Correct the labels and
validate each class on data from other blocks and dates before we approve a new checkpoint.

On September 26, the full CVAT path passed on
[task 19](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/19): the CVAT model page started the
parked trial, showed **Ready**, and CVAT's native automatic annotation mapped all 11 labels.
Job `21` received 105 masks across two frames (56 and 49). All 105 stored masks decoded at 1536
× 1536 pixels with valid bounds and nonempty foreground. Sampled foreground pixels read back as
set. The model page then stopped the service and showed **parked (0/0 ready)**. This user path
needed no Kubernetes command.

No person has corrected or approved these masks. The trial's poor mIoU means its labels need
careful review before use as training data.

On September 26, CVAT also completed task-level automatic annotation on
[task 15](https://cvat-ihv-cenic.nrp-nautilus.io/tasks/15), the July 24 stream-0 review task.
With **Clean previous annotations** off, the trial added 5,633 `auto` masks across all 96
frames. Its 794 pre-existing shapes, including 14 `manual` and one `semi-auto` shape, matched
the pre-run backup after completion. All new masks had valid RLE bounds and nonempty
foreground; 32 sampled masks decoded at 1536 × 1536 pixels. At that point, the task had 6,427
shapes. The added masks were unreviewed candidates, and the model returned to **parked (0/0
ready)** from the CVAT page.

On September 27, we removed the trial masks from task `15`. The private S3 backup is
`_cvat/backups/task15-yolo-trial-20260927/annotations.json.gz`. Its SHA-256 matched after
download. Task `15` has 794 shapes again. Each shape matches the saved record, including the
manual edits. The backup keeps the failed masks for diagnosis. CVAT blocks this trial from
starting again.

SAM3 and YOLO26 remain independently deployed model services, but their image contexts both
carry the shared `yolo.cvat_shim_*` modules. The support module owns the Nuclio dashboard
document and typed-prefix resolution of dashboard version environment values. It owns the
normalized environment-driven backend factory and base64-to-RGB request decoding. It owns
tensor-or-array model-output normalization and full-image mask RLE mechanics.

The contracts module owns model, version, and backend shapes. The route module owns the
complete version, discovery, targeted lookup, invocation-header, and health API. Both direct
model services and the aggregate gateway use it. The HTTP module adapts direct model backend
lifecycle, validation, and failure logging to that route contract. The gateway provider retains
live upstream discovery and routing. It forwards long synchronous model calls in a worker
thread so health requests stay responsive during inference. The gateway runs two replicas so
one Pod can leave service without interrupting CVAT's model endpoint. Each model app supplies
its version environment prefix and default label directly.

The model-specific shims continue to own labels, annotations, and score and shape handling.
They own component policy, handler, and backend implementations. They own the backend
environment name and default, the constructor map, and the exact invalid-selection error.

Build the server and all three direct service images before deploying the integration. Use one
unique tag for the set, then synchronize that tag in `k8s/cvat-values.yaml` and the three
direct service manifests before running the deployment:

```bash
for component in server sam3 yolo26 gateway; do
  CVAT_COMPONENT="$component" TAG=yyyymmdd-runtime \
    bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
done
yolo/scripts/deploy_cvat.sh
```

Every staged `model.json` must declare `model_family: "YOLO26"`, the role (`semantic` or
`instance`), `best.pt` checkpoint name, fixed labels, and a SHA-256 digest. The shim verifies
that digest before accepting a CVAT invocation, so a task cannot silently use a different
checkpoint. The sidecar writer uses the repository JSON artifact owner, and it shares the
streaming `common.file_hashes` digest owner with the detector backend and I360 source
attachments. The in-cluster detector build stages that repository owner with the backend so
generation and runtime validation cannot drift. Generate the sidecar before syncing the
checkpoint and `model.json` to the matching S3 prefix:

```bash
python -m yolo.scripts.write_yolo26_cvat_provenance \
  /path/to/best.pt --role semantic --training-run runs/vineyard/semantic-v1
```

After a new checkpoint and sidecar are staged, use **YOLO models** in CVAT to start its parked
service. The shim checks the checkpoint digest before it becomes ready. The instance checkpoint
is still absent. Its CVAT Start control also requires `validation_status: "reviewed_approved"`
in the provenance record. The semantic checkpoint in this trial is marked
`technical_trial_only` and does not qualify for promotion. An operator can use the command
below if the CVAT page is unavailable:

```bash
yolo/scripts/activate_cvat_yolo26_model.sh semantic
# Later, after true per-instance masks are reviewed and trained:
yolo/scripts/activate_cvat_yolo26_model.sh instance
```

## Manually scale YOLO26 detectors

Use the role-specific activation command above to scale one detector up. It waits for its
checkpoint and `model.json` to pass validation, then checks gateway discovery. Confirm its
replica count and advertised function:

```bash
kubectl -n ihv-cenic get deployment cvat-yolo26-sem-shim cvat-yolo26-seg-shim
kubectl -n ihv-cenic run cvat-yolo-check --restart=Never --rm -i \
  --image=curlimages/curl:8.12.1 -- \
  curl -fsS --max-time 15 http://cvat-serverless-gateway:8070/api/functions
```

When review ends, scale only the detector we started back to zero. Check that no Pod remains
for that detector, then run the CVAT health check:

```bash
kubectl -n ihv-cenic scale deployment/cvat-yolo26-sem-shim --replicas=0
kubectl -n ihv-cenic rollout status deployment/cvat-yolo26-sem-shim --timeout=5m
kubectl -n ihv-cenic get pods -l app.kubernetes.io/name=cvat-yolo26-sem-shim
# Expect "No resources found" from the Pod check.
# For the instance detector, use cvat-yolo26-seg-shim in all three commands instead.
yolo/scripts/check_cvat.sh
```

If a detector does not become ready, inspect its Pod and `sync-model` init-container logs. The
gateway lists only ready functions, so a parked detector disappears from the CVAT
automatic-annotation menu without restarting CVAT or the gateway. The SAM3 interactor has its
own [start and stop procedure](#start-and-stop-sam3-for-cvat).

Native Nuclio is not part of the operational annotation path. Its optional controller and
function-build assets were retired because that third-party builder publishes directly instead
of using the repository Kaniko-to-archive-to-Skopeo contract. Build the maintained server,
SAM3, YOLO26, gateway, semantic frontend, and semantic launcher images with
`scripts/build_cvat_runtime_image_in_k8s.sh`. Pin the emitted semantic frontend digest in
`k8s/cvat-values.yaml` and the launcher digest in both image fields of
`k8s/cvat-semantic-launcher.yaml`, then run `scripts/deploy_cvat.sh`. The deploy stages the
worker, prompt, and label files. It also adds the CVAT menu entry. Each run keeps copies of
those files and both image references. A deployment update leaves active runs on their pinned
versions. The direct gateway serves the Nuclio-compatible API that CVAT uses.

Idle capacity is deliberately bounded: the server and the chunk/export workers use at most 1
CPU and 2 GiB. The server backend-plus-nginx Pod requests exactly 1 CPU/2 GiB and limits itself
to 1.2 CPU/2.4 GiB. The sidecar holds only the namespace-minimum 1m CPU/5 MiB request. The
singular import worker uses 4 CPU/8 GiB because CVAT builds two 36-frame chunks at once. Large
3840x3840 I360 source videos need that headroom. It sits at zero replicas while both the Redis
import queue and RQ active-job registry are empty.

The minute queue controller starts one worker when CVAT accepts an import. It keeps that worker
alive until the active registry is empty. A dequeued long-running import is therefore never
idle work. Its post-Helm, import-only liveness patch allows a 60-second check and five
failures. An actively decoding worker therefore survives a CPU-starved health subprocess.

The controller uses a pinned slim Python image and speaks Redis RESP directly. Its
50-millicore/64-MiB check therefore does not pull or start the multi-gigabyte CVAT runtime
image. SAM3 is on demand rather than holding a GPU and its 4-CPU/24-GiB model process while
idle. Run `SAM3_SHIM_REQUIRED=1 yolo/scripts/check_cvat.sh` only while SAM3 is deliberately
scaled up.

YOLO JupyterHub Profile

The shared `ihv-cenic` JupyterHub now includes a `YOLO` profile for Ultralytics training and
inference. The profile uses the image built from
[../notebooks/Dockerfile.yolo-jupyterhub](../notebooks/Dockerfile.yolo-jupyterhub). It requests
one GPU. It mounts the two shared data volumes that the labeling workflow uses. The maintained
image uses the August 17, 2026 CUDA 12 Jupyter snapshot and Ultralytics 8.4.121. The CUDA 12
line retains compatibility with the profile Turing GPU scheduling boundary.

- `/home/shared/ihv-data` -> `ihv-data-cephfs-west-v1`, read-only IHV field data mirrored from
  S3
- `/home/shared/cvat-data` -> `cvat-backend-data-west-v1`, read-only CVAT backend shared data

Build and publish the profile image:

```bash
notebooks/sync_profile_notebooks.sh
kubectl -n ihv-cenic delete job build-yolo-jupyterhub --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/build-yolo-jupyterhub.job.yaml
kubectl -n ihv-cenic wait job/build-yolo-jupyterhub \
  --for=condition=complete --timeout=45m
```

Then spawn the `YOLO` profile and open
[../notebooks/yolo_training_inference_workflow.ipynb](../notebooks/yolo_training_inference_workflow.ipynb).
The image mounts the four tracked YOLO notebooks and their shared semantic-dataset validator
read-only at `/home/jovyan/ihv-notebooks`. They appear in the JupyterLab file browser. Copy a
notebook into the writable home directory before editing. After a notebook update, rerun
`notebooks/sync_profile_notebooks.sh`, rebuild the image, and respawn the YOLO server.

Both shared mounts are read-only. Extract personal YOLO exports into our writable notebook
home, then select their `data.yaml` in the current kernel. Follow the runnable
[home export procedure](../notebooks/README.md#prepare-a-yolo-export). The default
`/home/shared/cvat-data/yolo-dataset/data.yaml` remains an input path for prepared shared data.
YOLO and SAM3 full-profile acceptance still depends on CVAT backend recovery.

The deployment also tracks two dry-run-safe YOLOv8 reference notebooks:

- [../notebooks/yolov8_custom_object_detection_workflow.ipynb](../notebooks/yolov8_custom_object_detection_workflow.ipynb)
  covers custom CVAT exports.
- [../notebooks/ultralytics_yolov8_quickstart_workflow.ipynb](../notebooks/ultralytics_yolov8_quickstart_workflow.ipynb)
  covers quick JupyterLab smoke checks.

The earlier four-label scene experiment is in
[../notebooks/yolo26_vineyard_semantic_workflow.ipynb](../notebooks/yolo26_vineyard_semantic_workflow.ipynb).
It uses the fixed PNG-mask scene contract in
[vineyard-semantic.dataset.yaml](vineyard-semantic.dataset.yaml): background, canopy,
ground/soil, sky/road, and trellis-row. The companion review manifest prevents block/date
leakage between train and validation and retains lighting, growth stage, camera view,
projection, and uncertainty. This notebook does not train the current 11-label CVAT detector.
For that trial, export the accepted CVAT image tasks, then use
[cvat_semantic_export_to_yolo.py](scripts/cvat_semantic_export_to_yolo.py) to make a
single-channel mask for each image. The converter records overlap counts and leaves uncovered
pixels ignored. The trial training job and its S3 paths are in
[cvat-yolo26-semantic-trial-train.yaml](k8s/cvat-yolo26-semantic-trial-train.yaml) and
[train_cvat_semantic_trial.py](scripts/train_cvat_semantic_trial.py). Hand-reviewed object
masks are the separate input for the later `yolo26m-seg.pt` CVAT detector.

The same shared JupyterHub also includes a `SAM3` profile for notebook-side SAM3 experiments.
The profile uses the image built from
[../notebooks/Dockerfile.sam3-jupyterhub](../notebooks/Dockerfile.sam3-jupyterhub). It requests
one GPU and mounts `/home/shared/ihv-data` and `/home/shared/cvat-data`. It exposes the
namespace `huggingface-token` Secret at `/home/shared/huggingface/HF_TOKEN` for gated
`facebook/sam3` access.

Spawn the `SAM3` profile and open
[../notebooks/sam3_training_inference_workflow.ipynb](../notebooks/sam3_training_inference_workflow.ipynb).
The notebook defaults `SAM3_MODEL_DIR` to `/home/shared/ihv-data/models/sam3`. It falls back to
Hugging Face Hub access through AutoModel/AutoProcessor when the CephFS mirror has no model
files yet.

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

## Operations image

The import-worker autoscaler runs from the pinned `ihv-operations` image. Its source is
`/opt/ihv/autoscaler.py`. The CronJob does not mount a source ConfigMap.

Build the image after changing the autoscaler:

```bash
FIELD_CAPTURE_COMPONENT=operations bash k8s/build_runtime_image_in_k8s.sh
```

Set `k8s/cvat-import-worker-autoscaler.yaml` to the emitted `IHV_OPERATIONS_IMAGE` digest
before deployment. Keep the previous source ConfigMap until all Jobs that reference it have
finished.
