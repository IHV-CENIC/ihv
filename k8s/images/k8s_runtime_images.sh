#!/usr/bin/env bash

# Canonical images used by Kubernetes operator checks and rendered build jobs. Callers may
# override exported values. Existing image versions and digest pins stay unchanged.
: "${K8S_CURL_IMAGE:=curlimages/curl:8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13}"
: "${K8S_GIT_CLONE_IMAGE:=alpine/git:2.54.0@sha256:a299a963fbe31628ab481ca42907bcf0691d004f86734c02638abdf513691d42}"
: "${K8S_AWS_CLI_IMAGE:=public.ecr.aws/aws-cli/aws-cli:2.36.25}"
: "${K8S_BUILD_TOOLS_IMAGE:=alpine:3.24}"
: "${KANIKO_IMAGE:=gcr.io/kaniko-project/executor:v1.24.0-slim}"
export K8S_CURL_IMAGE K8S_GIT_CLONE_IMAGE KANIKO_IMAGE
export K8S_AWS_CLI_IMAGE K8S_BUILD_TOOLS_IMAGE

# image_archive_publisher_default_image returns the immutable repo-owned image used to publish
# OCI archives produced by in-cluster builds.
image_archive_publisher_default_image() {
	printf '%s\n' \
		'gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-image-archive-publisher@sha256:dc76ab8fc0fce33431476a1b431e1456f6b153758f50ae019a61fa91659a8707'
}
