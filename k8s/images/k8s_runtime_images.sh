#!/usr/bin/env bash

# Canonical images used by Kubernetes operator checks and rendered build jobs. Callers may
# override exported values. Existing image versions and digest pins stay unchanged.
: "${K8S_CURL_IMAGE:=curlimages/curl:8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13}"
: "${K8S_GIT_CLONE_IMAGE:=alpine/git:2.54.0@sha256:a299a963fbe31628ab481ca42907bcf0691d004f86734c02638abdf513691d42}"
: "${K8S_AWS_CLI_IMAGE:=public.ecr.aws/aws-cli/aws-cli:2.36.25@sha256:d5b61bcb558149739b6d17410bdff21ec66518f3c921f0b8fc8ffa725f3f1b00}"
: "${K8S_BUILD_TOOLS_IMAGE:=alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf}"
: "${KANIKO_IMAGE:=gcr.io/kaniko-project/executor:v1.24.0-slim@sha256:fdc24a06d68513028a38b55255387fd76a3a6860060f9365dcaae2555747c7fa}"
# The debug variant has the busybox shell that the runtime build Job uses around crane.
: "${CRANE_IMAGE:=gcr.io/go-containerregistry/crane/debug:v0.22.1@sha256:e78770b31258a3846f878036d9c1f63fbe4c871f9f56990bf77fd95c013e3c1b}"
export K8S_CURL_IMAGE K8S_GIT_CLONE_IMAGE KANIKO_IMAGE CRANE_IMAGE
export K8S_AWS_CLI_IMAGE K8S_BUILD_TOOLS_IMAGE
