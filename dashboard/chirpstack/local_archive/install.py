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
import time
import tomllib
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
    _run_psql(paths, "postgres", _postgres_role_sql(password))
    _run_psql(paths, "chirpstack", _CORE_GRANTS_SQL)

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
    compose = _compose(paths)
    try:
        _run((*compose, "config"), cwd=paths.compose_dir, capture_output=True)
        _verify_gateway_qos_config(
            paths,
            service="chirpstack-gateway-bridge",
            config_path=("/etc/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml"),
            client_id="ihv-gateway-udp",
        )
        _verify_gateway_qos_config(
            paths,
            service="chirpstack-gateway-bridge-basicstation",
            config_path=(
                "/etc/chirpstack-gateway-bridge/"
                "chirpstack-gateway-bridge-basicstation-us915_0.toml"
            ),
            client_id="ihv-gateway-basic",
        )
        _run(
            (*compose, "build", "chirpstack-local-archive", "mosquitto-archive"),
            cwd=paths.compose_dir,
        )
        _run(
            (
                *compose,
                "stop",
                "chirpstack",
                "chirpstack-gateway-bridge",
                "chirpstack-gateway-bridge-basicstation",
            ),
            cwd=paths.compose_dir,
        )
        _run(
            (*compose, "up", "-d", "--force-recreate", "mosquitto-archive"),
            cwd=paths.compose_dir,
        )
        _run(
            (*compose, "up", "-d", "chirpstack-local-archive", "chirpstack-local-replay"),
            cwd=paths.compose_dir,
        )
        _wait_for_mqtt_subscription(paths, timeout_seconds=30)
        _run(
            (*compose, "up", "-d", "--force-recreate", "mosquitto"),
            cwd=paths.compose_dir,
        )
        _wait_for_mqtt_bridge(paths, timeout_seconds=30)
        baseline = _status(paths)
        _run(
            (
                *compose,
                "up",
                "-d",
                "--force-recreate",
                "chirpstack",
                "chirpstack-gateway-bridge",
                "chirpstack-gateway-bridge-basicstation",
            ),
            cwd=paths.compose_dir,
        )
        summary = _wait_for_live_receipts(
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


def _compose(paths: _InstallationPaths) -> tuple[str, ...]:
    return (
        "docker",
        "compose",
        "--file",
        str(paths.base_compose),
        "--file",
        str(paths.overlay),
    )


def _run_psql(paths: _InstallationPaths, database: str, sql: str) -> None:
    command = (
        "docker",
        "compose",
        "--file",
        str(paths.base_compose),
        "exec",
        "-T",
        "postgres",
        "sh",
        "-c",
        f'psql --username "$POSTGRES_USER" --dbname {database} -v ON_ERROR_STOP=1',
    )
    _run(command, cwd=paths.compose_dir, input_text=sql, capture_output=True)


def _run(
    command: tuple[str, ...],
    *,
    cwd: Path,
    input_text: str | None = None,
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        input=input_text,
        text=True,
        check=True,
        capture_output=capture_output,
    )


def _verify_gateway_qos_config(
    paths: _InstallationPaths,
    *,
    service: str,
    config_path: str,
    client_id: str,
) -> None:
    result = _run(
        (
            *_compose(paths),
            "run",
            "--quiet",
            "--rm",
            "--no-deps",
            service,
            "configfile",
            "--config",
            config_path,
        ),
        cwd=paths.compose_dir,
        capture_output=True,
    )
    config = tomllib.loads(result.stdout)
    generic = config["integration"]["mqtt"]["auth"]["generic"]
    if generic.get("qos") != 1:
        raise ValueError(f"{service} effective MQTT QoS is not 1")
    if generic.get("clean_session") is not False:
        raise ValueError(f"{service} effective MQTT clean_session is not false")
    if generic.get("client_id") != client_id:
        raise ValueError(f"{service} effective MQTT client_id is not {client_id}")


def _status(paths: _InstallationPaths) -> dict[str, int]:
    result = _run(
        (
            *_compose(paths),
            "exec",
            "-T",
            "chirpstack-local-archive",
            "python",
            "-m",
            "dashboard.chirpstack.local_archive.status",
        ),
        cwd=paths.compose_dir,
        capture_output=True,
    )
    value = json.loads(result.stdout)
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and isinstance(item, int) for key, item in value.items()
    ):
        raise ValueError("local archive status returned an invalid summary")
    return value


def _wait_for_live_receipts(
    paths: _InstallationPaths,
    *,
    baseline: dict[str, int],
    timeout_seconds: int,
) -> dict[str, int]:
    deadline = time.monotonic() + timeout_seconds
    last: dict[str, int] = {}
    while time.monotonic() < deadline:
        try:
            last = _status(paths)
        except (subprocess.SubprocessError, json.JSONDecodeError, ValueError):
            time.sleep(2)
            continue
        if (
            last.get("application_receipts", 0) > baseline.get("application_receipts", 0)
            and last.get("gateway_frames", 0) > baseline.get("gateway_frames", 0)
            and last.get("configuration_snapshots", 0) > 0
        ):
            if last.get("application_qos0", 0) > baseline.get(
                "application_qos0", 0
            ) or last.get("gateway_qos0", 0) > baseline.get("gateway_qos0", 0):
                raise ValueError("live archive received MQTT QoS-0 messages after hardening")
            return last
        time.sleep(2)
    raise TimeoutError(
        "no live application/gateway receipt and sink-configuration snapshot within "
        f"{timeout_seconds}s: {last}"
    )


def _wait_for_mqtt_subscription(
    paths: _InstallationPaths,
    *,
    timeout_seconds: int,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        result = _run(
            (
                *_compose(paths),
                "logs",
                "--no-color",
                "--since",
                "30s",
                "chirpstack-local-archive",
            ),
            cwd=paths.compose_dir,
            capture_output=True,
        )
        if '"event": "mqtt_connected"' in result.stdout:
            return
        time.sleep(1)
    raise TimeoutError("local archive did not establish its persistent MQTT subscription")


def _wait_for_mqtt_bridge(
    paths: _InstallationPaths,
    *,
    timeout_seconds: int,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            result = _run(
                (
                    *_compose(paths),
                    "exec",
                    "-T",
                    "mosquitto",
                    "mosquitto_sub",
                    "--host",
                    "localhost",
                    "--topic",
                    "$SYS/broker/connection/ihv-archive-bridge/state",
                    "-C",
                    "1",
                    "-W",
                    "3",
                ),
                cwd=paths.compose_dir,
                capture_output=True,
            )
        except subprocess.SubprocessError:
            time.sleep(1)
            continue
        if result.stdout.strip() == "1":
            return
        time.sleep(1)
    raise TimeoutError("primary MQTT broker did not connect its QoS-1 archive bridge")


def _restore_configs(paths: _InstallationPaths, backup: Path) -> None:
    try:
        _run(
            (
                *_compose(paths),
                "stop",
                "chirpstack-local-archive",
                "chirpstack-local-replay",
                "mosquitto-archive",
            ),
            cwd=paths.compose_dir,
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
    base = ("docker", "compose", "--file", str(paths.base_compose))
    _run(
        (
            *base,
            "up",
            "-d",
            "--force-recreate",
            "mosquitto",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
        ),
        cwd=paths.compose_dir,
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
