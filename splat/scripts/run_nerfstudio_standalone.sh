#!/usr/bin/env bash
set -euo pipefail

# Run a standalone Nerfstudio preprocessing + nerfacto training pass from already staged input.
#
# Expected environment:
#   RUN_ID             logical run identifier used for timestamps and output metadata
#   NS_INPUT_KIND      images | video
#   NS_METHOD          Nerfstudio method (default: nerfacto)
#   NS_PROCESS_ARGS    optional shell-split extra args for ns-process-data
#   NS_TRAIN_ARGS      optional shell-split extra args for ns-train
#
# Optional path overrides (defaults target the shared scratch volume from the Job template):
#   LOCAL_INPUT_DIR, NS_DATASET_DIR, NS_OUTPUT_DIR, NS_LOGS_DIR, STATUS_FILE

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
asset_dir="${NERFSTUDIO_ASSET_DIR:-${script_dir}}"
pipeline_common_path="${asset_dir}/pipeline_common.sh"
nerfstudio_helper_path="${asset_dir}/nerfstudio_helpers.sh"

if [[ ! -f "${pipeline_common_path}" ]]; then
	pipeline_common_path="${script_dir}/../images/splat-trainer/pipeline_common.sh"
fi
if [[ ! -f "${nerfstudio_helper_path}" ]]; then
	nerfstudio_helper_path="${script_dir}/../images/splat-trainer/nerfstudio_helpers.sh"
fi

# shellcheck source=../images/splat-trainer/pipeline_common.sh
source "${pipeline_common_path}"
# shellcheck source=../images/splat-trainer/nerfstudio_helpers.sh
source "${nerfstudio_helper_path}"

STATUS_FILE="${STATUS_FILE:-/status/train.status}"

write_status_on_exit() {
	local status=$?
	mkdir -p "$(dirname "${STATUS_FILE}")"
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

	export WORK_DIR="${WORK_DIR:-$(dirname "${logs_dir}")}"
	mkdir -p "$dataset_dir" "$output_dir" "$logs_dir"
	require RUN_ID

	write_versions_json "${logs_dir%/}/versions.json"
	write_versions_json "${output_dir%/}/metadata/versions.json"

	case "$input_kind" in
	images)
		verify_image_inputs "$input_root"
		input_path="$input_root"
		ns_process_args=(images --data "$input_path" --output-dir "$dataset_dir")
		;;
	video)
		input_path="$(find_single_video_file "$input_root")"
		ns_process_args=(video --data "$input_path" --output-dir "$dataset_dir")
		;;
	*)
		die "Unsupported NS_INPUT_KIND: ${input_kind} (expected images or video)"
		;;
	esac

	if [[ -n "${NS_PROCESS_ARGS:-}" ]]; then
		read -r -a ns_process_args_extra <<<"${NS_PROCESS_ARGS}"
		ns_process_args+=("${ns_process_args_extra[@]}")
	fi

	log "Running ns-process-data ${input_kind} from ${input_path}"
	t0=$SECONDS
	if ns_process_data "${ns_process_args[@]}" 2>&1 | tee "${logs_dir%/}/ns-process-data.log"; then
		:
	else
		local ns_process_status=${PIPESTATUS[0]}
		report_failure_context "ns-process-data" "$ns_process_status" "$logs_dir"
		return "$ns_process_status"
	fi
	timing_log "ns_process_data_standalone" "$((SECONDS - t0))"

	if [[ -n "${NS_TRAIN_ARGS:-}" ]]; then
		read -r -a ns_train_args <<<"${NS_TRAIN_ARGS}"
	fi

	log "Running ns-train ${ns_method} dataset=${dataset_dir} output=${output_dir}"
	t0=$SECONDS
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