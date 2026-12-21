#!/usr/bin/env bash
set -euo pipefail

# Run one native phase against a prepared capture and durable, run-specific checkpoints.
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=pipeline_common.sh
source "$script_dir/pipeline_common.sh"
# shellcheck source=colmap_output_helpers.sh
source "$script_dir/colmap_output_helpers.sh"
# shellcheck source=colmap_reconstruction_helpers.sh
source "$script_dir/colmap_reconstruction_helpers.sh"

phase="${1:?Specify features, matches, mapping, or a ground-patch phase}"
require COLMAP_INPUT
require COLMAP_PREPARED_ID
require COLMAP_REQUEST_ID
require COLMAP_PHASE_OUTPUT
require COLMAP_EXPECTED_IMAGES
require COLMAP_PHASE_THREADS
export WORK_DIR="${WORK_DIR:-/scratch}" QT_QPA_PLATFORM=offscreen UPLOAD_S3=0
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RUN_UNDISTORT=0
# Prepared control files bind frame hashes and the registration and pair-list inputs.
(
	cd "$COLMAP_INPUT"
	controls=(expected-images.json frames.sha256 request-id.txt)
	if [[ -e pairs.txt ]]; then controls+=(pairs.txt); fi
	cmp -s <(cut -c 67- prepared.sha256 | LC_ALL=C sort) <(printf '%s\n' "${controls[@]}" | LC_ALL=C sort) &&
		[[ "$(cat request-id.txt)" == "$COLMAP_REQUEST_ID" ]] &&
		printf '%s  prepared.sha256\n' "$COLMAP_PREPARED_ID" | sha256sum --strict --check --status &&
		sha256sum --strict --check --status prepared.sha256
) || die "Prepared COLMAP input receipt does not match"
root="$(dirname "$COLMAP_PHASE_OUTPUT")"
mkdir -p "$COLMAP_PHASE_OUTPUT" "$WORK_DIR/logs"
local_images="$WORK_DIR/images"
stage_images() {
	mkdir -p "$local_images"
	cp -aL "$COLMAP_INPUT/images/." "$local_images/"
	(
		cd "$local_images"
		cmp -s <(find . -type f -printf '%P\n' | LC_ALL=C sort) \
			<(cut -c 67- "$COLMAP_INPUT/frames.sha256" | LC_ALL=C sort) &&
			sha256sum --strict --check --status "$COLMAP_INPUT/frames.sha256"
	) || die "Staged COLMAP images do not match the prepared receipt"
}
if [[ -s "$COLMAP_INPUT/pairs.txt" ]]; then
	export COLMAP_EXTRA_PAIRS="$COLMAP_INPUT/pairs.txt"
fi

case "$phase" in
features)
	[[ ! -s "$root/features.db" ]] || exit 0
	python3 -m splat.scripts.colmap_feature_checkpoint --help >/dev/null
	export COLMAP_FEATURE_CHECKPOINT_PATH="$root/features.db"
	export COLMAP_EXPECTED_IMAGE_COUNT="$COLMAP_EXPECTED_IMAGES"
	if [[ -s "$COLMAP_FEATURE_CHECKPOINT_PATH.pending" ]]; then
		python3 -m splat.scripts.colmap_feature_checkpoint "$COLMAP_FEATURE_CHECKPOINT_PATH.pending" \
			"$COLMAP_FEATURE_CHECKPOINT_PATH" "$COLMAP_EXPECTED_IMAGES" --resume-pending
	else
		configure_colmap_reconstruction
		COLMAP_RECONSTRUCTION_SIFT_NUM_THREADS="$COLMAP_PHASE_THREADS"
		stage_images
		run_colmap_feature_extraction "$WORK_DIR/features.db" "$local_images"
	fi
	;;
