"""Protect private exact-version copies, receipts, and encrypted bundle publication."""

import hashlib
from io import BytesIO
import json
import socket
from types import SimpleNamespace
import urllib.error
import urllib.request

import pytest

from storage.recovery.protection import anonymous_denial
from storage.recovery.protection import cvat_cloud_copy as cloud

from tests.support.cvat_cloud_copy_test_support import (
    CONTENT,
    ROW,
    anonymous_denied as anonymous_denied,
    stores,
)


@pytest.mark.parametrize("status", [200, 404])
def test_acl_alone_cannot_accept_anonymous_access(monkeypatch, status):
    """Reject anonymous success and missing-object replies despite private ACL evidence."""
    source, destination = stores()

    def answer(request, timeout):
        """Simulate anonymous success or absence despite private ACL evidence."""
        if status == 404:
            raise urllib.error.HTTPError(request.full_url, 404, "missing", {}, BytesIO())
        return BytesIO()

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    with pytest.raises(ValueError, match="anonymous"):
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert not any("/receipts/" in p["Key"] for p in destination.puts)


def test_private_version_cannot_hide_a_public_live_key(monkeypatch):
    """A live read and a version read can have different policy permissions."""
    source, destination = stores()

    def answer(request, timeout):
        """Deny versioned reads while permitting anonymous live-key access."""
        if "versionId=" in request.full_url:
            raise urllib.error.HTTPError(request.full_url, 403, "denied", {}, BytesIO())
        return BytesIO()

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    with pytest.raises(ValueError, match="anonymous"):
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert not any("/receipts/" in p["Key"] for p in destination.puts)


@pytest.mark.parametrize("exact_version", [False, True])
def test_temporary_dns_error_retries_the_same_privacy_check(monkeypatch, exact_version):
    """Require anonymous denial after a temporary failure for either object URL."""
    source, destination = stores()
    object_urls = []

    def answer(request, timeout):
        """Fail once for the chosen object URL, then deny anonymous use."""
        url = request.full_url
        if "/objects/" in url:
            first_request = url not in object_urls
            object_urls.append(url)
            if first_request and ("versionId=" in url) == exact_version:
                raise urllib.error.URLError(socket.gaierror(socket.EAI_AGAIN, "Try again"))
        raise urllib.error.HTTPError(url, 403, "denied", {}, BytesIO())

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    monkeypatch.setattr(anonymous_denial.time, "sleep", lambda seconds: None)
    receipt = cloud.copy_inventory(source, destination, [ROW], "east")
    assert "/receipts/" in receipt["receiptKey"]
    assert len(object_urls) == 3
    retry = 1 if exact_version else 0
    assert object_urls[retry] == object_urls[retry + 1]


@pytest.mark.parametrize(
    ("code", "requests"),
    [(socket.EAI_AGAIN, anonymous_denial.ATTEMPTS), (socket.EAI_NONAME, 1)],
)
def test_dns_failure_without_anonymous_denial_blocks_receipt(monkeypatch, code, requests):
    """Bound temporary retries and fail immediately for a permanent DNS error."""
    source, destination = stores()
    tested_urls = []

    def answer(request, timeout):
        """Fail every anonymous request before a response is available."""
        tested_urls.append(request.full_url)
        raise urllib.error.URLError(socket.gaierror(code, "DNS failure"))

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    monkeypatch.setattr(anonymous_denial.time, "sleep", lambda seconds: None)
    with pytest.raises(urllib.error.URLError) as failure:
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert failure.value.reason.errno == code
    assert len(tested_urls) == requests
    assert len(set(tested_urls)) == 1
    assert not any("/receipts/" in put["Key"] for put in destination.puts)


