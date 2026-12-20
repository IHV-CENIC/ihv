#!/usr/bin/env bash
# Purpose: Prepare a checkout for `make lint`, `make build`, and `make test` in the ci-check image.
# Usage: k8s/ci/prepare_check_checkout.sh, from the repository root.
# Side effects: Links .venv and map/.venv to the image's environments, installs any requirement
#   that the checkout adds to them, and installs each npm package that the checks use from its
#   lockfile.
# Exit: Nonzero when an install fails.
set -euo pipefail

ln -sfn /opt/venv .venv
ln -sfn /opt/dagster-venv map/.venv
# pip leaves a satisfied requirement alone, so an unchanged checkout installs nothing.
.venv/bin/pip install --quiet -r requirements.txt -r requirements-dev.txt
map/.venv/bin/pip install --quiet -r requirements-dagster.txt -r requirements-dev.txt
for package in . map/frontend map/better_auth splat/tools; do
  npm ci --prefix "$package" --no-audit --no-fund
done
