#!/bin/bash
# Install the SAM3 runtime, then run the revised worker on segment 20 of stream 0 with a
# smaller track window. The Job in job.yaml runs this file.
set -eu
mkdir -p /work/runtime
env | grep -E '^(NVIDIA|CUDA)' || true
ls -l /dev/nvidia* || true
nvidia-smi || true
tar -xzf /work/sam3-runtime.tar.gz -C /work/runtime
python -m pip install --no-cache-dir --no-deps /work/runtime
python -m pip install --no-cache-dir 'timm>=1.0.17' 'ftfy==6.1.1' 'iopath>=0.1.10' 'einops>=0.8.1' 'pycocotools>=2.0.10' 'zstandard>=0.25.0'
python /scripts/worker.py
