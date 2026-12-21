# Gaussian Splatting on NRP/Nautilus Kubernetes (COLMAP → 3DGS)

This directory runs per-scene COLMAP reconstruction and Nerfstudio/Gaussian-splat training with
separate Kubernetes Jobs. [ARCHITECTURE.md](ARCHITECTURE.md) owns scene identity, CPU/GPU stage
boundaries, workspace state, checkpoints, and durable outputs. This guide owns setup,
configuration, submission, and validation commands.

The [video baseline record](BASELINE.md) tracks candidate settings, comparison results and
integration gaps. The existing `ingestion/` pipeline owns video orchestration. Experiment
scripts qualify changes before integration into its existing assets and shared workers.

Calibrated panorama rigs keep their supplied focal lengths, principal points and distortion
parameters fixed during incremental mapping. Set `COLMAP_MAPPER_FIX_INTRINSICS=0` to allow
native calibration refinement for an experiment. Set it to `1` to freeze calibration for a
non-rig incremental reconstruction. Non-rig runs otherwise keep COLMAP's refinement defaults.
Fixed calibration requires incremental mapping.

## Goals

- Fast turnaround vs. local runs by using cluster CPU/GPU resources
- Reproducible runs (same containers + configs)
- Wire in config files for custom runs/tuning without rebuilding images
- Resumable workflow with clear artifacts per scene
- No proprietary tooling: only free/open-source software
- Efficient, well-documented codebase for easy maintenance and extension

## Cluster policy notes (read before running)

- Prefer **Jobs** for real compute. Standalone pods are typically treated as interactive/debug
  and may be cleaned up.
- Do not use “manual mode” Jobs like `sleep infinity`. Jobs should run meaningful commands and
  exit.

(These policies can change. Rely on the current Nautilus docs for the authoritative wording.)

---

## Quick Start

Use this path if we already know our bucket, namespace, and scene config.

1. Set the registry secret and a repo-clone secret, then build and push the images.

```bash
export K8S_NAMESPACE=<namespace>
export REGISTRY_REPO=<registry>/<path>
export REGISTRY_SECRET_NAME=gitlab-registry-push
export GIT_CLONE_SSH_SECRET_NAME=gitlab-ssh-key

./splat/images/build_images_in_k8s.sh
```

`build_images_in_k8s.sh` defaults to `BUILD_CONTEXT_SOURCE=auto`. It prefers the repo-clone
path whenever `GIT_CLONE_SSH_SECRET_NAME` or `GIT_CLONE_SECRET_NAME` is configured. It switches
to S3 build-context mode when clone auth is unavailable. To force S3 build-context mode, set
`BUILD_CONTEXT_SOURCE=s3` together with `S3_CONTEXT_BUCKET` and `S3_CONTEXT_KEY`.

The public builder owns configuration and Job sequencing. The `splat_image_build_context.sh`
file directly owns Git/S3 and authentication policy. The `splat_image_build_manifest.sh` file
owns Kaniko manifest rendering.

When we need to refresh the S3 build-context tarballs manually, use
`./splat/scripts/prepare_colmap_buildctx.sh` for the minimal COLMAP context. To archive the
current `splat/` tree, then upload it through the checked-in `upload-buildctx` Job, use the
canonical archive owner directly:

```bash
mkdir -p tmp
tar -C . -czf tmp/splat-buildctx.tgz splat
ARCHIVE_PATH=tmp/splat-buildctx.tgz bash k8s/images/upload_buildctx_from_archive.sh
```

2. Point the scene at our data and load the scene defaults.

```bash
export SCENE_CONFIG_PATH=./splat/configs/scenes/<scene>.yaml
source ./splat/scripts/scene_env.sh
```

3. Submit the run and then verify it.

```bash
./splat/scripts/submit_scene.sh --server
./k8s/jobs/check_job.sh <job-name> ${K8S_NAMESPACE}
./splat/scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

If we need PVCs, bucket creation, or alternative image build flows, use the detailed setup
sections below.

---

## Storage plan

### Option A (recommended): Workspace PVC + Ceph S3 for durable I/O

See [workspace and dataset boundaries](ARCHITECTURE.md#workspace-and-dataset-boundaries) for
PVC, local scratch, S3, and access-mode roles. Use the sizing and cleanup guidance below for a
selected scene.

### Volume expansion / cleanup

- Expansion: if our StorageClass supports it, we can increase PVC size by editing
  `spec.resources.requests.storage` and re-applying the manifest.
- Cleanup: runs can accumulate large intermediate data (`/work/input/<run_id>/images`,
  `/work/input/<run_id>/colmap`, `/work/out`). Prefer uploading results to S3, then delete or
  re-create the per-scene PVC to reclaim space.
- Debugging: we can mount the PVC using the debug pod
  ([k8s/jobs/debug/debug-pvc.pod.yaml](k8s/jobs/debug/debug-pvc.pod.yaml)) and inspect what is
  consuming space. Reuse that checked-in pod for ad-hoc cleanup as well. Do not keep dated
  run-specific PVC inspection manifests under `tmp/` once the incident is over.

### Recommended PVC sizes per scene

Storage requirements vary significantly based on scene characteristics. Here are sizing
guidelines:

**Small scene (< 100 images):**

- Input images: ~1-2 GB
- COLMAP database + sparse model: ~500 MB
- Training outputs + checkpoints: ~2-5 GB
- **Recommended PVC size: 20-50 GB**

**Medium scene (100-500 images):**

- Input images: ~5-15 GB
- COLMAP database + sparse model: ~2-5 GB
- Training outputs + checkpoints: ~5-20 GB
- **Recommended PVC size: 50-100 GB**

**Large scene (500-2000 images):**

- Input images: ~20-100 GB
- COLMAP database + sparse model: ~10-30 GB
- Training outputs + checkpoints: ~20-50 GB
- **Recommended PVC size: 100-200 GB**

**Very large scene (2000+ images or multi-source combined):**

- Input images: ~100-500+ GB
- COLMAP database + sparse model: ~30-100+ GB
- Training outputs + checkpoints: ~50-200+ GB
- **Recommended PVC size: 200-500+ GB**

**Factors affecting storage:**

- Image resolution (higher resolution = more storage)
- COLMAP matching mode (exhaustive creates larger databases than sequential)
- Training iterations (more iterations = larger checkpoint history)
- Export artifacts (point clouds, videos add significant storage)
- Multi-source scenes combine storage from all sources

**Storage optimization tips:**

- Use sequential COLMAP matching for video-like sequences (smaller database)
- Disable checkpoint saving for short training runs (`SAVE_CHECKPOINT_INTERVAL=0`)
- Disable artifact exports if not needed (`EXPORT_ARTIFACTS=0`)
- Upload outputs to S3 and clean `/work/input/` between runs
- Consider separate PVCs per scene for large projects

### Suggested per-scene directory structure on the PVC

The [architecture guide](ARCHITECTURE.md#workspace-and-dataset-boundaries) records the run
paths and shared log/export locations. Keep work and scratch roots consistent with the selected
profile.

---

## Install / Setup (scaffold)

All commands below assume we are running from the repo root.

### Namespace and secret split (important)

- Runtime namespace for this repo is `ihv-cenic` by default (`K8S_NAMESPACE`).
- Shared, non-sensitive objects (PVCs, ConfigMaps, Jobs, Deployments) should live in
  `ihv-cenic`.
- Keep private credentials (for example `s3-credentials`, `gitlab-registry-push`,
  `gitlab-ssh-key`) in our own namespace.
- Scripts that submit jobs now resolve `SECRET_SOURCE_NAMESPACE` from our active kubectl
  namespace by default, then sync required secrets into `K8S_NAMESPACE` at submit time.
- Override source namespace explicitly if needed:

```bash
export SECRET_SOURCE_NAMESPACE=<your-namespace>
```

NRP references:

- Namespace basics and Kubernetes workflow:
  <https://nrp.ai/documentation/userdocs/tutorial/basic2/>
- NRP user documentation index: <https://nrp.ai/documentation/userdocs/>

### 1) Create PVC

Edit `splat/configs/pvc.yaml` for size and `storageClassName`, then:

Default in this repo: `storageClassName: rook-cephfs-pacific` (CephFS RWX. West-coast).

```bash
kubectl -n <namespace> apply -f splat/configs/pvc.yaml
```

### 2) Create S3 credentials secret

Create the Secret with the CLI and keep the real file untracked. `.gitignore` already excludes
`splat/k8s/secrets/s3-credentials-secret.yaml`.

```bash
kubectl -n <namespace> create secret generic s3-credentials \
  --from-literal=AWS_ACCESS_KEY_ID='...' \
  --from-literal=AWS_SECRET_ACCESS_KEY='...'
