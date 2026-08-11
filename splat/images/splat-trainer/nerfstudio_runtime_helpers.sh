#!/usr/bin/env bash

# Purpose: Provide Nerfstudio command entrypoints, checkpoint flags, and dataset/cache validation.
# Usage: Source pipeline_common.sh first, then source this file from the trainer or standalone
#   runner before invoking Nerfstudio commands.
# Environment: NS_* and REPAIR_NERFSTUDIO_CACHE configure command and cache behavior.
# Inputs/outputs: Reads CLI help and processed dataset files; cache repair replaces numbered image
#   cache directories with hard links to the primary image set.
# Exit behavior: Propagates command failures and exits through pipeline_common.sh's die helper when
#   required dataset files are absent.
# Notes: Provenance, failure reporting, uploads, and cleanup live in
#   nerfstudio_output_helpers.sh.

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

	if printf '%s\n' "$help_out" | grep -Eq -- '(^|[[:space:]])--steps-per-save([[:space:]]|$)'; then
		steps_flag="--steps-per-save"
	elif printf '%s\n' "$help_out" | grep -Eq -- '(^|[[:space:]])--logging\.steps-per-save([[:space:]]|$)'; then
		steps_flag="--logging.steps-per-save"
	else
		return 0
	fi

	if printf '%s\n' "$help_out" | grep -Eq -- '(^|[[:space:]])--max-num-checkpoints([[:space:]]|$)'; then
		max_flag="--max-num-checkpoints"
	elif printf '%s\n' "$help_out" | grep -Eq -- '(^|[[:space:]])--logging\.max-num-checkpoints([[:space:]]|$)'; then
		max_flag="--logging.max-num-checkpoints"
	fi

	printf '%s\n' "$steps_flag" "$checkpoint_interval"
	if [[ -n "$max_flag" ]]; then
		printf '%s\n' "$max_flag" "$max_checkpoints"
	fi
}

# validate_nerfstudio_dataset checks the generated dataset and cache layout before training.
validate_nerfstudio_dataset() {
	local dataset_dir="$1"
	local transforms_path="${dataset_dir%/}/transforms.json"
	[[ -f "$transforms_path" ]] || die "Nerfstudio transforms not found: ${transforms_path}"

	python3 - "$transforms_path" "$dataset_dir" <<'PY'
import json
import sys
from pathlib import Path


transforms_path = Path(sys.argv[1])
dataset_dir = Path(sys.argv[2])
data = json.loads(transforms_path.read_text())
frame_names = [Path(frame["file_path"]).name for frame in data.get("frames", []) if frame.get("file_path")]

if not frame_names:
	raise SystemExit(f"No frame paths found in {transforms_path}")

for subdir_name in ("images", "images_4"):
	subdir = dataset_dir / subdir_name
	if not subdir.is_dir():
		raise SystemExit(f"Missing Nerfstudio cache directory: {subdir}")

	actual_names = {child.name for child in subdir.iterdir() if child.is_file()}
	missing = sorted(set(frame_names) - actual_names)
	if missing:
		raise SystemExit(
			f"{subdir} is missing {len(missing)} frame(s): {', '.join(missing[:5])}"
		)
PY
}

# repair_nerfstudio_cache rebuilds the numbered image cache directories from the primary image set.
repair_nerfstudio_cache() {
	local dataset_dir="$1"

	python3 - "$dataset_dir" <<'PY'
import json
import os
import shutil
import sys
from pathlib import Path


dataset_dir = Path(sys.argv[1])
transforms_path = dataset_dir / "transforms.json"
data = json.loads(transforms_path.read_text())
frame_names = [Path(frame["file_path"]).name for frame in data.get("frames", []) if frame.get("file_path")]
source_dir = dataset_dir / "images"

for subdir_name in ("images_2", "images_4", "images_8"):
	subdir = dataset_dir / subdir_name
	if subdir.exists():
		shutil.rmtree(subdir)
	subdir.mkdir(parents=True, exist_ok=True)
	for frame_name in frame_names:
		source_file = source_dir / frame_name
		if not source_file.is_file():
			raise SystemExit(f"Missing source image for cache repair: {source_file}")
		os.link(source_file, subdir / frame_name)
PY
}