def test_copy_logs_progress_after_each_64_objects_and_the_last(capsys):
    """A stopped copy shows in its log how many objects and bytes it finished."""
    rows, objects = [], {}
    for index in range(130):
        content = f"frame {index}".encode()
        row = {
            "key": f"_cvat/task/frame-{index}.png",
            "versionId": "source-v1",
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        rows.append(row)
        objects[row["key"], "source-v1"] = content
    source, destination = stores()
    source.objects = objects

    cloud.copy_inventory(source, destination, rows, "east")

    lines = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    progress = [line for line in lines if line.get("event") == "progress"]
    assert [(line["objects"], line["of"], line["stage"]) for line in progress] == [
        (64, 130, "copy"),
        (128, 130, "copy"),
        (130, 130, "copy"),
    ]
    assert [line["bytes"] for line in progress] == [
        sum(row["bytes"] for row in rows[:count]) for count in (64, 128, 130)
    ]
    assert all(line["at"].endswith("+00:00") for line in progress)


def bundle_inputs(tmp_path, region="east"):
    """Build a private cloud receipt and synthetic bundle bytes with an age header."""
    source, destination = stores()
    source.meta.endpoint_url = "https://s3-west.nrp-nautilus.io"
    destination.meta.endpoint_url = f"https://s3-{region}.nrp-nautilus.io"
    receipt = cloud.copy_inventory(source, destination, [ROW], region)
    import json

    capture = {
        "sourceUnchanged": True,
        "applicationRestoreQualified": False,
        "cloudObjects": 1,
        "cloudBytes": len(CONTENT),
        "cloudInventorySha256": hashlib.sha256(
            json.dumps([ROW], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    archive = tmp_path / "bundle.age"
    archive.write_bytes(b"age-encryption.org/v1\nsynthetic ciphertext")
    return destination, archive, capture, receipt


@pytest.mark.parametrize("region", ["east", "central"])
def test_bundle_receipt_follows_private_cloud_and_ciphertext_readback(tmp_path, region):
    """Publish a bundle receipt only after private cloud and ciphertext readback pass."""
    destination, archive, capture, receipt = bundle_inputs(tmp_path, region)
    result = cloud.publish_bundle(destination, archive, capture, receipt)
    assert result["kind"] == "coordinated-cvat-recovery"
    assert result["region"] == region
    assert not result["applicationRestoreQualified"]
    assert result["cloudReceiptVersionId"] == receipt["receiptVersionId"]
    assert result["bundleSha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert destination.puts[-1]["Key"] == result["receiptKey"]


@pytest.mark.parametrize(
    ("region", "endpoint_region"),
    [
        ("east", "central"),
        ("central", "east"),
        ("east", "west"),
        ("central", "west"),
        ("west", "west"),
        ("pacific", "pacific"),
    ],
)
def test_bundle_rejects_valid_receipt_with_unqualified_region_pair(
    tmp_path, region, endpoint_region
):
    """Reject a receipt whose region pair does not qualify the selected bundle target."""
    destination, archive, capture, receipt = bundle_inputs(tmp_path)
    destination.meta.endpoint_url = f"https://s3-{endpoint_region}.nrp-nautilus.io"
    payload = {
        k: v
        for k, v in receipt.items()
        if k not in {"receiptKey", "receiptVersionId", "receiptSha256"}
    }
    payload.update(region=region, destinationEndpoint=destination.meta.endpoint_url)
    body = json.dumps(payload, sort_keys=True).encode()
    checksum = hashlib.sha256(body).hexdigest()
    key = cloud.PREFIX + "receipts/" + checksum + ".json"
    receipt = {
        **payload,
        "receiptKey": key,
        "receiptVersionId": "dest-v1",
        "receiptSha256": checksum,
    }
    destination.objects[key, "dest-v1"] = body
    before = len(destination.puts)
    with pytest.raises(ValueError, match="Unexpected coordinated recovery"):
        cloud.publish_bundle(destination, archive, capture, receipt)
    assert len(destination.puts) == before


@pytest.mark.parametrize("region", ["east", "central"])
@pytest.mark.parametrize(
    "fault", ["plaintext", "versions", "public", "receipt", "region", "endpoint"]
)
def test_bad_bundle_cannot_publish_a_completion_receipt(tmp_path, fault, region):
    """Reject each invalid bundle without publishing completion evidence."""
    destination, archive, capture, receipt = bundle_inputs(tmp_path, region)
    before = len(destination.puts)
    if fault == "plaintext":
        archive.write_bytes(b"plaintext database")
    elif fault == "versions":
        capture["cloudInventorySha256"] = "b" * 64
    elif fault == "public":
        destination.public = True
    elif fault == "receipt":
        receipt["receiptVersionId"] = "wrong"
    elif fault == "region":
        receipt["region"] = "west"
    else:
        destination.meta.endpoint_url = "https://s3-west.nrp-nautilus.io"
    with pytest.raises((ValueError, KeyError)):
        cloud.publish_bundle(destination, archive, capture, receipt)
    assert len(destination.puts) == before


def test_complete_copy_keeps_source_version_and_private_receipt():
    """Copy the selected source version and retain a private completion receipt."""
    source, destination = stores()
    receipt = cloud.copy_inventory(source, destination, [ROW], "east")
    assert source.puts == []
    assert source.reads[0]["VersionId"] == "source-v1"
    assert receipt["objects"][0]["destinationVersionId"] == "dest-v1"
    assert receipt["bytes"] == len(CONTENT)
    assert receipt["applicationRestoreQualified"] is False
    assert all(p["ACL"] == "private" and p["IfNoneMatch"] == "*" for p in destination.puts)
    assert destination.puts[-1]["Key"] == receipt["receiptKey"]
    assert destination.reads[-1]["VersionId"] == receipt["receiptVersionId"]


def test_existing_object_is_fully_read_without_object_upload():
    """Read an existing object completely and avoid uploading its body again."""
    source, destination = stores()
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    destination.objects[key, "retained"] = CONTENT
    result = cloud.copy_inventory(source, destination, [ROW], "east")
    assert result["objects"][0]["destinationVersionId"] == "retained"
    assert len(destination.puts) == 1
    assert destination.reads[0] == {
        "Bucket": cloud.BUCKET,
        "Key": key,
        "VersionId": "retained",
    }


def test_existing_receipt_is_reused_only_after_every_object_is_verified():
    """Reuse a receipt only after verifying every referenced object."""
    source, destination = stores()
    first = cloud.copy_inventory(source, destination, [ROW], "east")
    destination.puts.clear()
    destination.reads.clear()
    second = cloud.copy_inventory(source, destination, [ROW], "east")
    assert second == first and destination.puts == []
    assert destination.reads[0]["Key"] == first["objects"][0]["destinationKey"]
    assert destination.reads[-1]["Key"] == first["receiptKey"]


@pytest.mark.parametrize(
    "failure",
    ["source-corrupt", "destination-corrupt", "public", "unversioned", "same-endpoint"],
)
def test_failure_cannot_publish_a_receipt(failure):
    """Keep failed copy and privacy checks from publishing a completion receipt."""
    source, destination = stores()
    if failure == "source-corrupt":
        source.corrupt = True
    elif failure == "destination-corrupt":
        destination.corrupt = True
    elif failure == "public":
        destination.public = True
    elif failure == "unversioned":
        destination.versioning = "Suspended"
    else:
        destination.meta.endpoint_url = source.meta.endpoint_url
    with pytest.raises(ValueError):
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert not any("/receipts/" in p["Key"] for p in destination.puts)
    assert source.puts == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("key", "_cvat/../secret"),
        ("versionId", "null"),
        ("bytes", cloud.MAX_OBJECT_BYTES + 1),
        ("sha256", "not-a-hash"),
    ],
)
def test_invalid_inventory_fails_before_any_request(field, value):
    """Reject invalid inventory identity before making a store request."""
    source, destination = stores()
    with pytest.raises(ValueError):
        cloud.copy_inventory(source, destination, [{**ROW, field: value}], "east")
    assert source.reads == destination.reads == destination.puts == []


def test_wrong_read_version_closes_stream():
    """Close a selected version stream when readback returns the wrong version."""
    body = BytesIO(CONTENT)
    client = SimpleNamespace(get_object=lambda **kwargs: {"VersionId": "wrong", "Body": body})
    with pytest.raises(ValueError, match="another version"):
        cloud.read_verified(client, ROW["key"], "source-v1", len(CONTENT), ROW["sha256"])
    assert body.closed


def test_inventory_budget_holds_the_raw_fisheye_seed_task():
    """Accept the December 7 inventory of earlier tasks and 178 raw fisheye PNGs.

    The earlier tasks held 1,271,252,856 bytes in 337 objects. The sampler run record gives
    17.0 MB to 21.7 MB per PNG, so CVAT task 41 adds at most 3.9 GB.
    """
    earlier = [
        {**ROW, "key": f"_cvat/earlier/{n}.png", "bytes": 1_271_252_856 // 337}
        for n in range(337)
    ]
    seed = [{**ROW, "key": f"_cvat/seed/{n}.png", "bytes": 21_700_000} for n in range(178)]
    cloud.validate_inventory(earlier + seed)


def test_inventory_total_budget_is_eight_gib():
    """Accept exactly 8 GiB of 64 MiB objects and reject one more byte."""
    rows = [
        {**ROW, "key": f"_cvat/large/{n}.png", "bytes": 64 * 1024 * 1024} for n in range(128)
    ]
    cloud.validate_inventory(rows)
    with pytest.raises(ValueError, match="exceeds its byte limit"):
        cloud.validate_inventory([*rows, {**ROW, "key": "_cvat/large/extra.png", "bytes": 1}])
