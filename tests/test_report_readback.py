"""Falsify full report coverage, returned-version binding and West transport rejection."""

from datetime import datetime, timezone
from io import BytesIO
import gzip
import hashlib
import json
from types import SimpleNamespace

import pytest
from botocore.exceptions import (
    ClientError,
    ConnectionClosedError,
    ConnectTimeoutError,
    EndpointConnectionError,
    IncompleteReadError,
    ReadTimeoutError,
    ResponseStreamingError,
)

from storage.recovery import report_readback as reader


def row(name="report.json", payload=b"sample", version="current"):
    return {
        "name": name,
        "versionId": version,
        "bytes": len(payload),
        "etag": '"' + hashlib.md5(payload).hexdigest() + '"',
        "modified": "2026-10-10T00:00:00+00:00",
    }


@pytest.mark.parametrize(
    "target",
    [
        "https://s3-west.nrp-nautilus.io/ihv-cenic/key",
        "https://s3-central.nrp-nautilus.io/ihv-cenic/key",
        "http://s3-east.nrp-nautilus.io/ihv-cenic/key",
        "https://s3-east.nrp-nautilus.io:444/ihv-cenic/key",
        "https://name@s3-east.nrp-nautilus.io/ihv-cenic/key",
    ],
)
def test_transport_blocks_other_hosts_and_insecure_variants(target):
    transport = reader.RegionalTransport()
    with pytest.raises(reader.ReadbackGuard, match="before HTTP"):
        transport.gate(SimpleNamespace(url=target))
    assert (transport.allowed, transport.blocked) == (0, 1)


def test_transport_accepts_only_verified_east():
    transport = reader.RegionalTransport()
    transport.gate(SimpleNamespace(url="https://s3-east.nrp-nautilus.io/ihv-cenic/key"))
    assert (transport.allowed, transport.blocked) == (1, 0)


@pytest.mark.parametrize(
    "body, count", [(b"a\na\n", 2), (b"a\n", 2), (b"a", 1), (b"\n", 1), (b"a\0\n", 1)]
)
def test_selection_rejects_wrong_count_duplicates_and_incomplete_names(body, count):
    with pytest.raises(reader.ReadbackGuard):
        reader.selection(body, hashlib.sha256(body).hexdigest(), count)


def test_selection_preserves_raw_spaces_and_comment_names():
    body = b" leading space\n#comment.json\n"
    assert reader.selection(body, hashlib.sha256(body).hexdigest(), 2) == [
        " leading space",
        "#comment.json",
    ]
    with pytest.raises(reader.ReadbackGuard, match="hash"):
        reader.selection(body, "0" * 64, 2)


@pytest.mark.parametrize("change", ["version", "size", "etag", "truncated", "corrupt"])
def test_full_version_read_rejects_false_identity_and_false_body(change):
    expected = row()
    response = {
        "VersionId": "current",
        "ContentLength": 6,
        "ETag": expected["etag"],
        "Body": BytesIO(b"sample"),
    }
    if change == "version":
        response["VersionId"] = "wrong"
    elif change == "size":
        response["ContentLength"] = 7
    elif change == "etag":
        response["ETag"] = '"wrong"'
    elif change == "truncated":
        response["Body"] = BytesIO(b"sampl")
    else:
        response["Body"] = BytesIO(b"broken")
    client = SimpleNamespace(get_object=lambda **kw: response)
    with pytest.raises(reader.ReadbackGuard):
        reader.read_version(client, expected, lambda: None)
    assert response["Body"].closed


def test_full_version_read_keeps_multipart_sha_without_inventing_etag_md5():
    expected = {**row(), "etag": '"0123456789abcdef0123456789abcdef-2"'}
    calls = []

    def get_object(**kwargs):
        calls.append(kwargs)
        return {
            "VersionId": "current",
            "ContentLength": 6,
            "ETag": expected["etag"],
            "Body": BytesIO(b"sample"),
        }

    result = reader.read_version(
        SimpleNamespace(get_object=get_object), expected, lambda: None
    )
    assert result["sha256"] == hashlib.sha256(b"sample").hexdigest()
    assert calls == [
        {
            "Bucket": "ihv-cenic",
            "Key": reader.REPORT_PREFIX + "report.json",
            "VersionId": "current",
        }
    ]


