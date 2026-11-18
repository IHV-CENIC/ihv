"""Checked-in CronJob rule loading shared by inventory and replay tests."""

from __future__ import annotations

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


__all__ = ["MANIFEST", "ROOT", "_alert_rules", "_rule"]
