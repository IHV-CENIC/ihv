"""Protect bounded reconciliation of uncertain cloud object and receipt writes."""

from io import BytesIO
import urllib.request

from botocore.exceptions import ClientError
import pytest

from storage.recovery.protection import cvat_cloud_copy as cloud

from tests.support.cvat_cloud_copy_test_support import (
    CONTENT,
    ROW,
    Store,
    anonymous_denied as anonymous_denied,
    stores,
)


class UncertainStore(Store):
    """Consume a PUT body, optionally commit it, then lose its response."""

    def __init__(self, *, commit=True, failures=1, code="302", operation="PutObject"):
        """Configure response loss, commit behavior, and Central store counters."""
        super().__init__("s3-central.nrp-nautilus.io")
        self.commit = commit
        self.failures = failures
        self.code = code
        self.operation = operation
        self.attempts = {}
        self.bodies = []
        self.heads = 0

    def head_object(self, **request):
        """Count metadata checks before normal stored-version lookup."""
        self.heads += 1
        return super().head_object(**request)

    def put_object(self, **request):
        """Consume the body, optionally commit, and inject response loss."""
        key, body = request["Key"], request["Body"]
        self.puts.append(request)
        data = body if isinstance(body, bytes) else body.read()
        self.bodies.append(data)
        self.attempts[key] = self.attempts.get(key, 0) + 1
        if self.attempts[key] <= self.failures:
            if self.commit:
                self.objects[key, "committed-v1"] = data
            raise ClientError(
                {
                    "Error": {"Code": self.code},
                    "ResponseMetadata": {"HTTPStatusCode": int(self.code)},
                },
                self.operation,
            )
        self.objects[key, "returned-v1"] = data
        return {"VersionId": "returned-v1"}


def test_lost_object_and_receipt_responses_are_fully_reconciled(monkeypatch):
    """A committed body needs full proof rather than a second PUT."""
    delays = []
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    source, _ = stores()
    destination = UncertainStore()
    result = cloud.copy_inventory(source, destination, [ROW], "central")
    assert len(destination.puts) == 2
    assert result["objects"][0]["destinationVersionId"] == "committed-v1"
    assert result["receiptVersionId"] == "committed-v1"
    assert destination.bodies[0] == CONTENT
    assert destination.reads[-1]["Key"] == result["receiptKey"]
    assert all(request["VersionId"] == "committed-v1" for request in destination.reads)
    assert source.puts == []
    assert all(request["ACL"] == "private" for request in destination.puts)
    assert all(request["IfNoneMatch"] == "*" for request in destination.puts)


@pytest.mark.parametrize("streaming", [False, True])
def test_uncertain_absent_object_retries_same_complete_body(monkeypatch, streaming):
    """Every new PUT must rewind its verified body after a consumed failed request."""
    delays = []
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    destination = UncertainStore(commit=False, failures=2)
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    body = BytesIO(CONTENT) if streaming else CONTENT
    assert (
        cloud._publish_private(destination, key, body, len(CONTENT), ROW["sha256"])
        == "returned-v1"
    )
    assert destination.bodies == [CONTENT] * 3
    assert destination.heads == 3
    assert delays == [0.25, 0.5]
    assert len(destination.reads) == 1


def test_persistent_uncertain_absence_stops_after_three_put_calls(monkeypatch):
    """The final HEAD may reconcile a commit, but it cannot start a fourth PUT."""
    delays = []
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    source, _ = stores()
    destination = UncertainStore(commit=False, failures=100)
    with pytest.raises(ClientError) as failure:
        cloud.copy_inventory(source, destination, [ROW], "central")
    assert failure.value.operation_name == "PutObject"
    assert destination.bodies == [CONTENT] * 3
    assert destination.heads == 4
    assert delays == [0.25, 0.5]
    assert not any("/receipts/" in request["Key"] for request in destination.puts)


def test_final_metadata_check_can_qualify_the_third_unconfirmed_put(monkeypatch):
    """A final committed version needs full proof without a fourth write."""
    monkeypatch.setattr(cloud.time, "sleep", lambda _: None)

    class FinalCommitStore(UncertainStore):
        """Commit the third injected failure for final metadata qualification."""

        def put_object(self, **request):
            """Enable the third write commit before applying its configured failure."""
            self.commit = self.attempts.get(request["Key"], 0) == 2
            return super().put_object(**request)

    destination = FinalCommitStore(failures=100)
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    version = cloud._publish_private(
        destination, key, BytesIO(CONTENT), len(CONTENT), ROW["sha256"]
    )
    assert version == "committed-v1"
    assert destination.bodies == [CONTENT] * 3
    assert destination.heads == 4
    assert destination.reads == [{"Bucket": cloud.BUCKET, "Key": key, "VersionId": version}]


@pytest.mark.parametrize(
    "code,operation", [("403", "PutObject"), ("500", "PutObject"), ("302", "HeadBucket")]
)
def test_other_write_failures_are_not_reconciled(monkeypatch, code, operation):
    """Propagate other write failures without uncertain-result reconciliation."""
    destination = UncertainStore(commit=False, code=code, operation=operation)
    monkeypatch.setattr(
        cloud.time, "sleep", lambda _: pytest.fail("Unexpected application retry")
    )
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    with pytest.raises(ClientError):
        cloud._publish_private(destination, key, CONTENT, len(CONTENT), ROW["sha256"])
    assert len(destination.puts) == 1 and destination.heads == 1


def test_uncertain_write_in_another_region_keeps_existing_failure(monkeypatch):
    """Preserve the original write failure outside the qualified reconciliation region."""
    destination = UncertainStore(commit=False)
    destination.meta.endpoint_url = "https://s3-east.nrp-nautilus.io"
    monkeypatch.setattr(
        cloud.time, "sleep", lambda _: pytest.fail("Unexpected application retry")
    )
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    with pytest.raises(ClientError):
        cloud._publish_private(destination, key, CONTENT, len(CONTENT), ROW["sha256"])
    assert len(destination.puts) == 1 and destination.heads == 1


@pytest.mark.parametrize(
    "fault", ["corrupt", "public", "unversioned", "wrong-version", "anonymous"]
)
def test_uncertain_committed_object_still_requires_full_private_proof(monkeypatch, fault):
    """Reject an uncertain committed object when its complete private proof fails."""
    destination = UncertainStore()
    monkeypatch.setattr(cloud.time, "sleep", lambda _: None)
    if fault == "corrupt":
        destination.corrupt = True
    elif fault == "public":
        destination.public = True
    elif fault == "unversioned":
        monkeypatch.setattr(
            destination,
            "head_object",
            lambda **_: {"VersionId": "null"} if destination.puts else None,
        )
    elif fault == "wrong-version":
        original = destination.get_object
        monkeypatch.setattr(
            destination,
            "get_object",
            lambda **args: {**original(**args), "VersionId": "wrong"},
        )
    else:
        monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: BytesIO())
    source, _ = stores()
    with pytest.raises(ValueError):
        cloud.copy_inventory(source, destination, [ROW], "central")
    assert len(destination.puts) == 1
    assert not any("/receipts/" in request["Key"] for request in destination.puts)


def test_publication_rejects_non_content_addressed_key():
    """Reject a publication key that does not bind the payload content."""
    destination = UncertainStore()
    with pytest.raises(ValueError, match="content-addressed"):
        cloud._publish_private(
            destination, "_cvat/production", CONTENT, len(CONTENT), ROW["sha256"]
        )
    assert destination.puts == [] and destination.heads == 0