def range_response(expected, payload, start, end):
    return {
        "VersionId": expected["versionId"],
        "ETag": expected["etag"],
        "ContentLength": end - start + 1,
        "ContentRange": f"bytes {start}-{end}/{len(payload)}",
        "ResponseMetadata": {"HTTPStatusCode": 206},
        "Body": BytesIO(payload[start : end + 1]),
    }


@pytest.mark.parametrize("multipart", [False, True])
def test_range_retry_discards_partial_bytes_and_preserves_ordered_whole_hash(
    monkeypatch, multipart
):
    """A second-range interruption must not repeat prior ranges or double-hash bytes."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    monkeypatch.setattr(reader, "BLOCK_SIZE", 2)
    payload = b"0123456789a"
    expected = row(payload=payload)
    if multipart:
        expected["etag"] = '"0123456789abcdef0123456789abcdef-2"'
    calls, bodies, charged = [], [], []

    class Interrupted(BytesIO):
        def read(self, size):
            if self.tell() == 2:
                raise ResponseStreamingError(error="connection broke")
            return super().read(size)

    def get_object(**kwargs):
        calls.append(kwargs)
        start, end = map(int, kwargs["Range"].removeprefix("bytes=").split("-"))
        response = range_response(expected, payload, start, end)
        if len(calls) == 2:
            response["Body"] = Interrupted(payload[start : end + 1])
        bodies.append(response["Body"])
        return response

    result = reader.read_version(
        SimpleNamespace(get_object=get_object), expected, lambda: None, charged.append
    )
    assert result == {
        **expected,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "md5": hashlib.md5(payload).hexdigest(),
    }
    assert [c["Range"] for c in calls] == ["bytes=0-3", "bytes=4-7", "bytes=4-7", "bytes=8-10"]
    assert all(c["VersionId"] == "current" and c["IfMatch"] == expected["etag"] for c in calls)
    assert sum(charged) == len(payload) + 2
    assert all(body.closed for body in bodies)


@pytest.mark.parametrize(
    "change", ["status", "range", "version", "etag", "size", "truncated", "excess", "corrupt"]
)
def test_range_guards_fail_without_retry_or_complete_proof(monkeypatch, change):
    """Identity and body mismatches must stay failures, including ignored Range headers."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    payload = b"012345"
    expected = row(payload=payload)
    calls, bodies = [], []

    def get_object(**kwargs):
        calls.append(kwargs)
        start, end = map(int, kwargs["Range"].removeprefix("bytes=").split("-"))
        response = range_response(expected, payload, start, end)
        if change == "status":
            response["ResponseMetadata"]["HTTPStatusCode"] = 200
        elif change == "range":
            response["ContentRange"] = "bytes 1-4/6"
        elif change == "version":
            response["VersionId"] = "wrong"
        elif change == "etag":
            response["ETag"] = '"wrong"'
        elif change == "size":
            response["ContentLength"] += 1
        elif change == "truncated":
            response["Body"] = BytesIO(b"012")
        elif change == "excess":
            response["Body"] = BytesIO(b"01234")
        else:
            response["Body"] = BytesIO(b"x" * (end - start + 1))
        bodies.append(response["Body"])
        return response

    with pytest.raises(reader.ReadbackGuard):
        reader.read_version(SimpleNamespace(get_object=get_object), expected, lambda: None)
    assert len(calls) == (2 if change == "corrupt" else 1)
    assert all(body.closed for body in bodies)


