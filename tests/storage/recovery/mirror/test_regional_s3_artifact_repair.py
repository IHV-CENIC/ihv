"""Keep Central recovery conditional and bound it to the listed failed objects."""

from io import BytesIO
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError
import boto3
import pytest

from storage.recovery.mirror import regional_s3_artifact_repair as repair
from tests.support.shell_script_test_support import write_executable


ITEM = "storage/abcdef12-abcd-abcd-abcd-abcdef123456/compute_logs/example.err"
KEY = repair.PREFIX + ITEM
META = {"ContentLength": 3, "ETag": '"original"', "VersionId": "west-version"}
TARGET = {**META, "VersionId": "central-version"}
PRIVATE = {
    "Owner": {"ID": "owner"},
    "Grants": [
        {"Grantee": {"Type": "CanonicalUser", "ID": "owner"}, "Permission": "FULL_CONTROL"}
    ],
}
FAILURE = f"ERROR : {ITEM}: Failed to copy: S3: PutObject SignatureDoesNotMatch"


def error(code):
    return ClientError(
        {"Error": {"Code": str(code)}, "ResponseMetadata": {"HTTPStatusCode": code}}, "S3"
    )


def test_candidates_are_exact_source_inventory_members():
    """The repair takes only failed PUT keys in the copy log that the West inventory lists."""
    assert repair.failed_keys([FAILURE, FAILURE, "another error"], {ITEM}) == [KEY]
    with pytest.raises(ValueError, match="inventory"):
        repair.failed_keys([FAILURE], {"some-other-object"})
    with pytest.raises(ValueError, match="No supported"):
        repair.failed_keys([FAILURE.replace("PutObject", "GetObject")], {ITEM})


@pytest.mark.parametrize("data", [b"abc", b""])
def test_repair_verifies_the_new_private_version(data):
    """A missing key gets a private conditional PUT, then the repair reads that version."""
    source = {**META, "ContentLength": len(data)}
    target = {**TARGET, "ContentLength": len(data)}
    west = Mock()
    west.head_object.return_value = source
    west.get_object.return_value = {**source, "Body": BytesIO(data)}
    central = Mock()
    central.head_object.side_effect = [error(404), target, target]
    central.put_object.return_value = {"VersionId": target["VersionId"]}
    central.get_object.return_value = {**target, "Body": BytesIO(data)}
    central.get_object_acl.return_value = PRIVATE

    assert repair.repair_key(west, central, KEY) == "restored"
    central.put_object.assert_called_once_with(
        Bucket="ihv-cenic",
        Key=KEY,
        Body=data,
        ContentLength=len(data),
        ACL="private",
        IfNoneMatch="*",
    )
    assert central.get_object.call_args.kwargs["VersionId"] == target["VersionId"]
    assert west.get_object.call_args.kwargs["VersionId"] == source["VersionId"]


def test_existing_object_is_checked_without_overwriting():
    """A Central object with different bytes fails the repair, which never writes over it."""
    west = Mock()
    west.head_object.return_value = META
    west.get_object.return_value = {**META, "Body": BytesIO(b"abc")}
    central = Mock()
    central.head_object.return_value = TARGET
    central.get_object.return_value = {**TARGET, "Body": BytesIO(b"xyz")}
    with pytest.raises(ValueError, match="differs"):
        repair.repair_key(west, central, KEY)
    central.put_object.assert_not_called()


def test_conditional_conflict_verifies_the_winner():
    """After a 412 conflict, the repair checks the bytes and private ACL of the winner."""
    west = Mock()
    west.head_object.return_value = META
    west.get_object.return_value = {**META, "Body": BytesIO(b"abc")}
    central = Mock()
    central.head_object.side_effect = [error(404), TARGET, TARGET]
    central.put_object.side_effect = error(412)
    central.get_object.return_value = {**TARGET, "Body": BytesIO(b"abc")}
    central.get_object_acl.return_value = PRIVATE

    assert repair.repair_key(west, central, KEY) == "verified-after-uncertain-create"
    central.put_object.assert_called_once()
    central.get_object_acl.assert_called_once_with(
        Bucket="ihv-cenic", Key=KEY, VersionId=TARGET["VersionId"]
    )


