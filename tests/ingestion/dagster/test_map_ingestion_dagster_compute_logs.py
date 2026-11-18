"""Verify remote compute logs survive replacement of a service's local storage."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from botocore.exceptions import ClientError
from dagster._config import process_config
from dagster._core.storage.compute_log_manager import ComputeIOType
from dagster_aws.s3.compute_log_manager import S3ComputeLogManager
import yaml


def test_configured_logs_survive_fresh_local_storage(tmp_path, monkeypatch):
    """Use the deployed log manager with two local roots and one remote object store."""
    manifest = next(
        item
        for item in yaml.safe_load_all(Path("ingestion/dagster/k8s/dagster.yaml").read_text())
        if item and item.get("metadata", {}).get("name") == "map-dagster-instance-west-v2"
    )
    config = yaml.safe_load(manifest["data"]["dagster.yaml"])["compute_logs"]["config"]
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3-west.nrp-nautilus.io")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")
    resolved = process_config(S3ComputeLogManager.config_type(), config)
    assert resolved.success
    objects = {}
    client = Mock()

    def upload(fileobj, bucket, key, **kwargs):
        objects[(bucket, key)] = fileobj.read()

    def download(bucket, key, fileobj):
        fileobj.write(objects[(bucket, key)])

    def head(*, Bucket, Key):
        if (Bucket, Key) not in objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ContentLength": len(objects[(Bucket, Key)])}

    client.upload_fileobj.side_effect = upload
    client.download_fileobj.side_effect = download
    client.head_object.side_effect = head
    resource = Mock(return_value=SimpleNamespace(meta=SimpleNamespace(client=client)))
    monkeypatch.setattr("dagster_aws.s3.compute_log_manager.boto3.resource", resource)
    managers = [
        S3ComputeLogManager.from_config_value(
            None, {**resolved.value, "local_dir": str(tmp_path / name)}
        )
        for name in ("worker", "fresh-webserver")
    ]
    writer, reader = managers
    assert not client.mock_calls  # Startup does not check a remote bucket or a PVC.
    assert resource.call_args.kwargs["endpoint_url"] == "https://s3-west.nrp-nautilus.io"
    key = ["run-id", "compute_logs", "step-id"]
    try:
        for io_type, extension, payload in (
            (ComputeIOType.STDOUT, "out", b"restorable stdout\n"),
            (ComputeIOType.STDERR, "err", b"restorable stderr\n"),
        ):
            path = Path(writer.local_manager.get_captured_local_path(key, extension))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
            writer.upload_to_cloud_storage(key, io_type)
            path.unlink()
        restored = reader.get_log_data(key)
        assert restored.stdout == b"restorable stdout\n"
        assert restored.stderr == b"restorable stderr\n"
        assert len(objects) == 2
        assert client.download_fileobj.call_count == 2
    finally:
        for manager in managers:
            manager.dispose()
