#!/bin/sh
set -eu

# Purpose: Install one checksum-verified ExifTool release from its CPAN source archive.
# Usage: sh dev/install/install_exiftool.sh VERSION SHA256
# Inputs: VERSION selects a CPAN release, and SHA256 verifies its exact contents.
# Sources: CPAN first, then BackPAN. SourceForge and exiftool.org keep only recent releases,
#   but BackPAN keeps every CPAN release, so a pinned version stays downloadable.
# Side effects: Installs ExifTool and its Perl modules under /usr/local, then removes build files.
# Exit behavior: Fails on download, checksum, build, install, or version mismatches.

version="${1:?ExifTool version is required}"
expected_sha256="${2:?ExifTool SHA-256 is required}"
archive_path=/tmp/ihv-exiftool.tar.gz
source_path=/tmp/ihv-exiftool-source

rm -rf "${source_path}"
mkdir -p "${source_path}"

archive_name="Image-ExifTool-${version}.tar.gz"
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
    echo "ExifTool ${version} is on neither CPAN nor BackPAN." >&2
    exit 1
fi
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
