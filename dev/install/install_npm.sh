#!/bin/sh
set -eu

# Purpose: Install the pinned npm release over the npm that the Node base image ships.
# Usage: sh dev/install/install_npm.sh
# Pin: npm_version below is the one npm pin of the frontend and better-auth images.
# Side effects: Replaces the global npm under the Node prefix.
# Exit behavior: Exits 2 when given arguments, because this file holds the pin. Fails on install
#   errors or when the installed npm reports another version.

npm_version=12.0.2

if [ "$#" -ne 0 ]; then
    echo "install_npm.sh takes no arguments. Its pin is in the file." >&2
    exit 2
fi

npm install --global "npm@${npm_version}"
test "$(npm --version)" = "${npm_version}"
