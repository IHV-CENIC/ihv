"""Regression tests for shared UgCS route JSON source helpers."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from GIS.scripts import ugcs_route_sources
from GIS.scripts.ugcs_route_outputs import safe_path_component
from GIS.scripts.ugcs_route_source_arguments import add_source_arguments
from GIS.scripts.ugcs_route_sources import (
    SourcePayload,
    load_local_sources,
    load_s3_sources,
    load_sources,
)


def test_output_path_helper_normalizes_operator_input() -> None:
    """Keep unsafe source names normalized for operator-facing output paths."""

    assert safe_path_component(" Big 2/Still: Review ") == "Big 2 - Still- Review"


def test_load_local_sources_reads_json_and_ignores_system_sidecars(tmp_path: Path) -> None:
    """Load local UgCS JSON payloads while skipping hidden macOS sidecars."""

    mission_path = tmp_path / "Mission of 1_7_2026.json"
    mission_payload = {"mission": {"name": "Mission 1/7", "routes": []}}
    mission_path.write_text(json.dumps(mission_payload), encoding="utf-8")
    (tmp_path / ".hidden.json").write_text(
        '{"mission": {"name": "hidden"}}',
        encoding="utf-8",
    )
    (tmp_path / "._Mission of 1_7_2026.json").write_text("{}", encoding="utf-8")

    sources = load_local_sources(tmp_path)

    assert [(source.name, source.uri, source.payload) for source in sources] == [
        (mission_path.name, str(mission_path), mission_payload)
    ]


def test_shared_source_arguments_and_resolution_preserve_local_cli_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep both UgCS commands on one environment-backed source option contract."""

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.example.test")
    monkeypatch.setenv("MAP_AWS_CLI", "/opt/ihv/bin/aws")
    parser = argparse.ArgumentParser()
    add_source_arguments(parser)

    args = parser.parse_args(["--input", str(tmp_path)])

    assert args.input == tmp_path
    assert args.s3_uri is None
    assert args.endpoint_url == "https://s3.example.test"
    assert args.aws_cli == "/opt/ihv/bin/aws"
    assert (
        load_sources(
            input_path=args.input,
            s3_uri=args.s3_uri,
            endpoint_url=args.endpoint_url,
            aws_cli=args.aws_cli,
        )
        == []
    )

    with pytest.raises(ValueError, match="Exactly one"):
        load_sources(
            input_path=None,
            s3_uri=None,
            endpoint_url=None,
        )


def test_shared_source_resolution_preserves_remote_transport_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Delegate S3 input to the direct loader with the selected endpoint and executable."""

    expected = [SourcePayload(name="mission.json", uri="s3://bucket/mission.json", payload={})]
    captured: dict[str, object] = {}

    def fake_load_s3_sources(
        s3_uri: str,
        *,
        endpoint_url: str | None,
        aws_cli: str,
    ) -> list[SourcePayload]:
        captured.update(
            s3_uri=s3_uri,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
        )
        return expected

    monkeypatch.setattr(ugcs_route_sources, "load_s3_sources", fake_load_s3_sources)

    assert (
        load_sources(
            input_path=None,
            s3_uri="s3://bucket/routes/",
            endpoint_url="https://s3.example.test",
            aws_cli="/opt/ihv/bin/aws",
        )
        == expected
    )
    assert captured == {
        "s3_uri": "s3://bucket/routes/",
        "endpoint_url": "https://s3.example.test",
        "aws_cli": "/opt/ihv/bin/aws",
    }

    with pytest.raises(ValueError, match="Exactly one"):
        load_sources(
            input_path=Path("routes"),
            s3_uri="s3://bucket/routes/",
            endpoint_url=None,
        )


def test_load_s3_sources_uses_paginated_cli_listing_and_mapping_payloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read visible JSON objects through the selected endpoint and ignore non-objects."""

    assert "subprocess" not in ugcs_route_sources.__dict__
    assert "_aws_base_command" not in ugcs_route_sources.__dict__
    assert "_run_json_command" not in ugcs_route_sources.__dict__

    listing: dict[str, object] = {}
    read_commands: list[list[str]] = []

    def fake_list_s3_objects(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
        **kwargs: object,
    ) -> list[dict[str, str]]:
        listing.update(
            bucket=bucket,
            prefix=prefix,
            endpoint_url=endpoint_url,
            **kwargs,
        )
        return [
            {"Key": "routes/mission.json"},
            {"Key": "routes/.hidden.json"},
            {"Key": "routes/readme.txt"},
        ]

    def fake_run(command: list[str]) -> SimpleNamespace:
        read_commands.append(command)
        return SimpleNamespace(
            returncode=0,
            stdout='{"mission": {"routes": []}}',
            stderr="",
        )

    monkeypatch.setattr(
        ugcs_route_sources._s3_cli,
        "list_s3_objects",
        fake_list_s3_objects,
    )
    monkeypatch.setattr(ugcs_route_sources._s3_cli, "run_aws_cli", fake_run)

    sources = load_s3_sources(
        "s3://bucket/routes/",
        endpoint_url="https://s3.example.test",
        aws_cli="/opt/ihv/bin/aws",
    )

    assert [(source.name, source.uri) for source in sources] == [
        ("mission.json", "s3://bucket/routes/mission.json")
    ]
    assert listing == {
        "bucket": "bucket",
        "prefix": "routes",
        "endpoint_url": "https://s3.example.test",
        "executable": "/opt/ihv/bin/aws",
    }
    assert read_commands == [
        [
            "/opt/ihv/bin/aws",
            "--endpoint-url",
            "https://s3.example.test",
            "s3",
            "cp",
            "s3://bucket/routes/mission.json",
            "-",
        ],
    ]
