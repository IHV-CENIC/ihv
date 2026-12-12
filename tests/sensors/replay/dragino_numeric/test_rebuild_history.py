"""Test Dragino numeric artifact construction and guarded Influx mutation."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from sensors.replay.dragino_numeric import artifact as numeric_artifact
from sensors.replay.dragino_numeric import mutation as numeric_mutation
from sensors.replay.dragino_numeric.mutation import (
    DraginoMutationSettings,
    apply_numeric_history,
    replay_numeric_history,
)
from sensors.replay.dragino_numeric.planning import numeric_line, plan_numeric_packet
from sensors.replay.fleet.packets import ChirpStackTarget, SourceValue
from sensors.transport.http_transport import HttpResponse


TARGET = ChirpStackTarget("soil-app", "SE01-LS-1", "a840410000000001")


class _FakeConnection:
    """Record whether an artifact worker closes its source connection."""

    def __init__(self) -> None:
        """Initialize an open fake connection."""

        self.closed = False

    def close(self) -> None:
        """Record the required worker cleanup."""

        self.closed = True


def _artifact_settings(
    tmp_path: Path,
    *,
    applied: bool = False,
) -> DraginoMutationSettings:
    """Create a verified one-line artifact and its workflow-state report."""

    artifact = tmp_path / "numeric.lp.gz"
    with gzip.open(artifact, "wb") as output:
        output.write(b"soil value=1.0 1000000000\n")
    report = tmp_path / "numeric-report.json"
    report.write_text(
        json.dumps(
            {
                "apply": applied,
                "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                "line_count": 1,
                "measurements": {"soil": 1},
                "window_start": "2026-01-01T00:00:00.000Z",
                "window_end": "2026-01-01T00:00:01.000Z",
            }
        ),
        encoding="utf-8",
    )
    return DraginoMutationSettings(
        influx_url="http://primary:8086",
        standby_url="http://standby:8086",
        org="Iron Horse Vineyards",
        bucket="ihv",
        batch_lines=10,
        delete_timeout=1_800,
        output=artifact,
        report=report,
    )


def test_numeric_line_requires_numeric_thingsboard_storage() -> None:
    """Render the canonical float schema and reject a historical string split."""

    assert numeric_line(
        TARGET,
        source_key="data_temp_SOIL",
        source_value=SourceValue(12, "integer"),
        f_port="2",
        timestamp_ns=1_000_000_000,
    ).endswith("value=12.0 1000000000")

    with pytest.raises(ValueError, match="numeric schema source used ThingsBoard string"):
        numeric_line(
            TARGET,
            source_key="data_temp_SOIL",
            source_value=SourceValue("12.0", "string"),
            f_port="2",
            timestamp_ns=1_000_000_000,
        )


def test_numeric_packet_plan_selects_canonical_or_thingsboard_timestamp() -> None:
    """Keep frame-counter timestamp admission and numeric-field filtering deterministic."""

    values = {
        "data_temp_SOIL": SourceValue(12.5, "float"),
        "data_status": SourceValue("ignored", "string"),
        "f_cnt": SourceValue(42, "integer"),
        "f_port": SourceValue(2, "integer"),
    }
    canonical_ns = 1_000_000_123

    canonical = plan_numeric_packet(
        TARGET,
        timestamp_ms=1_000,
        values=values,
        frame_times={(TARGET.device_name, 42): [canonical_ns]},
    )
    fallback = plan_numeric_packet(
        TARGET,
        timestamp_ms=1_000,
        values=values,
        frame_times={},
    )

    assert canonical is not None
    assert canonical.timestamp_source == "canonical_influx"
    assert [line.measurement for line in canonical.lines] == [
        "device_frmpayload_data_temp_SOIL"
    ]
    assert canonical.lines[0].line.endswith(f" {canonical_ns}")
    assert fallback is not None
    assert fallback.timestamp_source == "thingsboard"
    assert fallback.lines[0].line.endswith(" 1000000000")


def test_numeric_artifact_joins_target_parts_in_canonical_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep concurrent source reads ordered by the supplied canonical target list."""

    second_target = ChirpStackTarget(
        "soil-app",
        "SE01-LS-2",
        "a840410000000002",
    )
    connections: list[_FakeConnection] = []

    def connection_factory() -> _FakeConnection:
        connection = _FakeConnection()
        connections.append(connection)
        return connection

    def rows(
        _connection: _FakeConnection,
        *,
        device_id: str,
        **_kwargs,
    ) -> list[tuple[str, int, object, object, object, object]]:
        value = 1.5 if device_id == "tb-1" else 2.5
        return [
            ("data_temp_SOIL", 1_000, value, None, None, None),
            ("f_cnt", 1_000, None, 42, None, None),
            ("f_port", 1_000, None, 2, None, None),
        ]

    monkeypatch.setattr(numeric_artifact, "stream_numeric_rows", rows)
    output = tmp_path / "numeric.lp.gz"

    counts = numeric_artifact.assemble_numeric_artifact(
        output,
        numeric_artifact.NumericArtifactPlan(
            targets=(TARGET, second_target),
            matches={TARGET: "tb-1", second_target: "tb-2"},
            source_keys={1: "data_temp_SOIL", 2: "f_cnt", 3: "f_port"},
            start_ms=0,
            end_ms=2000,
            frames={},
        ),
        connection_factory=connection_factory,
    )

    with gzip.open(output, "rt", encoding="utf-8") as artifact:
        lines = artifact.readlines()
    assert "device_name=SE01-LS-1" in lines[0]
    assert "device_name=SE01-LS-2" in lines[1]
    assert counts["line_count"] == 2
    assert counts["thingsboard_timestamp_points"] == 2
    assert counts["measurement:device_frmpayload_data_temp_SOIL"] == 2
    assert all(connection.closed for connection in connections)
    assert not list(tmp_path.glob("*.part.gz"))


