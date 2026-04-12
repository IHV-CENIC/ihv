#!/usr/bin/env bash

# Shared shell runtime helpers for the splat container entrypoints.
#
# This file intentionally lives under `splat/images/splat-trainer/` because that path is part
# of the trainer image build context and is still reachable from the broader `splat/` build
# context used by the COLMAP image. Keeping one checked-in copy avoids reintroducing duplicated
# runtime scaffolding in both long entrypoint scripts.

log() {
	echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2
}

timing_log() {
	local name="$1"
	local seconds="$2"
	local work_dir="${WORK_DIR:-/work}"
	local logs_dir="${work_dir%/}/logs"
	mkdir -p "$logs_dir"
	printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$name" "$seconds" >>"${logs_dir%/}/timing.log"
}

die() {
	log "ERROR: $*"
	exit 1
}

require() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		die "Missing required env var: ${name}"
	fi
}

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