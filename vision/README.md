# YOLO - Precision Viticulture Vision Workflow

**[Open CVAT](https://cvat-ihv-cenic.nrp-nautilus.io/)** ·
[Dense video launcher](https://cvat-ihv-cenic.nrp-nautilus.io/dense-video/). Sign in with a
CVAT account.

Before December 13, 2026, this folder was `yolo/`. The registry image names did not change.

Deployed CVAT services and the maintained vineyard semantic-to-instance annotation workflow.

For the proposed capture-to-report roadmap and example training layouts, see
[WORKFLOW_PLAN.md](WORKFLOW_PLAN.md). Track implementation work in [TODO.md](TODO.md). See
[TRIALS.md](TRIALS.md) for dated datasets, experiments, results, and failed approaches.

---

See [the vision architecture](ARCHITECTURE.md) for service boundaries, workflow stages,
persistence, and the distinction between candidates and reviewed training labels.

## Command conventions

Run repository commands from the checkout root. Shell examples use Bash syntax. A trailing `\`
continues a command on the next line. `NAME=value command` sets a variable for that command.
`"${NAME}"` inserts a variable value and preserves spaces in that value.

Replace each `YOUR_...` value with a real value before running a sample command. Numeric
placeholders require positive integers. Keep quotes around paths and names. CVAT task and
cloud-storage IDs belong to one CVAT installation. Find storage IDs in **Cloud storages** and
task IDs in the task list or task URL. Do not copy IDs from a trial record.

The commands below use the project namespace `ihv-cenic` and organization `IHVCENIC`. The CLI
wrapper accepts `NAMESPACE` and `CVAT_ORGANIZATION` overrides. Python creators accept
`--organization` and their documented storage arguments. Use `--help` to inspect a creator's
options before selecting inputs.

## CVAT Cluster Deployment

CVAT Community is deployed in the `ihv-cenic` namespace for human review and correction of
vineyard image labels.

- URL: <https://cvat-ihv-cenic.nrp-nautilus.io/>
- Helm chart: `oci://registry-1.docker.io/cvat/cvat`, pinned to chart/app version `2.84.0`.
  CVAT services and their workers require West compute. Use
  [the West placement values](k8s/cvat-nuclio-west-values.yaml) when updating the separate
  `cvat-nuclio` Helm release. Keep its existing values and chart version.
- Deploy/update: `vision/scripts/deploy_cvat.sh`
- Configure S3 cloud storages: `vision/scripts/configure_cvat_s3_cloudstorages.sh`
- Configure the operator CLI token Secret: `vision/scripts/configure_cvat_cli.sh`
- Authenticated operator CLI: `vision/scripts/cvat_cli.sh task ls`
- Validate live state (CVAT plus SAM3 service discovery): `vision/scripts/check_cvat.sh`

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
[migration record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-primary-file-migration.md)
for backend cutover and application acceptance. Current source media is under
`/ihv-s3/IHV_UPLOAD/_unsorted/` or `/ihv-s3/IHV/SORTED/`. Use the matching S3 cloud storage for
a new task. The checkout-owned [cvat_server/sitecustomize.py](cvat_server/sitecustomize.py)
hook is baked into the custom `cvat-server-ihv` image. It treats `.insv` as `video/mp4` without
a runtime source ConfigMap and preserves the original dual-fisheye footage without a lossy
transcode. CVAT 2.73 handles the former incomplete-import metadata edge case directly, so the
old import-hook patch is no longer carried. Postgres, Redis, ClickHouse, and Kvrocks use RWO
`rook-ceph-block` PVCs. Analytics is disabled, but ClickHouse remains enabled. The `2.73.0` OCI
chart failed template rendering when `clickhouse.enabled=false`, and the 2.84.0 upgrade kept
that setting.

The CVAT server uses the `jhub-hub-restart-email` Secret in the same namespace for
authenticated SMTP. The custom server image provides `ihv_cvat_email_settings`, and the Helm
override selects it only for the server. `deploy_cvat.sh` also sets Django's active Site domain
to the CVAT ingress host so invitation and account links use the public address. The SMTP
Secret must exist before deployment; rotating it requires a CVAT server rollout because
Kubernetes injects its values as environment variables.

For dense video candidates, use the [Dense SAM3 video launcher](#dense-sam3-video-candidates).
It prepares inference proxies and review frames from the selected source. Capture-specific
transcode and frame-sampler manifests are recorded in
[TRIALS.md](TRIALS.md#i360-import-and-proxy-trials). They contain fixed source keys and frame
counts and are not templates for a new capture.

The S3 cloud-storage configuration creates these CVAT storage records in the `IHVCENIC`
organization workspace by default:

- `IHV_UPLOAD source (read-only)` -> `s3://ihv-cenic/IHV_UPLOAD/_unsorted/`
- `IHV sorted source (read-only)` -> `s3://ihv-cenic/IHV/SORTED/`
- `CVAT output` -> `s3://ihv-cenic/_cvat/`

The script reuses the namespace `s3-credentials` Secret, uses `CVAT_STORAGE_ORG=IHVCENIC` by
default, and writes `_cvat/.keep` so the output prefix exists. CVAT does not expose a
per-cloud-storage read-only flag. The source records are therefore read-only by operational
convention. Replace the backing S3 credentials with prefix-scoped read-only keys to enforce it.
Use the ID of the matching storage record in our installation. To register other prefixes, set
`CVAT_S3_BUCKET`, `CVAT_S3_SOURCE_PREFIX`, `CVAT_S3_SORTED_PREFIX`, and `CVAT_S3_OUTPUT_PREFIX`
before running the configuration script. `CVAT_STORAGE_ORG` selects the organization. The seed
creators below retain the project sorted and output prefix contracts.

## CVAT Operator CLI

These scripts require the project operator's Kubernetes access. Ordinary users use the CVAT
interface or their own application credentials, not the shared operator token.

The operator CLI is pinned to `cvat-cli==2.84.0`, matching the deployed server. The wrapper
reads its dedicated API access token only from the namespace `cvat-cli-access` Secret and
exports it only to the child CLI process. It never writes a token to the repository or shell
profile.

Set it up and verify access with:

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
vision/scripts/configure_cvat_cli.sh
vision/scripts/cvat_cli.sh task ls --json
```

The configuration command intentionally revokes any previous `ihv-cvat-cli` token owned by the
configured CVAT user and replaces the Secret. Run it to bootstrap or deliberately rotate this
operator credential, not before every ordinary command.

Routine commands use the `IHVCENIC` organization by default:

```bash
# List tasks, then inspect one task's metadata without exposing a token.
vision/scripts/cvat_cli.sh task ls
vision/scripts/cvat_cli.sh task ls --json

# Target a different CVAT organization.
CVAT_ORGANIZATION=YOUR_ORGANIZATION vision/scripts/cvat_cli.sh task ls
```

| Variable                                 | Default                    | Use                                                                 |
| ---------------------------------------- | -------------------------- | ------------------------------------------------------------------- |
| `NAMESPACE`                              | `ihv-cenic`                | Kubernetes namespace for the CVAT release and Secret.               |
| `CVAT_CLI_SECRET`                        | `cvat-cli-access`          | Secret containing the access token and server host.                 |
| `CVAT_ORGANIZATION`                      | `IHVCENIC`                 | Nonempty CVAT organization name. Empty also uses `IHVCENIC`.        |
| `CVAT_SERVER_HOST`                       | Secret value               | Override the CVAT endpoint used by the wrapper.                     |
| `CVAT_CLI_BIN`                           | `.venv/bin/cvat-cli`       | Use another compatible CLI executable.                              |
| `CVAT_CLI_OWNER` / `CVAT_CLI_TOKEN_NAME` | `ordingj` / `ihv-cvat-cli` | Select the owner and dedicated token refreshed by the configurator. |

The wrapper exits nonzero when the CLI is absent, the Secret is unavailable, or CVAT rejects
the request. Use the wrapper for all routine operations so credentials remain namespace-scoped.

### Create an M3M image seed task

Use the M3M creator for RGB images under `IHV/SORTED/`. Supply a unique task name, the sorted
storage ID, and each flight prefix explicitly:

```bash
./.venv/bin/python -m vision.scripts.create_vineyard_semantic_seed_task \
  --task-name "YOUR_TASK_NAME" \
  --flight "IHV/SORTED/BLOCKS/YOUR_BLOCK/YOUR_DATE/m3m/YOUR_FLIGHT" \
  --images-per-flight 60 \
  --cloud-storage-id YOUR_SORTED_STORAGE_ID \
  --organization IHVCENIC \
  --dry-run
```

`--flight` takes a full bucket-key prefix, without `s3://` or a bucket name. Repeat it for each
flight. Supplying any `--flight` replaces the historical default flight list. The creator lists
only immediate `.JPG` files whose names contain `_D`, matching the M3M RGB naming convention.
It excludes nested derivatives and multispectral TIFFs.

`--images-per-flight` sets the maximum evenly spaced sample count per flight and the CVAT job
size. A flight with fewer images contributes all its matching images. Job boundaries follow
that size, so a short flight can share a job with the next flight. Use separate tasks when
capture boundaries must also be review-job boundaries.

`--cloud-storage-id` selects the sorted CVAT storage. `--organization` selects the workspace.
`--task-name` supplies the exact-name reuse key. Choose a new name for a different source set.
Remove `--dry-run` from the same command to submit the import after checking its summary.

The creator uses [the four-label scene contract](config/vineyard-semantic.cvat-labels.json).
Background remains unlabeled. `--s3-bucket`, `--s3-endpoint-url`, `--s3-secret`, and
`--namespace` select the S3 listing connection. For another namespace, also set the wrapper's
`NAMESPACE` environment variable to the same value. Run with explicit source arguments to avoid
the retained historical defaults.

### Import a prepared image seed or review set

Use the image creator for an ordered PNG set already published under the CVAT output prefix.
The frame files must be named `raw-fisheye-000001.png`, `raw-fisheye-000002.png`, and so on,
with no gaps. The creator does not sample or decode the source video.

```bash
./.venv/bin/python -m vision.scripts.create_vineyard_i360_semantic_seed_task \
  --task-name "YOUR_TASK_NAME" \
  --frame-prefix "seed/YOUR_CAPTURE/frames" \
  --frame-count YOUR_FRAME_COUNT \
  --segment-size 60 \
  --cloud-storage-id YOUR_OUTPUT_STORAGE_ID \
  --labels-file vision/config/vineyard-semantic-v2.cvat-labels.json \
  --organization IHVCENIC \
  --dry-run
```

`--frame-prefix` is relative to `_cvat/`, without a bucket name or leading `_cvat/`. For this
example, the first full bucket key is `_cvat/seed/YOUR_CAPTURE/frames/raw-fisheye-000001.png`.
`--frame-count` is the exact number of consecutive images. Verify the stored keys and count
before submitting. `--segment-size` is the maximum number of images per CVAT review job.
`--labels-file` selects the label JSON. Use
[the four-label file](config/vineyard-semantic.cvat-labels.json) for that scene contract or
[the 11-label file](config/vineyard-semantic-v2.cvat-labels.json) for the vineyard candidate
contract.

The output storage must expose the same bucket and `_cvat/` prefix as the supplied keys. Remove
`--dry-run` from the same command to submit. The creator retains historical defaults, so always
set the task, frame prefix, count, storage, and labels for our own set.

### Check image imports

CVAT imports the image data asynchronously. Both creators use quality 100, cached image
creation, and explicit frame order. A successful submission means CVAT accepted the task.
Monitor its size and job count until they match the intended set:

```bash
vision/scripts/cvat_cli.sh task ls --json
```

Both creators reuse an exact task name before listing or materializing source images.
`--dry-run` still needs authenticated CVAT access and can return an existing task instead of a
new selection summary. It submits no new import. A reused name does not validate new input
arguments against that task. Use a new task name when changing the dataset.

Keep raw fisheye and rectilinear examples separate unless the training split records and
balances both representations. Review generated masks before exporting them as training labels.

## Dense SAM3 video candidates

Open **Dense SAM3 video** in the CVAT user menu, or open the
[launcher](https://cvat-ihv-cenic.nrp-nautilus.io/dense-video/). An `IHVCENIC` owner or
maintainer can select an MP4 or `.insv` file under `IHV/SORTED/` or `IHV_UPLOAD/_unsorted/`.
Wait for stream previews, select one or both streams, and start the **vineyard 11 labels**
profile. New source sets use the same launcher without editing capture-specific manifests.
CVAT's **Automatic annotation** menu serves registered detectors, not this dense video pass.

The launcher runs preparation, GPU inference, verification, and CVAT import as a resumable
workflow. [The architecture](ARCHITECTURE.md#dense-video-workflow) describes run identity,
stages, and candidate storage. Ready for review confirms verified transfer, not label accuracy.
Correct the review masks before training export.

The labels are `canopy`, `sky`, `dirt`, `ground_cover`, `pole`, `fence_post`, `trunk`, `pipe`,
`cluster`, `human`, and `vehicle`. `trunk` means a woody grapevine trunk. `cluster` means a
grape cluster. `ground_cover` means grass or other low vegetation on soil. `dirt` means exposed
soil and is derived by subtracting ground cover from the bare-soil candidate. Overlapping
support, pipe, and plant masks require human decisions before making an exclusive training map.
See the [prompt map](config/vineyard-semantic-launcher.prompts.json) and
[candidate dataset schema](config/vineyard-semantic-v2.dataset.yaml).

Use [the GPU controls](#scale-dense-sam3-video-runs-from-cvat) to pause, resume, retry, or
change capacity. Historical fixed-source workers, verifiers, and importers are listed in
[TRIALS.md](TRIALS.md#july-24-p-dense-sam3-trials). They are not the entrypoints for a new run.

## CVAT runtime setup

The deploy script requires `kubectl`, `helm`, `openssl`, and `python3`. It creates the required
Kubernetes Secrets with generated passwords when they do not already exist. It pulls the pinned
chart into a temporary directory. It replaces the chart tag-only backend image join, so the
custom server remains pinned by digest. It patches the `cvat-nginx` sidecar resources there, so
the rendered Deployment satisfies the namespace admission policy. The deployer also sets nginx
liveness to check its listener on port 8080. Readiness still checks the CVAT application.

The backend pods set `SMOKESCREEN_ENABLED=false` so CVAT can reach the trusted in-cluster RGW
endpoint from `s3-credentials`. With smokescreen enabled, the CVAT S3 status checks route
through the local proxy and fail or time out against the internal endpoint.

SAM3 model artifacts are mirrored from Hugging Face into the namespace S3 bucket by a
Kubernetes Job that runs inside `ihv-cenic`:

```bash
vision/scripts/mirror_sam3_to_s3.sh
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
SAM3_SHIM_REQUIRED=1 vision/scripts/check_cvat.sh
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

The frontend build verifies the CVAT 2.84.0 source archive hash and applies
[`cvat_ui/sam3-text-prompt.patch`](cvat_ui/sam3-text-prompt.patch). It runs the upstream
TypeScript check and production build. The existing user-menu plugin remains installed. Rebuild
both the `sam3` and `semantic-frontend` components with
[`scripts/build_cvat_runtime_image_in_k8s.sh`](scripts/build_cvat_runtime_image_in_k8s.sh)
before deployment. A UI refresh alone cannot add the backend capability. See
[the text-prompt trial record](TRIALS.md#sam3-text-prompts-october-9) for API acceptance
results and [the December 7 browser checks](TRIALS.md#sam3-text-prompts-december-7).

When the session is finished, release the GPU and verify that CVAT still responds:

```bash
kubectl -n ihv-cenic scale deployment/cvat-sam3-shim --replicas=0
kubectl -n ihv-cenic rollout status deployment/cvat-sam3-shim --timeout=5m
vision/scripts/check_cvat.sh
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

## Label Studio pilot

Label Studio 1.23.2 runs from [`k8s/label-studio.yaml`](k8s/label-studio.yaml) at
<https://labelstudio-ihv-cenic.nrp-nautilus.io>, next to CVAT for a comparison on the same
images. Open sign-up is off. The admin login is in the `label-studio-admin` Secret. Label
Studio reads images only through the read-only S3 gateway in the same manifest, which shows
`IHV/SORTED` as bucket `sorted`, `_cvat/seed` as bucket `seed`, and
`IHV_UPLOAD/_dagster_artifacts/label-studio/tiles` as bucket `tiles`. Import task lists that
name `s3://sorted/...`, `s3://seed/...`, or `s3://tiles/...` images. Do not sync the storages.

| Project                          | Label config                                                                       | Use                                                               |
| -------------------------------- | ---------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| 1 `IHV seed pilot`               | [`leaf-cluster-instances.xml`](config/label-studio/leaf-cluster-instances.xml)     | One polygon per leaf or grape cluster, with SAM3 prompts          |
| 2 `IHV leaf-crop classification` | [`leaf-crop-classification.xml`](config/label-studio/leaf-crop-classification.xml) | One condition per reviewed leaf crop, never whole vineyard scenes |

### SAM3 in Label Studio

The `cvat-sam3-shim` Deployment also serves the Label Studio ML backend protocol (`/health`,
`/setup`, `/versions`, and `/predict`). Project 1 connects to it at
`http://cvat-sam3-shim:8070` as an interactive backend. It is the same Pod that CVAT uses, so
start and stop it with the commands in
[Start and stop SAM3 for CVAT](#start-and-stop-sam3-for-cvat). While it runs, it holds one GPU,
4 CPUs, and 24 GiB of memory. Scale it to zero after each session.

To annotate with SAM3 in project 1:

1. Start the shim and wait for its rollout.
2. Open a task and turn on **Auto-Annotation** below the image.
3. Choose the smart point or box tool and a label.
4. Click or drag on one object. SAM3 returns one polygon with that label.
5. Accept the polygon, or edit its points.

To ask for a concept, type it in the prompt box before the click or box, for example
`grape cluster`. A prompt that equals a label name also sets the label. The backend keeps the
largest part of each mask and fills its holes, because a YOLO segmentation polygon has one
outline.

The backend reads each task image from its CephFS mount, not through S3.
`LABEL_STUDIO_BUCKET_ROOTS` maps each bucket name to a mounted folder: `sorted` to
`/data/ihv/IHV/SORTED` and `tiles` to the CephFS copy of the tiles prefix. A task from the
`seed` bucket gets an error, because that bucket has no mounted copy.

### Leaf and cluster tiles

Leaf and grape cluster instances use tiles, not whole frames. SAM3 resizes each image to 1,008
px, so on a 5,280 × 3,956 M3M frame a click outlines a canopy patch, not one leaf. At a
training size of 640 px, a small cluster shrinks to one mask pixel.
`vision/label_studio/tiles.py` cuts a frame into 1,024 px tiles with 256 px overlap, 35 for an
M3M frame. Each tile name holds its frame stem and pixel offset, for example
`DJI_0062_D_point35_x4256_y0768.jpg`.

Tiles go to `IHV_UPLOAD/_dagster_artifacts/label-studio/tiles/` under the frame's `IHV/SORTED`
folder. The nightly S3-to-CephFS sync at 02:00 UTC copies them to the claim that the shim
mounts. SAM3 can answer prompts on a new tile only after that sync.

The tile stage `vision/label_studio/cut_tiles.py` runs in the Dagster image as
`python -m vision.label_studio.cut_tiles`. It reads frame keys from the command line or from a
JSON list (`--frames-file`). A list entry can be an object with `key` and `region`
(`[x, y, width, height]`), and the stage then cuts only that region. With
`--size 512 --overlap 128` this splits a 1,024 px tile into 9 sub-tiles. Each tile keeps the
JPEG tables of its frame. The stage never overwrites an object. It skips a tile key that
exists, and it stops before any write when the `--manifest` key exists. It writes the manifest
last. `--dry-run` writes nothing and prints the manifest, so the tiles of a new image can be
compared with an earlier manifest.

Label Studio checks every storage and ML backend address against its banned networks, and
10.0.0.0/8 holds both the gateway and the shim. Each of their Services pins its address, and
the app's `USER_ADDITIONAL_BANNED_SUBNETS` leaves out only those two addresses.
`tests/vision/test_label_studio_manifest.py` checks the list against the defaults of Label
Studio 1.23.2. Check it again at each upgrade.

### Export instance labels

Do not use the COCO or YOLO export of Label Studio for project 1. Its config has a
`KeyPointLabels` tag for the SAM3 smart click. Label Studio 1.23.2 (label-studio-sdk 2.1.2)
then treats the project as a keypoint project. COCO puts both classes in one `default`
category, and YOLO writes empty label files. Export JSON instead, and convert it:

```sh
python -m vision.label_studio.export_instances export.json \
  vision/config/label-studio/leaf-cluster-instances.xml OUTPUT_DIR
```

The converter reads only the polygon results of the latest annotation of each task, so the
click, box, and text prompt regions stay out. It writes `yolo/labels/<image>.txt` in YOLO
segmentation format and `yolo/classes.txt` in config order (`leaf` 0, `grape_cluster` 1). It
also writes `coco/annotations.json`, with category IDs from 1, so Ultralytics `convert_coco`
gives the same labels. Put the images in `images/` next to `labels/` before training.

## Scale dense SAM3 video runs from CVAT

The **Dense SAM3 video** launcher starts its own batch workers. It does not need the
interactive `cvat-sam3-shim` deployment above to be scaled up. A new run starts with four GPU
workers, each using one A10. Open **Runs and review tasks** in the launcher and set **GPU
workers** to 1, 2, 4, 8, or 16 to scale the active batch. This number is an upper limit. The
available GPUs and the number of four-segment shards set the actual count. A video with four
segments in each of two streams has two shards. A limit of eight still uses at most two GPUs.
The launcher saves this setting with the run. Completed Jobs release their GPUs automatically.
Each GPU Job avoids the hosts of the `sam3-gpu` profile in
[the node exclusion registry](../k8s/config/cluster-node-exclusions.json). The launcher reads
the published copy from ConfigMap `ihv-node-exclusions` for each Job, so a profile change needs
`make cluster-nodes-deploy` and no launcher build.

Select **Pause GPU** to stop scheduling and end active shard Pods. Completed class/segment
masks remain in S3. Select **Resume GPU** to continue. The worker reuses completed markers and
fills the missing masks. A failed stage shows recent error output and a **Retry** button. Retry
creates a new Job attempt for the same run. It keeps completed masks and CVAT review tasks.
After verification and import, open the task links to review the candidates. CVAT annotation
jobs appear after the review tasks are created.

The interactive tools use the
[serverless gateway boundary](ARCHITECTURE.md#interactive-inference) independently of dense
batch workers.

The direct YOLO26 services in [k8s/cvat-yolo26-shims.yaml](k8s/cvat-yolo26-shims.yaml) are
`detector` functions and start at zero replicas. The semantic service uses the 11-label
contract above. The instance service uses its separate object-label contract. Each role
requires a staged checkpoint and matching `model.json`. Both CVAT Start controls require
`validation_status: "reviewed_approved"`. Check the model page for the staged record, approval
status, and readiness of each role. Historical technical trial checkpoints do not qualify for
approval. See the
[YOLO trial outcome](TRIALS.md#yolo26-semantic-training-and-annotation-september-26-27).

### Run YOLO from CVAT

1. Open the CVAT user menu and select **YOLO models**.
2. Select **Start model** for a reviewed, approved vineyard checkpoint. Wait for **Ready**. The
   model page explains a missing checkpoint or approval record.
3. Open a CVAT task with the 11 labels. Select **Automatic annotation** and choose the ready
   vineyard semantic model. Check the label mapping before we run it. Leave **Clean previous
   annotations** off when the task already has reviewed shapes; the detector adds candidates
   and preserves those shapes.
4. Open the annotation job and review the new masks. Return to **YOLO models** and select
   **Stop model** when the session is done.

The model page shows whether each checkpoint is staged and whether its service is ready. An
owner or maintainer can start and stop an approved model from this page. Both roles stay
blocked until their checkpoint and model record pass the required checks. CVAT's automatic
annotation menu lists only ready models.

SAM3 and YOLO26 remain independently deployed model services, but their image contexts both
carry `vision/cvat/cvat_shim.py` and `vision/cvat/cvat_shim_routes.py`. `cvat_shim.py` owns the
direct shim: its settings, its app, and the CVAT protocol helpers. Each model app gives its
model key, title, and dashboard function. The key names the environment variables and the
logger of the model. For `SAM3`, `SAM3_LOAD_ON_STARTUP=1` preloads the model. `SAM3_SHIM_ARCH`,
`SAM3_SHIM_GIT_COMMIT`, and `SAM3_SHIM_VERSION` fill the dashboard version, with the default
label `sam3-shim`. Logger `sam3_shim` reports a failed invocation. The module also owns the
Nuclio dashboard document, the environment-driven backend factory, base64-to-RGB request
decoding, tensor-or-array model-output normalization, and full-image mask RLE.

The route module owns the complete version, discovery, targeted lookup, invocation-header, and
health API. Both direct model services and the aggregate gateway use it. The direct app adapts
model backend lifecycle, validation, and failure logging to that route contract. The gateway
provider retains live upstream discovery and routing. It forwards long synchronous model calls
in a worker thread so health requests stay responsive during inference. The gateway runs two
replicas so one Pod can leave service without interrupting CVAT's model endpoint.

The model-specific shims continue to own labels, annotations, and score and shape handling.
They own component policy, handler, and backend implementations. They own the backend
environment name and default, the constructor map, and the exact invalid-selection error.

Build the server and all three direct service images before deploying the integration. Use one
unique tag for the set:

```bash
for component in server sam3 yolo26 gateway; do
  CVAT_COMPONENT="$component" TAG=YOUR_BUILD_TAG \
    bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
done
```

`CVAT_COMPONENT` selects the image context. `TAG` supplies a unique build tag shared by this
set. Replace `YOUR_BUILD_TAG` before running the loop. The build script prints the published
image digest. Pin those emitted digests in the matching manifests before deployment. Use
`semantic-frontend` or `semantic-launcher` as the component when rebuilding the launcher UI or
controller.

Update `k8s/cvat-values.yaml` and the direct service manifests with the emitted image digests,
then deploy:

```bash
vision/scripts/deploy_cvat.sh
```

Every staged `model.json` must declare `model_family: "YOLO26"`, the role (`semantic` or
`instance`), `best.pt` checkpoint name, fixed labels, and a SHA-256 digest.
[cvat/yolo26_model_record.py](cvat/yolo26_model_record.py) owns these fields and their checks
for the writer, the shim, and the semantic launcher. The shim checks the record and the digest
before it loads the weights, so a task cannot silently use a different checkpoint. The sidecar
writer uses the repository JSON artifact owner, and it shares the streaming
`common.io.file_hashes` digest owner with the detector backend and I360 source attachments. The
in-cluster detector build stages that repository owner with the backend so generation and
runtime validation cannot drift. Generate the sidecar before syncing the checkpoint and
`model.json` to the matching S3 prefix:

```bash
python -m vision.scripts.write_yolo26_cvat_provenance \
  "YOUR_CHECKPOINT_DIRECTORY/best.pt" --role semantic --training-run "YOUR_TRAINING_RUN"
```

The positional path selects the checkpoint. `--role` accepts `semantic` or `instance`.
`--training-run` records the training-run identity. The writer creates `model.json` beside the
checkpoint unless `--output` selects another path. It calculates the digest and fixed labels.
It does not set `validation_status` or approve a model. Complete the separate label and holdout
review before marking a provenance record `reviewed_approved`.

Stage the checkpoint and record at the role's configured S3 prefix. Those prefixes belong to
[k8s/cvat-yolo26-shims.yaml](k8s/cvat-yolo26-shims.yaml) and
[semantic_launcher/yolo_control.py](semantic_launcher/yolo_control.py). Changing the configured
model location requires updating both owners. Use **YOLO models** to start the approved role.

## Manually scale YOLO26 detectors

If the model page is unavailable, we can start an already approved, staged detector:

```bash
vision/scripts/activate_cvat_yolo26_model.sh semantic
```

The positional role accepts `semantic` or `instance`. The script scales that role to one
replica, waits for readiness, and checks gateway discovery. It does not perform the model
page's approval check. Verify the approved provenance record before using this operator path.
Confirm the replica count and advertised function:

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
vision/scripts/check_cvat.sh
```

If a detector does not become ready, inspect its Pod and `sync-model` init-container logs. The
gateway lists only ready functions, so a parked detector disappears from the CVAT
automatic-annotation menu without restarting CVAT or the gateway. The SAM3 interactor has its
own [start and stop procedure](#start-and-stop-sam3-for-cvat).

Native Nuclio is not part of the operational annotation path. Its optional controller and
function-build assets were retired because that third-party builder bypasses the repository
Kaniko build contract. Build the maintained server, SAM3, YOLO26, gateway, semantic frontend,
and semantic launcher images with `scripts/build_cvat_runtime_image_in_k8s.sh`. The `sources`
column of `../k8s/images/native-image-catalog.tsv` names each component's source list, for
example `vision/k8s/sam3-shim-sources.list`. That list names the files and folders the build
context holds. Each path in a list is relative to the repository root. To add a module to a
CVAT image, add its path to the list. Then add a `COPY` line to the Dockerfile. The semantic
frontend context holds the CVAT source and is too large for the ConfigMap upload fallback.
Install the `aws` CLI before that build. Pin the emitted semantic frontend digest in
`k8s/cvat-values.yaml` and the launcher digest in both image fields of
`k8s/cvat-semantic-launcher.yaml`, then run `scripts/deploy_cvat.sh`. The deploy also adds the
CVAT menu entry. The direct gateway serves the Nuclio-compatible API that CVAT uses.

The deploy uses the pinned launcher image with a profile that holds only prompts and labels.
ConfigMaps carry parameters, and the worker code ships in the launcher image. Each run records
the worker checksum and the launcher image digest. Each GPU Job copies the worker from that
image and checks its checksum before it loads the model. A run saved before image-owned workers
cannot start GPU work again, so launch its selection again. `CVAT_SEMANTIC_LAUNCHER_IMAGE` can
select a different published digest.

The CVAT deploy uses the pinned operations image for Redis startup and health scripts and
ClickHouse setup. The deploy checks the rendered chart scripts against the package. The init
containers verify the files before they copy them. The chart's script ConfigMaps become Helm
partials, so the release keeps their checksums but creates no ConfigMap that holds code.
`CVAT_DATABASE_SCRIPTS_IMAGE` can select a different published digest.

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
idle. Run `SAM3_SHIM_REQUIRED=1 vision/scripts/check_cvat.sh` only while SAM3 is deliberately
scaled up.

## YOLO JupyterHub profile

The shared `ihv-cenic` JupyterHub now includes a `YOLO` profile for Ultralytics training and
inference. The profile uses the image built from
[../notebooks/images/Dockerfile.yolo-jupyterhub](../notebooks/images/Dockerfile.yolo-jupyterhub).
It requests one GPU. It mounts only the public IHV data subpaths. The maintained image uses the
December 7, 2026 CUDA 13 Jupyter snapshot (`cuda13-2026-12-07`) and Ultralytics 8.4.229. Its
PyTorch build supports compute capability 7.5 (Turing) and newer, so the profile keeps its
Turing GPU scheduling boundary.

- `/home/shared/ihv-data/IHV`: public IHV field data, read-only.
- `/home/shared/ihv-data/IHV_UPLOAD/_unsorted`: public unsorted intake, read-only.

Build and publish the profile image:

```bash
FIELD_CAPTURE_COMPONENT=yolo-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

Then spawn the `YOLO` profile and open
[../notebooks/workflows/yolo_training_inference_workflow.ipynb](../notebooks/workflows/yolo_training_inference_workflow.ipynb).
The image mounts the four tracked YOLO notebooks and their shared semantic-dataset validator
read-only at `/home/jovyan/ihv-notebooks`. They appear in the JupyterLab file browser. Copy a
notebook into the writable home directory before editing. After a notebook update, rebuild the
image, pin its new digest, and respawn the YOLO server.

The CVAT backend claim, server keys, and recovery directories are excluded. Extract authorized
YOLO exports into our writable notebook home, then select their `data.yaml` in the current
kernel. Follow the runnable
[home export procedure](../notebooks/README.md#prepare-a-yolo-export). The default
`/home/jovyan/datasets/cvat/yolo-dataset/data.yaml` selects a personal exported dataset.

The deployment also tracks two dry-run-safe YOLOv8 reference notebooks:

- [../notebooks/workflows/yolov8_custom_object_detection_workflow.ipynb](../notebooks/workflows/yolov8_custom_object_detection_workflow.ipynb)
  covers custom CVAT exports.
- [../notebooks/workflows/ultralytics_yolov8_quickstart_workflow.ipynb](../notebooks/workflows/ultralytics_yolov8_quickstart_workflow.ipynb)
  covers quick JupyterLab smoke checks.

### Prepare reviewed training data

The [four-label notebook](../notebooks/workflows/yolo26_vineyard_semantic_workflow.ipynb) uses
[vineyard-semantic.dataset.yaml](config/vineyard-semantic.dataset.yaml): background, canopy,
ground/soil, sky/road, and trellis-row. Its review manifest records block, date, lighting,
growth stage, camera view, projection, and uncertainty. Keep block and date groups disjoint
between training and validation. Adjacent frames or two streams of one capture do not provide
an independent field holdout.

Review the masks in CVAT first. Export separate training and validation image tasks as **CVAT
for images 1.1**, including images. Convert them with:

```bash
./.venv/bin/python -m vision.scripts.cvat_semantic_export_to_yolo \
  --train-export "YOUR_EXPORT_DIRECTORY/train.zip" \
  --val-export "YOUR_EXPORT_DIRECTORY/val.zip" \
  --dataset "tmp/YOUR_DATASET_NAME" \
  --labels vision/config/vineyard-semantic-v2.cvat-labels.json
```

`--train-export` and `--val-export` select the CVAT ZIP files. `--dataset` selects an empty
output directory. `--labels` selects a versioned CVAT label profile in `vision/config`. The
position of each label is its class ID. The default is the 11-label
[v2 profile](config/vineyard-semantic-v2.cvat-labels.json), and the four-label seed tasks use
[vineyard-semantic.cvat-labels.json](config/vineyard-semantic.cvat-labels.json). Add a new
profile file for a new label set. Do not edit a profile that an export already used.
`vision/cvat/vineyard_labels.py` holds the v2 and draft instance label sets for the detectors
and the semantic launcher. A test keeps them equal to their profiles. The converter checks
image counts, dimensions, mask bounds, and that the task labels equal the profile. It writes
images, single-channel PNG masks, `data.yaml`, and a provenance manifest with the profile path
and SHA-256. Smaller regions override larger regions at overlaps. Uncovered pixels remain
ignored at value 255. The converter does not establish annotation approval or split
independence. Use the generated `data.yaml` with the matching semantic training environment.

Hand-reviewed object masks are the separate input for the `yolo26m-seg.pt` instance detector.
Export accepted instance tasks the same way and convert them with:

```bash
./.venv/bin/python -m vision.scripts.cvat_instance_export_to_yolo \
  --train-export "YOUR_EXPORT_DIRECTORY/train.zip" \
  --val-export "YOUR_EXPORT_DIRECTORY/val.zip" \
  --dataset "tmp/YOUR_DATASET_NAME" \
  --labels vision/config/vineyard-instance-v1-draft.cvat-labels.json
```

Each CVAT mask is one instance and becomes one YOLO segmentation polygon in `labels/`. A mask
with separate parts stops the conversion and names its image, so a reviewer can split or fix
it. An empty mask, or a mask too thin for a three-point outline, also stops the conversion. The
outer outline fills a hole inside a mask, and the manifest counts each filled hole. An image
with no mask gets an empty label file. Both converters write into a hidden staging folder next
to the dataset directory. The folder gets the dataset name only after every check passes, so a
stopped conversion leaves no partial dataset. `vision/scripts/cvat_image_export.py` reads and
checks each export and writes both datasets. Each converter supplies its `TrialFormat`: the
target file for each image, its counts, and its `data.yaml` and manifest entries. The
[draft instance profile](config/vineyard-instance-v1-draft.cvat-labels.json) holds the
detector's five instance labels until the domain reviewer freezes the names. The fixed-source
training Job and script in
[TRIALS.md](TRIALS.md#yolo26-semantic-training-and-annotation-september-26-27) record a
technical experiment and are not a general training command.

## SAM3 JupyterHub profile

The same shared JupyterHub also includes a `SAM3` profile for notebook-side SAM3 experiments.
The profile uses the image built from
[../notebooks/images/Dockerfile.sam3-jupyterhub](../notebooks/images/Dockerfile.sam3-jupyterhub).
It requests one GPU and inherits the public data subpaths described above. The CVAT backend
volume is excluded. It does not expose our Hugging Face token. Use personal model files or your
own provider credentials for gated `facebook/sam3` access.

Spawn the `SAM3` profile and open
[../notebooks/workflows/sam3_training_inference_workflow.ipynb](../notebooks/workflows/sam3_training_inference_workflow.ipynb).
The profile defaults `SAM3_MODEL_DIR` to `/home/jovyan/models/sam3`. The notebook falls back to
Hugging Face Hub through AutoModel/AutoProcessor when personal model files are absent.

Build and publish the SAM3 profile image:

```bash
FIELD_CAPTURE_COMPONENT=sam3-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

We can validate the image, data mounts, and runtime mirror credential with this isolated
diagnostic Pod. Its token mount is not part of an ordinary notebook profile:

```bash
kubectl -n ihv-cenic delete pod sam3-jh-env-check --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/check-sam3-jupyterhub-env.pod.yaml
kubectl -n ihv-cenic wait pod/sam3-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/sam3-jh-env-check
```

## Administrator setup

First-account creation, deployment credentials, and organization membership policy are in
[ADMIN.md](ADMIN.md). These require the project operator. Ordinary users can register with CVAT
and create their own organizations. Joining `IHVCENIC` requires an approved invitation.

## Semantic launcher source ownership

[The architecture guide](ARCHITECTURE.md#implementation-boundaries) owns launcher composition,
stage ownership, and durable-state contracts. Runtime and administration commands remain here.

## Operations image

The import-worker autoscaler runs from the pinned `ihv-operations` image. Its source is
`/opt/ihv/autoscaler.py`. The CronJob does not mount a source ConfigMap.

After changing the autoscaler, use the `operations` image receipt from
[GitLab CI](../k8s/README.md#review-image-pipeline). Pin its `immutable_image` in
`k8s/cvat-import-worker-autoscaler.yaml` before deployment. Keep the previous source ConfigMap
until all Jobs that reference it have finished.
