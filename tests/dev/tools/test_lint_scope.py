"""Check the generated lint lists against real temporary Git repositories."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from dev.tools import lint_scope
from tests.support.git_repository_support import GitRepository

_PRETTIER = Path(lint_scope.__file__).resolve().parents[2] / "node_modules/.bin/prettier"


def _files(print_width: int = 95) -> dict[str, str]:
    return {
        ".gitignore": "build/\n*.log\n!keep.log\ntmp/\n",
        "sub/.gitignore": "cache/\n",
        ".gitattributes": (
            "[attr]ihv-lint-exclude -whitespace\n"
            "/vendor/** ihv-lint-exclude\n"
            "/sub/lib.py ihv-lint-exclude\n"
        ),
        ".prettierrc.json": json.dumps({"printWidth": print_width}) + "\n",
        "pyproject.toml": "[tool.ruff]\nline-length = 95\nforce-exclude = true\n",
        "app.py": "VALUE = 1\n",
        "README.md": "# Demo\n",
        # Task records sit under an ignored folder, but they are tracked, so they are ours.
        "tmp/record.md": "# Record\n",
        "tmp/probe.py": "VALUE = 2\n",
        "vendor/lib.js": "var  a=1\n",
        "sub/lib.py": "x=1\n",
    }


@pytest.mark.parametrize(
    ("pattern", "tracked", "expected"),
    [
        ("tmp/", (), ["**/tmp/**"]),
        ("/tmp/", (), ["tmp/**"]),
        ("*.pyc", (), ["**/*.pyc", "**/*.pyc/**"]),
        ("/vendor/**", (), ["vendor/**"]),
        ("/k8s/archive/*/*/**", (), ["k8s/archive/*/*/**"]),
        ("/a/b", (), ["a/b", "a/b/**"]),
        ("/a/b.js", ("a/b.js",), ["a/b.js"]),
    ],
)
def test_globs_follow_git_pattern_rules(
    pattern: str, tracked: tuple[str, ...], expected: list[str]
) -> None:
    """A pattern without a slash matches at any depth. A folder pattern takes its contents."""

    assert lint_scope.globs(pattern, tracked) == expected


def test_scope_keeps_tracked_records_and_roots_nested_patterns(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Ignore patterns that match tracked files stay out. Nested patterns start at the root."""

    root = git_repository(tmp_path, _files())
    scope = lint_scope.read_scope(root)

    assert scope.local_patterns == ("build/", "*.log", "/sub/**/cache/")
    assert scope.marked_patterns == ("/vendor/**", "/sub/lib.py")
    assert scope.marked == {"vendor/lib.js", "sub/lib.py"}
    assert lint_scope.render_prettierignore(scope).splitlines()[4:] == [
        "# Local output, from .gitignore patterns that match no tracked file.",
        "build/",
        "*.log",
        "/sub/**/cache/",
        "",
        "# Imported files, marked ihv-lint-exclude in .gitattributes.",
        "/vendor/**",
        "/sub/lib.py",
    ]
    assert lint_scope.render_ruff_block(scope).splitlines()[1:-1] == [
        "extend-exclude = [",
        '  "vendor/**",',
        '  "sub/lib.py",',
        "]",
    ]


def test_ruff_block_goes_first_in_the_table_and_then_in_place() -> None:
    """The first write opens the table with the block; later writes replace only the block."""

    text = "[project]\nname = 'x'\n\n[tool.ruff]\nline-length = 95\n"
    first = lint_scope.apply_ruff_block(
        text, f"{lint_scope.RUFF_BEGIN}\nA\n{lint_scope.RUFF_END}"
    )
    second = lint_scope.apply_ruff_block(
        first, f"{lint_scope.RUFF_BEGIN}\nB\n{lint_scope.RUFF_END}"
    )

    assert first.endswith(
        f"[tool.ruff]\n{lint_scope.RUFF_BEGIN}\nA\n{lint_scope.RUFF_END}\nline-length = 95\n"
    )
    assert second == first.replace("\nA\n", "\nB\n")
    with pytest.raises(ValueError, match=r"no \[tool.ruff\] table"):
        lint_scope.apply_ruff_block("[project]\n", "block")


# The one-line list of the fixture is 102 characters long, with its trailing comma.
@pytest.mark.parametrize(("print_width", "line_count"), [(101, 8), (102, 1)])
def test_write_makes_lists_that_prettier_keeps_and_check_accepts(
    tmp_path: Path,
    git_repository: GitRepository,
    monkeypatch: pytest.MonkeyPatch,
    print_width: int,
    line_count: int,
) -> None:
    """Prettier keeps the markdownlint list, on one line when it fits, else one item a line."""

    root = git_repository(tmp_path, _files(print_width))
    monkeypatch.chdir(root)

    assert lint_scope.main(["write"]) == 0
    text = (root / ".markdownlint-cli2.jsonc").read_text(encoding="utf-8")
    assert text.split("{\n", 1)[1].count("\n") - 1 == line_count
    subprocess.run(
        [str(_PRETTIER), "--check", ".markdownlint-cli2.jsonc"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    assert lint_scope.main(["check", "--repo", str(root)]) == 0


def test_check_reports_stale_lists_dead_marks_and_tool_disagreements(
    tmp_path: Path, git_repository: GitRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each list, mark, and tool reading is compared with the marks."""

    root = git_repository(tmp_path, _files())
    assert lint_scope.main(["write", "--repo", str(root)]) == 0
    capsys.readouterr()
    with (root / ".gitattributes").open("a", encoding="utf-8") as attributes:
        attributes.write("/gone/** ihv-lint-exclude\n")
    with (root / ".prettierignore").open("a", encoding="utf-8") as ignore:
        ignore.write("README.md\n")
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"sub/lib.py"', '"app.py"'),
        encoding="utf-8",
    )

    assert lint_scope.main(["check", "--repo", str(root)]) == 1
    stale = f"stale, run python3 {Path(lint_scope.__file__).resolve()} write --repo {root}"
    assert set(capsys.readouterr().err.splitlines()) == {
        f"{root.name}: {line}"
        for line in (
            f".prettierignore: {stale}",
            f".markdownlint-cli2.jsonc: {stale}",
            f"pyproject.toml: {stale}",
            "/gone/**: marked ihv-lint-exclude, but no tracked file matches",
            "README.md: Prettier skips this file of ours",
            "sub/lib.py: marked ihv-lint-exclude, but Ruff reads it",
            "app.py: Ruff skips this file of ours",
        )
    }
