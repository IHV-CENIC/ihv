"""Protect Central redirect retries, real SDK interception, and command installation."""

from io import BytesIO
from types import SimpleNamespace

import boto3
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError
import pytest

from storage.recovery.protection import cvat_cloud_copy as cloud

from tests.support.cvat_cloud_copy_test_support import (
    anonymous_denied as anonymous_denied,
)


@pytest.mark.parametrize(
    "change",
    [
        {"status": 403},
        {"status": 500},
        {"operation": "PutObject"},
        {"operation": "DeleteObject"},
        {"method": "PUT"},
        {"url": "https://s3-east.nrp-nautilus.io/ihv-cenic?versioning"},
        {"url": "https://s3-west.nrp-nautilus.io/ihv-cenic?versioning"},
        {"url": "http://s3-central.nrp-nautilus.io/ihv-cenic?versioning"},
        {"url": "https://s3-central.nrp-nautilus.io:444/ihv-cenic?versioning"},
        {"url": "https://name@s3-central.nrp-nautilus.io/ihv-cenic?versioning"},
        {"location": "https://other.example/ihv-cenic?versioning"},
        {"location": "https://s3-central.nrp-nautilus.io/ihv-cenic/other"},
        {"location": None},
    ],
)
def test_central_retry_rejects_other_failures_and_targets(change):
    """A retry must retain the exact secure Central read and its finite budget."""
    url = "https://s3-central.nrp-nautilus.io/ihv-cenic?versioning"
    values = {
        "status": 302,
        "attempt": 1,
        "operation": "GetBucketVersioning",
        "method": "GET",
        "url": url,
        "location": url,
        **change,
    }
    assert (
        cloud._central_read_retry(
            (
                SimpleNamespace(
                    status_code=values["status"], headers={"location": values["location"]}
                ),
                {},
            ),
            values["attempt"],
            SimpleNamespace(name=values["operation"]),
            {"url": values["url"], "method": values["method"]},
        )
        is None
    )


def test_central_retry_ignores_transport_exceptions():
    """Leave transport exceptions outside the Central redirect retry policy."""
    assert cloud._central_read_retry(None, 1, SimpleNamespace(), {}) is None


@pytest.mark.parametrize("statuses", [[302, 302, 200], [302, 302, 302]])
@pytest.mark.parametrize(
    "operation",
    [
        "get_bucket_versioning",
        "head_object",
        "get_object",
        "get_object_acl",
        "list_object_versions",
    ],
)
def test_actual_sdk_retries_same_central_read_then_stops(monkeypatch, statuses, operation):
    """The installed SDK must retry the same URL twice, then succeed or fail."""
    requests, delays = [], []
    client = boto3.client(
        "s3",
        endpoint_url="https://s3-central.nrp-nautilus.io",
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        config=Config(retries={"total_max_attempts": 1}, s3={"addressing_style": "path"}),
    )
    client.meta.events.register_first("needs-retry.s3", cloud._central_read_retry)

    class Raw:
        """Expose captured response bytes through the SDK raw-body interface."""

        def __init__(self, data):
            """Wrap captured response bytes in a local body stream."""
            self.body = BytesIO(data)

        def stream(self):
            """Yield the complete captured response body once."""
            yield self.body.read()

        def read(self, amount=None):
            """Read captured bytes with the requested size bound."""
            return self.body.read(amount)

        def close(self):
            """Close the captured body stream."""
            self.body.close()

    def send(request):
        """Return the next captured redirect or successful XML response."""
        requests.append((request.method, request.url))
        status = statuses[len(requests) - 1]
        xml = (
            b"<VersioningConfiguration>"
            + b"<Status>Enabled</Status>"
            + b"</VersioningConfiguration>"
        )
        if operation == "list_object_versions":
            xml = b"<ListVersionsResult><IsTruncated>false</IsTruncated></ListVersionsResult>"
        data = b"" if status == 302 else xml
        headers = {"content-length": str(len(data))}
        if status == 302:
            headers["location"] = request.url
        return AWSResponse(request.url, status, headers, Raw(data))

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    monkeypatch.setattr("botocore.endpoint.time", SimpleNamespace(sleep=delays.append))
    try:
        arguments = {"Bucket": cloud.BUCKET}
        if operation == "list_object_versions":
            arguments.update(
                Prefix="reports/", KeyMarker="last key", VersionIdMarker="last-version"
            )
        elif operation != "get_bucket_versioning":
            arguments.update(
                Key="_backups/cvat_cloud/v1/objects/hash", VersionId="retained-v1"
            )
        if statuses[-1] == 200:
            result = getattr(client, operation)(**arguments)
            assert result["ResponseMetadata"]["HTTPStatusCode"] == 200
            if "Body" in result:
                result["Body"].close()
        else:
            with pytest.raises(ClientError) as failure:
                getattr(client, operation)(**arguments)
            assert failure.value.response["Error"]["Code"] == "302"
        assert len(requests) == 3 and len(set(requests)) == 1
        assert requests[0][0] == ("HEAD" if operation == "head_object" else "GET")
        assert requests[0][1].startswith("https://s3-central.nrp-nautilus.io/ihv-cenic")
        if operation == "list_object_versions":
            assert "key-marker=last%20key" in requests[0][1]
            assert "version-id-marker=last-version" in requests[0][1]
            if statuses[-1] == 200:
                assert result["IsTruncated"] is False
        elif operation != "get_bucket_versioning":
            assert "versionId=retained-v1" in requests[0][1]
        assert delays == [0.25, 0.5]
    finally:
        client.close()


@pytest.mark.parametrize("region", ["central", "east"])
def test_cli_installs_redirect_retry_only_on_central_destination(
    monkeypatch, tmp_path, region
):
    """The CLI must leave West and East policies unchanged."""
    clients = []

    class Client:
        """Record SDK retry-hook registrations for one selected endpoint."""

        def __init__(self, endpoint):
            """Store the endpoint and capture event registrations locally."""
            self.registrations = []
            self.meta = SimpleNamespace(
                endpoint_url=endpoint,
                events=SimpleNamespace(
                    register_first=lambda *args, **kwargs: self.registrations.append(
                        (args, kwargs)
                    )
                ),
            )

        def close(self):
            """Close the fake without changing its event registrations."""
            pass

    def create(_service, endpoint_url, config):
        """Build an endpoint-specific fake and retain its registrations."""
        client = Client(endpoint_url)
        clients.append(client)
        return client

    inventory, receipt = tmp_path / "inventory.json", tmp_path / "receipt.json"
    inventory.write_text("[]")
    monkeypatch.setattr(boto3, "client", create)
    monkeypatch.setattr(cloud, "copy_inventory", lambda *args: {"objects": [], "bytes": 0})
    monkeypatch.setattr("sys.argv", ["copy", str(inventory), region, str(receipt)])
    cloud.main()
    assert clients[0].registrations == []
    expected = [
        (("needs-retry.s3", cloud._central_read_retry), {"unique_id": "cvat-central-read-302"})
    ]
    assert clients[1].registrations == (expected if region == "central" else [])
