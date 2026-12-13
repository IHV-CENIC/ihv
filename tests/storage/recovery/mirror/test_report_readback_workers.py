"""Protect readback worker cancellation, complete publication, and verified resume."""

import gzip
import hashlib
from io import BytesIO
from threading import Event
import json
from types import SimpleNamespace

import pytest

from storage.recovery.mirror import report_readback_core as core
from storage.recovery.mirror import report_readback_checkpoint as checkpoint
from storage.recovery.mirror import report_readback as worker
from storage.recovery.mirror import report_readback_budget as budget_owner

from tests.support.report_readback_test_support import (
    CheckpointStore,
    row,
    version,
)


def test_first_stream_failure_aborts_other_reads_before_executor_wait(monkeypatch, tmp_path):
    """Abort outstanding reads before waiting for a failed executor to close."""
    stopped = []
    monkeypatch.setattr(
        core,
        "read_version",
        lambda *args: (_ for _ in ()).throw(core.ReadbackGuard("failed")),
    )
    with pytest.raises(core.ReadbackGuard, match="failed"):
        core.read_current_set(
            None,
            ["report.json"],
            {"report.json": row()},
            tmp_path / "proof",
            lambda: None,
            lambda _: None,
            lambda: stopped.append(True),
        )
    assert stopped == [True]


