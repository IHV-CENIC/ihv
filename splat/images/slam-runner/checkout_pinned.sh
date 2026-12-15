#!/bin/sh
# Purpose: Clone one repository at a pinned commit for an image build.
# Usage: checkout_pinned.sh DIR URL COMMIT
# Inputs/outputs: Clones URL into DIR, checks out COMMIT and its submodules.
# Exit behavior: Fails unless HEAD equals COMMIT after the checkout.
set -eu
git clone -q "$2" "$1"
git -C "$1" checkout -q "$3"
test "$(git -C "$1" rev-parse HEAD)" = "$3"
git -C "$1" submodule update -q --init --recursive
