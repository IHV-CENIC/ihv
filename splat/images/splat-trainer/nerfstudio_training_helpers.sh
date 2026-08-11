#!/usr/bin/env bash

# Purpose: Configure and execute one Nerfstudio training run against a prepared dataset.
# Usage: Source pipeline_common.sh, nerfstudio_command_helpers.sh, and
#   nerfstudio_output_helpers.sh before invoking these helpers from run_train.sh.
# Environment: NS_METHOD, NS_EXPERIMENT_NAME, NS_TIMESTAMP, NS_TRAIN_ARGS,
#   SAVE_CHECKPOINT_INTERVAL, MAX_NUM_CHECKPOINTS, and DISABLE_TORCH_COMPILE_ON_OLD_GPUS
#   configure training execution.
# Inputs/outputs: Reads a prepared dataset and writes the configured Nerfstudio output tree plus
#   train.log beneath the supplied log directory.
# Side effects: Probes ns-train help and GPU capability, may disable Torch compilation for an old
#   GPU, and executes the required training command.
# Exit behavior: Propagates required training failures after recording focused failure context;
#   unsupported checkpoint flags and unavailable GPU probes retain their successful fallbacks.
# Notes: Dataset preparation lives in nerfstudio_dataset_helpers.sh; optional exports live in
#   nerfstudio_export_helpers.sh; uploads and cleanup live in nerfstudio_output_helpers.sh.

# configure_nerfstudio_torch_runtime disables compiled Torch paths on pre-sm70 GPUs.
configure_nerfstudio_torch_runtime() {
	if [[ "${DISABLE_TORCH_COMPILE_ON_OLD_GPUS:-1}" != "1" ]]; then
		return 0
	fi

	# Torch 2.x may route some Nerfstudio ops through torch.compile/Inductor (Triton), which
	# requires GPUs with CUDA capability >= 7.0. Keep older GPUs on the eager execution path.
	local disable_compile
	disable_compile="$(python3 -c 'import sys
try:
  import torch
  if not torch.cuda.is_available():
    print(0); sys.exit(0)
  major, minor = torch.cuda.get_device_capability(0)
  print(1 if major < 7 else 0)
except Exception:
  print(0)
')"
	if [[ "${disable_compile}" == "1" ]]; then
		log "Detected GPU compute capability < 7.0; disabling torch compile (TORCHDYNAMO_DISABLE=1)"
		export TORCHDYNAMO_DISABLE=1
		export TORCHINDUCTOR_DISABLE=1
	fi
}

# run_nerfstudio_training selects checkpoint flags and executes the required ns-train command.
# Args:
#   $1: prepared Nerfstudio dataset directory
#   $2: Nerfstudio output directory
#   $3: log directory
run_nerfstudio_training() {
	local dataset_dir="$1"
	local output_dir="$2"
	local logs_dir="$3"
	local ns_method="${NS_METHOD:-splatfacto}"
	local experiment_name="${NS_EXPERIMENT_NAME:-${SCENE_ID:-scene}}"
	local timestamp="${NS_TIMESTAMP:-${RUN_ID:-run}}"

	local checkpoint_interval="${SAVE_CHECKPOINT_INTERVAL:-5000}"
	local max_checkpoints="${MAX_NUM_CHECKPOINTS:-3}"
	local checkpoint_args=()

	if [[ -n "$checkpoint_interval" && "$checkpoint_interval" != "0" ]]; then
		log "Enabling periodic checkpoints: interval=${checkpoint_interval}, max_num=${max_checkpoints}"
		# NERFSTUDIO_GIT_REF is overrideable at build time, and different refs expose different
		# checkpoint flag spellings. Probe the active ns-train build once before execution.
		local help_out
		help_out="$(ns_train "$ns_method" --help 2>&1 || true)"

		mapfile -t checkpoint_args < <(
			resolve_nerfstudio_checkpoint_args "$help_out" "$checkpoint_interval" "$max_checkpoints"
		)
		if [[ ${#checkpoint_args[@]} -eq 0 ]]; then
			log "WARNING: could not detect a checkpoint flag in ns-train help; proceeding without periodic saves"
			checkpoint_args=()
		fi
	else
		log "Periodic checkpoints disabled (only final model will be saved)"
	fi

	configure_nerfstudio_torch_runtime

	log "Training Nerfstudio method=${ns_method} output_dir=${output_dir}"
	local t0=$SECONDS
	local ns_train_args=()
	if [[ -n "${NS_TRAIN_ARGS:-}" ]]; then
		read -r -a ns_train_args <<<"${NS_TRAIN_ARGS}"
	fi
	if ns_train "$ns_method" \
		--data "$dataset_dir" \
		--output-dir "$output_dir" \
		--experiment-name "$experiment_name" \
		--timestamp "$timestamp" \
		--viewer.quit-on-train-completion True \
		"${checkpoint_args[@]}" \
		"${ns_train_args[@]}" 2>&1 | tee "${logs_dir%/}/train.log"; then
		:
	else
		local ns_train_status=${PIPESTATUS[0]}
		report_failure_context "ns-train" "$ns_train_status" "$logs_dir"
		return "$ns_train_status"
	fi
	timing_log "ns_train" "$((SECONDS - t0))"
}
