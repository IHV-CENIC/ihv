#!/usr/bin/env bash
set -euo pipefail

# Run the Nerfstudio training/export stage for a splat pipeline job.
#
# High-level flow:
# 1. Reuse COLMAP outputs already staged on the shared PVC.
# 2. Pick the sparse model with the highest registered-image count.
# 3. Materialize a run-scoped Nerfstudio dataset without mutating the original image inputs.
# 4. Train, checkpoint, export extra artifacts, and upload outputs/logs back to S3.
#
# The current behavior captures the trainer-side fixes discovered while replaying the
# successful `20260318-ptest5` COLMAP artifacts:
# - avoid symlinking `${NS_DATASET_DIR}/images` back into the source image directory
# - prefer the fullest sparse model instead of assuming `sparse/0` is the right one

# log prints a timestamped message to stderr.
# Args:
#   $*: message parts
log() {
	echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2
}

# timing_log appends a single timing sample to /work/logs/timing.log.
# Format: ISO8601Z<TAB>name<TAB>seconds
# Args:
#   $1: name (string)
#   $2: seconds (integer)
timing_log() {
	# Append to a shared log for quick profiling.
	# Format: ISO8601Z\tname\tseconds
	local name="$1"
	local seconds="$2"
	mkdir -p "${WORK_DIR:-/work}/logs"
	printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$name" "$seconds" >>/work/logs/timing.log
}

die() {
	log "ERROR: $*"
	exit 1
}

# aws_retry runs an AWS CLI command with exponential backoff.
# This protects uploads/checkpointing against transient S3/network errors.
# Env:
#   AWS_RETRY_MAX_ATTEMPTS (default 5)
#   AWS_RETRY_INITIAL_DELAY_SECONDS (default 5)
# Args:
#   $@: aws CLI args (everything after the implicit `aws`)
aws_retry() {
	local max_attempts="${AWS_RETRY_MAX_ATTEMPTS:-5}"
	local delay_seconds="${AWS_RETRY_INITIAL_DELAY_SECONDS:-5}"
	local attempt=1

	if ! [[ "$max_attempts" =~ ^[0-9]+$ ]] || [[ "$max_attempts" -lt 1 ]]; then
		die "AWS_RETRY_MAX_ATTEMPTS must be a positive integer (got: ${max_attempts})"
	fi
	if ! [[ "$delay_seconds" =~ ^[0-9]+$ ]] || [[ "$delay_seconds" -lt 1 ]]; then
		die "AWS_RETRY_INITIAL_DELAY_SECONDS must be a positive integer (got: ${delay_seconds})"
	fi

	while true; do
		if aws "$@"; then
			return 0
		fi
		if [[ "$attempt" -ge "$max_attempts" ]]; then
			return 1
		fi
		log "aws failed (attempt ${attempt}/${max_attempts}); retrying in ${delay_seconds}s"
		sleep "$delay_seconds"
		attempt=$((attempt + 1))
		delay_seconds=$((delay_seconds * 2))
		if [[ "$delay_seconds" -gt 60 ]]; then
			delay_seconds=60
		fi
	done
}

# ns_process_data runs Nerfstudio's dataset processing step.
# Uses the CLI if present, otherwise falls back to `python -m ...` for compatibility.
ns_process_data() {
	if command -v ns-process-data >/dev/null 2>&1; then
		ns-process-data "$@"
		return
	fi
	python3 -m nerfstudio.scripts.process_data "$@"
}

# ns_train runs Nerfstudio training.
# Uses the CLI if present, otherwise falls back to `python -m ...` for compatibility.
ns_train() {
	if command -v ns-train >/dev/null 2>&1; then
		ns-train "$@"
		return
	fi
	python3 -m nerfstudio.scripts.train "$@"
}

# ns_export runs Nerfstudio export subcommands.
# Uses the CLI if present, otherwise falls back to `python -m ...` for compatibility.
ns_export() {
	if command -v ns-export >/dev/null 2>&1; then
		ns-export "$@"
		return
	fi
	python3 -m nerfstudio.scripts.exporter "$@"
}

