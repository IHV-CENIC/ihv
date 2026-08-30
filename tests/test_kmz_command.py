"""Regression tests for the shared ElementTree KMZ command lifecycle."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from GIS.kmz.kmz_command import build_kmz_argument_parser, run_kmz_command


def test_build_kmz_argument_parser_preserves_defaults_and_overrides() -> None:
    """Build shared KMZ paths without constraining command-specific arguments."""
    parser = build_kmz_argument_parser(
        default_input=Path("default-input.kmz"),
        default_output=Path("default-output.kmz"),
        description="Rewrite a KMZ.",
    )
    parser.add_argument("--mode")

    defaults = parser.parse_args([])
    overrides = parser.parse_args(
        ["--input", "source.kmz", "--output", "result.kmz", "--mode", "review"]
    )

    assert defaults.input == Path("default-input.kmz")
    assert defaults.output == Path("default-output.kmz")
    assert overrides.input == Path("source.kmz")
    assert overrides.output == Path("result.kmz")
    assert overrides.mode == "review"
    assert parser.description == "Rewrite a KMZ."


def test_build_kmz_argument_parser_allows_input_derived_output() -> None:
    """Keep ``None`` available to commands that default output to the input archive."""
    parser = build_kmz_argument_parser(
        default_input=Path("source.kmz"),
        default_output=None,
    )

    assert parser.parse_args([]).output is None


def test_run_kmz_command_emits_ordered_success_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Render command-owned success messages in their declared order."""
    exit_code = run_kmz_command(
        lambda: {"updated": 2},
        failure_prefix="KMZ update failed",
        success_lines=lambda result: (
            f"Updated: {result['updated']}",
            "Wrote output.kmz",
        ),
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == "Updated: 2\nWrote output.kmz\n"
    assert captured.err == ""


@pytest.mark.parametrize(
    "error",
    [
        OSError("filesystem"),
        ValueError("validation"),
        zipfile.BadZipFile("archive"),
        ET.ParseError("xml"),
    ],
)
def test_run_kmz_command_maps_expected_failures_to_stderr(
    error: Exception,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Map expected filesystem, validation, archive, and XML failures to exit code one."""

    def fail() -> None:
        """Raise the selected expected command failure."""
        raise error

    exit_code = run_kmz_command(
        fail,
        failure_prefix="KMZ update failed",
        success_lines=lambda _result: (),
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err == f"KMZ update failed: {error}\n"


def test_run_kmz_command_can_preserve_stdout_failure(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Retain stdout failure reporting for the legacy block-label command contract."""

    def fail() -> None:
        """Raise an expected validation failure."""
        raise ValueError("missing polygon")

    exit_code = run_kmz_command(
        fail,
        failure_prefix="Block label update failed",
        success_lines=lambda _result: (),
        failure_to_stderr=False,
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == "Block label update failed: missing polygon\n"
    assert captured.err == ""


def test_run_kmz_command_does_not_hide_unexpected_failures() -> None:
    """Let programming errors escape the expected operator-failure boundary."""

    def fail() -> None:
        """Raise an unexpected programming failure."""
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        run_kmz_command(
            fail,
            failure_prefix="KMZ update failed",
            success_lines=lambda _result: (),
        )
