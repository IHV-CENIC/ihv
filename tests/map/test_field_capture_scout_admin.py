"""Keep the Scout User filter behind a verified Better Auth admin role."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from map.field_capture.api_scout_routes import register_scout_routes
from map.field_capture.auth import BetterAuthIdentity


def test_only_admin_role_can_read_other_owners_or_owner_choices() -> None:
    """Never use an unverified query parameter to widen the owner boundary."""

    calls: list[str | None] = []

    class Queries:
        def list_scout_events(self, owner_id: str | None, **_: object) -> list[object]:
            calls.append(owner_id)
            return []

        def list_scout_owners(self) -> list[str]:
            return ["other", "self"]

    identity = BetterAuthIdentity(user_id="self", claims={"role": "user"})
    app = FastAPI()

    def current_identity() -> BetterAuthIdentity:
        return identity

    register_scout_routes(
        app,
        repository=SimpleNamespace(scout_event_queries=Queries()),  # type: ignore[arg-type]
        current_identity=current_identity,
    )
    client = TestClient(app)

    assert not identity.is_admin
    assert client.get("/v1/scout/events").status_code == 200
    assert calls == ["self"]
    assert client.get("/v1/scout/events?user=other").status_code == 404
    assert client.get("/v1/scout/owners").status_code == 404

    identity = BetterAuthIdentity(user_id="self", claims={"role": "user,admin"})
    assert identity.is_admin
    assert client.get("/v1/scout/events").status_code == 200
    assert client.get("/v1/scout/events?user=other").status_code == 200
    assert calls == ["self", None, "other"]
    assert client.get("/v1/scout/owners").json() == {"owners": ["other", "self"]}
