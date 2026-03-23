FROM nvidia/cuda:12.1.1-cudnn8-devel-ubuntu22.04

# Runtime image used by the training job template.
# The checked-in package pins match the trainer rebuild path that produced
# `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/splat-trainer:20260319-trainfix2`,
# which is the image line validated after the `20260318-ptest5` COLMAP output replay.

ENV DEBIAN_FRONTEND=noninteractive

# Torch wheels are tied to CUDA versions; make this configurable at build time.
ARG TORCH_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu121

# Install Nerfstudio from GitHub; default is pinned for reproducible builds.
# Override at build time via: --build-arg NERFSTUDIO_GIT_REF=<commit|tag>
ARG NERFSTUDIO_GIT_REF=50e0e3c70c775e89333256213363badbf074f29d

# Pin torch/torchvision to a known-good pair to avoid API mismatches.
ARG TORCH_VERSION=2.1.2+cu121
ARG TORCHVISION_VERSION=0.16.2+cu121
ARG NUMPY_VERSION=1.26.4
ARG SETUPTOOLS_SPEC=<81

# Persist these into the runtime environment so the training job can write them into artifacts.
ENV TORCH_CUDA_INDEX_URL=${TORCH_CUDA_INDEX_URL}
ENV NERFSTUDIO_GIT_REF=${NERFSTUDIO_GIT_REF}
ENV CUDA_HOME=/usr/local/cuda
ENV PATH=/usr/local/cuda/bin:$PATH
ENV LD_LIBRARY_PATH=/usr/local/cuda/lib64:${LD_LIBRARY_PATH}
ENV FORCE_CUDA=1

RUN apt-get update \
    -o Acquire::Retries=5 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
    && apt-get install -y --no-install-recommends \
    -o Acquire::Retries=5 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
    ca-certificates \
    colmap \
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

# Use a dedicated venv so CLI entrypoints (ns-*) and imports are consistent.
RUN python3 -m venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH=/opt/venv/bin:$PATH

RUN pip install --no-cache-dir --upgrade pip setuptools wheel

RUN /usr/local/cuda/bin/nvcc --version \
    && pip install --no-cache-dir \
    "numpy==${NUMPY_VERSION}" \
    pyyaml \
    && pip install --no-cache-dir \
    "torch==${TORCH_VERSION}" "torchvision==${TORCHVISION_VERSION}" --index-url ${TORCH_CUDA_INDEX_URL} \
    && pip install --no-cache-dir \
    "git+https://github.com/nerfstudio-project/nerfstudio.git@${NERFSTUDIO_GIT_REF}" \
    && pip install --no-cache-dir --force-reinstall "numpy==${NUMPY_VERSION}" "setuptools${SETUPTOOLS_SPEC}"

# Sanity check: ensure Nerfstudio imports and its core script modules are present.
RUN python3 -c "import nerfstudio; print('nerfstudio import ok')" \
    && python3 -c "import pkg_resources; import importlib; importlib.import_module('nerfstudio.scripts.process_data'); importlib.import_module('nerfstudio.scripts.train'); print('nerfstudio scripts ok')"

COPY images/splat-trainer/run_train.sh /opt/splat/bin/run_train.sh
RUN chmod +x /opt/splat/bin/run_train.sh

WORKDIR /work
ENTRYPOINT ["/opt/splat/bin/run_train.sh"]
