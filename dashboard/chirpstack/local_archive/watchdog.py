"""Monitor the Mac Studio ChirpStack archive and emit transition-based email alerts."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Mapping, Sequence
import urllib.request

from scripts import k8s_failure_alert_smtp
from scripts.send_k8s_failure_alert import main as send_failure_alert


DEFAULT_COMPOSE_DIRECTORY = "/Users/ihv/chirpstack-docker"
DEFAULT_QOS_CUTOFF = "2026-08-21T05:12:20Z"
DEFAULT_HEARTBEAT_URL = (
    "https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration/watchdog-heartbeat"
)
MONITORED_SERVICES = (
    "mosquitto",
    "mosquitto-archive",
    "chirpstack-local-archive",
    "chirpstack-local-replay",
    "postgres",
)
DISK_PATHS = {
    "mosquitto": "/mosquitto/data",
    "mosquitto-archive": "/mosquitto/data",
    "postgres": "/var/lib/postgresql/data",
}


@dataclass(frozen=True)
class CheckResult:
    """One stable watchdog check and its current health."""

    name: str
    ok: bool
    summary: str
    details: Mapping[str, Any]


@dataclass(frozen=True)
class WatchdogConfig:
    """Validated local paths and health thresholds."""

    compose_directory: Path
    compose_files: tuple[Path, ...]
    qos_cutoff: str
    receipt_max_age_seconds: float
    backlog_max_age_seconds: float
    backlog_max_count: int
    disk_max_percent: int
    command_timeout_seconds: int
    observation_state_file: Path
    alert_state_file: Path
    heartbeat_url: str
    heartbeat_token: str
    heartbeat_timeout_seconds: int

    @classmethod
    def from_environment(cls) -> "WatchdogConfig":
        """Build watchdog configuration from environment variables."""

        compose_directory = Path(
            os.environ.get("IHV_ARCHIVE_COMPOSE_DIRECTORY", DEFAULT_COMPOSE_DIRECTORY)
        )
        compose_files_value = os.environ.get("IHV_ARCHIVE_COMPOSE_FILES", "").strip()
        compose_files = (
            tuple(Path(value) for value in compose_files_value.split(":") if value)
            if compose_files_value
            else (
                compose_directory / "docker-compose.yml",
                compose_directory / "docker-compose.local-archive.yml",
            )
        )
        state_directory = Path(
            os.environ.get(
                "IHV_ARCHIVE_WATCHDOG_STATE_DIRECTORY",
                str(Path.home() / "Library/Application Support/IHV"),
            )
        )
        qos_cutoff = os.environ.get("IHV_ARCHIVE_QOS_CUTOFF", DEFAULT_QOS_CUTOFF)
        _parse_timestamp(qos_cutoff)
        return cls(
            compose_directory=compose_directory,
            compose_files=compose_files,
            qos_cutoff=qos_cutoff,
            receipt_max_age_seconds=_positive_float(
                "IHV_ARCHIVE_RECEIPT_MAX_AGE_SECONDS", 180
            ),
            backlog_max_age_seconds=_positive_float(
                "IHV_ARCHIVE_BACKLOG_MAX_AGE_SECONDS", 300
            ),
            backlog_max_count=_positive_int("IHV_ARCHIVE_BACKLOG_MAX_COUNT", 300),
            disk_max_percent=_bounded_percent("IHV_ARCHIVE_DISK_MAX_PERCENT", 85),
            command_timeout_seconds=_positive_int(
                "IHV_ARCHIVE_WATCHDOG_COMMAND_TIMEOUT_SECONDS", 15
            ),
            observation_state_file=state_directory / "chirpstack-watchdog-observations.json",
            alert_state_file=state_directory / "chirpstack-watchdog-alerts.json",
            heartbeat_url=os.environ.get(
                "IHV_ARCHIVE_HEARTBEAT_URL", DEFAULT_HEARTBEAT_URL
            ).strip(),
            heartbeat_token=_required_environment("IHV_ARCHIVE_HEARTBEAT_TOKEN"),
            heartbeat_timeout_seconds=_positive_int(
                "IHV_ARCHIVE_HEARTBEAT_TIMEOUT_SECONDS", 15
            ),
        )


class CommandRunner:
    """Run bounded local commands and return their standard output."""

    def __init__(self, *, cwd: Path, timeout_seconds: int) -> None:
        self.cwd = cwd
        self.timeout_seconds = timeout_seconds

    def run(self, command: Sequence[str]) -> str:
        """Run one command or raise a credential-free failure."""

        result = subprocess.run(
            list(command),
            cwd=self.cwd,
            check=False,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "no command output"
            raise RuntimeError(
                f"command {command[0]!r} exited {result.returncode}: {detail[-1000:]}"
            )
        return result.stdout.strip()


def _positive_float(name: str, default: float) -> float:
    value = float(os.environ.get(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _required_environment(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _positive_int(name: str, default: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


def _bounded_percent(name: str, default: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= 100:
        raise ValueError(f"{name} must be between 1 and 100")
    return value


def _parse_timestamp(value: str) -> datetime:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError("IHV_ARCHIVE_QOS_CUTOFF must include a timezone")
    return parsed.astimezone(timezone.utc)


def _compose_command(config: WatchdogConfig, *arguments: str) -> list[str]:
    command = ["docker", "compose"]
    for compose_file in config.compose_files:
        command.extend(("-f", str(compose_file)))
    command.extend(arguments)
    return command


def _load_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _write_json_object(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def _inspect_services(
    config: WatchdogConfig, runner: CommandRunner
) -> dict[str, Mapping[str, Any]]:
    ids = runner.run(_compose_command(config, "ps", "-q", *MONITORED_SERVICES)).splitlines()
    if not ids:
        raise RuntimeError("Docker Compose returned no monitored containers")
    inspected = json.loads(runner.run(("docker", "inspect", *ids)))
    services: dict[str, Mapping[str, Any]] = {}
    for container in inspected:
        labels = container.get("Config", {}).get("Labels", {})
        service = labels.get("com.docker.compose.service")
        if service in MONITORED_SERVICES:
            services[str(service)] = container
    return services


def _service_check(
    services: Mapping[str, Mapping[str, Any]], service: str, name: str
) -> CheckResult:
    container = services.get(service, {})
    state = container.get("State", {}) if isinstance(container, Mapping) else {}
    running = bool(state.get("Running"))
    status = str(state.get("Status", "missing"))
    return CheckResult(
        name=name,
        ok=running,
        summary=f"{service} is {status}",
        details={"service": service, "running": running, "status": status},
    )


def _bridge_check(config: WatchdogConfig, runner: CommandRunner) -> CheckResult:
    topic = "$SYS/broker/connection/ihv-archive-bridge/state"
    output = runner.run(
        _compose_command(
            config,
            "exec",
            "-T",
            "mosquitto",
            "mosquitto_sub",
            "-h",
            "localhost",
            "-t",
            topic,
            "-C",
            "1",
            "-W",
            "5",
        )
    )
    state = output.splitlines()[-1].strip() if output else ""
    return CheckResult(
        name="mqtt-bridge",
        ok=state == "1",
        summary=f"primary-to-private bridge state is {state or 'missing'}",
        details={"topic": topic, "state": state or None},
    )


DATABASE_SNAPSHOT_SQL = """
select json_build_object(
  'application_age_seconds', coalesce(extract(epoch from now() - max(captured_at)), -1),
  'gateway_age_seconds', coalesce((
    select extract(epoch from now() - max(captured_at))
    from ihv_archive.gateway_frames
  ), -1),
  'application_qos0_after_cutoff', count(*) filter (
    where mqtt_qos = 0 and captured_at >= '__QOS_CUTOFF__'::timestamptz
  ),
  'gateway_qos0_after_cutoff', (
    select count(*) from ihv_archive.gateway_frames
    where mqtt_qos = 0 and captured_at >= '__QOS_CUTOFF__'::timestamptz
  ),
  'pending', (select count(*) from ihv_archive.deliveries where status = 'pending'),
  'in_progress', (select count(*) from ihv_archive.deliveries where status = 'in_progress'),
  'blocked', (select count(*) from ihv_archive.deliveries where status = 'blocked'),
  'outstanding', (
    select count(*) from ihv_archive.deliveries
    where status in ('pending', 'in_progress', 'blocked')
  ),
  'oldest_outstanding_age_seconds', coalesce((
    select extract(epoch from now() - min(created_at))
    from ihv_archive.deliveries
    where status in ('pending', 'in_progress', 'blocked')
  ), 0)
) from ihv_archive.application_events;
""".strip()


def _database_snapshot(
    config: WatchdogConfig, runner: CommandRunner
) -> dict[str, float | int]:
    sql = DATABASE_SNAPSHOT_SQL.replace("__QOS_CUTOFF__", config.qos_cutoff)
    output = runner.run(
        _compose_command(
            config,
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            (
                'psql -X -A -t --username "$POSTGRES_USER" '
                '--dbname chirpstack_integration --command "$1"'
            ),
            "watchdog-psql",
            sql,
        )
    )
    value = json.loads(output)
    if not isinstance(value, dict):
        raise RuntimeError("archive database snapshot was not a JSON object")
    return {str(key): number for key, number in value.items()}


def _receipt_check(snapshot: Mapping[str, Any], kind: str, maximum: float) -> CheckResult:
    age = float(snapshot[f"{kind}_age_seconds"])
    ok = 0 <= age <= maximum
    return CheckResult(
        name=f"{kind}-receipt-freshness",
        ok=ok,
        summary=f"latest {kind} receipt is {age:.1f}s old (limit {maximum:.0f}s)",
        details={"age_seconds": age, "maximum_age_seconds": maximum},
    )


def _qos_check(snapshot: Mapping[str, Any], cutoff: str) -> CheckResult:
    application = int(snapshot["application_qos0_after_cutoff"])
    gateway = int(snapshot["gateway_qos0_after_cutoff"])
    return CheckResult(
        name="post-rollout-qos",
        ok=application == 0 and gateway == 0,
        summary=(
            f"QoS-0 receipts since {cutoff}: application={application}, gateway={gateway}"
        ),
        details={
            "cutoff": cutoff,
            "application_qos0": application,
            "gateway_qos0": gateway,
        },
    )


def _backlog_check(snapshot: Mapping[str, Any], config: WatchdogConfig) -> CheckResult:
    pending = int(snapshot["pending"])
    in_progress = int(snapshot["in_progress"])
    blocked = int(snapshot["blocked"])
    outstanding = int(snapshot["outstanding"])
    oldest = float(snapshot["oldest_outstanding_age_seconds"])
    ok = (
        blocked == 0
        and outstanding <= config.backlog_max_count
        and oldest <= config.backlog_max_age_seconds
    )
    return CheckResult(
        name="delivery-backlog",
        ok=ok,
        summary=(
            f"deliveries pending={pending}, in_progress={in_progress}, blocked={blocked}, "
            f"outstanding={outstanding}, oldest={oldest:.1f}s"
        ),
        details={
            "pending": pending,
            "in_progress": in_progress,
            "blocked": blocked,
            "outstanding": outstanding,
            "oldest_age_seconds": oldest,
            "maximum_count": config.backlog_max_count,
            "maximum_age_seconds": config.backlog_max_age_seconds,
        },
    )


def _restart_check(
    services: Mapping[str, Mapping[str, Any]], previous: Mapping[str, Any]
) -> tuple[CheckResult, dict[str, int], dict[str, str]]:
    current = {
        service: int(container.get("RestartCount", 0))
        for service, container in services.items()
    }
    current_ids = {
        service: str(container.get("Id", "")) for service, container in services.items()
    }
    previous_counts = previous.get("restart_counts", {})
    previous_ids = previous.get("container_ids", {})
    increases = {
        service: {"previous": int(previous_counts[service]), "current": count}
        for service, count in current.items()
        if service in previous_counts and count > int(previous_counts[service])
    }
    replacements = {
        service: {"previous": str(previous_ids[service]), "current": container_id}
        for service, container_id in current_ids.items()
        if previous_ids.get(service) and container_id != previous_ids[service]
    }
    baseline = not bool(previous_counts)
    summary = (
        "restart-count baseline recorded"
        if baseline
        else (
            "no container restarts or replacements"
            if not increases and not replacements
            else (
                f"restart increases={json.dumps(increases, sort_keys=True)}, "
                f"replacements={json.dumps(replacements, sort_keys=True)}"
            )
        )
    )
    return (
        CheckResult(
            name="container-restarts",
            ok=not increases and not replacements,
            summary=summary,
            details={
                "current": current,
                "increases": increases,
                "replacements": replacements,
                "baseline": baseline,
            },
        ),
        current,
        current_ids,
    )


def _parse_disk_percent(output: str) -> int:
    fields = output.splitlines()[-1].split()
    percentages = [field for field in fields if field.endswith("%")]
    if not percentages:
        raise RuntimeError(f"could not parse disk utilization from: {output[-500:]}")
    return int(percentages[-1][:-1])


def _disk_check(config: WatchdogConfig, runner: CommandRunner) -> CheckResult:
    usage = shutil.disk_usage(config.compose_directory)
    percentages = {"host": round(usage.used / usage.total * 100)}
    for service, path in DISK_PATHS.items():
        percentages[service] = _parse_disk_percent(
            runner.run(_compose_command(config, "exec", "-T", service, "df", "-Pk", path))
        )
    over = {
        name: value for name, value in percentages.items() if value >= config.disk_max_percent
    }
    return CheckResult(
        name="disk-utilization",
        ok=not over,
        summary=(
            f"disk utilization {json.dumps(percentages, sort_keys=True)}; "
            f"alert threshold {config.disk_max_percent}%"
        ),
        details={"percentages": percentages, "threshold_percent": config.disk_max_percent},
    )


def collect_checks(config: WatchdogConfig, runner: CommandRunner) -> list[CheckResult]:
    """Collect every required runtime, receipt, delivery, restart, and disk check."""

    services = _inspect_services(config, runner)
    previous = _load_json_object(config.observation_state_file)
    snapshot = _database_snapshot(config, runner)
    restart_check, restart_counts, container_ids = _restart_check(services, previous)
    checks = [
        _service_check(services, "mosquitto", "primary-broker-process"),
        _service_check(services, "mosquitto-archive", "private-broker-process"),
        _service_check(services, "chirpstack-local-archive", "archive-consumer-process"),
        _service_check(services, "chirpstack-local-replay", "replay-worker-process"),
        _bridge_check(config, runner),
        _receipt_check(snapshot, "application", config.receipt_max_age_seconds),
        _receipt_check(snapshot, "gateway", config.receipt_max_age_seconds),
        _qos_check(snapshot, config.qos_cutoff),
        _backlog_check(snapshot, config),
        restart_check,
        _disk_check(config, runner),
    ]
    _write_json_object(
        config.observation_state_file,
        {
            "version": 1,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "restart_counts": restart_counts,
            "container_ids": container_ids,
        },
    )
    return checks


def _publish_heartbeat(config: WatchdogConfig, checks: Sequence[CheckResult]) -> CheckResult:
    observed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    failed_checks = [check.name for check in checks if not check.ok]
    body = json.dumps(
        {
            "watchdogId": "chirpstack-archive",
            "time": observed_at,
            "healthy": not failed_checks,
            "failedChecks": failed_checks,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    request = urllib.request.Request(
        config.heartbeat_url,
        data=body,
        method="POST",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {config.heartbeat_token}",
            "Content-Type": "application/json",
            "User-Agent": "ihv-chirpstack-archive-watchdog/1",
        },
    )
    try:
        with urllib.request.urlopen(
            request, timeout=config.heartbeat_timeout_seconds
        ) as response:
            status_code = response.status
        if status_code != 204:
            raise RuntimeError(f"heartbeat endpoint returned HTTP {status_code}")
        return CheckResult(
            "external-heartbeat",
            True,
            "cluster heartbeat accepted with HTTP 204",
            {"observed_at": observed_at, "status_code": status_code},
        )
    except Exception as exc:
        return CheckResult(
            "external-heartbeat",
            False,
            f"cluster heartbeat failed: {type(exc).__name__}: {exc}",
            {"observed_at": observed_at, "error_type": type(exc).__name__},
        )


def _send_check(config: WatchdogConfig, check: CheckResult) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as details:
        json.dump(asdict(check), details, indent=2, sort_keys=True)
        details.write("\n")
        details.flush()
        send_failure_alert(
            [
                "chirpstack-archive-watchdog",
                check.name,
                "ihv-mac-studio",
                "--status",
                "ok" if check.ok else "failing",
                "--reason",
                check.summary,
                "--exit-code",
                "0" if check.ok else "1",
                "--details-file",
                details.name,
                "--state-file",
                str(config.alert_state_file),
            ]
        )


def _configure_alert_environment() -> None:
    os.environ["FAILURE_ALERT_STATE_BACKEND"] = "file"
    os.environ["SEND_RECOVERY_ALERTS"] = "1"
    os.environ.setdefault("POD_NAME", "ihv-mac-studio")
    os.environ.setdefault("ALERT_EMAIL_SUBJECT_PREFIX", "[IHV Mac Studio]")


def _validate_alert_delivery(config: WatchdogConfig) -> int:
    with tempfile.TemporaryDirectory(prefix="ihv-watchdog-alert-") as state_directory:
        validation_config = WatchdogConfig(
            **{
                **asdict(config),
                "alert_state_file": Path(state_directory) / "alerts.json",
            }
        )
        failure = CheckResult(
            "alert-delivery-validation",
            False,
            "intentional watchdog failure/recovery email-path validation",
            {"synthetic": True},
        )
        _send_check(validation_config, failure)
        _send_check(
            validation_config,
            CheckResult(
                failure.name,
                True,
                "intentional watchdog email-path validation recovered",
                {"synthetic": True},
            ),
        )
    print(json.dumps({"alert_delivery_validation": "failure-and-recovery-sent"}))
    return 0


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-alert-delivery",
        action="store_true",
        help="send an isolated intentional failure/recovery pair through SMTP",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one watchdog observation and update transition-aware alert state."""

    args = _parse_args(argv)
    config = WatchdogConfig.from_environment()
    _configure_alert_environment()
    missing = k8s_failure_alert_smtp.missing_required_environment()
    if missing:
        raise RuntimeError("watchdog SMTP environment is incomplete: " + ", ".join(missing))
    if args.validate_alert_delivery:
        return _validate_alert_delivery(config)

    runner = CommandRunner(
        cwd=config.compose_directory,
        timeout_seconds=config.command_timeout_seconds,
    )
    try:
        checks = collect_checks(config, runner)
    except Exception as exc:
        runtime = CheckResult(
            "watchdog-runtime",
            False,
            f"watchdog collection failed: {type(exc).__name__}: {exc}",
            {"error_type": type(exc).__name__, "error": str(exc)},
        )
        _send_check(config, runtime)
        print(json.dumps({"healthy": False, "checks": [asdict(runtime)]}, sort_keys=True))
        return 1

    _send_check(
        config,
        CheckResult(
            "watchdog-runtime",
            True,
            "watchdog collection completed",
            {"check_count": len(checks)},
        ),
    )
    for check in checks:
        _send_check(config, check)
    checks.append(_publish_heartbeat(config, checks))
    healthy = all(check.ok for check in checks)
    print(
        json.dumps(
            {
                "healthy": healthy,
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "checks": [asdict(check) for check in checks],
            },
            sort_keys=True,
        )
    )
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