```

If we keep private credentials in our personal namespace, set:

```bash
export SECRET_SOURCE_NAMESPACE=<your-namespace>
```

before running `submit_scene.sh` or storage scripts so they can sync the secret into
`K8S_NAMESPACE`.

If we need to set a Ceph S3 endpoint for in-cluster Jobs (recommended), patch it into the
Secret:

```bash
# In-cluster (west/default): http://rook-ceph-rgw-nautiluss3.rook
# From laptop: https://s3-west.nrp-nautilus.io
kubectl -n <namespace> patch secret s3-credentials \
  -p='{"stringData":{"S3_ENDPOINT_URL":"http://rook-ceph-rgw-nautiluss3.rook"}}'
```

Create a bucket (if we do not already have one):

- Recommended: use the Nautilus portal: <https://nrp.ai/s3token/>
- Or create it in-cluster using our existing `s3-credentials` Secret:

```bash
export K8S_NAMESPACE=<namespace>
export S3_BUCKET=<your-bucket-name>

./storage/scripts/s3_admin/create_s3_bucket.sh
```

### 3) Create COLMAP preset ConfigMap

The COLMAP job template expects a ConfigMap named `colmap-config-threads` with `colmap.yaml`.
Create/update it whenever we adjust presets:

```bash
kubectl -n <namespace> create configmap colmap-config-threads \
  --from-file=colmap.yaml=splat/configs/colmap.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
```

### 4) (Optional) Registry image pull secret

Only needed if our container images are in a private registry:

Generate the Secret with the CLI and keep the real file untracked:

```bash
kubectl -n <namespace> create secret docker-registry gitlab-registry-push \
  --docker-server=<registry> \
  --docker-username=<user> \
  --docker-password=<token> \
  --docker-email=<email>
```

### 5) Build and push images

To skip the final build completion wait, set `WAIT_FOR_COMPLETION=0`. When both trainer stages
run, the script waits for the base image before it submits the final layer.

Recommended: build in Kubernetes (no local Docker builds)

This is the recommended flow on Nautilus/NRP if we do not want to build locally.

1. Create a registry secret in our namespace for base-image pulls and Kaniko pushes

```bash
kubectl -n <namespace> create secret docker-registry gitlab-registry-push \
  --docker-server=<registry> \
  --docker-username=<user> \
  --docker-password=<token> \
  --docker-email=<email>
```

If we already have a `kubernetes.io/dockerconfigjson` secret (for example
`gitlab-registry-push`), we can use that as `REGISTRY_SECRET_NAME`.

Use our GitLab username and a PAT as the `--docker-username` and `--docker-password` values.
The Kaniko build container uses that config to complete the GitLab JWT exchange at
`https://gitlab.nrp-nautilus.io/jwt/auth` and then pull/push via `/v2/`. Keep the generated
Secret untracked. The `.gitignore` file already excludes
`splat/k8s/secrets/gitlab-registry-from-gitlab-credentials.secret.yaml`.

If we prefer SSH-based GitLab clone access, create a secret with the private key under
`id_ed25519` and point `GIT_CLONE_SSH_SECRET_NAME` at it:

```bash
kubectl -n <namespace> create secret generic gitlab-ssh-key \
  --from-file=id_ed25519=/Users/josephording/.ssh/id_ed25519-ihv
```

A secret with an `id_ed25519` data key can serve as `GIT_CLONE_SSH_SECRET_NAME`. The helper
then mounts the key into the Kaniko git-clone init container on port 30622. It uses the SSH
clone URL directly.

If our SSH key is not authorized for the GitLab repo, we can fall back to the existing
`gitlab-git-credentials` secret instead:

```bash
export GIT_CLONE_SECRET_NAME=gitlab-git-credentials
```

When `GIT_CLONE_SECRET_NAME` is set, the helper converts the default SSH clone URL to HTTPS and
uses the `username` and `password` keys from that secret. If we use a GitLab personal access
token, put the token in `password` and set `username` to our GitLab username (or `oauth2`).

To verify a GitLab personal access token directly, use:

```bash
curl --header "PRIVATE-TOKEN: <token>" \
  https://gitlab.nrp-nautilus.io/api/v4/personal_access_tokens/self
```

The checked-in in-cluster Jobs build and push each image with one Kaniko container. Three
settings make the push work against the NRP GitLab registry:

- `DOCKER_CONFIG=/kaniko/.docker` lets the slim executor read the mounted registry secret.
  Without it, Kaniko pushes anonymously and the registry refuses the push.
- `--compressed-caching=false` keeps compressed layers out of memory. A 4 GB layer otherwise
  passed an 8 GiB memory limit.
- `GODEBUG=http2client=0` uploads over HTTP/1.1, which sent a 4 GB layer at 10.6 MB/s. HTTP/2
  sent it at 6.3 MB/s.

Kaniko retries a failed push three times (`--push-retry=3`). If the push still fails, rerun the
Job. The templates do not use `--reproducible`. That flag rewrites every layer with fixed
timestamps, base layers included. On December 13 it made Kaniko download the 10 GB trainer base
a second time and push all of it as new blobs, which took 28.5 of the 33.8 minutes of the
build. Without the flag, the push of the next trainer build took 35 seconds. The registry kept
the 29 base layers that it already held, and Kaniko sent only the 14 new layers.

Note for the NRP GitLab registry: a GitLab project owns each registry path. A push to a project
that does not exist yet can fail with `UNAUTHORIZED`, for example
`gitlab-registry.nrp-nautilus.io/<user>/ihv/...`. Create the project in GitLab first. For an
in-cluster build, set `GIT_CLONE_URL` to the SSH clone URL of a GitLab repo that our SSH key
secret can reach. Kaniko then clones the build context from it.

NRP GitLab registry auth uses a Bearer challenge at `https://gitlab.nrp-nautilus.io/jwt/auth`
with `service=container_registry`. Kaniko exchanges the configured credentials there to get a
registry token, then uses that token for the `/v2/` push/pull flow.

If a `/v2` request returns `401`, check the `WWW-Authenticate` header before concluding the
registry secret is wrong. A Bearer challenge from `https://gitlab.nrp-nautilus.io/jwt/auth`
means the registry wants a scoped token exchange. It is not proof of bad credentials. The
helper
`python3 -m k8s.dev.gitlab_registry_diagnose --project-path <group>/<repo> --registry-repo <group>/<repo>/<image> --tag <tag>`
checks GitLab API v4 metadata first and then classifies the registry challenge.

If we see a push log like `POST https://gitlab-registry.nrp-nautilus.io/v2/...`, that is the
Docker Registry HTTP API endpoint used by Kaniko and GitLab container registry pushes. It is
not controlled by GitLab REST API versioning, so there is no `/api/v4` equivalent for the image
push itself.

Current checked-in scene defaults use `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/...` with
`gitlab-registry-push` for registry pulls/pushes and `gitlab-ssh-key` for Git clone access. If
that SSH key is not authorized for the repo, use `gitlab-git-credentials` for the HTTPS clone
path instead (GitLab REST v4).

1. Submit in-cluster builds (Kaniko build and push)

```bash
export K8S_NAMESPACE=<namespace>
export REGISTRY_REPO=<registry>/<path>     # e.g. ghcr.io/<user> or registry.example.com/myteam
export REGISTRY_SECRET_NAME=gitlab-registry-push

# Set `GIT_CLONE_SSH_SECRET_NAME` to a secret with `id_ed25519` for SSH clone auth.
# export GIT_CLONE_SSH_SECRET_NAME=gitlab-ssh-key
# If the SSH key is not authorized, fall back to the GitLab username/password secret:
# export GIT_CLONE_SECRET_NAME=gitlab-git-credentials
# Use the SSH clone URL for the repo you want to build.
# export GIT_CLONE_URL=git@gitlab.nrp-nautilus.io/<group>/<repo>.git

# Optional: pin Nerfstudio commit/tag for the trainer base image
# export NERFSTUDIO_GIT_REF=<commit-or-tag>

./splat/images/build_images_in_k8s.sh
```

The checked-in trainer defaults to latest stable Nerfstudio v1.1.5 at its exact tag commit. Its
CUDA 11.8, Torch 2.1.2/cu118, torchvision 0.16.2, NumPy 1.26, and OpenCV 4.10 pins follow the
published installation and container dependency contract of that release. Newer independent
versions are not interchangeable with this compiled GPU stack. The `NERFSTUDIO_GIT_REF` value
is an explicit development override, not the default release channel.

The script now defaults to `BUILD_CONTEXT_SOURCE=auto`. That mode keeps repo clone as the
primary path. It switches to S3 build-context mode when no clone secret is configured. To force
S3 build-context mode, set `BUILD_CONTEXT_SOURCE=s3`, `S3_CONTEXT_BUCKET`, and `S3_CONTEXT_KEY`
before we invoke the script.

