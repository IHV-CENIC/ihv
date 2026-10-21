"""Protect readback selection, transport guards, inventory, and standalone delivery."""

import hashlib
from types import SimpleNamespace

import pytest

from storage.recovery import report_readback as reader

from tests.report_readback_test_support import (
    version,
)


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
    """Block other regions and insecure URL variants before an HTTP request."""
    transport = reader.RegionalTransport()
    with pytest.raises(reader.ReadbackGuard, match="before HTTP"):
        transport.gate(SimpleNamespace(url=target))
    assert (transport.allowed, transport.blocked) == (0, 1)


def test_transport_accepts_only_verified_east():
    """Accept the exact verified East endpoint and count the permitted request."""
    transport = reader.RegionalTransport()
    transport.gate(SimpleNamespace(url="https://s3-east.nrp-nautilus.io/ihv-cenic/key"))
    assert (transport.allowed, transport.blocked) == (1, 0)


@pytest.mark.parametrize(
    "body, count", [(b"a\na\n", 2), (b"a\n", 2), (b"a", 1), (b"\n", 1), (b"a\0\n", 1)]
)
def test_selection_rejects_wrong_count_duplicates_and_incomplete_names(body, count):
    """Reject incorrect counts, duplicate names, and incomplete selection bytes."""
    with pytest.raises(reader.ReadbackGuard):
        reader.selection(body, hashlib.sha256(body).hexdigest(), count)


def test_selection_preserves_raw_spaces_and_comment_names():
    """Preserve literal spaces and comment-like names while enforcing the selection hash."""
    body = b" leading space\n#comment.json\n"
    assert reader.selection(body, hashlib.sha256(body).hexdigest(), 2) == [
        " leading space",
        "#comment.json",
    ]
    with pytest.raises(reader.ReadbackGuard, match="hash"):
        reader.selection(body, "0" * 64, 2)


@pytest.mark.parametrize("kind", ["missing", "duplicate", "deleted", "null", "pagination"])
def test_inventory_rejects_unrecoverable_selected_names(kind):
    """Reject selected names that cannot resolve to recoverable current versions."""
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
    """Retain every selected current and historical version in inventory order."""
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
    """Reject unowned SDK writes before any request reaches the transport."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-secret")
    transport = reader.RegionalTransport()
    client = reader.make_client(
        "east",
        transport,
        publication_keys={"_backups/proof/owned.json"} if publisher else None,
    )

    class SendProbe(Exception):
        """Identify the test sender without issuing an HTTP request."""

        pass

    def send(request):
        """Stop at the replaced sender when the transport permits a request."""
        raise SendProbe("Network send replaced by the test")

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    with pytest.raises(reader.ReadbackGuard if blocked else SendProbe):
        client.put_object(Bucket=reader.BUCKET, Key=key, Body=b"proof", ACL="private")
    assert transport.allowed == (0 if blocked else 1)
    client.close()


def test_real_sdk_west_negative_control_never_reaches_send(monkeypatch):
    """Block the real SDK West control before its HTTP sender runs."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-secret")
    transport = reader.RegionalTransport()
    client = reader.make_client("west", transport)

    def send(request):
        """Fail if the West control reaches an HTTP sender."""
        pytest.fail("West request reached the network")

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    with pytest.raises(reader.ReadbackGuard, match="before HTTP"):
        client.get_object(Bucket=reader.BUCKET, Key=reader.PARENT_KEY)
    assert (transport.allowed, transport.blocked) == (0, 1)
    client.close()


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
