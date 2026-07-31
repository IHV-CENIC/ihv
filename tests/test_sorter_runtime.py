"""Regression tests for the sorter CLI and S3 runtime owners."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter import sorter_cli
from scripts.ihv_sorter.sorter_cli import (
    build_argument_parser,
    default_unsorted_root,
)
from scripts.ihv_sorter.runtime_s3 import (
    list_s3_objects,
    resolve_sorter_input_context,
)
from scripts.s3_uri import parse_s3_uri


REPO_ROOT = Path(__file__).resolve().parents[1]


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

    monkeypatch.setattr(sorter_cli.Path, "home", lambda: tmp_path / "home")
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
    monkeypatch.setattr(sorter_cli.Path, "home", lambda: tmp_path / "home")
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


def test_sorter_parser_preserves_operational_cli_contract() -> None:
    """Keep repeatable sources, explicit paths, and sampling flags stable."""

    arguments = build_argument_parser().parse_args(
        [
            "--unsorted-root",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted",
            "--boundary-source",
            "GIS/blocks.kmz",
            "--source",
            "I360",
            "--source",
            "mini",
            "--sample-density",
            "4",
            "--no-exiftool",
        ]
    )

    assert arguments.unsorted_root == "s3://ihv-cenic/IHV_UPLOAD/_unsorted"
    assert arguments.boundary_source == Path("GIS/blocks.kmz")
    assert arguments.source == ["I360", "mini"]
    assert arguments.sample_density == 4
    assert arguments.no_exiftool is True


def test_sorter_uses_direct_runtime_owners() -> None:
    """Prevent the retired mixed runtime module and record from returning."""

    assert not (REPO_ROOT / "scripts/ihv_sorter/runtime.py").exists()
    entrypoint_source = (
        REPO_ROOT / "scripts/ihv_sorter/sort_unsorted_media_by_block.py"
    ).read_text(encoding="utf-8")
    models_source = (REPO_ROOT / "scripts/ihv_sorter/models.py").read_text(encoding="utf-8")

    assert "scripts.ihv_sorter.sorter_cli import parse_args" in entrypoint_source
    assert "scripts.ihv_sorter.runtime import" not in entrypoint_source
    assert "class ExiftoolRuntime" not in models_source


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
