"""Shared cell-construction helpers for the tracked Nerfstudio notebook."""

from __future__ import annotations

import uuid
from typing import Any


NotebookCell = dict[str, Any]


def _uid() -> str:
    """Return a unique cell identifier for the generated notebook."""
    return uuid.uuid4().hex


def _source_lines(text: str) -> list[str]:
    """Convert notebook cell text into the JSON source-line format."""
    lines = text.split("\n")
    source = [line + "\n" for line in lines[:-1]] + [lines[-1]] if lines else []
    while source and source[-1] == "":
        source.pop()
    return source


def markdown_cell(text: str) -> NotebookCell:
    """Build one markdown notebook cell from plain text."""
    return {
        "cell_type": "markdown",
        "id": _uid(),
        "metadata": {},
        "source": _source_lines(text),
    }


def code_cell(text: str) -> NotebookCell:
    """Build one code notebook cell from plain text."""
    return {
        "cell_type": "code",
        "execution_count": None,
        "id": _uid(),
        "metadata": {},
        "outputs": [],
        "source": _source_lines(text),
    }


__all__ = ["NotebookCell", "code_cell", "markdown_cell"]