PUBLIC = {
    **PRIVATE,
    "Grants": [
        *PRIVATE["Grants"],
        {
            "Grantee": {
                "Type": "Group",
                "URI": "http://acs.amazonaws.com/groups/global/AllUsers",
            },
            "Permission": "READ",
        },
    ],
}


@pytest.mark.parametrize(
    ("put", "target", "acl", "message"),
    [
        ({"VersionId": "null"}, TARGET, PRIVATE, "did not return a version"),
        (error(412), {**TARGET, "VersionId": "null"}, PRIVATE, "has no version"),
        ({"VersionId": TARGET["VersionId"]}, TARGET, PUBLIC, "not private"),
    ],
    ids=["unversioned-put", "unversioned-conflict-winner", "public-acl"],
)
def test_new_central_object_needs_a_stored_private_version(put, target, acl, message):
    """A write attempt passes only with a stored, owner-only Central version."""
    west = Mock()
    west.head_object.return_value = META
    west.get_object.return_value = {**META, "Body": BytesIO(b"abc")}
    central = Mock()
    central.head_object.side_effect = [error(404), target, target]
    central.put_object.side_effect = [put]
    central.get_object.return_value = {**target, "Body": BytesIO(b"abc")}
    central.get_object_acl.return_value = acl
    with pytest.raises(ValueError, match=message):
        repair.repair_key(west, central, KEY)


def test_unversioned_west_object_is_read_without_a_version_pin():
    """A West object with version ``"null"`` is read by its ETag, with no version pin."""
    source = {**META, "VersionId": "null"}
    west = Mock()
    west.head_object.return_value = source
    west.get_object.return_value = {**source, "Body": BytesIO(b"abc")}
    central = Mock()
    central.head_object.return_value = TARGET
    central.get_object.return_value = {**TARGET, "Body": BytesIO(b"abc")}

    assert repair.repair_key(west, central, KEY) == "matched"
    assert "VersionId" not in west.get_object.call_args.kwargs


def test_central_redirect_keeps_the_request_on_the_exact_url():
    """The Central retry repeats a request only on a same-URL 302, up to the third attempt."""
    url = "https://s3-central.nrp-nautilus.io/ihv-cenic/" + KEY
    args = {"url": url, "method": "PUT", "headers": {"If-None-Match": "*"}}
    op = SimpleNamespace(name="PutObject")
    response = (
        SimpleNamespace(status_code=302, headers={"location": url}),
        {"Error": {"Code": "302"}},
    )
    assert repair.retry_central(response, 1, op, args) == 0.25
    assert args["context"]["s3_redirect"]["redirected"] is True
    with pytest.raises(ClientError):
        repair.retry_central(response, 3, op, args)
    response[0].headers["location"] = "https://s3-west.nrp-nautilus.io/ihv-cenic/" + KEY
    with pytest.raises(ClientError):
        repair.retry_central(response, 1, op, args)


