"""Prepare the pinned scheduler source with the reviewed diagnostic patch."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from typing import Any


OWNER = Path(__file__).resolve().parent


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_source(archive: Path, output: Path) -> Path:
    """Create a new source directory after checking the archive and owned files.

    An existing output is never overwritten. A failed preparation retains its
    incomplete receipt. Only a complete receipt qualifies the prepared source.
    """
    manifest: dict[str, Any] = json.loads((OWNER / "manifest.json").read_text())
    if _sha256(archive) != manifest["source_archive_sha256"]:
        raise ValueError("The source archive does not match the pinned hash.")
    output.mkdir(exist_ok=False)
    receipt: dict[str, Any] = {"complete": False, "source_commit": manifest["source_commit"]}
    receipt_path = output / "qualification.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    with tarfile.open(archive) as source:
        if {item.name.split("/")[0] for item in source.getmembers()} != {
            manifest["source_root"]
        }:
            raise ValueError("The source archive has an unexpected root directory.")
        source.extractall(output, filter="data")
    source_root = output / manifest["source_root"]
    for name, expected in manifest["input_hashes"].items():
        if _sha256(source_root / name) != expected:
            raise ValueError("A source input does not match the pinned hash.")
    subprocess.run(
        ["patch", "--batch", "--fuzz=0", "-p1", "-i", str(OWNER / manifest["patch"])],
        cwd=source_root,
        check=True,
        capture_output=True,
        text=True,
    )
    for target, asset in manifest["injected_files"].items():
        destination = source_root / target
        if destination.exists():
            raise FileExistsError("A diagnostic asset already exists in the source.")
        shutil.copyfile(OWNER / asset, destination)
    for name, expected in manifest["output_hashes"].items():
        if _sha256(source_root / name) != expected:
            raise ValueError("A prepared source file does not match its reviewed hash.")
    for name in ("go.mod", "go.sum"):
        if _sha256(source_root / name) != manifest["input_hashes"][name]:
            raise ValueError("The diagnostic patch changed module inputs.")
    receipt.update(
        complete=True,
        archive_sha256=manifest["source_archive_sha256"],
        source_root=source_root.name,
        output_hashes=manifest["output_hashes"],
    )
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    return source_root


def main() -> None:
    """Prepare one new source directory from an explicitly supplied archive."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(prepare_source(args.archive.resolve(), args.output.resolve()))


if __name__ == "__main__":
    main()
