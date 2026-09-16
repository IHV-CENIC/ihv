"""Cache native West WAL and sender metrics without coupling them to certificate checks."""

from contextlib import closing
import threading
import time

import psycopg2

REPLICAS = ("map-postgis-east", "map-postgis-pacific")


class SourceMetrics:
    """Collect bounded local database observations and serve only fresh complete results."""

    def __init__(self) -> None:
        """Start with no usable observation."""
        self._lock = threading.Lock()
        self._checked_at: float | None = None
        self._body = b""

    def collect(self) -> None:
        """Replace the snapshot, or clear it after a failed database observation.

        Connect through the existing local peer identity. Queries are read-only and have
        a five-second statement limit. Error details never reach the public endpoint.
        """
        try:
            body = self._read_database()
        except Exception:  # noqa: BLE001 - invalidate failures at the collection boundary.
            with self._lock:
                self._checked_at = None
                self._body = b""
        else:
            with self._lock:
                self._checked_at = time.monotonic()
                self._body = body

    def response(self) -> tuple[int, bytes]:
        """Return HTTP 503 after a failed check or ninety seconds without a fresh result."""
        with self._lock:
            if self._checked_at is None or time.monotonic() - self._checked_at > 90:
                return 503, b"# Native source metrics are unavailable.\n"
            return 200, self._body

    @staticmethod
    def _read_database() -> bytes:
        """Read WAL size and the two expected senders without exposing connection details."""
        with closing(
            psycopg2.connect(
                host="/var/run/postgresql",
                user="postgres",
                dbname="postgres",
                connect_timeout=5,
                options="-c statement_timeout=5000 -c default_transaction_read_only=on",
            )
        ) as connection:
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_is_in_recovery(), coalesce(sum(size), 0)::bigint "
                    "FROM pg_ls_waldir()"
                )
                row = cursor.fetchone()
                if row is None:
                    raise RuntimeError("Native source WAL query returned no row")
                recovery, wal_bytes = row
                cursor.execute(
                    "SELECT application_name, state, "
                    "CASE WHEN pg_is_in_recovery() OR replay_lsn IS NULL THEN NULL ELSE "
                    "greatest(pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn), 0)"
                    "::bigint END "
                    "FROM pg_stat_replication WHERE usename = 'streaming_replica' "
                    "AND application_name = ANY(%s)",
                    (list(REPLICAS),),
                )
                senders = cursor.fetchall()
        lines = [
            "# TYPE ihv_map_source_in_recovery gauge",
            f"ihv_map_source_in_recovery {int(recovery)}",
            "# TYPE ihv_map_source_wal_bytes gauge",
            f"ihv_map_source_wal_bytes {wal_bytes}",
            "# TYPE ihv_map_source_sender_connected gauge",
            "# TYPE ihv_map_source_sender_replay_lag_bytes gauge",
        ]
        for replica in REPLICAS:
            matching = [row for row in senders if row[0] == replica]
            healthy = len(matching) == 1 and matching[0][1] == "streaming"
            label = f'{{replica="{replica}"}}'
            lines.append(f"ihv_map_source_sender_connected{label} {int(healthy)}")
            if healthy and matching[0][2] is not None:
                lines.append(f"ihv_map_source_sender_replay_lag_bytes{label} {matching[0][2]}")
        return ("\n".join(lines) + "\n").encode()
