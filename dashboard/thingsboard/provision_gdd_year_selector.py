"""Provision the tenant widget type used by the GDD year dropdown."""

from __future__ import annotations

from dashboard.thingsboard.gdd_year_selector_widget import (
    WIDGET_TYPE_DEFINITION as _WIDGET_TYPE_DEFINITION,
)
from dashboard.thingsboard.widget_type_provisioning import (
    run_widget_type_provisioner as _run_widget_type_provisioner,
)


def main() -> int:
    """Run the GDD year-selector widget provisioner.

    Returns:
        The shared provisioner's process exit code.
    """

    return _run_widget_type_provisioner(
        _WIDGET_TYPE_DEFINITION,
        description=__doc__,
    )


if __name__ == "__main__":
    raise SystemExit(main())
