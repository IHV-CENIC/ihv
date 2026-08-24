"""Run bounded Compose commands and verify local-archive rollout state."""

from __future__ import annotations

import json
import subprocess
import time
import tomllib

from dashboard.chirpstack.local_archive.installation_config import InstallationPaths


def compose_command(
    paths: InstallationPaths,
    *arguments: str,
    include_overlay: bool = True,
) -> tuple[str, ...]:
    """Build one base or base-plus-archive Docker Compose command.

    Args:
        paths: Resolved live and repository-owned installation paths.
        *arguments: Docker Compose subcommand and arguments.
        include_overlay: Whether to include the installed local-archive overlay.

    Returns:
        Immutable command arguments suitable for ``subprocess.run``.
    """

    command = ["docker", "compose", "--file", str(paths.base_compose)]
    if include_overlay:
        command.extend(("--file", str(paths.overlay)))
    command.extend(arguments)
    return tuple(command)


def run_compose(
    paths: InstallationPaths,
    *arguments: str,
    input_text: str | None = None,
    capture_output: bool = False,
    include_overlay: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run one checked Docker Compose command in the live checkout.

    Args:
        paths: Resolved live and repository-owned installation paths.
        *arguments: Docker Compose subcommand and arguments.
        input_text: Optional standard input for the subprocess.
        capture_output: Whether to capture standard output and error.
        include_overlay: Whether to include the installed local-archive overlay.

    Returns:
        Completed checked subprocess result.

    Raises:
        subprocess.SubprocessError: If Docker Compose cannot complete successfully.
    """

    return subprocess.run(
        compose_command(paths, *arguments, include_overlay=include_overlay),
        cwd=paths.compose_dir,
        input=input_text,
        text=True,
        check=True,
        capture_output=capture_output,
    )


def run_postgres_sql(paths: InstallationPaths, database: str, sql: str) -> None:
    """Apply checked SQL through the base Compose PostgreSQL service.

    Args:
        paths: Resolved live and repository-owned installation paths.
        database: PostgreSQL database name selected inside the container.
        sql: SQL program supplied on standard input.

    Raises:
        subprocess.SubprocessError: If PostgreSQL rejects the SQL program.
    """

    run_compose(
        paths,
        "exec",
        "-T",
        "postgres",
        "sh",
        "-c",
        f'psql --username "$POSTGRES_USER" --dbname {database} -v ON_ERROR_STOP=1',
        input_text=sql,
        capture_output=True,
        include_overlay=False,
    )


def verify_gateway_qos_config(
    paths: InstallationPaths,
    *,
    service: str,
    config_path: str,
    client_id: str,
) -> None:
    """Require one rendered gateway bridge to use durable QoS-1 MQTT identity.

    Args:
        paths: Resolved live and repository-owned installation paths.
        service: Docker Compose gateway bridge service name.
        config_path: Configuration path inside the service container.
        client_id: Expected persistent MQTT client identity.

    Raises:
        ValueError: If QoS, clean-session policy, or client identity is unsafe.
        subprocess.SubprocessError: If the effective configuration cannot be rendered.
    """

    result = run_compose(
        paths,
        "run",
        "--quiet",
        "--rm",
        "--no-deps",
        service,
        "configfile",
        "--config",
        config_path,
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


def read_archive_status(paths: InstallationPaths) -> dict[str, int]:
    """Read and validate one credential-free archive status summary.

    Args:
        paths: Resolved live and repository-owned installation paths.

    Returns:
        Integer archive, delivery, QoS, and configuration counts.

    Raises:
        ValueError: If the status command does not return an integer-valued JSON object.
        json.JSONDecodeError: If the status command output is not JSON.
        subprocess.SubprocessError: If the archive status command fails.
    """

    result = run_compose(
        paths,
        "exec",
        "-T",
        "chirpstack-local-archive",
        "python",
        "-m",
        "dashboard.chirpstack.local_archive.status",
        capture_output=True,
    )
    value = json.loads(result.stdout)
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and type(item) is int for key, item in value.items()
    ):
        raise ValueError("local archive status returned an invalid summary")
    return value


def wait_for_live_receipts(
    paths: InstallationPaths,
    *,
    baseline: dict[str, int],
    timeout_seconds: int,
) -> dict[str, int]:
    """Wait for fresh application, gateway, and configuration evidence.

    Args:
        paths: Resolved live and repository-owned installation paths.
        baseline: Status summary captured before publishers restart.
        timeout_seconds: Maximum observation interval.

    Returns:
        First status summary proving fresh durable receipts and configuration.

    Raises:
        ValueError: If fresh receipts regress to MQTT QoS 0.
        TimeoutError: If complete live evidence does not arrive in time.
    """

    deadline = time.monotonic() + timeout_seconds
    last: dict[str, int] = {}
    while time.monotonic() < deadline:
        try:
            last = read_archive_status(paths)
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


def wait_for_mqtt_subscription(
    paths: InstallationPaths,
    *,
    timeout_seconds: int,
) -> None:
    """Wait for the archive consumer's persistent MQTT connection event.

    Args:
        paths: Resolved live and repository-owned installation paths.
        timeout_seconds: Maximum log observation interval.

    Raises:
        TimeoutError: If the connection event does not appear in time.
        subprocess.SubprocessError: If Docker Compose log inspection fails.
    """

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        result = run_compose(
            paths,
            "logs",
            "--no-color",
            "--since",
            "30s",
            "chirpstack-local-archive",
            capture_output=True,
        )
        if '"event": "mqtt_connected"' in result.stdout:
            return
        time.sleep(1)
    raise TimeoutError("local archive did not establish its persistent MQTT subscription")


def wait_for_mqtt_bridge(
    paths: InstallationPaths,
    *,
    timeout_seconds: int,
) -> None:
    """Wait for the primary broker's retained QoS-1 archive bridge state.

    Args:
        paths: Resolved live and repository-owned installation paths.
        timeout_seconds: Maximum retained-state observation interval.

    Raises:
        TimeoutError: If the primary broker does not report a connected bridge in time.
    """

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            result = run_compose(
                paths,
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
                capture_output=True,
            )
        except subprocess.SubprocessError:
            time.sleep(1)
            continue
        if result.stdout.strip() == "1":
            return
        time.sleep(1)
    raise TimeoutError("primary MQTT broker did not connect its QoS-1 archive bridge")


__all__ = [
    "compose_command",
    "read_archive_status",
    "run_compose",
    "run_postgres_sql",
    "verify_gateway_qos_config",
    "wait_for_live_receipts",
    "wait_for_mqtt_bridge",
    "wait_for_mqtt_subscription",
]
