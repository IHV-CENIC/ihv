"""Regression tests for the shared opening checks of direct-ODM operator actions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct_odm_retry_policy import (
    open_failed_entry_action,
    operator_audit_path,
)


def _manifest(execution: Any) -> dict[str, Any]:
    """Return a manifest with one candidate whose execution record is ``execution``."""

    return {"candidates": [{"dataset_id": "set-1", "execution": execution}]}


def test_open_returns_the_entry_own_execution_and_stripped_request() -> None:
    """Hand the caller the manifest's own records so a retry can update them in place."""

    execution = {"state": "failed", "retry_history": [{"retry_token": "old"}]}
    manifest = _manifest(execution)

    request = open_failed_entry_action(
        manifest, "set-1", retry_token=" new ", reason=" fix ", action="direct ODM retry"
    )

    assert request.entry is manifest["candidates"][0]
    assert request.execution is execution
    assert (request.retry_token, request.reason) == ("new", "fix")


@pytest.mark.parametrize("execution", [None, {}, {"state": "running"}])
def test_open_rejects_an_entry_that_has_not_failed(execution: Any) -> None:
    """Name the action and dataset when the entry has no failed execution record."""

    with pytest.raises(
        ValueError, match="orientation preflight requires a failed entry: set-1"
    ):
        open_failed_entry_action(
            _manifest(execution),
            "set-1",
            retry_token="token",
            reason="reason",
            action="orientation preflight",
        )


@pytest.mark.parametrize(
    ("retry_token", "reason", "message"),
    [
        (" ", "reason", "diagnostic requires a retry token and reason"),
        ("token", "", "diagnostic requires a retry token and reason"),
        (" used ", "reason", "diagnostic token was already used by a processor retry"),
    ],
)
def test_open_rejects_an_empty_or_used_request(
    retry_token: str, reason: str, message: str
) -> None:
    """Refuse an action whose token or reason is empty, or whose token a retry used."""

    execution = {"state": "failed", "retry_history": [{"retry_token": "used"}]}
    with pytest.raises(ValueError, match=message):
        open_failed_entry_action(
            _manifest(execution),
            "set-1",
            retry_token=retry_token,
            reason=reason,
            action="diagnostic",
        )


def test_audit_path_uses_one_timestamp_and_label_rule(tmp_path: Path) -> None:
    """Name every action audit from its UTC time and slugged labels."""

    assert (
        operator_audit_path(
            tmp_path, "diagnostic-audits", "2026-12-09T10:11:12Z", "Set_1", "Token 2"
        )
        == tmp_path
        / "direct-odm-batch/diagnostic-audits/2026-12-09T101112Z-set-1-token-2.json"
    )
    assert (
        operator_audit_path(tmp_path, "retry-audits", "2026-12-09T10:11:12Z", "Token 2")
        == tmp_path / "direct-odm-batch/retry-audits/2026-12-09T101112Z-token-2.json"
    )
