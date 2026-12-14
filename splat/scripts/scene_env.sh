#!/usr/bin/env bash
set -euo pipefail

# Source this file before invoking the scene submission/verification helpers.
#
# This script is the canonical place where scene-level defaults become exported environment
# variables. Checked-in configs should stay scene-specific and secret-free; cluster secrets are
# loaded separately by `storage_env.sh` or by the job manifests themselves.
# The surrounding submit/verify scripts rely on this file to reconcile site-local defaults,
# checked-in scene YAML, and last-mile shell overrides into one exported scene environment.

# Optional: load site-local defaults (untracked). See `scripts/site_env.sh.example`.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# expand_env_value resolves ${VAR} references inside one string using the current environment.
# This lets scene YAML files use templates like `.../${RUN_ID}/` safely after defaults exist.
# Args:
#   $1: raw string value.
# Prints:
#   The expanded string value.
expand_env_value() {
	local value="$1"
	VALUE_TO_EXPAND="$value" python3 - <<'PY'
import os

print(os.path.expandvars(os.environ["VALUE_TO_EXPAND"]))
PY
}

# expand_scene_templates resolves env var references in the path-like scene exports after the
# final SCENE_ID/RUN_ID defaults are known.
expand_scene_templates() {
	local name raw expanded
	for name in S3_PREFIX_IN S3_PREFIX_IN_SOURCES S3_PREFIX_OUT; do
		raw="${!name:-}"
		if [[ -z "$raw" ]]; then
			continue
		fi
		expanded="$(expand_env_value "$raw")"
		printf -v "$name" '%s' "$expanded"
		export "${name?}"
	done
}

if [[ -f "${here}/site_env.sh" ]]; then
	# site_env.sh is intentionally untracked so one workstation or cluster can layer local defaults
	# on top of the checked-in scene config without committing secrets or machine-specific paths.
	# shellcheck disable=SC1091
	source "${here}/site_env.sh"
fi

# Load YAML defaults from `configs/scene.yaml` unless the caller points at a per-scene file via
# `SCENE_CONFIG_PATH`. Set `SCENE_CONFIG_OVERRIDE=1` to force YAML values to replace already-set
# environment variables.
# shellcheck source=./load_yaml_env.sh
source "${here}/load_yaml_env.sh"
SCENE_CONFIG_PATH="${SCENE_CONFIG_PATH:-${root}/configs/scene.yaml}"
SCENE_CONFIG_OVERRIDE="${SCENE_CONFIG_OVERRIDE:-0}"
load_yaml_env "${SCENE_CONFIG_PATH}" "${SCENE_CONFIG_OVERRIDE}"
# Load only resource defaults so partial scenes retain their existing path and image fallbacks.
load_yaml_env "${root}/configs/scene_resources.yaml"
load_yaml_env "${root}/configs/scene_defaults.yaml"

# Multi-source scene configs intentionally leave S3_PREFIX_IN empty and populate
# S3_PREFIX_IN_SOURCES instead. Clear any stale single-source export so the job
# renderer does not fall back to an old local-shell value.
if [[ -n "${S3_PREFIX_IN_SOURCES:-}" ]]; then
	# This reset is deliberate: a previous shell export for S3_PREFIX_IN should never leak into a
	# multi-source run just because the current YAML omitted the single-source field.
	S3_PREFIX_IN=""
	export S3_PREFIX_IN
fi

# Kubernetes
export K8S_NAMESPACE="${K8S_NAMESPACE:-}"
export PVC_NAME="${PVC_NAME:-}"

# Optional: image pull secret (only needed for private registries)
export IMAGE_PULL_SECRET_NAME="${IMAGE_PULL_SECRET_NAME:-}"

# Container images (set to your registry)
export COLMAP_IMAGE="${COLMAP_IMAGE:-}"
export TRAIN_IMAGE="${TRAIN_IMAGE:-}"

# Scene identifiers
export SCENE_ID="${SCENE_ID:-}"
export RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"

# S3 / Ceph
export S3_BUCKET="${S3_BUCKET:-}"

# Single-source mode: set S3_PREFIX_IN to a single S3 prefix unless the scene uses
# S3_PREFIX_IN_SOURCES instead.

# Multi-source mode: set S3_PREFIX_IN_SOURCES to a comma-separated list of S3 prefixes
# Example: "BLOCKS/H4/2026-1-7/mini/images/,BLOCKS/H4/2026-1-7/m3m/images/,BLOCKS/H4/2026-1-7/360/images/"
# Leave empty for single-source mode
export S3_PREFIX_IN_SOURCES="${S3_PREFIX_IN_SOURCES:-}"

export S3_PREFIX_IN="${S3_PREFIX_IN:-}"

