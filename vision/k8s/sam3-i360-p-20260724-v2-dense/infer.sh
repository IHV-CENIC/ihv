#!/bin/bash
# Install the SAM3 runtime, then run the revised worker on the stream and the four segments
# of this completion index. The Job in job.yaml runs this file.
set -eu
mkdir -p /work/runtime
env | grep -E '^(NVIDIA|CUDA)' || true
ls -l /dev/nvidia* || true
nvidia-smi || true
tar -xzf /work/sam3-runtime.tar.gz -C /work/runtime
python -m pip install --no-cache-dir --no-deps /work/runtime
python -m pip install --no-cache-dir 'timm>=1.0.17' 'ftfy==6.1.1' 'iopath>=0.1.10' 'einops>=0.8.1' 'pycocotools>=2.0.10' 'zstandard>=0.25.0'
ordinal="${JOB_COMPLETION_INDEX:?}"
stream=$((ordinal % 2))
chunk=$((ordinal / 2))
start=$((chunk * 4))
end=$((start + 4))
if [ "$end" -gt 32 ]; then end=32; fi
export STREAM_INDEX="$stream" SEGMENT_START="$start" SEGMENT_END="$end"
echo "index=$ordinal stream=$stream segments=[$start,$end)"
python /scripts/worker.py
