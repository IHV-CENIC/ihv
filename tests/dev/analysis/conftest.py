"""Build one small repository that holds each entrypoint kind the code index must find."""

from collections.abc import Callable
import json
from pathlib import Path
import subprocess

import pytest

from dev.analysis.code_index import build_index, write_index
from dev.analysis.records import write_jsonl
from dev.analysis.settings import load_config
from dev.analysis.orphans import find_orphans
from tests.support.git_repository_support import GitRepository

ANALYSIS_FILES = {
    "pkg/__init__.py": "from pkg.impl import exported\n",
    "pkg/impl.py": (
        '"""Implement the exported helper."""\n'
        "\n"
        "\n"
        "def exported(x: int) -> int:\n"
        '    """Return x.\n'
        "\n"
        "    More text.\n"
        '    """\n'
        "    return helper(x)\n"
        "\n"
        "\n"
        "def helper(x):\n"
        "    return x\n"
        "\n"
        "\n"
        "def shadowed(helper):\n"
        "    return helper()\n"
        "\n"
        "\n"
        "def dead_root():\n"
        "    return dead_leaf()\n"
        "\n"
        "\n"
        "def dead_leaf():\n"
        "    return 1\n"
        "\n"
        "\n"
        "def only_tested():\n"
        "    return 2\n"
    ),
    "pkg/base.py": (
        "import os\n"
        "\n"
        "\n"
        "class Base:\n"
        "    def run(self):\n"
        "        return self.step()\n"
        "\n"
        "    def step(self):\n"
        "        return os.getcwd()\n"
        "\n"
        "\n"
        "class Child(Base):\n"
        "    def step(self):\n"
        "        return 1\n"
        "\n"
        "    def __repr__(self):\n"
        '        return "child"\n'
        "\n"
        "    def unused(self):\n"
        "        return self.run()\n"
    ),
    "pkg/cli.py": (
        "from pkg import exported\n"
        "from pkg.base import Child\n"
        "\n"
        "\n"
        "def main():\n"
        "    return exported(1) + Child().run()\n"
        "\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    main()\n"
    ),
    "pkg/job.py": "def handler():\n    return 0\n\n\ndef unused_job():\n    return 1\n",
    "pkg/api.py": (
        "from fastapi import FastAPI\n"
        "\n"
        "app = FastAPI()\n"
        "\n"
        "\n"
        '@app.get("/health")\n'
        "def health():\n"
        "    return {}\n"
    ),
    "pkg/defs.py": "def build():\n    return 1\n\n\nDEFINITIONS = build\n",
    "pkg/worker.py": "def work():\n    return 1\n\n\nwork()\n",
    "pkg/unused_module.py": "def lonely():\n    return 1\n",
    "tests/test_impl.py": (
        "from pkg.impl import only_tested\n"
        "\n"
        "\n"
        "def test_only():\n"
        '    """Check the tested helper."""\n'
        "    assert only_tested() == 2\n"
    ),
    "pkg/helpers.py": (
        "def assist():\n"
        "    return 1\n"
        "\n"
        "\n"
        "def sibling_only():\n"
        "    return 2\n"
        "\n"
        "\n"
        "def countdown(n, job):\n"
        "    job.unused_job()\n"
        "    return countdown(n - 1, job) if n else 0\n"
    ),
    "pkg/dual.py": (
        "def main():\n"
        "    try:\n"
        "        from pkg.helpers import assist\n"
        "    except ImportError:\n"
        "        from helpers import assist\n"
        "    return assist()\n"
        "\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    main()\n"
    ),
    "pkg/sibling_cli.py": (
        'from helpers import sibling_only\n\nif __name__ == "__main__":\n    sibling_only()\n'
    ),
    "pkg/plugin.py": "def pytest_configure(config):\n    return None\n",
    "pkg/probe-script.py": (
        "import subprocess\n"
        "\n"
        "try:\n"
        '    subprocess.run(["true"], check=False)\n'
        "except OSError:\n"
        "    pass\n"
    ),
    "tests/conftest.py": 'pytest_plugins = ["pkg.plugin"]\n',
    "tests/test_cases.py": (
        "import unittest\n"
        "\n"
        "\n"
        "class Checks(unittest.TestCase):\n"
        "    def test_one(self):\n"
        '        """Check."""\n'
        "        self.assertTrue(True)\n"
    ),
    "pkg/notebook_helpers.py": (
        "def load_frame():\n    return 1\n\n\ndef timed():\n    return 2\n"
    ),
    "notebooks/demo.ipynb": json.dumps(
        {
            "cells": [
                {"cell_type": "markdown", "metadata": {}, "source": ["Call `lonely` here.\n"]},
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": [
                        "from pkg import notebook_helpers as runtime\n",
                        "%matplotlib inline\n",
                        "runtime.load_frame()\n",
                    ],
                },
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": ["%%bash\n", "echo $HOME | tr a-z A-Z\n"],
                },
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": ["%%time\n", "runtime.timed()\n"],
                },
            ],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
    ),
    "pkg/visitors.py": (
        "import ast\n"
        "from enum import Enum\n"
        "\n"
        "\n"
        "class Finder(ast.NodeVisitor):\n"
        "    def visit_Name(self, node):\n"
        "        return node\n"
        "\n"
        "\n"
        "class Color(Enum):\n"
        "    RED = 1\n"
        "\n"
        "    def describe(self):\n"
        '        return "red"\n'
        "\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    Finder().visit(None)\n"
        "    print(Color.RED)\n"
    ),
    "tests/shared_cases.py": (
        "class SharedChecks:\n"
        "    def test_shared(self):\n"
        '        """Check the shared case."""\n'
        "        assert True\n"
    ),
    "tests/test_hooks.py": (
        "from tests.shared_cases import SharedChecks\n"
        "\n"
        "\n"
        "def setup_module():\n"
        "    return None\n"
        "\n"
        "\n"
        "class TestBox(SharedChecks):\n"
        "    def setup_method(self):\n"
        "        self.value = 1\n"
        "\n"
        "    def test_value(self):\n"
        '        """Check the value."""\n'
        "        assert self.value == 1\n"
    ),
    "pkg/loader.py": (
        "import os\n"
        "\n"
        'if os.environ.get("FAST"):\n'
        "    def load():\n"
        "        return 1\n"
        "else:\n"
        "    def load():\n"
        "        return 2\n"
        "\n"
        'if os.environ.get("FAST"):\n'
        "    class Reader:\n"
        "        def read(self):\n"
        "            return 1\n"
        "else:\n"
        "    class Reader:\n"
        "        def read(self):\n"
        "            return 2\n"
    ),
    "pkg/load_script.py": (
        "from pkg.loader import Reader, load\n\nload()\nReader.read(None)\n"
    ),
    "pkg/checks.py": "def checked_by_cases():\n    return 1\n",
    "tests/case_runner.py": (
        "from pkg.checks import checked_by_cases\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    checked_by_cases()\n"
    ),
    "ci.yaml": "script: python -m tests.case_runner\ncheck: pkg.defs.build.go\n",
    "pkg/tools/runner.py": "def go():\n    return 1\n",
    "pkg/jobs/runner.py": "def go():\n    return 2\n",
    "pkg/tools/run.sh": "python3 runner.py\n",
    "settings.toml": 'test_files = ["conftest.py"]\n',
    "Dockerfile": 'CMD ["python", "-c", "from pkg.job import handler; handler()"]\n',
    "deploy.yaml": "command: uvicorn pkg.api:app\n",
    "workspace.yaml": "load_from:\n  - python_file: pkg/defs.py\n",
    "README.md": "Run `dead_leaf` by hand.\n",
}


