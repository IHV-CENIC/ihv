"""Shared cell-construction helpers for the tracked Nerfstudio notebook."""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
import hashlib
from typing import Any


NotebookCell = dict[str, Any]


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
        "metadata": {},
        "source": _source_lines(text),
    }


def code_cell(text: str) -> NotebookCell:
    """Build one code notebook cell from plain text."""
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": _source_lines(text),
    }


def finalize_notebook_cells(cells: Sequence[NotebookCell]) -> list[NotebookCell]:
    """Return detached cells with stable, position-aware notebook IDs.

    Args:
        cells: Ordered notebook cells without final identity metadata.

    Returns:
        Deep-copied cells whose IDs derive from position, type, and source content. Repeated
        builds are byte-reproducible, while duplicate cell content remains uniquely identified.
    """
    finalized = deepcopy(list(cells))
    for index, cell in enumerate(finalized):
        identity = "\0".join(
            (
                str(index),
                str(cell["cell_type"]),
                "".join(str(line) for line in cell["source"]),
            )
        )
        cell["id"] = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
    return finalized


__all__ = [
    "NotebookCell",
    "code_cell",
    "finalize_notebook_cells",
    "markdown_cell",
]