If `kubectl apply` times out while fetching OpenAPI validation, rerun with
`KUBECTL_VALIDATE=false`.

The script prints `export COLMAP_IMAGE=...`, `export TRAIN_BASE_IMAGE=...`, and
`export TRAIN_IMAGE=...` we can paste into our scene env.

The trainer build now publishes a cached dependency layer as
`<registry>/<namespace>/splat-trainer-base:<tag>` first, then builds the thin runtime image
`<registry>/<namespace>/splat-trainer:<tag>` on top of that base.

The COLMAP runner extends stable COLMAP 4.0.4 from an immutable upstream CUDA image digest. The
COLMAP and trainer runtime entrypoints stay thin by sourcing helper libraries copied into
`/opt/splat/bin`. Shared shell runtime scaffolding lives in
`splat/images/splat-trainer/pipeline_common.sh`.

Four helpers own the COLMAP runtime:

- `colmap_input_acquisition.sh` owns S3 acquisition and frame extraction.
- `colmap_image_preflight.sh` owns downscaling and decode validation.
- `colmap_reconstruction_helpers.sh` owns single-pass preset decoding, matching/GPU policy,
  feature extraction, mapping, and optional undistortion.
- `colmap_output_helpers.sh` owns runtime manifests, phase checkpoints, S3 output selection,
  and PVC persistence.

The public `run_colmap.sh` root retains input/scratch/skip/persistence composition without
defining reconstruction commands.

Five helpers own the trainer runtime:

- `nerfstudio_command_helpers.sh` owns the trainer command entrypoints and checkpoint flag
  selection.
- `nerfstudio_dataset_helpers.sh` owns shared precomputed-COLMAP input resolution,
  processed-dataset materialization, validation, and cache repair.
- `nerfstudio_training_helpers.sh` owns required checkpoint, GPU, and training execution.
- `nerfstudio_export_helpers.sh` owns optional point cloud, Gaussian-splat, and video exports.
- `nerfstudio_output_helpers.sh` owns provenance, failure reports, checkpoint/output uploads,
  and guarded scratch cleanup.

The guarded GPU worker loads its images from a native CPU cache. A CPU worker of the same
runtime image writes that cache with `python3 -u /opt/splat/runtime/prepare_native_cache.py`.
Run `/opt/splat/scripts/patch_torch_cpp_extension.py` first, as the GPU worker does. The stage
reads the environment of the GPU worker: `SCENE_DIR`, `TRAIN_MODEL_RELATIVE`, `NS_METHOD`,
`NS_TRAIN_ARGS`, and `TRAIN_HOST_MEMORY_BYTES`. `CACHE_THREADS` sets its decode threads. It
writes `training-cache-v3` and the receipts `trainer-parser-ready.json` and
`full-cache-ready.json` beside the model folder. It never replaces an earlier cache or receipt.

The shared runtime owner validates output upload settings and constructs the S3 destination. It
applies endpoint-aware AWS retries, propagates transfer failures, and records successful
transfer timing.

Both COLMAP build-context paths copy the shared runtime, the four direct COLMAP owners, and the
current `scripts/extract_video_frames.py` source. They stage no aggregate input helper. The
trainer image stages all five direct Nerfstudio owners. The operations image ships the
standalone runner with only the command and output owners. Its runner owns the standalone
image/video dataset, training, and export flow directly. The local archive keeps `splat/` at
its root, so the same in-cluster staging step consumes either source mode.

For repo-clone builds, the trainer Kaniko context defaults to `splat/images/splat-trainer/`.
The Dockerfile path then resolves from the repo root. In S3 build-context mode, make the
tarball root the contents of `images/splat-trainer/`. Auto mode can select that mode, and
`BUILD_CONTEXT_SOURCE=s3` selects it explicitly. The trainer Kaniko job then snapshots only the
trainer Dockerfiles, `run_train.sh`, `pipeline_common.sh`, `nerfstudio_command_helpers.sh`,
`nerfstudio_dataset_helpers.sh`, `nerfstudio_training_helpers.sh`,
`nerfstudio_export_helpers.sh`, and `nerfstudio_output_helpers.sh`.

For split feature extraction and matching jobs, set `COLMAP_FEATURE_CHECKPOINT_PATH` to a
per-capture, per-attempt path on durable storage. Set `COLMAP_EXPECTED_IMAGE_COUNT` to the
number of prepared images in the capture manifest. COLMAP extracts features on local scratch.
The worker saves the database to durable storage and verifies SQLite integrity, the image
count, and the feature records before publishing it. Matching reads the published path. If
validation fails, the worker reports the path of the saved `.pending` database for diagnosis.

### Run a prepared COLMAP capture with Dagster

Set `prepared_colmap_plan_path` in the `map_splat_02_reconstruction` configuration. The JSON
plan names one eligible Splatfacto `request_id`, the `workspace_claim`, the workspace-relative
`input_path`, the `prepared_id`, and the number of `expected_images`. Supply the COLMAP worker
`image` by digest, a `preset` that enables GPU matching, and `gpu_nodes` where that digest has
been prewarmed. Optional settings include `camera_params`, `min_verified_pairs`, `cpu_nodes`,
and per-phase `resources` for CPU, memory, scratch size, and deadline.

Prepare `images/`, `frames.sha256`, `expected-images.json`, and `request-id.txt` under
`input_path`. The frame ledger lists all paths relative to `images/` in GNU SHA-256 format. The
request file contains the Dagster request ID. Include the three control files and optional
`pairs.txt` in `prepared.sha256`. Use the SHA-256 digest of `prepared.sha256` as `prepared_id`.

Dagster records each Job attempt and its terminal result. It adopts existing Jobs and retries
one recognized worker interruption per phase. The worker reuses accepted features, accepted
matches, and saved raw models under the capture identity. Validation failures leave their input
checkpoints and diagnostics on the workspace claim. Mapping runs the camera registration screen
before it exposes an accepted model. GPS and geometry qualification still precede training.
Incoming capture sensors continue to produce plans until prepared inputs are wired in.

Mapping runs on CPU with an 8-hour run deadline by default
(`resources.mapping.deadline_seconds`). `mapping_budget_within` keeps 900 s of that deadline
for the image pull and the work after the mapper stops. So the runner stops `colmap mapper`
27,900 s after the phase starts, and staging counts against that time. The mapper writes a
snapshot after each 5% of the expected images, and at least every 25 frames
(`resources.mapping.snapshot_frames`). After a stop, `splat/scripts/colmap_mapping_handoff.py`
copies the complete snapshot with the most registered images to `mapping-handoff/attempt-<N>`
under the capture identity. `handoff.json` keeps the SHA-256 of each model file. The script
then exits with status 4, and a Pod failure policy keeps that handoff as the Job's failure
reason. Dagster records a `handed_off` receipt and starts the next attempt, which resumes the
newest handoff with `--input_path`. A handoff must register more images than the model that its
mapper resumed. After `resources.mapping.handoffs` handoffs (default 3), the capture fails.

A plan can also give a `ground_patch` spec for an i360 capture. The spec has
`holdout_directions`, and the optional `guided_directions`, `guided_policy`,
`admission_policy`, `audit_policy` and `name_pattern`. Dagster checks the spec before it starts
a Job. After mapping, CPU Jobs run the `guided`, `triangulate`, `admit` and `screen` phases of
`ingestion/workflows/splat_ground_phases.py`. Each phase writes under
`colmap-checkpoints/<capture identity>/patches/<patch ID>`. The patch ID comes from the spec,
so a changed spec reuses the mapping and runs the four phases again. The phases read the split
and capture of each view from its image name. Prepare the i360 input with `--eval-every` and
`--eval-offset`, or the `guided` phase fails before it matches.

The phase runner exits with status 3 when a phase holds. Dagster then records a `held` receipt,
ends the chain without a failure, and sets the report status to `colmap_ground_patch_held`. The
held work stays in `<phase>-held-<UTC time>` under the patch root. The Job keeps the hold as
its failure reason after the cluster deletes the Pod, so a later run reads the same hold. A
patch that passes the screen gives `colmap_ground_patch_admitted`.

Override COLMAP preset config without rebuilding the image

If we want to tune `splat/configs/colmap.yaml` (e.g., thread counts) without rebuilding
`colmap-runner`, we can mount it via a ConfigMap and set `COLMAP_CONFIG_PATH`. The `colmap-sfm`
job template now expects this configmap by default.

```bash
kubectl -n <namespace> create configmap colmap-config-threads \
  --from-file=colmap.yaml=splat/configs/colmap.yaml
```

