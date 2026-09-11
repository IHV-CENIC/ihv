#!/bin/sh
set -eu

# Inspect open data files for one Linux process without reading file contents.
# Usage: read-transfer-files.sh PID [path-prefix]
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
	echo "Usage: $0 PID [path-prefix]" >&2
	exit 2
fi
pid="$1"
prefix="${2:-/data/}"
case "$pid" in
'' | *[!0-9]*)
	echo "PID must be a positive integer" >&2
	exit 2
	;;
esac
if [ "$pid" -eq 0 ] || [ ! -d "/proc/$pid/fd" ]; then
	echo "Process file descriptors are unavailable" >&2
	exit 1
fi
for fd in /proc/"$pid"/fd/*; do
	destination=$(readlink "$fd") || continue
	case "$destination" in
	"$prefix"*)
		printf '%s ' "$fd"
		stat -Lc 'size=%s' "$fd"
		cat "/proc/$pid/fdinfo/${fd##*/}"
		;;
	esac
done