@pytest.mark.parametrize(
    "error",
    [
        ResponseStreamingError(error="broken"),
        IncompleteReadError(actual_bytes=2, expected_bytes=4),
        ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout"),
        ConnectTimeoutError(endpoint_url="https://example.invalid"),
        EndpointConnectionError(endpoint_url="https://example.invalid"),
        ConnectionClosedError(endpoint_url="https://example.invalid"),
    ],
)
def test_range_transport_retries_have_a_fixed_bound(monkeypatch, error):
    """Transport faults cannot become an unbounded scan or advance the range."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    calls = []

    def get_object(**kwargs):
        calls.append(kwargs)
        raise error

    with pytest.raises(type(error)):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == reader.BODY_READ_ATTEMPTS == 3
    assert all(c["Range"] == "bytes=0-3" for c in calls)


@pytest.mark.parametrize("status", [403, 404, 412, 503])
def test_range_service_errors_do_not_retry(monkeypatch, status):
    """Authentication, missing versions, conditions and service errors need a new decision."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    calls = []

    def get_object(**kwargs):
        calls.append(kwargs)
        raise ClientError(
            {"Error": {"Code": str(status)}, "ResponseMetadata": {"HTTPStatusCode": status}},
            "GetObject",
        )

    with pytest.raises(ClientError):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == 1


def test_range_retry_respects_the_original_deadline(monkeypatch):
    """A connection fault cannot extend a deadline or bypass a concurrent abort."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    calls = []

    def get_object(**kwargs):
        calls.append(kwargs)
        raise ResponseStreamingError(error="broken")

    def deadline():
        if calls:
            raise reader.ReadbackGuard("Readback deadline reached")

    with pytest.raises(reader.ReadbackGuard, match="deadline"):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), deadline)
    assert len(calls) == 1


def version(name, *, latest=True, version_id="current"):
    r = row(name, version=version_id)
    return {
        "Key": reader.REPORT_PREFIX + name,
        "VersionId": version_id,
        "Size": r["bytes"],
        "ETag": r["etag"],
        "LastModified": datetime.now(timezone.utc),
        "IsLatest": latest,
    }


@pytest.mark.parametrize("kind", ["missing", "duplicate", "deleted", "null", "pagination"])
def test_inventory_rejects_unrecoverable_selected_names(kind):
    item = version("report.json")
    page = {"Versions": [item], "IsTruncated": False}
    if kind == "missing":
        page["Versions"] = []
    elif kind == "duplicate":
        page["Versions"].append(item.copy())
    elif kind == "deleted":
        page["DeleteMarkers"] = [{"Key": item["Key"], "IsLatest": True}]
    elif kind == "null":
        item["VersionId"] = "null"
    else:
        page.update(IsTruncated=True, NextKeyMarker=item["Key"], NextVersionIdMarker="current")
    with pytest.raises(reader.ReadbackGuard):
        reader.inventory(
            SimpleNamespace(list_object_versions=lambda **kw: page),
            ["report.json"],
            lambda: None,
        )


def test_inventory_keeps_all_selected_versions_and_natural_history():
    page = {
        "Versions": [
            version("report.json"),
            version("report.json", latest=False, version_id="older"),
            version("new-unselected.json"),
        ],
        "IsTruncated": False,
    }
    current, older = reader.inventory(
        SimpleNamespace(list_object_versions=lambda **kw: page), ["report.json"], lambda: None
    )
    assert set(current) == set(older) == {"report.json"}
    assert current["report.json"]["versionId"] == "current"
    assert older["report.json"][0]["versionId"] == "older"


def test_first_stream_failure_aborts_other_reads_before_executor_wait(monkeypatch, tmp_path):
    stopped = []
    monkeypatch.setattr(
        reader,
        "read_version",
        lambda *args: (_ for _ in ()).throw(reader.ReadbackGuard("failed")),
    )
    with pytest.raises(reader.ReadbackGuard, match="failed"):
        reader.read_current_set(
            None,
            ["report.json"],
            {"report.json": row()},
            tmp_path / "proof",
            lambda: None,
            lambda _: None,
            lambda: stopped.append(True),
        )
    assert stopped == [True]


@pytest.mark.parametrize(
    "publisher, key, blocked",
    [
        (False, "report.json", True),
        (True, "wrong", True),
        (True, "_backups/proof/owned.json", False),
    ],
)
def test_real_sdk_rejects_unowned_writes_before_transport(
    monkeypatch, publisher, key, blocked
):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-secret")
    transport = reader.RegionalTransport()
    client = reader.make_client(
        "east",
        transport,
        publication_keys={"_backups/proof/owned.json"} if publisher else None,
    )

    class SendProbe(Exception):
        pass

    def send(request):
        raise SendProbe("Network send replaced by the test")

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    with pytest.raises(reader.ReadbackGuard if blocked else SendProbe):
        client.put_object(Bucket=reader.BUCKET, Key=key, Body=b"proof", ACL="private")
    assert transport.allowed == (0 if blocked else 1)
    client.close()


def test_real_sdk_west_negative_control_never_reaches_send(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-secret")
    transport = reader.RegionalTransport()
    client = reader.make_client("west", transport)

    def send(request):
        pytest.fail("West request reached the network")

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    with pytest.raises(reader.ReadbackGuard, match="before HTTP"):
        client.get_object(Bucket=reader.BUCKET, Key=reader.PARENT_KEY)
    assert (transport.allowed, transport.blocked) == (0, 1)
    client.close()


@pytest.mark.parametrize("mode", ["preflight", "full"])
def test_complete_worker_pins_all_versions_and_publishes_only_verified_auxiliary_proofs(
    monkeypatch, tmp_path, capsys, mode
):
    names = [f"report-{i:02d}.json" for i in range(12)]
    payload = b"sample"
    retained = ("\n".join(names) + "\n").encode()
    select = reader.selection
    monkeypatch.setattr(
        reader,
        "selection",
        lambda body: select(body, hashlib.sha256(retained).hexdigest(), len(names)),
    )
    monkeypatch.setenv("READBACK_MODE", mode)
    monkeypatch.setenv("READBACK_POD_UID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("READBACK_OUTPUT", str(tmp_path))
    stored, reads = {}, []

    def make_client(region, transport, publication_keys=None):
        class Client:
            def close(self):
                pass

            def get_bucket_versioning(self, **kwargs):
                return {"Status": "Enabled"}

            def list_object_versions(self, **kwargs):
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
                transport.gate(
                    SimpleNamespace(url=f"https://s3-{region}.nrp-nautilus.io/ihv-cenic/key")
                )
                key = kwargs["Key"]
                reads.append(kwargs)
                if key == reader.PARENT_KEY:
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
                assert kwargs["Key"] in publication_keys
                stored[kwargs["Key"]] = kwargs["Body"]
                if kwargs["Key"].endswith("completion.json"):
                    assert len(stored) == 3
                    assert json.loads(kwargs["Body"])["proofReadbackPassed"] is True
                return {"VersionId": "proof-version"}

        return Client()

    monkeypatch.setattr(reader, "make_client", make_client)
    monkeypatch.setattr(reader.time, "monotonic", lambda: 0)
    reader.main()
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


def test_standalone_payload_needs_no_repository_files(tmp_path):
    """Run the actual standalone file with installed SDK imports and reject bad mode first."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    result = subprocess.run(
        [sys.executable, "-I", str(Path(reader.__file__).resolve())],
        cwd=tmp_path,
        env={**os.environ, "READBACK_MODE": "unknown"},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert "ReadbackGuard: Unknown readback mode" in result.stderr
    assert result.stdout == ""