@pytest.mark.parametrize("mode", ["preflight", "full"])
def test_complete_worker_pins_all_versions_and_publishes_only_verified_auxiliary_proofs(
    monkeypatch, tmp_path, capsys, mode
):
    """Pin every captured version and publish only verified auxiliary evidence."""
    names = [f"report-{i:02d}.json" for i in range(12)]
    payload = b"sample"
    retained = ("\n".join(names) + "\n").encode()
    select = core.selection
    monkeypatch.setattr(
        core,
        "selection",
        lambda body: select(body, hashlib.sha256(retained).hexdigest(), len(names)),
    )
    monkeypatch.setenv("READBACK_MODE", mode)
    monkeypatch.setenv("READBACK_POD_UID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("READBACK_OUTPUT", str(tmp_path))
    stored, reads = {}, []

    def make_client(region, transport, publication_keys=None):
        """Build a local versioned client with guarded reads and publication."""

        class Client:
            """Simulate version reads and private auxiliary-proof publication."""

            def close(self):
                """Close the local fake without suppressing worker errors."""
                pass

            def get_bucket_versioning(self, **kwargs):
                """Report enabled versioning for the retained report fixture."""
                return {"Status": "Enabled"}

            def list_object_versions(self, **kwargs):
                """Return current and historical versions for every selected name."""
                return {
                    "Versions": [
                        item
                        for name in names
                        for item in [
                            version(name),
                            version(name, latest=False, version_id="older"),
                        ]
                    ],
                    "IsTruncated": False,
                }

            def get_object(self, **kwargs):
                """Gate the region and return pinned reports or published proof bytes."""
                transport.gate(
                    SimpleNamespace(url=f"https://s3-{region}.nrp-nautilus.io/ihv-cenic/key")
                )
                key = kwargs["Key"]
                reads.append(kwargs)
                if key == core.PARENT_KEY:
                    return {"Body": BytesIO(retained), "ContentLength": len(retained)}
                if key in stored:
                    data = stored[key]
                    return {
                        "Body": BytesIO(data),
                        "ContentLength": len(data),
                        "VersionId": "proof-version",
                    }
                return {
                    "Body": BytesIO(payload),
                    "ContentLength": len(payload),
                    "VersionId": kwargs["VersionId"],
                    "ETag": row()["etag"],
                }

            def put_object(self, **kwargs):
                """Require owned proof keys and publish completion only after readback."""
                assert kwargs["Key"] in publication_keys
                stored[kwargs["Key"]] = kwargs["Body"]
                if kwargs["Key"].endswith("completion.json"):
                    assert len(stored) == 3
                    assert json.loads(kwargs["Body"])["proofReadbackPassed"] is True
                return {"VersionId": "proof-version"}

        return Client()

    monkeypatch.setattr(core, "make_client", make_client)
    monkeypatch.setattr(budget_owner.time, "monotonic", lambda: 0)
    worker.main()
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert result["complete"] and result["proofReadbackPassed"]
    assert result["capturedNames"] == 12 and result["blockedWestRequests"] == 1
    assert result["reportsRead"] == (12 if mode == "full" else 1)
    assert result["currentWestParity"] is False and result["atomicSnapshot"] is False
    assert len(result["olderVersionReads"]) == 10
    proof = [
        json.loads(line)
        for line in gzip.decompress(
            stored[result["proofPrefix"] + "read-proof.jsonl.gz"]
        ).splitlines()
    ]
    assert {r["name"] for r in proof} == (set(names) if mode == "full" else {names[0]})
    assert all(r["versionId"] == "current" for r in proof)
    assert len(stored) == 3


def test_failure_stops_a_running_stream_before_executor_shutdown(monkeypatch, tmp_path):
    """Stop a concurrent large stream before executor shutdown after a read failure."""
    import threading

    started, stopped = threading.Event(), threading.Event()

    def read(client, item, check, throttle):
        """Fail one read after its peer starts, then require cancellation."""
        if item["name"] == "fail":
            assert started.wait(1)
            raise core.ReadbackGuard("failed report")
        started.set()
        assert stopped.wait(1), "Executor waited for the stream before requesting its stop"
        raise core.ReadbackGuard("stopped stream")

    monkeypatch.setattr(core, "read_version", read)
    with pytest.raises(core.ReadbackGuard, match="failed report"):
        core.read_current_set(
            None,
            ["fail", "stream"],
            {name: row(name) for name in ["fail", "stream"]},
            tmp_path / "proof",
            lambda: None,
            lambda _: None,
            stopped.set,
        )
    assert stopped.is_set()


@pytest.mark.parametrize("failure_stage", ["current", "historical"])
def test_resumable_worker_retains_failure_progress_and_skips_only_verified_reads(
    monkeypatch, tmp_path, capsys, failure_stage
):
    """Retain an interrupted worker and resume only its unverified exact versions."""
    names = [f"report-{i:02d}.json" for i in range(14)]
    retained = ("\n".join(names) + "\n").encode()
    select = core.selection
    monkeypatch.setattr(
        core,
        "selection",
        lambda body: select(body, hashlib.sha256(retained).hexdigest(), len(names)),
    )
    monkeypatch.setenv("READBACK_MODE", "resumable")
    monkeypatch.setenv("READBACK_POD_UID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("READBACK_OUTPUT", str(tmp_path / "first"))
    monkeypatch.delenv("READBACK_RESUME", raising=False)
    store, current_reads, older_reads, inventories = CheckpointStore(), [], [], []
    failing = [True]
    progress_saved = Event()
    if failure_stage == "current":
        monkeypatch.setattr(core, "CHECKPOINT_EVERY", 5)

    def make_client(region, transport, publication_keys=None):
        """Build a guarded client with retained checkpoints and one fault."""

        class Client:
            """Simulate resumable reads while retaining immutable proof versions."""

            def close(self):
                """Close the local fake without changing retained evidence."""
                pass

            def get_bucket_versioning(self, **_):
                """Report enabled versioning for the resumable report fixture."""
                return {"Status": "Enabled"}

            def list_object_versions(self, **_):
                """Record inventory reads and list selected current and old versions."""
                inventories.append(True)
                return {
                    "Versions": [
                        v
                        for name in names
                        for v in [
                            version(name),
                            version(name, latest=False, version_id="older"),
                        ]
                    ],
                    "IsTruncated": False,
                }

            def get_object(self, **request):
                """Gate reads, retain version identity, and inject the selected fault."""
                transport.gate(
                    SimpleNamespace(url=f"https://s3-{region}.nrp-nautilus.io/ihv-cenic/key")
                )
                if request["Key"] == core.PARENT_KEY:
                    return {"Body": BytesIO(retained), "ContentLength": len(retained)}
                if request["Key"].startswith(checkpoint.CHECKPOINT_PREFIX):
                    return store.get_object(**request)
                name = request["Key"].removeprefix(core.REPORT_PREFIX)
                (current_reads if request["VersionId"] == "current" else older_reads).append(
                    name
                )
                target = names[-1] if failure_stage == "current" else names[1]
                target_version = "current" if failure_stage == "current" else "older"
                if failing[0] and name == target and request["VersionId"] == target_version:
                    if failure_stage == "current":
                        assert progress_saved.wait(5), "No partial checkpoint was published"
                    raise ConnectionError("Interrupted exact-version stream")
                return {
                    "VersionId": request["VersionId"],
                    "ETag": row()["etag"],
                    "ContentLength": 6,
                    "Body": BytesIO(b"sample"),
                }

            def put_object(self, **request):
                """Require owned checkpoint keys before retaining private proof bytes."""
                assert request["Key"] in publication_keys
                response = store.put_object(**request)
                if request["Key"].endswith("/checkpoint.json"):
                    state = json.loads(request["Body"])
                    if state["reportsRead"] > 0:
                        progress_saved.set()
                return response

        return Client()

    monkeypatch.setattr(core, "make_client", make_client)
    with pytest.raises(ConnectionError, match="Interrupted"):
        worker.main()
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    checkpoints = [
        e["verifiedReadbackCheckpoint"] for e in events if "verifiedReadbackCheckpoint" in e
    ]
    last = checkpoints[-1]
    assert last["complete"] is False
    if failure_stage == "current":
        assert 0 < last["reportsRead"] < len(names)
    else:
        assert last["reportsRead"] == 0
        assert current_reads == []
    ref = last["resumeToken"]["checkpointRef"]
    state = json.loads(store.objects[(ref["key"], ref["versionId"])])
    resumed_names = {
        r["name"]
        for r in map(
            json.loads,
            gzip.decompress(
                store.objects[(state["rowsRef"]["key"], state["rowsRef"]["versionId"])]
            ).splitlines(),
        )
    }
    snapshot_ref = state["snapshotRef"]
    frozen = json.loads(
        gzip.decompress(store.objects[(snapshot_ref["key"], snapshot_ref["versionId"])])
    )
    prior_older = {r["name"] for r in frozen["historical"]}
    if failure_stage == "historical":
        assert len(prior_older) == 1
        assert len(frozen["current"]) == len(names)
    current_reads.clear()
    older_reads.clear()
    failing[0] = False
    monkeypatch.setenv("READBACK_RESUME", json.dumps(last["resumeToken"]))
    monkeypatch.setenv("READBACK_POD_UID", "99999999-2222-3333-4444-555555555555")
    monkeypatch.setenv("READBACK_OUTPUT", str(tmp_path / "resumed"))
    worker.main()
    result = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert result["complete"] and result["reportsRead"] == len(names)
    assert result["bytesRead"] == 6 * len(names)
    assert set(current_reads) == set(names) - resumed_names
    assert result["resumedReports"] == len(resumed_names)
    assert len(inventories) == 1
    assert set(older_reads) == set(core.older_version_sample(frozen["older"])) - prior_older
    assert result["blockedWestRequests"] == 1 and result["wholeMigrationComplete"] is False
