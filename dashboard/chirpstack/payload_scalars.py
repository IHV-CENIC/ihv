"""Define scalar value semantics shared by sensor-store payload repairs."""

from __future__ import annotations

from typing import TypeGuard


ScalarValue = bool | int | float | str


def is_scalar_value(value: object) -> TypeGuard[ScalarValue]:
    """Return whether a decoded payload value is safe to repair as a scalar.

    Args:
        value: Decoded payload value to classify.

    Returns:
        ``True`` for boolean, numeric, or text values; otherwise ``False``.
    """

    return isinstance(value, (bool, int, float, str))


def scalar_values_equal(left: object, right: object) -> bool:
    """Compare decoded scalar values without treating booleans as numbers.

    Args:
        left: First decoded value.
        right: Second decoded value.

    Returns:
        ``True`` when both values represent the same typed scalar. Integers and
        floats share numeric equality, while booleans and text remain type-strict.
    """

    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return float(left) == float(right)
    return type(left) is type(right) and left == right


__all__ = ["ScalarValue", "is_scalar_value", "scalar_values_equal"]
