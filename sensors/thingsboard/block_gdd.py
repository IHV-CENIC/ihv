"""Build auditable corrected air and soil growing-degree-day series.

This numerical core owns component averaging, finite-value handling, KSTS correction offsets,
and corrected-series continuity while reusing the canonical GDD calculation contract.
:mod:`sensors.thingsboard.block_gdd_plan` composes block and slope series, while
:mod:`sensors.thingsboard.block_gdd_materialization` places them into ordered per-device
telemetry records.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sensors.thingsboard.gdd_daily_contract import accumulate_gdd
from common.values.numeric_values import finite_float


KSTS_SOURCE = "KSTS"
KstsFallbackKind = Literal["co2", "soil"]


@dataclass(frozen=True)
class KstsFallbackSpec:
    """Describe one corrected KSTS fallback policy.

    Attributes:
        kind: CO2-air or soil fallback category.
        offset_c: Integer Celsius offset applied to every finite station value.
        source_label: Provenance label stored whenever the fallback is used.
    """

    kind: KstsFallbackKind
    offset_c: int
    source_label: str


_KSTS_FALLBACK_SPECS: dict[KstsFallbackKind, KstsFallbackSpec] = {
    "co2": KstsFallbackSpec(
        kind="co2",
        offset_c=0,
        source_label="KSTS-corrected(+0C)",
    ),
    "soil": KstsFallbackSpec(
        kind="soil",
        offset_c=4,
        source_label="KSTS-corrected(+4C)",
    ),
}


@dataclass(frozen=True)
class CorrectedGddPoint:
    """One materialized daily temperature and its GDD contribution.

    Attributes:
        day: Vineyard-local calendar date.
        mean_temperature_c: Corrected mean component temperature in Celsius.
        daily_gdd_f: Daily growing degree contribution in Fahrenheit-degree units.
        cumulative_gdd_f: Season-to-date growing degree total.
        source: Native or corrected provenance label.
    """

    day: date
    mean_temperature_c: float
    daily_gdd_f: float
    cumulative_gdd_f: float
    source: str


@dataclass(frozen=True)
class CorrectedGddSeries:
    """One complete-until-gap GDD series plus its correction evidence.

    Attributes:
        points: Resolved daily points in input order.
        corrected_dates: Dates that used at least one fallback component.
        unresolved_dates: Dates where neither a native nor fallback component existed.
    """

    points: tuple[CorrectedGddPoint, ...]
    corrected_dates: tuple[str, ...]
    unresolved_dates: tuple[str, ...]


@dataclass(frozen=True)
class _ResolvedComponents:
    """Native and fallback component values resolved for one day."""

    values: tuple[float, ...]
    original_count: int


def build_corrected_gdd_series(
    days: Iterable[date],
    *,
    source_components: Sequence[Mapping[date, float]],
    ksts_temperatures: Mapping[date, float],
    source_label: str,
    fallback_components: Sequence[Mapping[date, float]] | None = None,
    fallback_source_label: str = KSTS_SOURCE,
) -> CorrectedGddSeries:
    """Average components, substitute KSTS per missing component, and accumulate GDD.

    The series stops after the first day that cannot be resolved. Continuing after an
    unresolved day would display a permanently understated cumulative value.

    Args:
        days: Vineyard-local dates in ascending order.
        source_components: One daily-temperature map per averaged sensor or probe.
        ksts_temperatures: Daily KSTS fallback temperatures.
        source_label: Source name stored when all components are available.
        fallback_components: Optional component-specific corrected fallback maps.
        fallback_source_label: Source label used whenever a fallback is present.

    Returns:
        Corrected daily points and auditable corrected/unresolved date lists.

    Raises:
        ValueError: If no source components are supplied or fallback arity differs.
    """
    if not source_components:
        raise ValueError("At least one source component is required")
    fallback_components = _validated_fallback_components(
        source_components,
        ksts_temperatures,
        fallback_components,
    )
    points: list[CorrectedGddPoint] = []
    corrected_dates: list[str] = []
    unresolved_dates: list[str] = []
    cumulative_gdd = 0.0
    series_complete = True
    for day in days:
        resolved = _resolve_daily_components(
            day,
            source_components,
            fallback_components,
        )
        if resolved is None:
            unresolved_dates.append(day.isoformat())
            series_complete = False
            continue
        if not series_complete:
            continue
        source = _resolved_source_label(
            resolved,
            component_count=len(source_components),
            source_label=source_label,
            fallback_source_label=fallback_source_label,
        )
        if resolved.original_count != len(source_components):
            corrected_dates.append(day.isoformat())
        point, cumulative_gdd = _materialize_gdd_point(
            day,
            resolved,
            cumulative_gdd=cumulative_gdd,
            source=source,
        )
        points.append(point)
    return CorrectedGddSeries(
        points=tuple(points),
        corrected_dates=tuple(corrected_dates),
        unresolved_dates=tuple(unresolved_dates),
    )


def _validated_fallback_components(
    source_components: Sequence[Mapping[date, float]],
    ksts_temperatures: Mapping[date, float],
    fallback_components: Sequence[Mapping[date, float]] | None,
) -> Sequence[Mapping[date, float]]:
    """Return component-aligned fallback maps or reject an arity mismatch."""

    resolved = fallback_components
    if resolved is None:
        resolved = tuple(ksts_temperatures for _ in source_components)
    if len(resolved) != len(source_components):
        raise ValueError("Fallback components must match source components")
    return resolved


def _resolve_daily_components(
    day: date,
    source_components: Sequence[Mapping[date, float]],
    fallback_components: Sequence[Mapping[date, float]],
) -> _ResolvedComponents | None:
    """Resolve every component for one day, preferring its native value."""

    values: list[float] = []
    original_count = 0
    for component, fallback_component in zip(
        source_components,
        fallback_components,
        strict=True,
    ):
        value = finite_float(component.get(day))
        if value is not None:
            original_count += 1
            values.append(value)
            continue
        fallback = finite_float(fallback_component.get(day))
        if fallback is None:
            return None
        values.append(fallback)
    return _ResolvedComponents(values=tuple(values), original_count=original_count)


def _resolved_source_label(
    resolved: _ResolvedComponents,
    *,
    component_count: int,
    source_label: str,
    fallback_source_label: str,
) -> str:
    """Label a daily point by its native and fallback component provenance."""

    if resolved.original_count == component_count:
        return source_label
    if resolved.original_count == 0:
        return fallback_source_label
    return f"{source_label}+{fallback_source_label}"


def _materialize_gdd_point(
    day: date,
    resolved: _ResolvedComponents,
    *,
    cumulative_gdd: float,
    source: str,
) -> tuple[CorrectedGddPoint, float]:
    """Build one rounded daily point and return its unrounded cumulative total."""

    mean_temperature = sum(resolved.values) / len(resolved.values)
    daily_gdd, updated_cumulative_gdd = accumulate_gdd(
        mean_temperature,
        cumulative_gdd_f=cumulative_gdd,
    )
    return (
        CorrectedGddPoint(
            day=day,
            mean_temperature_c=round(mean_temperature, 5),
            daily_gdd_f=round(daily_gdd, 5),
            cumulative_gdd_f=round(updated_cumulative_gdd, 5),
            source=source,
        ),
        updated_cumulative_gdd,
    )


def ksts_fallback_spec(kind: KstsFallbackKind) -> KstsFallbackSpec:
    """Return the offset and provenance policy for one KSTS fallback kind.

    Args:
        kind: CO2-air or soil fallback category to resolve.

    Returns:
        Immutable offset and provenance metadata for the selected category.

    Raises:
        ValueError: If ``kind`` is not a supported KSTS fallback category.
    """

    try:
        return _KSTS_FALLBACK_SPECS[kind]
    except KeyError as error:
        raise ValueError(f"unsupported KSTS fallback kind: {kind}") from error


def build_ksts_fallback(
    ksts_temperatures: Mapping[date, float],
    *,
    kind: KstsFallbackKind,
) -> dict[date, float]:
    """Apply one typed fallback offset to every finite KSTS temperature.

    Args:
        ksts_temperatures: Raw daily KSTS temperatures.
        kind: CO2-air or soil fallback category whose offset should be applied.

    Returns:
        Finite daily temperatures shifted by the selected policy's Celsius offset.

    Raises:
        ValueError: If ``kind`` is not a supported KSTS fallback category.
    """

    spec = ksts_fallback_spec(kind)
    adjusted: dict[date, float] = {}
    for day, raw_temperature in ksts_temperatures.items():
        temperature = finite_float(raw_temperature)
        if temperature is not None:
            adjusted[day] = temperature + spec.offset_c
    return adjusted


__all__ = [
    "CorrectedGddPoint",
    "CorrectedGddSeries",
    "KstsFallbackKind",
    "KstsFallbackSpec",
    "build_corrected_gdd_series",
    "build_ksts_fallback",
    "ksts_fallback_spec",
]
