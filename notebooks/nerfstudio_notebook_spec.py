"""Assemble the tracked Nerfstudio standalone workflow notebook."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nerfstudio_notebook_cells import finalize_notebook_cells
from nerfstudio_notebook_environment_cells import build_environment_cells
from nerfstudio_notebook_input_cells import build_input_cells
from nerfstudio_notebook_run_cells import build_run_cells


OUTPUT_NOTEBOOK_PATH = Path(__file__).with_name("nerfstudio_standalone_workflow.ipynb")


def build_notebook() -> dict[str, Any]:
    """Build the tracked Nerfstudio workflow notebook JSON payload."""
    return {
        "cells": finalize_notebook_cells(
            [
                *build_environment_cells(),
                *build_input_cells(),
                *build_run_cells(),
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
