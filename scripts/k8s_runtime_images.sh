#!/usr/bin/env bash

# Canonical third-party images used by Kubernetes operator checks and rendered build jobs.
# Callers may override a value for a controlled test, while production defaults stay immutable.
: "${K8S_CURL_IMAGE:=curlimages/curl:8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13}"
: "${K8S_GIT_CLONE_IMAGE:=alpine/git:2.54.0@sha256:a299a963fbe31628ab481ca42907bcf0691d004f86734c02638abdf513691d42}"
export K8S_CURL_IMAGE K8S_GIT_CLONE_IMAGE
