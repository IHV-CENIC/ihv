#!/usr/bin/env bash

# Purpose: Provide Nerfstudio command entrypoints and checkpoint-flag selection.
# Usage: Source this file after pipeline_common.sh before invoking Nerfstudio commands.
# Environment: Uses PATH and the active Python environment to resolve Nerfstudio entrypoints.
# Inputs/outputs: Accepts command arguments and ns-train help text; prints selected checkpoint
#   arguments one per line for safe mapfile consumption.
# Side effects: Executes the requested Nerfstudio console script or Python module.
# Exit behavior: Propagates the selected Nerfstudio command's exit status; an unsupported
#   checkpoint flag set produces no arguments and succeeds.
# Notes: Required training policy lives in nerfstudio_training_helpers.sh; optional artifact
#   export policy lives in nerfstudio_export_helpers.sh.

# run_nerfstudio_entrypoint executes one Nerfstudio console script or its Python module path.
# Args:
#   $1: console-script name
#   $2: python module name
#   remaining args: forwarded command arguments
run_nerfstudio_entrypoint() {
	local cli_name="$1"
	local module_name="$2"
	shift 2

	if command -v "${cli_name}" >/dev/null 2>&1; then
		"${cli_name}" "$@"
		return
	fi
	python3 -m "${module_name}" "$@"
}

# ns_process_data runs Nerfstudio's data-preparation command or its Python module path.
ns_process_data() {
	# Prefer the console-script wrapper when it exists; use the module entrypoint for
	# environments where Nerfstudio is installed without the console scripts on PATH.
	run_nerfstudio_entrypoint ns-process-data nerfstudio.scripts.process_data "$@"
}

# ns_train runs Nerfstudio's training entrypoint or its Python module path.
ns_train() {
	run_nerfstudio_entrypoint ns-train nerfstudio.scripts.train "$@"
}

# ns_export runs Nerfstudio's exporter entrypoint or its Python module path.
ns_export() {
	run_nerfstudio_entrypoint ns-export nerfstudio.scripts.exporter "$@"
}

# ns_render runs Nerfstudio's renderer entrypoint or its Python module path.
ns_render() {
	run_nerfstudio_entrypoint ns-render nerfstudio.scripts.render "$@"
}

# resolve_nerfstudio_checkpoint_args chooses the checkpoint flags exposed by the current
# ns-train build.
# Args:
#   $1: ns-train --help output
#   $2: checkpoint interval
#   $3: max checkpoints
# Prints:
#   One argument per line for safe `mapfile -t` consumption by callers.
resolve_nerfstudio_checkpoint_args() {
	local help_out="$1"
	local checkpoint_interval="$2"
	local max_checkpoints="$3"
	local steps_flag=""
	local max_flag=""
	# grep reads a here-string, not a pipe from printf. Under pipefail, grep -q exits at its
	# first match, and a printf that still had help text to write died of SIGPIPE and failed
	# the whole test, so a long help text looked like one without the flag.

	if grep -Eq -- '(^|[[:space:]])--steps-per-save([[:space:]]|$)' <<<"$help_out"; then
		steps_flag="--steps-per-save"
	elif grep -Eq -- '(^|[[:space:]])--logging\.steps-per-save([[:space:]]|$)' <<<"$help_out"; then
		steps_flag="--logging.steps-per-save"
	else
		return 0
	fi

	if grep -Eq -- '(^|[[:space:]])--max-num-checkpoints([[:space:]]|$)' <<<"$help_out"; then
		max_flag="--max-num-checkpoints"
	elif grep -Eq -- '(^|[[:space:]])--logging\.max-num-checkpoints([[:space:]]|$)' <<<"$help_out"; then
		max_flag="--logging.max-num-checkpoints"
	fi

	printf '%s\n' "$steps_flag" "$checkpoint_interval"
	if [[ -n "$max_flag" ]]; then
		printf '%s\n' "$max_flag" "$max_checkpoints"
	fi
}
