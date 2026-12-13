#!/bin/sh
set -eu

# Purpose: Compile the geometry projection helper with its strict arithmetic policy.
# Usage: build_projection_helper.sh <splat_projection.c> <output.so>
# Environment: CC selects the compiler (default: cc).
# Inputs/outputs: Reads the helper source and writes one shared library with the projection ABI.
# Side effects: None outside the output path.
# Exit behavior: Fails on any compiler warning. -ffp-contract=off keeps the separate multiply
#   and add steps, so the helper gives the same residuals as the scalar audit.
"${CC:-cc}" -std=c11 -O3 -shared -fPIC -ffp-contract=off -fno-math-errno \
    -Wall -Wextra -Werror "$1" -lm -o "$2"
