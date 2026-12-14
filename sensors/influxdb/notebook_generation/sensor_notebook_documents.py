"""Render exploration notebooks and shared notebook document parts.

The generator supplies exploration definitions. Export and analysis owners supply
ordered cells to ``render_cells``. Export owners render their repository root lookup with
``render_repo_root_lookup``. Rendering makes no queries or file writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class NotebookDefinition:
    """Keep the immutable input fields for one sensor exploration document.

    Attributes:
        filename: Output filename used to derive stable cell identities.
        title: Heading displayed in the notebook.
        objective: Exploration goal displayed below the heading.
        spec_expression: Python source that selects the runtime sensor contract.
        expand_atmos41: Whether the execution cell decodes raw ATMOS values.
    """

    filename: str
    title: str
    objective: str
    spec_expression: str
    expand_atmos41: bool = False


def _source_lines(source: str) -> list[str]:
    """Strip outer whitespace and retain line endings inside each cell.

    Args:
        source: Markdown or Python source for one notebook cell.

    Returns:
        Ordered source lines, or an empty list for blank source.
    """
    return source.strip().splitlines(keepends=True)


def render_notebook(definition: NotebookDefinition) -> dict[str, object]:
    """Render sensor instructions, setup, and execution as three clean cells.

    Args:
        definition: Audited filename, display text, and sensor selection source.

    Returns:
        Notebook JSON with stable cell IDs and no execution history.

    Expand raw ATMOS observations only when the definition requests it.
    """
    markdown = f"""
# {definition.title}

Objective: {definition.objective}

This named-device notebook requires a personal `INFLUXDB_TOKEN`. It has no shared token.
Use the public export notebook for sanitized readings without credentials.
The authenticated defaults use organization `Iron Horse Vineyards` and bucket `ihv`.
Set the other `INFLUXDB_*` variables for another authorized installation.
Use a hidden prompt for the personal token. Never save its value in a cell or its output.

Dependencies: `influxdb-client`, `pandas`, and `matplotlib`.
"""
    setup = f"""
from pathlib import Path
import sys

candidate_roots = (Path.cwd(), *Path.cwd().parents)
repo_root = next(
    root
    for root in candidate_roots
    if (root / "sensors/influxdb/sensor_notebook.py").is_file()
)
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from sensors.influxdb import sensor_notebook as runtime  # noqa: E402
from sensors.influxdb import sensor_notebook_sources as sources  # noqa: E402

spec = {definition.spec_expression}
range_start = "-1w"
runtime.describe_source(spec)
"""
    load_expression = "runtime.load_sensor_frame(spec, range_start=range_start)"
    if definition.expand_atmos41:
        load_expression = f"sources.expand_atmos41_frame({load_expression})"
    execution = f"""
frame = {load_expression}
display(frame.head(200))
runtime.plot_sensor_frame(frame, title=spec.title)
"""
    return render_cells(
        definition.filename,
        [("markdown", markdown), ("code", setup), ("code", execution)],
    )


def render_cells(filename: str, cells: list[tuple[str, str]]) -> dict[str, object]:
    """Give ordered template cells stable identities and cleared execution state.

    Args:
        filename: Identity seed combined with each cell's zero-based index.
        cells: Ordered cell kinds and source text.

    Returns:
        Notebook format 4.5 JSON with Python 3 kernel metadata. Code cells have
        no execution count or outputs. Other cell kinds retain source and metadata.
    """
    return {
        "cells": [
            {
                "cell_type": kind,
                **({"execution_count": None} if kind == "code" else {}),
                "id": sha256(f"{filename}:{index}".encode()).hexdigest()[:16],
                "metadata": {},
                **({"outputs": []} if kind == "code" else {}),
                "source": _source_lines(source),
            }
            for index, (kind, source) in enumerate(cells)
        ],
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def render_repo_root_lookup(helper_path: str) -> str:
    """Render setup cell code that puts the repository root on the import path.

    Args:
        helper_path: Repository-relative path of the module that the cell imports next.

    Returns:
        Python source for a setup cell. The cell must import ``os``, ``sys``, and
        ``Path`` before this code. The code checks ``NOTEBOOK_REPO_ROOT``, the current
        folder, and its parent folders in order. The first folder that holds
        ``helper_path`` is the repository root. If no folder holds it, the code raises
        ``RuntimeError`` with a message that names ``NOTEBOOK_REPO_ROOT``.
    """
    code = f"""
# Search the NOTEBOOK_REPO_ROOT folder, the current folder, and its parent folders in order.
candidate_roots = (
    Path(os.environ.get("NOTEBOOK_REPO_ROOT", Path.cwd())),
    Path.cwd(),
    # * expands the parent folders into separate entries in this search tuple.
    *Path.cwd().parents,
)
# Select the first folder that holds {helper_path}. None means no match.
repo_root = next(
    (
        root
        for root in candidate_roots
        if (root / "{helper_path}").is_file()
    ),
    None,
)
if repo_root is None:
    raise RuntimeError(
        "Set NOTEBOOK_REPO_ROOT to a folder that holds {helper_path}."
    )
# Put that folder on Python's import path before the cell imports the sensors package.
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))"""
    return code.lstrip("\n")
