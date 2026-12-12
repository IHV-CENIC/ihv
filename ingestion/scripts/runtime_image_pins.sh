#!/usr/bin/env bash

# Purpose: Read one ingestion image pin from ingestion/deploy/runtime-images.env.
# Usage: Source this file, then run `ingestion_runtime_image NAME`.
# Inputs: ingestion/deploy/runtime-images.env holds one
#   `export NAME=<image>@sha256:<64 hex>` line per image. No build context stages that file,
#   so a pin change rebuilds no image.
# Outputs: Prints the pinned image reference with no trailing newline.
# Exit behavior: Returns 2 when the file lacks exactly one immutable pin for NAME.

INGESTION_RUNTIME_IMAGES_FILE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/deploy/runtime-images.env"

# ingestion_runtime_image prints the pinned image for one variable name.
# Args:
#   $1: Variable name, for example SORTER_IMAGE or MAP_DAGSTER_IMAGE.
# Returns:
#   0: The file holds exactly one `export NAME=` line, and its value ends in a sha256 digest.
#   2: The line is missing, repeated, empty, or names a mutable tag. stderr names the file.
ingestion_runtime_image() {
	local name="$1" line value="" count=0
	if [[ -r "${INGESTION_RUNTIME_IMAGES_FILE}" ]]; then
		while IFS= read -r line || [[ -n "${line}" ]]; do
			if [[ "${line}" == "export ${name}="* ]]; then
				value="${line#"export ${name}="}"
				count=$((count + 1))
			fi
		done <"${INGESTION_RUNTIME_IMAGES_FILE}"
	fi
	if ((count != 1)) || [[ ! "${value}" =~ @sha256:[0-9a-f]{64}$ ]]; then
		echo "${INGESTION_RUNTIME_IMAGES_FILE} needs exactly one line:" \
			"export ${name}=<image>@sha256:<64 hex digits>" >&2
		return 2
	fi
	printf '%s' "${value}"
}
