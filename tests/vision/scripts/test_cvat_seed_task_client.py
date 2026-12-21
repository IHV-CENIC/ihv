"""Protect direct CVAT seed-task client ownership and exact CLI commands."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

import pytest
from vision.cvat.scripts import create_vineyard_i360_semantic_seed_task as i360_creator
from vision.cvat.scripts import create_vineyard_semantic_seed_task as m3m_creator
from vision.cvat.scripts import cvat_seed_task_client as client


def test_cvat_seed_task_client_has_one_direct_owner() -> None:
    """Keep the complete idempotent lifecycle out of source-specific creators."""

    assert client.__all__ == [
        "CvatImageTaskPresentation",
        "CvatImageTaskRequest",
        "run_image_task_cli",
    ]
    for creator in (m3m_creator, i360_creator):
        assert "task_by_name" not in creator.__dict__
        source = Path(creator.__file__).read_text(encoding="utf-8")
        assert "from vision.cvat.scripts import cvat_seed_task_client as _cvat" in source
        assert source.count("_cvat.CvatImageTaskRequest(") == 1
        assert source.count("_cvat.CvatImageTaskPresentation(") == 1
        assert source.count("_cvat.run_image_task_cli(") == 1
        assert "_cvat.task_id_by_name(" not in source
        assert "_cvat.create_image_task(" not in source


def test_m3m_creator_lists_only_rgb_images_in_the_verified_sorted_flight() -> None:
    """Keep full sorted bucket keys for CVAT and skip nested derivatives."""

    class _Paginator:
        def paginate(self, **kwargs: Any) -> list[dict[str, object]]:
            assert kwargs == {
                "Bucket": "ihv-cenic",
                "Prefix": "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/flight/",
            }
            prefix = kwargs["Prefix"]
            return [
                {
                    "Contents": [
                        {"Key": f"{prefix}{name}"}
                        for name in (
                            "DJI_0003_D.JPG",
                            "DJI_0001_D.JPG",
                            "DJI_0002_MS_NIR.TIF",
                            "derivatives/DJI_0004_D.JPG",
                        )
                    ]
                }
            ]

    class _Client:
        def get_paginator(self, name: str) -> _Paginator:
            assert name == "list_objects_v2"
            return _Paginator()

    assert m3m_creator.sorted_s3_images(
        _Client(), "ihv-cenic", "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/flight", 2
    ) == [
        "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/flight/DJI_0001_D.JPG",
        "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/flight/DJI_0003_D.JPG",
    ]


def test_existing_task_uses_exact_lookup_without_materializing_images(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return an existing task before source image materialization can run."""

    calls: list[tuple[list[str], dict[str, Any]]] = []
    environment = {"CVAT_ORGANIZATION": "IHVCENIC"}
    images_loaded = False

    def _load_images() -> list[str]:
        """Record an unexpected attempt to discover source images."""

        nonlocal images_loaded
        images_loaded = True
        return ["should-not-load.jpg"]

    def _run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Record the exact listing invocation and return a matching task."""

        calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                [
                    {"id": 17, "name": "other-task"},
                    {"id": "42", "name": "semantic-seed"},
                ]
            ),
            stderr="",
        )

    monkeypatch.setattr(client.subprocess, "run", _run)
    request = client.CvatImageTaskRequest(
        cvat_cli=Path("cvat_cli.sh"),
        labels=Path("labels.json"),
        task_name="semantic-seed",
        source="share",
        load_images=_load_images,
        segment_size=60,
        environment=environment,
    )

    exit_code = client.run_image_task_cli(
        request,
        client.CvatImageTaskPresentation(
            existing_label="CVAT seed task already exists",
            created_label="created CVAT seed task",
            dry_run_payload=lambda images: {"images": len(images)},
        ),
        dry_run=False,
    )

    assert exit_code == 0
    assert (
        capsys.readouterr().out == "CVAT seed task already exists: id=42 name=semantic-seed\n"
    )
    assert not images_loaded
    assert calls == [
        (
            ["cvat_cli.sh", "task", "ls", "--json"],
            {
                "check": True,
                "text": True,
                "capture_output": True,
                "env": environment,
            },
        )
    ]


@pytest.mark.parametrize(
    (
        "creator",
        "expected_source",
        "expected_existing_label",
        "expected_created_label",
        "expected_payload",
    ),
    [
        (
            m3m_creator,
            "remote",
            "CVAT seed task already exists",
            "created CVAT seed task",
            {
                "task": m3m_creator.DEFAULT_TASK_NAME,
                "images": 2,
                "flights": 2,
                "cloud_storage_id": 3,
            },
        ),
        (
            i360_creator,
            "remote",
            "CVAT I360 semantic seed task already exists",
            "created CVAT I360 semantic seed task",
            {
                "task": i360_creator.DEFAULT_TASK_NAME,
                "cloud_storage_id": i360_creator.DEFAULT_CLOUD_STORAGE_ID,
                "images": 2,
                "first": "frames/a.png",
                "last": "frames/b.png",
            },
        ),
    ],
)
def test_seed_task_creators_supply_source_specific_presentation(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    creator: Any,
    expected_source: Literal["share", "remote"],
    expected_existing_label: str,
    expected_created_label: str,
    expected_payload: dict[str, object],
) -> None:
    """Keep source policy declarative while the client owns all outcome branches."""

    captured: list[
        tuple[client.CvatImageTaskRequest, client.CvatImageTaskPresentation, bool]
    ] = []

    def _run(
        request: client.CvatImageTaskRequest,
        presentation: client.CvatImageTaskPresentation,
        *,
        dry_run: bool,
    ) -> int:
        """Capture the creator's typed request and presentation policy."""

        captured.append((request, presentation, dry_run))
        return 0

    monkeypatch.setattr(client, "run_image_task_cli", _run)
    monkeypatch.setattr(sys, "argv", [str(creator.__file__), "--dry-run"])

    assert creator.main() == 0

    assert capsys.readouterr().out == ""
    assert len(captured) == 1
    request, presentation, dry_run = captured[0]
    assert request.source == expected_source
    assert presentation.existing_label == expected_existing_label
    assert presentation.created_label == expected_created_label
    assert presentation.dry_run_payload(("frames/a.png", "frames/b.png")) == expected_payload
    assert dry_run is True


