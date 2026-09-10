"""Define reusable local archive installation paths and rendered configuration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


DEFAULT_COMPOSE_DIR = Path("/Users/ihv/chirpstack-docker")
DEFAULT_BACKUP_ROOT = Path("/Users/ihv/chirpstack-backups")


@dataclass(frozen=True)
class InstallationPaths:
    """Resolve live and repository-owned local archive installation paths.

    Attributes:
        compose_dir: Live ChirpStack Compose checkout.
        repo_root: Repository bundle containing local archive assets.
        backup_root: Owner-only destination for rollback bundles.
    """

    compose_dir: Path
    repo_root: Path
    backup_root: Path

    @property
    def base_compose(self) -> Path:
        """Return the live base Compose file."""

        return self.compose_dir / "docker-compose.yml"

    @property
    def overlay(self) -> Path:
        """Return the installed local archive Compose overlay."""

        return self.compose_dir / "docker-compose.local-archive.yml"

    @property
    def overlay_source(self) -> Path:
        """Return the repository-owned local archive Compose overlay."""

        return (
            self.repo_root
            / "dashboard/chirpstack/local_archive/docker-compose.local-archive.yml"
        )

    @property
    def chirpstack_config(self) -> Path:
        """Return the live ChirpStack configuration path."""

        return self.compose_dir / "configuration/chirpstack/chirpstack.toml"

    @property
    def mosquitto_config(self) -> Path:
        """Return the live primary Mosquitto configuration path."""

        return self.compose_dir / "configuration/mosquitto/config/mosquitto.conf"

    @property
    def gateway_bridge_config(self) -> Path:
        """Return the live UDP gateway bridge configuration path."""

        return (
            self.compose_dir
            / "configuration/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml"
        )

    @property
    def gateway_bridge_basicstation_config(self) -> Path:
        """Return the live Basic Station gateway bridge configuration path."""

        return (
            self.compose_dir / "configuration/chirpstack-gateway-bridge/"
            "chirpstack-gateway-bridge-basicstation-us915_0.toml"
        )

    @property
    def environment(self) -> Path:
        """Return the owner-only local archive environment path."""

        return self.compose_dir / ".env.local-archive"

    @property
    def archive_broker_config(self) -> Path:
        """Return the repository-owned private broker configuration path."""

        return self.repo_root / "dashboard/chirpstack/local_archive/mosquitto-archive.conf"


def environment_text(
    password: str, *, replay_enabled: bool = False, thingsboard_api_key: str = ""
) -> str:
    """Render owner-only local credentials with an explicit replay policy.

    Args:
        password: Alphanumeric PostgreSQL role password.
        replay_enabled: Whether external archive replay starts enabled.
        thingsboard_api_key: Tenant key required for ThingsBoard storage verification.

    Returns:
        Newline-terminated environment-file content.
    """

    if any(character in thingsboard_api_key for character in "\r\n$\"'\\ "):
        raise ValueError("ThingsBoard API key contains unsafe environment characters")
    archive_dsn = (
        f"postgresql://chirpstack_integration:{password}@"
        "postgres/chirpstack_integration?sslmode=disable"
    )
    core_dsn = (
        f"postgresql://chirpstack_integration:{password}@postgres/chirpstack?sslmode=disable"
    )
    return "\n".join(
        (
            f"LOCAL_ARCHIVE_POSTGRES_PASSWORD={password}",
            f"ARCHIVE_POSTGRES_DSN={archive_dsn}",
            f"CHIRPSTACK_CORE_POSTGRES_DSN={core_dsn}",
            f"ARCHIVE_REPLAY_ENABLED={str(replay_enabled).lower()}",
            f"ARCHIVE_THINGSBOARD_API_KEY={thingsboard_api_key}",
            "ARCHIVE_REPLAY_SINKS=thingsboard,influxdb,postgres_http",
            "ARCHIVE_REPLAY_BATCH_SIZE=100",
            "ARCHIVE_REPLAY_LEASE_SECONDS=120",
            "ARCHIVE_REPLAY_INTERVAL_SECONDS=30",
            "MQTT_HOST=mosquitto-archive",
            "MQTT_PORT=1883",
            "MQTT_ARCHIVE_CLIENT_ID=ihv-local-archive",
            "",
        )
    )


def postgres_role_sql(password: str) -> str:
    """Render idempotent role/database setup without broad core-schema access.

    Args:
        password: Alphanumeric PostgreSQL role password.

    Returns:
        PostgreSQL role and database setup commands.

    Raises:
        ValueError: If the password is empty or not alphanumeric.
    """

    if not password or not password.isalnum():
        raise ValueError("generated archive password must be alphanumeric")
    return f"""
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'chirpstack_integration') then
        create role chirpstack_integration login;
    end if;
end
$$;
alter role chirpstack_integration password '{password}';
grant connect on database chirpstack to chirpstack_integration;
select 'create database chirpstack_integration owner chirpstack_integration'
where not exists (
    select 1 from pg_database where datname = 'chirpstack_integration'
)\\gexec
grant connect on database chirpstack_integration to chirpstack_integration;
""".lstrip()


CORE_GRANTS_SQL = """
grant usage on schema public to chirpstack_integration;
grant select (dev_eui, application_id, variables)
on public.device to chirpstack_integration;
grant select (application_id, kind, created_at, updated_at, configuration)
on public.application_integration to chirpstack_integration;
""".lstrip()


__all__ = [
    "CORE_GRANTS_SQL",
    "DEFAULT_BACKUP_ROOT",
    "DEFAULT_COMPOSE_DIR",
    "InstallationPaths",
    "environment_text",
    "postgres_role_sql",
]
