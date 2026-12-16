#!/bin/sh
set -eu

# Purpose: Install the pinned, checksum-verified ExifTool release from its CPAN source archive.
# Usage: sh dev/install/install_exiftool.sh
# Pin: exiftool_version and exiftool_sha256 below are the one ExifTool pin of the Dagster,
#   sorter, and I360 MediaSDK images. Pin a CPAN production release. To see the newest one,
#   its SHA-256, and its changes, run `python3 -m dev.tools.check_exiftool_pin`.
# Sources: CPAN first, then BackPAN. SourceForge and exiftool.org keep only recent releases,
#   but BackPAN keeps every CPAN release, so a pinned version stays downloadable.
# Side effects: Installs ExifTool and its Perl modules under /usr/local, then removes build files.
# Exit behavior: Exits 2 when given arguments, because this file holds the pin. Fails on
#   download, checksum, build, install, or version mismatches.

exiftool_version=13.68
exiftool_sha256=5924f8d1c12f1ac2327eaa0fc59516506d3ae14fdaf5e691b025a0946c2453ef

if [ "$#" -ne 0 ]; then
    echo "install_exiftool.sh takes no arguments. Its pin is in the file." >&2
    exit 2
fi

archive_path=/tmp/ihv-exiftool.tar.gz
source_path=/tmp/ihv-exiftool-source

rm -rf "${source_path}"
mkdir -p "${source_path}"

archive_name="Image-ExifTool-${exiftool_version}.tar.gz"
downloaded=false
for base_url in \
    https://cpan.metacpan.org/authors/id/E/EX/EXIFTOOL/ \
    https://backpan.perl.org/authors/id/E/EX/EXIFTOOL/; do
    if curl --retry 4 --retry-all-errors --connect-timeout 30 --max-time 600 \
        --fail --silent --show-error --location \
        "${base_url}${archive_name}" --output "${archive_path}"; then
        downloaded=true
        break
    fi
done
if [ "${downloaded}" != true ]; then
    echo "ExifTool ${exiftool_version} is on neither CPAN nor BackPAN." >&2
    exit 1
fi
printf '%s  %s\n' "${exiftool_sha256}" "${archive_path}" | sha256sum --check --strict
tar -xzf "${archive_path}" -C "${source_path}" --strip-components=1
(
    cd "${source_path}"
    perl Makefile.PL
    make install
)
test "$(exiftool -ver)" = "${exiftool_version}"

rm -rf "${source_path}"
rm -f "${archive_path}"
