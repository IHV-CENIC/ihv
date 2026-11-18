"""Direct-ODM batch-runner ownership and publication-verification regressions."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
import ingestion.odm.direct_odm_batch_entry as direct_odm_batch_entry
import ingestion.odm.direct_odm_batch_kubernetes as direct_odm_batch_kubernetes
import ingestion.odm.direct_odm_batch_publication as direct_odm_batch_publication
import ingestion.odm.direct_odm_batch_publication_retries as publication_retries
import ingestion.odm.direct_odm_batch_registration as direct_odm_batch_registration
from ingestion.odm.direct_odm_metadata_job import ORIENTATION_PREFLIGHT_VERSION
from ingestion.odm.direct_odm_rtk_summary import SourceRtkSummaryError
import ingestion.odm.direct_odm_batch_runner as direct_odm_batch_runner
import ingestion.odm.direct_odm_batch_transitions as direct_odm_batch_transitions
import ingestion.sorting.sorted_odm_publication as sorted_odm_publication
from ingestion.odm.direct_odm_batch_job_support import DIRECT_ODM_JOB_NAMESPACE


class _HttpResponseDouble:
    """Provide the URL response surface used by public COG verification."""

    def __init__(self, status: int, headers: dict[str, str], body: bytes) -> None:
        """Initialize one simulated HTTP response.

        Args:
            status: HTTP response status.
            headers: Response headers.
            body: Bytes returned by ``read()``.
        """

        self.status = status
        self.headers = headers
        self._body = body

    def __enter__(self) -> _HttpResponseDouble:
        """Return this response from a context-manager entry."""

        return self

    def __exit__(self, *_args: object) -> None:
        """Leave the response context without suppressing exceptions."""

        return None

    def read(self, _size: int | None = None) -> bytes:
        """Return the complete simulated response body.

        Args:
            _size: Optional caller-requested byte limit, ignored by the test double.

        Returns:
            Configured response bytes.
        """

        return self._body


def test_direct_odm_batch_runner_regressions_remain_split_by_direct_owner() -> None:
    """Prevent lifecycle, retry, and boundary coverage from recombining."""

    focused_modules = (
        Path("tests/ingestion/test_map_ingestion_direct_odm_batch_lifecycle.py"),
        Path("tests/ingestion/test_map_ingestion_direct_odm_batch_retries.py"),
        Path("tests/ingestion/test_map_ingestion_direct_odm_batch_boundaries.py"),
    )
    support_module = Path("tests/support/direct_odm_batch_runner_test_support.py")

    assert not Path("tests/test_map_ingestion_direct_odm_batch_runner.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in (*focused_modules, support_module)
    )


def test_direct_odm_batch_uses_the_shared_json_owner_without_writer_facades() -> None:
    """Keep batch lifecycle JSON I/O on the documented shared owner directly."""

    assert find_spec("ingestion.direct_odm_batch_documents") is None

    for module_path in (
        "ingestion/odm/direct_odm_batch_entry.py",
        "ingestion/odm/direct_odm_batch_registration.py",
        "ingestion/odm/direct_odm_batch_retries.py",
        "ingestion/odm/direct_odm_preflight_retries.py",
        "ingestion/odm/direct_odm_batch_diagnostics.py",
        "ingestion/odm/direct_odm_batch_runner.py",
    ):
        source = Path(module_path).read_text(encoding="utf-8")
        assert "direct_odm_batch_documents" not in source
        assert "from common.io.json_helpers import" in source

    entry_source = Path("ingestion/odm/direct_odm_batch_entry.py").read_text(encoding="utf-8")
    publication_source = Path("ingestion/odm/direct_odm_batch_publication.py").read_text(
        encoding="utf-8"
    )
    registration_source = Path("ingestion/odm/direct_odm_batch_registration.py").read_text(
        encoding="utf-8"
    )
    assert "write_object=_write_json_object_atomically" not in entry_source
    assert "write_object:" not in publication_source
    assert "from common.io.json_helpers import" in registration_source


def test_direct_odm_runner_keeps_one_canonical_namespace_owner() -> None:
    """Transport owns namespace fallback without restoring the runner helper surface."""

    source = Path(direct_odm_batch_runner.__file__).read_text(encoding="utf-8")
    transport_source = Path(direct_odm_batch_kubernetes.__file__).read_text(encoding="utf-8")

    assert (
        direct_odm_batch_kubernetes.job_namespace({}, "direct_odm_job_namespace")
        == DIRECT_ODM_JOB_NAMESPACE
    )
    assert not hasattr(direct_odm_batch_runner, "_job_namespace")
    assert "def job_namespace" in transport_source
    assert "scale" + "odm" not in source.lower()


def test_direct_odm_submission_records_one_typed_durable_identity() -> None:
    """Share Job creation and manifest identity projection without resubmitting adoption."""

    api = BatchApiDouble()
    job = {"metadata": {"name": "map-odm-example", "namespace": "ihv-cenic"}}
    submitted_execution: dict[str, Any] = {}

    submitted = direct_odm_batch_kubernetes.submit_job(
        api,
        job,
        submitted_execution,
        stage="direct_odm",
    )
    adopted_execution: dict[str, Any] = {}
    adopted = direct_odm_batch_kubernetes.record_job_identity(
        adopted_execution,
        job,
        stage="cog",
    )

    assert submitted == direct_odm_batch_kubernetes.DirectOdmJobIdentity(
        name="map-odm-example",
        namespace="ihv-cenic",
    )
    assert adopted == submitted
    assert submitted_execution == {
        "direct_odm_job_name": "map-odm-example",
        "direct_odm_job_namespace": "ihv-cenic",
    }
    assert adopted_execution == {
        "cog_job_name": "map-odm-example",
        "cog_job_namespace": "ihv-cenic",
    }
    assert api.created == [job]
    assert direct_odm_batch_kubernetes.__all__ == [
        "DirectOdmJobIdentity",
        "DirectOdmJobObservation",
        "DirectOdmJobStage",
        "DirectOdmJobState",
        "batch_api",
        "delete_job",
        "job_namespace",
        "job_state",
        "observe_job",
        "processor_reservations",
        "record_job_identity",
        "submit_job",
    ]
    assert not hasattr(direct_odm_batch_kubernetes, "create_job")


def test_direct_odm_observation_resolves_one_typed_durable_identity() -> None:
    """Prefer persisted Job identity while retaining deterministic legacy fallbacks."""

    api = BatchApiDouble()
    api.states[("other-namespace", "recorded-upload")] = "succeeded"
    api.states[(DIRECT_ODM_JOB_NAMESPACE, "fallback-cog")] = "running"

    persisted = direct_odm_batch_kubernetes.observe_job(
        api,
        {
            "workspace_upload_job_name": "recorded-upload",
            "workspace_upload_job_namespace": "other-namespace",
        },
        stage="workspace_upload",
        default_name="fallback-upload",
    )
    fallback = direct_odm_batch_kubernetes.observe_job(
        api,
        {},
        stage="cog",
        default_name="fallback-cog",
    )

    assert persisted == direct_odm_batch_kubernetes.DirectOdmJobObservation(
        identity=direct_odm_batch_kubernetes.DirectOdmJobIdentity(
            name="recorded-upload",
            namespace="other-namespace",
        ),
        state="succeeded",
    )
    assert fallback == direct_odm_batch_kubernetes.DirectOdmJobObservation(
        identity=direct_odm_batch_kubernetes.DirectOdmJobIdentity(
            name="fallback-cog",
            namespace=DIRECT_ODM_JOB_NAMESPACE,
        ),
        state="running",
    )


def test_direct_odm_entry_delegates_execution_states_to_the_registry_owner() -> None:
    """Keep planning, ordinary execution, and publication state owners separate."""

    entry_source = Path(direct_odm_batch_entry.__file__).read_text(encoding="utf-8")
    transition_source = Path(direct_odm_batch_transitions.__file__).read_text(encoding="utf-8")
    publication_source = Path(direct_odm_batch_publication.__file__).read_text(
        encoding="utf-8"
    )
    publication_retry_source = Path(publication_retries.__file__).read_text(encoding="utf-8")
    registration_source = Path(direct_odm_batch_registration.__file__).read_text(
        encoding="utf-8"
    )

    assert direct_odm_batch_transitions.__all__ == ["advance_execution_state"]
    assert set(direct_odm_batch_transitions._STATE_HANDLERS) == {
        "local_odm_submitted",
        "odm_download_submitted",
        "odm_metadata_submitted",
        "odm_metadata_retry_queued",
        "odm_submitted",
        "queued",
    }
    assert direct_odm_batch_publication.__all__ == [
        "PUBLICATION_STATES",
        "advance_publication_state",
    ]
    assert publication_retries.__all__ == [
        "queue_publication_retry",
        "resume_publication_retry",
    ]
    assert direct_odm_batch_registration.__all__ == ["register_publication"]
    assert direct_odm_batch_publication.PUBLICATION_STATES == {
        "awaiting_public_cog",
        "cog_retry_queued",
        "cog_submitted",
        "workspace_upload_retry_queued",
        "workspace_upload_submitted",
    }
    assert "_transitions.advance_execution_state(" in entry_source
    assert "_kubernetes" not in entry_source
    assert "_build_download_job" not in entry_source
    assert "def _advance_download_submitted" in transition_source
    assert transition_source.count("_kubernetes.observe_job(") == 4
    assert "_kubernetes.job_state(" not in transition_source
    assert "def _advance_workspace_upload_submitted" not in transition_source
    assert "def _advance_cog_submitted" not in transition_source
    assert "def _advance_workspace_upload_submitted" in publication_source
    assert "def _advance_cog_submitted" in publication_source
    assert publication_source.count("_kubernetes.observe_job(") == 2
    assert "_kubernetes.job_state(" not in publication_source
    assert "def queue_publication_retry" not in publication_source
    assert "def resume_publication_retry" in publication_retry_source
    assert "def register_publication" not in publication_source
    assert "def register_publication" in registration_source


def test_direct_odm_transition_registry_fails_closed_for_an_unknown_state() -> None:
    """Reject a malformed durable state without submitting or observing a Job."""

    entry = {"dataset_id": "unknown-state"}
    execution = {"state": "unexpected"}

    result = direct_odm_batch_transitions.advance_execution_state(
        entry,
        execution,
        {},
        {},
        context=SimpleNamespace(),
    )

    assert result == {"dataset_id": "unknown-state", "state": "failed"}
    assert execution == {
        "state": "failed",
        "reason": "unknown_execution_state:unexpected",
    }


def test_published_cog_verification_preserves_range_spatial_and_titiler_evidence(
    monkeypatch,
) -> None:
    """Completed entries retain the required public verification evidence."""

    requests: list[Any] = []

    def fake_urlopen(request: Any, timeout: int) -> _HttpResponseDouble:
        """Return the response matching the requested verification surface."""

        assert timeout == 60
        requests.append(request)
        if "/cog/info?" in request.full_url:
            return _HttpResponseDouble(200, {}, b'{"width": 123, "height": 45}')
        return _HttpResponseDouble(
            206,
            {"Content-Range": "bytes 0-16383/99999"},
            b"II*",
        )

    monkeypatch.setattr(sorted_odm_publication, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        sorted_odm_publication,
        "public_cog_spatial_metadata",
        lambda _uri: {"bbox": [-1, -2, 3, 4], "footprint": {"type": "Polygon"}},
    )

    evidence = sorted_odm_publication.verify_public_cog(
        "https://example.invalid/orthomosaic.tif",
        "https://titiler.invalid",
    )

    assert requests[0].get_header("Range") == "bytes=0-16383"
    assert evidence == {
        "public_asset_uri": "https://example.invalid/orthomosaic.tif",
        "range_read": {
            "bytes_read": 3,
            "content_range": "bytes 0-16383/99999",
            "http_status": 206,
            "ok": True,
        },
        "spatial_metadata": {
            "bbox": [-1, -2, 3, 4],
            "footprint": {"type": "Polygon"},
        },
        "status": "verified",
        "titiler_info": {"height": 45, "width": 123},
    }


def test_new_odm_product_waits_for_bound_source_rtk_summary(monkeypatch, tmp_path) -> None:
    """Do not register a new preflight product without its uploaded source evidence."""

    monkeypatch.setattr(
        direct_odm_batch_registration, "_public_asset_is_available", lambda _uri: True
    )
    monkeypatch.setattr(
        direct_odm_batch_registration, "_gate_odm_geometry", lambda *_args: True
    )
    monkeypatch.setattr(
        direct_odm_batch_registration,
        "_verify_public_cog",
        lambda *_args: {"status": "verified", "spatial_metadata": {}},
    )
    monkeypatch.setattr(
        direct_odm_batch_registration, "_gate_cog_coverage", lambda *_args: True
    )

    def missing_summary(_plan):
        raise SourceRtkSummaryError("missing")

    monkeypatch.setattr(
        direct_odm_batch_registration, "bind_published_rtk_summary", missing_summary
    )
    monkeypatch.setattr(
        direct_odm_batch_registration,
        "_catalog_store",
        lambda **_kwargs: pytest.fail("catalog opened before RTK evidence"),
    )
    execution = {
        "state": "awaiting_public_cog",
        "report_paths": {"plan": str(tmp_path / "plan.json")},
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
    }
    transition = SimpleNamespace(
        entry={"dataset_id": "rgb-example"},
        execution=execution,
        plan={"orthomosaic_products": []},
        product={"public_asset_uri": "https://example.test/cog.tif"},
        context=SimpleNamespace(report_directory=tmp_path, titiler_url="https://example.test"),
        dataset_id="rgb-example",
        result=lambda: {"dataset_id": "rgb-example", "state": execution["state"]},
    )

    result = direct_odm_batch_registration.register_publication(transition)

    assert result["state"] == "awaiting_public_cog"
    assert execution["reason"] == "source_rtk_summary_unavailable"


def test_direct_odm_runner_keeps_manifest_and_entry_state_surfaces_direct() -> None:
    """Keep manifest, entry plan, transitions, publication, and transport in direct owners."""

    runner_source = Path(direct_odm_batch_runner.__file__).read_text(encoding="utf-8")
    entry_source = Path(direct_odm_batch_entry.__file__).read_text(encoding="utf-8")
    transition_source = Path(direct_odm_batch_transitions.__file__).read_text(encoding="utf-8")
    publication_source = Path(direct_odm_batch_publication.__file__).read_text(
        encoding="utf-8"
    )
    registration_source = Path(direct_odm_batch_registration.__file__).read_text(
        encoding="utf-8"
    )
    transport_source = Path(direct_odm_batch_kubernetes.__file__).read_text(encoding="utf-8")
    retry_script_source = (
        Path(__file__).resolve().parents[2] / "ingestion/odm/retry_direct_odm_batch.py"
    ).read_text(encoding="utf-8")

    assert not hasattr(direct_odm_batch_runner, "_verify_published_cog")
    assert not hasattr(direct_odm_batch_runner, "_job_state")
    assert not hasattr(direct_odm_batch_runner, "_advance_entry")
    assert not hasattr(direct_odm_batch_runner, "retry_failed_direct_odm_entry")
    assert "def _verify_published_cog" not in runner_source
    assert "def _job_state" not in runner_source
    assert "def _advance_entry" not in runner_source
    assert "urlopen" not in runner_source
    assert direct_odm_batch_entry.__all__ == [
        "DirectOdmBatchEntryContext",
        "advance_direct_odm_batch_entry",
    ]
    assert "def advance_direct_odm_batch_entry" in entry_source
    assert "def advance_execution_state" in transition_source
    assert "verify_public_cog as _verify_public_cog" not in publication_source
    assert "verify_public_cog as _verify_public_cog" in registration_source
    assert "def job_state" in transport_source
    assert "from ingestion.odm.direct_odm_batch_retries import" in retry_script_source
