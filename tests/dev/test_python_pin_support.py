"""Behavior of the pip install reader that the package pin rules use."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support import python_pin_support
from tests.support.python_pin_support import pip_packages, pip_requirements


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Read files from a temporary repository instead of ours."""
    monkeypatch.setattr(python_pin_support, "REPO_ROOT", tmp_path)
    return tmp_path


def _write(root: Path, relative_path: str, text: str) -> str:
    """Write one file into the temporary repository and return its relative path."""
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return relative_path


def test_reads_quoted_arguments_and_skips_options_paths_and_urls(repository: Path) -> None:
    """A quoted requirement counts, and an option value, a local path, or a URL does not."""
    dockerfile = _write(
        repository,
        "Dockerfile",
        "RUN python -m pip install --no-cache-dir --timeout 30 \\\n"
        "    \"boto3>=1.43.74,<2\" 'pyyaml==6.0.3' /tmp/local.whl ./src \\\n"
        "    git+https://example.com/project.git >/dev/null 2>&1\n",
    )

    assert pip_requirements(dockerfile) == ["boto3>=1.43.74,<2", "pyyaml==6.0.3"]


def test_reads_versions_from_arg_defaults_and_copied_files(repository: Path) -> None:
    """An ARG default fills ${NAME}, and a -c file gives a bare requirement its version."""
    _write(repository, "image/requirements.txt", "numpy\nfastapi==0.165.2\n")
    _write(repository, "dev/install/constraints/pair.txt", "numpy==2.5.5\n")
    dockerfile = _write(
        repository,
        "image/Dockerfile",
        "ARG PIP_VERSION=26.2.1\n"
        "COPY image/requirements.txt /tmp/requirements.txt\n"
        "COPY dev/install/constraints/pair.txt /tmp/constraints.txt\n"
        "RUN pip install pip==${PIP_VERSION} \\\n"
        "    && pip install -r /tmp/requirements.txt -c /tmp/constraints.txt\n",
    )

    assert pip_requirements(dockerfile) == ["pip==26.2.1", "numpy==2.5.5", "fastapi==0.165.2"]
    assert pip_packages(dockerfile)["fastapi"] == "fastapi==0.165.2"


def test_reads_a_file_copied_from_a_context_folder(repository: Path) -> None:
    """A COPY source under a staged context folder such as runtime/ maps to our file."""
    _write(repository, "storage/backup-requirements.txt", "s3transfer==0.17.1\n")
    dockerfile = _write(
        repository,
        "storage/Dockerfile",
        "COPY runtime/storage/backup-requirements.txt /tmp/backup.txt\n"
        "RUN python3 -m pip install -r /tmp/backup.txt\n",
    )

    assert pip_requirements(dockerfile) == ["s3transfer==0.17.1"]


def test_skips_comments_and_prose(repository: Path) -> None:
    """Only a command at the start of a line or after && is read, not a sentence about one."""
    script = _write(
        repository,
        "job.py",
        '"""Standard library only - no pip install, so the job starts fast."""\n'
        "# pip install pandas\n"
        'SCRIPT = """set -e\n'
        "python -m pip install --no-deps 'timm==1.0.30'\n"
        'echo "Install it with: .venv/bin/python -m pip install cvat-cli"\n'
        '"""\n',
    )

    assert pip_requirements(script) == ["timm==1.0.30"]


def test_names_a_package_without_a_version(repository: Path) -> None:
    """A package with no version comes back as its bare name, so the rule can fail on it."""
    script = _write(repository, "install.sh", 'set -e\n"${VENV}/bin/pip" install pandas\n')

    assert pip_requirements(script) == ["pandas"]


def test_accepts_a_requirements_file_that_the_same_file_writes(repository: Path) -> None:
    """A -r file that a command writes from a copied file needs no COPY of its own."""
    _write(repository, "image/requirements.txt", "torch==2.15.0\n")
    dockerfile = _write(
        repository,
        "image/Dockerfile",
        "COPY image/requirements.txt /tmp/requirements.txt\n"
        "RUN grep -x 'torch==.*' /tmp/requirements.txt > /tmp/torch.txt \\\n"
        "    && pip install --no-deps -r /tmp/torch.txt\n",
    )

    assert pip_requirements(dockerfile) == []


def test_fails_on_a_requirements_file_that_is_not_copied(repository: Path) -> None:
    """A -r file that no COPY or command supplies fails, so no install is left unread."""
    dockerfile = _write(repository, "Dockerfile", "RUN pip install -r /tmp/missing.txt\n")

    with pytest.raises(AssertionError, match="-r /tmp/missing.txt is not a copied file"):
        pip_requirements(dockerfile)
