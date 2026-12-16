"""Compare our ExifTool pin with the newest ExifTool production release on CPAN.

``dev/install/install_exiftool.sh`` sets the one ExifTool pin that the Dagster, sorter, and
I360 MediaSDK images install. This command reads that pin and asks MetaCPAN for the newest
production release. When CPAN has a newer one, it prints its version, its SHA-256, and the
ExifTool change notes since our pin. It changes no file. We read the notes before we update
the pin, because a new release can rename tags that our code reads.

Run it from the repository root with ``python3 -m dev.tools.check_exiftool_pin``. It exits 0
when the pin is current or a newer release exists. It exits 1 when the pin is not the CPAN
production release with the same SHA-256, because the installer could not install it.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
INSTALLER = REPOSITORY_ROOT / "dev/install/install_exiftool.sh"
RELEASE_URL = "https://fastapi.metacpan.org/v1/release/Image-ExifTool"
CHANGES_URL = (
    "https://fastapi.metacpan.org/v1/source/EXIFTOOL/Image-ExifTool-{version}/Changes"
)
MAX_RESPONSE_BYTES = 16 * 1024 * 1024

_PIN_LINE = re.compile(r"^exiftool_(version|sha256)=(\S*)$", re.MULTILINE)
_VERSION = re.compile(r"\d+\.\d+")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHANGES_HEADER = re.compile(
    r"^[A-Z][a-z]+\.? \d{1,2}, \d{4} - Version (\d+\.\d+)\b.*$", re.MULTILINE
)


@dataclass(frozen=True)
class Release:
    """One ExifTool release, as our pin or as a CPAN record.

    Attributes:
        version: ExifTool version, such as ``13.68``.
        sha256: SHA-256 of the CPAN source archive ``Image-ExifTool-<version>.tar.gz``.
        date: Release date as ``YYYY-MM-DD``, or empty for our pin.
    """

    version: str
    sha256: str
    date: str = ""


def read_pin(installer_text: str) -> Release:
    """Return the ExifTool pin that the installer sets.

    Args:
        installer_text: Text of ``dev/install/install_exiftool.sh``.

    Returns:
        The pinned version and SHA-256.

    Raises:
        ValueError: If the text does not set ``exiftool_version`` and ``exiftool_sha256`` once
            each, or if either value is malformed.
    """

    values: dict[str, list[str]] = {"version": [], "sha256": []}
    for name, value in _PIN_LINE.findall(installer_text):
        values[name].append(value)
    if len(values["version"]) != 1 or len(values["sha256"]) != 1:
        raise ValueError(
            "The installer must set exiftool_version and exiftool_sha256 once each."
        )
    release = Release(values["version"][0], values["sha256"][0])
    if not _VERSION.fullmatch(release.version) or not _SHA256.fullmatch(release.sha256):
        raise ValueError(
            "exiftool_version must look like 13.68, and exiftool_sha256 must be 64 lowercase"
            " hexadecimal characters."
        )
    return release


def newest_release(record: Mapping[str, object]) -> Release:
    """Return the release in a MetaCPAN record for the newest production release.

    Args:
        record: JSON object from ``RELEASE_URL``.

    Returns:
        The newest production release with its date and archive SHA-256.

    Raises:
        ValueError: If the record is not the latest production release, or a field is
            malformed.
    """

    if record.get("status") != "latest" or record.get("maturity") != "released":
        raise ValueError("MetaCPAN did not return the latest production release.")
    release = Release(
        str(record.get("version", "")),
        str(record.get("checksum_sha256", "")),
        str(record.get("date", ""))[:10],
    )
    if not _VERSION.fullmatch(release.version) or not _SHA256.fullmatch(release.sha256):
        raise ValueError("The MetaCPAN record has a malformed version or SHA-256.")
    return release


def changes_since(changes_text: str, pinned_version: str) -> str:
    """Return the ExifTool change notes for each version newer than the pin.

    Args:
        changes_text: The ``Changes`` file of a CPAN release, newest version first.
        pinned_version: Our pinned version. Its notes and older ones are left out.

    Returns:
        The notes of the newer versions, newest first, separated by blank lines.
    """

    pinned = Decimal(pinned_version)
    headers = list(_CHANGES_HEADER.finditer(changes_text))
    sections: list[str] = []
    for index, header in enumerate(headers):
        if Decimal(header.group(1)) <= pinned:
            break
        end = headers[index + 1].start() if index + 1 < len(headers) else len(changes_text)
        sections.append(changes_text[header.start() : end].rstrip())
    return "\n\n".join(sections)


def report(pin: Release, fetch: Callable[[str], bytes]) -> tuple[int, str]:
    """Compare the pin with CPAN and return the exit code and the report text.

    Args:
        pin: The pin from the installer.
        fetch: Returns the body of one URL. The command passes an HTTPS reader.

    Returns:
        ``(0, text)`` when the pin is current or CPAN has a newer production release.
        ``(1, text)`` when the pin is not CPAN's production release with the same SHA-256.

    Raises:
        ValueError: If MetaCPAN returns a record that is not the latest production release.
    """

    newest = newest_release(json.loads(fetch(RELEASE_URL)))
    lines = [
        f"Pinned ExifTool: {pin.version}",
        f"Newest CPAN production release: {newest.version} ({newest.date})",
    ]
    if Decimal(pin.version) > Decimal(newest.version):
        lines.append(
            f"ExifTool {pin.version} is a development release, which CPAN does not have."
            " The installer cannot download it."
        )
        return 1, "\n".join(lines)
    if pin.version == newest.version:
        if pin.sha256 != newest.sha256:
            lines.append(f"The pinned SHA-256 differs from CPAN's SHA-256 {newest.sha256}.")
            return 1, "\n".join(lines)
        lines.append("The pin is current.")
        return 0, "\n".join(lines)
    changes = fetch(CHANGES_URL.format(version=newest.version)).decode("utf-8")
    lines += [
        f"SHA-256: {newest.sha256}",
        "To update, set exiftool_version and exiftool_sha256 in"
        " dev/install/install_exiftool.sh.",
        "",
        f"Changes since {pin.version}:",
        "",
        changes_since(changes, pin.version),
    ]
    return 0, "\n".join(lines)


def _fetch(url: str) -> bytes:
    """Return the body of one HTTPS URL, read up to ``MAX_RESPONSE_BYTES``."""

    request = Request(url, headers={"User-Agent": "exiftool-pin-check"})
    with urlopen(request, timeout=30) as response:
        body: bytes = response.read(MAX_RESPONSE_BYTES)
    return body


def main(argv: Sequence[str] | None = None) -> int:
    """Print the pin report and return its exit code.

    Args:
        argv: Command-line arguments. The command takes none besides ``--help``.

    Returns:
        The exit code from :func:`report`.
    """

    parser = argparse.ArgumentParser(
        description="Compare our ExifTool pin with the newest CPAN production release."
    )
    parser.parse_args(argv)
    exit_code, text = report(read_pin(INSTALLER.read_text(encoding="utf-8")), _fetch)
    print(text)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
