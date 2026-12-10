FROM node:22-bookworm@sha256:8a34c4ab3ea2c5cd194f07e317b2a8f09461d3c8b05c4e34c8ccd56d56024c4d AS ui
WORKDIR /src
COPY . /src
RUN corepack enable && cd api/grpc-web && npm pack @chirpstack/chirpstack-api-grpc-web@4.19.0 --pack-destination /tmp \
    && tar -xzf /tmp/chirpstack-chirpstack-api-grpc-web-4.19.0.tgz --strip-components=1 \
    && cd /src/ui && pnpm install --frozen-lockfile && pnpm build

FROM rust:1.89-bookworm@sha256:948f9b08a66e7fe01b03a98ef1c7568292e07ec2e4fe90d88c07bb14563c84ff AS builder
ARG TARGETARCH
ENV CARGO_BUILD_JOBS=2
RUN apt-get update && apt-get install -y --no-install-recommends protobuf-compiler libprotobuf-dev clang libclang-dev cmake \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . /src
COPY --from=ui /src/ui/build /src/ui/build
RUN --mount=type=cache,id=ihv-chirpstack-registry,target=/usr/local/cargo/registry \
    --mount=type=cache,id=ihv-chirpstack-git,target=/usr/local/cargo/git \
    --mount=type=cache,id=ihv-chirpstack-target-${TARGETARCH},target=/src/target \
    cp -R /usr/include/google/protobuf /src/api/proto/google/ \
    && cargo test --locked -p lrwn --features crypto --test ihv_dev_status \
    && cargo test --locked -p chirpstack ihv_mqtt_sessions -- --test-threads=1 \
    && cargo test --locked -p chirpstack ihv_gateway_mqtt_sessions -- --test-threads=1 \
    && cargo test --locked -p chirpstack ihv_reception_order -- --test-threads=1 \
    && cargo build --locked --release -p chirpstack \
    && cp /src/target/release/chirpstack /usr/local/bin/ihv-chirpstack

FROM debian:bookworm-slim@sha256:88200866dfff7ea7f5cbcb6ec7c8a701889efe6fe859fe64d6990e4b07ea4171
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libssl3 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /usr/local/bin/ihv-chirpstack /usr/bin/chirpstack
USER nobody:nogroup
ENTRYPOINT ["/usr/bin/chirpstack"]
