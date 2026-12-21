"""Keep shell and review-pipeline native image identities in agreement."""

import re
import shlex
from pathlib import Path

import pytest
from k8s.images.native_image_catalog import load_native_image_catalog

from tests.support.shell_script_test_support import run_shell, write_executable

ROOT = Path(__file__).resolve().parents[3]
ENTRIES = load_native_image_catalog()


def test_catalog_has_unique_components_and_existing_context_inputs():
    """Keep component identities and optional review selectors unique and complete."""
    assert len({(entry.family, entry.component) for entry in ENTRIES}) == len(ENTRIES)
    review_keys = [entry.review_key for entry in ENTRIES if entry.review_key is not None]
    assert len(set(review_keys)) == len(review_keys)
    for entry in ENTRIES:
        assert entry.family in {"runtime", "cvat"}
        assert (ROOT / entry.dockerfile).is_file()
        assert entry.name and entry.export_name.isupper()
        if entry.sources_file is not None:
            assert (ROOT / entry.sources_file).is_file()
    frontend = next(entry for entry in ENTRIES if entry.component == "semantic-frontend")
    assert frontend.family == "cvat" and frontend.review_key is None


def test_each_component_requests_a_bounded_kaniko_memory():
    """Size each build from its measured peak, from the floor to the Splat training size."""
    for entry in ENTRIES:
        assert re.fullmatch(r"[1-9][0-9]*Gi", entry.kaniko_memory), entry
        assert 8 <= int(entry.kaniko_memory.removesuffix("Gi")) <= 48, entry
    sizes = {entry.component: entry.kaniko_memory for entry in ENTRIES}
    # These builds peaked at 24 to 28 GiB on December 13. A smaller request would end them
    # with an out-of-memory kill instead of a scheduling wait.
    assert {name: sizes[name] for name in ("stt", "sam3", "yolo26")} == {
        "stt": "32Gi",
        "sam3": "36Gi",
        "yolo26": "32Gi",
    }


@pytest.mark.parametrize(
    "builder,size",
    [
        ("k8s/images/build_runtime_image_in_k8s.sh", '"${kaniko_memory}"'),
        ("vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh", '"${kaniko_memory}"'),
        ("ingestion/deploy/dagster/build_dagster_image_in_k8s.sh", "12Gi"),
        ("map/scripts/build_frontend_image_in_k8s.sh", "8Gi"),
    ],
)
def test_each_measured_builder_passes_its_size_to_the_build_run(builder, size):
    """Give the shared build run each builder's size as its last argument."""
    text = (ROOT / builder).read_text()
    call = re.search(r"k8s_image_build_publish (?:[^\n]*\\\n)*[^\n]*", text)
    assert call, builder
    assert call[0].split()[-1] == size


@pytest.mark.parametrize(
    "entry", ENTRIES, ids=lambda entry: entry.family + ":" + entry.component
)
def test_shell_and_python_select_the_same_native_recipe(entry):
    """Select identical Dockerfile, registry name, export, and source-list fields."""
    result = run_shell(
        "k8s_image_component_spec "
        + " ".join(
            shlex.quote(value)
            for value in (
                str(ROOT / "k8s/images/native-image-catalog.tsv"),
                entry.family,
                entry.component,
            )
        )
        + "\n",
        sources=[ROOT / "k8s/images/k8s_image_build_common.sh"],
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.rstrip("\n").split("\t") == [
        entry.dockerfile,
        entry.name,
        entry.export_name,
        entry.sources_file or "-",
        entry.kaniko_memory,
    ]


@pytest.mark.parametrize(
    "builder,variable,expected",
    [
        (
            "k8s/images/build_runtime_image_in_k8s.sh",
            "FIELD_CAPTURE_COMPONENT",
            "FIELD_CAPTURE_COMPONENT must be",
        ),
        (
            "vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh",
            "CVAT_COMPONENT",
            "Unknown CVAT_COMPONENT: unsupported",
        ),
    ],
)
def test_unknown_component_fails_before_any_native_build_command(
    tmp_path, monkeypatch, builder, variable, expected
):
    """Keep invalid selectors at exit two without invoking build dependencies."""
    monkeypatch.delenv("IHV_IMAGE_BUILD_SNAPSHOT", raising=False)
    monkeypatch.delenv("IHV_IMAGE_BUILD_ROOT", raising=False)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("kubectl", "git", "python3", "tar"):
        executable = bin_dir / name
        write_executable(
            executable, "#!/bin/sh\necho 'Unexpected build command' >&2\nexit 99\n"
        )
    result = run_shell(
        "set -euo pipefail\n"
        + f'PATH={shlex.quote(str(bin_dir))}:"$PATH" '
        + f"{variable}=unsupported bash {shlex.quote(str(ROOT / builder))}\n"
    )
    assert result.returncode == 2
    assert expected in result.stderr
    assert "Unexpected build command" not in result.stderr
    assert result.stdout == ""
