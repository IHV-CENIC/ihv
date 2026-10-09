"""Stage the pinned CVAT frontend source and apply the SAM3 text-prompt patch."""

from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import urllib.request


CVAT_VERSION = "2.73.0"
SOURCE_URL = f"https://codeload.github.com/cvat-ai/cvat/tar.gz/refs/tags/v{CVAT_VERSION}"
SOURCE_SHA256 = "3361e62c9eb16b6b99df88f66d5a48ed14346fdb8d7c757ab129ef127fcae7db"


def prepare_source(destination: Path, archive: bytes) -> None:
    """Verify upstream bytes before extraction and reject patches with source drift."""
    if hashlib.sha256(archive).hexdigest() != SOURCE_SHA256:
        raise ValueError("CVAT frontend source checksum does not match")
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as source:
        source.extractall(destination, filter="data")
    root = destination / f"cvat-{CVAT_VERSION}"
    patch = Path(__file__).with_name("sam3-text-prompt.patch")
    subprocess.run(
        ["patch", "--batch", "--fuzz=0", "-p1", "-i", str(patch.resolve())],
        cwd=root,
        check=True,
    )


def main() -> None:
    """Download and stage one immutable CVAT source tree for the image build."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    with urllib.request.urlopen(SOURCE_URL, timeout=120) as response:
        archive = response.read()
    prepare_source(args.destination, archive)


if __name__ == "__main__":
    main()
