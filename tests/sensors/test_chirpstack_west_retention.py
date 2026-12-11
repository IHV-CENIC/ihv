"""Keep 90 days of complete encrypted ChirpStack sets in versioned West S3."""

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "storage/macos/prune-chirpstack-west-s3.py"
spec = importlib.util.spec_from_file_location("chirpstack_west_retention", SCRIPT)
assert spec and spec.loader
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)


def current_versions(day: str) -> list[tuple[str, str, str, bool]]:
    names = (
        ("chirpstack_integration", f"chirpstack_integration-{day}T080000Z.dump.age"),
        ("chirpstack", f"chirpstack-{day}T081000Z.dump.age"),
        ("chirpstack_state", f"redis-{day}T082000Z.rdb.age"),
        ("chirpstack_state", f"mosquitto-{day}T082100Z.db.age"),
        ("chirpstack_state", f"mosquitto_archive-{day}T082200Z.db.age"),
    )
    return [
        (f"_backups/{group}/{name}", "version-new", name.split("-")[-1].split(".")[0], True)
        for group, name in names
    ]


def test_ninety_day_boundary_and_all_versions() -> None:
    """Remove every version of a key older than 90 days and keep the exact boundary key."""
    now = datetime(2026, 9, 29, 12, tzinfo=timezone.utc)
    versions = current_versions("20260929")
    old = "_backups/chirpstack/" + "chirpstack-20260701T081000Z.dump.age"
    boundary = "_backups/chirpstack/" + "chirpstack-20260701T120000Z.dump.age"
    versions += [
        (old, "old-1", "20260701T081000Z", False),
        (old, "old-2", "20260701T081000Z", True),
    ]
    versions += [(boundary, "boundary", "20260701T120000Z", True)]
    assert retention.plan(versions, now) == [(old, "old-1"), (old, "old-2")]


def test_delete_marker_does_not_make_current_set_complete() -> None:
    """Refuse to prune when a delete marker hides one of today's backups."""
    now = datetime(2026, 9, 29, 12, tzinfo=timezone.utc)
    versions = current_versions("20260929")
    key, version, day, _latest = versions[-1]
    versions[-1] = (key, version, day, False)
    with pytest.raises(ValueError, match="mosquitto_archive"):
        retention.plan(versions, now)


def test_inventory_ignores_only_the_known_privacy_canary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Drop only the known privacy canary from the West inventory and keep backups."""

    def listing(_env: dict[str, str], *_args: str) -> dict:
        prefix = _args[_args.index("--prefix") + 1]
        if prefix.endswith("chirpstack_integration/"):
            return {
                "Versions": [
                    {
                        "Key": prefix + ".private-canary-20260928.age",
                        "VersionId": "canary",
                        "IsLatest": True,
                    },
                    {
                        "Key": prefix + "chirpstack_integration-20260929T080000Z.dump.age",
                        "VersionId": "backup",
                        "IsLatest": True,
                    },
                ]
            }
        return {}

    monkeypatch.setattr(retention, "s3api", listing)
    versions = retention.inventory({})
    assert len(versions) == 1
    assert versions[0][1] == "backup"
