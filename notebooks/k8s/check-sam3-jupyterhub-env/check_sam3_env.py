#!/usr/bin/env python3
# Check the SAM3 notebook image: its packages and versions, the data mounts, and the Hugging
# Face token file. The Pod in pod.yaml runs this file.
import importlib.util
import os
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

packages = (
    "torch",
    "transformers",
    "accelerate",
    "safetensors",
    "huggingface_hub",
    "PIL",
    "cv2",
    "boto3",
)
for package in packages:
    if importlib.util.find_spec(package) is None:
        raise SystemExit(f"missing package: {package}")
    print(f"{package}: OK")

expected_versions = {
    "Pillow": "13.0.0",
    "numpy": "2.5.5",
    "accelerate": "1.16.0",
    "safetensors": "0.8.0",
    "transformers": "5.26.0",
    "huggingface-hub": "2.6.0",
    "boto3": "1.45.7",
    "python-dotenv": "1.2.4",
    "opencv-python-headless": "5.1.0.95",
    "pandas": "3.1.2",
    "matplotlib": "3.11.2",
}
for distribution, expected in expected_versions.items():
    actual = version(distribution)
    print(f"{distribution}: {actual}")
    if actual != expected:
        raise SystemExit(f"{distribution}: expected {expected}, found {actual}")
subprocess.run([sys.executable, "-m", "pip", "check"], check=True)

from transformers import AutoModel, AutoProcessor  # type: ignore[import-not-found]

print("AutoModel:", AutoModel.__name__)
print("AutoProcessor:", AutoProcessor.__name__)
print("jupyterhub-singleuser:", shutil.which("jupyterhub-singleuser"))
if shutil.which("jupyterhub-singleuser") is None:
    raise SystemExit("missing jupyterhub-singleuser")

for env_name in ("NOTEBOOK_DATA_ROOT", "CVAT_DATA_ROOT"):
    path = Path(os.environ[env_name])
    print(f"{env_name}={path} exists={path.exists()}")
    if not path.exists():
        raise SystemExit(f"missing mount: {path}")

token_path = Path(os.environ["HF_TOKEN_FILE"])
print(f"HF_TOKEN_FILE={token_path} exists={token_path.exists()}")
if not token_path.exists():
    raise SystemExit(f"missing Hugging Face token file: {token_path}")
