"""Falsify full report coverage, returned-version binding and West transport rejection."""

from datetime import datetime, timezone
from io import BytesIO
import gzip
import hashlib
import json
from types import SimpleNamespace

import pytest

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
    assert env["READBACK_MODE"]["value"] == "full"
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
