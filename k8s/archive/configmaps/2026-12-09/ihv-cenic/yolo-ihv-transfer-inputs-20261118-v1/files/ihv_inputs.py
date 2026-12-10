"""Freeze image-only inputs for the first qualitative IHV transfer screen."""

import hashlib
import json
import os
from pathlib import Path
import tarfile

import boto3

s3 = boto3.client("s3",endpoint_url=os.environ["S3_ENDPOINT_URL"])
bucket = "ihv-cenic"
prefix = "_cvat/yolo/trials/public-transfer-20261118-v1/"
source = "_cvat/yolo/trials/20260926-july17-accepted/dataset.tar"
archive = Path("/work/ihv.tar")
s3.download_file(bucket,source,str(archive))
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
if digest != "8b9bb603d1e49a5bf4f44278bc735e02720da620d098e547c4b67f981c5615b5":
    raise ValueError("IHV source archive digest mismatch")
records = []
with tarfile.open(archive) as bundle:
    for member in bundle.getmembers():
        path = Path(member.name)
        if member.isfile() and "images" in path.parts and path.suffix.lower() in (".png",".jpg",".jpeg"):
            data = bundle.extractfile(member).read()
            name = hashlib.sha256(member.name.encode()).hexdigest()+path.suffix.lower()
            s3.put_object(Bucket=bucket,Key=prefix+"ihv-inputs/"+name,Body=data)
            records.append({"key":prefix+"ihv-inputs/"+name,"source_archive":source,"member":member.name,"sha256":hashlib.sha256(data).hexdigest()})
if not records:
    raise ValueError("No IHV source images")
manifest = {"source_archive_sha256":digest,"role":"qualitative_transfer_only","labels_used":False,"scope":"One July 17 capture, two camera streams. Not an independent block/date accuracy benchmark.","images":records}
s3.put_object(Bucket=bucket,Key=prefix+"ihv-inputs/manifest.json",Body=json.dumps(manifest,indent=2).encode())
print(json.dumps({"image_count":len(records),"manifest_key":prefix+"ihv-inputs/manifest.json"}),flush=True)
