"""Run complete report publication with isolated storage and boundary adapters."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import copy
import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import threading

from botocore.exceptions import ClientError
import pytest

from ingestion.media.capture import gallery as capture_gallery
from ingestion.media.capture import gallery_render as capture_gallery_render


class GalleryStorage:
    """Retain public object bytes, render inputs, and deferred inventory in memory."""

    exceptions = SimpleNamespace(ClientError=ClientError)

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_images = False
        self.listed_objects: list[dict[str, Any]] = []
        self.rendered_records: list[dict[str, Any]] = []
        self.render_plots = False
        self.boundary_revision = "one"
        self.assert_manifest_locked: Callable[[], None] = lambda: None

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Match missing-object errors without a remote request."""
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Return the retained object body or its missing-object error."""
        if Key.endswith("/manifest.json"):
            self.assert_manifest_locked()
        self.head_object(Bucket=Bucket, Key=Key)
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **kwargs: Any) -> None:
        """Retain writes or reproduce an image-upload failure."""
        if self.fail_images and Key.endswith(".png"):
            raise RuntimeError("Upload failed")
        if Key.endswith("/manifest.json"):
            self.assert_manifest_locked()
        self.objects[Key] = Body

    def get_paginator(self, name: str) -> SimpleNamespace:
        """Provide the current deferred-object inventory to complete unsorted scans."""
        assert name == "list_objects_v2"
        return SimpleNamespace(paginate=lambda **kwargs: [{"Contents": self.listed_objects}])


@pytest.fixture
def gallery_publisher(monkeypatch: pytest.MonkeyPatch) -> GalleryStorage:
    """Use the public report publisher with a shared lock and optional real plotting."""
    client = GalleryStorage()
    lock = threading.Lock()

    transaction = threading.local()

    def assert_manifest_locked() -> None:
        assert transaction.locked, "Manifest access requires the advisory lock"

    client.assert_manifest_locked = assert_manifest_locked

    class Connection:
        def __enter__(self) -> Connection:
            transaction.locked = False
            transaction.statements = []
            return self

        def __exit__(self, *args: Any) -> None:
            if transaction.locked:
                transaction.locked = False
                lock.release()

        @contextmanager
        def cursor(self) -> Iterator[SimpleNamespace]:
            def execute(sql: str, params: tuple[int, ...] | None = None) -> None:
                if sql == "SELECT pg_advisory_xact_lock(%s)":
                    assert transaction.statements == ["SET LOCAL lock_timeout = '120s'"]
                    assert params == (734198266,)
                    lock.acquire()
                    transaction.locked = True
                transaction.statements.append(sql)

            yield SimpleNamespace(execute=execute)

    store = SimpleNamespace(connection=Connection(), close=lambda: None)
    real_render = capture_gallery_render.render

    def render(record: dict[str, Any], boundaries: dict[str, Any], root: Path) -> str:
        client.rendered_records.append(copy.deepcopy(record))
        if client.render_plots:
            return real_render(record, boundaries, root)
        path = root / f"{record['id']}.png"
        path.write_bytes(b"\x89PNG fixture")
        return path.name

    monkeypatch.setenv("MAP_CAPTURE_GALLERY_URI", "s3://test/gallery")
    monkeypatch.setattr(capture_gallery, "s3_client", lambda _: client)
    monkeypatch.setattr(capture_gallery.LiveCatalogStore, "from_env", lambda: store)
    monkeypatch.setattr(
        capture_gallery,
        "load_spatial_boundary_snapshot",
        lambda _: SimpleNamespace(
            revision=client.boundary_revision,
            polygons=SimpleNamespace(vineyard_blocks={}, ugcs_route_boundaries={}),
        ),
    )
    monkeypatch.setattr(capture_gallery_render, "render", render)
    return client