def test_readback_job_preserves_credential_references_and_streaming_resource_bounds():
    """Require the standalone payload, deadlines, credentials and claim-free execution."""
    from pathlib import Path
    import yaml

    path = (
        Path(__file__).resolve().parents[1]
        / "storage/k8s/regional-s3-report-readback.job.yaml"
    )
    job = yaml.safe_load(path.read_text())
    assert job["spec"]["backoffLimit"] == 0
    assert job["spec"]["activeDeadlineSeconds"] == 10800
    spec = job["spec"]["template"]["spec"]
    assert spec["automountServiceAccountToken"] is False
    assert spec["restartPolicy"] == "Never"
    assert not any("persistentVolumeClaim" in volume for volume in spec["volumes"])
    worker = spec["containers"][0]
    assert worker["command"] == ["python3", "/readback/report_readback.py"]
    assert worker["image"].endswith(
        "@sha256:365bd42df3993370411aa8dc6cc5266f13274da9403a598f9f0e333a161a445e"
    )
    env = {item["name"]: item for item in worker["env"]}
    assert env["READBACK_MODE"]["value"] == "resumable"
    for key in ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]:
        assert env[key]["valueFrom"]["secretKeyRef"] == {"name": "s3-credentials", "key": key}
    assert env["READBACK_POD_UID"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    assert (
        worker["resources"]["requests"]
        == worker["resources"]["limits"]
        == {"cpu": "1", "memory": "2Gi", "ephemeral-storage": "512Mi"}
    )
    assert worker["securityContext"]["readOnlyRootFilesystem"] is True


def test_failure_stops_a_running_stream_before_executor_shutdown(monkeypatch, tmp_path):
    """Stop a concurrent large stream before executor shutdown after a read failure."""
    import threading

    started, stopped = threading.Event(), threading.Event()

    def read(client, item, check, throttle):
        if item["name"] == "fail":
            assert started.wait(1)
            raise reader.ReadbackGuard("failed report")
        started.set()
        assert stopped.wait(1), "Executor waited for the stream before requesting its stop"
        raise reader.ReadbackGuard("stopped stream")

    monkeypatch.setattr(reader, "read_version", read)
    with pytest.raises(reader.ReadbackGuard, match="failed report"):
        reader.read_current_set(
            None,
            ["fail", "stream"],
            {name: row(name) for name in ["fail", "stream"]},
            tmp_path / "proof",
            lambda: None,
            lambda _: None,
            stopped.set,
        )
    assert stopped.is_set()


class CheckpointStore:
    """Keep immutable fake object versions while exercising the real checkpoint owner."""

    def __init__(self):
        self.objects = {}
        self.calls = []
        self.wrong_readback = False

    def put_object(self, **request):
        assert request["ACL"] == "private"
        version_id = str(len(self.objects) + 1)
        self.objects[(request["Key"], version_id)] = request["Body"]
        return {"VersionId": version_id}

    def get_object(self, **request):
        self.calls.append(request)
        data = self.objects[(request["Key"], request["VersionId"])]
        return {
            "VersionId": "wrong" if self.wrong_readback else request["VersionId"],
            "ContentLength": len(data),
            "Body": BytesIO(data),
        }


def checkpoint_fixture(tmp_path):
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
    session = reader.ReadbackCheckpoint(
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
        ref["bytes"] = reader.MAX_PROOF_BYTES + 1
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
    with pytest.raises(reader.ReadbackGuard):
        session.load(token, names)


def test_failed_checkpoint_publication_never_qualifies_a_resume_token(tmp_path):
    """Keep failed exact-version publication outside qualified resume evidence."""
    store, names, session, proof, _ = checkpoint_fixture(tmp_path)
    store.wrong_readback = True
    proof.write_text("")
    with pytest.raises(reader.ReadbackGuard, match="identity"):
        session.save(proof, names)
    assert session.publication_failed


def test_gzip_proof_inflation_has_an_independent_bound(monkeypatch):
    """Reject inflated proof bytes beyond the independent memory bound."""
    monkeypatch.setattr(reader, "MAX_INFLATED_BYTES", 8)
    with pytest.raises(reader.ReadbackGuard, match="Inflated"):
        reader.ReadbackCheckpoint._inflate(gzip.compress(b"x" * 9))


@pytest.mark.parametrize("failure_stage", ["current", "historical"])
def test_resumable_worker_retains_failure_progress_and_skips_only_verified_reads(
    monkeypatch, tmp_path, capsys, failure_stage
):
    """Retain an interrupted worker and resume only its unverified exact versions."""
    names = [f"report-{i:02d}.json" for i in range(14)]
    retained = ("\n".join(names) + "\n").encode()
    select = reader.selection
    monkeypatch.setattr(
        reader,
        "selection",
        lambda body: select(body, hashlib.sha256(retained).hexdigest(), len(names)),
    )
    monkeypatch.setenv("READBACK_MODE", "resumable")
    monkeypatch.setenv("READBACK_POD_UID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("READBACK_OUTPUT", str(tmp_path / "first"))
    monkeypatch.delenv("READBACK_RESUME", raising=False)
    store, current_reads, older_reads, inventories = CheckpointStore(), [], [], []
    failing = [True]

    def make_client(region, transport, publication_keys=None):
        class Client:
            def close(self):
                pass

            def get_bucket_versioning(self, **_):
                return {"Status": "Enabled"}

            def list_object_versions(self, **_):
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
                transport.gate(
                    SimpleNamespace(url=f"https://s3-{region}.nrp-nautilus.io/ihv-cenic/key")
                )
                if request["Key"] == reader.PARENT_KEY:
                    return {"Body": BytesIO(retained), "ContentLength": len(retained)}
                if request["Key"].startswith(reader.CHECKPOINT_PREFIX):
                    return store.get_object(**request)
                name = request["Key"].removeprefix(reader.REPORT_PREFIX)
                (current_reads if request["VersionId"] == "current" else older_reads).append(
                    name
                )
                target = names[-1] if failure_stage == "current" else names[1]
                target_version = "current" if failure_stage == "current" else "older"
                if failing[0] and name == target and request["VersionId"] == target_version:
                    raise ConnectionError("Interrupted exact-version stream")
                return {
                    "VersionId": request["VersionId"],
                    "ETag": row()["etag"],
                    "ContentLength": 6,
                    "Body": BytesIO(b"sample"),
                }

            def put_object(self, **request):
                assert request["Key"] in publication_keys
                return store.put_object(**request)

        return Client()

    monkeypatch.setattr(reader, "make_client", make_client)
    with pytest.raises(ConnectionError, match="Interrupted"):
        reader.main()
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
    reader.main()
    result = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert result["complete"] and result["reportsRead"] == len(names)
    assert result["bytesRead"] == 6 * len(names)
    assert set(current_reads) == set(names) - resumed_names
    assert result["resumedReports"] == len(resumed_names)
    assert len(inventories) == 1
    assert set(older_reads) == set(reader._older_sample(frozen["older"])) - prior_older
    assert result["blockedWestRequests"] == 1 and result["wholeMigrationComplete"] is False


def test_small_reports_use_bounded_parallel_reads(tmp_path):
    """Keep sixteen slow requests in flight while retaining all complete body proofs."""
    import threading

    names = [f"small-{i}.json" for i in range(32)]
    current = {name: row(name) for name in names}
    barrier = threading.Barrier(16, timeout=2)
    lock = threading.Lock()
    active = peak = 0

    def get_object(**kwargs):
        nonlocal active, peak
        name = kwargs["Key"].removeprefix(reader.REPORT_PREFIX)
        assert kwargs["VersionId"] == current[name]["versionId"]
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            barrier.wait()
            return {
                "VersionId": "current",
                "ContentLength": 6,
                "ETag": current[name]["etag"],
                "Body": BytesIO(b"sample"),
            }
        finally:
            with lock:
                active -= 1

    proof = tmp_path / "proof.jsonl"
    total = reader.read_current_set(
        SimpleNamespace(get_object=get_object),
        names,
        current,
        proof,
        lambda: None,
        lambda _size: None,
        lambda: None,
    )
    retained = [json.loads(line) for line in proof.read_text().splitlines()]
    assert total == 32 * 6 and peak == 16
    assert {r["name"] for r in retained} == set(names)
    assert all(r["sha256"] == hashlib.sha256(b"sample").hexdigest() for r in retained)


@pytest.mark.parametrize("fault", ["request", "partial-body"])
def test_small_transport_fault_retries_without_hashing_partial_bytes(fault):
    """A short exact version uses bounded retries and discards an interrupted prefix."""
    calls = []

    class BrokenBody(BytesIO):
        def read(self, size=-1):
            if self.tell():
                raise ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout")
            return super().read(3)

    def get_object(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1 and fault == "request":
            raise ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout")
        return {
            "VersionId": "current",
            "ContentLength": 6,
            "ETag": row()["etag"],
            "Body": BrokenBody(b"sample") if len(calls) == 1 else BytesIO(b"sample"),
        }

    result = reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == 2
    assert result["bytes"] == 6 and result["sha256"] == hashlib.sha256(b"sample").hexdigest()


def test_small_transport_fault_has_a_fixed_retry_bound():
    calls = []

    def get_object(**kwargs):
        calls.append(kwargs)
        raise ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout")

    with pytest.raises(ReadTimeoutError):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == 3
