"""Contract coverage for shell scripts that derive the repository root from their own path."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# Variable names that hold "root" or "repo" name the checkout root. Other names, such as
# yolo_dir, name a folder inside it.
ROOT_ASSIGNMENT = re.compile(
    r'^\s*(?:local\s+)?(?i:\w*(?:root|repo)\w*)="?\$\(cd "\$\(dirname '
    r'"(?:\$\{BASH_SOURCE\[0\]\}|\$0)"\)(?P<relative>(?:/\.\.)+)"',
    re.MULTILINE,
)


def _root_assignments() -> list[tuple[str, str]]:
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.sh"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split("\0")
    found = []
    for name in filter(None, tracked):
        path = REPO_ROOT / name
        if not path.exists():
            continue
        for match in ROOT_ASSIGNMENT.finditer(path.read_text()):
            found.append((name, match["relative"]))
    return found


def test_shell_scripts_resolve_their_repository_root() -> None:
    """Each script's dirname-relative repository root resolves to this checkout."""
    assignments = _root_assignments()
    # A floor stops a pattern that no longer matches from passing with nothing to check.
    assert len(assignments) >= 20
    wrong = [
        (name, relative)
        for name, relative in assignments
        if ((REPO_ROOT / name).parent / relative.lstrip("/")).resolve() != REPO_ROOT
    ]
    assert wrong == []
