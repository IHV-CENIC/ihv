"""Install the local archive into the Mac Studio ChirpStack Compose checkout."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from typing import Any

from dashboard.chirpstack.local_archive.config_edit import (
    patch_chirpstack_config,
    patch_gateway_bridge_config,
    patch_mosquitto_config,
)
from dashboard.chirpstack.local_archive.installation_config import (
    CORE_GRANTS_SQL as _CORE_GRANTS_SQL,
    DEFAULT_BACKUP_ROOT as _DEFAULT_BACKUP_ROOT,
    DEFAULT_COMPOSE_DIR as _DEFAULT_COMPOSE_DIR,
    InstallationPaths as _InstallationPaths,
    environment_text as _environment_text,
    postgres_role_sql as _postgres_role_sql,
)
from dashboard.chirpstack.local_archive import installation_runtime


def install(paths: _InstallationPaths, *, replay_enabled: bool = False) -> dict[str, Any]:
    """Apply the local-only storage stack and verify live MQTT receipts."""

    _validate_paths(paths)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = paths.backup_root / f"{timestamp}-local-archive"
    backup.mkdir(parents=True, mode=0o700)
    os.chmod(backup, 0o700)
    for source in (
        paths.base_compose,
        paths.chirpstack_config,
        paths.gateway_bridge_config,
        paths.gateway_bridge_basicstation_config,
        paths.mosquitto_config,
    ):
        shutil.copy2(source, backup / source.name)
    if paths.overlay.exists():
        shutil.copy2(paths.overlay, backup / paths.overlay.name)
    password = _existing_password(paths.environment) or secrets.token_hex(24)
    _write_secure(
        paths.environment,
        _environment_text(password, replay_enabled=replay_enabled),
    )
    installation_runtime.run_postgres_sql(paths, "postgres", _postgres_role_sql(password))
    installation_runtime.run_postgres_sql(paths, "chirpstack", _CORE_GRANTS_SQL)

    paths.chirpstack_config.write_text(
        patch_chirpstack_config(paths.chirpstack_config.read_text())
    )
    paths.gateway_bridge_config.write_text(
        patch_gateway_bridge_config(
            paths.gateway_bridge_config.read_text(),
            client_id="ihv-gateway-udp",
        )
    )
    paths.gateway_bridge_basicstation_config.write_text(
        patch_gateway_bridge_config(
            paths.gateway_bridge_basicstation_config.read_text(),
            client_id="ihv-gateway-basic",
        )
    )
    paths.mosquitto_config.write_text(
        patch_mosquitto_config(paths.mosquitto_config.read_text())
    )
    shutil.copy2(paths.overlay_source, paths.overlay)
    try:
        installation_runtime.run_compose(paths, "config", capture_output=True)
        installation_runtime.verify_gateway_qos_config(
            paths,
            service="chirpstack-gateway-bridge",
            config_path=("/etc/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml"),
            client_id="ihv-gateway-udp",
        )
        installation_runtime.verify_gateway_qos_config(
            paths,
            service="chirpstack-gateway-bridge-basicstation",
            config_path=(
                "/etc/chirpstack-gateway-bridge/"
                "chirpstack-gateway-bridge-basicstation-us915_0.toml"
            ),
            client_id="ihv-gateway-basic",
        )
        installation_runtime.run_compose(
            paths,
            "build",
            "chirpstack-local-archive",
            "mosquitto-archive",
        )
        installation_runtime.run_compose(
            paths,
            "stop",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
        )
        installation_runtime.run_compose(
            paths,
            "up",
            "-d",
            "--force-recreate",
            "mosquitto-archive",
        )
        installation_runtime.run_compose(
            paths,
            "up",
            "-d",
            "chirpstack-local-archive",
            "chirpstack-local-replay",
        )
        installation_runtime.wait_for_mqtt_subscription(paths, timeout_seconds=30)
        installation_runtime.run_compose(
            paths,
            "up",
            "-d",
            "--force-recreate",
            "mosquitto",
        )
        installation_runtime.wait_for_mqtt_bridge(paths, timeout_seconds=30)
        baseline = installation_runtime.read_archive_status(paths)
        installation_runtime.run_compose(
            paths,
            "up",
            "-d",
            "--force-recreate",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
        )
        summary = installation_runtime.wait_for_live_receipts(
            paths,
            baseline=baseline,
            timeout_seconds=60,
        )
    except Exception:
        _restore_configs(paths, backup)
        raise
    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "host": "ihv-mac-studio",
        "compose_dir": str(paths.compose_dir),
        "backup": str(backup),
        "native_postgresql_integration": True,
        "application_mqtt_archive": True,
        "gateway_mqtt_archive": True,
        "gateway_mqtt_config_explicit": True,
        "gateway_direct_mqtt_forwarder": True,
        "gateway_source_qos": 0,
        "broker_archive_bridge_qos": 1,
        "mqtt_qos": 1,
        "mosquitto_disk_persistence": True,
        "replay_worker_running": True,
        "replay_enabled": replay_enabled,
        "external_sink_requests_during_install": 0,
        "summary": summary,
        "credentials_in_report": False,
    }


def _validate_paths(paths: _InstallationPaths) -> None:
    for path in (
        paths.base_compose,
        paths.chirpstack_config,
        paths.gateway_bridge_config,
        paths.gateway_bridge_basicstation_config,
        paths.mosquitto_config,
        paths.archive_broker_config,
        paths.overlay_source,
    ):
        if not path.is_file():
            raise FileNotFoundError(path)
    if paths.compose_dir.resolve() == Path("/"):
        raise ValueError("compose directory must not be the filesystem root")


def _existing_password(path: Path) -> str | None:
    if not path.exists():
        return None
    if path.stat().st_mode & 0o077:
        raise PermissionError(f"archive environment is not owner-only: {path}")
    for line in path.read_text().splitlines():
        key, separator, value = line.partition("=")
        if key == "LOCAL_ARCHIVE_POSTGRES_PASSWORD" and separator and value:
            if not value.isalnum():
                raise ValueError("existing archive password is not alphanumeric")
            return value
    raise ValueError("existing archive environment has no database password")


def _write_secure(path: Path, content: str) -> None:
    path.write_text(content)
    os.chmod(path, 0o600)


def _restore_configs(paths: _InstallationPaths, backup: Path) -> None:
    try:
        installation_runtime.run_compose(
            paths,
            "stop",
            "chirpstack-local-archive",
            "chirpstack-local-replay",
            "mosquitto-archive",
            capture_output=True,
        )
    except subprocess.SubprocessError:
        pass
    shutil.copy2(backup / paths.chirpstack_config.name, paths.chirpstack_config)
    shutil.copy2(
        backup / paths.gateway_bridge_config.name,
        paths.gateway_bridge_config,
    )
    shutil.copy2(
        backup / paths.gateway_bridge_basicstation_config.name,
        paths.gateway_bridge_basicstation_config,
    )
    shutil.copy2(backup / paths.mosquitto_config.name, paths.mosquitto_config)
    prior_overlay = backup / paths.overlay.name
    if prior_overlay.exists():
        shutil.copy2(prior_overlay, paths.overlay)
    installation_runtime.run_compose(
        paths,
        "up",
        "-d",
        "--force-recreate",
        "mosquitto",
        "chirpstack",
        "chirpstack-gateway-bridge",
        "chirpstack-gateway-bridge-basicstation",
        include_overlay=False,
    )


def main() -> int:
    """Install only when mutation is explicitly requested."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--compose-dir", type=Path, default=_DEFAULT_COMPOSE_DIR)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--backup-root", type=Path, default=_DEFAULT_BACKUP_ROOT)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--enable-replay", action="store_true")
    args = parser.parse_args()
    paths = _InstallationPaths(
        compose_dir=args.compose_dir.resolve(),
        repo_root=args.repo_root.resolve(),
        backup_root=args.backup_root.resolve(),
    )
    if not args.apply:
        _validate_paths(paths)
        print(
            json.dumps(
                {
                    "apply": False,
                    "compose_dir": str(paths.compose_dir),
                    "replay_enabled": args.enable_replay,
                    "external_sink_requests": 0,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    report = install(paths, replay_enabled=args.enable_replay)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report is not None:
        args.report.write_text(rendered)
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["install"]
