ARG COLMAP_BASE_IMAGE=colmap/colmap:20260427.6785@sha256:187ca5ec98e55ed8fbec5f43f9d8f78b7a322b3b7413356634191f7a43c1efcf

# The geometry audit loads this helper for its projection arithmetic. The compiler stays in this
# stage, and the same base keeps the C library of the runtime image.
FROM ${COLMAP_BASE_IMAGE} AS projection-helper
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*
COPY images/colmap-runner/build_projection_helper.sh /src/build_projection_helper.sh
COPY python/ingestion/workflows/splat_projection.c /src/splat_projection.c
RUN mkdir -p /out \
    && CC=gcc sh /src/build_projection_helper.sh /src/splat_projection.c /out/splat_projection.so

FROM ${COLMAP_BASE_IMAGE}

# Runtime image used by the COLMAP job template.
# The runner extends stable COLMAP 4.0.4 with:
# - the current frame-extractor source under `scripts/`
# - `rsync` for PVC -> local scratch staging
# - stdin-safe ffmpeg image validation used by the successful `20260318-ptest5` rerun

ENV DEBIAN_FRONTEND=noninteractive
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics
ENV QT_QPA_PLATFORM=offscreen
ENV QT_OPENGL=egl

# Login shells reset PATH. Keep the selected solver available at the runner's
# existing command path and make its transitive libraries visible to the loader.
RUN if [ -x /opt/colmap-gpu/bin/colmap ]; then \
      ln -sf /opt/colmap-gpu/bin/colmap /usr/local/bin/colmap && \
      ln -sf /opt/colmap-gpu/bin/gpu_solver_capabilities /usr/local/bin/gpu_solver_capabilities && \
      printf '%s\n' /opt/colmap-gpu/lib /opt/colmap-gpu/lib64 \
        > /etc/ld.so.conf.d/colmap-gpu.conf && \
      ldconfig && gpu_solver_capabilities; \
    fi

ARG AWS_CLI_VERSION=2.36.25
ARG AWS_CLI_X86_64_SHA256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8
ARG AWS_CLI_AARCH64_SHA256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168

RUN apt-get update \
    && mkdir -p /tmp/apt-cache/partial \
    && apt-get -o dir::cache::archives=/tmp/apt-cache install -y --no-install-recommends \
    ffmpeg \
    python3 \
    python3-pip \
    curl \
    rsync \
    unzip \
    libegl1 \
    libgl1 \
    libgl1-mesa-dri \
    libglx0 \
    libglu1-mesa \
    libice6 \
    libsm6 \
    libx11-6 \
    libx11-xcb1 \
    libxext6 \
    libxfixes3 \
    libxkbcommon0 \
    libxkbcommon-x11-0 \
    libxrandr2 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/* /tmp/apt-cache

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
    && /tmp/aws/install --update \
    && aws --version \
    && rm -rf /tmp/aws /tmp/awscliv2.zip /tmp/awscliv2.sha256

# The guided matching and held-out audit stages use NumPy. Admission binds loss masks with Pillow.
RUN PIP_ROOT_USER_ACTION=ignore python3 -m pip install --break-system-packages --no-cache-dir \
    pyyaml==6.0.3 \
    numpy==2.5.5 \
    pillow==13.0.0

# Build context is `splat/` (the checked-in in-cluster image-build workflow stages it there).
COPY configs/colmap.yaml /opt/splat/configs/colmap.yaml
COPY images/splat-trainer/pipeline_common.sh /opt/splat/bin/pipeline_common.sh
COPY images/colmap-runner/colmap_input_acquisition.sh /opt/splat/bin/colmap_input_acquisition.sh
COPY images/colmap-runner/colmap_image_preflight.sh /opt/splat/bin/colmap_image_preflight.sh
COPY images/colmap-runner/colmap_output_helpers.sh /opt/splat/bin/colmap_output_helpers.sh
COPY images/colmap-runner/colmap_reconstruction_helpers.sh /opt/splat/bin/colmap_reconstruction_helpers.sh
COPY images/colmap-runner/run_colmap.sh /opt/splat/bin/run_colmap.sh
COPY images/colmap-runner/run_colmap_phase.sh /opt/splat/bin/run_colmap_phase.sh
COPY scripts/ /opt/splat/scripts/
COPY python/ /opt/splat/python/
ENV PYTHONPATH="/opt:/opt/splat/python"
COPY --from=projection-helper /out/splat_projection.so /opt/splat/lib/splat_projection.so
ENV SPLAT_PROJECTION_LIBRARY=/opt/splat/lib/splat_projection.so
RUN python3 -m splat.scripts.extract_video_frames --help >/dev/null \
    && python3 -m splat.scripts.colmap_ba_input --help >/dev/null \
    && python3 -m splat.scripts.colmap_ba_restore --help >/dev/null \
    && python3 -m splat.scripts.colmap_feature_checkpoint --help >/dev/null \
    && python3 -m splat.scripts.colmap_checkpoint_files --help >/dev/null \
    && python3 -m splat.scripts.colmap_mapping_database --help >/dev/null \
    && python3 -m splat.scripts.colmap_model_delta --help >/dev/null \
    && python3 -m ingestion.workflows.splat_camera_registration --help >/dev/null \
    && python3 -m ingestion.workflows.splat_geometry --help >/dev/null \
    && python3 -m ingestion.workflows.splat_guided_matching --help >/dev/null \
    && python3 -m ingestion.workflows.splat_fixed_pose --help >/dev/null \
    && python3 -m ingestion.workflows.splat_holdout_audit --help >/dev/null \
    && python3 -m ingestion.workflows.splat_ground_admission --help >/dev/null \
    && python3 -m ingestion.workflows.splat_ground_phases --help >/dev/null \
    && python3 -c "import PIL.Image" \
    && python3 -c "import ctypes, os; assert ctypes.CDLL(os.environ['SPLAT_PROJECTION_LIBRARY']).splat_projection_abi() == 1"

RUN chmod +x /opt/splat/bin/run_colmap.sh /opt/splat/scripts/extract_video_frames.py

WORKDIR /work
ENTRYPOINT ["/opt/splat/bin/run_colmap.sh"]
