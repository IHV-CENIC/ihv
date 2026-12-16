#!/usr/bin/env bash
set -euo pipefail

# Purpose: Print the Dagster service manifest with its pinned image.
# Usage:
#   bash ingestion/deploy/dagster/scripts/render_dagster_manifest.sh | kubectl -n ihv-cenic diff -f -
#   bash ingestion/deploy/dagster/scripts/render_dagster_manifest.sh | kubectl -n ihv-cenic apply -f -
# Inputs: ingestion/deploy/dagster/k8s/dagster.yaml and the MAP_DAGSTER_IMAGE pin in
#   ingestion/deploy/runtime-images.env. The manifest names the image as __MAP_DAGSTER_IMAGE__ in the
#   run launcher job_image and in both Deployments.
# Outputs: The rendered manifest on stdout. stdout stays empty when the pin is not valid, so a
#   piped kubectl command gets no objects.
# Exit behavior: Exits 2 when the pin is missing, repeated, or mutable.

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
# shellcheck source=../../scripts/runtime_image_pins.sh
source "${root}/ingestion/deploy/scripts/runtime_image_pins.sh"
# shellcheck source=../../../../k8s/jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"

image="$(ingestion_runtime_image MAP_DAGSTER_IMAGE)" || exit $?
render_placeholder_template "${root}/ingestion/deploy/dagster/k8s/dagster.yaml" \
	MAP_DAGSTER_IMAGE "${image}"