@pytest.fixture
def analysis_repo(tmp_path: Path, git_repository: GitRepository) -> Path:
    """Stage the analysis example repository and return its root."""

    return git_repository(tmp_path, ANALYSIS_FILES)


@pytest.fixture
def analysis_output(analysis_repo: Path, tmp_path: Path) -> Path:
    """Write the index and the orphan report of the example repository in one folder."""

    config = load_config()
    index = build_index(analysis_repo, config)
    output = tmp_path / "analysis"
    write_index(index, output, commit="fixture-commit")
    write_jsonl(
        output / "orphans.jsonl", find_orphans(index.symbols, index.references, config)
    )
    return output


@pytest.fixture
def move_file(analysis_repo: Path, analysis_output: Path) -> Callable[[str, str], None]:
    """Return a function that moves one file of the example repository and indexes it again.

    The function moves the file with ``git mv``, then writes the index and the orphan report
    to the same output folder, as the Analysis refresh does after a change.
    """

    def move(old: str, new: str) -> None:
        subprocess.run(
            ["git", "-C", str(analysis_repo), "mv", old, new], check=True, capture_output=True
        )
        config = load_config()
        index = build_index(analysis_repo, config)
        write_index(index, analysis_output, commit="later-commit")
        write_jsonl(
            analysis_output / "orphans.jsonl",
            find_orphans(index.symbols, index.references, config),
        )

    return move
