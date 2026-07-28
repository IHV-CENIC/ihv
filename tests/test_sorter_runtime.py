"""Regression tests for the sorter runtime helpers."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter import runtime
from scripts.ihv_sorter.runtime import (
    default_unsorted_root,
    resolve_exiftool_runtime,
)
from scripts.ihv_sorter.runtime_s3 import (
    list_s3_objects,
    resolve_sorter_input_context,
)
from scripts.s3_uri import parse_s3_uri


def test_sorter_uses_the_shared_s3_uri_parser() -> None:
    """Parse sorter S3 URIs through the repository-wide direct owner."""

    assert parse_s3_uri("s3://ihv-cenic/IHV_UPLOAD/_unsorted/") == (
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
    )


def test_default_unsorted_root_uses_repo_mount_when_home_mount_missing(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Use the canonical repo-local mount when the home mount is unavailable."""

    monkeypatch.setattr(runtime.Path, "home", lambda: tmp_path / "home")
    repo_mount = (
        tmp_path / "repo" / "splat" / "s3-mount" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted"
    )
    repo_mount.mkdir(parents=True)

    assert default_unsorted_root(tmp_path / "repo") == repo_mount


def test_default_unsorted_root_ignores_removed_bucket_alias_mounts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Ignore removed bucket-name aliases when picking the default unsorted root."""

    preferred_home_root = tmp_path / "home" / "mnt" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted"
    monkeypatch.setattr(runtime.Path, "home", lambda: tmp_path / "home")
    (
        tmp_path
        / "repo"
        / "splat"
        / "s3-mount"
        / "ordingj-bucket"
        / "IHV_UPLOAD"
        / "_unsorted"
    ).mkdir(parents=True)
    (tmp_path / "repo" / "splat" / "s3-mount" / "bucket" / "IHV_UPLOAD" / "_unsorted").mkdir(
        parents=True
    )

    assert default_unsorted_root(tmp_path / "repo") == preferred_home_root


def test_resolve_exiftool_runtime_uses_path_entry(monkeypatch) -> None:
    """Resolve the exiftool runtime from the ambient PATH when available."""

    monkeypatch.setattr(runtime.shutil, "which", lambda command: "/usr/local/bin/exiftool")

    resolved = resolve_exiftool_runtime(None, disable_exiftool=False)

    assert resolved.path == "/usr/local/bin/exiftool"
    assert resolved.enabled is True


def test_resolve_exiftool_runtime_uses_sidecar_mode_without_homebrew_probe(
    monkeypatch,
    capsys,
) -> None:
    """Use sidecar-only mode when exiftool is missing from PATH."""

    monkeypatch.setattr(runtime.shutil, "which", lambda command: None)

    resolved = resolve_exiftool_runtime(None, disable_exiftool=False)

    assert resolved.path is None
    assert resolved.enabled is False
    assert "exiftool not available in PATH" in capsys.readouterr().err


def test_list_s3_objects_follows_pagination(monkeypatch) -> None:
    """List S3 objects across continuation-token pages."""

    calls: list[list[str]] = []
    responses = iter(
        [
            {
                "Contents": [
                    {"Key": "IHV_UPLOAD/_unsorted/set/a.jpg"},
                    {"Key": "IHV_UPLOAD/_unsorted/set/._a.jpg"},
                ],
                "IsTruncated": True,
                "NextContinuationToken": "next-page",
            },
            {
                "Contents": [{"Key": "IHV_UPLOAD/_unsorted/set/b.jpg"}],
                "IsTruncated": False,
            },
        ]
    )

    def fake_aws_cli_json(cmd: list[str]) -> dict[str, object]:
        """Stub AWS CLI JSON caller that records commands and returns staged responses."""
        calls.append(cmd)
        return next(responses)

    monkeypatch.setitem(list_s3_objects.__globals__, "aws_cli_json", fake_aws_cli_json)

    objects = list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted", "http://minio")

    assert [object_["Key"] for object_ in objects] == [
        "IHV_UPLOAD/_unsorted/set/a.jpg",
        "IHV_UPLOAD/_unsorted/set/b.jpg",
    ]
    assert calls[0] == [
        "aws",
        "--endpoint-url",
        "http://minio",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "ihv-cenic",
        "--prefix",
        "IHV_UPLOAD/_unsorted",
    ]
    assert calls[1][-2:] == ["--continuation-token", "next-page"]


def test_resolve_sorter_input_context_builds_s3_context(monkeypatch) -> None:
    """Build the staged S3 context when the sorter runs against an S3 URI."""

    def fake_list_s3_objects(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Stub S3 object lister that asserts expected arguments and returns sample objects."""
        assert (bucket, prefix, endpoint_url) == (
            "ihv-cenic",
            "IHV_UPLOAD/_unsorted",
            "http://minio",
        )
        return [
            {"Key": "IHV_UPLOAD/_unsorted/set/a.jpg", "ETag": '"abc"'},
            {"Key": "IHV_UPLOAD/_unsorted/set/b.jpg", "ETag": '"def"'},
        ]

    monkeypatch.setitem(
        resolve_sorter_input_context.__globals__,
        "list_s3_objects",
        fake_list_s3_objects,
    )

    context = resolve_sorter_input_context(
        "s3://ihv-cenic/IHV_UPLOAD/_unsorted",
        s3_endpoint_url="http://minio",
    )
    try:
        assert context.s3_mode is True
        assert context.unsorted_root == Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted")
        assert context.s3ctx is not None
        assert context.s3ctx.bucket == "ihv-cenic"
        assert context.s3ctx.prefix == "IHV_UPLOAD/_unsorted"
        assert context.s3ctx.keys == [
            "IHV_UPLOAD/_unsorted/set/a.jpg",
            "IHV_UPLOAD/_unsorted/set/b.jpg",
        ]
        assert context.s3ctx.object_map["IHV_UPLOAD/_unsorted/set/a.jpg"] == {
            "Key": "IHV_UPLOAD/_unsorted/set/a.jpg",
            "ETag": '"abc"',
        }
        assert context.temp_dir_ctx is not None
    finally:
        if context.temp_dir_ctx is not None:
            context.temp_dir_ctx.cleanup()
