"""Contract coverage for shell scripts that derive the repository root from their own path."""

from __future__ import annotations

import re
from pathlib import Path

from dev.tools.python_sources import tracked_source_paths

REPO_ROOT = Path(__file__).resolve().parents[3]
# Variable names that hold "root" or "repo" name the checkout root. Other names, such as
# yolo_dir, name a folder inside it.
ROOT_ASSIGNMENT = re.compile(
    r'^\s*(?:local\s+)?(?i:\w*(?:root|repo)\w*)="?\$\(cd "\$\(dirname '
    r'"(?:\$\{BASH_SOURCE\[0\]\}|\$0)"\)(?P<relative>(?:/\.\.)+)"',
    re.MULTILINE,
)


def _root_assignments() -> list[tuple[str, str]]:
    found = []
    for path in tracked_source_paths(REPO_ROOT, "*.sh", include_tests=True):
        for match in ROOT_ASSIGNMENT.finditer(path.read_text()):
            found.append((str(path.relative_to(REPO_ROOT)), match["relative"]))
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
