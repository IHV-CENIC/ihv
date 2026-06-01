#!/usr/bin/env bash

# Nerfstudio-specific runtime helpers sourced by `run_train.sh`.
#
# These helpers wrap Nerfstudio CLI entrypoints, collect runtime/build metadata for later audit,
# and manage S3/log upload behavior around long-running training jobs. They are written as a
# sourced library so the main entrypoint can share one place for alternate entrypoint logic and failure
# reporting without duplicating the same shell blocks around each training stage.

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

# write_versions_json captures the runtime versions and selected environment settings used by a
# Nerfstudio run.
write_versions_json() {
	local dst="$1"
	mkdir -p "$(dirname "$dst")"

	# Use inline Python so the emitted JSON can inspect the live Python environment, Torch, and the
	# in-cluster Pod metadata without depending on jq or extra packaging in the runtime image.
	python3 - <<'PY' >"$dst"
import json
import os
import platform
import ssl
import sys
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

# maybe_upload_logs_s3 synchronizes the active log directory to S3 when uploads are enabled.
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

# report_failure_context prints a focused failure summary and recent log tails for debugging.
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

# start_checkpoint_loop launches periodic training checkpoint uploads while the job is running.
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
			# Sleep in <=60s chunks so shutdowns do not wait the full checkpoint interval before the
			# background uploader notices the exit signal.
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

# stop_checkpoint_loop terminates the background checkpoint uploader, if one is active.
stop_checkpoint_loop() {
	if [[ -n "${checkpoint_pid}" ]]; then
		kill "${checkpoint_pid}" >/dev/null 2>&1 || true
		wait "${checkpoint_pid}" >/dev/null 2>&1 || true
		checkpoint_pid=""
	fi
}


# maybe_upload_s3 synchronizes a checkpoint output tree to S3 when uploads are enabled.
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

# cleanup_inputs removes temporary inputs only when the configured run path is safe to delete.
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

	# Only delete paths rooted under the run-specific scratch tree; this prevents a bad env var
	# from turning cleanup into a broad recursive delete outside the current run.
	for path in "$images_dir" "$colmap_root"; do
		if [[ -n "$path" && "$path" == /work/input/*"/${run_id}/"* ]]; then
			log "Cleaning up ${path}"
			rm -rf "$path"
		else
			log "Skip cleanup for unsafe path: ${path}"
		fi
	done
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