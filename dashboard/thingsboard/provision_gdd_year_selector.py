"""Provision the tenant widget type used by the GDD year dropdown."""

from __future__ import annotations

from dashboard.thingsboard.gdd_year_selector_widget import (
    widget_type_payload as _widget_type_payload,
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
        _widget_type_payload,
        description=__doc__,
    )


if __name__ == "__main__":
    raise SystemExit(main())
