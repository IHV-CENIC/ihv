#!/bin/sh
# Read the manifest of one Splat trainer image with the registry credential. The Job in
# job.yaml runs this file.
set -euo pipefail
echo "Inspecting manifest..."
skopeo inspect --tls-verify=true --authfile /secrets/.dockerconfigjson docker://gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260113-1440-a4000sm86 >/dev/null
echo "OK"