export S3_PREFIX_OUT="${S3_PREFIX_OUT:-splat-artifacts/${SCENE_ID}/${RUN_ID}/}"
# Expand scene path templates only after the final SCENE_ID/RUN_ID defaults exist.
expand_scene_templates

# Optional: restrict which objects are downloaded from the source prefix before COLMAP.
# The default is JPEG-only so mixed-source trees do not stage TIFFs into COLMAP or Nerfstudio.
# Use comma-separated AWS CLI sync glob patterns to override, for example:
#   S3_SYNC_INCLUDE="*.JPG,*.jpg,*.JPEG,*.jpeg"
#   S3_SYNC_EXCLUDE="*.SRT,*.MP4"
export S3_SYNC_INCLUDE="${S3_SYNC_INCLUDE:-}"
export S3_SYNC_EXCLUDE="${S3_SYNC_EXCLUDE:-}"

# Optional: pass additional args through to nerfstudio commands.
# Default to building the 4x image cache Nerfstudio expects during training.
# Examples:
#   export NS_PROCESS_ARGS="--num-downscales 3"
#   export NS_TRAIN_ARGS="--max-num-iterations 100 --steps-per-save 50"
export NS_PROCESS_ARGS="${NS_PROCESS_ARGS:-}"
export NS_TRAIN_ARGS="${NS_TRAIN_ARGS:-}"

# Optional: Ceph S3 endpoint URL (leave empty for AWS default)
# NOTE: For Nautilus Ceph S3, prefer setting `S3_ENDPOINT_URL` in the Kubernetes Secret
# (so in-cluster Jobs automatically use the fast internal endpoint).
# Prefer setting this in the Kubernetes Secret (s3-credentials) as S3_ENDPOINT_URL.
# In-cluster (west/default, recommended): http://rook-ceph-rgw-nautiluss3.rook
# Outside-cluster: https://s3-west.nrp-nautilus.io
export S3_ENDPOINT_URL="${S3_ENDPOINT_URL:-}"

# Secret containing AWS creds (+ optional S3 endpoint)
export S3_SECRET_NAME="${S3_SECRET_NAME:-}"

# COLMAP preset (must exist in splat/configs/colmap.yaml)
export COLMAP_PRESET="${COLMAP_PRESET:-}"

# Optional: override matching mode independent of preset tuning.
# Allowed: sequential | exhaustive
# Leave empty to use the preset's default.
export COLMAP_MATCHING="${COLMAP_MATCHING:-}"

# Optional explicit source-pixel intrinsics for one camera model.
export COLMAP_CAMERA_PARAMS="${COLMAP_CAMERA_PARAMS:-}"
export COLMAP_MASK_PATH="${COLMAP_MASK_PATH:-}"
export COLMAP_RIG_CONFIG="${COLMAP_RIG_CONFIG:-}"
export COLMAP_EXTRA_PAIRS="${COLMAP_EXTRA_PAIRS:-}"
export COLMAP_MAPPER_USE_GPU="${COLMAP_MAPPER_USE_GPU:-0}"
export COLMAP_MAPPER_INPUT_PATH="${COLMAP_MAPPER_INPUT_PATH:-}"
export COLMAP_MAPPER_IMAGE_LIST="${COLMAP_MAPPER_IMAGE_LIST:-}"
export COLMAP_MAPPER_NUM_THREADS="${COLMAP_MAPPER_NUM_THREADS:-}"
export COLMAP_SNAPSHOT_FRAMES_FREQ="${COLMAP_SNAPSHOT_FRAMES_FREQ:-0}"
export COLMAP_SNAPSHOT_PATH="${COLMAP_SNAPSHOT_PATH:-}"

# Optional: select the SfM pipeline.
# Allowed: incremental | global
export COLMAP_SFM_MODE="${COLMAP_SFM_MODE:-}"

# Optional: skip COLMAP SfM if outputs already exist on the PVC (safe retries).
# FORCE_SFM=1 overrides and clears /work/colmap before rerun.
export SKIP_SFM_IF_PRESENT="${SKIP_SFM_IF_PRESENT:-}"
export FORCE_SFM="${FORCE_SFM:-}"

# Optional: checkpoint COLMAP partial outputs to S3 for preemption/retry safety.
# - COLMAP_S3_CHECKPOINT_AFTER_PHASES=1 uploads after each major COLMAP phase.
# - COLMAP_S3_CHECKPOINT_EVERY_SECONDS>0 uploads periodically.
export COLMAP_S3_CHECKPOINT_AFTER_PHASES="${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-}"
export COLMAP_S3_CHECKPOINT_EVERY_SECONDS="${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-}"

