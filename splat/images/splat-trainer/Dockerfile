FROM nvidia/cuda:11.8.0-cudnn8-devel-ubuntu22.04

# Base trainer image used by the split build flow.
# The thin patch image copies only the runtime script and entrypoint.

ENV DEBIAN_FRONTEND=noninteractive

# Torch wheels are tied to CUDA versions; keep this aligned with the trainer base image.
ARG TORCH_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu118

# Install Nerfstudio from GitHub; default is pinned for reproducible builds.
# Override at build time via: --build-arg NERFSTUDIO_GIT_REF=<commit|tag>
ARG NERFSTUDIO_GIT_REF=50e0e3c70c775e89333256213363badbf074f29d

# Pin torch/torchvision to a known-good pair to avoid API mismatches.
ARG TORCH_VERSION=2.1.2+cu118
ARG TORCHVISION_VERSION=0.16.2+cu118
ARG NUMPY_VERSION=1.26.4
ARG PIP_VERSION=26.2.1
ARG SETUPTOOLS_VERSION=80.10.2
ARG WHEEL_VERSION=0.48.0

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
    libglx0 \
    libglu1-mesa \
    libopengl0 \
    libglib2.0-0 \
    libx11-6 \
    libxext6 \
    libxrender1 \
    libxi6 \
    libxxf86vm1 \
    libxfixes3 \
    libxkbcommon0 \
    libxcb1 \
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

RUN pip install --no-cache-dir --upgrade \
    "pip==${PIP_VERSION}" \
    "setuptools==${SETUPTOOLS_VERSION}" \
    "wheel==${WHEEL_VERSION}"

RUN /usr/local/cuda/bin/nvcc --version \
    && pip install --no-cache-dir \
    "numpy==${NUMPY_VERSION}" \
    "pyyaml==6.0.3" \
    && pip install --no-cache-dir \
    "torch==${TORCH_VERSION}" "torchvision==${TORCHVISION_VERSION}" --index-url ${TORCH_CUDA_INDEX_URL} \
    && pip install --no-cache-dir \
    "git+https://github.com/nerfstudio-project/nerfstudio.git@${NERFSTUDIO_GIT_REF}" \
    # Nerfstudio 1.1.5 expects opencv-python-headless 4.10.0.84.
    # Keep the trainer image on the NumPy 1.26 line and match that exact OpenCV build.
    && pip install --no-cache-dir --force-reinstall \
    "numpy==${NUMPY_VERSION}" \
    "opencv-python==4.10.0.84" \
    "opencv-python-headless==4.10.0.84" \
    "setuptools==${SETUPTOOLS_VERSION}"

# Sanity check: ensure Nerfstudio imports and its core script modules are present.
RUN python3 -c "import nerfstudio; print('nerfstudio import ok')" \
    && python3 -c "import pkg_resources; import importlib; importlib.import_module('nerfstudio.scripts.process_data'); importlib.import_module('nerfstudio.scripts.train'); print('nerfstudio scripts ok')"

WORKDIR /work
