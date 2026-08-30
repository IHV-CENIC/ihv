"""Protect direct CVAT seed-task client ownership and exact CLI commands."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any, Literal

import pytest

from yolo.scripts import create_vineyard_i360_semantic_seed_task as i360_creator
from yolo.scripts import create_vineyard_semantic_seed_task as m3m_creator
from yolo.scripts import cvat_seed_task_client as client


def test_cvat_seed_task_client_has_one_direct_owner() -> None:
    """Keep shared CVAT lookup and verified creation out of source-specific creators."""

    assert client.__all__ == ["create_image_task", "task_id_by_name"]
    for creator in (m3m_creator, i360_creator):
        assert "task_by_name" not in creator.__dict__
        source = Path(creator.__file__).read_text(encoding="utf-8")
        assert "from yolo.scripts import cvat_seed_task_client as _cvat" in source
        assert source.count("_cvat.task_id_by_name(") == 1
        assert source.count("_cvat.create_image_task(") == 1
        assert "_cvat.submit_image_task(" not in source


def test_task_id_by_name_uses_exact_json_listing_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return the exact matching task ID through the authenticated operator wrapper.

    Args:
        monkeypatch: Pytest patch fixture.
    """

    calls: list[tuple[list[str], dict[str, Any]]] = []
    environment = {"CVAT_ORGANIZATION": "IHVCENIC"}

    def _run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Record the CVAT listing invocation and return deterministic tasks.

        Args:
            command: Executable and arguments supplied by the client.
            **kwargs: Subprocess execution settings.

        Returns:
            Successful task-list result.
        """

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

    assert client.task_id_by_name(Path("cvat_cli.sh"), "semantic-seed", environment) == 42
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
                "remote",
                "frames/a.png",
                "frames/b.png",
            ],
        ),
    ],
)
def test_create_image_task_preserves_source_contract_and_verifies_listing(
    monkeypatch: pytest.MonkeyPatch,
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

    def _run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Record CVAT creation and return the follow-up exact-name listing.

        Args:
            command: Executable and arguments supplied by the client.
            **kwargs: Subprocess execution settings.

        Returns:
            Successful task-creation or listing result.
        """

        calls.append((command, kwargs))
        stdout = (
            json.dumps([{"id": "42", "name": "semantic-seed"}])
            if command[1:] == ["task", "ls", "--json"]
            else ""
        )
        return subprocess.CompletedProcess(command, 0, stdout=stdout)

    monkeypatch.setattr(client.subprocess, "run", _run)
    images = (
        ["flight/a.jpg", "flight/b.jpg"]
        if source == "share"
        else ["frames/a.png", "frames/b.png"]
    )

    created = client.create_image_task(
        Path("cvat_cli.sh"),
        labels=Path("labels.json"),
        task_name="semantic-seed",
        source=source,
        images=images,
        segment_size=60,
        environment=environment,
        cloud_storage_id=cloud_storage_id,
    )

    assert created == 42
    assert calls == [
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
def test_create_image_task_rejects_mismatched_storage_contract(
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
        client.create_image_task(
            Path("cvat_cli.sh"),
            labels=Path("labels.json"),
            task_name="semantic-seed",
            source=source,
            images=["image.png"],
            segment_size=60,
            environment={},
            cloud_storage_id=cloud_storage_id,
        )


def test_create_image_task_requires_post_create_listing(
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
        client.create_image_task(
            Path("cvat_cli.sh"),
            labels=Path("labels.json"),
            task_name="semantic-seed",
            source="share",
            images=["image.png"],
            segment_size=60,
            environment={},
        )
