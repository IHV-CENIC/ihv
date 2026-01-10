FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

# Install CUDA libraries for GPU-accelerated COLMAP features
# COLMAP can use CUDA for:
# - GPU-accelerated feature extraction (SiftGPU)
# - GPU-accelerated feature matching
# - Dense reconstruction (optional)
#
# Note: This adds ~500MB to the image but enables significantly faster processing
# when COLMAP jobs are scheduled on GPU nodes.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    gnupg \
    && curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64/3bf863cc.pub | gpg --dearmor -o /usr/share/keyrings/cuda-archive-keyring.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/cuda-archive-keyring.gpg] https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64/ /" > /etc/apt/sources.list.d/cuda-ubuntu2204-x86_64.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
    colmap \
    python3 \
    python3-pip \
    awscli \
    ffmpeg \
    cuda-cudart-11-8 \
    cuda-nvcc-11-8 \
    libcudnn8 \
    libcublas-11-8 \
    libcufft-11-8 \
    libcurand-11-8 \
    libcusparse-11-8 \
    libcusolver-11-8 \
    && rm -rf /var/lib/apt/lists/*

# Set CUDA environment variables
ENV PATH=/usr/local/cuda-11.8/bin:${PATH}
ENV LD_LIBRARY_PATH=/usr/local/cuda-11.8/lib64:${LD_LIBRARY_PATH}
ENV CUDA_HOME=/usr/local/cuda-11.8

RUN python3 -m pip install --no-cache-dir pyyaml

# Build context is `splat/` (see `splat/scripts/build_push.sh`)
COPY configs/colmap.yaml /opt/splat/configs/colmap.yaml
COPY images/colmap-runner/run_colmap.sh /opt/splat/bin/run_colmap.sh
COPY scripts/extract_video_frames.py /opt/splat/scripts/extract_video_frames.py

RUN chmod +x /opt/splat/bin/run_colmap.sh /opt/splat/scripts/extract_video_frames.py

WORKDIR /work
ENTRYPOINT ["/opt/splat/bin/run_colmap.sh"]