Then add to the COLMAP Job:

```yaml
env:
  - name: COLMAP_CONFIG_PATH
    value: /work/config/colmap.yaml
volumeMounts:
  - name: colmap-config
    mountPath: /work/config
    readOnly: true
volumes:
  - name: colmap-config
    configMap:
      name: colmap-config-threads
      items:
        - key: colmap.yaml
          path: colmap.yaml
```

---

Configure a scene (scaffold)

We assume each scene is stored in Ceph S3. The system supports two modes:

**Single-source mode:** All images from one capture method/location

- s3://{bucket}/BLOCKS/{block}/{date}/{source}/images/ (inputs)
- s3://{bucket}/BLOCKS/{block}/{date}/{source}/splat/{run_id}/ (outputs)
- Example: `s3://bucket/BLOCKS/H4/2026-1-7/mini/images/`

**Multi-source mode:** Combine images from multiple capture methods (mini, m3m, 360)

- Sources: multiple S3 prefixes combined into one COLMAP reconstruction
- Example sources:
  - `BLOCKS/H4/2026-1-7/mini/images/`
  - `BLOCKS/H4/2026-1-7/m3m/images/`
  - `BLOCKS/H4/2026-1-7/360/images/`
- Combined output: `s3://bucket/BLOCKS/H4/2026-1-7/combined/splat/{run_id}/`

Set scene-specific values in one place (recommended):

**Option 1: Environment file** (splat/scripts/scene_env.sh or a custom scene file)

Single-source example:

```bash
export SCENE_ID="H4-2026-01-07-mini"
export S3_BUCKET="ihv-cenic"
export S3_PREFIX_IN="BLOCKS/H4/2026-1-7/mini/images/"
export S3_PREFIX_OUT="BLOCKS/H4/2026-1-7/mini/splat/${RUN_ID}/"
# Leave S3_PREFIX_IN_SOURCES empty for single-source mode
export S3_PREFIX_IN_SOURCES=""
# Optional: restrict a mixed prefix to RGB photos only
# (JPEG-only is the default; broaden this if a scene really needs more file types.)
export S3_SYNC_INCLUDE="*.JPG,*.jpg,*.JPEG,*.jpeg"

# COLMAP tuning preset (see splat/configs/colmap.yaml)
export COLMAP_PRESET="unordered"

# Optional: set to `global` to use the GLOMAP-style global SfM pipeline instead of the
# incremental mapper.
export COLMAP_SFM_MODE="incremental"

# Optional: override matching strategy independent of preset
# Allowed: sequential | exhaustive (empty = use preset default)
export COLMAP_MATCHING="exhaustive"
# Tip: for unordered photo sets, prefer the unordered preset + exhaustive matching for best results.

# Optional: downscale images before SfM to reduce RAM/CPU
# Note: the trainer will use the downscaled images on the PVC.
export COLMAP_DOWNSCALE_MAX_DIM=""            # e.g. 1600 (empty/0 = disabled)
export COLMAP_DOWNSCALE_KEEP_ORIGINALS="0"    # 1 keeps /work/input/images_original
export COLMAP_DOWNSCALE_JPEG_QUALITY="2"      # ffmpeg qscale (lower=better)

# Optional: safe retries for COLMAP stage
export SKIP_SFM_IF_PRESENT="0"                # 1 skips if /work/colmap outputs exist
export FORCE_SFM="0"                          # 1 clears /work/colmap and reruns (copy refreshes)

# Optional: checkpoint partial outputs to S3 (for preemptible pods / long runs)
export COLMAP_S3_CHECKPOINT_AFTER_PHASES="0"  # 1 uploads after each COLMAP phase
export COLMAP_S3_CHECKPOINT_EVERY_SECONDS="0" # >0 uploads periodically

# Optional: periodically sync training outputs/logs to S3 during training
export TRAIN_S3_CHECKPOINT_EVERY_SECONDS="0"  # >0 uploads periodically
```

Multi-source example:

```bash
export SCENE_ID="H4-2026-01-07-combined"
export S3_BUCKET="ihv-cenic"
# Set S3_PREFIX_IN_SOURCES to comma-separated list
export S3_PREFIX_IN_SOURCES="BLOCKS/H4/2026-1-7/mini/images/,BLOCKS/H4/2026-1-7/m3m/images/,BLOCKS/H4/2026-1-7/360/images/"
export S3_PREFIX_IN=""  # Empty signals multi-source mode
export S3_PREFIX_OUT="BLOCKS/H4/2026-1-7/combined/splat/${RUN_ID}/"
export S3_SYNC_INCLUDE="*.JPG,*.jpg,*.JPEG,*.jpeg"

export COLMAP_PRESET="unordered"
export COLMAP_SFM_MODE="incremental"
export COLMAP_MATCHING="exhaustive"

export COLMAP_DOWNSCALE_MAX_DIM=""
export COLMAP_DOWNSCALE_KEEP_ORIGINALS="0"
export COLMAP_DOWNSCALE_JPEG_QUALITY="2"

export SKIP_SFM_IF_PRESENT="0"
export FORCE_SFM="0"

export COLMAP_S3_CHECKPOINT_AFTER_PHASES="0"
export COLMAP_S3_CHECKPOINT_EVERY_SECONDS="0"

export TRAIN_S3_CHECKPOINT_EVERY_SECONDS="0"
```

**Option 2: Scene config file (YAML)** (recommended)

Copy and modify the example scene config:

- Single-source template:
  [configs/scenes/example-scene.yaml](configs/scenes/example-scene.yaml)
- Multi-source template:
  [configs/scenes/example-scene-multisource.yaml](configs/scenes/example-scene-multisource.yaml)

New scenes **should be copied/modified based on** `example-scene.yaml`.

```bash
# Copy the template and edit values
cp splat/configs/scenes/example-scene.yaml splat/configs/scenes/my-scene.yaml

# Point the loader at your scene config
export SCENE_CONFIG_PATH=./configs/scenes/my-scene.yaml
source ./splat/scripts/scene_env.sh

# Submit locally (or use submit_scene.sh --server)
./splat/scripts/submit_scene.sh
```

---

Run the pipeline

The manifests under `k8s/jobs/` are templates (they contain `__TOKENS__`). Use the submit
script, which renders the templates and submits the Jobs in order.

Option A: submit + wait locally (good for interactive debugging)

```bash
source ./splat/scripts/scene_env.sh

./splat/scripts/submit_scene.sh
```

Option B: submit server-side runner Job (recommended if we want to disconnect)

```bash
export SCENE_CONFIG_PATH=./configs/scenes/my-scene.yaml
source ./splat/scripts/scene_env.sh

./splat/scripts/submit_scene.sh --server
```

---

## COLMAP / Splat Job Flow

