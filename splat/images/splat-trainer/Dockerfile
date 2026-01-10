FROM nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive

# Torch wheels are tied to CUDA versions; make this configurable at build time.
ARG TORCH_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu121

# Install Nerfstudio from GitHub; default is pinned for reproducible builds.
# Override at build time via: --build-arg NERFSTUDIO_GIT_REF=<commit|tag>
ARG NERFSTUDIO_GIT_REF=50e0e3c70c775e89333256213363badbf074f29d

# Persist these into the runtime environment so the training job can write them into artifacts.
ENV TORCH_CUDA_INDEX_URL=${TORCH_CUDA_INDEX_URL}
ENV NERFSTUDIO_GIT_REF=${NERFSTUDIO_GIT_REF}

RUN apt-get update \
    -o Acquire::Retries=5 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
    && apt-get install -y --no-install-recommends \
    -o Acquire::Retries=5 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
    ca-certificates \
    curl \
    ffmpeg \
    git \
    libgl1 \
    libglib2.0-0 \
    rsync \
    python3 \
    python3-pip \
    python3-venv \
    awscli \
    build-essential \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install --no-cache-dir \
    pyyaml \
    && python3 -m pip install --no-cache-dir \
    torch torchvision --index-url ${TORCH_CUDA_INDEX_URL} \
    && python3 -m pip install --no-cache-dir \
    "git+https://github.com/nerfstudio-project/nerfstudio.git@${NERFSTUDIO_GIT_REF}"

COPY images/splat-trainer/run_train.sh /opt/splat/bin/run_train.sh
RUN chmod +x /opt/splat/bin/run_train.sh

WORKDIR /work
ENTRYPOINT ["/opt/splat/bin/run_train.sh"]
