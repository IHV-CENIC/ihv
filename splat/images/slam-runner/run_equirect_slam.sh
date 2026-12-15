#!/usr/bin/env bash
# Purpose: Track a sequence of stabilized equirectangular panoramas with stella_vslam.
# Usage: run_equirect_slam.sh, configured by the environment below.
# Environment:
#   PANORAMA_ROOT         Folder that holds batch-*/panoramas/<frame>.jpg (required).
#   OUTPUT_DIR            New folder for every output (required). An existing folder fails.
#   FRAME_FIRST           First source frame index to track (default 0).
#   FRAME_LAST            Last source frame index to track (default: no limit).
#   SLAM_FPS              Panorama rate in frames per second (default 2).
#   SLAM_COLS, SLAM_ROWS  Tracking image size (default 1920 by 960).
#   SLAM_MASK_TOP         Fraction of rows masked at the top (default 0.05).
#   SLAM_MASK_BOTTOM      Fraction of rows masked at the bottom (default 0.15).
#   SCRATCH_DIR           Local folder for the resized images (default /scratch/slam).
#   RESIZE_JOBS           Parallel ffmpeg resize processes (default: CPU count).
#   SLAM_VOCAB            ORB vocabulary (default /opt/slam-runner/orb_vocab.fbow).
#   SLAM_CONFIG_TEMPLATE  Settings template (default /opt/slam-runner/equirectangular.yaml).
# Inputs/outputs: Reads the panoramas. Writes frames.tsv, config.yaml, frame_trajectory.txt,
#   keyframe_trajectory.txt, track_times.txt, map.msg, slam.log and receipt.json to OUTPUT_DIR.
#   frames.tsv binds each tracked sequence number and TUM timestamp to its source frame.
# Side effects: Writes resized copies under SCRATCH_DIR/images.
# Exit behavior: Fails before tracking when OUTPUT_DIR exists, when no panorama is in the
#   frame range, or when two batches hold the same frame. Propagates a stella_vslam failure.
set -euo pipefail

: "${PANORAMA_ROOT:?Set PANORAMA_ROOT to the folder that holds batch-*/panoramas}"
: "${OUTPUT_DIR:?Set OUTPUT_DIR to a new output folder}"
frame_first="${FRAME_FIRST:-0}"
frame_last="${FRAME_LAST:-}"
fps="${SLAM_FPS:-2}"
cols="${SLAM_COLS:-1920}"
rows="${SLAM_ROWS:-960}"
mask_top="${SLAM_MASK_TOP:-0.05}"
mask_bottom="${SLAM_MASK_BOTTOM:-0.15}"
scratch="${SCRATCH_DIR:-/scratch/slam}"
resize_jobs="${RESIZE_JOBS:-$(getconf _NPROCESSORS_ONLN)}"
vocab="${SLAM_VOCAB:-/opt/slam-runner/orb_vocab.fbow}"
template="${SLAM_CONFIG_TEMPLATE:-/opt/slam-runner/equirectangular.yaml}"

if [[ -e "$OUTPUT_DIR" ]]; then
	echo "OUTPUT_DIR already exists: $OUTPUT_DIR" >&2
	exit 1
fi
[[ -f "$vocab" ]] || {
	echo "Missing ORB vocabulary: $vocab" >&2
	exit 1
}

# List frame<TAB>path for each panorama in the range, sorted by frame number.
selection="$(mktemp)"
trap 'rm -f "$selection"' EXIT
find "$PANORAMA_ROOT" -path '*/panoramas/*.jpg' -type f |
	awk -v first="$frame_first" -v last="$frame_last" '{
		name = $0; sub(/.*\//, "", name); sub(/\.jpg$/, "", name)
		if (name !~ /^[0-9]+$/) next
		frame = name + 0
		if (frame < first || (last != "" && frame > last + 0)) next
		printf "%d\t%s\n", frame, $0
	}' | sort -n -k1,1 >"$selection"

if [[ ! -s "$selection" ]]; then
	echo "Found no panoramas in frames ${frame_first}-${frame_last:-end} under $PANORAMA_ROOT" >&2
	exit 1
fi
duplicate="$(cut -f1 "$selection" | uniq -d | head -n 1)"
if [[ -n "$duplicate" ]]; then
	echo "Two batches hold frame $duplicate" >&2
	exit 1
fi

mkdir -p "$OUTPUT_DIR" "$scratch/images"
# The example sorts image names as text and spaces timestamps by 1 / fps from zero.
awk -F '\t' -v fps="$fps" 'BEGIN { print "sequence\tframe\ttimestamp\tsource" }
	{ printf "%d\t%d\t%.6f\t%s\n", NR - 1, $1, (NR - 1) / fps, $2 }' \
	"$selection" >"$OUTPUT_DIR/frames.tsv"

tail -n +2 "$OUTPUT_DIR/frames.tsv" |
	awk -F '\t' -v dir="$scratch/images" '{ printf "%s\n%s/%06d.jpg\n", $4, dir, $1 }' |
	tr '\n' '\0' | xargs -0 -P "$resize_jobs" -n 2 sh -c \
		'ffmpeg -nostdin -loglevel error -y -i "$1" -vf "scale='"$cols:$rows"'" -q:v 2 "$2"' sh

mask_bottom_start="$(awk -v fraction="$mask_bottom" 'BEGIN { printf "%.2f", 1 - fraction }')"
sed -e "s/\"@FPS@\"/$fps/" -e "s/\"@COLS@\"/$cols/" -e "s/\"@ROWS@\"/$rows/" \
	-e "s/\"@MASK_TOP@\"/$mask_top/" -e "s/\"@MASK_BOTTOM_START@\"/$mask_bottom_start/" \
	"$template" >"$OUTPUT_DIR/config.yaml"

started="$(date +%s)"
run_image_slam -v "$vocab" -d "$scratch/images" -c "$OUTPUT_DIR/config.yaml" \
	--frame-skip 1 --no-sleep --auto-term --wait-loop-ba --viewer none -t 0 \
	--eval-log-dir "$OUTPUT_DIR" -o "$OUTPUT_DIR/map.msg" 2>&1 | tee "$OUTPUT_DIR/slam.log"
elapsed=$(($(date +%s) - started))

count_lines() { if [[ -f "$1" ]]; then wc -l <"$1" | tr -d ' '; else echo 0; fi; }
frames=$(($(count_lines "$OUTPUT_DIR/frames.tsv") - 1))
first="$(sed -n 2p "$OUTPUT_DIR/frames.tsv" | cut -f2)"
last="$(tail -n 1 "$OUTPUT_DIR/frames.tsv" | cut -f2)"
cat >"$OUTPUT_DIR/receipt.json" <<JSON
{
  "status": "finished",
  "frames": $frames,
  "tracked_frames": $(count_lines "$OUTPUT_DIR/frame_trajectory.txt"),
  "keyframes": $(count_lines "$OUTPUT_DIR/keyframe_trajectory.txt"),
  "first_frame": $first,
  "last_frame": $last,
  "fps": $fps,
  "size": [$cols, $rows],
  "slam_seconds": $elapsed,
  "stella_vslam_commit": "${STELLA_VSLAM_COMMIT:-unset}",
  "examples_commit": "${STELLA_VSLAM_EXAMPLES_COMMIT:-unset}",
  "vocab_sha256": "${ORB_VOCAB_SHA256:-unset}"
}
JSON
