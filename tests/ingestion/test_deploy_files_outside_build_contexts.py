"""The Dagster and sorter build contexts hold no file that names their own image digests.

The manifests and scripts under ``ingestion/deploy/`` pin the Dagster and sorter images. If a
build context held one of them, each pin commit would change the input hash of the image that
it pins, and the next build would publish a new digest to pin again.
"""

from __future__ import annotations

import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

import pytest

from k8s.images.image_push_pipeline import IMAGES, prepare

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_FOLDER = ("ingestion", "deploy")
DEPLOY_SUFFIXES = {".env", ".list", ".md", ".yaml", ".yml"}


def _context_files(tmp_path: Path, key: str) -> dict[PurePosixPath, bytes]:
    """Export the real context of one catalog image and return its files by path."""
    prepared = prepare(REPOSITORY_ROOT, IMAGES[key], tmp_path / "context.tgz")
    files: dict[PurePosixPath, bytes] = {}
    with tarfile.open(prepared.archive) as bundle:
        for member in bundle:
            source = bundle.extractfile(member) if member.isfile() else None
            if source is not None:
                with source:
                    files[PurePosixPath(member.name)] = source.read()
    return files


@pytest.mark.parametrize("key", ["dagster", "sorter"])
def test_ingestion_contexts_hold_no_deploy_file_or_document(tmp_path: Path, key: str) -> None:
    """Only the image's own Dockerfile comes from the deploy folder. No document is staged."""
    files = _context_files(tmp_path, key)

    deploy = [path for path in files if path.parts[:2] == DEPLOY_FOLDER]
    assert len(deploy) == 1, deploy
    assert deploy[0].name.startswith("Dockerfile.")
    assert [path for path in files if path.suffix in DEPLOY_SUFFIXES] == []


@pytest.mark.parametrize("key", ["dagster", "sorter"])
def test_ingestion_contexts_never_name_their_own_image_digest(
    tmp_path: Path, key: str
) -> None:
    """A pin of this image anywhere in its context would make each pin commit rebuild it."""
    reference = re.compile(
        rb"/" + re.escape(IMAGES[key].name.encode()) + rb"@sha256:[0-9a-f]{64}"
    )

    files = _context_files(tmp_path, key)

    assert files
    assert [path for path, content in files.items() if reference.search(content)] == []


def test_no_source_list_names_the_deploy_folder() -> None:
    """No image source list names ``ingestion/deploy/``, a path in it, or a folder above it.

    The export tests above cover two images. This check covers the source list of each image.
    """
    lists = subprocess.run(
        ["git", "ls-files", "*sources.list"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert "ingestion/deploy/dagster/k8s/dagster-sources.list" in lists
    deploy = "/".join(DEPLOY_FOLDER) + "/"
    staged = [
        f"{source_list}: {entry}"
        for source_list in lists
        for entry in (REPOSITORY_ROOT / source_list).read_text(encoding="utf-8").split()
        if entry.startswith(deploy) or (entry.endswith("/") and deploy.startswith(entry))
    ]
    assert staged == []
