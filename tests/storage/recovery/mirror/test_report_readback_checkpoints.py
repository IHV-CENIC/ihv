"""Protect checkpoint identity, retained proof, resume tokens, and inflation bounds."""

import gzip
import hashlib
import json

import pytest

from storage.recovery.mirror import report_readback_core as core
from storage.recovery.mirror import report_readback_checkpoint as checkpoint

from tests.support.report_readback_test_support import (
    CheckpointStore,
    row,
)


def checkpoint_fixture(tmp_path):
    """Create a local checkpoint session and fresh captured versions without remote writes."""
    store = CheckpointStore()
    names = [f"report-{i:02d}.json" for i in range(10)]
    current = {name: row(name) for name in names}
    older = {name: [row(name, version="older")] for name in names}
    historical = [
        {
            **older[name][0],
            "sha256": hashlib.sha256(b"sample").hexdigest(),
            "md5": hashlib.md5(b"sample").hexdigest(),
        }
        for name in names
    ]
    session = checkpoint.ReadbackCheckpoint(
        store, store, "11111111-2222-3333-4444-555555555555", lambda: None
    )
    session.prepare({"current": current, "older": older, "historical": historical})
    proof = tmp_path / "proof.jsonl"
    proof.write_text(
        json.dumps(
            {
                **current[names[0]],
                "sha256": historical[0]["sha256"],
                "md5": historical[0]["md5"],
            }
        )
        + "\n"
    )
    token = session.save(proof, names)
    return store, names, session, proof, token


def test_checkpoint_resumes_only_exact_retained_completed_versions(tmp_path):
    """Load exact immutable evidence and preserve the verified checkpoint token."""
    store, names, session, _, token = checkpoint_fixture(tmp_path)
    snapshots, completed = session.load(token, names)
    assert len(snapshots["current"]) == 10 and len(completed) == 1
    assert completed[0]["name"] == names[0]
    assert all(request.get("VersionId") for request in store.calls)
    assert session.save(tmp_path / "proof.jsonl", names) == token


@pytest.mark.parametrize(
    "change",
    [
        "hash",
        "version",
        "outside_prefix",
        "oversize",
        "selection",
        "duplicate",
        "wrong_object",
        "wrong_digest",
        "owner",
        "completion",
        "partial_line",
    ],
)
def test_checkpoint_rejects_corrupt_resume_evidence_before_skipping(change, tmp_path):
    """Reject corrupt resume evidence before trusting completed body reads."""
    store, names, session, _, token = checkpoint_fixture(tmp_path)
    ref = token["checkpointRef"]
    state = json.loads(store.objects[(ref["key"], ref["versionId"])])
    if change == "hash":
        ref["sha256"] = "0" * 64
    elif change == "version":
        store.wrong_readback = True
    elif change == "outside_prefix":
        ref["key"] = "IHV_UPLOAD/source"
    elif change == "oversize":
        ref["bytes"] = checkpoint.MAX_PROOF_BYTES + 1
    else:
        if change == "selection":
            state["selectionSHA256"] = "0" * 64
        elif change == "completion":
            state["complete"] = True
        else:
            rows_ref = state["rowsRef"]
            rows = [
                json.loads(line)
                for line in gzip.decompress(
                    store.objects[(rows_ref["key"], rows_ref["versionId"])]
                ).splitlines()
            ]
            if change == "duplicate":
                rows.append(rows[0])
                state["reportsRead"] = 2
                state["bytesRead"] *= 2
            elif change == "wrong_object":
                rows[0]["versionId"] = "different"
            elif change == "wrong_digest":
                rows[0]["md5"] = "0" * 32
            elif change == "owner":
                rows_ref["key"] = rows_ref["key"].replace("11111111", "99999999")
            raw = (
                "\n".join(json.dumps(r) for r in rows)
                + ("\n" if change != "partial_line" else "")
            ).encode()
            data = gzip.compress(raw)
            store.objects[(rows_ref["key"], rows_ref["versionId"])] = data
            rows_ref.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        data = json.dumps(state).encode()
        store.objects[(ref["key"], ref["versionId"])] = data
        ref.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    with pytest.raises(core.ReadbackGuard):
        session.load(token, names)


def test_failed_checkpoint_publication_never_qualifies_a_resume_token(tmp_path):
    """Keep failed exact-version publication outside qualified resume evidence."""
    store, names, session, proof, _ = checkpoint_fixture(tmp_path)
    store.wrong_readback = True
    proof.write_text("")
    with pytest.raises(core.ReadbackGuard, match="identity"):
        session.save(proof, names)
    assert session.publication_failed


def test_gzip_proof_inflation_has_an_independent_bound(monkeypatch):
    """Reject inflated proof bytes beyond the independent memory bound."""
    monkeypatch.setattr(checkpoint, "MAX_INFLATED_BYTES", 8)
    with pytest.raises(core.ReadbackGuard, match="Inflated"):
        checkpoint.ReadbackCheckpoint._inflate(gzip.compress(b"x" * 9))
