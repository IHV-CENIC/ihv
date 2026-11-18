"""Exercise source-edit commands through their real preview, apply, and failure paths."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("tool", ["document_python_definitions", "format_python_literals"])
@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize("case", ["changes", "unchanged", "invalid"])
def test_source_edit_command_validates_before_output(tmp_path, tool, apply, case):
    """Keep ordered diffs, update counts, and all-file validation before writes."""
    if tool == "document_python_definitions":
        before = "def read():\n    return 42\n"
        after = "def read():\n    'Read a value.'\n    return 42\n"
    else:
        before = "value = '" + "x" * 100 + "'\n"
        from dev.tools.format_python_literals import wrap_literals

        after = wrap_literals(before)
    if case == "unchanged":
        before = after
    paths = [tmp_path / "b.py", tmp_path / "a.py"]
    for path in paths:
        path.write_text(before, encoding="utf-8")
    if case == "invalid":
        paths[1].write_text("def invalid(\n", encoding="utf-8")
    arguments = [str(path) for path in paths]
    if tool == "document_python_definitions":
        mapping = tmp_path / "mapping.json"
        mapping.write_text(json.dumps({"read": "Read a value."}))
        arguments.insert(0, str(mapping))
    if apply:
        arguments.append("--apply")
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, "-m", "dev.tools." + tool, *arguments],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    assert (result.returncode != 0) == (case == "invalid")
    if case == "invalid":
        assert result.stdout == ""
        assert paths[0].read_text() == before
        assert paths[1].read_text() == "def invalid(\n"
        assert "SyntaxError" in result.stderr
        return
    count = 0 if case == "unchanged" else 2
    summary = f"{'Updated' if apply else 'Would update'} {count} files\n"
    if apply or not count:
        assert result.stdout == summary
    else:
        assert result.stdout.startswith(f"--- {paths[0]}\n+++ {paths[0]}\n")
        assert result.stdout.index(f"--- {paths[0]}") < result.stdout.index(f"--- {paths[1]}")
        assert result.stdout.endswith(summary)
    assert all(path.read_text() == (after if apply else before) for path in paths)


@pytest.mark.parametrize("tool", ["document_python_definitions", "format_python_literals"])
def test_source_edit_filename_entrypoint_without_pythonpath(tmp_path, tool):
    """Filename invocation can import shared helpers from outside the repository."""
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, str(ROOT / "dev/tools" / (tool + ".py")), "--help"],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--apply" in result.stdout


def test_source_edit_write_failure_keeps_prior_writes(tmp_path, monkeypatch, capsys):
    """A failed write stops the sequence without rollback or a successful count."""
    from dev.tools.source_edit_output import output_source_changes

    paths = [tmp_path / name for name in ("first.py", "failed.py", "last.py")]
    for path in paths:
        path.write_text("before\n")
    write = Path.write_text

    def fail_second(path, text, *, encoding):
        if path == paths[1]:
            raise OSError("write failed")
        return write(path, text, encoding=encoding)

    monkeypatch.setattr(Path, "write_text", fail_second)
    with pytest.raises(OSError, match="write failed"):
        output_source_changes([(path, "before\n", "after\n") for path in paths], apply=True)
    assert [path.read_text() for path in paths] == ["after\n", "before\n", "before\n"]
    assert capsys.readouterr().out == ""