def test_dry_run_materializes_images_without_submitting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep dry runs behind exact-name lookup and ahead of task submission."""

    calls: list[list[str]] = []

    def _run(command: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Return no existing tasks while recording the lookup command."""

        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="[]")

    monkeypatch.setattr(client.subprocess, "run", _run)
    request = client.CvatImageTaskRequest(
        cvat_cli=Path("cvat_cli.sh"),
        labels=Path("labels.json"),
        task_name="semantic-seed",
        source="share",
        load_images=lambda: ["flight/a.jpg", "flight/b.jpg"],
        segment_size=60,
        environment={},
    )

    exit_code = client.run_image_task_cli(
        request,
        client.CvatImageTaskPresentation(
            existing_label="existing",
            created_label="created",
            dry_run_payload=lambda images: {
                "task": "semantic-seed",
                "images": len(images),
            },
        ),
        dry_run=True,
    )

    assert exit_code == 0
    assert capsys.readouterr().out == '{"task": "semantic-seed", "images": 2}\n'
    assert calls == [["cvat_cli.sh", "task", "ls", "--json"]]


@pytest.mark.parametrize(
    ("source", "cloud_storage_id", "expected_tail"),
    [
        ("share", None, ["semantic-seed", "share", "flight/a.jpg", "flight/b.jpg"]),
        (
            "remote",
            2,
            [
                "--cloud_storage_id",
                "2",
                "semantic-seed",
                "share",
                "frames/a.png",
                "frames/b.png",
            ],
        ),
    ],
)
def test_image_task_cli_preserves_source_contract_and_verifies_listing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    source: Literal["share", "remote"],
    cloud_storage_id: int | None,
    expected_tail: list[str],
) -> None:
    """Create share and remote image sets, then return their exact listed task ID.

    Args:
        monkeypatch: Pytest patch fixture.
        source: CVAT image source kind.
        cloud_storage_id: Optional remote cloud-storage identity.
        expected_tail: Source-specific command suffix.
    """

    calls: list[tuple[list[str], dict[str, Any]]] = []
    environment = {"CVAT_ORGANIZATION": "IHVCENIC"}

    list_count = 0

    def _run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Record CVAT creation and return initial and follow-up task listings.

        Args:
            command: Executable and arguments supplied by the client.
            **kwargs: Subprocess execution settings.

        Returns:
            Successful task-creation or listing result.
        """

        nonlocal list_count
        calls.append((command, kwargs))
        stdout = ""
        if command[1:] == ["task", "ls", "--json"]:
            list_count += 1
            stdout = (
                "[]"
                if list_count == 1
                else json.dumps([{"id": "42", "name": "semantic-seed"}])
            )
        return subprocess.CompletedProcess(command, 0, stdout=stdout)

    monkeypatch.setattr(client.subprocess, "run", _run)
    images = (
        ["flight/a.jpg", "flight/b.jpg"]
        if source == "share"
        else ["frames/a.png", "frames/b.png"]
    )

    request = client.CvatImageTaskRequest(
        cvat_cli=Path("cvat_cli.sh"),
        labels=Path("labels.json"),
        task_name="semantic-seed",
        source=source,
        load_images=lambda: images,
        segment_size=60,
        environment=environment,
        cloud_storage_id=cloud_storage_id,
    )
    exit_code = client.run_image_task_cli(
        request,
        client.CvatImageTaskPresentation(
            existing_label="existing",
            created_label="created semantic task",
            dry_run_payload=lambda loaded_images: {"images": len(loaded_images)},
        ),
        dry_run=False,
    )

    assert exit_code == 0
    assert (
        capsys.readouterr().out == "created semantic task: id=42 name=semantic-seed images=2\n"
    )
    assert calls == [
        (
            ["cvat_cli.sh", "task", "ls", "--json"],
            {
                "check": True,
                "text": True,
                "capture_output": True,
                "env": environment,
            },
        ),
        (
            [
                "cvat_cli.sh",
                "task",
                "create",
                "--labels",
                "labels.json",
                "--image_quality",
                "100",
                "--segment_size",
                "60",
                "--sorting-method",
                "predefined",
                "--use_cache",
                *expected_tail,
            ],
            {"check": True, "env": environment},
        ),
        (
            ["cvat_cli.sh", "task", "ls", "--json"],
            {
                "check": True,
                "text": True,
                "capture_output": True,
                "env": environment,
            },
        ),
    ]


@pytest.mark.parametrize(
    ("source", "cloud_storage_id", "message"),
    [
        ("remote", None, "require a cloud storage ID"),
        ("share", 2, "must not set a cloud storage ID"),
    ],
)
def test_image_task_cli_rejects_mismatched_storage_contract(
    source: Literal["share", "remote"],
    cloud_storage_id: int | None,
    message: str,
) -> None:
    """Reject ambiguous source/storage combinations before invoking CVAT.

    Args:
        source: CVAT image source kind.
        cloud_storage_id: Optional remote cloud-storage identity.
        message: Expected validation error text.
    """

    with pytest.raises(ValueError, match=message):
        client.run_image_task_cli(
            client.CvatImageTaskRequest(
                cvat_cli=Path("cvat_cli.sh"),
                labels=Path("labels.json"),
                task_name="semantic-seed",
                source=source,
                load_images=lambda: ["image.png"],
                segment_size=60,
                environment={},
                cloud_storage_id=cloud_storage_id,
            ),
            client.CvatImageTaskPresentation(
                existing_label="existing",
                created_label="created",
                dry_run_payload=lambda images: {"images": len(images)},
            ),
            dry_run=False,
        )


def test_image_task_cli_requires_post_create_listing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail when an accepted task does not appear in the exact-name follow-up listing.

    Args:
        monkeypatch: Pytest patch fixture.
    """

    def _run(command: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Accept task creation but return an empty task listing."""

        stdout = "[]" if command[1:] == ["task", "ls", "--json"] else ""
        return subprocess.CompletedProcess(command, 0, stdout=stdout)

    monkeypatch.setattr(client.subprocess, "run", _run)

    with pytest.raises(
        RuntimeError, match="accepted the import but the new task was not listed"
    ):
        client.run_image_task_cli(
            client.CvatImageTaskRequest(
                cvat_cli=Path("cvat_cli.sh"),
                labels=Path("labels.json"),
                task_name="semantic-seed",
                source="share",
                load_images=lambda: ["image.png"],
                segment_size=60,
                environment={},
            ),
            client.CvatImageTaskPresentation(
                existing_label="existing",
                created_label="created",
                dry_run_payload=lambda images: {"images": len(images)},
            ),
            dry_run=False,
        )
