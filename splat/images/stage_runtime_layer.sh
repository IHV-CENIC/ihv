#!/bin/sh
set -eu

# Purpose: Stage the COPY files of a COPY-only Dockerfile as one layer tar for crane.
# Usage: sh splat/images/stage_runtime_layer.sh CONTEXT DOCKERFILE OUTPUT_DIR
# Environment: None. The build Pod runs this script as root in its stage-context step.
# Inputs/outputs: Reads DOCKERFILE, a path under CONTEXT, and the context files that its COPY
#   lines name. Writes OUTPUT_DIR/rootfs, OUTPUT_DIR/layer.tar, and OUTPUT_DIR/entrypoint, which
#   holds the exec-form ENTRYPOINT as the comma-separated value of crane --entrypoint.
# Side effects: Replaces those three paths in OUTPUT_DIR, which can be a mount point. Sets owner
#   0:0 on the staged files, as a Kaniko COPY does.
# Exit behavior: Exits 2 for an instruction other than ARG, FROM, a two-argument COPY, and an
#   exec-form ENTRYPOINT, and propagates copy, chown, and tar failures.
# Notes: ARG and FROM name the parent, which the build passes to crane. A folder source copies
#   its contents, and a destination that ends in / receives a file source. Like the repository
#   .dockerignore, the layer leaves out __pycache__ folders and .pyc files.

fail() {
	echo "$*" >&2
	exit 2
}

[ "$#" -eq 3 ] || fail "Usage: $0 CONTEXT DOCKERFILE OUTPUT_DIR"
context="$1"
dockerfile="$1/$2"
[ -f "${dockerfile}" ] || fail "Missing Dockerfile: ${dockerfile}"
mkdir -p "$3"
output="$(cd "$3" && pwd)"
rootfs="${output}/rootfs"
# The build Pod mounts OUTPUT_DIR, so remove only what this script writes there.
rm -rf "${rootfs}" "${output}/layer.tar" "${output}/entrypoint"
mkdir "${rootfs}"

entrypoint=""
copies=0
while IFS= read -r line || [ -n "${line}" ]; do
	set -f
	# shellcheck disable=SC2086 # Split the instruction into its words.
	set -- ${line}
	set +f
	[ "$#" -gt 0 ] || continue
	case "$1" in
	"#"* | ARG | FROM) ;;
	COPY)
		[ "$#" -eq 3 ] || fail "Only COPY <source> <destination> is supported: ${line}"
		src="$2"
		dst="$3"
		case "${src}" in
		/* | -* | .. | ../* | */.. | */../*) fail "COPY source must stay inside the context: ${line}" ;;
		esac
		case "${dst}" in
		/*) ;;
		*) fail "COPY destination must be absolute: ${line}" ;;
		esac
		case "${dst}" in
		*/.. | */../*) fail "COPY destination must not contain ..: ${line}" ;;
		esac
		if [ -d "${context}/${src}" ]; then
			mkdir -p "${rootfs}${dst}"
			cp -a "${context}/${src%/}/." "${rootfs}${dst}"
		elif [ "${dst%/}" != "${dst}" ]; then
			mkdir -p "${rootfs}${dst}"
			cp -a "${context}/${src}" "${rootfs}${dst}"
		else
			mkdir -p "${rootfs}$(dirname "${dst}")"
			cp -a "${context}/${src}" "${rootfs}${dst}"
		fi
		copies=$((copies + 1))
		;;
	ENTRYPOINT)
		form="$(printf '%s\n' "${line#ENTRYPOINT}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
		# crane splits --entrypoint at commas, so an argument must not hold one.
		printf '%s\n' "${form}" |
			grep -Eq '^\["[^", \\]+"([[:space:]]*,[[:space:]]*"[^", \\]+")*\]$' ||
			fail "ENTRYPOINT must use the exec form with plain arguments: ${line}"
		entrypoint="$(printf '%s\n' "${form}" | sed 's/^\["//; s/"\]$//; s/"[[:space:]]*,[[:space:]]*"/,/g')"
		;;
	*) fail "Unsupported instruction in a COPY-only Dockerfile: ${line}" ;;
	esac
done <"${dockerfile}"

[ "${copies}" -gt 0 ] || fail "A COPY-only Dockerfile must copy at least one file: ${dockerfile}"
[ -n "${entrypoint}" ] || fail "A COPY-only Dockerfile must set an exec-form ENTRYPOINT: ${dockerfile}"

find "${rootfs}" -name __pycache__ -type d -prune -exec rm -rf {} +
find "${rootfs}" -name '*.pyc' -type f -exec rm -f {} +
chown -R 0:0 "${rootfs}"
# Name the top-level entries, so that the tar holds no entry for the image root.
# macOS tar adds a ._ entry for each file with an extended attribute, and macOS can tag new
# files with com.apple.provenance. COPYFILE_DISABLE stops those entries. Other tars ignore it.
(cd "${rootfs}" && COPYFILE_DISABLE=1 tar -cf "${output}/layer.tar" -- *)
printf '%s\n' "${entrypoint}" >"${output}/entrypoint"
tar -tvf "${output}/layer.tar"
echo "Entrypoint: ${entrypoint}"
