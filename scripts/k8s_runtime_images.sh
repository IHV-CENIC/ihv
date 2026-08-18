#!/usr/bin/env bash

# Canonical third-party images used by short-lived Kubernetes operator checks.
# Callers may override a value for a controlled test, while production defaults stay immutable.
: "${K8S_CURL_IMAGE:=curlimages/curl:8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13}"
export K8S_CURL_IMAGE
