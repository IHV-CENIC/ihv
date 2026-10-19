#!/usr/bin/env bash

# Purpose: Export optional point-cloud, Gaussian-splat, and video artifacts after training.
# Usage: Source pipeline_common.sh, nerfstudio_command_helpers.sh, and
#   nerfstudio_output_helpers.sh before invoking this helper from run_train.sh.
# Environment: EXPORT_*, NS_METHOD, NS_EXPERIMENT_NAME, NS_TIMESTAMP, SCENE_ID, and RUN_ID
#   select export families, command arguments, and the completed training configuration.
# Inputs/outputs: Reads a completed Nerfstudio config.yml and writes optional artifacts beneath
#   the supplied output root's exports directory before attempting its configured S3 upload.
# Side effects: Executes optional ns-export/ns-render commands and may upload exported artifacts.
# Exit behavior: Export and export-upload failures are logged and remain best effort; absent
#   config.yml or disabled exports also succeed without changing training output.
# Notes: Required training execution lives in nerfstudio_training_helpers.sh; upload transport
#   and final output/log synchronization live in nerfstudio_output_helpers.sh.

# export_nerfstudio_artifacts runs every configured best-effort export after training.
# Args:
#   $1: Nerfstudio output directory containing the experiment tree
#   $2: output root beneath which the exports directory is created
export_nerfstudio_artifacts() {
	local output_dir="$1"
	local output_root="$2"

	if [[ "${EXPORT_ARTIFACTS:-1}" != "1" ]]; then
		return 0
	fi

	local ns_method="${NS_METHOD:-splatfacto}"
	local experiment_name="${NS_EXPERIMENT_NAME:-${SCENE_ID:-scene}}"
	local timestamp="${NS_TIMESTAMP:-${RUN_ID:-run}}"
	local config_path="${output_dir}/${experiment_name}/${ns_method}/${timestamp}/config.yml"

	log "Exporting additional artifacts..."
	if [[ ! -f "$config_path" ]]; then
		log "WARNING: config.yml not found at ${config_path}; skipping exports"
		return 0
	fi

	local export_dir="${output_root%/}/exports"
	mkdir -p "$export_dir"

	if [[ "${EXPORT_POINT_CLOUD:-1}" == "1" ]]; then
		log "Exporting point cloud..."
		local export_point_cloud_args=()
		if [[ -n "${EXPORT_POINT_CLOUD_ARGS:-}" ]]; then
			read -r -a export_point_cloud_args <<<"${EXPORT_POINT_CLOUD_ARGS}"
		fi
		ns_export pointcloud \
			--load-config "$config_path" \
			--output-dir "$export_dir" \
			"${export_point_cloud_args[@]}" 2>&1 | tee -a "${WORK_DIR:-/work}/logs/export-pointcloud.log" || log "Point cloud export failed"
	fi

	if [[ "${EXPORT_GAUSSIAN_SPLAT:-1}" == "1" && "$ns_method" == "splatfacto" ]]; then
		log "Exporting Gaussian splat..."
		local export_gaussian_splat_args=()
		if [[ -n "${EXPORT_GAUSSIAN_SPLAT_ARGS:-}" ]]; then
			read -r -a export_gaussian_splat_args <<<"${EXPORT_GAUSSIAN_SPLAT_ARGS}"
		fi
		ns_export gaussian-splat \
			--load-config "$config_path" \
			--output-dir "$export_dir" \
			"${export_gaussian_splat_args[@]}" 2>&1 | tee -a "${WORK_DIR:-/work}/logs/export-gaussian-splat.log" || log "Gaussian splat export failed"
	fi

	if [[ "${EXPORT_VIDEO:-0}" == "1" ]]; then
		log "Exporting video renders..."
		# ns-render requires a camera path; callers can replace the default through
		# EXPORT_VIDEO_ARGS when the file lives elsewhere.
		local export_video_args=()
		read -r -a export_video_args <<<"${EXPORT_VIDEO_ARGS:---camera-path-filename camera_path.json}"
		ns_render camera-path \
			--load-config "$config_path" \
			--output-path "${export_dir}/render.mp4" \
			"${export_video_args[@]}" 2>&1 | tee -a "${WORK_DIR:-/work}/logs/export-video.log" || log "Video export failed (camera path may be missing)"
	fi

	# Exported artifacts live outside NS_OUTPUT_DIR by default, so synchronize them explicitly.
	maybe_upload_s3 "$export_dir" "exports" || log "Export upload failed (continuing)"
}
