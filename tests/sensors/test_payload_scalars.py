"""Tests for shared decoded-payload scalar semantics."""

import sensors.reconciliation.reconcile_postgres_payload_fields as postgres_repair
import sensors.reconciliation.reconcile_thingsboard_payload_fields as thingsboard_repair
from sensors.reconciliation.payload_scalars import is_scalar_value, scalar_values_equal


def test_scalar_value_classification_accepts_only_repairable_types() -> None:
    """Keep structured and missing values outside scalar repair plans."""

    assert all(is_scalar_value(value) for value in (True, 1, 1.5, "value"))
    assert not any(is_scalar_value(value) for value in (None, [], {}))


def test_scalar_value_equality_preserves_boolean_and_numeric_types() -> None:
    """Allow integer/float parity without equating their boolean subclasses."""

    assert scalar_values_equal(1, 1.0)
    assert scalar_values_equal(True, True)
    assert not scalar_values_equal(True, 1)
    assert not scalar_values_equal("1", 1)


def test_reconciliation_modules_do_not_retain_private_scalar_policies() -> None:
    """Keep both repair directions on the shared scalar policy owner."""

    assert not hasattr(postgres_repair, "_same_scalar")
    assert not hasattr(thingsboard_repair, "_same_scalar")