# ns_render runs Nerfstudio rendering subcommands.
# Uses the CLI if present, otherwise falls back to `python -m ...` for compatibility.
ns_render() {
	if command -v ns-render >/dev/null 2>&1; then
		ns-render "$@"
		return
	fi
	python3 -m nerfstudio.scripts.render "$@"
}

# write_versions_json records versions and key runtime environment into a JSON file.
# Args:
#   $1: destination path (e.g. /work/logs/versions.json)
write_versions_json() {
	local dst="$1"
	mkdir -p "$(dirname "$dst")"

	python3 - <<'PY' >"$dst"
import json
import os
import platform
import sys
import ssl
import urllib.request


def _safe_import_torch():
  try:
    import torch  # type: ignore

    return {
      "version": getattr(torch, "__version__", None),
      "cuda_version": getattr(getattr(torch, "version", None), "cuda", None),
      "cuda_is_available": bool(torch.cuda.is_available()),
      "cuda_device_0": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
  except Exception as exc:
    return {"error": str(exc)}


def _safe_import_nerfstudio():
  try:
    import nerfstudio  # type: ignore

    return {
      "version": getattr(nerfstudio, "__version__", None),
    }
  except Exception as exc:
    return {"error": str(exc)}


def _safe_k8s_image_id():
  """Best-effort: query Kubernetes API for this Pod and extract imageID (digest)."""
  token_path = "/var/run/secrets/kubernetes.io/serviceaccount/token"
  ca_path = "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
  ns_path = "/var/run/secrets/kubernetes.io/serviceaccount/namespace"

  if not os.path.exists(token_path) or not os.path.exists(ca_path) or not os.path.exists(ns_path):
    return {"available": False}

  try:
    token = open(token_path, "r", encoding="utf-8").read().strip()
    namespace = open(ns_path, "r", encoding="utf-8").read().strip()
    pod_name = os.environ.get("K8S_POD_NAME") or os.environ.get("HOSTNAME")
    if not pod_name:
      return {"available": True, "error": "missing pod name"}

    url = f"https://kubernetes.default.svc/api/v1/namespaces/{namespace}/pods/{pod_name}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    ctx = ssl.create_default_context(cafile=ca_path)
    with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
      pod = json.load(resp)

    want_image = os.environ.get("TRAIN_IMAGE")
    statuses = ((pod.get("status") or {}).get("containerStatuses") or [])
    chosen = None
    for st in statuses:
      if want_image and st.get("image") == want_image:
        chosen = st
        break
    if chosen is None and statuses:
      chosen = statuses[0]

    return {
      "available": True,
      "pod": {"name": pod_name, "namespace": namespace},
      "image": chosen.get("image") if isinstance(chosen, dict) else None,
      "image_id": chosen.get("imageID") if isinstance(chosen, dict) else None,
    }
  except Exception as exc:
    return {"available": True, "error": str(exc)}


data = {
  "scene_id": os.environ.get("SCENE_ID"),
  "run_id": os.environ.get("RUN_ID"),
  "method": os.environ.get("METHOD"),
  "ns_method": os.environ.get("NS_METHOD"),
  "container": {
    "image": os.environ.get("TRAIN_IMAGE"),
    "k8s": _safe_k8s_image_id(),
  },
  "nerfstudio_git_ref": os.environ.get("NERFSTUDIO_GIT_REF"),
  "torch_cuda_index_url": os.environ.get("TORCH_CUDA_INDEX_URL"),
  "python": {
    "version": sys.version,
    "platform": platform.platform(),
  },
  "torch": _safe_import_torch(),
  "nerfstudio": _safe_import_nerfstudio(),
  "env": {
    "TRAIN_IMAGE": os.environ.get("TRAIN_IMAGE"),
    "K8S_POD_NAME": os.environ.get("K8S_POD_NAME"),
    "K8S_NAMESPACE": os.environ.get("K8S_NAMESPACE"),
    "NS_DATASET_DIR": os.environ.get("NS_DATASET_DIR"),
    "NS_OUTPUT_ROOT": os.environ.get("NS_OUTPUT_ROOT"),
    "NS_OUTPUT_DIR": os.environ.get("NS_OUTPUT_DIR"),
    "NS_PROCESS_ARGS": os.environ.get("NS_PROCESS_ARGS"),
    "NS_TRAIN_ARGS": os.environ.get("NS_TRAIN_ARGS"),
    "TRAIN_S3_CHECKPOINT_EVERY_SECONDS": os.environ.get("TRAIN_S3_CHECKPOINT_EVERY_SECONDS"),
  },
}

print(json.dumps(data, indent=2, sort_keys=True))
PY
}

# maybe_upload_logs_s3 uploads /work/logs to S3 (best-effort).
# Controlled by UPLOAD_S3 and requires S3_BUCKET + S3_PREFIX_OUT.
maybe_upload_logs_s3() {
	if [[ "${UPLOAD_S3:-1}" != "1" ]]; then
		log "UPLOAD_S3!=1; skipping S3 upload"
		return 0
	fi

	if [[ -z "${S3_BUCKET:-}" || -z "${S3_PREFIX_OUT:-}" ]]; then
		log "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload"
		return 0
	fi

	local dst_base="s3://${S3_BUCKET%/}/${S3_PREFIX_OUT#/}"
	log "Uploading logs to ${dst_base%/}/logs/train"

	local args=(s3 sync --only-show-errors "/work/logs" "${dst_base%/}/logs/train")
	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		args+=(--endpoint-url "$S3_ENDPOINT_URL")
	fi

	aws_retry "${args[@]}"
}

# report_failure_context prints a concise failure summary and the recent tails of the
# trainer logs so operators can diagnose failed runs without re-entering the pod.
# Args:
#   $1: failing stage name
#   $2: exit status
#   $3: optional extra diagnostic text to print verbatim
report_failure_context() {
	local stage="$1"
	local status="$2"
	local logs_dir="${3:-${WORK_DIR:-/work}/logs}"
	local extra_message="${4:-}"
	local log_file

	log "ERROR: ${stage} failed with exit ${status}"
	if [[ -n "$extra_message" ]]; then
		printf '%s\n' "$extra_message" >&2
	fi

	for log_file in \
		"${logs_dir%/}/ns-process-data.log" \
		"${logs_dir%/}/train.log" \
		"${logs_dir%/}/export-pointcloud.log" \
		"${logs_dir%/}/export-gaussian-splat.log" \
		"${logs_dir%/}/export-video.log" \
		"${logs_dir%/}/invalid_images.txt"; do
		if [[ -f "$log_file" ]]; then
			log "--- tail ${log_file} ---"
			tail -n 40 "$log_file" >&2 || true
		fi
	done
}

checkpoint_pid=""

# start_checkpoint_loop starts a background loop that periodically uploads checkpoints/logs.
# Controlled by TRAIN_S3_CHECKPOINT_EVERY_SECONDS.
start_checkpoint_loop() {
	local interval="${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-0}"
	if [[ -z "$interval" || "$interval" == "0" ]]; then
		return 0
	fi
	if ! [[ "$interval" =~ ^[0-9]+$ ]]; then
		die "TRAIN_S3_CHECKPOINT_EVERY_SECONDS must be an integer (got: ${interval})"
	fi
	if [[ "$interval" -lt 60 ]]; then
		die "TRAIN_S3_CHECKPOINT_EVERY_SECONDS too small (${interval}); expected >= 60"
	fi

	log "Starting periodic training checkpoint uploads every ${interval}s"
	(
		while true; do
			# Avoid long sleeps so the loop responds quickly to termination signals.
			local remaining="$interval"
			while [[ "$remaining" -gt 0 ]]; do
				local step=60
				if [[ "$remaining" -lt 60 ]]; then
					step="$remaining"
				fi
				sleep "$step"
				remaining=$((remaining - step))
			done
			log "Periodic training checkpoint upload"
			maybe_upload_s3 "${CHECKPOINT_UPLOAD_DIR:-/work/out}" || log "Checkpoint output upload failed (continuing)"
			maybe_upload_logs_s3 || log "Checkpoint log upload failed (continuing)"
		done
	) &
	checkpoint_pid="$!"
}

# stop_checkpoint_loop stops the background checkpoint uploader, if started.
stop_checkpoint_loop() {
	if [[ -n "${checkpoint_pid}" ]]; then
		kill "${checkpoint_pid}" >/dev/null 2>&1 || true
		wait "${checkpoint_pid}" >/dev/null 2>&1 || true
		checkpoint_pid=""
	fi
}

# find_first_colmap_model_dir picks the most complete COLMAP sparse model directory under
# `sparse/` by comparing each candidate's "Registered images" count via `colmap model_analyzer`.
# This avoids the stale assumption that `sparse/0` is always the primary reconstruction.
# Args:
#   $1: sparse root directory (e.g. /work/colmap/sparse)
find_first_colmap_model_dir() {
	local sparse_root="$1"
	local best_dir=""
	local best_count=-1
	local model_dir registered_count

	while IFS= read -r model_dir; do
		registered_count="$({
			colmap model_analyzer --path "$model_dir" 2>/dev/null |
				sed -n 's/^Registered images: //p' |
				head -n 1
		} || true)"
		if [[ -z "$registered_count" ]]; then
			registered_count=0
		fi
		if (( registered_count > best_count )); then
			best_count=$registered_count
			best_dir="$model_dir"
		fi
	done < <(find "$sparse_root" -maxdepth 1 -mindepth 1 -type d | sort)

	if [[ -n "$best_dir" ]]; then
		echo "$best_dir"
		return 0
	fi

	return 1
}

