"""Run one bounded, dated source-only model trial without model activation."""

from __future__ import annotations

import hashlib
import csv
import json
import os
from pathlib import Path
import platform
import sys
import tarfile
import time

import boto3
import torch
import ultralytics
from ultralytics import YOLO
import yaml

BUCKET = "ihv-cenic"
PREFIX = "_cvat/yolo/trials/public-transfer-20261118-v1/"
KIND = os.environ["TRIAL_KIND"]
RUN_PREFIX = os.environ["RUN_PREFIX"]
WORK = Path("/work/public-transfer")
RUN = WORK/"runs"/KIND
s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b""):
            digest.update(block)
    return digest.hexdigest()


def upload_result(path, suffix):
    s3.upload_file(str(path), BUCKET, RUN_PREFIX+suffix)


def progress(trainer):
    if (trainer.epoch+1) % 5:
        return
    for relative in ("weights/last.pt", "weights/best.pt", "results.csv", "args.yaml"):
        path = RUN/relative
        if path.is_file():
            upload_result(path, "progress/"+relative)
    state = {"status":"training", "completed_epochs":trainer.epoch+1,"kind":KIND}
    s3.put_object(Bucket=BUCKET,Key=RUN_PREFIX+"progress.json",Body=json.dumps(state).encode())


def extract(archive, destination, root):
    with tarfile.open(archive) as bundle:
        for member in bundle.getmembers():
            path = Path(member.name)
            if path.is_absolute() or ".." in path.parts or path.parts[0] != root or member.issym() or member.islnk():
                raise ValueError("Unexpected archive member")
        bundle.extractall(destination, filter="data")


def ihv_preview(model):
    """Use images only from the earlier IHV archive, never its annotation labels."""
    archive = WORK/"ihv-reference.tar"
    s3.download_file(BUCKET,"_cvat/yolo/trials/20260926-july17-accepted/dataset.tar",str(archive))
    expected = "8b9bb603d1e49a5bf4f44278bc735e02720da620d098e547c4b67f981c5615b5"
    if sha(archive) != expected:
        raise ValueError("IHV preview source changed")
    dest = WORK/"ihv-images"
    dest.mkdir()
    lineage = []
    with tarfile.open(archive) as bundle:
        for member in bundle.getmembers():
            path = Path(member.name)
            if member.isfile() and "images" in path.parts and path.suffix.lower() in (".png",".jpg",".jpeg"):
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("Unsafe IHV image path")
                out = dest/(hashlib.sha256(member.name.encode()).hexdigest()+path.suffix.lower())
                out.write_bytes(bundle.extractfile(member).read())
                s3.upload_file(str(out),BUCKET,PREFIX+"ihv-inputs/"+out.name)
                lineage.append({"image":out.name,"archive_member":member.name,"sha256":sha(out)})
    if not lineage:
        raise ValueError("No IHV preview images")
    model.predict(source=str(dest),imgsz=960,conf=0.25,iou=0.7,device=0,save=True,save_txt=True,save_conf=True,project=str(WORK/"previews"),name=KIND,exist_ok=False,verbose=False)
    previews = WORK/"previews"/KIND
    for path in sorted(previews.rglob("*")):
        if path.is_file():
            upload_result(path,"ihv-preview/"+str(path.relative_to(previews)))
    preview_record = {"source_archive_sha256":expected,"mode":"qualitative_only","scope":"24 images expected from one July 17 capture, two camera streams; not independent block/date accuracy", "conf":0.25,"iou":0.7,"imgsz":960,"images":lineage,"labels_used":False}
    s3.put_object(Bucket=BUCKET,Key=RUN_PREFIX+"ihv-preview.json",Body=json.dumps(preview_record,indent=2).encode())
    return len(lineage)