@pytest.mark.parametrize(
    ("region", "check_status", "expected"),
    [
        ("central", "0", (0, "copy\nrepair\ncheck\ncopy\ncheck\n")),
        ("central", "1", (1, "copy\nrepair\ncheck\n")),
        ("east", "0", (1, "copy\n")),
    ],
)
def test_copy_entrypoint_requires_full_comparison(tmp_path, region, check_status, expected):
    """The copy passes only when each prefix passes a full check, with repair for Central."""
    script = Path(repair.__file__).with_name("regional_s3_artifact_copy.sh")
    calls = tmp_path / "calls"
    write_executable(
        tmp_path / "rclone",
        "#!/bin/sh\n"
        'case "$1" in\n'
        "  lsf) seq 17251;;\n"
        '  copy) echo copy >> "$CALLS"; case "$2" in *compute-logs) exit 1;; esac;;\n'
        '  check) echo check >> "$CALLS"; exit "$CHECK_STATUS";;\n'
        "esac\n",
    )
    write_executable(tmp_path / "python3", '#!/bin/sh\necho repair >> "$CALLS"\n')
    result = subprocess.run(
        ["/bin/bash", "-c", script.read_text().replace("/tmp/", f"{tmp_path}/")],
        env={
            **os.environ,
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "CALLS": str(calls),
            "AWS_ACCESS_KEY_ID": "unused",
            "AWS_SECRET_ACCESS_KEY": "unused",
            "DEST_REGION": region,
            "S3_ENDPOINT_URL": repair.WEST,
            "CHECK_STATUS": check_status,
        },
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert (result.returncode, calls.read_text()) == expected


@pytest.mark.parametrize("last_status", [200, 412])
def test_sdk_retries_only_the_original_conditional_put(monkeypatch, last_status):
    """Each Central 302 retry sends the same conditional PUT to the same URL."""
    client = boto3.client(
        "s3",
        endpoint_url=repair.CENTRAL,
        aws_access_key_id="fixture",
        aws_secret_access_key="fixture-secret",
        config=Config(s3={"addressing_style": "path"}, retries={"total_max_attempts": 1}),
    )
    repair._guard(client, repair.CENTRAL, [KEY])
    client.meta.events.register_first("needs-retry.s3", repair.retry_central)
    expected_url = f"{repair.CENTRAL}/ihv-cenic/{KEY}"
    raw = SimpleNamespace(stream=lambda: iter(()))
    send = Mock(
        side_effect=[
            AWSResponse(expected_url, 302, {"location": expected_url}, raw),
            AWSResponse(expected_url, 302, {}, raw),
            AWSResponse(
                expected_url, last_status, {"x-amz-version-id": "fixture-version"}, raw
            ),
        ]
    )
    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    if last_status == 200:
        response = client.put_object(Bucket="ihv-cenic", Key=KEY, Body=b"", IfNoneMatch="*")
        assert response["VersionId"] == "fixture-version"
    else:
        with pytest.raises(ClientError) as failure:
            client.put_object(Bucket="ihv-cenic", Key=KEY, Body=b"", IfNoneMatch="*")
        assert failure.value.response["ResponseMetadata"]["HTTPStatusCode"] == 412
    requests = [record.args[0] for record in send.call_args_list]
    assert [
        (request.url, request.method, request.headers["If-None-Match"]) for request in requests
    ] == [(expected_url, "PUT", b"*")] * 3


@pytest.mark.parametrize(
    ("weekday", "log_proof"),
    [("3", "hash"), ("7", "download")],
    ids=["weeknight-hashes", "sunday-download"],
)
def test_copy_downloads_the_logs_only_on_sunday(tmp_path, weekday, log_proof):
    """Check logs by MD5 each night and by bytes on Sunday. Always download state archives."""
    script = Path(repair.__file__).with_name("regional_s3_artifact_copy.sh")
    calls = tmp_path / "calls"
    write_executable(
        tmp_path / "rclone",
        '#!/bin/sh\ncase "$1" in\n  lsf) seq 17251;;\n'
        '  check) case " $* " in *" --download "*) p=download;; *) p=hash;; esac\n'
        '    printf "%s %s\\n" "$2" "$p" >> "$CALLS";;\nesac\n',
    )
    write_executable(tmp_path / "date", f"#!/bin/sh\necho {weekday}\n")
    result = subprocess.run(
        ["/bin/bash", "-c", script.read_text().replace("/tmp/", f"{tmp_path}/")],
        env={
            **os.environ,
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "CALLS": str(calls),
            "AWS_ACCESS_KEY_ID": "unused",
            "AWS_SECRET_ACCESS_KEY": "unused",
            "DEST_REGION": "east",
            "S3_ENDPOINT_URL": repair.WEST,
        },
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert calls.read_text().splitlines() == [
        f"west:ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs {log_proof}",
        "west:ihv-cenic/IHV/BACKUPS/direct-odm-state/v1 download",
    ]
