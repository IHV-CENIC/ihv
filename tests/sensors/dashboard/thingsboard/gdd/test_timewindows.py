"""Keep dashboard mutation and independent GDD subscription settings distinct."""

from __future__ import annotations

import pytest

from sensors.dashboard.thingsboard.gdd.dashboard_timewindow import (
    comparison_timewindow,
    configure_gdd_timewindow,
)
from sensors.thingsboard.gdd.daily_contract import DAY_MS


@pytest.mark.parametrize("configuration", [{}, {"timewindow": None}, {"timewindow": []}])
def test_dashboard_rejects_missing_timewindow(configuration) -> None:
    """Templates must still provide an object-shaped timewindow before configuration."""
    with pytest.raises(ValueError, match="GDD dashboard template has no timewindow"):
        configure_gdd_timewindow(configuration)


def test_dashboard_keeps_container_identity_and_replaces_nested_sections() -> None:
    """Keep unrelated top-level fields while replacing old subscription fields."""
    original = {"custom": "retained", "history": {"obsolete": True}}
    configuration = {"timewindow": original}
    assert configure_gdd_timewindow(configuration) is None
    assert configuration["timewindow"] is original
    assert original["custom"] == "retained"
    assert "obsolete" not in original["history"]
    assert original["aggregation"] == {"type": "AVG", "interval": DAY_MS, "limit": 400}
    assert original["hideTimezone"] is False
    for section in ("realtime", "history"):
        assert original[section]["hideQuickInterval"] is False
        assert original[section]["disableCustomInterval"] is True
        assert original[section]["disableCustomGroupInterval"] is True


def test_comparison_windows_have_independent_nested_values() -> None:
    """One consumer cannot alter later windows or restore dashboard-only controls."""
    first = comparison_timewindow()
    second = comparison_timewindow()
    first["history"]["fixedTimewindow"]["startTimeMs"] = -1
    first["aggregation"]["type"] = "AVG"
    first["realtime"]["interval"] = 1
    assert second["history"]["fixedTimewindow"]["startTimeMs"] != -1
    assert second["aggregation"] == {"type": "NONE", "limit": 5000}
    assert second["realtime"]["interval"] == DAY_MS
    assert second["hideTimezone"] is True
    for section in ("realtime", "history"):
        assert second[section]["hideQuickInterval"] is True
        assert "disableCustomInterval" not in second[section]
        assert "disableCustomGroupInterval" not in second[section]
