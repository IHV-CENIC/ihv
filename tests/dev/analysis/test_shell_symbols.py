"""Check the shell symbols and references that the code index writes."""

from dataclasses import replace
from pathlib import Path
import subprocess

import pytest

from dev.analysis.code_index import CodeIndex, build_index, write_index
from dev.analysis.orphans import find_orphans
from dev.analysis.records import write_jsonl
from dev.analysis.review_batches import write_batches
from dev.analysis.settings import AnalysisConfig, load_config
from dev.analysis.shell_symbols import read_script, shell_paths
from tests.support.git_repository_support import GitRepository

FORMS = """\
#!/usr/bin/env bash
# Build the example.
# shellcheck disable=SC2034

# Say hello.
# Twice.
hello() {
    echo hi
}

function plain {
    echo "{ not a body"
}

function both() {
    :
}

later()
{
    echo '}'
}
"""

QUOTES = """\
#!/bin/bash
first() {
\tlocal text="$(printf '%s' "$(echo "}")")"
\tcat <<-'EOF'
\t}
\tEOF
\tcat <<EOF
}
EOF
\tread -r value <<<"${text}"
\techo "${value}" # a comment with }
}

second() {
\techo $'it\\'s }'
}
"""

MAIN = """\
#!/bin/bash
# Deploy the example.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
lib_sh="${here}/lib.sh"
# shellcheck source=./lib.sh
source "${lib_sh}"
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/more.sh"

on_ready() {
\tcat <<-EOF
\t}
\tEOF
\tread -r value <<<"${here}"
}

render()
{
\tlocal text="$(printf '%s' "$(echo "}")")"
\techo "${text}"
}

trap 'cleanup' EXIT
greet world
render
shout
bash "${here}/tasks/run.sh"
python3 tool.py
"""

LIB = """\
# Helpers that the deploy scripts load.

# Greet someone, then report.
greet() {
    printf '%s\\n' "hello { $1"
    on_ready
}

function cleanup {
    rm -f "${TMP_FILE:-}"
}

only_tested() { :; }

unused() {
    echo "never called }"
}
"""

FILES = {
    "deploy/main.sh": MAIN,
    "deploy/lib.sh": LIB,
    "deploy/more.sh": "shout() {\n    echo HEY\n}\n",
    "deploy/other.sh": "#!/bin/bash\n# Greet without the library.\ngreet nobody\n",
    "deploy/orphan.sh": "orphan_fn() { :; }\n",
    "tools/lib.sh": "tool_helper() { :; }\n",
    "deploy/tasks/run.sh": "echo run\n",
    "deploy/tasks/build.sh": "echo build\n",
    "deploy/tasks/py_called.sh": "echo called\n",
    "deploy/Dockerfile": "COPY tasks/build.sh /app/\n",
    "deploy/tool.py": (
        '"""Run a task script."""\n\nimport subprocess\n\n'
        'subprocess.run(["bash", "tasks/py_called.sh"], check=True)\n'
    ),
    "tests/test_lib.sh": (
        '#!/bin/bash\nsource "$(dirname "$0")/../deploy/lib.sh"\nonly_tested\n'
    ),
}
EXECUTABLE = ("deploy/main.sh", "deploy/other.sh")


def _config() -> AnalysisConfig:
    """Return the settings with Python and shell and without the dependent repositories."""

    return replace(load_config(), dependents=(), languages=("python", "shell"))


def _repository(tmp_path: Path, git_repository: GitRepository, files: dict[str, str]) -> Path:
    """Create the example repository, with the executable mode on the scripts that run."""

    root = git_repository(tmp_path, files)
    subprocess.run(
        ["git", "-C", str(root), "update-index", "--chmod=+x", *EXECUTABLE], check=True
    )
    return root


@pytest.fixture
def shell_index(tmp_path: Path, git_repository: GitRepository) -> CodeIndex:
    """Index the example scripts."""

    return build_index(_repository(tmp_path, git_repository, FILES), _config())


def _edges(index: CodeIndex) -> set[tuple[str, str, str]]:
    """Return each reference as a caller, callee, and kind."""

    return {(ref["caller"], ref["callee"], ref["kind"]) for ref in index.references}