See [stage flow and resources](ARCHITECTURE.md#stage-flow-and-resources) for reconstruction,
dataset preparation, GPU training, and upload boundaries. The
[submission design](ARCHITECTURE.md#scene-identity-and-submission) describes local and server
execution.

The local submitter saves failed applies for monitored Jobs in `ihv-cenic` to the
[standard S3 failure archive](../k8s/FAILURE_LOGGING_IMPLEMENTATION.md#s3-log-structure). Use
the configured archive credentials in the submitter's environment. The wrapper preserves the
apply exit code, saves up to 64 KiB per command stream, and removes credential values from the
archive. Set `PERSIST_FAILURE_LOGS=0` to disable submission capture.

Set `PERSIST_FAILURE_LOGS=1` before rendering an `ihv-cenic` server run to archive delegated
child apply failures. Kubernetes pulls the pinned failure runtime before it starts the runner.
The runner uses optional credentials from the selected S3 Secret. If the package, Python or
credentials are unavailable after startup, the runner applies the child manifest directly.

If we already have COLMAP outputs on the PVC and only want to rerun training, set
`RUN_COLMAP=0` and `RUN_TRAIN=1` before submitting.

## Argo/Helm (future work)

Argo workflows and Helm assets were moved to splat/\_wip to keep the main stack focused. Treat
them as future work and keep the current pipeline centered on Kubernetes Jobs.

---

## Kustomize (optional)

The older per-scene Kustomize base and overlay examples are no longer checked in under
`splat/k8s/`. For current runs, use `./splat/scripts/submit_scene.sh` to render the Job
templates under `k8s/jobs/` and apply the rendered manifests instead of relying on a Kustomize
overlay.

---

## H4 quickstart (S3-backed test dataset)

This quickstart assumes our H4 images are already in Ceph S3:

- `s3://ihv-cenic/BLOCKS/H4/2026-1-7/images/`

If we need to upload from our laptop anyway, see
[Uploading local images to Ceph S3](#uploading-local-images-to-ceph-s3).

### Step 1: Run COLMAP → train on Nautilus (server-side)

This uses the in-cluster endpoint stored in our `ihv-cenic/s3-credentials` Secret:

- `S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook`

```bash
# Optional: set/override RUN_ID *before* sourcing so derived vars (like S3_PREFIX_OUT) match.
export RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}

# Load the H4 defaults (no secrets in this file):
export SCENE_CONFIG_PATH=./configs/scenes/h4-20260107.yaml
source ./splat/scripts/scene_env.sh

# If your images are in a private registry, ensure this is set to a docker-registry Secret name
# in your namespace (the H4 scene config defaults to `gitlab-registry-push`).
# export IMAGE_PULL_SECRET_NAME=gitlab-registry-push

# You must set these to images you built/pushed to an accessible registry
# (or keep the defaults from the scene config if they match your pushed tags).
export COLMAP_IMAGE=${COLMAP_IMAGE:?set COLMAP_IMAGE}
export TRAIN_IMAGE=${TRAIN_IMAGE:?set TRAIN_IMAGE}

./splat/scripts/submit_scene.sh --server
```

### Standalone Nerfstudio quickstart (skip COLMAP, train directly from S3 inputs)

Use this path when we want a single Nerfstudio preprocessing + `nerfacto` training Job in the
official image without going through the checked-in COLMAP or scene-runner flows.

The standalone submission helper:

- stages JPEG images or a single MP4 from S3 onto node-local `/scratch`
- runs `ns-process-data {images|video}` and then `ns-train nerfacto`
- writes outputs and logs under `/scratch/output` and `/scratch/logs`
- uploads both trees back to S3 with a pinned `public.ecr.aws/aws-cli/aws-cli:2.36.25` sidecar

Checked-in defaults target a single GPU with `8` CPU requested, `48Gi` memory requested,
`58982Mi` memory limit, `300Gi` ephemeral storage, and `12Gi` shared memory. Override the
`NERFSTUDIO_*` resource variables when a dataset needs a larger envelope.

H4 image example using the current sorted-data prefix:

```bash
export K8S_NAMESPACE=ihv-cenic
export SECRET_SOURCE_NAMESPACE=${SECRET_SOURCE_NAMESPACE:-$(kubectl config view --minify --output 'jsonpath={..namespace}')}
export RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}
export S3_BUCKET=ihv-cenic
export S3_PREFIX_IN=IHV/SORTED/BLOCKS/H4/2026-01-07/m3m/
export S3_PREFIX_OUT=IHV/SORTED/BLOCKS/H4/2026-01-07/combined/nerfstudio/${RUN_ID}/
export NS_INPUT_KIND=images
export NS_PROCESS_ARGS="--num-downscales 2"
export NS_TRAIN_ARGS="--max-num-iterations 30000"

./splat/scripts/submit_nerfstudio_job.sh
```

Video example:

```bash
export S3_PREFIX_IN=IHV/SORTED/BLOCKS/H4/2026-01-07/mini/videos/input.mp4
export S3_PREFIX_OUT=IHV/SORTED/BLOCKS/H4/2026-01-07/combined/nerfstudio-video/${RUN_ID}/
export NS_INPUT_KIND=video
export NS_PROCESS_ARGS="--downscale-factor 2"
export NS_TRAIN_ARGS="--max-num-iterations 30000"

./splat/scripts/submit_nerfstudio_job.sh
```

Notes:

- For `NS_INPUT_KIND=images`, `S3_PREFIX_IN` can be a prefix containing JPEG files anywhere
  below it. The stage container syncs only `*.jpg`/`*.jpeg` by default. Override
  `S3_SYNC_INCLUDE` if a dataset uses additional extensions.
- For `NS_INPUT_KIND=video`, point `S3_PREFIX_IN` at either one `.mp4` object or a prefix that
  contains exactly one MP4.
- Outputs land under the `S3_PREFIX_OUT` prefix we set. The job also uploads the processed
  Nerfstudio dataset tree under `dataset/` and mirrors logs under its `logs/` child.
- Follow progress with `kubectl -n ${K8S_NAMESPACE} logs -f job/<job-name> --all-containers`.
- To inspect the live viewer during training, use
  `./splat/scripts/expose_nerfstudio_viewer.sh <job-name>`. The helper creates a ClusterIP
  `Service` and prints a local `kubectl port-forward` command. The Nerfstudio viewer has no
  application-level authentication, so no public hostname publishes it.

- The viewer uses root-relative `/assets/...` paths, so it needs a dedicated host instead of a
  path-prefixed ingress route.

- To launch a viewer-only pod against a saved Nerfstudio run, use
  `./splat/scripts/submit_nerfstudio_viewer_job.sh` with `S3_PREFIX_IN` pointing at the saved
  run tree. The saved config may still reference `/scratch/workspace/dataset`. Set
  `S3_PREFIX_DATASET_IN` to the matching dataset prefix in that case. The job then recreates
  that tree at `/scratch/workspace/dataset` when the prefix already contains `transforms.json`.
  It preprocesses the staged raw inputs into that folder when the prefix still contains images
  or a video. It runs `ns-viewer --load-config` in the official Nerfstudio image after that
  step. If the staged source has a top-level `images/` directory, the job now preprocesses that
  nested directory directly.
- After the viewer pod is running, expose it locally with
  `./splat/scripts/expose_nerfstudio_viewer.sh <job-name>` and run the printed port-forward.

### Step 2: Check status (one-shot, no polling)

### Manual job templates (use for ad-hoc runs)

These templates are kept for manual runs and are **not** required for the main pipeline
(COLMAP + training already handle uploads/exports in-container).

- `splat/k8s/jobs/export-splat.job.yaml`
  - Purpose: run `ns-export gaussian-splat` and upload `/work/out/exports` to S3.
  - Required placeholders: `__TRAIN_IMAGE__`, `__S3_SECRET_NAME__`, `__S3_BUCKET__`,
    `__S3_PREFIX_OUT__`, `__PVC_NAME__`, `__SCENE_ID__`, `__RUN_ID__`.
  - Optional placeholder: `__IMAGE_PULL_SECRET_NAME__` if using a private registry.

- `splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml`
  - Purpose: start a long-lived Nerfstudio shell pod that stages the H4 image source prefix
    from S3 into `/scratch/input/raw` and then sleeps so we can `kubectl exec` into it for
    manual inspection.
  - Required placeholders: `__S3_SECRET_NAME__`, `__S3_BUCKET__`, `__S3_PREFIX_IN__`.
  - Optional placeholder: `__S3_SYNC_INCLUDE__` if the source uses extra suffixes.
  - Apply the pod manually, wait for it to become Ready, and then exec into the `nerfstudio`
    container when we want an interactive shell.

To run manually, copy the template, replace the placeholders with our values, and apply it with
`kubectl`. The templates are intentionally explicit so we can use them without any submission
scripts.

### Working with S3 storage locally

The S3 bucket mount helpers under `storage/scripts/` are shared operational tooling. Use the
[storage guide](../storage/README.md#s3-local-mount) for setup, mounting, unmounting, and macOS
recovery.

Use those instructions when mounting import/export prefixes or the full bucket locally for file
inspection, manual transfers, or ad hoc artifact review.

Internally, `storage/scripts/s3_mount/mount_s3_local.sh` now keeps the operator-facing CLI,
default handling, and mode selection. `storage/scripts/s3_mount/mount_s3_rclone_modes.sh` owns
root and import/export policy while consuming credential, mount-point, and canonical command
execution from `storage/scripts/s3_mount/mount_s3_rclone_runtime.sh` directly.

Why this works:

- `--daemon` backgrounds only after the mount is established, which is more reliable than
  `nohup ... &` for `rclone mount`.
- Removing `.DS_Store` avoids
  `Fatal error: ... is not empty, use --allow-non-empty to mount anyway`.
- Killing stale `mount_macfuse` helpers prevents half-attached macFUSE processes from blocking
  the next mount.

Quick verification:

```bash
mount | rg ihv-cenic
ls -la ~/mnt/ihv-cenic | head
ps aux | rg '[r]clone mount|mount_macfuse .*ihv-cenic'
```

**Custom mount point:**

```bash
export MOUNT_POINT=/mnt/my-s3-bucket
./storage/scripts/s3_mount/mount_s3_local.sh --mode import-export

# For rclone mounts, override MOUNT_ROOT/MOUNT_IMPORT/MOUNT_EXPORT instead:
#   export MOUNT_ROOT=/mnt/my-s3-bucket
#   export MOUNT_IMPORT=/mnt/my-s3-bucket/import
#   export MOUNT_EXPORT=/mnt/my-s3-bucket/export
#   ./storage/scripts/s3_mount/mount_s3_local.sh --mode import-export

# Optional macOS Finder display names (rclone --volname):
#   export MOUNT_VOLNAME=ihv-cenic
#   export MOUNT_IMPORT_VOLNAME=ihv-cenic-import
#   export MOUNT_EXPORT_VOLNAME=ihv-cenic-export
#   ./storage/scripts/s3_mount/mount_s3_local.sh --mode root --volname ihv-cenic

# Optional caching controls (aggressive defaults are already enabled):
#   export RCLONE_DIR_CACHE_TIME=15m
#   export RCLONE_ATTR_TIMEOUT=1m
```

**Notes:**

- The mount uses `allow_other` to permit access from all users (useful for some workflows)
- Performance may be slower than direct S3 CLI operations for large transfers
- For scripted/automated uploads, prefer the direct upload script below

### Notebook workflows

Repository notebooks now live under the top-level [../notebooks](../notebooks) directory. Use
[../notebooks/README.md](../notebooks/README.md) for notebook package setup,
`notebooks/.env.notebook` handling, CephFS-backed persistent local storage, and Ceph S3 access
examples.

### Uploading local images to Ceph S3

Use the west HTTPS endpoint for laptop uploads (per NRP docs):
<https://nrp.ai/documentation/userdocs/storage/ceph-s3/>

Note: Nautilus documents an AWS CLI multipart upload issue that can surface as
`XAmzContentSHA256Mismatch` during `UploadPart`. The helper script uses the recommended
workaround (disable multipart for typical files) so uploads are reliable.

```bash
export S3_BUCKET=<your-bucket-name>
export S3_PREFIX_IN=<prefix>/images/
export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

chmod +x ./splat/scripts/upload_local_images.sh
./splat/scripts/upload_local_images.sh <local_images_dir>
```

### Working with video inputs

The pipeline supports automatic frame extraction from video files. Videos can be:

- Uploaded to S3 (alongside or instead of images)
- Processed locally before upload

**Extracting frames locally:**

```bash
# Extract 1 frame per second from a video
python3 -m splat.scripts.extract_video_frames \
  --input my-video.mp4 \
  --output frames/ \
  --fps 1

# Extract every 30th frame
python3 -m splat.scripts.extract_video_frames \
  --input my-video.mp4 \
  --output frames/ \
  --interval 30

# Extract from multiple videos with custom quality
python3 -m splat.scripts.extract_video_frames \
  --input vid1.mp4 vid2.mov vid3.avi \
  --output frames/ \
  --fps 2 \
  --quality 95
```

**Automatic extraction in COLMAP job:**

1. Upload videos to S3 under a `videos/` subdirectory (e.g., `BLOCKS/H4/2026-1-7/mini/videos/`)
2. Set environment variables in our scene config:

```bash
export EXTRACT_VIDEO_FRAMES=1
export VIDEO_FPS=1  # Extract 1 frame per second
# Or use: export VIDEO_FRAME_INTERVAL=30  # Extract every 30th frame
export VIDEO_FRAME_QUALITY=95  # JPEG quality (1-100)
```

1. The COLMAP runner will automatically:
   - Detect video files in `/work/input/videos/`
   - Extract frames to `/work/input/images/`
   - Process all images (both uploaded and extracted) in COLMAP

**Supported video formats:** mp4, mov, avi, mkv (anything ffmpeg can read)

The scene runner job name is printed by `submit_scene.sh --server`. Check it like this:

```bash
./k8s/jobs/check_job.sh <runner-job-name> ${K8S_NAMESPACE}
```

If we want to check the sub-jobs directly:

```bash
./k8s/jobs/check_job.sh colmap-sfm-${SCENE_ID}-${RUN_ID} ${K8S_NAMESPACE}
./k8s/jobs/check_job.sh train-3dgs-${SCENE_ID}-${RUN_ID} ${K8S_NAMESPACE}
```

Or do a single end-to-end verification (Jobs succeeded + log markers):

```bash
./splat/scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

`verify_run.sh` remains the public configuration and result-summary command. It composes the
direct stage-policy owner in `scripts/verify_run_stages.sh`, which evaluates all requested
markers against one immutable log snapshot per selected Job, and the read-only Job transport in
`scripts/verify_run_kubernetes.sh`. The public arguments and `VERIFY_*` environment settings
are unchanged.

Optional COLMAP log checks:

```bash
export VERIFY_COLMAP_MATCHING=exhaustive
export VERIFY_COLMAP_GPU=1
export VERIFY_COLMAP_IMAGE=<colmap-runner-image-tag>
./splat/scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

COLMAP-only verification for the P-block stack test in
[configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml](configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml):

```bash
export SCENE_CONFIG_PATH=splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml
export SCENE_CONFIG_OVERRIDE=1
export RUN_ID=$(date +%Y%m%d-%H%M%S)
export RUN_COLMAP=1
export RUN_TRAIN=0

./splat/scripts/submit_scene.sh

export VERIFY_STAGES=colmap
export VERIFY_COLMAP_MATCHING=exhaustive
export VERIFY_COLMAP_GPU=1
export VERIFY_COLMAP_IMAGE=${COLMAP_IMAGE}
export VERIFY_COLMAP_S3_DOWNLOAD=1
export VERIFY_COLMAP_LOCAL_SCRATCH=1
export VERIFY_COLMAP_S3_UPLOAD=1

./splat/scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

During the COLMAP stage, the runner now preflights every `jpg`/`jpeg`/`png` with `ffmpeg`
before feature extraction. Unreadable files are moved aside into a sibling `*_invalid/`
directory and logged to `/work/logs/invalid_images.txt` on the PVC.

To continue with training against the same COLMAP outputs, keep the same `RUN_ID` and run:

```bash
export RUN_COLMAP=0
export RUN_TRAIN=1

./splat/scripts/submit_scene.sh

export VERIFY_STAGES=train
export VERIFY_TRAIN_LOCAL_SCRATCH=1
export VERIFY_TRAIN_S3_UPLOAD=1

./splat/scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

`SCENE_CONFIG_OVERRIDE=1` is recommended when using committed scene YAMLs so a stale shell
environment does not leak older `S3_BUCKET`, image, or prefix values into the run.

The sync step defaults to JPEG-only inputs so mixed prefixes do not stage TIFFs into COLMAP or
Nerfstudio. If a source prefix needs additional file types, set `S3_SYNC_INCLUDE` to a
comma-separated glob list so the sync step downloads only the intended inputs for that run.

Long scene ids are automatically compacted for Kubernetes Job names. The runtime `SCENE_ID` and
`RUN_ID` stay unchanged for S3 paths and log metadata.

To confirm unordered + exhaustive CUDA COLMAP runs end-to-end, set:

```bash
export COLMAP_PRESET=unordered
export COLMAP_MATCHING=exhaustive
export COLMAP_GPU_COUNT=1
```

Then run the verification block above to confirm the logs show exhaustive matching, NVIDIA
device detection, and the expected COLMAP runner image tag.

---

## Validated run configurations

### P-block single-source (m3m drone, `20260318-ptest5`)

This configuration produced a successful COLMAP run on the RGB subset of a mixed DJI M3M
P-block capture, and the trainer follow-up work from the same run produced the checked-in
`splat-trainer:20260319-trainfix2` fixes. Use it as the reference validation scene for similar
single-source drone captures.

**Scene config:**
[configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml](configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml)

**COLMAP settings:**

| Setting                   | Value           |
| ------------------------- | --------------- |
| Preset                    | `unordered`     |
| Matching                  | `exhaustive`    |
| SIFT max image size       | 3200            |
| SIFT max features         | 8192            |
| SIFT max matches          | 32768           |
| Camera model              | `OPENCV`        |
| Single camera             | `false`         |
| GPU acceleration          | enabled (1 GPU) |
| Threads (SIFT + matching) | 8               |

**Training settings (Nerfstudio splatfacto):**

| Setting                   | Value                                                   |
| ------------------------- | ------------------------------------------------------- |
| Method                    | `splatfacto`                                            |
| `NS_TRAIN_ARGS`           | `--vis tensorboard --pipeline.model.stop-split-at 5000` |
| Checkpoint interval       | 5000 steps                                              |
| Max checkpoints           | 3                                                       |
| Export Gaussian splat PLY | enabled                                                 |
| Export artifacts          | enabled                                                 |

**Results:**

| Metric                | Value                           |
| --------------------- | ------------------------------- |
| Input images          | 202 JPGs                        |
| Image validation      | 202/202 passed (0 failures)     |
| Sparse model 0        | 9 registered images (subset)    |
| Sparse model 1        | 193 registered images (primary) |
| Registration coverage | 193/202 (95.5%)                 |

The trainer must select the sparse submodel with the highest registered image count (model 1 in
this case). An earlier bug selected `sparse/0` (9 images) instead of `sparse/1` (193 images).
This was fixed in `splat-trainer:20260319-trainfix2`.

**Container images used:**

- COLMAP: `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260326-colmapfix8`
- Trainer:
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260402-trainer-cache`

**Output location:**
`s3://ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260318-ptest5/`

---

## GPU compatibility smoke test

This verifies that our chosen trainer image can see a GPU and that PyTorch CUDA is functional
on the node.

Prereqs:

- We have pushed our trainer image to a registry accessible from Nautilus.

Run:

```bash
export K8S_NAMESPACE=<namespace>
export TRAIN_IMAGE=<registry>/<namespace>/splat-trainer:latest
export TRAIN_GPU_COUNT=1

./splat/scripts/test/submit_gpu_smoke.sh
```

Then:

```bash
kubectl -n <namespace> logs -f job/gpu-smoke-<run-id>
```

If the job exits non-zero, check the logs for `torch.cuda.is_available()` and `nvidia-smi`
output.

---

## Nerfstudio (splatfacto) inputs and outputs (current default)

See [workspace and dataset boundaries](ARCHITECTURE.md#workspace-and-dataset-boundaries) for
source images, COLMAP model selection, preprocessing, and dataset validation.
[Checkpoint and output design](ARCHITECTURE.md#checkpoints-and-durable-outputs) describes the
artifacts produced by training. Configure them with the controls below.

**Checkpoint saving:**

The trainer saves checkpoints periodically during training to prevent losing progress on
failures. Control this with environment variables:

- `SAVE_CHECKPOINT_INTERVAL`: Number of iterations between checkpoint saves (default: 5000, set
  to 0 to disable)
- `MAX_NUM_CHECKPOINTS`: Maximum number of checkpoints to keep (default: 3, older ones
  auto-deleted)

Checkpoints are saved to the Nerfstudio output directory and uploaded to S3 with the final
artifacts.

Example configuration:

```bash
export SAVE_CHECKPOINT_INTERVAL=5000  # Save every 5000 steps
export MAX_NUM_CHECKPOINTS=3          # Keep last 3 checkpoints
```

**Artifact exports:**

The trainer can automatically export additional artifacts beyond the default Nerfstudio outputs
(point clouds, Gaussian splat PLY, rendered videos). Control this with environment variables:

- `EXPORT_ARTIFACTS`: Set to `1` to enable automatic exports after training (default: 1)
- `EXPORT_POINT_CLOUD`: Export point cloud after training (default: 1 when exports enabled)
- `EXPORT_GAUSSIAN_SPLAT`: Export Gaussian splat PLY for splatfacto (default: 1 when exports
  enabled)
- `EXPORT_VIDEO`: Export rendered video (default: 0, requires camera path configuration)

Example configuration:

```bash
export EXPORT_ARTIFACTS=1              # Enable automatic exports
export EXPORT_POINT_CLOUD=1            # Export point cloud
export EXPORT_GAUSSIAN_SPLAT=1         # Export Gaussian splat PLY
export EXPORT_VIDEO=1                  # Export rendered video
export EXPORT_VIDEO_ARGS="--camera-path-filename path/to/camera_path.json"  # Custom camera path
```

Exported artifacts are saved to `/work/out/exports/` and uploaded to S3 with other outputs.

When `UPLOAD_S3=1`, exports are uploaded under the `exports/` sub-prefix:
`s3://$S3_BUCKET/$S3_PREFIX_OUT/exports/`

For S3 uploads, the training container syncs the output directory to
`s3://$S3_BUCKET/$S3_PREFIX_OUT` when `UPLOAD_S3=1`.

Use the [checkpoint publication contract](CHECKPOINT_PUBLICATION.md) when a retained run has no
documented destination. Keep its source files until full readback and private access checks
pass.

Validation (2026-01-21): H4 sample exports under `~/mnt/ihv-cenic/BLOCKS/H4/2026-1-7/splat/`
include `exports/splat.ply` files with standard Nerfstudio PLY headers (`binary_little_endian`,
`end_header`). No block-specific fixes were required based on header inspection. Open in our
preferred viewer (Meshlab/CloudCompare) to confirm full rendering.

If we want uploads to run as a separate CPU Job (instead of inside the GPU training pod), set
`SUBMIT_UPLOAD_JOB=1` when calling `./splat/scripts/submit_scene.sh`. This defaults the
training job to `UPLOAD_S3=0` and runs `upload-<scene>-<run>` after training.

---

## Build and publish images

Use `./splat/images/build_images_in_k8s.sh` for Splat image releases. It is the maintained
cluster-only path: Kaniko builds each image and pushes it with the namespace registry Secret.
No GitHub image workflow may be added.

---

## Helm (future work)

Helm packaging for Argo workflows is parked under splat/\_wip. It is intentionally out of the
main stack until we revisit it.

---

Node affinity (optional)

We can optionally configure node affinity to schedule jobs on specific node types. This is
useful for:

- COLMAP jobs: targeting high-memory nodes or nodes with fast local storage
- Trainer jobs: targeting specific GPU types or avoiding shared GPU pools

Configure via environment variables in [scripts/scene_env.sh](scripts/scene_env.sh):

```bash
# COLMAP job node selector (example: high-memory nodes)
export COLMAP_NODE_SELECTOR="node.kubernetes.io/instance-type=highmem"

# Trainer job node selector (example: specific GPU type)
export TRAIN_NODE_SELECTOR="nvidia.com/gpu.product=Tesla-V100"
```

Common node selector labels in Nautilus:

- `nvidia.com/gpu.product=<GPU-MODEL>` - GPU type (e.g., Tesla-V100, A100-SXM4-40GB)
- `node.kubernetes.io/instance-type=<TYPE>` - Instance type
- `topology.kubernetes.io/region=<REGION>` - Geographic region

Leave these empty (default) to let Kubernetes schedule pods anywhere.

The trainer also has a GPU memory need. `TRAIN_GPU_MEMORY_MIB` in the scene profile sets it in
MiB, and the scene node policy turns it into the train-stage selector
`nvidia.com/gpu.memory Gt <need - 1>`. The default of 12000 in
[scene defaults](configs/scene_defaults.yaml) comes from the v7 peak of 8,941 MiB with
headroom. Set 0 to remove the selector.

**Note:** On Nautilus with CephFS storage, node locality typically does not improve I/O
performance since CephFS is accessible cluster-wide. Node selectors are most useful for
targeting specific hardware (GPU types, high-memory nodes).

The scene submission path now performs a fast GPU preflight before launching COLMAP or training
jobs. It checks `nvidia-smi` plus a CUDA runtime init call, and retries the preflight on a
different node up to `GPU_PREFLIGHT_MAX_ATTEMPTS` times (default: `3`). Each attempt has
`GPU_PREFLIGHT_DEADLINE_SECONDS` (default: `900`) for the image pull and the checks after its
Pod starts on a node, because a cold pull of the 9.8 GB trainer image takes about 445 seconds.
The attempt has `GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS` (default: `1800`) more to wait for a
GPU, so time in the queue does not shorten the pull. A failed attempt prints the Pod events,
which show a wait for a GPU or an image pull. Set `GPU_PREFLIGHT_ENABLED=0` to skip the check
when we know the node pool is already compatible. `scripts/scene_gpu_preflight_manifest.sh`
directly owns placement and Job YAML, including valid separation of multiple selectors, pull
secrets, and retry affinity. `scripts/scene_gpu_preflight_execution.sh` owns Kubernetes
diagnostics, combined status polling, cleanup, and failed-node avoidance.

---

Resource sizing (starting point)

Current job template defaults (validated with ptest5):

COLMAP Job (CPU + optional GPU): • CPU: 8 request / 9.6 limit • RAM: 32 Gi request / ~38.4 Gi
limit • Ephemeral storage: 200 Gi • GPU: 1 (for SIFT/matching acceleration via
`COLMAP_GPU_COUNT`)

Training Job (GPU): • GPU: 1 • CPU: 8 request / 9.6 limit • RAM: 48 Gi request / ~57.6 Gi limit
• Ephemeral storage: 200 Gi

Tune based on: • image count / resolution • matching strategy (sequential vs exhaustive) •
trainer memory footprint

---

Performance tuning checklist

COLMAP • Use sequential matching for video-like frames • Consider downscaling for SfM
(`COLMAP_DOWNSCALE_MAX_DIM=1600`) • Keep database + images on PVC (avoid streaming directly
from object storage) • Prefer fast local scratch when available (node-local ephemeral + PVC for
persist)

Training • Stage data on the PVC before training starts • Enable mixed precision if supported
by our trainer • Save checkpoints periodically (configured via `SAVE_CHECKPOINT_INTERVAL` and
`MAX_NUM_CHECKPOINTS`) • Consider disabling checkpoint saving for very short training runs to
save storage

Profiling: both containers append simple timing data to `/work/logs/timing.log` (S3 download/
upload, COLMAP phases, Nerfstudio phases).

---

Common issues

COLMAP GPU OpenGL context failure (e.g., `Check failed: context_.create()`)

- Use a COLMAP runner image that includes EGL/GL libraries and headless OpenGL envs.
- This repo updated `colmap-runner` Dockerfile installs EGL/GL deps and sets:
  `QT_QPA_PLATFORM=offscreen` and `QT_OPENGL=egl`.
- If the cluster GPU stack still lacks headless GL support, disable GPU SIFT in the preset
  (`sift_use_gpu: false`, `match_use_gpu: false`).

COLMAP OOMKilled (feature extraction / matching / mapping)

- Try downscaling inputs for SfM: `COLMAP_DOWNSCALE_MAX_DIM=1600` (or lower).
- Prefer sequential matching when images are time-ordered (smaller DB than exhaustive).
- Increase pod memory limits (and/or lower thread counts via the COLMAP preset).

COLMAP logs `Failed to read image file format`

- The runner now performs a preflight decode of every `jpg`/`jpeg`/`png` with `ffmpeg` before
  COLMAP starts.
- Unreadable files are moved aside into a sibling `*_invalid/` directory and logged to
  `/work/logs/invalid_images.txt` instead of failing later inside COLMAP.
- Recent validation against the P-block prefix found `0` `ffmpeg` decode failures across all
  `202` JPGs inside the container.
- Reduced `colmap feature_extractor` runs also succeeded on the `9` `1920x1080` JPGs and on a
  `9`-image `5280x3956` control subset, so that lower-resolution tail is not the root cause by
  itself.

Training job stuck Pending (no GPU)

- Confirm our Job requests a GPU (`nvidia.com/gpu: 1`) and our namespace can schedule GPUs.
- Use `TRAIN_NODE_SELECTOR` to target a specific GPU type if needed.
- A `TRAIN_GPU_MEMORY_MIB` need above every free GPU keeps the Job Pending. Lower the need in
  the scene profile, or set 0 to remove it.

Bad matches / poor reconstruction

- For unordered photos, try `COLMAP_MATCHING=exhaustive`.
- For video frames, prefer sequential matching and consider reducing frame rate (fewer
  near-duplicates).
- Verify camera model and `single_camera` preset settings match our capture.

Slow S3 I/O

- Prefer the in-cluster RGW endpoint via the Secret
  (`S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook`).
- Stage images to the PVC once (avoid repeatedly re-downloading on retries).
- Use checkpoint uploads sparingly on slow links (increase `*_S3_CHECKPOINT_EVERY_SECONDS`).

Transient S3 upload/download failures

- The pipeline wraps `aws s3 sync` with exponential-backoff retries.
- Tune with `AWS_RETRY_MAX_ATTEMPTS` and `AWS_RETRY_INITIAL_DELAY_SECONDS` if needed.

Image pull fails with `insufficient_scope` or `ImagePullBackOff`

- Confirm `IMAGE_PULL_SECRET_NAME` points at a `kubernetes.io/dockerconfigjson` secret that can
  pull from the exact GitLab project path, not just authenticate to the registry host.
- If we see `pull access denied` for `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/...`, make
  sure the repo-specific `gitlab-registry-push` secret is installed in the namespace and the
  project path exists.
- Successful host-level auth alone is not enough. The registry can still return
  `insufficient_scope` for a project-level permission mismatch.

---

Debugging / operations

Get logs:

```bash
kubectl logs job/colmap-sfm-${SCENE_ID} -c colmap
kubectl logs job/train-3dgs-${SCENE_ID} -c train
```

When the trainer fails, it now prints the failing phase and the tails of the recent logs from
`/work/logs` (or `${WORK_DIR:-/work}/logs` if we override the working directory), so start with
the `ns-process-data.log` and `train.log` files before reopening the pod.

Inspect outputs by launching a short-lived debug job that mounts the PVC (avoid long-running
sleep loops).

Common failure points: • insufficient RAM during COLMAP mapping • slow I/O from object storage
(stage to the PVC first) • wrong GPU resource request or no GPU nodes available • path
mismatches between conversion output and trainer input

---

Security notes • Keep S3 keys in Kubernetes Secrets. Never bake into images. • Prefer
least-privilege bucket access if possible (separate read-only for inputs vs write for outputs).

⸻

## Configuration ownership

Exported values take precedence over build and standalone profiles. Scene submission keeps
`SCENE_CONFIG_OVERRIDE=1` for an explicit scene profile. Set it to `0` when exports must win. A
selected configuration file must exist.

| Surface                             | Selected profile                | Shared defaults                                               |
| ----------------------------------- | ------------------------------- | ------------------------------------------------------------- |
| COLMAP archive and archive uploader | `BUILD_CONTEXT_CONFIG_PATH`     | `configs/build_context.yaml`                                  |
| Native image builds                 | `SPLAT_IMAGE_BUILD_CONFIG_PATH` | `configs/image_build.yaml`                                    |
| Scene submission and verification   | `SCENE_CONFIG_PATH`             | `configs/scene_defaults.yaml`, `configs/scene_resources.yaml` |
| Standalone trainer and viewer       | `SPLAT_STANDALONE_CONFIG_PATH`  | `configs/standalone.yaml`, `configs/viewer.yaml`              |
| Local viewer exposure               | `SPLAT_STANDALONE_CONFIG_PATH`  | `configs/viewer_exposure.yaml`                                |
| Local image uploads                 | `STORAGE_CONFIG_PATH`           | `configs/storage.yaml`                                        |

`prepare_colmap_buildctx.sh` accepts `BUILD_CONTEXT_SOURCE_ROOT`, `CTX_ROOT`, and
`ARCHIVE_PATH`. It stages a complete context in a new child directory. It preserves other files
in `CTX_ROOT` and replaces the selected archive only after preparation succeeds. Local and
native preparation use `scripts/stage_colmap_context.sh`. The archive includes the frame
extractor's Python helpers.

Native builds accept `COLMAP_CONTEXT_SUBPATH`, `COLMAP_DOCKERFILE`,
`IMAGE_BUILD_BACKOFF_LIMIT`, `IMAGE_BUILD_DEADLINE_SECONDS`, and `IMAGE_BUILD_PULL_POLICY`. An
explicit Git ref must resolve. When both trainer stages run, the base build must complete
before the final layer starts. `WAIT_FOR_COMPLETION=0` skips the final completion wait.

Local and server scene submission use the same child Job templates. The server runner receives
encoded manifests and honors `RUN_COLMAP` and `RUN_TRAIN`. Local submission waits for COLMAP
before it starts training, including when `WAIT_FOR_JOBS=0`. Render-only mode supports both
submission modes and does not synchronize Secrets or apply resources.

Scene profiles accept `SCENE_WORK_DIR`, `SCENE_SCRATCH_DIR`, `COLMAP_CONFIGMAP_NAME`,
`COLMAP_CONFIG_KEY`, `PVC_STORAGE_CLASS`, `PVC_ACCESS_MODE`, `PVC_STORAGE_SIZE`,
`SCENE_RUNNER_SERVICE_ACCOUNT`, `SCENE_JOB_BACKOFF_LIMIT`, `SCENE_IMAGE_PULL_POLICY`, and
`ARTIFACT_UPLOAD_IMAGE`. Set `COLMAP_CONFIG_SOURCE` to publish a selected config file into the
configured ConfigMap. Otherwise, that ConfigMap must already exist. Scratch volume sizes use
the stage's configured ephemeral storage quantity.

Set `PVC_SUB_PATH` to mount one folder of the claim at `SCENE_WORK_DIR` in the COLMAP, trainer,
and upload Jobs. Use it to keep a run in an isolated folder of a shared claim, because the
stages write fixed paths such as `input/images` below the work directory. Local submission
creates the claim from `configs/pvc.yaml` only when the claim does not exist. It never applies
that template to an existing claim. Server submission requires an existing claim.

Local uploads accept `LOCAL_UPLOAD_INCLUDE`, `LOCAL_UPLOAD_EXCLUDE`,
`LOCAL_UPLOAD_MULTIPART_THRESHOLD`, and `LOCAL_UPLOAD_MULTIPART_CHUNKSIZE`. Filter values are
comma-separated glob patterns. The defaults retain JPEG uploads and exclude `.DS_Store`.

Native publication and real training qualification remain in [the Splat tracker](TODO.md).
