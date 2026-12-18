"""Checked-in CronJob rule loading shared by inventory and replay tests."""

from __future__ import annotations

import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


MANIFEST = ROOT / "k8s/monitoring/ihv-cronjob-alerts.yaml"


def _rule() -> dict[str, object]:
    """Load the checked-in PrometheusRule manifest."""

    payload = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    assert payload["kind"] == "PrometheusRule"
    return payload


def _alert_rules() -> list[dict[str, object]]:
    """Return every alert rule in the manifest, across all groups."""

    return [
        rule
        for group in _rule()["spec"]["groups"]
        for rule in group["rules"]
        if "alert" in rule
    ]


WINDOW_RECORD = "ihv:cronjob_success_window_seconds"
_WINDOW_LINE = re.compile(
    r'ihv:cronjob_present:group\{namespace=~?"[^"]+", cronjob(=~?)"([^"]+)"\} \* (\d+)'
)


def selected_cronjobs(expr: str, label: str = "cronjob") -> list[str]:
    """Return the CronJob names that ``expr`` selects by ``label``, in file order.

    Each selector names a CronJob or a flat alternation such as ``(a|b)``, so a reader and
    this test see the same names.
    """
    names = []
    for match in re.finditer(rf'\b{label}(=~?)"([^"]+)"', expr):
        body = match[2]
        if match[1] == "=~":
            assert body.startswith("(") and body.endswith(")"), body
            body = body[1:-1]
        parts = body.split("|")
        assert all(re.fullmatch(r"[a-z0-9-]+", part) for part in parts), body
        names += parts
    return names


def cronjob_windows() -> dict[str, int]:
    """Return the allowed last-success age in seconds of each CronJob in the success window."""
    (record,) = [
        rule
        for group in _rule()["spec"]["groups"]
        for rule in group["rules"]
        if rule.get("record") == WINDOW_RECORD
    ]
    windows: dict[str, int] = {}
    lines = _WINDOW_LINE.findall(record["expr"])
    assert len(lines) == record["expr"].count("ihv:cronjob_present:group")
    for operator, body, seconds in lines:
        for name in selected_cronjobs(f'cronjob{operator}"{body}"'):
            assert name not in windows, f"{name} has two success windows"
            windows[name] = int(seconds)
    return windows


__all__ = [
    "MANIFEST",
    "ROOT",
    "WINDOW_RECORD",
    "_alert_rules",
    "_rule",
    "cronjob_windows",
    "selected_cronjobs",
]