def main():
    if KIND not in ("trunk","bunch","leaf"):
        raise ValueError("Unknown trial kind")
    WORK.mkdir(parents=True,exist_ok=False)
    s3.put_object(Bucket=BUCKET,Key=RUN_PREFIX+"train.py",Body=Path(__file__).read_bytes())
    source_prefix = os.environ.get("SOURCE_PREFIX",PREFIX+KIND+"/")
    metadata = json.loads(s3.get_object(Bucket=BUCKET,Key=source_prefix+"dataset.json")["Body"].read())
    if metadata["archive_sha256"] != os.environ["DATASET_SHA256"]:
        raise ValueError("Dataset differs from the frozen trial input")
    archive = WORK/"dataset.tar.gz"
    s3.download_file(BUCKET,source_prefix+"dataset.tar.gz",str(archive))
    if sha(archive) != metadata["archive_sha256"]:
        raise ValueError("Prepared dataset digest mismatch")
    extract(archive,WORK,KIND)
    dataset = WORK/KIND
    if sha(dataset/"manifest.json") != metadata["manifest_sha256"]:
        raise ValueError("Prepared manifest digest mismatch")
    is_leaf = KIND == "leaf"
    if is_leaf:
        data = str(dataset)
    else:
        config = dataset/"data.yaml"
        document = yaml.safe_load(config.read_text())
        document["path"] = str(dataset)
        config.write_text(yaml.safe_dump(document))
        data = str(config)
    runtime = {"python":platform.python_version(),"torch":torch.__version__,"ultralytics":ultralytics.__version__,"cuda":torch.version.cuda,"gpu":torch.cuda.get_device_name(0),"image":os.environ["RUNTIME_IMAGE"],"script_sha256":sha(Path(__file__))}
    model_name = "yolo26n-cls.pt" if is_leaf else "yolo26n.pt"
    print(json.dumps({"phase":"training","kind":KIND,"runtime":runtime,"dataset":metadata}),flush=True)
    resume_key = os.environ.get("RESUME_SOURCE_KEY")
    resume = bool(resume_key)
    if resume:
        restore = WORK/"resume.pt"
        s3.download_file(BUCKET,resume_key,str(restore))
        if sha(restore) != os.environ["RESUME_SHA256"]:
            raise ValueError("Resume checkpoint digest mismatch")
        RUN.mkdir(parents=True)
        s3.download_file(BUCKET,os.environ["RESUME_CSV_KEY"],str(RUN/"results.csv"))
        if sha(RUN/"results.csv") != os.environ["RESUME_CSV_SHA256"]:
            raise ValueError("Resume history digest mismatch")
        history = list(csv.DictReader((RUN/"results.csv").open()))
        if int(history[-1]["epoch"]) != 20:
            raise ValueError("Resume history is not at epoch 20")
        model = YOLO(str(restore))
        if int(model.ckpt["epoch"])+1 != 20:
            raise ValueError("Resume checkpoint is not at epoch 20")
    else:
        model = YOLO(model_name)
    initial_checkpoint = Path(model.ckpt_path)
    initialization_sha = sha(initial_checkpoint)
    upload_result(initial_checkpoint,"initialization.pt")
    if model.task != ("classify" if is_leaf else "detect"):
        raise ValueError("Unexpected model task")
    model.add_callback("on_model_save",progress)
    start = time.time()
    model.train(data=data,epochs=30,imgsz=224 if is_leaf else 960,batch=32 if is_leaf else 8,device=0,workers=4,seed=17,deterministic=True,patience=10,project=str(WORK/"runs"),name=KIND,exist_ok=resume,resume=resume,save=True,save_period=5,plots=True,verbose=False)
    best = RUN/"weights/best.pt"
    selection = {"rule":"best_validation", "earlier_best_recovered":not resume}
    if resume:
        candidates = [path for path in (restore, best, RUN/"weights/last.pt") if path.is_file()]
        scores = []
        for index,path in enumerate(candidates):
            candidate = YOLO(str(path))
            measured = candidate.val(data=data,split="val",imgsz=960,batch=8,device=0,workers=4,plots=False,project=str(WORK/"recovery-validation"),name=str(index),exist_ok=False)
            scores.append({"path":str(path),"sha256":sha(path),"validation_mAP50_95":float(measured.results_dict["metrics/mAP50-95(B)"])})
        selected = max(scores,key=lambda row:row["validation_mAP50_95"])
        best = Path(selected["path"])
        selection = {"rule":"highest_validation_mAP50_95_among_available_recovery_checkpoints", "earlier_best_recovered":False,"candidates":scores}
    if not best.is_file():
        raise ValueError("No selected checkpoint")
    upload_result(best,"selected.pt")
    fitted = YOLO(str(best))
    names = list(dict(fitted.names).values())
    if names != metadata["classes"]:
        raise ValueError("Trained class map differs from prepared data")
    metrics = fitted.val(data=data,split="test",imgsz=224 if is_leaf else 960,batch=32 if is_leaf else 8,device=0,workers=4,plots=True,project=str(WORK/"evaluation"),name=KIND,exist_ok=False)
    for folder,label in [(RUN,"training"),(WORK/"evaluation"/KIND,"source-test")]:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                upload_result(path,label+"/"+str(path.relative_to(folder)))
    previews = 0 if is_leaf else ihv_preview(fitted)
    result = {"status":"trained_source_only", "validation_status":"unreviewed_ihv_transfer", "kind":KIND,"runtime":runtime,"initial_checkpoint":resume_key or model_name,"resumed":resume,"initial_checkpoint_sha256":initialization_sha,"checkpoint_sha256":sha(best),"checkpoint_selection":selection,"dataset":metadata,"seed":17,"max_epochs":30,"elapsed_seconds":time.time()-start,"source_test_metrics":metrics.results_dict,"ihv_preview_images":previews,"ihv_accuracy_measured":False,"ihv_leaf_inference":"requires reviewed leaf crops" if is_leaf else None,"activation_performed":False}
    s3.put_object(Bucket=BUCKET,Key=RUN_PREFIX+"result.json",Body=json.dumps(result,indent=2,default=str,allow_nan=False).encode())
    print(json.dumps(result,indent=2,default=str),flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        s3.put_object(Bucket=BUCKET,Key=RUN_PREFIX+"failure.json",Body=json.dumps({"status":"failed","error_type":type(exc).__name__,"error":str(exc)}).encode())
        raise
