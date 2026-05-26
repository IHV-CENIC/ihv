# Notebook guide

The repository-level `notebooks/` directory is the canonical home for interactive analysis and
one-off data exploration.

## Contents

- `s3_ihv_cenic_workflow.ipynb` - exploratory workflow for browsing and processing data in the
  `ihv-cenic` Ceph S3 bucket.
- `nerfstudio_standalone_workflow.ipynb` - JupyterHub workflow for submitting, monitoring, and
  inspecting the standalone Nerfstudio Kubernetes Job using the same checked-in scripts and
  image references as the operator shell flow.
- `.env.notebook` - local-only environment file for notebook credentials and endpoint settings.
  Keep it untracked and locked down with `chmod 600`.

The standalone Nerfstudio notebook intentionally drives the checked-in Kubernetes job instead
of building a separate notebook-only training path. That keeps notebook development aligned
with `splat/scripts/submit_nerfstudio_job.sh`, `splat/scripts/run_nerfstudio_standalone.sh`,
and the official `ghcr.io/nerfstudio-project/nerfstudio:latest` runtime used by the cluster
job. The notebook image also includes `git` and `kubectl`, so cloning the repo inside the
notebook container and submitting jobs from JupyterHub both work without extra image surgery.
If a live pod is still running an older image without `kubectl`, the submit helpers bootstrap a
local copy into `${XDG_CACHE_HOME:-$HOME/.cache}/ihv/bin` before they talk to the cluster. When
the notebook runs in-cluster, the Nerfstudio profile uses the dedicated `nerfstudio-notebook`
service account and mounts its pod token so `kubectl` is auto-seeded from that token and can
apply Kubernetes objects without a hand-built kubeconfig. Apply
[k8s/rbac/nerfstudio-notebook-access.yaml](../k8s/rbac/nerfstudio-notebook-access.yaml) before
spawning the profile; it grants the notebook the ConfigMap, Job, pod-log, and Secret access it
needs, plus the narrow `default/s3-credentials` read path if you point
`SECRET_SOURCE_NAMESPACE` at `default`. The submit helper now checks those permissions up front
and stops with a clear message if the notebook server is still running under the default
profile; in that case, stop the current server, respawn the Nerfstudio profile, and retry after
the new pod comes up. The wrapper also force-enables `jupyter_server_terminals` so the
JupyterLab Terminal launcher remains available. The notebook still prefers a mounted checkout
and honors `NOTEBOOK_REPO_ROOT` if the checkout is mounted somewhere unusual.

## Accessing the shared JupyterHub

The shared `ihv-cenic` JupyterHub is the fastest way to get a browser-based notebook running on
the Nautilus cluster.

1. Open <https://ihv-cenic.nrp-nautilus.io/> in your browser.
1. Click the CILogon sign-in button.
1. Choose your institution from the configured identity providers: Sonoma State University,
   University of California, San Diego, or University of California, Riverside.
1. Complete your campus login flow with an identity that resolves to a `sonoma.edu`,
   `ucsd.edu`, or `ucr.edu` email address.
1. After authentication, JupyterHub sends you to JupyterLab by default.
1. Select the notebook image/profile you want if the spawner presents profile choices.

The current hub exposes these notebook profiles from [config.yaml](config.yaml):

- Scipy
- R
- Julia
- Tensorflow
- Pytorch
- Nerfstudio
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

The Nerfstudio profile uses a thin wrapper image built on top of the official
`ghcr.io/nerfstudio-project/nerfstudio:latest` image. The wrapper adds the Hub launcher once
and then starts the Jupyter single-user server, so the profile can run Nerfstudio inside
JupyterHub without per-spawn package installs.

Build and publish the wrapper image as
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub:latest` using the
checked-in Kaniko Job before enabling the profile in production, or to recover from a
registry-side blob corruption (the `unexpected commit digest` / `ImagePullBackOff` error seen
when K8s nodes cannot pull a partially-pushed layer):

```bash
# Delete any previous attempt first to clear Job immutability
kubectl -n ihv-cenic delete job build-nerfstudio-jupyterhub --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml
kubectl -n ihv-cenic wait job/build-nerfstudio-jupyterhub \
  --for=condition=complete --timeout=30m
```

The skopeo push stage in the Job retries transient GitLab registry upload failures with
`--debug --retry-times=20`, so brief EOF or 5xx errors should self-heal without manual
restarts.

Verify the push succeeded before spawning a new server:

```bash
kubectl -n ihv-cenic logs job/build-nerfstudio-jupyterhub -c skopeo-push --tail=5
```

If login fails, first make sure you selected the right institution in CILogon. The hub is not
open to arbitrary IdPs; it is currently restricted to the Sonoma, UCSD, and UC Riverside
EntityIDs configured in [config.yaml](config.yaml).

## JupyterHub operations

The Helm values for the shared hub are stored in [config.yaml](config.yaml). From the
repository root, apply changes with:

```bash
helm upgrade --cleanup-on-fail --install jhub jupyterhub/jupyterhub \
  --namespace ihv-cenic \
  --version=4.3.3 \
  --values notebooks/config.yaml
