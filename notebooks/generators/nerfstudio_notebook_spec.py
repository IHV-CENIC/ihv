"""Assemble the tracked Nerfstudio standalone workflow notebook."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from notebooks.generators.nerfstudio_notebook_cells import (
    finalize_notebook_cells as _finalize_notebook_cells,
)
from notebooks.generators.nerfstudio_notebook_environment_cells import (
    build_environment_cells as _build_environment_cells,
)
from notebooks.generators.nerfstudio_notebook_input_cells import (
    build_input_cells as _build_input_cells,
)
from notebooks.generators.nerfstudio_notebook_monitoring_cells import (
    build_monitoring_cells as _build_monitoring_cells,
)
from notebooks.generators.nerfstudio_notebook_output_cells import (
    build_output_cells as _build_output_cells,
)
from notebooks.generators.nerfstudio_notebook_submission_cells import (
    build_submission_cells as _build_submission_cells,
)


OUTPUT_NOTEBOOK_PATH = (
    Path(__file__).resolve().parents[2]
    / "notebooks/workflows/nerfstudio_standalone_workflow.ipynb"
)


def build_notebook() -> dict[str, Any]:
    """Build the tracked Nerfstudio workflow notebook JSON payload.

    Returns:
        Notebook JSON with direct phase cells, stable cell IDs, and fixed kernel metadata.
    """

    return {
        "cells": _finalize_notebook_cells(
            [
                *_build_environment_cells(),
                *_build_input_cells(),
                *_build_submission_cells(),
                *_build_monitoring_cells(),
                *_build_output_cells(),
            ]
        ),
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "codemirror_mode": {"name": "ipython", "version": 3},
                "file_extension": ".py",
                "mimetype": "text/x-python",
                "name": "python",
                "nbconvert_exporter": "python",
                "pygments_lexer": "ipython3",
                "version": "3.12.0",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


__all__ = ["OUTPUT_NOTEBOOK_PATH", "build_notebook"]
