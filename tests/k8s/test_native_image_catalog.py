"""Keep shell and review-pipeline native image identities in agreement."""

from pathlib import Path
import shlex

import pytest

from k8s.images.native_image_catalog import load_native_image_catalog
from tests.support.shell_script_test_support import run_shell

ROOT = Path(__file__).resolve().parents[2]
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


@pytest.mark.parametrize(
    "entry", ENTRIES, ids=lambda entry: entry.family + ":" + entry.component
)
def test_shell_and_python_select_the_same_native_recipe(entry):
    """Select identical Dockerfile, registry name, export, and source-list fields."""
    result = run_shell(
        "set -euo pipefail\n"
        + "source "
        + shlex.quote(str(ROOT / "k8s/images/k8s_image_build_common.sh"))
        + "\nk8s_image_component_spec "
        + " ".join(
            shlex.quote(value)
            for value in (
                str(ROOT / "k8s/images/native-image-catalog.tsv"),
                entry.family,
                entry.component,
            )
        )
        + "\n"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.rstrip("\n").split("\t") == [
        entry.dockerfile,
        entry.name,
        entry.export_name,
        entry.sources_file or "-",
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
            "yolo/scripts/build_cvat_runtime_image_in_k8s.sh",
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
        executable.write_text("#!/bin/sh\necho 'Unexpected build command' >&2\nexit 99\n")
        executable.chmod(0o755)
    result = run_shell(
        "set -euo pipefail\n"
        + f'PATH={shlex.quote(str(bin_dir))}:"$PATH" '
        + f"{variable}=unsupported bash {shlex.quote(str(ROOT / builder))}\n"
    )
    assert result.returncode == 2
    assert expected in result.stderr
    assert "Unexpected build command" not in result.stderr
    assert result.stdout == ""
