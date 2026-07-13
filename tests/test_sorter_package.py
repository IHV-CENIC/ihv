"""Tests for the sorter package initialization boundary."""

from __future__ import annotations

import ihv_sorter


def test_sorter_package_does_not_publish_bootstrap_facade() -> None:
    """Keep direct-execution bootstrap implementation private to package initialization."""

    assert "direct_script_bootstrap" not in ihv_sorter.__dict__
    assert ihv_sorter.__all__ == []
