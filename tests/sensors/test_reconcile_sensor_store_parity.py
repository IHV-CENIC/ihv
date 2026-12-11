"""Cross-store sensor parity repair regressions."""

from sensors.reconciliation.reconcile_sensor_store_parity import (
    thingsboard_values_from_uplink,
)


def test_postgres_uplink_projects_complete_scalar_thingsboard_telemetry() -> None:
    """Restore packet identity and decoded scalars without inventing nested schemas."""

    values, skipped = thingsboard_values_from_uplink(
        frame_counter=42,
        f_port=2,
        dr=3,
        object_payload={
            "temperature": 21.5,
            "data_humidity": 44,
            "history": [{"timestamp": 1}],
            "missing": None,
        },
    )

    assert values == {
        "f_cnt": 42,
        "f_port": 2,
        "dr": 3,
        "data_temperature": 21.5,
        "data_humidity": 44,
    }
    assert skipped == ["data_history"]
