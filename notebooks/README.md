# Notebook guide

**[Open JupyterHub](https://ihv-cenic.nrp-nautilus.io/)** ·
[Sign-in and notebook setup](#accessing-the-shared-jupyterhub). Use an approved institutional
CILogon account.

The repository-level `notebooks/` directory is the canonical home for interactive analysis and
one-off data exploration.

## Contents

- [`workflows/`](workflows/): the profile workflow notebooks. Two of them are:
  - `s3_ihv_cenic_workflow.ipynb`: exploratory workflow for browsing and processing data in the
    `ihv-cenic` Ceph S3 bucket.
  - `nerfstudio_standalone_workflow.ipynb`: JupyterHub workflow for the standalone Nerfstudio
    Kubernetes Job. It submits, monitors, and inspects that Job with the same checked-in
    scripts and image references as the operator shell flow.

  The YOLO and SAM3 notebooks are in the sections below.

- [`sensor-notebooks/`](sensor-notebooks/README.md): the sensor export and per-device InfluxDB
  notebooks.
- `images/`: the Dockerfiles, requirements, and image source lists of the Nerfstudio, SAM3,
  YOLO, and sensor profile images.
- `k8s/`: the Helm values in `config.yaml`, the image check Pods, the hub and proxy restart
  Jobs, and the failure log checks.
- `scripts/`: `deploy_jupyterhub.sh` and `prepare_jupyterhub_chart.py`, which deploy the hub.
- `hub_chart_scripts/`: unchanged copies of two files of the JupyterHub Helm chart 4.4.1. See
  its `NOTICE`.
- `generators/`: `vineyard_semantic_dataset.py`, which the YOLO image carries to check the
  grouped PNG masks of the vineyard semantic dataset.
- `diagnostics/`: one-off checks of the sensor export on the hub.
- [`pvc_stage/`](pvc_stage/README.md): the sample file of the S3 and PVC copy examples.
- `.env.notebook`: local-only environment file for notebook credentials and endpoint settings.
  Keep it untracked and locked down with `chmod 600`.

The standalone Nerfstudio notebook intentionally drives the checked-in Kubernetes job instead
of building a separate notebook-only training path. That keeps notebook development aligned
with `splat/scripts/submit_nerfstudio_job.sh`, `splat/scripts/run_nerfstudio_standalone.sh`,
and the official `ghcr.io/nerfstudio-project/nerfstudio:1.1.5` runtime used by the cluster job.
The notebook image also includes `git` and `kubectl`. We can therefore clone the repo inside
the notebook container and submit jobs from JupyterHub without extra image surgery.

Edit the tracked Nerfstudio notebook directly, as with the other workflow notebooks.
`tests/notebooks/workflows/test_jupyterhub_profile_workflows.py` checks its section order, its
cell IDs, and that each code cell is valid Python.

A live pod can still run an older image without `kubectl`. The submit helpers then bootstrap a
local copy into `${XDG_CACHE_HOME:-$HOME/.cache}/ihv/bin` before they talk to the cluster.

Notebook users do not receive a production Kubernetes service-account token or permission to
read Secrets or submit arbitrary Jobs. The Nerfstudio profile retains its service-account name
with token mounting disabled and no namespace permissions. Its direct Job submission helper
therefore fails its permission preflight. Use a launcher that we control or a separate research
namespace for that work. Do not restore the former broad Role.

See [ADMIN.md](ADMIN.md) for the operator policy and credential initialization. The retained
[k8s/rbac/nerfstudio-notebook-access.yaml](../k8s/rbac/nerfstudio-notebook-access.yaml) revokes
the former notebook permissions when applied.

The wrapper also force-enables `jupyter_server_terminals` so the JupyterLab Terminal launcher
remains available. The notebook still prefers a mounted checkout. It honors
`NOTEBOOK_REPO_ROOT` when the checkout sits somewhere unusual.

## Accessing the shared JupyterHub

The shared `ihv-cenic` JupyterHub is the fastest way to get a browser-based notebook running on
the Nautilus cluster.

We initialize CILogon and Hub credentials through [ADMIN.md](ADMIN.md). Users need only their
institutional sign-in:

1. Open <https://ihv-cenic.nrp-nautilus.io/> in our browser.
1. Click the CILogon sign-in button.
1. Choose our institution from the configured identity providers: Sonoma State University,
   University of California, San Diego, or University of California, Riverside.
1. Complete our campus login flow with an identity that resolves to a `sonoma.edu`, `ucsd.edu`,
   or `ucr.edu` email address.
1. After authentication, JupyterHub sends us to JupyterLab by default.
1. Select the notebook image/profile we want if the spawner presents profile choices.

The current hub exposes these notebook profiles from [config.yaml](k8s/config.yaml). The Server
Options page groups the IHV-maintained images separately from the default NRP images:

IHV containers:

- Sensor Data
- YOLO
- SAM3
- Nerfstudio

NRP default containers:

- Scipy
- R
- Julia
- Tensorflow
- Pytorch
- Datascience (scipy, Julia, R)
- Pyspark
- All Spark
- B-Data python scipy
- B-Data Julia
- B-Data R
- B-Data R tidyverse
- B-Data R verse
- B-Data R geospatial
- B-Data R qgisprocess

The Scipy, R, Julia, Tensorflow, Pytorch, Datascience, Pyspark, and All Spark profiles use the
Jupyter Docker Stacks snapshot of December 7, 2026. That snapshot runs Python 3.14. Python
finds packages from `pip install --user` only in the folder of its own version. Thus we must
install such packages again after a Python version change.

The Sensor Data profile includes the public sensor export notebook, its shared modules, and all
export dependencies. It uses a CPU image. On every launch it copies
`sensor-notebooks/influx-sensor-export.ipynb` into our persistent home as
`sensor-data-export.ipynb`. This file always contains the current release. Save custom notebook
edits under another filename if we want to retain them across launches. Existing exports are
preserved. Open the notebook in JupyterLab and run its cells. Startup repairs checkpoint access
through a writable copy, retaining the original directory as a timestamped backup. It also
repairs unwritable files inside writable directories. Accessible checkpoints are copied.
Inaccessible files and directories remain intact only in the original backup. Startup reports
that backup path. It does not require elevated privileges. CSV, JSON, and Excel files go into a
new directory under `~/sensor-exports`. Sensor reads need no private credentials beyond the
normal Hub sign-in. New JupyterHub homes request 20 GiB for large exports in all profiles.
Existing home volumes retain their capacity until expanded. The September 16 rollout also
requested 20 GiB for all three existing JupyterHub home volumes. Stopped servers complete
filesystem expansion when they next start.

The [command-line sensor exporter](../sensors/sensor-exports/README.md) lists measurements and
columns and exports readings by date, block, and sensor type.

The default export uses the sanitized anonymous API. Each row contains time, a stable sensor
alias, an approved measurement name, and a numeric value. Add `include_metadata=True` to the
export cell's `load_public_readings` call for eleven approved device identity, description and
location fields. This applies across all inventory devices and supported measurements. Missing
values, unmatched devices and PurpleAir inventory metadata remain null. The HTTP API uses
`include_metadata=true`. Arbitrary series tags, radio metadata and raw packets remain excluded.
Add `include_depth=True` for `depth_cm`, the installed probe depth at the time of each reading.
Readings without a probe get null.

Select measurements and a window of at most 31 days. The client follows pagination with fixed
time boundaries and writes after loading the full selection. Use a shorter window for large
datasets. Default four-column CSV exports also work with the offline analysis notebook, which
preserves aliases without inferring device names or blocks.

Named-device notebooks and the separate private export notebook require a personal read token.
The old shared raw notebook token is inactive. See the
[sensor notebook guide](sensor-notebooks/README.md) for public and authenticated workflows.

Build its image through the shared cluster builder:

```bash
FIELD_CAPTURE_COMPONENT=sensor-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

Set the Sensor Data profile's `image_spec` in `config.yaml` to the returned immutable digest.
Use the Hub upgrade command below, then start the Sensor Data profile. The image source is
`Dockerfile.sensor-jupyterhub`; `sensor-image-sources.list` lists its public payload. It
installs [sensor-jupyterhub-requirements.txt](images/sensor-jupyterhub-requirements.txt). The
version of `influxdb-client` comes from
[influxdb.txt](../dev/install/constraints/influxdb.txt), which the InfluxDB runtime image also
installs. The notebook remains generated by
`sensors.influxdb.notebook_generation.generate_sensor_notebooks`.

Before the Hub upgrade, we can check a new Sensor Data image with the Pod of
`notebooks/k8s/check-sensor-jupyterhub-env/`. First run
`python3 -m dev.tools.image_pins update NEW` and commit, so the Pod and the profile name the
same digest. The Pod runs the home step of the start script in a new home. Then it runs the
export notebook for one day of public readings in CSV, JSON, and Excel. Last, it runs the
analysis notebook on that CSV. The log ends with `sensor check PASS`. The Pod sends no message
and needs no private credential:

```bash
kubectl -n ihv-cenic delete pod sensor-jh-env-check --ignore-not-found
python3 -m k8s.dev.apply_committed apply notebooks/k8s/check-sensor-jupyterhub-env
kubectl -n ihv-cenic wait pod/sensor-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/sensor-jh-env-check
```

The Nerfstudio profile uses a thin wrapper image built on top of the official
`ghcr.io/nerfstudio-project/nerfstudio:1.1.5` image. The wrapper adds the Hub launcher once and
then starts the Jupyter single-user server. The profile can therefore run Nerfstudio inside
JupyterHub without per-spawn package installs.

The YOLO profile uses the immutable `yolo-jupyterhub` digest recorded in
[config.yaml](k8s/config.yaml), built from
[Dockerfile.yolo-jupyterhub](images/Dockerfile.yolo-jupyterhub). It starts from the CUDA 13
notebook snapshot dated December 7, 2026 (`cuda13-2026-12-07`). It inherits the Jupyter and
PyTorch stack of that snapshot. It adds Ultralytics and the CVAT and export helper libraries
from [yolo-jupyterhub-requirements.txt](images/yolo-jupyterhub-requirements.txt). The versions
of Ultralytics and OpenCV come from [yolo.txt](../dev/install/constraints/yolo.txt), which the
YOLO26 CVAT shim also installs, so the shim serves our models with the packages that trained
them. The image requests one GPU and inherits the public data mounts described below. Private
CVAT server storage, server keys, task files, and recovery directories are not mounted into
notebooks. Export an authorized CVAT dataset through CVAT and upload it into your own home
directory. YOLO defaults to `/home/jovyan/datasets/cvat/yolo-dataset/data.yaml`. SAM3 uses
personal model files under `/home/jovyan/models/sam3`; gated downloads require your personal
provider account. No shared provider-token volume is mounted. Both profiles require West
placement and GPU compute capability 7.5 or higher, as supported by their current PyTorch
images.

The image mounts the four maintained YOLO notebooks and their shared semantic-dataset validator
read-only at `/home/jovyan/ihv-notebooks`. They appear in the JupyterLab file browser
immediately after a YOLO server starts. The shared image builder stages their repository
sources from [yolo-image-sources.list](images/yolo-image-sources.list), together with the
tracked Dockerfile. Copy one into our home directory before making personal edits.

The tracked workflow notebook is
[yolo_training_inference_workflow.ipynb](workflows/yolo_training_inference_workflow.ipynb).
Spawn the YOLO profile before opening it so the expected packages and mounts are already
available.

Two additional YOLO references cover common browser-notebook flows:

- [yolov8_custom_object_detection_workflow.ipynb](workflows/yolov8_custom_object_detection_workflow.ipynb)
  handles CVAT-exported custom datasets.
- [ultralytics_yolov8_quickstart_workflow.ipynb](workflows/ultralytics_yolov8_quickstart_workflow.ipynb)
  gives a quick import/model/predict smoke path.

Both default to dry-run behavior until their environment flags point at real data.

For vineyard scene parsing, use
[yolo26_vineyard_semantic_workflow.ipynb](workflows/yolo26_vineyard_semantic_workflow.ipynb).
It fixes the semantic class IDs to background, canopy, ground/soil, sky/road, and trellis-row.
It validates lossless PNG/TIFF masks and block/date-disjoint review groups. It keeps training
and prediction disabled until we set their explicit environment flags. Its semantic predictions
are candidate regions for manual instance review, never direct per-vine or per-cluster labels.

The SAM3 profile uses the immutable `sam3-jupyterhub` digest recorded in
[config.yaml](k8s/config.yaml), built from
[Dockerfile.sam3-jupyterhub](images/Dockerfile.sam3-jupyterhub). It starts from the CUDA 13
notebook snapshot dated December 7, 2026 (`cuda13-2026-12-07`), the base of the YOLO profile.
It inherits the Jupyter and PyTorch stack of that snapshot. It installs
[sam3-jupyterhub-requirements.txt](images/sam3-jupyterhub-requirements.txt). The versions of
Transformers, Hugging Face Hub, Accelerate, safetensors, NumPy, and Pillow come from
[sam3.txt](../dev/install/constraints/sam3.txt), which the SAM3 CVAT shim also installs. It
requests one GPU and inherits only the public IHV data subpaths. It does not mount our
`huggingface-token` Secret. Use personal model files or your own provider token for gated
`facebook/sam3` access.

The tracked workflow notebook is
[sam3_training_inference_workflow.ipynb](workflows/sam3_training_inference_workflow.ipynb).
Spawn the SAM3 profile before we open it. The kernel then has the Hugging Face
AutoModel/AutoProcessor path and mounted data roots. Set `HF_TOKEN_FILE` only for a token in
your private home if needed, or use the provider's personal authentication cache.

Build and publish each wrapper image through the shared cluster builder, which prints its
immutable digest. Update [config.yaml](k8s/config.yaml) plus the matching check Pod before we
enable the profile in production. The `expected_versions` of a check Pod describe the image at
its digest, and a test compares them with the requirements and constraints files. Use the same
path to recover from a registry-side blob corruption. That corruption shows as the
`unexpected commit digest` or `ImagePullBackOff` error when K8s nodes cannot pull a
partially-pushed layer.

The wrapper pins the latest upstream Nerfstudio release, v1.1.5. Its published CUDA image
currently owns the profile Python 3.10 runtime. On top of that upstream compatibility boundary,
the wrapper installs `pip 26.3.1`, `JupyterHub 5.5.1`, `Jupyter Server Terminals 0.5.4`,
`JupyterLab 4.6.7`, `Notebook 7.6.6`, `Jupyter Server 2.21.3`, `JupyterLab Server 2.29.0`, and
`Jupyter Builder 1.3.0`. These are the newest releases for the Python 3.10 of the Nerfstudio
image. The image build runs `pip check`. A stale transitive package therefore cannot reach a
production profile merely because the notebook server starts.

```bash
FIELD_CAPTURE_COMPONENT=nerfstudio-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

The Nerfstudio build turns off the newer Kaniko RUN snapshotter. That snapshotter drops the
removals that replace base-image package metadata, so stale `dist-info` would reach the image.

Kaniko pushes the image itself and retries a failed push three times. The builder exits with an
error when the Job or the push fails.

Build and publish the YOLO wrapper image the same way:

```bash
FIELD_CAPTURE_COMPONENT=yolo-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

Validate the published YOLO image and the mounted PVC paths with:

```bash
kubectl -n ihv-cenic delete pod yolo-jh-env-check --ignore-not-found
python3 -m k8s.dev.apply_committed apply notebooks/k8s/check-yolo-jupyterhub-env
kubectl -n ihv-cenic wait pod/yolo-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/yolo-jh-env-check
```

After publication, update the YOLO digest in [config.yaml](k8s/config.yaml) and the
environment-check Pod. Change only that image in current live Hub values, then apply those
values before respawning a YOLO server. The new server shows `ihv-notebooks/` in its JupyterLab
root. Full authenticated startup and restart acceptance remain open until CVAT backend
recovery.

Build and publish the SAM3 wrapper image the same way:

```bash
FIELD_CAPTURE_COMPONENT=sam3-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

We can validate the published SAM3 image and private mirror paths with this isolated check.
Before running it, provision a newly scoped operator read credential in the named
`huggingface-token` Secret. The former shared write token is revoked and must not be restored.
Without that Secret, the check runs all image and mount checks, then stops at its last step,
the token file. The check Pod has operator-only credentials and PVCs; it is not an ordinary
notebook profile. Remove the check Pod after use:

```bash
kubectl -n ihv-cenic delete pod sam3-jh-env-check --ignore-not-found
python3 -m k8s.dev.apply_committed apply notebooks/k8s/check-sam3-jupyterhub-env
kubectl -n ihv-cenic wait pod/sam3-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/sam3-jh-env-check
```

If we want to validate the published image before restarting a notebook server, apply
`notebooks/k8s/check-nerfstudio-jupyterhub-env/` with
`python3 -m k8s.dev.apply_committed apply notebooks/k8s/check-nerfstudio-jupyterhub-env`. The
Pod prints the key Jupyter package versions. It confirms `jupyterhub-singleuser` is present on
`PATH`. It checks that the `jupyterhub.singleuser` module imports successfully in the built
image.

If login fails, first make sure we selected the right institution in CILogon. The hub is not
open to arbitrary IdPs. It currently admits only the Sonoma, UCSD, and UC Riverside EntityIDs.
The CILogonOAuthenticator `idps` setting in [config.yaml](k8s/config.yaml) configures them. The
accompanying `Authenticator.any_allow_config` acknowledgement tells JupyterHub that this
authenticator-specific domain policy is the intentional allow rule. If CILogon reports
`Unrecognized scope`, compare the `scope` list in [config.yaml](k8s/config.yaml) with the
scopes of the CILogon client registration.

## JupyterHub operations

The shared hub keeps its Helm values in [config.yaml](k8s/config.yaml). From the repository
root, apply changes with:

```bash
notebooks/scripts/deploy_jupyterhub.sh
```

The deploy loads the chart's two Python files from the pinned operations image. It checks the
files against the pinned chart before the upgrade. The `hub` ConfigMap holds only settings,
because the deploy removes the two files from the chart's ConfigMap template.
`JUPYTERHUB_SCRIPTS_IMAGE` can select a different published digest.

After an upgrade, confirm the hub rollout with:

```bash
kubectl -n ihv-cenic rollout status deployment/hub --timeout=120s
```

The chart 4.5.0 image of JupyterHub 5.5.5 still contains a pre-fix integer version. That
version sits in its server-action event schema. The
`hub.extraFiles.jupyterhub-server-actions-schema` entry overlays a schema with the string
version from upstream commit `2a41d2f77bda`. The `jupyter-events` package then starts without
coercion warnings. Remove that overlay when a stable chart image ships the upstream fix.

Keep `notebooks/k8s/jhub-hub-restart.yaml` applied and unsuspended so the singleton Hub stays
on the namespace-wide `<72h` freshness cadence. The CronJob no longer issues a bare
`kubectl rollout restart`. It scales `deployment/hub` to 0 and waits for the old Hub pod to
disappear. It gives the `hub-db-dir` ReadWriteOnce attachment a detach grace period. It then
scales back to 1 and waits for rollout completion. That avoids the cross-node
`FailedAttachVolume` race that hit the earlier unattended restart while still keeping the Hub
refreshed on schedule.

The module `k8s.nodes.scale_restart_with_current_exclusions` of the failure runtime image does
the restart, so the manifest holds only its arguments. Its scale to 1 sets the hostname lists
of the published registry in the same patch, and that patch fails with the whole API error when
another writer changed the Deployment after the read. Its namespace Role allows the failure
collector to list ReplicaSets and read Pod logs. Keep these read permissions when updating the
restart manifest so a failed restart can retain its diagnostic bundle.

To configure the shared transition and diagnostic path, create
`notebooks/k8s/jhub-hub-restart-email.secret.yaml` from
`notebooks/k8s/jhub-hub-restart-email.secret.yaml.example` and apply it in `ihv-cenic`. When
that Secret is present, wrapper-based scheduled Jobs retain their S3 diagnostics and transition
state. The checked-in migration setting suppresses their direct SMTP notifications because
Prometheus owns scheduled-run failure and recovery alerts. If the Secret is absent, the wrapped
Jobs still run normally but log that SMTP alerting is not configured.

### Shared IHV data volume

Notebook Pods mount only the public `IHV` and `IHV_UPLOAD/_unsorted` subdirectories from
`ihv-data-cephfs-west-v1`. They appear at `/home/shared/ihv-data/IHV` and
`/home/shared/ihv-data/IHV_UPLOAD/_unsorted`. Both mounts are read-only. The PVC root, `_cvat`,
recovery directories, and the CVAT backend claim are excluded. Keep these two input paths
consistent with the explicitly public S3 prefixes. A public directory must not contain
credentials or private account data.

`NOTEBOOK_DATA_ROOT` remains `/home/shared/ihv-data`. Write outputs into your home directory or
another authorized destination. The backup flow copies public unsorted intake from the backup
Mac through S3 to the corresponding CephFS subdirectory. Other intake paths are not mounted
into ordinary notebook Pods.

The JupyterHub `proxy` Deployment is the configurable-http-proxy front door for the shared hub.
To refresh it automatically on the same operational cadence as the MCP/Qdrant restart jobs,
apply [k8s/jhub-proxy-restart.yaml](k8s/jhub-proxy-restart.yaml) in `ihv-cenic`. It rolls
`deployment/proxy` nightly at 02:00 UTC. The proxy prefers West nodes inside North America and
avoids the `core-services` excluded nodes, like the map frontend. The hub requires West nodes,
because its database claim is West RBD, and it avoids the same excluded nodes.

## Prepare a YOLO export

The shared data mounts only permit reads. Extract personal CVAT exports into the writable
notebook home. Keep shared data as input. CVAT backend recovery and full YOLO/SAM3 profile
acceptance remain open in the
[migration record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-primary-file-migration.md).

1. Export a dataset in the
   [CVAT Ultralytics YOLO format](https://docs.cvat.ai/docs/dataset_management/formats/format-yolo-ultralytics/).
   Include the images. Choose detection or segmentation to match the model task.
2. Upload the ZIP archive to our JupyterLab home as `cvat-yolo-export.zip`.
3. Run the first notebook configuration cell.
4. Run this cell before **Locate a YOLO Dataset**:

```python
from pathlib import Path
from zipfile import ZipFile

import yaml

dataset_root = Path.home() / "datasets" / "cvat-yolo-export"
dataset_root.mkdir(parents=True, exist_ok=True)
with ZipFile(Path.home() / "cvat-yolo-export.zip") as archive:
    archive.extractall(dataset_root)

DATASET_YAML = dataset_root / "data.yaml"
dataset_config = yaml.safe_load(DATASET_YAML.read_text())
dataset_config["path"] = str(dataset_root)
for split in ("train", "val", "test"):
    source = dataset_config.get(split)
    if isinstance(source, str) and source.endswith(".txt"):
        image_list = dataset_root / source
        images = [
            str((dataset_root / line.strip()).resolve())
            for line in image_list.read_text().splitlines()
            if line.strip()
        ]
        image_list.write_text("\n".join(images) + "\n")
DATASET_YAML.write_text(yaml.safe_dump(dataset_config, sort_keys=False))
print("Using home dataset:", DATASET_YAML)
```

The cell sets `DATASET_YAML` in the current kernel. It makes the copied dataset root and image
list entries absolute.

CVAT exports use image lists. The
[pinned Ultralytics reader](https://github.com/ultralytics/ultralytics/blob/v8.4.229/ultralytics/data/base.py#L244-L248)
leaves plain relative entries dependent on the working directory.

The cell does not depend on a terminal export reaching an existing kernel. Run it again if we
rerun the configuration cell. Check the image paths and training and validation subsets before
training.

The default `YOLO_DATASET_YAML` points to the personal home dataset at
`/home/jovyan/datasets/cvat/yolo-dataset/data.yaml`. Extract authorized exports there, or
select another path in your home directory.

## Python dependencies

Install the notebook packages into our active environment before opening the notebook:

```bash
pip install boto3 python-dotenv pandas
```

To use the repository virtual environment instead, run:

```bash
./.venv/bin/python -m pip install boto3 python-dotenv pandas
```

## Local notebook environment

Create or update `notebooks/.env.notebook` with our S3 settings:

```env
S3_BUCKET=ihv-cenic
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
AWS_ACCESS_KEY_ID=<your-access-key>
AWS_SECRET_ACCESS_KEY=<your-secret-key>
```

Restrict the file permissions after writing it:

```bash
chmod 600 notebooks/.env.notebook
ls -l notebooks/.env.notebook
```

If the notebook runs inside Nautilus, switch the endpoint to:

```env
S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook
```

## Concept glossary

These terms show up repeatedly in the notebook and in the shell examples.

- `bucket`: the top-level S3 container. In this project the main bucket is `ihv-cenic`.
- `key`: the full object name inside the bucket, such as
  `IHV/SORTED/BLOCKS/H4/2026-1-7/mini/image_0001.jpg`.
- `prefix`: the leading part of a key used for browsing or narrowing a search, such as
  `IHV/SORTED/BLOCKS/H4/`.
- `local path`: a normal filesystem path on our laptop, notebook pod, or mounted CephFS volume,
  such as `./tmp/s3_downloads/file.jpg` or `/workspace/exports/file.jpg`.
- `PVC`: a PersistentVolumeClaim. This is the Kubernetes object that asks the cluster for
  storage we can mount into pods.
- `pod`: the basic runnable unit in Kubernetes. A notebook server or helper transfer container
  both run inside pods.
- `CephFS`: the shared filesystem backing the persistent notebook storage workflow here. It
  behaves like a regular mounted filesystem once attached to a pod.

## Persistent local notebook storage on Nautilus

The shared IHV field-data volume is already mounted at `/home/shared/ihv-data`. If a notebook
can need separate scratch space that survives pod restarts. Mount a CephFS-backed volume for it
instead of writing only to the container filesystem. The current Nautilus guidance is here:
<https://nrp.ai/documentation/userdocs/storage/ceph/>.

Use the checked-in manifests instead of recreating YAML by hand:

- `storage/k8s/notebook-cephfs-pvc.yaml` creates the `ihv-notebook-cephfs` claim.
- `storage/k8s/notebook-cephfs-transfer-pod.yaml` creates a small helper pod that mounts the
  claim at `/pvc`.

Recommended flow:

1. Review and apply the PVC manifest.

```bash
kubectl apply -f storage/k8s/notebook-cephfs-pvc.yaml
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/ihv-notebook-cephfs -n ihv-cenic --timeout=120s
kubectl get pvc ihv-notebook-cephfs -n ihv-cenic -o wide
```

Edit `storageClassName`, `storage`, or `namespace` in `storage/k8s/notebook-cephfs-pvc.yaml`
first if our cluster differs.

1. Start the transfer pod that exposes the PVC at `/pvc`.

```bash
kubectl apply -f storage/k8s/notebook-cephfs-transfer-pod.yaml
kubectl wait --for=condition=Ready pod/ihv-notebook-cephfs-transfer -n ihv-cenic --timeout=120s
kubectl exec -it -n ihv-cenic ihv-notebook-cephfs-transfer -- sh -lc 'df -h /pvc && ls -lah /pvc'
```

1. Keep notebook downloads on mounted storage when possible.

- Use the default `NOTEBOOK_DATA_ROOT=/home/shared/ihv-data` for shared IHV field data, or set
  it to `/workspace` or another mounted CephFS path for scratch workflows.
- Continue storing credentials in `notebooks/.env.notebook`. The CephFS volume is for data, not
  secrets.

1. Move data between S3 and the PVC through the transfer pod.

Load our S3 settings into the shell that will run `aws`:

```bash
set -a
source notebooks/.env.notebook
set +a
```

Copy one object from S3 into the PVC:

```bash
mkdir -p ./notebooks/pvc_stage
aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp \
    "s3://$S3_BUCKET/IHV_UPLOAD/_misc/8-27-2025/MISC/dji_m3x.db" \
  ./notebooks/pvc_stage/dji_m3x.db
kubectl exec -n ihv-cenic ihv-notebook-cephfs-transfer -- mkdir -p /pvc/IHV_UPLOAD/_misc/8-27-2025/MISC
kubectl cp ./notebooks/pvc_stage/dji_m3x.db \
    ihv-cenic1/ihv-notebook-cephfs-transfer:/pvc/IHV_UPLOAD/_misc/8-27-2025/MISC/dji_m3x.db
```

Copy a directory back out of the PVC and return it to S3:

```bash
mkdir -p ./tmp/pvc_export
kubectl cp \
    ihv-cenic1/ihv-notebook-cephfs-transfer:/pvc/IHV_UPLOAD/_misc/8-27-2025/MISC \
    ./tmp/pvc_export/
aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp \
    ./tmp/pvc_export/MISC \
    "s3://$S3_BUCKET/IHV_UPLOAD/_misc/8-27-2025/MISC/" \
    --recursive
```

1. Move data between the notebook pod and the PVC.

If the notebook runtime can run `kubectl`, stream directly from notebook scratch storage into
the transfer pod:

```bash
tar -C /tmp/s3_downloads -cf - . | \
kubectl exec -i -n ihv-cenic ihv-notebook-cephfs-transfer -- \
    sh -lc 'mkdir -p /pvc/notebook_scratch_backup && tar -C /pvc/notebook_scratch_backup -xf -'
```

If the notebook runtime cannot talk to the cluster directly, copy through our local machine:

```bash
kubectl cp ihv-cenic/<notebook-pod-name>:/tmp/s3_downloads/. ./tmp/notebook_scratch_export/
kubectl exec -n ihv-cenic ihv-notebook-cephfs-transfer -- mkdir -p /pvc/notebook_scratch_backup
kubectl cp ./tmp/notebook_scratch_export/. \
    ihv-cenic1/ihv-notebook-cephfs-transfer:/pvc/notebook_scratch_backup/
```

1. Delete the helper pod after the transfer finishes. The PVC remains intact.

```bash
kubectl delete pod ihv-notebook-cephfs-transfer -n ihv-cenic
```

## Loading the environment in a notebook

This section is for people new to notebooks. It bridges a one-time shell setup and the Python
cells we run interactively in Jupyter.

- A notebook kernel is just a live Python process. When we run a code cell, it executes inside
  that process and can reuse variables created by earlier cells.
- `notebooks/.env.notebook` is a plain text file holding credentials and connection settings.
  Loading it means later Python cells can read values like `S3_BUCKET` and `S3_ENDPOINT_URL`
  from `os.environ` instead of hardcoding secrets in the notebook.
- `boto3.client("s3", ...)` creates the Python object that talks to the S3-compatible object
  store. From that point on, notebook cells can list objects, download objects, and inspect
  metadata.

The current notebook can load the nearest `notebooks/.env.notebook` file with:

```python
import os
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

candidate_envs = [
    Path.cwd() / ".env.notebook",
    Path.cwd().parent / ".env.notebook",
    Path("notebooks/.env.notebook"),
    Path(__file__).resolve().parent / ".env.notebook",
]
env_path = next((path for path in candidate_envs if path.exists()), None)
if env_path is None:
    raise FileNotFoundError("Could not find notebooks/.env.notebook")

load_dotenv(env_path, override=True)

bucket = os.environ["S3_BUCKET"]
endpoint = os.environ["S3_ENDPOINT_URL"]

s3 = boto3.client(
    "s3",
    endpoint_url=endpoint,
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
)

try:
    s3.head_bucket(Bucket=bucket)
    print(f"Connected: bucket {bucket} is accessible")
except ClientError as error:
    raise RuntimeError(
        f"Bucket access failed for {bucket} via endpoint {endpoint}: {error}. "
        "If running locally, use https://s3-west.nrp-nautilus.io; "
        "if running in-cluster, use http://rook-ceph-rgw-nautiluss3.rook."
    )
```

## Common exploration pattern

S3 object storage is not a normal mounted filesystem by default.

- A bucket such as `ihv-cenic` is the top-level container.
- A key such as `IHV/SORTED/BLOCKS/H4/.../image.jpg` is the full path-like name of one object
  inside the bucket.
- Notebook code usually does two things in sequence. It first lists keys that match some
  prefix. It then downloads only the specific files we want to process locally.

A typical bucket listing flow from the notebook looks like this:

```python
from fnmatch import fnmatch

prefix = "IHV/SORTED/BLOCKS/"
resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter="/")
folders = [item["Prefix"] for item in resp.get("CommonPrefixes", [])]
print("Top folders under prefix:")
for folder in folders:
    print(folder)

matches = [folder for folder in folders if fnmatch(folder, "*H4*")]
print("\nFiltered matches:")
for folder in matches:
    print(folder)
```

The early notebook cells expand this into a guided sequence:

1. Confirm our credentials and endpoint work.
2. Inspect whether the bucket has any objects at all.
3. List top-level prefixes so we can see the rough data layout.
4. Choose one prefix and recursively collect concrete object keys.
5. Build filtered views over those keys before downloading anything.

## Common Python-side file operations

These are the main patterns beginners usually need to understand before modifying the notebook.

1. List remote objects in the bucket.

- Use `list_objects_v2` when we want to discover what is available remotely.
- `Prefix=` narrows the search to one logical subtree.
- `Delimiter="/"` asks S3 to group results into folder-like prefixes for browsing.

1. Download one remote object to a local file for processing.

- `s3.download_file(bucket, key, str(path))` copies one object out of S3 onto the notebook or
  local machine filesystem.
- After download, tools such as `pandas`, `ffmpeg`, `PIL`, or `exiftool` work on the local file
  path, not on the original S3 URL.

1. Download a set of objects while preserving the bucket path locally.

- Building the destination as `local_root / key` keeps the S3 path structure under our local
  staging directory.
- That layout makes the source of each file clear. It also makes it easier to copy trees onto
  CephFS later without a new directory layout.

1. Copy processed outputs to persistent storage instead of directly back to the bucket.

- In this notebook, `NOTEBOOK_DATA_ROOT` and `NOTEBOOK_EXPORT_ROOT` point to local or CephFS
  filesystem paths.
- The notebook stages downloaded inputs locally and processes them locally. It then copies
  results to persistent local storage for later review or handoff.
- Separate CLI or Kubernetes workflows can publish those outputs elsewhere if needed.

1. Translate the same asset between three syntaxes.

- S3 object syntax: bucket + key, for example `ihv-cenic` and `IHV_UPLOAD/.../file.jpg`.
- Python local-path syntax: `Path("./tmp/s3_downloads/file.jpg")` or a CephFS-mounted path.
- CLI syntax: `s3://ihv-cenic/IHV_UPLOAD/.../file.jpg` for AWS CLI examples.

## Related docs

- See `../README.md` for the repository overview.
- See `../splat/README.md` for the Gaussian splatting pipeline runbook.
- See `../../mcp/README.md` for the MCP and Qdrant operational runbook.
