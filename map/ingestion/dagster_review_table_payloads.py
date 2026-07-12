"""Review-table payload helpers for standalone Dagster assets.

The module owns the Dagster-facing artifact wrapper; review-table writing remains a private
dependency of that wrapper.
"""

from __future__ import annotations

from typing import Any

from map.ingestion.review_table import (
    write_unsorted_review_table_artifacts as _write_unsorted_review_table_artifacts,
)


def unsorted_review_table_artifacts(
    intake_output_path: str,
    output_base_path: str,
) -> dict[str, Any]:
    """Write compact operator-review artifacts for one intake report.

    Args:
        intake_output_path: Path to the unsorted-media intake report.
        output_base_path: Base path for the generated Markdown, CSV, and JSON
            review-table artifacts.

    Returns:
        JSON-serializable review-table artifact summary.
    """

    return _write_unsorted_review_table_artifacts(intake_output_path, output_base_path)


__all__ = ["unsorted_review_table_artifacts"]
