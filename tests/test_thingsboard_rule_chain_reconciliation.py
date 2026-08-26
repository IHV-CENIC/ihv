"""Regression tests for snapshot-protected ThingsBoard rule-chain reconciliation."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.thingsboard import thingsboard_rule_chain_reconciliation as owner
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession


def _session() -> ThingsBoardSession:
    """Return a non-networked authenticated-session fixture."""
    return ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )


def test_reconciliation_reports_current_without_requiring_an_apply_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow an already-current apply request to finish without a recovery snapshot."""
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    status = owner.reconcile_root_rule_chain(
        _session(),
        plan_update=lambda current: (current, False),
        apply=True,
        snapshot_path=None,
    )

    assert status is owner.RuleChainReconciliationStatus.CURRENT


def test_reconciliation_reports_a_changed_dry_run_as_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return a ready result without writing the snapshot or tenant metadata."""
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    updated = {**metadata, "nodes": [{"name": "Transform"}]}
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    status = owner.reconcile_root_rule_chain(
        _session(),
        plan_update=lambda _current: (updated, True),
        apply=False,
        snapshot_path=None,
    )

    assert status is owner.RuleChainReconciliationStatus.READY


def test_reconciliation_requires_a_snapshot_for_a_changed_apply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a changed mutation before any write when recovery metadata has no destination."""
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    updated = {**metadata, "nodes": [{"name": "Transform"}]}
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    with pytest.raises(ValueError, match="--apply requires --snapshot"):
        owner.reconcile_root_rule_chain(
            _session(),
            plan_update=lambda _current: (updated, True),
            apply=True,
            snapshot_path=None,
        )


def test_reconciliation_snapshots_before_posting_changed_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persist the exact current graph before posting the planner's changed graph."""
    session = _session()
    snapshot_path = tmp_path / "snapshots" / "root.json"
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    updated = {**metadata, "nodes": [{"name": "Transform"}]}
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)
    monkeypatch.setattr(
        owner,
        "_write_json",
        lambda path, payload, *, create_parents: calls.append(
            ("snapshot", path, payload, create_parents)
        ),
    )
    monkeypatch.setattr(
        owner,
        "_session_request",
        lambda current_session, *, path, method, payload: calls.append(
            ("request", current_session, path, method, payload)
        ),
    )

    status = owner.reconcile_root_rule_chain(
        session,
        plan_update=lambda _current: (updated, True),
        apply=True,
        snapshot_path=snapshot_path,
    )

    assert status is owner.RuleChainReconciliationStatus.APPLIED
    assert calls == [
        ("snapshot", snapshot_path, metadata, True),
        ("request", session, "/api/ruleChain/metadata", "POST", updated),
    ]