def test_each_definition_form_is_a_function_with_its_lines_and_comment() -> None:
    """Read ``name()``, ``function name``, ``function name()``, and a brace on a later line."""

    facts = read_script("bin/build.sh", FORMS, test=False, executable=True)

    rows = {row["symbol_id"]: row for row in facts.symbols}
    module = rows["bin/build.sh"]
    assert (module["kind"], module["name"], module["language"]) == (
        "module",
        "build.sh",
        "shell",
    )
    assert module["main_guard"] is True
    assert module["signature"] == "#!/usr/bin/env bash"
    assert module["docstring"] == "Build the example."
    assert [
        (row["symbol_id"], row["start_line"], row["end_line"]) for row in facts.symbols[1:]
    ] == [
        ("bin/build.sh:hello", 7, 9),
        ("bin/build.sh:plain", 11, 13),
        ("bin/build.sh:both", 15, 17),
        ("bin/build.sh:later", 19, 22),
    ]
    hello = rows["bin/build.sh:hello"]
    assert (hello["kind"], hello["parent"], hello["signature"]) == (
        "function",
        "bin/build.sh",
        "hello()",
    )
    assert hello["docstring"] == "Say hello.\nTwice."


def test_a_brace_in_a_quote_or_a_here_document_does_not_end_a_function() -> None:
    """Skip braces in nested substitutions, here-documents, here-strings, and comments."""

    facts = read_script("x.sh", QUOTES, test=False, executable=False)

    assert [
        (row["name"], row["start_line"], row["end_line"]) for row in facts.symbols[1:]
    ] == [("first", 2, 12), ("second", 14, 16)]


def test_a_second_definition_of_a_name_is_a_variant_of_the_first() -> None:
    """Give a redefinition its line in the ID, and link it to the first definition."""

    text = "log() {\n  echo one\n}\nlog() {\n  echo two\n}\nlog\n"

    facts = read_script("x.sh", text, test=False, executable=False)

    assert [(row["symbol_id"], row["variant_of"]) for row in facts.symbols[1:]] == [
        ("x.sh:log", None),
        ("x.sh:log@4", "x.sh:log"),
    ]
    assert [word for word in facts.words if word[1] == "log"] == [("x.sh", "log", 7)]


def test_only_a_bare_word_can_name_a_function() -> None:
    """Leave out a variable, an option, a path part, and a definition name."""

    text = (
        "helper() { :; }\n"
        "value=helper\n"
        'echo "$helper ${helper} --helper /x/helper .helper"\n'
        "trap 'helper' EXIT\n"
        "helper\n"
    )

    facts = read_script("w.sh", text, test=False, executable=False)

    assert [word for word in facts.words if word[1] == "helper"] == [
        ("w.sh", "helper", 2),
        ("w.sh", "helper", 4),
        ("w.sh", "helper", 5),
    ]
    assert not any(word[1] == "value" for word in facts.words)


def test_a_code_hash_ignores_comments_and_spacing() -> None:
    """Keep the code hash when only a comment or the spacing of a function changes."""

    def code_hash(text: str) -> str:
        return read_script("x.sh", text, test=False, executable=False).symbols[1]["code_hash"]

    before = code_hash("run() {\n  echo  one\n}\n")

    assert code_hash("run() {\n  # Print one.\n  echo one   # done\n}\n") == before
    assert code_hash("run() {\n  echo two\n}\n") != before