def test_numeric_artifact_cleans_failed_target_part(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Remove partial gzip members and close the worker connection after source failure."""

    connection = _FakeConnection()

    def rows(*_args, **_kwargs):
        raise ValueError("source failed")

    monkeypatch.setattr(numeric_artifact, "stream_numeric_rows", rows)
    output = tmp_path / "numeric.lp.gz"

    with pytest.raises(ValueError, match="source failed"):
        numeric_artifact.assemble_numeric_artifact(
            output,
            numeric_artifact.NumericArtifactPlan(
                targets=(TARGET,),
                matches={TARGET: "tb-1"},
                source_keys={1: "data_temp_SOIL"},
                start_ms=0,
                end_ms=2000,
                frames={},
            ),
            connection_factory=lambda: connection,
        )

    assert connection.closed is True
    assert not output.exists()
    assert not list(tmp_path.glob("*.part.gz"))


def test_apply_deletes_both_replicas_before_writing_verified_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep destructive ordering and evidence behind report/hash admission."""

    settings = _artifact_settings(tmp_path)
    requests: list[tuple[str, str]] = []

    def post(
        endpoint: str,
        *,
        token: str,
        payload: bytes,
        content_type: str,
        timeout: int,
    ) -> HttpResponse:
        del token, payload, timeout
        assert content_type == "application/json"
        requests.append((endpoint, "delete"))
        return HttpResponse(204, b"")

    def write(
        base_url: str,
        *,
        token: str,
        org: str,
        bucket: str,
        payload: bytes,
        timeout: int,
        description: str,
    ) -> int:
        del token, org, bucket, payload, timeout, description
        requests.append((base_url, "line-write"))
        return 204

    monkeypatch.setattr(numeric_mutation, "post_payload", post)
    monkeypatch.setattr(numeric_mutation, "write_bucket_lines", write)

    result = apply_numeric_history(settings, "secret")

    assert requests[0][0].startswith(f"{settings.influx_url}/api/v2/delete?")
    assert requests[1][0].startswith(f"{settings.standby_url}/api/v2/delete?")
    assert all(operation == "delete" for _, operation in requests[:2])
    assert requests[2] == (settings.influx_url, "line-write")
    assert result["apply"] is True
    assert result["written_line_count"] == 1
    assert result["delete_statuses"] == {"soil": {"primary": 204, "standby": 204}}


def test_artifact_hash_mismatch_prevents_any_mutation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject changed artifact bytes before issuing a delete or write request."""

    settings = _artifact_settings(tmp_path)
    settings.output.write_bytes(b"tampered")
    monkeypatch.setattr(
        numeric_mutation,
        "post_payload",
        lambda *_args, **_kwargs: pytest.fail("mutation must remain unreachable"),
    )
    monkeypatch.setattr(
        numeric_mutation,
        "write_bucket_lines",
        lambda *_args, **_kwargs: pytest.fail("mutation must remain unreachable"),
    )

    with pytest.raises(ValueError, match="artifact hash mismatch"):
        apply_numeric_history(settings, "secret")


def test_replay_requires_an_applied_materialization(tmp_path: Path) -> None:
    """Prevent replay mode from bypassing the completed-apply state gate."""

    settings = _artifact_settings(tmp_path, applied=False)

    with pytest.raises(ValueError, match="not an applied materialization"):
        replay_numeric_history(settings, "secret")


def test_dragino_rebuild_owners_keep_direct_dependency_boundaries() -> None:
    """Keep the CLI thin and packet/source/materialization/mutation owners direct."""

    repository = Path(__file__).resolve().parents[4]
    command = (repository / "sensors/replay/dragino_numeric/rebuild_history.py").read_text(
        encoding="utf-8"
    )
    materialization = (
        repository / "sensors/replay/dragino_numeric/materialization.py"
    ).read_text(encoding="utf-8")
    artifact = (repository / "sensors/replay/dragino_numeric/artifact.py").read_text(
        encoding="utf-8"
    )
    planning = (repository / "sensors/replay/dragino_numeric/planning.py").read_text(
        encoding="utf-8"
    )
    sources = (repository / "sensors/replay/dragino_numeric/sources.py").read_text(
        encoding="utf-8"
    )

    assert "def _post(" not in command
    assert "def _materialize(" not in command
    assert "dragino_numeric.mutation" not in materialization
    assert "import mutation" not in materialization
    assert "urllib.request" not in materialization
    assert "def numeric_line(" not in materialization
    assert "SELECT key_id, key" not in materialization
    assert "concurrent.futures" not in materialization
    assert "stream_numeric_rows" not in materialization
    assert "shutil" not in materialization
    assert "psycopg2" not in artifact
    assert "discover_chirpstack_targets" not in artifact
    assert "frame_times(" not in artifact
    assert "hashlib" not in artifact
    assert "psycopg2" not in planning
    assert "concurrent.futures" not in planning
    assert "gzip" not in planning
    assert "psycopg2" not in sources
    assert "gzip" not in sources
    mutation = Path(numeric_mutation.__file__).read_text(encoding="utf-8")
    assert "post_payload" in mutation
    assert "def _post(" not in mutation
    assert "urlopen" not in mutation
    assert "Request(" not in mutation
