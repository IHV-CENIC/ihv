#!/usr/bin/env bash
# Purpose: Prepare a checkout for `make lint`, `make build`, and `make test` in the ci-check image.
# Usage: k8s/ci/prepare_check_checkout.sh, from the repository root. CHECK_NPM_PACKAGES names
#   the npm package folders that the job uses, separated by spaces. Without it, the script
#   installs all four.
# Side effects: Links .venv and map/.venv to the image's environments, installs any requirement
#   that the checkout adds to them, and installs each named npm package from its lockfile.
# Exit: Nonzero when an install fails.
set -euo pipefail

ln -sfn /opt/venv .venv
ln -sfn /opt/dagster-venv map/.venv
# pip leaves a satisfied requirement alone, so an unchanged checkout installs nothing.
.venv/bin/pip install --quiet -r requirements.txt -r requirements-dev.txt
map/.venv/bin/pip install --quiet -r requirements-dagster.txt -r requirements-dev.txt
read -r -a packages <<<"${CHECK_NPM_PACKAGES:-. map/frontend map/better_auth splat/tools}"
for package in "${packages[@]}"; do
  npm ci --prefix "$package" --no-audit --no-fund
done