def test_a_function_that_does_not_end_is_a_failure(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Name the script whose function has no closing brace, and index the others."""

    files = {**FILES, "deploy/broken.sh": "broken() {\n  echo '}'\n"}

    index = build_index(_repository(tmp_path, git_repository, files), _config())

    assert index.failures == [
        {
            "file": "deploy/broken.sh",
            "error": "a function body does not end: broken at line 1",
        }
    ]
    assert any(row["symbol_id"] == "deploy/lib.sh:greet" for row in index.symbols)


def test_a_file_without_a_suffix_is_a_script_when_it_runs_a_shell(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Read a tracked file with a shell shebang, and leave out other files without a suffix."""

    root = git_repository(
        tmp_path,
        {
            "bin/deploy": "#!/usr/bin/env bash\necho deploy\n",
            "bin/tool": "#!/usr/bin/env python3\nprint(1)\n",
            "bin/notes": "Plain text.\n",
            "run.sh": "echo run\n",
        },
    )

    assert [path.relative_to(root).as_posix() for path in shell_paths(root)] == [
        "run.sh",
        "bin/deploy",
    ]


def test_sourced_scripts_resolve_their_paths_and_their_functions(
    shell_index: CodeIndex,
) -> None:
    """Follow ``source``, its ShellCheck directive, and the functions of each loaded script.

    ``${here}/lib.sh`` names the script beside the caller, although ``tools/lib.sh`` has the
    same name. A library also calls a function of the script that loads it.
    """

    edges = _edges(shell_index)

    assert {
        ("deploy/main.sh", "deploy/lib.sh", "call"),
        ("deploy/main.sh", "deploy/lib.sh", "import"),
        ("deploy/main.sh", "deploy/more.sh", "import"),
        ("deploy/main.sh", "deploy/lib.sh:greet", "call"),
        ("deploy/main.sh", "deploy/lib.sh:cleanup", "call"),
        ("deploy/main.sh", "deploy/more.sh:shout", "call"),
        ("deploy/main.sh", "deploy/main.sh:render", "call"),
        ("deploy/lib.sh:greet", "deploy/main.sh:on_ready", "call"),
        ("tests/test_lib.sh", "deploy/lib.sh", "import"),
        ("tests/test_lib.sh", "deploy/lib.sh:only_tested", "call"),
    } <= edges
    assert not any(caller == "deploy/other.sh" for caller, _, _ in edges)


def test_a_script_path_in_a_script_a_text_file_or_python_reaches_the_script(
    shell_index: CodeIndex,
) -> None:
    """Resolve the path of a script that a script runs, a Dockerfile copies, or Python names.

    The Python references of a script keep the text file as the caller.
    """

    edges = _edges(shell_index)

    assert {
        ("deploy/main.sh", "deploy/tasks/run.sh", "call"),
        ("text:deploy/Dockerfile", "deploy/tasks/build.sh", "text"),
        ("deploy.tool", "deploy/tasks/py_called.sh", "string"),
        ("text:deploy/main.sh", "deploy.tool", "text"),
    } <= edges
    assert not any(
        caller == "text:deploy/main.sh" and callee.endswith(".sh")
        for caller, callee, _ in edges
    )


def test_a_script_name_counts_as_one_word_in_the_mentions(shell_index: CodeIndex) -> None:
    """Count ``lib.sh`` in the other files, without the script itself."""

    rows = {row["symbol_id"]: row for row in shell_index.symbols}

    assert rows["deploy/lib.sh"]["mentions"] == 3
    assert rows["deploy/orphan.sh"]["mentions"] == 0


def test_shell_orphans_start_from_executable_scripts_and_shell_tests(
    shell_index: CodeIndex,
) -> None:
    """Report an unused script and functions, and a function that only a test calls."""

    found = find_orphans(shell_index.symbols, shell_index.references, _config())

    assert {(row["symbol_id"], row["category"]) for row in found} == {
        ("deploy/orphan.sh", "unreachable"),
        ("deploy/lib.sh:unused", "unreachable"),
        ("deploy/lib.sh:only_tested", "test-only"),
        ("tools/lib.sh", "unreachable"),
    }


def test_a_review_batch_shows_shell_source_as_bash(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Mark the source of a shell orphan as Bash."""

    config = _config()
    root = _repository(tmp_path / "repo", git_repository, FILES)
    index = build_index(root, config)
    output = tmp_path / "analysis"
    write_index(index, output, commit="example")
    write_jsonl(
        output / "orphans.jsonl", find_orphans(index.symbols, index.references, config)
    )

    paths = write_batches(
        root, output, tmp_path / "decisions.jsonl", batch_size=8, source_lines=40
    )

    text = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert '```bash\nunused() {\n    echo "never called }"\n}\n```' in text
    assert "```python" not in text
