"""Cut external delivery from direct ChirpStack integrations to durable replay."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
from typing import Any, Iterable
from uuid import UUID, uuid4

from dashboard.chirpstack.local_archive.installation_config import (
    DEFAULT_COMPOSE_DIR,
    InstallationPaths,
)
from dashboard.chirpstack.local_archive.repository import ArchiveRepository
from dashboard.chirpstack.local_archive.schema import SCHEMA


DIRECT_KINDS = ("Http", "InfluxDb", "ThingsBoard")


def parse_cutoff(value: str) -> datetime:
    """Parse one timezone-aware verified boundary."""

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("verified cutoff must include a timezone")
    return parsed


def set_replay_enabled(path: Path, *, enabled: bool) -> None:
    """Change only the replay switch in an owner-only archive environment."""

    if not path.is_file():
        raise FileNotFoundError(path)
    if path.stat().st_mode & 0o077:
        raise PermissionError(f"archive environment is not owner-only: {path}")
    lines = path.read_text().splitlines()
    matches = [
        index for index, line in enumerate(lines) if line.startswith("ARCHIVE_REPLAY_ENABLED=")
    ]
    if len(matches) != 1:
        raise ValueError("archive environment must contain one replay switch")
    lines[matches[0]] = f"ARCHIVE_REPLAY_ENABLED={str(enabled).lower()}"
    path.write_text("\n".join(lines) + "\n")
    os.chmod(path, 0o600)


def validate_integration_rows(
    rows: Iterable[tuple[Any, ...]],
    *,
    expected_per_kind: int,
) -> list[tuple[Any, ...]]:
    """Require the complete three-kind application-integration set."""

    materialized = list(rows)
    counts = Counter(str(row[1]) for row in materialized)
    expected = Counter({kind: expected_per_kind for kind in DIRECT_KINDS})
    if counts != expected:
        raise ValueError(f"direct integration inventory changed: {dict(counts)}")
    return materialized


def read_integrations(repository: ArchiveRepository) -> list[tuple[Any, ...]]:
    """Read the exact direct integration rows that a cutover will remove."""

    if repository.core_dsn is None:
        raise ValueError("core PostgreSQL DSN is required for cutover")
    with repository._connect(repository.core_dsn) as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            select application_id, kind, created_at, updated_at, configuration
            from public.application_integration
            where kind = any(%s::text[])
            order by kind, application_id
            """,
            (list(DIRECT_KINDS),),
        )
        return list(cursor)


def backup_integrations(
    repository: ArchiveRepository,
    *,
    cutover_id: UUID,
    rows: Iterable[tuple[Any, ...]],
) -> int:
    """Persist the exact credential-bearing rollback set only in the local database."""

    from psycopg2.extras import Json

    materialized = list(rows)
    with (
        repository._connect(repository.archive_dsn) as connection,
        connection.cursor() as cursor,
    ):
        for application_id, kind, created_at, updated_at, configuration in materialized:
            cursor.execute(
                f"""
                insert into {SCHEMA}.integration_cutover_backups (
                    cutover_id, application_id, kind, created_at, updated_at, configuration
                ) values (%s, %s, %s, %s, %s, %s)
                on conflict (cutover_id, application_id, kind) do nothing
                """,
                (
                    cutover_id,
                    application_id,
                    kind,
                    created_at,
                    updated_at,
                    Json(dict(configuration)),
                ),
            )
        cursor.execute(
            f"""
            select count(*)
            from {SCHEMA}.integration_cutover_backups
            where cutover_id = %s
            """,
            (cutover_id,),
        )
        return int(cursor.fetchone()[0])


