#!/bin/sh
set -eu

# Purpose: Stage the complete COLMAP build context without deleting caller-owned files.
# Usage: stage_colmap_context.sh <repository-root> <empty-destination>
# Inputs: A source checkout. Output: Dockerfile and its runtime dependencies.
# Exit behavior: Fails if the destination is not empty or a required source is missing.
source_root="$1"
destination="$2"
mkdir -p "$destination"
if [ -n "$(ls -A "$destination")" ]; then
    echo "COLMAP context destination must be empty: $destination" >&2
    exit 2
fi
for relative in \
    configs/colmap.yaml \
    images/colmap-runner/Dockerfile \
    images/colmap-runner/Dockerfile.gpu-solvers \
    images/colmap-runner/gpu_solver_capabilities.cc \
    images/colmap-runner/build_projection_helper.sh \
    images/colmap-runner/colmap_input_acquisition.sh \
    images/colmap-runner/colmap_image_preflight.sh \
    images/colmap-runner/colmap_output_helpers.sh \
    images/colmap-runner/colmap_reconstruction_helpers.sh \
    images/colmap-runner/run_colmap.sh \
    images/colmap-runner/run_colmap_phase.sh \
    images/splat-trainer/pipeline_common.sh \
    scripts/extract_video_frames.py \
    scripts/colmap_ba_input.py \
    scripts/colmap_ba_restore.py \
    scripts/colmap_feature_checkpoint.py \
    scripts/colmap_checkpoint_files.py \
    scripts/colmap_mapping_database.py \
    scripts/colmap_mapping_handoff.py \
    scripts/colmap_model_delta.py \
    scripts/cli_utils.py; do
    mkdir -p "$destination/$(dirname "$relative")"
    cp "$source_root/splat/$relative" "$destination/$relative"
done
mkdir -p "$destination/dev/install"
cp "$source_root/dev/install/install_aws_cli.sh" "$destination/dev/install/install_aws_cli.sh"
mkdir -p "$destination/python/common/config" "$destination/python/common/io"
cp "$source_root/common/config/__init__.py" "$destination/python/common/config/__init__.py"
cp "$source_root/common/io/file_hashes.py" "$destination/python/common/io/file_hashes.py"
cp "$source_root/common/io/subprocess_helpers.py" "$destination/python/common/io/subprocess_helpers.py"
mkdir -p "$destination/python/ingestion/workflows"
cp "$source_root/ingestion/workflows/splat_camera_registration.py" \
    "$source_root/ingestion/workflows/splat_colmap_inputs.py" \
    "$source_root/ingestion/workflows/splat_fixed_pose.py" \
    "$source_root/ingestion/workflows/splat_geometry.py" \
    "$source_root/ingestion/workflows/splat_ground_admission.py" \
    "$source_root/ingestion/workflows/splat_ground_phases.py" \
    "$source_root/ingestion/workflows/splat_guided_matching.py" \
    "$source_root/ingestion/workflows/splat_holdout_audit.py" \
    "$source_root/ingestion/workflows/splat_projection.c" \
    "$source_root/ingestion/workflows/splat_seed_fill.py" \
    "$source_root/ingestion/workflows/splat_training_overlay.py" \
    "$source_root/ingestion/workflows/splat_training_subset.py" \
    "$destination/python/ingestion/workflows/"
cp "$destination/images/colmap-runner/Dockerfile" "$destination/Dockerfile"