# Optional: downscale images before COLMAP SfM to reduce RAM/CPU.
# This downscales the images on the PVC (and the trainer will use the downscaled images).
# - Set COLMAP_DOWNSCALE_MAX_DIM to an integer max dimension (e.g., 1600)
# - Set COLMAP_DOWNSCALE_KEEP_ORIGINALS=1 to keep originals under /work/input/images_original
export COLMAP_DOWNSCALE_MAX_DIM="${COLMAP_DOWNSCALE_MAX_DIM:-}"
export COLMAP_DOWNSCALE_KEEP_ORIGINALS="${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-}"
export COLMAP_DOWNSCALE_JPEG_QUALITY="${COLMAP_DOWNSCALE_JPEG_QUALITY:-}"

# Optional: GPU count for COLMAP job (for GPU-accelerated feature extraction/matching).
#
# This controls *scheduling* (adds an `nvidia.com/gpu` request to the COLMAP Job). The
# presets in `splat/configs/colmap.yaml` control whether COLMAP *uses* the GPU.
#
# Override to 0 to force CPU-only COLMAP runs.
# Note: GPU-accelerated COLMAP requires a CUDA-enabled COLMAP build and a GPU-capable node.
export COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-}"

# Video frame extraction (if EXTRACT_VIDEO_FRAMES=1)
# Videos should be placed in /work/input/videos/ or downloaded from S3_PREFIX_IN_VIDEOS
export EXTRACT_VIDEO_FRAMES="${EXTRACT_VIDEO_FRAMES:-}"
export VIDEO_FPS="${VIDEO_FPS:-}"                       # Extract at specified fps (e.g., 1, 2, 5)
export VIDEO_FRAME_INTERVAL="${VIDEO_FRAME_INTERVAL:-}" # Or extract every Nth frame (e.g., 30)
export VIDEO_FRAME_QUALITY="${VIDEO_FRAME_QUALITY:-}" # JPEG quality (1-100)

# GPU count for trainer job
export TRAIN_GPU_COUNT="${TRAIN_GPU_COUNT:-}"
# GPU memory need of the trainer job in MiB. The scene node policy requires a GPU with at least
# this much memory through the nvidia.com/gpu.memory node label. 0 removes the requirement.
export TRAIN_GPU_MEMORY_MIB="${TRAIN_GPU_MEMORY_MIB:-}"
# Nerfstudio checkpoint saving
# Set SAVE_CHECKPOINT_INTERVAL to enable periodic checkpoint saving (in iterations)
# Example: 5000 = save every 5000 steps
# Leave empty or set to 0 to disable periodic checkpoints (only saves final model)
export SAVE_CHECKPOINT_INTERVAL="${SAVE_CHECKPOINT_INTERVAL:-}"

# Optional: periodically sync training outputs/logs to S3 during training.
export TRAIN_S3_CHECKPOINT_EVERY_SECONDS="${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-}"

# Maximum number of checkpoints to keep (older ones are auto-deleted)
export MAX_NUM_CHECKPOINTS="${MAX_NUM_CHECKPOINTS:-}"
# Optional: export additional artifacts beyond default Nerfstudio outputs
# Set EXPORT_ARTIFACTS=1 to enable automatic exports after training
export EXPORT_ARTIFACTS="${EXPORT_ARTIFACTS:-}"

# Control which artifacts to export (only if EXPORT_ARTIFACTS=1)
export EXPORT_POINT_CLOUD="${EXPORT_POINT_CLOUD:-}"       # Export point cloud (if supported)
export EXPORT_GAUSSIAN_SPLAT="${EXPORT_GAUSSIAN_SPLAT:-}" # Export Gaussian splat PLY (splatfacto)
export EXPORT_VIDEO="${EXPORT_VIDEO:-}"                   # Export rendered video (requires camera path)

# Optional: custom args for exports
export EXPORT_POINT_CLOUD_ARGS="${EXPORT_POINT_CLOUD_ARGS:-}"
export EXPORT_GAUSSIAN_SPLAT_ARGS="${EXPORT_GAUSSIAN_SPLAT_ARGS:-}"
export EXPORT_VIDEO_ARGS="${EXPORT_VIDEO_ARGS:-}"

# Optional: Node affinity for COLMAP job (e.g., prefer high-memory nodes)
# Leave empty to disable node affinity
# Example: export COLMAP_NODE_SELECTOR="node.kubernetes.io/instance-type=highmem"
export COLMAP_NODE_SELECTOR="${COLMAP_NODE_SELECTOR:-}"

# Optional: Node affinity for trainer job (e.g., specific GPU types)
# Leave empty to disable node affinity
# Example: export TRAIN_NODE_SELECTOR="nvidia.com/gpu.product=Tesla-V100"
export TRAIN_NODE_SELECTOR="${TRAIN_NODE_SELECTOR:-}"

export SCENE_CONFIG_LOADED=1
