"""Provision the tenant widget type used by the multi-year GDD comparison card."""

from __future__ import annotations

from functools import partial

from sensors.dashboard.thingsboard.gdd.multi_year_widget import (
    WIDGET_TYPE_DEFINITION as _WIDGET_TYPE_DEFINITION,
)
from sensors.dashboard.thingsboard.widget_type_provisioning import (
    run_widget_type_provisioner as _run_widget_type_provisioner,
)


main = partial(
    _run_widget_type_provisioner,
    _WIDGET_TYPE_DEFINITION,
    description=__doc__,
)


if __name__ == "__main__":
    raise SystemExit(main())
