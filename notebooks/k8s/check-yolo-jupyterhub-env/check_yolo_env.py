#!/usr/bin/env python3
# Check the YOLO notebook image: its packages and versions, the packaged notebooks, and the
# data mounts. The Pod in pod.yaml runs this file.
import importlib.util
import os
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

for package in ("torch", "ultralytics", "cv2", "pycocotools", "boto3"):
    if importlib.util.find_spec(package) is None:
        raise SystemExit(f"missing package: {package}")
    print(f"{package}: OK")

expected_versions = {
    "Pillow": "13.0.0",
    "numpy": "2.5.5",
    "ultralytics": "8.4.229",
    "boto3": "1.45.7",
    "python-dotenv": "1.2.4",
    "pycocotools": "2.0.11",
    "opencv-python": "5.1.0.95",
    "pandas": "3.1.2",
    "matplotlib": "3.11.2",
}
for distribution, expected in expected_versions.items():
    actual = version(distribution)
    print(f"{distribution}: {actual}")
    if actual != expected:
        raise SystemExit(f"{distribution}: expected {expected}, found {actual}")
subprocess.run([sys.executable, "-m", "pip", "check"], check=True)

print("jupyterhub-singleuser:", shutil.which("jupyterhub-singleuser"))
if shutil.which("jupyterhub-singleuser") is None:
    raise SystemExit("missing jupyterhub-singleuser")

notebook_dir = Path("/usr/local/share/ihv-notebooks")
for notebook_name in (
    "ultralytics_yolov8_quickstart_workflow.ipynb",
    "yolo_training_inference_workflow.ipynb",
    "yolov8_custom_object_detection_workflow.ipynb",
    "yolo26_vineyard_semantic_workflow.ipynb",
    "vineyard_semantic_dataset.py",
):
    notebook_path = notebook_dir / notebook_name
    print(f"{notebook_path}: exists={notebook_path.exists()}")
    if not notebook_path.is_file():
        raise SystemExit(f"missing packaged notebook: {notebook_path}")

for env_name in ("NOTEBOOK_DATA_ROOT", "CVAT_DATA_ROOT"):
    path = Path(os.environ[env_name])
    print(f"{env_name}={path} exists={path.exists()}")
    if not path.exists():
        raise SystemExit(f"missing mount: {path}")
