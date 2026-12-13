"""Train a technical YOLO26 semantic trial from an accepted CVAT export archive.

This is an operator setup step. It publishes a model for CVAT workflow testing,
not a checkpoint validated for vineyard deployment.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tarfile

import boto3
from ultralytics import YOLO  # type: ignore[import-not-found]
import yaml

BUCKET = "ihv-cenic"
DATA_KEY = "_cvat/yolo/trials/20260926-july17-accepted/dataset.tar"
MODEL_PREFIX = "_cvat/models/yolo26m-sem-vineyard-v2-trial/"
LABELS = (
    "canopy",
    "sky",
    "dirt",
    "ground_cover",
    "pole",
    "fence_post",
    "trunk",
    "pipe",
    "cluster",
    "human",
    "vehicle",
)
WORK = Path("/work/yolo-trial")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])
    archive = WORK / "dataset.tar"
    s3.download_file(BUCKET, DATA_KEY, str(archive))
    expected = os.environ["DATASET_SHA256"]
    if sha256(archive) != expected:
        raise ValueError("accepted CVAT dataset archive digest mismatch")
    with tarfile.open(archive) as bundle:
        archive_names = bundle.getnames()
        if any(
            (name != "dataset" and not name.startswith("dataset/")) or ".." in Path(name).parts
            for name in archive_names
        ):
            raise ValueError("dataset archive contains an unsafe path")
        bundle.extractall(WORK, filter="data")
    dataset = WORK / "dataset"
    configuration = dataset / "data.yaml"
    data = yaml.safe_load(configuration.read_text())
    if tuple(data["names"].values()) != LABELS:
        raise ValueError("dataset labels differ from the CVAT detector contract")
    data["path"] = str(dataset)
    configuration.write_text(yaml.safe_dump(data, sort_keys=False))

    model = YOLO("yolo26m-sem.pt")
    if model.task != "semantic":
        raise ValueError(f"expected semantic model, got {model.task}")
    model.train(
        data=str(configuration),
        epochs=2,
        imgsz=512,
        batch=1,
        device=0,
        workers=0,
        project=str(WORK / "runs"),
        name="july17-accepted-technical-trial",
        exist_ok=True,
        plots=False,
        save=True,
    )
    best = WORK / "runs/july17-accepted-technical-trial/weights/best.pt"
    if not best.is_file():
        raise FileNotFoundError("YOLO training did not create best.pt")
    fitted = YOLO(str(best))
    names = {int(key): str(value) for key, value in dict(fitted.names).items()}
    if tuple(names[index] for index in range(len(LABELS))) != LABELS:
        raise ValueError("trained model labels differ from the CVAT contract")
    manifest = json.loads((dataset / "manifest.json").read_text())
    provenance = {
        "model_family": "YOLO26",
        "model_role": "semantic",
        "checkpoint": "best.pt",
        "checkpoint_sha256": sha256(best),
        "labels": LABELS,
        "training_run": "20260926-july17-accepted-technical-trial",
        "validation_status": "technical_trial_only",
        "source_exports": manifest["exports"],
        "dataset_sha256": expected,
        "source_capture_count": 1,
    }
    # The provenance object is the publication marker. A failed upload never
    # advertises a partially staged checkpoint to the CVAT model controller.
    s3.upload_file(str(best), BUCKET, MODEL_PREFIX + "best.pt")
    s3.put_object(
        Bucket=BUCKET,
        Key=MODEL_PREFIX + "model.json",
        Body=(json.dumps(provenance, indent=2) + "\n").encode(),
    )
    print(
        json.dumps(
            {
                "model_key": MODEL_PREFIX + "best.pt",
                "checkpoint_sha256": provenance["checkpoint_sha256"],
                "validation_status": provenance["validation_status"],
            }
        )
    )


if __name__ == "__main__":
    main()
