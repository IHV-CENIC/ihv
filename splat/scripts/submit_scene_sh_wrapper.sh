#!/bin/sh
# Minimal wrapper that avoids zsh; launches the bash-based submit_scene.sh.
# Usage:
#   SCENE_ID=... RUN_ID=... RUN_COLMAP=0 RUN_TRAIN=1 ./submit_scene_sh_wrapper.sh

set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

# shellcheck source=./splat/scripts/scene_env.sh
. "./scene_env.sh"

: "${SCENE_ID:?SCENE_ID is required}"
: "${RUN_ID:?RUN_ID is required}"

: "${RUN_COLMAP:=0}"
: "${RUN_TRAIN:=1}"
export RUN_COLMAP RUN_TRAIN

exec /bin/bash "${SCRIPT_DIR}/submit_scene.sh"
