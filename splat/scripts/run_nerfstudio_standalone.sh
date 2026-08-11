#!/usr/bin/env bash
set -euo pipefail

# Purpose: Run standalone Nerfstudio preprocessing and training from already staged input.
# Usage: Execute from the standalone Job with required RUN_ID and image/video inputs on scratch.
# Environment: RUN_ID, NS_INPUT_KIND, NS_METHOD, NS_PROCESS_ARGS, and NS_TRAIN_ARGS configure the
#   run; LOCAL_INPUT_DIR, NS_DATASET_DIR, NS_OUTPUT_DIR, NS_LOGS_DIR, and STATUS_FILE override paths.
# Inputs/outputs: Reads one staged image tree or video and writes a processed dataset, training
#   output, provenance, logs, completion marker, and the shared status file.
# Side effects: Invokes ns-process-data and ns-train and creates directories under mounted scratch.
# Exit behavior: Records success or failure from an EXIT trap and propagates preprocessing or
#   training failures after printing focused diagnostic context.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pipeline_common_path="${script_dir}/pipeline_common.sh"
nerfstudio_command_helpers_path="${script_dir}/nerfstudio_command_helpers.sh"
nerfstudio_output_helpers_path="${script_dir}/nerfstudio_output_helpers.sh"

# shellcheck source=./pipeline_common.sh
source "${pipeline_common_path}"
# shellcheck source=./nerfstudio_command_helpers.sh
source "${nerfstudio_command_helpers_path}"
# shellcheck source=./nerfstudio_output_helpers.sh
source "${nerfstudio_output_helpers_path}"

STATUS_FILE="${STATUS_FILE:-/status/train.status}"

write_status_on_exit() {
	local status=$?
	mkdir -p "$(dirname "${STATUS_FILE}")"
	# Emit a tiny status file from the EXIT trap so the surrounding Job/sidecars can distinguish a
	# clean train exit from a shell failure even when they only share the scratch volume.
	if [[ "$status" -eq 0 ]]; then
		printf 'success\n' >"${STATUS_FILE}"
	else
		printf 'failed\n' >"${STATUS_FILE}"
	fi
}

find_single_video_file() {
	local input_root="$1"
	local -a video_files=()

	mapfile -t video_files < <(find "$input_root" -type f \( -iname '*.mp4' \) | sort)
	if [[ "${#video_files[@]}" -eq 0 ]]; then
		die "No MP4 files found under ${input_root}"
	fi
	if [[ "${#video_files[@]}" -ne 1 ]]; then
		die "Expected exactly one MP4 under ${input_root}; found ${#video_files[@]}"
	fi

	printf '%s\n' "${video_files[0]}"
}

verify_image_inputs() {
	local input_root="$1"
	local first_image

	first_image="$(find "$input_root" -type f \( -iname '*.jpg' -o -iname '*.jpeg' \) -print -quit)"
	if [[ -z "$first_image" ]]; then
		die "No JPEG inputs found under ${input_root}"
	fi
	log "Verified staged JPEG input: ${first_image}"
}

run_nerfstudio_standalone() {
	local input_kind="${NS_INPUT_KIND:-images}"
	local ns_method="${NS_METHOD:-nerfacto}"
	local input_root="${LOCAL_INPUT_DIR:-/scratch/input/raw}"
	local dataset_dir="${NS_DATASET_DIR:-/scratch/workspace/dataset}"
	local output_dir="${NS_OUTPUT_DIR:-/scratch/output}"
	local logs_dir="${NS_LOGS_DIR:-/scratch/logs}"
	local run_id="${RUN_ID:-manual-run}"
	local experiment_name="${NS_EXPERIMENT_NAME:-standalone-${ns_method}}"
	local t0 input_path
	local -a ns_process_args=()
	local -a ns_train_args=()

	# Keep the helper scratch layout aligned with the mounted logs directory unless the caller
	# overrides WORK_DIR explicitly for local repro or alternate Job layouts.
	export WORK_DIR="${WORK_DIR:-$(dirname "${logs_dir}")}"
	mkdir -p "$dataset_dir" "$output_dir" "$logs_dir"
	require RUN_ID

	# Write build/runtime provenance next to both the live logs and the final output tree so later
	# debugging still has version metadata even if only one of those directories is uploaded.
	write_versions_json "${logs_dir%/}/versions.json"
	write_versions_json "${output_dir%/}/metadata/versions.json"

	case "$input_kind" in
	images)
		verify_image_inputs "$input_root"
		input_path="$input_root"
		# Keep the dataset input directory intact for image runs; Nerfstudio handles the frame layout
		# directly once the JPEG staging step has been validated.
		ns_process_args=(images --data "$input_path" --output-dir "$dataset_dir")
		;;
	video)
		# Video runs require a single concrete file because `ns-process-data video` does its own frame
		# extraction and does not accept a directory tree like the image workflow does.
		input_path="$(find_single_video_file "$input_root")"
		ns_process_args=(video --data "$input_path" --output-dir "$dataset_dir")
		;;
	*)
		die "Unsupported NS_INPUT_KIND: ${input_kind} (expected images or video)"
		;;
	esac

	if [[ -n "${NS_PROCESS_ARGS:-}" ]]; then
		# These env vars intentionally use shell-split semantics so submit wrappers can pass through
		# raw Nerfstudio flags without having to introduce another escaping format.
		read -r -a ns_process_args_extra <<<"${NS_PROCESS_ARGS}"
		ns_process_args+=("${ns_process_args_extra[@]}")
	fi

	log "Running ns-process-data ${input_kind} from ${input_path}"
	t0=$SECONDS
	# Preserve the real command exit status while still teeing logs to the shared scratch directory
	# for later upload/debugging.
	if ns_process_data "${ns_process_args[@]}" 2>&1 | tee "${logs_dir%/}/ns-process-data.log"; then
		:
	else
		local ns_process_status=${PIPESTATUS[0]}
		report_failure_context "ns-process-data" "$ns_process_status" "$logs_dir"
		return "$ns_process_status"
	fi
	timing_log "ns_process_data_standalone" "$((SECONDS - t0))"

	if [[ -n "${NS_TRAIN_ARGS:-}" ]]; then
		# Match the process-args behavior for training overrides so the Job wrapper can forward
		# arbitrary `ns-train` flags straight from environment configuration.
		read -r -a ns_train_args <<<"${NS_TRAIN_ARGS}"
	fi

	log "Running ns-train ${ns_method} dataset=${dataset_dir} output=${output_dir}"
	t0=$SECONDS
	# The train step uses the same tee/PIPESTATUS pattern so sidecars keep a full log even when
	# the training command fails before writing its completion marker.
	if ns_train "$ns_method" \
		--data "$dataset_dir" \
		--output-dir "$output_dir" \
		--experiment-name "$experiment_name" \
		--timestamp "$run_id" \
		--viewer.quit-on-train-completion True \
		"${ns_train_args[@]}" 2>&1 | tee "${logs_dir%/}/train.log"; then
		:
	else
		local ns_train_status=${PIPESTATUS[0]}
		report_failure_context "ns-train" "$ns_train_status" "$logs_dir"
		return "$ns_train_status"
	fi
	timing_log "ns_train_standalone" "$((SECONDS - t0))"

	touch "${output_dir%/}/.nerfstudio-job-complete"
	log "Standalone Nerfstudio job finished successfully"
}

trap write_status_on_exit EXIT
run_nerfstudio_standalone "$@"