```

After an upgrade, confirm the hub rollout with:

```bash
kubectl -n ihv-cenic rollout status deployment/hub --timeout=120s
```

Keep `notebooks/k8s/jhub-hub-restart.yaml` applied and unsuspended so the singleton Hub stays
on the namespace-wide `<72h` freshness cadence. The CronJob no longer issues a bare
`kubectl rollout restart`: it scales `deployment/hub` to 0, waits for the old Hub pod to
disappear, gives the `hub-db-dir` ReadWriteOnce attachment a detach grace period, then scales
back to 1 and waits for rollout completion. That avoids the cross-node `FailedAttachVolume`
race that hit the earlier unattended restart while still keeping the Hub refreshed on schedule.

To surface failed scheduled runs immediately, create
`notebooks/k8s/jhub-hub-restart-email.secret.yaml` from
`notebooks/k8s/jhub-hub-restart-email.secret.yaml.example` and apply it in `ihv-cenic`. When
that Secret is present, failed `jhub-hub-restart` Jobs send an SMTP alert to
`ordingj@sonoma.edu`. If the Secret is absent, the restart Job still runs normally but logs
that SMTP alerting is not configured.

### Shared IHV data volume

User notebook pods mount the shared field-data CephFS PVC `ihv-data-cephfs` read-only at
`/home/shared/ihv-data` through `singleuser.storage.extraVolumes` and
`singleuser.storage.extraVolumeMounts` in [config.yaml](config.yaml). This follows the NRP
JupyterHub shared-storage pattern for mounting a PVC into all user pods. The same path is
exported as `NOTEBOOK_DATA_ROOT`, so notebook workflows can use it as the default persistent
data root. Treat this mount as read-only input data; write derived outputs to a scratch PVC,
home directory, or S3 export path.

The PVC is populated by the storage backup flow: `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` on the
backup Mac → `s3://ihv-cenic/IHV_UPLOAD/` → `ihv-s3-to-cephfs-nightly` →
`/home/shared/ihv-data/IHV_UPLOAD` in JupyterHub.

The JupyterHub `proxy` Deployment is the configurable-http-proxy front door for the shared hub.
If you want it refreshed automatically on the same operational cadence as the MCP/Qdrant
restart jobs, apply [k8s/jhub-proxy-restart.yaml](k8s/jhub-proxy-restart.yaml) in `ihv-cenic`.
It rolls `deployment/proxy` nightly at 02:00 UTC.

## Python dependencies

Install the notebook packages into your active environment before opening the notebook:

```bash
pip install boto3 python-dotenv pandas
```

If you are working in the repository virtual environment instead, use:

```bash
./.venv/bin/python -m pip install boto3 python-dotenv pandas
```

## Local notebook environment

Create or update `notebooks/.env.notebook` with your S3 settings:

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
  `IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-1-7/mini/image_0001.jpg`.
- `prefix`: the leading part of a key used for browsing or narrowing a search, such as
  `IHV_UPLOAD/_sorted_data/BLOCKS/H4/`.
- `local path`: a normal filesystem path on your laptop, notebook pod, or mounted CephFS
  volume, such as `./tmp/s3_downloads/file.jpg` or `/workspace/exports/file.jpg`.
- `PVC`: a PersistentVolumeClaim. This is the Kubernetes object that asks the cluster for
  storage you can mount into pods.
- `pod`: the basic runnable unit in Kubernetes. A notebook server or helper transfer container
  both run inside pods.
- `CephFS`: the shared filesystem backing the persistent notebook storage workflow here. It
  behaves like a regular mounted filesystem once attached to a pod.

## Persistent local notebook storage on Nautilus

The shared IHV field-data volume is already mounted at `/home/shared/ihv-data`. If a notebook
needs separate scratch space that survives pod restarts, mount a CephFS-backed volume instead
of writing only to the container filesystem. The current Nautilus guidance is here:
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
first if your cluster differs.

1. Start the transfer pod that exposes the PVC at `/pvc`.

```bash
kubectl apply -f storage/k8s/notebook-cephfs-transfer-pod.yaml
kubectl wait --for=condition=Ready pod/ihv-notebook-cephfs-transfer -n ihv-cenic --timeout=120s
kubectl exec -it -n ihv-cenic ihv-notebook-cephfs-transfer -- sh -lc 'df -h /pvc && ls -lah /pvc'
```