# maybe_upload_s3 uploads a directory tree to S3 (best-effort).
# Controlled by UPLOAD_S3 and requires S3_BUCKET + S3_PREFIX_OUT.
# Args:
#   $1: source directory
maybe_upload_s3() {
	local src_dir="$1"
	local dst_suffix="${2:-}"

	if [[ "${UPLOAD_S3:-1}" != "1" ]]; then
		log "UPLOAD_S3!=1; skipping S3 upload"
		return 0
	fi

	if [[ -z "${S3_BUCKET:-}" || -z "${S3_PREFIX_OUT:-}" ]]; then
		log "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload"
		return 0
	fi

	local dst="s3://${S3_BUCKET%/}/${S3_PREFIX_OUT#/}"
	if [[ -n "${dst_suffix}" ]]; then
		dst="${dst%/}/${dst_suffix#/}"
	fi
	log "Uploading outputs to ${dst}"

	local args=(s3 sync --only-show-errors "$src_dir" "$dst")
	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		args+=(--endpoint-url "$S3_ENDPOINT_URL")
	fi

	local t0=$SECONDS
	aws_retry "${args[@]}"
	timing_log "s3_upload_train" "$((SECONDS - t0))"
}

# cleanup_inputs removes run-scoped input directories after a fully successful train/export
# when `CLEANUP_INPUTS=1`. The path guard is intentionally strict so a malformed RUN_ID cannot
# expand the delete scope beyond `/work/input/.../<run_id>/...`.
cleanup_inputs() {
	if [[ "${CLEANUP_INPUTS:-0}" != "1" ]]; then
		return 0
	fi

	local images_dir="$1"
	local colmap_root="$2"
	local run_id="${RUN_ID:-}"

	if [[ -z "$run_id" ]]; then
		log "CLEANUP_INPUTS=1 but RUN_ID is empty; skipping cleanup"
		return 0
	fi

	for path in "$images_dir" "$colmap_root"; do
		if [[ -n "$path" && "$path" == /work/input/*"/${run_id}/"* ]]; then
			log "Cleaning up ${path}"
			rm -rf "$path"
		else
			log "Skip cleanup for unsafe path: ${path}"
		fi
	done
}

# validate_nerfstudio_dataset checks that ns-process-data produced a complete cache.
# It compares the generated frame list against each cached image pyramid level and fails
# fast if any level is incomplete or missing.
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

# repair_nerfstudio_cache rebuilds the downscaled cache directories from the processed base
# images when the environment explicitly requests it. This is used by rerun jobs that need a
# deterministic repair pass on shared storage before validation.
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

# run_nerfstudio trains and exports a Nerfstudio scene using precomputed COLMAP outputs.
#
# The dataset generation intentionally points `ns-process-data` at the real source image
# directory instead of a symlink inside `${NS_DATASET_DIR}`. That change came directly from the
# `20260318-ptest5` follow-up investigation: older retries polluted the shared source inputs
# with generated `frame_*.JPG` files.
run_nerfstudio() {
	trap stop_checkpoint_loop EXIT
	local logs_dir="${WORK_DIR:-/work}/logs"
	mkdir -p "$logs_dir"

	local images_dir="${IMAGES_DIR:-}"
	if [[ -z "$images_dir" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			images_dir="/work/input/${RUN_ID}/images"
		else
			images_dir="/work/input/images"
		fi
	fi
	local images_dir_persist="$images_dir"
	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d /scratch ]]; then
		local scratch_root="/scratch/${RUN_ID:-train}"
		local scratch_images="${scratch_root%/}/images"
		mkdir -p "$scratch_images"
		log "Copying images to local scratch: ${images_dir_persist} -> ${scratch_images}"
		rsync -a --delete "${images_dir_persist%/}/" "${scratch_images%/}/"
		images_dir="$scratch_images"
	fi
	local colmap_root="${COLMAP_OUTPUT_DIR:-}"
	if [[ -z "$colmap_root" ]]; then
		local parent
		parent="$(dirname "${images_dir%/}")"
		colmap_root="${parent%/}/colmap"
	fi

	local db_path="${COLMAP_DB_PATH:-${colmap_root%/}/database.db}"
	local sparse_root="${COLMAP_SPARSE_ROOT:-${colmap_root%/}/sparse}"
	if [[ -z "${COLMAP_DB_PATH:-}" && ! -f "$db_path" && -f "/work/colmap/database.db" ]]; then
		db_path="/work/colmap/database.db"
	fi
	if [[ -z "${COLMAP_SPARSE_ROOT:-}" && ! -d "$sparse_root" && -d "/work/colmap/sparse" ]]; then
		sparse_root="/work/colmap/sparse"
	fi

	[[ -d "$images_dir" ]] || die "Images dir not found: ${images_dir}"
	[[ -f "$db_path" ]] || die "COLMAP database not found: ${db_path}"
	[[ -d "$sparse_root" ]] || die "COLMAP sparse root not found: ${sparse_root}"

	local model_dir
	model_dir="$(find_first_colmap_model_dir "$sparse_root")"
	[[ -n "$model_dir" && -d "$model_dir" ]] || die "No COLMAP model directory found under ${sparse_root}"

	log "Found COLMAP model: ${model_dir}"

	# Nerfstudio dataset layout we create on the shared PVC.
	local dataset_dir="${NS_DATASET_DIR:-/work/train/nerfstudio}"
	local dataset_images_dir="${dataset_dir}/images"
	local dataset_colmap_model_dir_rel="colmap/sparse/0"
	local dataset_colmap_model_dir_abs="${dataset_dir}/${dataset_colmap_model_dir_rel}"
	local process_data_marker="${dataset_dir}/.ns_process_data_complete"
	mkdir -p "$dataset_dir"

	mkdir -p "$dataset_colmap_model_dir_abs"
	rsync -a --delete "${model_dir%/}/" "${dataset_colmap_model_dir_abs%/}/"

	local transforms_path="${dataset_dir%/}/transforms.json"
	local dataset_ready=1
	for required_path in "$dataset_images_dir" "${dataset_dir}/images_2" "${dataset_dir}/images_4" "${dataset_dir}/images_8"; do
		if [[ ! -e "$required_path" ]]; then
			dataset_ready=0
			break
		fi
	done

	if [[ "${SKIP_PROCESS_DATA:-0}" == "1" && -f "$transforms_path" && -f "$process_data_marker" && "$dataset_ready" == "1" ]]; then
		log "SKIP_PROCESS_DATA=1 and completed dataset marker exists; skipping ns-process-data"
	else
		rm -rf "$dataset_images_dir" "${dataset_dir}/images_2" "${dataset_dir}/images_4" "${dataset_dir}/images_8"
		log "Creating Nerfstudio dataset (skip COLMAP; reuse existing model)"
		# Note: `ns-process-data images` supports `--skip-colmap` and `--colmap-model-path`.
		local t0=$SECONDS
		local ns_process_args=()
		if [[ -n "${NS_PROCESS_ARGS:-}" ]]; then
			read -r -a ns_process_args <<<"${NS_PROCESS_ARGS}"
		fi
		if ns_process_data images \
			--data "$images_dir" \
			--output-dir "$dataset_dir" \
			--skip-colmap \
			--colmap-model-path "$dataset_colmap_model_dir_rel" \
				"${ns_process_args[@]}" 2>&1 | tee "${logs_dir%/}/ns-process-data.log"; then
			:
		else
			local ns_process_status=${PIPESTATUS[0]}
			report_failure_context "ns-process-data" "$ns_process_status" "$logs_dir"
			return "$ns_process_status"
		fi
		timing_log "ns_process_data" "$((SECONDS - t0))"
	fi

	if [[ "${REPAIR_NERFSTUDIO_CACHE:-0}" == "1" ]]; then
		log "Repairing Nerfstudio cache from processed base images"
		repair_nerfstudio_cache "$dataset_dir"
	fi

	local validation_output
	local validation_attempt=1
	local validation_max_attempts=10
	local validation_delay_seconds=2
	local xtrace_enabled=0
	case $- in
		*x*) xtrace_enabled=1 ;;
	esac
	while true; do
		if [[ "$xtrace_enabled" == "1" ]]; then
			set +x
		fi
		if validation_output="$(validate_nerfstudio_dataset "$dataset_dir" 2>&1)"; then
			if [[ "$xtrace_enabled" == "1" ]]; then
				set -x
			fi
			break
		fi
		if [[ "$xtrace_enabled" == "1" ]]; then
			set -x
		fi
		if [[ "$validation_attempt" -ge "$validation_max_attempts" ]]; then
			break
		fi
		log "Nerfstudio dataset validation failed on attempt ${validation_attempt}/${validation_max_attempts}; retrying in ${validation_delay_seconds}s"
		sleep "$validation_delay_seconds"
		validation_attempt=$((validation_attempt + 1))
	done
	if [[ -n "$validation_output" ]]; then
		report_failure_context "Nerfstudio dataset validation" 1 "$logs_dir" "$validation_output"
		log "Nerfstudio dataset validation failed; preserving incomplete cache for diagnosis"
		die "Nerfstudio dataset incomplete after preprocessing; rerun required"
	fi
	touch "$process_data_marker"

	local ns_method="${NS_METHOD:-splatfacto}"
	local output_root="${NS_OUTPUT_ROOT:-/work/out}"
	local output_dir="${NS_OUTPUT_DIR:-${output_root%/}/nerfstudio}"
	mkdir -p "$output_dir"

	export CHECKPOINT_UPLOAD_DIR="$output_dir"
	start_checkpoint_loop

	# Record environment + key versions into artifacts for reproducibility.
	write_versions_json "/work/logs/versions.json"
	write_versions_json "${output_dir%/}/metadata/versions.json"

	local experiment_name="${NS_EXPERIMENT_NAME:-${SCENE_ID:-scene}}"
	local timestamp="${NS_TIMESTAMP:-${RUN_ID:-run}}"

	# Checkpoint configuration
	local checkpoint_interval="${SAVE_CHECKPOINT_INTERVAL:-5000}"
	local max_checkpoints="${MAX_NUM_CHECKPOINTS:-3}"
	local checkpoint_args=()

	if [[ -n "$checkpoint_interval" && "$checkpoint_interval" != "0" ]]; then
		log "Enabling periodic checkpoints: interval=${checkpoint_interval}, max_num=${max_checkpoints}"
		# Nerfstudio CLI flag names have changed across versions. Detect supported options.
		# We intentionally probe help output once to keep the runtime behavior compatible.
		local help_out
		help_out="$(ns_train "$ns_method" --help 2>&1 || true)"

		if echo "$help_out" | grep -q -- "--steps-per-save"; then
			checkpoint_args+=("--steps-per-save" "$checkpoint_interval")
			if echo "$help_out" | grep -q -- "--max-num-checkpoints"; then
				checkpoint_args+=("--max-num-checkpoints" "$max_checkpoints")
			elif echo "$help_out" | grep -q -- "--logging.max-num-checkpoints"; then
				checkpoint_args+=("--logging.max-num-checkpoints" "$max_checkpoints")
			fi
		elif echo "$help_out" | grep -q -- "--logging.steps-per-save"; then
			checkpoint_args+=("--logging.steps-per-save" "$checkpoint_interval")
			if echo "$help_out" | grep -q -- "--logging.max-num-checkpoints"; then
				checkpoint_args+=("--logging.max-num-checkpoints" "$max_checkpoints")
			fi
		else
			log "WARNING: could not detect a checkpoint flag in ns-train help; proceeding without periodic saves"
			checkpoint_args=()
		fi
	else
		log "Periodic checkpoints disabled (only final model will be saved)"
	fi

	# Torch 2.x may route some Nerfstudio ops through torch.compile/Inductor (Triton).
	# Triton requires GPUs with CUDA capability >= 7.0; older GPUs (e.g., GTX 1080 Ti sm_61)
	# will error at runtime. Detect this case and force eager mode.
	if [[ "${DISABLE_TORCH_COMPILE_ON_OLD_GPUS:-1}" == "1" ]]; then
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
	fi

	log "Training Nerfstudio method=${ns_method} output_dir=${output_dir}"
	t0=$SECONDS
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

	# Optional: export additional artifacts beyond default Nerfstudio outputs
	# Check if exports are requested via EXPORT_ARTIFACTS env var
	if [[ "${EXPORT_ARTIFACTS:-1}" == "1" ]]; then
		log "Exporting additional artifacts..."

		# Find the config file from the training run
		local config_path="${output_dir}/${experiment_name}/${ns_method}/${timestamp}/config.yml"

		if [[ -f "$config_path" ]]; then
			local export_dir="${output_root%/}/exports"
			mkdir -p "$export_dir"

			# Export point cloud (if supported by method)
			if [[ "${EXPORT_POINT_CLOUD:-1}" == "1" ]]; then
				log "Exporting point cloud..."
				local export_point_cloud_args=()
				if [[ -n "${EXPORT_POINT_CLOUD_ARGS:-}" ]]; then
					read -r -a export_point_cloud_args <<<"${EXPORT_POINT_CLOUD_ARGS}"
				fi
				ns_export pointcloud \
					--load-config "$config_path" \
					--output-dir "$export_dir" \
					"${export_point_cloud_args[@]}" 2>&1 | tee -a "/work/logs/export-pointcloud.log" || log "Point cloud export failed"
			fi

			# Export Gaussian splat PLY (for splatfacto)
			if [[ "${EXPORT_GAUSSIAN_SPLAT:-1}" == "1" && "$ns_method" == "splatfacto" ]]; then
				log "Exporting Gaussian splat..."
				local export_gaussian_splat_args=()
				if [[ -n "${EXPORT_GAUSSIAN_SPLAT_ARGS:-}" ]]; then
					read -r -a export_gaussian_splat_args <<<"${EXPORT_GAUSSIAN_SPLAT_ARGS}"
				fi
				ns_export gaussian-splat \
					--load-config "$config_path" \
					--output-dir "$export_dir" \
					"${export_gaussian_splat_args[@]}" 2>&1 | tee -a "/work/logs/export-gaussian-splat.log" || log "Gaussian splat export failed"
			fi

			# Export renders/video (if requested)
			if [[ "${EXPORT_VIDEO:-0}" == "1" ]]; then
				log "Exporting video renders..."
				# Note: ns-render requires camera path specification
				# Users should provide custom camera path via EXPORT_VIDEO_ARGS
				local export_video_args=()
				read -r -a export_video_args <<<"${EXPORT_VIDEO_ARGS:---camera-path-filename camera_path.json}"
				ns_render camera-path \
					--load-config "$config_path" \
					--output-path "${export_dir}/render.mp4" \
					"${export_video_args[@]}" 2>&1 | tee -a "/work/logs/export-video.log" || log "Video export failed (camera path may be missing)"
			fi
			# Exported artifacts live outside NS_OUTPUT_DIR by default, so upload them explicitly.
			maybe_upload_s3 "$export_dir" "exports" || log "Export upload failed (continuing)"
		else
			log "WARNING: config.yml not found at ${config_path}; skipping exports"
		fi
	fi

	maybe_upload_s3 "$output_dir"
	maybe_upload_logs_s3
	cleanup_inputs "$images_dir" "$colmap_root"
}

# run_custom executes an arbitrary training command (TRAIN_CMD) with periodic checkpoint
# uploads/log uploads, while still validating COLMAP outputs exist.
run_custom() {
	trap stop_checkpoint_loop EXIT
	local logs_dir="${WORK_DIR:-/work}/logs"
	mkdir -p "$logs_dir" /work/out

	export CHECKPOINT_UPLOAD_DIR="/work/out"
	start_checkpoint_loop

	local images_dir="${IMAGES_DIR:-}"
	if [[ -z "$images_dir" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			images_dir="/work/input/${RUN_ID}/images"
		else
			images_dir="/work/input/images"
		fi
	fi
	local images_dir_persist="$images_dir"
	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d /scratch ]]; then
		local scratch_root="/scratch/${RUN_ID:-train}"
		local scratch_images="${scratch_root%/}/images"
		mkdir -p "$scratch_images"
		log "Copying images to local scratch: ${images_dir_persist} -> ${scratch_images}"
		rsync -a --delete "${images_dir_persist%/}/" "${scratch_images%/}/"
		images_dir="$scratch_images"
	fi
	local colmap_root="${COLMAP_OUTPUT_DIR:-}"
	if [[ -z "$colmap_root" ]]; then
		local parent
		parent="$(dirname "${images_dir%/}")"
		colmap_root="${parent%/}/colmap"
	fi

	local db_path="${COLMAP_DB_PATH:-${colmap_root%/}/database.db}"
	local sparse_root="${COLMAP_SPARSE_ROOT:-${colmap_root%/}/sparse}"
	if [[ -z "${COLMAP_DB_PATH:-}" && ! -f "$db_path" && -f "/work/colmap/database.db" ]]; then
		db_path="/work/colmap/database.db"
	fi
	if [[ -z "${COLMAP_SPARSE_ROOT:-}" && ! -d "$sparse_root" && -d "/work/colmap/sparse" ]]; then
		sparse_root="/work/colmap/sparse"
	fi

	[[ -f "$db_path" ]] || die "COLMAP database not found: ${db_path}"
	[[ -d "$sparse_root" ]] || die "COLMAP sparse root not found: ${sparse_root}"

	local model_dir
	model_dir="$(find_first_colmap_model_dir "$sparse_root")"
	[[ -n "$model_dir" ]] || die "No COLMAP model directory found under ${sparse_root}"

	log "Found COLMAP model: ${model_dir}"

	if [[ -z "${TRAIN_CMD:-}" ]]; then
		die "TRAIN_CMD is not set. Provide a trainer command, e.g. TRAIN_CMD='python train.py --help'"
	fi

	log "Running TRAIN_CMD"
	if bash -lc "$TRAIN_CMD" 2>&1 | tee "${logs_dir%/}/train.log"; then
		:
	else
		local train_cmd_status=${PIPESTATUS[0]}
		report_failure_context "TRAIN_CMD" "$train_cmd_status" "$logs_dir"
		return "$train_cmd_status"
	fi

	write_versions_json "/work/logs/versions.json"
	write_versions_json "/work/out/metadata/versions.json"

	maybe_upload_s3 "/work/out"
	maybe_upload_logs_s3
	cleanup_inputs "$images_dir" "$colmap_root"
}

# main dispatches to either the Nerfstudio pipeline or a custom TRAIN_CMD runner.
main() {
	local method="${METHOD:-nerfstudio}"
	case "$method" in
	nerfstudio)
		run_nerfstudio
		;;
	custom)
		run_custom
		;;
	*)
		die "Unknown METHOD: ${method} (expected 'nerfstudio' or 'custom')"
		;;
	esac

	log "Training stage complete"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	main "$@"
fi
