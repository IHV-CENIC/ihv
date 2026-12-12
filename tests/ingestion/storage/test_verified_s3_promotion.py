"""Exercise pinned publication, interrupted multipart resume and destination conflicts."""

from hashlib import sha256
from contextlib import nullcontext
from io import BytesIO

from botocore.exceptions import ClientError
import pytest

from ingestion.storage.verified_s3_promotion import promote_verified_object


class S3:
    def __init__(self):
        self.source = b"verified source bytes across parts"
        self.destination = None
        self.metadata = {}
        self.parts = {}
        self.copies = []
        self.fail_part = None
        self.lose_completion = False

    def head_object(self, **args):
        if args["Key"] == "input":
            assert args.get("IfMatch") == '"source"'
            return {"ETag": '"source"', "ContentLength": len(self.source)}
        if self.destination is None:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {
            "ETag": '"destination"',
            "ContentLength": len(self.destination),
            "Metadata": self.metadata,
        }

    def create_multipart_upload(self, **args):
        self.metadata = args["Metadata"]
        return {"UploadId": "owned-upload"}

    def upload_part_copy(self, **args):
        assert args["CopySourceIfMatch"] == '"source"'
        number = args["PartNumber"]
        self.copies.append(number)
        if number == self.fail_part:
            self.fail_part = None
            raise TimeoutError("temporary part timeout")
        start, end = map(int, args["CopySourceRange"].removeprefix("bytes=").split("-"))
        self.parts[number] = self.source[start : end + 1]
        return {"CopyPartResult": {"ETag": str(number)}}

    def complete_multipart_upload(self, **args):
        assert args["IfNoneMatch"] == "*"
        self.destination = b"".join(
            self.parts[p["PartNumber"]] for p in args["MultipartUpload"]["Parts"]
        )
        if self.lose_completion:
            self.lose_completion = False
            raise TimeoutError("response lost after completion")
        return {"ETag": '"destination"'}

    def get_object(self, **args):
        data = self.source if args["Key"] == "input" else self.destination
        assert args["IfMatch"] == ('"source"' if args["Key"] == "input" else '"destination"')
        start, end = map(int, args["Range"].removeprefix("bytes=").split("-"))
        return {"Body": BytesIO(data[start : end + 1])}


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr("ingestion.storage.verified_s3_promotion._PART_SIZE", 8)
    monkeypatch.setattr(
        "ingestion.storage.verified_s3_promotion._promotion_lease", lambda *args: nullcontext()
    )
    client = S3()
    source = {
        "uri": "s3://bucket/input",
        "etag": '"source"',
        "bytes": len(client.source),
        "sha256": sha256(client.source).hexdigest(),
    }
    return client, source, {}, []


def run(setup):
    client, source, state, saved = setup
    return promote_verified_object(
        client,
        source,
        "s3://bucket/IHV/PUBLISHED/area/cog.tif",
        state,
        lambda: saved.append(dict(state)),
    )


def test_promotes_and_adopts_only_its_verified_destination(setup):
    """Promotes and adopts only its verified destination."""
    client, source, state, saved = setup
    result = run(setup)
    calls = len(client.copies)
    assert client.destination == client.source and saved and result["sample_verified"]
    assert run(setup) == result and len(client.copies) == calls


def test_resumes_only_unfinished_parts(setup):
    """Resumes only unfinished parts."""
    client, source, state, saved = setup
    client.fail_part = 2
    with pytest.raises(TimeoutError):
        run(setup)
    assert state["parts"][0]["PartNumber"] == 1
    run(setup)
    assert client.copies.count(1) == 1 and client.copies.count(2) == 2
    assert client.destination == client.source


def test_reconciles_a_lost_complete_response(setup):
    """Reconciles a lost complete response."""
    client, source, state, saved = setup
    client.lose_completion = True
    with pytest.raises(TimeoutError):
        run(setup)
    calls = len(client.copies)
    assert run(setup)["sample_verified"] and len(client.copies) == calls


def test_refuses_unrelated_same_size_destination(setup):
    """Refuses unrelated same size destination."""
    client, source, state, saved = setup
    client.destination = b"X" * len(client.source)
    with pytest.raises(FileExistsError):
        run(setup)
    assert not client.copies


def test_changed_source_fails_before_writes(setup):
    """Changed source fails before writes."""
    client, source, state, saved = setup
    source["bytes"] += 1
    with pytest.raises(ValueError):
        run(setup)
    assert not client.copies and client.destination is None


def test_refuses_changed_input_for_an_existing_checkpoint(setup):
    """Refuses changed input for an existing checkpoint."""
    client, source, state, saved = setup
    client.fail_part = 2
    with pytest.raises(TimeoutError):
        run(setup)
    source["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        run(setup)


def test_corrupt_promotion_is_not_accepted(setup):
    """Corrupt promotion is not accepted."""
    client, source, state, saved = setup
    run(setup)
    client.destination = b"X" * len(client.source)
    with pytest.raises(ValueError):
        run(setup)


def test_rejects_nonpublication_destination(setup):
    """Rejects nonpublication destination."""
    client, source, state, saved = setup
    with pytest.raises(ValueError):
        promote_verified_object(
            client, source, "s3://bucket/IHV/SORTED/input", state, lambda: None
        )
    assert not client.copies


def test_expired_upload_is_reconciled_before_a_new_copy(setup, monkeypatch):
    """A missing multipart upload retains a safe later retry instead of a stale ID."""
    client, source, state, saved = setup

    def expired(**args):
        raise ClientError({"Error": {"Code": "NoSuchUpload"}}, "UploadPartCopy")

    monkeypatch.setattr(client, "upload_part_copy", expired)
    with pytest.raises(TimeoutError):
        run(setup)
    assert "upload_id" not in state and "parts" not in state and saved


def test_copy_budget_yields_with_completed_parts_preserved(setup, monkeypatch):
    """Long promotion yields to other areas and resumes without copying the first part."""
    client, source, state, saved = setup
    with monkeypatch.context() as patch:
        values = iter([0, 0, 121])
        patch.setattr(
            "ingestion.storage.verified_s3_promotion.time.monotonic", lambda: next(values)
        )
        with pytest.raises(TimeoutError):
            run(setup)
    assert len(state["parts"]) == 1
    run(setup)
    assert client.copies.count(1) == 1 and client.destination == client.source
