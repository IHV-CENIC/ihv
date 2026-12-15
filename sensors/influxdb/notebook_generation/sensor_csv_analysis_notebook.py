"""Compose the local CSV analysis notebook from ordered workflow sections."""

from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from sensors.influxdb.notebook_generation import (
        sensor_analysis_setup_cells,
        sensor_analysis_summary_cells,
        sensor_analysis_comparison_cells,
        sensor_analysis_reference_cells,
    )
    from sensors.influxdb.notebook_generation.sensor_notebook_documents import render_cells
else:
    import sensor_analysis_setup_cells
    import sensor_analysis_summary_cells
    import sensor_analysis_comparison_cells
    import sensor_analysis_reference_cells
    from sensor_notebook_documents import render_cells


ANALYSIS_FILENAME = "sensor-data-analysis.ipynb"


def render_analysis_notebook() -> dict[str, object]:
    """Render local CSV analysis steps with editable controls without fitting a model.

    Returns:
        Notebook format 4.5 JSON with stable cell IDs, Python 3 kernel metadata,
        ordered Markdown and code cells, and clean execution state.
    """
    return render_cells(
        ANALYSIS_FILENAME,
        sensor_analysis_setup_cells.cells()
        + sensor_analysis_summary_cells.cells()
        + sensor_analysis_comparison_cells.cells()
        + sensor_analysis_reference_cells.cells(),
    )
