"""Shared readers for the map frontend's ownership-split stylesheet.

`map/frontend/src/styles.css` is an import manifest: every first-party rule lives in one
`src/styles/` partial. Style regressions are asserted against the concatenated cascade so
negative assertions stay sound and no rule can hide by moving between partials.
"""

from __future__ import annotations

from pathlib import Path
import re


FRONTEND_SOURCE_ROOT = Path(__file__).parents[2] / "map/frontend/src"
STYLESHEET_ENTRY = FRONTEND_SOURCE_ROOT / "styles.css"
_LOCAL_IMPORT = re.compile(r'^@import "(\./[^"]+)";$', re.MULTILINE)


def stylesheet_partials() -> list[Path]:
    """Return the first-party partials the entry stylesheet imports, in cascade order."""

    return [
        STYLESHEET_ENTRY.parent / match.group(1)
        for match in _LOCAL_IMPORT.finditer(STYLESHEET_ENTRY.read_text(encoding="utf-8"))
    ]


def read_stylesheet() -> str:
    """Return every first-party rule in the order the browser applies it."""

    return "\n".join(path.read_text(encoding="utf-8") for path in stylesheet_partials())


__all__ = [
    "FRONTEND_SOURCE_ROOT",
    "STYLESHEET_ENTRY",
    "read_stylesheet",
    "stylesheet_partials",
]