1. Keep notebook downloads on mounted storage when possible.

- Use the default `NOTEBOOK_DATA_ROOT=/home/shared/ihv-data` for shared IHV field data, or set
  it to `/workspace` or another mounted CephFS path for scratch workflows.
- Continue storing credentials in `notebooks/.env.notebook`; the CephFS volume is for data, not
  secrets.

1. Move data between S3 and the PVC through the transfer pod.

Load your S3 settings into the shell that will run `aws`:

```bash
set -a
source notebooks/.env.notebook
set +a
```

Copy one object from S3 into the PVC:

```bash
mkdir -p ./tmp/pvc_stage
aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp \
    "s3://$S3_BUCKET/IHV_UPLOAD/_misc/8-27-2025/MISC/dji_m3x.db" \
    ./tmp/pvc_stage/dji_m3x.db
kubectl exec -n ihv-cenic ihv-notebook-cephfs-transfer -- mkdir -p /pvc/IHV_UPLOAD/_misc/8-27-2025/MISC
kubectl cp ./tmp/pvc_stage/dji_m3x.db \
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

If the notebook runtime cannot talk to the cluster directly, copy through your local machine:

```bash
kubectl cp ihv-cenic/<notebook-pod-name>:/tmp/s3_downloads/. ./tmp/notebook_scratch_export/
kubectl exec -n ihv-cenic ihv-notebook-cephfs-transfer -- mkdir -p /pvc/notebook_scratch_backup
kubectl cp ./tmp/notebook_scratch_export/. \
    ihv-cenic1/ihv-notebook-cephfs-transfer:/pvc/notebook_scratch_backup/
```

1. Delete the helper pod when you are done. The PVC remains intact.

```bash
kubectl delete pod ihv-notebook-cephfs-transfer -n ihv-cenic
```

## Loading the environment in a notebook

For people new to notebooks: this section is the bridge between a one-time shell setup and the
Python cells you run interactively in Jupyter.

- A notebook kernel is just a live Python process. When you run a code cell, it executes inside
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
- A key such as `IHV_UPLOAD/_sorted_data/BLOCKS/H4/.../image.jpg` is the full path-like name of
  one object inside the bucket.
- Notebook code usually does two things in sequence: first list keys that match some prefix,
  and then download only the specific files you want to process locally.

A typical bucket listing flow from the notebook looks like this:

```python
from fnmatch import fnmatch

prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/"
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

1. Confirm your credentials and endpoint work.
2. Inspect whether the bucket has any objects at all.
3. List top-level prefixes so you can see the rough data layout.
4. Choose one prefix and recursively collect concrete object keys.
5. Build filtered views over those keys before downloading anything.

## Common Python-side file operations

These are the main patterns beginners usually need to understand before modifying the notebook.

1. List remote objects in the bucket.

- Use `list_objects_v2` when you want to discover what is available remotely.
- `Prefix=` narrows the search to one logical subtree.
- `Delimiter="/"` asks S3 to group results into folder-like prefixes for browsing.

1. Download one remote object to a local file for processing.

- `s3.download_file(bucket, key, str(path))` copies one object out of S3 onto the notebook or
  local machine filesystem.
- After download, tools such as `pandas`, `ffmpeg`, `PIL`, or `exiftool` work on the local file
  path, not on the original S3 URL.

1. Download a set of objects while preserving the bucket path locally.

- Building the destination as `local_root / key` keeps the S3 path structure under your local
  staging directory.
- That makes it easier to see where a file came from and easier to copy trees onto CephFS later
  without inventing a new directory layout.

1. Copy processed outputs to persistent storage instead of directly back to the bucket.

- In this notebook, `NOTEBOOK_DATA_ROOT` and `NOTEBOOK_EXPORT_ROOT` point to local or CephFS
  filesystem paths.
- The notebook stages downloaded inputs locally, processes them locally, and then copies
  results to persistent local storage for later review or handoff.
- Separate CLI or Kubernetes workflows can publish those outputs elsewhere if needed.

1. Translate the same asset between three syntaxes.

- S3 object syntax: bucket + key, for example `ihv-cenic` and `IHV_UPLOAD/.../file.jpg`.
- Python local-path syntax: `Path("./tmp/s3_downloads/file.jpg")` or a CephFS-mounted path.
- CLI syntax: `s3://ihv-cenic/IHV_UPLOAD/.../file.jpg` for AWS CLI examples.

## Related docs

- See `../README.md` for the repository overview.
- See `../splat/README.md` for the Gaussian splatting pipeline runbook.
- See `../mcp/README.md` for the MCP and Qdrant operational runbook.