def delete_integrations(
    repository: ArchiveRepository,
    *,
    expected_rows: int,
) -> int:
    """Delete only the backed-up direct sink kinds in one checked transaction."""

    if repository.core_dsn is None:
        raise ValueError("core PostgreSQL DSN is required for cutover")
    with repository._connect(repository.core_dsn) as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            select count(*)
            from public.application_integration
            where kind = any(%s::text[])
            """,
            (list(DIRECT_KINDS),),
        )
        found = int(cursor.fetchone()[0])
        if found != expected_rows:
            raise ValueError(
                "direct integration inventory changed: "
                f"expected {expected_rows}, found {found}"
            )
        cursor.execute(
            """
            delete from public.application_integration
            where kind = any(%s::text[])
            """,
            (list(DIRECT_KINDS),),
        )
        return int(cursor.rowcount)


def restore_integrations(repository: ArchiveRepository, *, cutover_id: UUID) -> int:
    """Restore one exact rollback set into ChirpStack's core database."""

    if repository.core_dsn is None:
        raise ValueError("core PostgreSQL DSN is required for rollback")
    with (
        repository._connect(repository.archive_dsn) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            f"""
            select application_id, kind, created_at, updated_at, configuration
            from {SCHEMA}.integration_cutover_backups
            where cutover_id = %s
            order by kind, application_id
            """,
            (cutover_id,),
        )
        rows = list(cursor)
    if not rows:
        raise ValueError(f"no integration backup exists for cutover {cutover_id}")
    from psycopg2.extras import Json

    with repository._connect(repository.core_dsn) as connection, connection.cursor() as cursor:
        for application_id, kind, created_at, updated_at, configuration in rows:
            cursor.execute(
                """
                insert into public.application_integration (
                    application_id, kind, created_at, updated_at, configuration
                ) values (%s, %s, %s, %s, %s)
                on conflict (application_id, kind) do update set
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    configuration = excluded.configuration
                """,
                (
                    application_id,
                    kind,
                    created_at,
                    updated_at,
                    Json(dict(configuration)),
                ),
            )
        return len(rows)


def compose_command(paths: InstallationPaths) -> tuple[str, ...]:
    """Return the base-plus-archive Compose command."""

    return (
        "docker",
        "compose",
        "--file",
        str(paths.base_compose),
        "--file",
        str(paths.overlay),
    )


def run_compose(paths: InstallationPaths, *args: str) -> None:
    """Run one checked Compose lifecycle command."""

    subprocess.run((*compose_command(paths), *args), cwd=paths.compose_dir, check=True)


def require_chirpstack_stopped(paths: InstallationPaths) -> None:
    """Reject a racing cutover while ChirpStack can still enqueue direct writes."""

    result = subprocess.run(
        (*compose_command(paths), "ps", "--status", "running", "--services"),
        cwd=paths.compose_dir,
        check=True,
        capture_output=True,
        text=True,
    )
    if "chirpstack" in result.stdout.splitlines():
        raise ValueError("stop the ChirpStack service before applying a verified cutover")


def apply_database_cutover(
    repository: ArchiveRepository,
    *,
    cutoff: datetime,
    expected_events: int,
    expected_per_kind: int,
) -> dict[str, Any]:
    """Back up direct integrations and close the externally verified ledger."""

    repository.initialize()
    snapshots = repository.snapshot_integrations()
    rows = validate_integration_rows(
        read_integrations(repository),
        expected_per_kind=expected_per_kind,
    )
    cutover_id = uuid4()
    backup_count = backup_integrations(repository, cutover_id=cutover_id, rows=rows)
    if backup_count != len(rows):
        raise ValueError(f"integration backup is incomplete: {backup_count} of {len(rows)}")
    verified_deliveries = repository.mark_verified_through(
        cutoff=cutoff,
        expected_events=expected_events,
    )
    removed = delete_integrations(repository, expected_rows=len(rows))
    return {
        "schema_version": 1,
        "cutover_id": str(cutover_id),
        "verified_through": cutoff.isoformat().replace("+00:00", "Z"),
        "verified_events": expected_events,
        "verified_deliveries": verified_deliveries,
        "configuration_snapshots_refreshed": snapshots,
        "direct_integrations_backed_up": backup_count,
        "direct_integrations_removed": removed,
        "replay_enabled": True,
        "credentials_in_report": False,
    }


