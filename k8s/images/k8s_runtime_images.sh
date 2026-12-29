#!/usr/bin/env bash

# Canonical images used by Kubernetes operator checks and rendered build jobs. Callers may
# override exported values. Existing image versions and digest pins stay unchanged.
: "${K8S_CURL_IMAGE:=curlimages/curl:8.24.0@sha256:7e4453d5b75226300a567e6b7b865d8c0da503d1550bbf5cd57849d69c8d9d4c}"
: "${K8S_GIT_CLONE_IMAGE:=alpine/git:2.56.1@sha256:6b1d697616ee661cada7b2eb3e46202087ccb6aa14cdee2b316b3cf0f2930d06}"
: "${K8S_AWS_CLI_IMAGE:=public.ecr.aws/aws-cli/aws-cli:2.44.9@sha256:74075ba6b5e397febb9a69e08c56edfae68dabe571fbad1f805ff3cbe4aec663}"
: "${K8S_BUILD_TOOLS_IMAGE:=alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e}"
: "${KANIKO_IMAGE:=gcr.io/kaniko-project/executor:v1.24.0-slim@sha256:fdc24a06d68513028a38b55255387fd76a3a6860060f9365dcaae2555747c7fa}"
# The debug variant has the busybox shell that the runtime build Job uses around crane.
: "${CRANE_IMAGE:=gcr.io/go-containerregistry/crane/debug:v0.22.1@sha256:e78770b31258a3846f878036d9c1f63fbe4c871f9f56990bf77fd95c013e3c1b}"
export K8S_CURL_IMAGE K8S_GIT_CLONE_IMAGE KANIKO_IMAGE CRANE_IMAGE
export K8S_AWS_CLI_IMAGE K8S_BUILD_TOOLS_IMAGE
