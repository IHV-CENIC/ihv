"""Regression tests for snapshot-protected ThingsBoard rule-chain reconciliation."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.thingsboard import thingsboard_rule_chain_command as owner
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.support.thingsboard_test_support import probe_session


def _session() -> ThingsBoardSession:
    """Return a non-networked authenticated-session fixture."""
    return probe_session()


def test_reconciliation_reports_current_without_requiring_an_apply_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow an already-current apply request to finish without a recovery snapshot."""
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    status = owner._reconcile_root_rule_chain(
        _session(),
        plan_update=lambda current: (current, False),
        apply=True,
        snapshot_path=None,
    )

    assert status is owner._RuleChainReconciliationStatus.CURRENT


def test_reconciliation_reports_a_changed_dry_run_as_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return a ready result without writing the snapshot or tenant metadata."""
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    updated = {**metadata, "nodes": [{"name": "Transform"}]}
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    status = owner._reconcile_root_rule_chain(
        _session(),
        plan_update=lambda _current: (updated, True),
        apply=False,
        snapshot_path=None,
    )

    assert status is owner._RuleChainReconciliationStatus.READY


def test_reconciliation_requires_a_snapshot_for_a_changed_apply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a changed mutation before any write when recovery metadata has no destination."""
    metadata = {"ruleChainId": {"id": "root"}, "nodes": []}
    updated = {**metadata, "nodes": [{"name": "Transform"}]}
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    with pytest.raises(ValueError, match="--apply requires --snapshot"):
        owner._reconcile_root_rule_chain(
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

    status = owner._reconcile_root_rule_chain(
        session,
        plan_update=lambda _current: (updated, True),
        apply=True,
        snapshot_path=snapshot_path,
    )

    assert status is owner._RuleChainReconciliationStatus.APPLIED
    assert calls == [
        ("snapshot", snapshot_path, metadata, True),
        ("request", session, "/api/ruleChain/metadata", "POST", updated),
    ]


@pytest.mark.parametrize("failure", ["snapshot", "request"])
def test_reconciliation_stops_at_the_failed_write(
    failure: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep recovery snapshot failure ahead of tenant mutation and propagate either failure."""
    metadata = {"nodes": []}
    updated = {"nodes": [{"name": "Transform"}]}
    events: list[str] = []
    monkeypatch.setattr(owner, "_fetch_root_rule_chain_metadata", lambda _session: metadata)

    def write_snapshot(*_args: object, **_kwargs: object) -> None:
        events.append("snapshot")
        if failure == "snapshot":
            raise OSError("snapshot failed")

    def post_metadata(*_args: object, **_kwargs: object) -> None:
        events.append("request")
        raise OSError("request failed")

    monkeypatch.setattr(owner, "_write_json", write_snapshot)
    monkeypatch.setattr(owner, "_session_request", post_metadata)
    with pytest.raises(OSError, match=f"{failure} failed"):
        owner._reconcile_root_rule_chain(
            _session(),
            plan_update=lambda _current: (updated, True),
            apply=True,
            snapshot_path=tmp_path / "root.json",
        )
    assert events == (["snapshot"] if failure == "snapshot" else ["snapshot", "request"])
