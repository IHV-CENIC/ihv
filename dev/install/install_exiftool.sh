#!/bin/sh
set -eu

# Purpose: Install one checksum-verified ExifTool release from the upstream source archive.
# Usage: sh dev/install/install_exiftool.sh VERSION SHA256
# Inputs: VERSION selects the SourceForge archive and SHA256 verifies its exact contents.
# Side effects: Installs ExifTool and its Perl modules under /usr/local, then removes build files.
# Exit behavior: Fails on download, checksum, build, install, or version mismatches.

version="${1:?ExifTool version is required}"
expected_sha256="${2:?ExifTool SHA-256 is required}"
archive_path=/tmp/ihv-exiftool.tar.gz
source_path=/tmp/ihv-exiftool-source

rm -rf "${source_path}"
mkdir -p "${source_path}"

curl --retry 4 --retry-all-errors --connect-timeout 30 --max-time 600 \
    --fail --silent --show-error --location \
    "https://sourceforge.net/projects/exiftool/files/Image-ExifTool-${version}.tar.gz/download" \
    --output "${archive_path}"
printf '%s  %s\n' "${expected_sha256}" "${archive_path}" | sha256sum --check --strict
tar -xzf "${archive_path}" -C "${source_path}" --strip-components=1
(
    cd "${source_path}"
    perl Makefile.PL
    make install
)
test "$(exiftool -ver)" = "${version}"

rm -rf "${source_path}"
rm -f "${archive_path}"
