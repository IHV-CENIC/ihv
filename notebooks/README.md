# Notebook guide

The repository-level `notebooks/` directory is the canonical home for interactive analysis and
one-off data exploration.

## Contents

- `s3_ihv_cenic_workflow.ipynb` - exploratory workflow for browsing and processing data in the
  `ihv-cenic` Ceph S3 bucket.
- `.env.notebook` - local-only environment file for notebook credentials and endpoint settings.
  Keep it untracked and locked down with `chmod 600`.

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

## Persistent local notebook storage on Nautilus

If the notebook needs scratch space that survives pod restarts, mount a CephFS-backed volume
instead of writing only to the container filesystem. The current Nautilus guidance is here:
<https://nrp.ai/documentation/userdocs/storage/ceph/>.

Typical flow:

1. Create a PersistentVolumeClaim that uses the CephFS storage class available in your cluster
   or namespace.
2. Mount that claim into the notebook pod, for example at `/workspace` or `/data`.
3. Keep larger downloads, extracted frames, and intermediate outputs on the mounted path.
4. Continue storing credentials in `notebooks/.env.notebook`; the CephFS volume is for data,
   not secrets.

Minimal PVC example:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: notebook-cephfs
spec:
  accessModes:
    - ReadWriteMany
  resources:
    requests:
      storage: 50Gi
  storageClassName: rook-cephfs-pacific
```

Example notebook pod mount fragment:

```yaml
spec:
    containers:
        - name: notebook
            volumeMounts:
                - name: notebook-storage
                    mountPath: /workspace
    volumes:
        - name: notebook-storage
            persistentVolumeClaim:
                claimName: notebook-cephfs
```

With that mount in place, point local downloads and derived outputs at the mounted path, for
example `/workspace/tmp/s3_downloads`, instead of the ephemeral container root.

## Loading the environment in a notebook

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

## Related docs

- See `../README.md` for the repository overview.
- See `../splat/README.md` for the Gaussian splatting pipeline runbook.
- See `../mcp/README.md` for the MCP and Qdrant operational runbook.
