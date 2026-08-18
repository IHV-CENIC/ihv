FROM colmap/colmap:20231022.10

# Runtime image used by the COLMAP job template.
# The currently validated tag lineage is the `20260326-colmapfix8` rebuild, which includes:
# - the current frame-extractor source under `scripts/`
# - `rsync` for PVC -> local scratch staging
# - stdin-safe ffmpeg image validation used by the successful `20260318-ptest5` rerun

ENV DEBIAN_FRONTEND=noninteractive
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics
ENV QT_QPA_PLATFORM=offscreen
ENV QT_OPENGL=egl

RUN apt-get update \
    && mkdir -p /tmp/apt-cache/partial \
    && apt-get -o dir::cache::archives=/tmp/apt-cache install -y --no-install-recommends \
    awscli \
    ffmpeg \
    python3 \
    python3-pip \
    rsync \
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

RUN python3 -m pip install --no-cache-dir pyyaml==6.0.3

# Build context is `splat/` (the checked-in in-cluster image-build workflow stages it there).
COPY configs/colmap.yaml /opt/splat/configs/colmap.yaml
COPY images/splat-trainer/pipeline_common.sh /opt/splat/bin/pipeline_common.sh
COPY images/colmap-runner/colmap_input_acquisition.sh /opt/splat/bin/colmap_input_acquisition.sh
COPY images/colmap-runner/colmap_image_preflight.sh /opt/splat/bin/colmap_image_preflight.sh
COPY images/colmap-runner/colmap_output_helpers.sh /opt/splat/bin/colmap_output_helpers.sh
COPY images/colmap-runner/colmap_reconstruction_helpers.sh /opt/splat/bin/colmap_reconstruction_helpers.sh
COPY images/colmap-runner/run_colmap.sh /opt/splat/bin/run_colmap.sh
COPY scripts/extract_video_frames.py /opt/splat/scripts/extract_video_frames.py

RUN chmod +x /opt/splat/bin/run_colmap.sh /opt/splat/scripts/extract_video_frames.py

WORKDIR /work
ENTRYPOINT ["/opt/splat/bin/run_colmap.sh"]