matches)
	[[ ! -s "$root/matched.db" ]] || exit 0
	require COLMAP_PHASE_PREVIOUS
	python3 -m splat.scripts.colmap_feature_checkpoint --help >/dev/null
	match_logs=()
	resume=()
	if [[ -s "$root/matched.db.pending" ]]; then
		database="$root/matched.db.pending"
		resume=(--resume-pending)
	else
		configure_colmap_reconstruction
		[[ "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" == 1 ]] ||
			die "COLMAP matching requires an allocated GPU and GPU-enabled preset"
		COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS="$COLMAP_PHASE_THREADS"
		database="$WORK_DIR/matched.db"
		timeout 300 cp -- "$COLMAP_PHASE_PREVIOUS" "$database"
		export COLMAP_DEFER_MATCH_VALIDATION=1
		status=0
		run_colmap_matching "$database" || status=$?
		cp -a "$WORK_DIR/logs/." "$COLMAP_PHASE_OUTPUT/"
		if ((status != 0)); then
			python3 -m splat.scripts.colmap_feature_checkpoint "$database" \
				"$COLMAP_PHASE_OUTPUT/matched.db" "$COLMAP_EXPECTED_IMAGES" \
				--hold-reason "Native COLMAP matching exited with status $status"
			exit "$status"
		fi
		mkdir -p "$root/matching-logs"
		cp -a "$WORK_DIR/logs/." "$root/matching-logs/"
		find "$root/matching-logs" -type f -exec sync {} +
		sync "$root/matching-logs"
	fi
	for file in "$root"/matching-logs/colmap_*matcher.log "$root"/matching-logs/colmap_extra_pairs.log; do
		[[ ! -f "$file" ]] || match_logs+=(--matcher-log "$file")
	done
	hold=()
	if ((${#match_logs[@]} == 0)); then
		hold=(--hold-reason "COLMAP matching did not produce any logs")
	fi
	python3 -m splat.scripts.colmap_feature_checkpoint "$database" \
		"$root/matched.db" "$COLMAP_EXPECTED_IMAGES" \
		--min-verified-pairs "${COLMAP_MIN_VERIFIED_PAIRS:-1}" "${match_logs[@]}" "${resume[@]}" "${hold[@]}"
	;;
mapping)
	[[ ! -s "$root/model/accepted-models.txt" ]] || exit 0
	require COLMAP_PHASE_PREVIOUS
	python3 -m ingestion.workflows.splat_camera_registration --help >/dev/null
	[[ -s "$COLMAP_INPUT/expected-images.json" ]] || die "Camera registration input is missing"
	raw="$root/raw-models"
	if [[ ! -d "$raw" ]]; then
		# A timed mapper hands off its best snapshot here, and the next attempt resumes it.
		export COLMAP_MAPPING_HANDOFF="$root/mapping-handoff"
		resumed="$(python3 -m splat.scripts.colmap_mapping_handoff resume --handoff "$COLMAP_MAPPING_HANDOFF")"
		if [[ -n "$resumed" ]]; then
			log "Resuming COLMAP mapping from $resumed"
			export COLMAP_MAPPER_INPUT_PATH="$resumed"
		fi
		stage_images
		cp -- "$COLMAP_PHASE_PREVIOUS" "$WORK_DIR/matched.db"
		export COLMAP_MAPPER_USE_GPU=0
		run_colmap_mapping "$WORK_DIR/matched.db" "$local_images" "$WORK_DIR/colmap"
		number_resumed_colmap_model "$WORK_DIR/colmap/sparse"
		staged="$(mktemp -d "$root/.raw.XXXXXX")"
		cp -a "$WORK_DIR/colmap/sparse/." "$staged/"
		find "$staged" -type f -exec sync {} +
		sync "$staged"
		mv -T -- "$staged" "$raw"
		sync "$root"
	fi
	# Keep all original models and write a registration screen per component.
	accepted="$COLMAP_PHASE_OUTPUT/accepted-models.txt"
	: >"$accepted"
	for model in "$raw"/*; do
		[[ -s "$model/cameras.bin" && -s "$model/images.bin" && -s "$model/points3D.bin" ]] || continue
		report="$COLMAP_PHASE_OUTPUT/registration/$(basename "$model")"
		mkdir -p "$report/text"
		if ! colmap model_converter --input_path "$model" --output_path "$report/text" --output_type TXT \
			2>&1 | tee "$report/model_converter.log"; then
			continue
		fi
		if python3 -m ingestion.workflows.splat_camera_registration \
			--expected "$COLMAP_INPUT/expected-images.json" --model "$report/text" \
			--output "$report/registration.json" 2>&1 | tee "$report/registration.log"; then
			printf '%s\n' "$(basename "$model")" >>"$accepted"
		fi
	done
	if [[ -d "$COLMAP_PHASE_OUTPUT/registration" ]]; then
		find "$COLMAP_PHASE_OUTPUT/registration" -type f -exec sync {} +
		find "$COLMAP_PHASE_OUTPUT/registration" -depth -type d -exec sync {} +
		sync "$COLMAP_PHASE_OUTPUT"
	fi
	[[ -s "$accepted" ]] || die "No COLMAP model passed registration. Raw models saved at $raw"
	published="$(mktemp -d "$root/.model.XXXXXX")"
	cp -a "$accepted" "$published/"
	ln -s ../raw-models "$published/raw"
	ln -s "../$(basename "$COLMAP_PHASE_OUTPUT")/registration" "$published/registration"
	sync "$published/accepted-models.txt" "$published"
	mv --no-clobber --no-target-directory "$published" "$root/model"
	[[ ! -d "$published" ]] || die "A COLMAP model was already published"
	sync "$root"
	;;
guided | triangulate | admit | screen)
	# The runner publishes each phase under the patch root and resumes a published one.
	# Its exit status reaches the owner: 3 marks a hold. The log stays with the patch.
	require COLMAP_MAPPING_ROOT
	require COLMAP_PATCH_ROOT
	require COLMAP_PATCH_SPEC
	spec="$WORK_DIR/patch-spec.json"
	printf '%s\n' "$COLMAP_PATCH_SPEC" >"$spec"
	python3 -m ingestion.workflows.splat_ground_phases "$phase" --base "$COLMAP_MAPPING_ROOT" \
		--root "$COLMAP_PATCH_ROOT" --prepared "$COLMAP_INPUT" --spec "$spec" \
		--threads "$COLMAP_PHASE_THREADS" 2>&1 | tee "$COLMAP_PHASE_OUTPUT/phase.log"
	;;
*)
	die "Unknown COLMAP phase: $phase"
	;;
esac
