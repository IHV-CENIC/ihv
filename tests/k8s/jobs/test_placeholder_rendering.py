"""Check placeholder escaping and bound process work for large scene manifests."""

from __future__ import annotations

import os
from pathlib import Path
import shlex
import shutil
import subprocess

import pytest
from tests.support.shell_script_test_support import write_executable


RENDERER = Path(__file__).resolve().parents[3] / "k8s/jobs/manifest_rendering.sh"


@pytest.mark.parametrize("shell", ["/bin/bash", "bash"])
@pytest.mark.parametrize(
    "value", ["", "plain", r"a\b&c|d", r"\&|\\$HOME'\"", "snow \u2603\tvalue"]
)
def test_sed_replacement_escaping_keeps_literal_values(
    tmp_path: Path, shell: str, value: str
) -> None:
    """Preserve replacement metacharacters on system and selected Bash versions."""
    template = tmp_path / "template"
    template.write_text("before __VALUE__ after\n")
    result = subprocess.run(
        [
            shell,
            "-euc",
            'source "$1"; render_placeholder_template "$2" VALUE "$3"',
            "render",
            str(RENDERER),
            str(template),
            value,
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"before {value} after\n"


def test_many_placeholders_use_one_sed_process(tmp_path: Path) -> None:
    """Keep manifest rendering independent of per-placeholder external command latency."""
    template = tmp_path / "template"
    template.write_text("__FIRST__ __SECOND__ __KEY_39__\n")
    binary = tmp_path / "bin"
    binary.mkdir()
    log = tmp_path / "sed-calls"
    sed = shutil.which("sed")
    assert sed is not None
    wrapper = binary / "sed"
    write_executable(
        wrapper,
        f'#!/bin/sh\nprintf \'sed\\n\' >> "$SED_CALL_LOG"\nexec {shlex.quote(sed)} "$@"\n',
    )
    pairs = ["FIRST", "__SECOND__", "SECOND", r"literal\&|value"]
    for index in range(40):
        pairs.extend([f"KEY_{index}", f"value-{index}"])
    result = subprocess.run(
        [
            "bash",
            "-euc",
            'source "$1"; shift; render_placeholder_template "$@"',
            "render",
            str(RENDERER),
            str(template),
            *pairs,
        ],
        env=os.environ | {"PATH": f"{binary}:{os.environ['PATH']}", "SED_CALL_LOG": str(log)},
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "literal\\&|value literal\\&|value value-39\n"
    assert log.read_text().splitlines() == ["sed"]


@pytest.mark.parametrize("shell", ["/bin/bash", "bash"])
def test_many_placeholders_do_not_start_subshells(tmp_path: Path, shell: str) -> None:
    """Keep child-process work constant as a manifest adds replacement values."""
    template = tmp_path / "template"
    template.write_text("__KEY_0__ __KEY_41__\n")
    subshell_log = tmp_path / "subshells"
    pairs = [part for index in range(42) for part in (f"KEY_{index}", str(index))]
    result = subprocess.run(
        [
            shell,
            "-euc",
            'source "$1"; shift; set -T; '
            "trap 'if (( BASH_SUBSHELL > 0 )); then "
            'printf "child\\n" >> "$SUBSHELL_LOG"; fi'
            "' DEBUG; "
            'render_placeholder_template "$@"',
            "render",
            str(RENDERER),
            str(template),
            *pairs,
        ],
        env=os.environ | {"SUBSHELL_LOG": str(subshell_log)},
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "0 41\n"
    assert not subshell_log.exists(), "Rendering must not fork for each replacement value"


@pytest.mark.parametrize("shell", ["/bin/bash", "bash"])
def test_replacement_keeps_original_trailing_newline_trimming(
    tmp_path: Path, shell: str
) -> None:
    """Preserve the previous command-substitution trimming before sed replacement."""
    template = tmp_path / "template"
    template.write_text("before __VALUE__ after\n")
    result = subprocess.run(
        [
            shell,
            "-euc",
            'source "$1"; render_placeholder_template "$2" VALUE "$3"',
            "render",
            str(RENDERER),
            str(template),
            "literal\\&|value\n\n",
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "before literal\\&|value after\n"


def test_invalid_placeholder_pairs_stop_before_reading_template(tmp_path: Path) -> None:
    """Retain the argument error even when the selected template is missing."""
    result = subprocess.run(
        [
            "bash",
            "-euc",
            'source "$1"; render_placeholder_template "$2" ODD',
            "render",
            str(RENDERER),
            str(tmp_path / "missing"),
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 2
    assert result.stderr == "render_placeholder_template: expected placeholder/value pairs\n"
