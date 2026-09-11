"""Keep the live admission fixture inert until the operator selects execution."""

import json

import pytest

from ingestion.dagster.diagnostics.admitted_queue import preflight


def test_preflight_preview_does_not_open_store(monkeypatch, capsys) -> None:
    """Default invocation creates only a preview with a unique fixture key."""

    def forbidden():
        """Reject any attempt to open live storage during preview."""

        raise AssertionError("Preview opened live storage")

    monkeypatch.setattr(preflight.q, "report_lock_store", forbidden)
    assert preflight.main(["--lock-prefix", "fixtures/admission"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["apply"] is False
    assert result["lock_key"].startswith("fixtures/admission-")


def test_preflight_apply_selects_generated_key(monkeypatch) -> None:
    """The execution path receives a new key beneath the selected prefix."""

    calls = []
    monkeypatch.setattr(preflight, "run_preflight", calls.append)
    assert preflight.main(["--lock-prefix", "fixtures/admission", "--apply"]) == 0
    assert len(calls) == 1
    assert calls[0].startswith("fixtures/admission-")
    with pytest.raises(SystemExit):
        preflight.main(["--lock-prefix", ""])
