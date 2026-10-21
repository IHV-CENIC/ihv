"""Compose the public sensor export notebook from ordered workflow sections."""

from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from . import (
        sensor_export_setup_cells,
        sensor_export_execution_cells,
        sensor_export_reference_cells,
    )
    from .sensor_notebook_documents import render_cells
else:
    import sensor_export_setup_cells
    import sensor_export_execution_cells
    import sensor_export_reference_cells
    from sensor_notebook_documents import render_cells


EXPORT_FILENAME = "influx-sensor-export.ipynb"


def render_export_notebook() -> dict[str, object]:
    """Render public export instructions, selection cells, and measurement discovery.

    Returns:
        Clean notebook format 4.5 JSON for CSV, JSON, and Excel exports with
        editable filters, stable cell IDs, and Python 3 kernel metadata.

    Preserve the public read-only access contract and default one-day selection.
    The generator writes this document as ``EXPORT_FILENAME`` with no execution history.
    """
    return render_cells(
        EXPORT_FILENAME,
        sensor_export_setup_cells.cells()
        + sensor_export_execution_cells.cells()
        + sensor_export_reference_cells.cells(),
    )
