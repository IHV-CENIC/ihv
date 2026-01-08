FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    colmap \
    python3 \
    python3-pip \
    awscli \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install --no-cache-dir pyyaml

# Build context is `splat/` (see `splat/scripts/build_push.sh`)
COPY configs/colmap.yaml /opt/splat/configs/colmap.yaml
COPY images/colmap-runner/run_colmap.sh /opt/splat/bin/run_colmap.sh

RUN chmod +x /opt/splat/bin/run_colmap.sh

WORKDIR /work
ENTRYPOINT ["/opt/splat/bin/run_colmap.sh"]
