"""Keep complete recent ChirpStack recovery sets on the Mac."""

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest


SCRIPT = (
    Path(__file__).resolve().parents[2] / "storage/macos/prune-chirpstack-local-backups.py"
)
spec = importlib.util.spec_from_file_location("chirpstack_local_retention", SCRIPT)
assert spec and spec.loader
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)


def fixture_home(home: Path, current_day: str = "20260929") -> Path:
    root = home / "Library/Application Support/IHV"
    names = {
        "chirpstack_integration": f"chirpstack_integration-{current_day}T080000Z.dump.age",
        "chirpstack": f"chirpstack-{current_day}T081000Z.dump.age",
        "redis": f"redis-{current_day}T082000Z.rdb.age",
        "mosquitto": f"mosquitto-{current_day}T082100Z.db.age",
        "mosquitto_archive": f"mosquitto_archive-{current_day}T082200Z.db.age",
    }
    for component, name in names.items():
        if component in ("chirpstack", "chirpstack_integration"):
            directory = root / "archive-backups" / component
        else:
            directory = (
                root
                / "service-state-backups"
                / ("redis" if component == "redis" else "mosquitto")
            )
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).write_bytes(b"encrypted")
    completed = f"{current_day[:4]}-{current_day[4:6]}-{current_day[6:]}T09:00:00+00:00"
    for component, stem in (
        ("chirpstack_integration", "chirpstack-archive"),
        ("chirpstack", "chirpstack-core"),
    ):
        (root / f"{stem}-backup-state.json").write_text(
            json.dumps(
                {"status": "ok", "completed_at": completed, "backup_file": names[component]}
            )
        )
    (root / "chirpstack-service-state-backup-state.json").write_text(
        json.dumps(
            {
                "status": "ok",
                "completed_at": completed,
                "backups": {
                    key: {"backup_file": names[key]}
                    for key in ("redis", "mosquitto", "mosquitto_archive")
                },
            }
        )
    )
    return root


def test_seven_utc_days_retains_boundary_and_current_set(tmp_path: Path) -> None:
    """Prune only files older than seven UTC days and keep the boundary and today's set."""
    root = fixture_home(tmp_path)
    directory = root / "archive-backups/chirpstack_integration"
    old = directory / "chirpstack_integration-20260922T080000Z.dump.age"
    boundary = directory / "chirpstack_integration-20260922T120000Z.dump.age"
    old.write_bytes(b"old encrypted")
    boundary.write_bytes(b"retained encrypted")
    now = datetime(2026, 9, 29, 12, tzinfo=timezone.utc)
    assert retention.plan(tmp_path, now) == [old]
    assert boundary.is_file()


def test_incomplete_daily_set_prevents_pruning(tmp_path: Path) -> None:
    """Prune nothing when the current UTC day has no complete backup receipt."""
    root = fixture_home(tmp_path, current_day="20260928")
    old = root / "archive-backups/chirpstack/chirpstack-20260920T080000Z.dump.age"
    old.write_bytes(b"old encrypted")
    now = datetime(2026, 9, 29, 12, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="current UTC-day receipt"):
        retention.plan(tmp_path, now)
    assert old.is_file()
