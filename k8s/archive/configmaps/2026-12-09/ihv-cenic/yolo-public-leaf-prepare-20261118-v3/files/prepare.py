"""Prepare one dated public-only transfer experiment; never modify source objects."""

from __future__ import annotations

import concurrent.futures
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tarfile
import xml.etree.ElementTree as ET
import zipfile

import boto3
from PIL import Image
import yaml

BUCKET = "ihv-cenic"
ROOT = "IHV_UPLOAD/_reference/research-papers/"
OUT = os.environ.get("OUTPUT_PREFIX", "_cvat/yolo/trials/public-transfer-20261118-v1/")
PV = ROOT + "_datasets/PlantVillage-Dataset-master/"
WORK = Path("/work/public-transfer")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def split_for(group):
    value = int(digest(("17:" + group).encode())[:8], 16) % 100
    return "train" if value < 80 else "val" if value < 90 else "test"


def voc_boxes(data, image_size):
    root = ET.fromstring(data)
    w, h = image_size
    if (int(root.findtext("size/width")), int(root.findtext("size/height"))) != (w, h):
        raise ValueError("VOC and image dimensions differ")
    boxes = []
    for obj in root.findall("object"):
        if obj.findtext("name") != "trunk":
            raise ValueError("Unexpected VOC class")
        box = obj.find("bndbox")
        x1, y1, x2, y2 = [float(box.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax")]
        if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h):
            raise ValueError("VOC box outside image")
        boxes.append(f"0 {(x1+x2)/(2*w):.8f} {(y1+y2)/(2*h):.8f} {(x2-x1)/w:.8f} {(y2-y1)/h:.8f}")
    return boxes


def bunch_boxes(data):
    boxes = []
    for line in data.decode().splitlines():
        cls, x, y, w, h = map(float, line.split())
        if cls not in (0, 1) or not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
            raise ValueError("Invalid bunch box")
        if x-w/2 < -1e-5 or y-h/2 < -1e-5 or x+w/2 > 1.00001 or y+h/2 > 1.00001:
            raise ValueError("Bunch box outside image")
        boxes.append(f"0 {x:.8f} {y:.8f} {w:.8f} {h:.8f}")
    return boxes


def build_dataset(kind, samples, sources, notes):
    """Split connected image families, with decoded-pixel duplicates kept together."""
    dest = WORK / kind
    dest.mkdir(parents=True)
    records = []
    raw = dest / "raw"
    raw.mkdir()
    for sample in samples:
        data = sample.pop("data")
        with Image.open(io.BytesIO(data)) as image:
            rgb = image.convert("RGB")
            pixel_hash = digest(str(rgb.size).encode() + rgb.tobytes())
        name = digest(sample["source"].encode()) + ".jpg"
        (raw/name).write_bytes(data)
        records.append(dict(sample, image=name, sha256=digest(data), pixel_sha256=pixel_hash))
    # Union source-family groups when a decoded image occurs in multiple families.
    parents = {r["group"]: r["group"] for r in records}
    def find(g):
        while parents[g] != g:
            parents[g] = parents[parents[g]]
            g = parents[g]
        return g
    pixels = {}
    for record in records:
        group = record["group"]
        prior = pixels.setdefault(record["pixel_sha256"], group)
        a, b = sorted((find(group), find(prior)))
        parents[b] = a
    forced = {}
    for record in records:
        if record.get("forced_split"):
            component = find(record["group"])
            value = record["forced_split"]
            if component in forced and forced[component] != value:
                raise ValueError("Duplicate connects incompatible forced splits")
            forced[component] = value
    seen = {}
    unique = []
    for record in records:
        component = find(record["group"])
        record["split_group"] = component
        record["split"] = forced.get(component, split_for(component))
        if record["pixel_sha256"] in seen:
            prior = seen[record["pixel_sha256"]]
            if record.get("boxes") != prior.get("boxes") or record.get("label") != prior.get("label"):
                raise ValueError("Identical pixels have conflicting labels")
            (raw/record["image"]).unlink(missing_ok=True)
            continue
        seen[record["pixel_sha256"]] = record
        unique.append(record)
        split = record["split"]
        folder = dest/split/record["label"] if kind == "leaf" else dest/"images"/split
        folder.mkdir(parents=True, exist_ok=True)
        (raw/record["image"]).rename(folder/record["image"])
        if kind != "leaf":
            labels = dest/"labels"/split
            labels.mkdir(parents=True, exist_ok=True)
            (labels/(Path(record["image"]).stem+".txt")).write_text("\n".join(record["boxes"])+"\n")
    raw.rmdir()
    counts = {split: sum(r["split"] == split for r in unique) for split in ("train", "val", "test")}
    if min(counts.values()) < 10:
        raise ValueError(f"Insufficient split sizes: {counts}")
    labels = sorted({r["label"] for r in unique}) if kind == "leaf" else ["vine_trunk" if kind == "trunk" else "grape_cluster"]
    class_counts = {split: {label: sum(r["split"] == split and r.get("label") == label for r in unique) for label in labels} for split in counts} if kind == "leaf" else None
    if kind != "leaf":
        (dest/"data.yaml").write_text(yaml.safe_dump({"path": str(dest), "train": "images/train", "val": "images/val", "test": "images/test", "names": dict(enumerate(labels))}))
    manifest = {"kind": kind, "source_only": True, "seed": 17, "counts": counts, "class_counts": class_counts, "classes": labels, "sources": sources, "notes": notes, "records": unique, "status": "prepared_not_evaluated"}
    (dest/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    archive = WORK/(kind+".tar.gz")
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(dest, arcname=kind)
    archive_hash = digest(archive.read_bytes())
    s3.upload_file(str(archive), BUCKET, OUT+kind+"/dataset.tar.gz")
    s3.put_object(Bucket=BUCKET, Key=OUT+kind+"/dataset.json", Body=json.dumps({**{k:v for k,v in manifest.items() if k != "records"}, "archive_sha256": archive_hash, "manifest_sha256": digest((dest/"manifest.json").read_bytes())}, indent=2).encode())
    print(json.dumps({"kind":kind,"counts":counts,"class_counts":class_counts,"archive_sha256":archive_hash}), flush=True)


def prepare_boxes(kind, archive_name, expected_etag):
    key = ROOT+"yolo-vision/"+archive_name
    head = s3.head_object(Bucket=BUCKET, Key=key)
    if head["ETag"].strip('"') != expected_etag:
        raise ValueError("Source archive changed since audit")
    local = WORK/archive_name
    print("Downloading "+archive_name, flush=True)
    s3.download_file(BUCKET, key, str(local))
    source = {"key": key, "etag": head["ETag"], "sha256": digest(local.read_bytes()), "license": "CC BY 4.0", "record": "https://zenodo.org/records/5362354" if kind == "trunk" else "https://zenodo.org/records/7717014"}
    with zipfile.ZipFile(local) as bundle:
        names = set(bundle.namelist())
        samples = []
        for name in sorted(names):
            if not name.lower().endswith(".jpg") or "__MACOSX" in name:
                continue
            stem = Path(name).stem
            if kind == "trunk":
                match = re.fullmatch(r"(aveleda|figueiredo)(\d+)", stem)
                if not match:
                    continue
                group = match[1] + ":" + str(int(match[2])//10)
                data = bundle.read(name)
                with Image.open(io.BytesIO(data)) as image:
                    boxes = voc_boxes(bundle.read(str(Path(name).with_suffix(".xml"))), image.size)
                forced = "test" if match[1] == "figueiredo" else None
                if forced is None and split_for(group) == "test":
                    forced = "train"
            else:
                match = re.fullmatch(r"IMG_(\d{8})_(\d{2})(\d{2})(\d{2})", stem)
                if not match:
                    continue
                group = f"{match[1]}:{match[2]}:{int(match[3])//5}"
                label_name = name.replace("/images/", "/labels/").rsplit(".", 1)[0]+".txt"
                boxes = bunch_boxes(bundle.read(label_name))
                data = bundle.read(name)
                forced = None
            samples.append({"source": key+"::"+name, "group": group, "forced_split": forced, "boxes": boxes, "data": data})
        build_dataset(kind, samples, [source], ["Only unaugmented RGB originals are used.", "Capture-number/time groups and decoded-pixel duplicates stay together.", "Source scores do not establish IHV field accuracy.", "Bunch condition labels are collapsed to cluster; no individual berry labels." if kind == "bunch" else "Figueiredo filename family is held out; physical site independence is not established by filenames."])


def prepare_leaves():
    mapping_bytes = s3.get_object(Bucket=BUCKET, Key=PV+"leaf-map.json")["Body"].read()
    mapping = json.loads(mapping_bytes)
    items = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PV+"raw/color/Grape___"):
        for item in page.get("Contents", []):
            key = item["Key"]
            if key.lower().endswith(".jpg") and not Path(key).name.startswith("._"):
                label = Path(key).parent.name
                original = Path(key).stem.split("___",1)[1].lower().strip()
                groups = mapping.get(original, [])
                if len(groups) > 1 or (groups and not groups[0].startswith(label+":::")):
                    raise ValueError("Ambiguous physical leaf group")
                group = groups[0] if groups else "unmapped:"+label
                items.append({"source":key,"group":group,"forced_split":"train" if not groups else None,"label":label,"etag":item["ETag"]})
    def fetch(item):
        body = s3.get_object(Bucket=BUCKET,Key=item["source"],IfMatch=item["etag"])["Body"].read()
        return dict(item, data=body)
    labels = {item["label"] for item in items}
    train_only = {label for label in labels if len({item["group"] for item in items if item["label"] == label and not item["group"].startswith("unmapped:")}) < 30}
    excluded = [item["source"] for item in items if item["group"].startswith("unmapped:") and item["label"] not in train_only]
    items = [item for item in items if item["source"] not in set(excluded)]
    for item in items:
        if item["label"] in train_only:
            item["forced_split"] = "train"
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        samples = list(pool.map(fetch, items))
    build_dataset("leaf", samples, [{"prefix":PV+"raw/color/Grape___", "leaf_map_sha256":digest(mapping_bytes),"license":"CC BY-SA 3.0", "record":"https://huggingface.co/datasets/mohanty/PlantVillage", "quarantined_unmapped_images":excluded, "training_only_classes":sorted(train_only)}], ["Raw color grape subset only. No augmented or grayscale copies.", "Known physical leaf IDs stay together. Quarantine unmapped images of classes with held-out leaf groups.", "Keep entire classes with fewer than 30 mapped physical leaves training-only, including all unmapped images of those classes.", "Source validation may lack healthy leaves; report class counts, not a four-class accuracy claim.", "Apply only to leaf crops. Named source labels are predictions, not confirmed IHV disease diagnoses."])


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=False)
    s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])
    s3.put_object(Bucket=BUCKET, Key=OUT+"runtime/prepare.py", Body=Path(__file__).read_bytes())
    print(json.dumps({"phase":"source_preparation"}), flush=True)
    failures = []
    for kind in os.environ.get("PREPARE_KINDS", "trunk,bunch,leaf").split(","):
        try:
            if kind == "trunk":
                prepare_boxes(kind, "DS_AG_39_VineSet.zip", "ecd1c9a7d9ef8776c47ef91dbc1503d1-219")
            elif kind == "bunch":
                prepare_boxes(kind, "GrapevineBunchConditionDetection.zip", "1449a49fe1ce287b2854d377c6b7ea71")
            else:
                prepare_leaves()
        except Exception as exc:
            failures.append({"kind":kind,"error_type":type(exc).__name__,"error":str(exc)})
            print(json.dumps(failures[-1]), flush=True)
    if failures:
        s3.put_object(Bucket=BUCKET,Key=OUT+"preparation-failures.json",Body=json.dumps(failures).encode())
        raise RuntimeError("Source preparation failed; inspect preparation-failures.json")