def apply_cutover(
    paths: InstallationPaths,
    repository: ArchiveRepository,
    *,
    cutoff: datetime,
    expected_events: int,
    expected_per_kind: int,
) -> dict[str, Any]:
    """Apply the database cutover and start the replay-owned delivery path."""

    require_chirpstack_stopped(paths)
    report = apply_database_cutover(
        repository,
        cutoff=cutoff,
        expected_events=expected_events,
        expected_per_kind=expected_per_kind,
    )
    cutover_id = UUID(str(report["cutover_id"]))
    try:
        set_replay_enabled(paths.environment, enabled=True)
        run_compose(
            paths,
            "up",
            "-d",
            "--force-recreate",
            "chirpstack-local-replay",
            "chirpstack",
        )
    except Exception:
        restore_integrations(repository, cutover_id=cutover_id)
        set_replay_enabled(paths.environment, enabled=False)
        run_compose(paths, "up", "-d", "--force-recreate", "chirpstack")
        raise
    return report


def rollback_database_cutover(
    repository: ArchiveRepository,
    *,
    cutover_id: UUID,
) -> dict[str, Any]:
    """Restore direct integrations without changing container lifecycle or replay state."""

    return {
        "schema_version": 1,
        "cutover_id": str(cutover_id),
        "direct_integrations_restored": restore_integrations(
            repository,
            cutover_id=cutover_id,
        ),
        "credentials_in_report": False,
    }


def rollback_cutover(
    paths: InstallationPaths,
    repository: ArchiveRepository,
    *,
    cutover_id: UUID,
) -> dict[str, Any]:
    """Disable replay and restore one exact direct-integration backup."""

    run_compose(paths, "stop", "chirpstack", "chirpstack-local-replay")
    database_report = rollback_database_cutover(repository, cutover_id=cutover_id)
    set_replay_enabled(paths.environment, enabled=False)
    run_compose(paths, "up", "-d", "--force-recreate", "chirpstack")
    return {
        "schema_version": 1,
        "cutover_id": str(cutover_id),
        "direct_integrations_restored": database_report["direct_integrations_restored"],
        "replay_enabled": False,
        "credentials_in_report": False,
    }


def main() -> int:
    """Apply or roll back the externally audited delivery-owner cutover."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--compose-dir", type=Path, default=DEFAULT_COMPOSE_DIR)
    parser.add_argument("--verified-through")
    parser.add_argument("--expected-events", type=int)
    parser.add_argument("--expected-per-kind", type=int, default=11)
    parser.add_argument("--rollback", type=UUID)
    parser.add_argument("--database-only", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if not args.apply:
        raise ValueError("cutover and rollback require --apply")
    archive_dsn = os.getenv("ARCHIVE_POSTGRES_DSN", "")
    core_dsn = os.getenv("CHIRPSTACK_CORE_POSTGRES_DSN", "")
    if not archive_dsn or not core_dsn:
        raise ValueError("archive and core PostgreSQL DSNs are required")
    compose_dir = args.compose_dir.resolve()
    paths = InstallationPaths(
        compose_dir=compose_dir,
        repo_root=(compose_dir / "local-archive/repo").resolve(),
        backup_root=(compose_dir / "local-archive/backups").resolve(),
    )
    repository = ArchiveRepository(archive_dsn, core_dsn)
    if args.rollback is not None:
        if args.database_only:
            report = rollback_database_cutover(
                repository,
                cutover_id=args.rollback,
            )
        else:
            report = rollback_cutover(paths, repository, cutover_id=args.rollback)
    else:
        if args.verified_through is None or args.expected_events is None:
            raise ValueError("cutover requires --verified-through and --expected-events")
        arguments = {
            "cutoff": parse_cutoff(args.verified_through),
            "expected_events": args.expected_events,
            "expected_per_kind": args.expected_per_kind,
        }
        if args.database_only:
            report = apply_database_cutover(repository, **arguments)
        else:
            report = apply_cutover(paths, repository, **arguments)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report is not None:
        args.report.write_text(rendered)
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DIRECT_KINDS",
    "apply_cutover",
    "apply_database_cutover",
    "backup_integrations",
    "delete_integrations",
    "parse_cutoff",
    "restore_integrations",
    "rollback_database_cutover",
    "set_replay_enabled",
    "validate_integration_rows",
]
