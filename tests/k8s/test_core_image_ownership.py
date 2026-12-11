"""Keep core support-image build contexts independent of the MCP source tree."""

import os
from pathlib import Path
import tarfile

import pytest

from k8s.images import image_push_pipeline as pipeline
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize("image_key", ["sorter", "publisher"])
def test_core_support_context_contains_no_mcp_source(tmp_path, monkeypatch, image_key):
    """Core sorter and publisher recipes must export without retrieval-package inputs."""
    executable = tmp_path / "bin/kubectl"
    executable.parent.mkdir()
    write_executable(executable, '#!/bin/sh\necho "Unexpected cluster call" >&2\nexit 99\n')
    monkeypatch.setenv("PATH", str(executable.parent) + os.pathsep + os.environ["PATH"])
    archive = tmp_path / "context.tgz"
    pipeline.prepare(Path(__file__).parents[2], pipeline.IMAGES[image_key], archive)
    with tarfile.open(archive) as bundle:
        names = {name.removeprefix("./") for name in bundle.getnames()}
    assert not any(name == "mcp" or name.startswith("mcp/") for name in names)
    if image_key == "sorter":
        assert "ingestion/sorter/sort_unsorted_media_by_block.py" in names
    else:
        assert "k8s/images/publish_image_archive.sh" in names
