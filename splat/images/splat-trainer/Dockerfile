FROM nvidia/cuda:11.8.0-cudnn8-devel-ubuntu22.04@sha256:8f9dd0d09d3ad3900357a1cf7f887888b5b74056636cd6ef03c160c3cd4b1d95

# Base trainer image used by the split build flow.
# The thin patch image copies only the runtime script and entrypoint.

ENV DEBIAN_FRONTEND=noninteractive

# Torch wheels are tied to CUDA versions; keep this aligned with the trainer base image.
ARG TORCH_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu118

# Install the latest stable Nerfstudio release from its exact tag commit.
# Override at build time via: --build-arg NERFSTUDIO_GIT_REF=<commit|tag>
ARG NERFSTUDIO_GIT_REF=6b60855003011b2ca23c2fe3f8e2ca6314c69924

# Nerfstudio v1.1.5's published install and Docker contracts require this CUDA/Torch family.
ARG TORCH_VERSION=2.1.2+cu118
ARG TORCHVISION_VERSION=0.16.2+cu118
ARG NUMPY_VERSION=1.26.4
ARG PIP_VERSION=26.2.1
ARG SETUPTOOLS_VERSION=84.0.0
ARG WHEEL_VERSION=0.48.0
ARG AWS_CLI_VERSION=2.36.25
ARG AWS_CLI_X86_64_SHA256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8
ARG AWS_CLI_AARCH64_SHA256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168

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
    unzip \
    build-essential \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

RUN case "$(dpkg --print-architecture)" in \
      amd64) aws_arch=x86_64; aws_cli_sha256="${AWS_CLI_X86_64_SHA256}" ;; \
      arm64) aws_arch=aarch64; aws_cli_sha256="${AWS_CLI_AARCH64_SHA256}" ;; \
      *) echo "Unsupported AWS CLI architecture: $(dpkg --print-architecture)" >&2; exit 1 ;; \
    esac \
    && curl --fail --silent --show-error --location \
      "https://awscli.amazonaws.com/awscli-exe-linux-${aws_arch}-${AWS_CLI_VERSION}.zip" \
      --output /tmp/awscliv2.zip \
    && printf '%s  %s\n' "${aws_cli_sha256}" /tmp/awscliv2.zip > /tmp/awscliv2.sha256 \
    && sha256sum --check --strict /tmp/awscliv2.sha256 \
    && unzip -q /tmp/awscliv2.zip -d /tmp \
    && /tmp/aws/install \
    && aws --version \
    && rm -rf /tmp/aws /tmp/awscliv2.zip /tmp/awscliv2.sha256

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
    "pyyaml==6.0.5" \
    && pip install --no-cache-dir \
    "torch==${TORCH_VERSION}" "torchvision==${TORCHVISION_VERSION}" --index-url ${TORCH_CUDA_INDEX_URL} \
    && pip install --no-cache-dir \
    "git+https://github.com/nerfstudio-project/nerfstudio.git@${NERFSTUDIO_GIT_REF}" \
    # Nerfstudio v1.1.5 pins opencv-python-headless 4.10.0.84 and its published image
    # retains NumPy <2; keep both OpenCV variants on that compatible ABI.
    && pip install --no-cache-dir --force-reinstall \
    "numpy==${NUMPY_VERSION}" \
    "opencv-python==4.10.0.84" \
    "opencv-python-headless==4.10.0.84" \
    "setuptools==${SETUPTOOLS_VERSION}"

# Torch 2.1's extension loader imports the removed Setuptools pkg_resources module.
# Backport its public packaging import without changing the qualified Torch/CUDA family.
COPY patch_torch_cpp_extension.py /opt/splat/scripts/patch_torch_cpp_extension.py
COPY patch_nerfstudio_checkpoint.py /opt/splat/scripts/patch_nerfstudio_checkpoint.py
RUN python3 /opt/splat/scripts/patch_torch_cpp_extension.py \
    && python3 -c "import torch.utils.cpp_extension" \
    && python3 /opt/splat/scripts/patch_nerfstudio_checkpoint.py

# Sanity check: ensure Nerfstudio imports and its core script modules are present.
RUN python3 -c "import nerfstudio; print('nerfstudio import ok')" \
    && python3 -c "import importlib; importlib.import_module('nerfstudio.scripts.process_data'); importlib.import_module('nerfstudio.scripts.train'); print('nerfstudio scripts ok')"

WORKDIR /work
