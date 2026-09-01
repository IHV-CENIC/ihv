"""Regression tests for the shared ElementTree KMZ command lifecycle."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

import GIS.kmz.kmz_command as kmz_command


def test_run_kmz_cli_preserves_common_and_custom_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Resolve shared paths and command-owned operation arguments before reporting."""
    calls: list[tuple[Path, Path, str]] = []

    def operation(input_path: Path, output_path: Path, *, mode: str) -> dict[str, int]:
        """Record the paths and custom mode supplied by the shared lifecycle."""
        calls.append((input_path, output_path, mode))
        return {"updated": 2}

    exit_code = kmz_command.run_kmz_cli(
        operation,
        default_input=Path("default-input.kmz"),
        default_output=Path("default-output.kmz"),
        failure_prefix="KMZ update failed",
        success_lines=lambda result, output_path: (
            f"Updated: {result['updated']}",
            f"Wrote {output_path}",
        ),
        description="Rewrite a KMZ.",
        configure_parser=lambda parser: parser.add_argument("--mode", required=True),
        operation_kwargs=lambda args: {"mode": args.mode},
        argv=(
            "--input",
            "source.kmz",
            "--output",
            "result.kmz",
            "--mode",
            "review",
        ),
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert calls == [(Path("source.kmz"), Path("result.kmz"), "review")]
    assert captured.out == "Updated: 2\nWrote result.kmz\n"
    assert captured.err == ""


def test_run_kmz_cli_resolves_omitted_output_to_input() -> None:
    """Rewrite the selected input when a command has no separate default output."""
    calls: list[tuple[Path, Path]] = []

    def operation(input_path: Path, output_path: Path) -> None:
        """Record the shared input-derived destination."""
        calls.append((input_path, output_path))

    assert (
        kmz_command.run_kmz_cli(
            operation,
            default_input=Path("source.kmz"),
            default_output=None,
            failure_prefix="KMZ update failed",
            success_lines=lambda _result, _output_path: (),
            argv=(),
        )
        == 0
    )
    assert calls == [(Path("source.kmz"), Path("source.kmz"))]


def test_kmz_command_exports_only_the_complete_cli_lifecycle() -> None:
    """Keep split parser and terminal runner surfaces retired."""

    assert kmz_command.__all__ == ["run_kmz_cli"]
    assert not hasattr(kmz_command, "build_kmz_argument_parser")
    assert not hasattr(kmz_command, "run_kmz_command")


def test_run_kmz_cli_emits_ordered_success_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Render command-owned success messages in their declared order."""
    exit_code = kmz_command.run_kmz_cli(
        lambda _input_path, _output_path: {"updated": 2},
        default_input=Path("source.kmz"),
        default_output=Path("output.kmz"),
        failure_prefix="KMZ update failed",
        success_lines=lambda result, output_path: (
            f"Updated: {result['updated']}",
            f"Wrote {output_path}",
        ),
        argv=(),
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
def test_run_kmz_cli_maps_expected_failures_to_stderr(
    error: Exception,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Map expected filesystem, validation, archive, and XML failures to exit code one."""

    def fail(_input_path: Path, _output_path: Path) -> None:
        """Raise the selected expected command failure."""
        raise error

    exit_code = kmz_command.run_kmz_cli(
        fail,
        default_input=Path("source.kmz"),
        default_output=Path("output.kmz"),
        failure_prefix="KMZ update failed",
        success_lines=lambda _result, _output_path: (),
        argv=(),
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err == f"KMZ update failed: {error}\n"


def test_run_kmz_cli_can_preserve_stdout_failure(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Retain stdout failure reporting for the block-label command contract."""

    def fail(_input_path: Path, _output_path: Path) -> None:
        """Raise an expected validation failure."""
        raise ValueError("missing polygon")

    exit_code = kmz_command.run_kmz_cli(
        fail,
        default_input=Path("source.kmz"),
        default_output=Path("output.kmz"),
        failure_prefix="Block label update failed",
        success_lines=lambda _result, _output_path: (),
        failure_to_stderr=False,
        argv=(),
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == "Block label update failed: missing polygon\n"
    assert captured.err == ""


def test_run_kmz_cli_does_not_hide_unexpected_failures() -> None:
    """Let programming errors escape the expected operator-failure boundary."""

    def fail(_input_path: Path, _output_path: Path) -> None:
        """Raise an unexpected programming failure."""
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        kmz_command.run_kmz_cli(
            fail,
            default_input=Path("source.kmz"),
            default_output=Path("output.kmz"),
            failure_prefix="KMZ update failed",
            success_lines=lambda _result, _output_path: (),
            argv=(),
        )
