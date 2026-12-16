"""Contracts for the ingestion image pins that live outside every build context."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.support.shell_script_test_support import run_shell

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PIN_FILE = "ingestion/deploy/runtime-images.env"
READER = "ingestion/deploy/scripts/runtime_image_pins.sh"
DAGSTER_RENDERER = "ingestion/deploy/dagster/scripts/render_dagster_manifest.sh"
DAGSTER_MANIFEST = "ingestion/deploy/dagster/k8s/dagster.yaml"
REGISTRY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/"
PIN_REPOSITORIES = {
    "MAP_DAGSTER_IMAGE": "ihv-map-dagster",
    "SORTER_IMAGE": "ihv-sort-unsorted",
}
DIGEST = "@sha256:" + "c" * 64


def _pins() -> dict[str, str]:
    """Return the checked-in pins by name. Each line is a comment or one new `export` pin."""
    pins: dict[str, str] = {}
    for line in (REPOSITORY_ROOT / PIN_FILE).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        assert line.startswith("export "), line
        name, value = line.removeprefix("export ").split("=", 1)
        assert name not in pins, name
        pins[name] = value
    return pins


def _stage_reader(root: Path, pins: str) -> None:
    """Copy the reader under ``root`` beside a pin file that holds ``pins``."""
    (root / READER).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPOSITORY_ROOT / READER, root / READER)
    (root / PIN_FILE).parent.mkdir(parents=True, exist_ok=True)
    (root / PIN_FILE).write_text(pins, encoding="utf-8")


def _read_pin(root: Path, name: str) -> subprocess.CompletedProcess[str]:
    """Run the reader from ``root`` for one pin name."""
    return run_shell(f"ingestion_runtime_image {name}", sources=[READER], cwd=root)


def test_no_source_list_stages_the_pin_file() -> None:
    """A pin commit must not change the input hash of any image.

    Each builder stages only the files and folders that its source list names. So the pin file
    stays out of every context when no list names it or a folder above it.
    """
    lists = subprocess.run(
        ["git", "ls-files", "*sources.list"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert "ingestion/deploy/dagster/k8s/dagster-sources.list" in lists
    assert "ingestion/deploy/sorter/k8s/sort-unsorted-sources.list" in lists
    staged = [
        f"{source_list}: {entry}"
        for source_list in lists
        for entry in (REPOSITORY_ROOT / source_list).read_text(encoding="utf-8").split()
        if entry == PIN_FILE or (entry.endswith("/") and PIN_FILE.startswith(entry))
    ]
    assert staged == []


def test_each_pin_is_one_immutable_digest() -> None:
    """The pin file holds one registry digest for each ingestion image and nothing else."""
    pins = _pins()
    assert set(pins) == set(PIN_REPOSITORIES)
    for name, repository in PIN_REPOSITORIES.items():
        assert re.fullmatch(
            re.escape(REGISTRY + repository) + r"@sha256:[0-9a-f]{64}", pins[name]
        )


@pytest.mark.parametrize("name", sorted(PIN_REPOSITORIES))
def test_reader_prints_the_checked_in_pin_exactly(name: str) -> None:
    """The reader prints each checked-in pin with no added newline."""
    result = _read_pin(REPOSITORY_ROOT, name)
    assert result.returncode == 0, result.stderr
    assert result.stdout == _pins()[name]


@pytest.mark.parametrize(
    "pins",
    [
        pytest.param(
            "export MAP_DAGSTER_IMAGE=registry/dagster" + DIGEST + "\n", id="missing"
        ),
        pytest.param(
            "export SORTER_IMAGE=registry/sorter" + DIGEST + "\n"
            "export SORTER_IMAGE=registry/other" + DIGEST + "\n",
            id="duplicate",
        ),
        pytest.param("export SORTER_IMAGE=registry/sorter:latest\n", id="mutable-tag"),
        pytest.param("SORTER_IMAGE=registry/sorter" + DIGEST + "\n", id="no-export"),
        pytest.param("export SORTER_IMAGE=\n", id="empty"),
    ],
)
def test_reader_refuses_a_missing_duplicate_or_mutable_pin(tmp_path: Path, pins: str) -> None:
    """A bad pin returns 2 with empty stdout, and stderr names the pin file and the pin."""
    _stage_reader(tmp_path, pins)
    result = _read_pin(tmp_path, "SORTER_IMAGE")
    assert result.returncode == 2
    assert result.stdout == ""
    assert "runtime-images.env" in result.stderr
    assert "SORTER_IMAGE" in result.stderr


def test_reader_skips_comments_and_other_pins(tmp_path: Path) -> None:
    """Comment lines and other pins do not change the selected value."""
    image = "registry/sorter" + DIGEST
    _stage_reader(
        tmp_path,
        "# SORTER_IMAGE=registry/old" + DIGEST + "\n"
        "export MAP_DAGSTER_IMAGE=registry/dagster" + DIGEST + "\n"
        "export SORTER_IMAGE=" + image + "\n",
    )
    result = _read_pin(tmp_path, "SORTER_IMAGE")
    assert result.returncode == 0, result.stderr
    assert result.stdout == image


def test_dagster_render_puts_the_pin_in_each_image_field() -> None:
    """The rendered manifest equals the checked-in one with each placeholder set to the pin."""
    result = subprocess.run(
        ["bash", DAGSTER_RENDERER],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    template = (REPOSITORY_ROOT / DAGSTER_MANIFEST).read_text(encoding="utf-8")
    assert template.count("__MAP_DAGSTER_IMAGE__") == 3
    image = _pins()["MAP_DAGSTER_IMAGE"]
    assert result.stdout == template.replace("__MAP_DAGSTER_IMAGE__", image)
    assert not re.search(r"__[A-Z0-9_]+__", result.stdout)


def test_dagster_render_prints_nothing_without_a_pin(tmp_path: Path) -> None:
    """A failed pin read leaves stdout empty, so a piped apply gets no objects."""
    _stage_reader(tmp_path, "export SORTER_IMAGE=registry/sorter" + DIGEST + "\n")
    for path in (DAGSTER_RENDERER, DAGSTER_MANIFEST, "k8s/jobs/manifest_rendering.sh"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPOSITORY_ROOT / path, tmp_path / path)
    result = subprocess.run(
        ["bash", DAGSTER_RENDERER],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "MAP_DAGSTER_IMAGE" in result.stderr
