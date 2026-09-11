"""Compare planned repair values with stored telemetry for fleet diagnostics."""

from typing import Any


def read_repair_value_report(
    tb: Any, records: dict[str, list[dict[str, Any]]], *, skipped_nested_fields: int
) -> dict[str, Any]:
    """Read stored values and summarize matches and conflicts with a repair plan.

    Args:
        tb: ThingsBoard database connection.
        records: Planned timestamp/value records grouped by ThingsBoard device ID.
        skipped_nested_fields: Number of nested fields omitted by the repair planner.

    Returns:
        Report counts and ordered conflicts. Unplanned keys are ignored; missing values
        reduce the match count. Callers decide whether incomplete matches are acceptable.
    """
    collisions = []
    same = 0
    for device, rows in records.items():
        expected = {(r["ts"], k): v for r in rows for k, v in r["values"].items()}
        with tb.cursor() as cur:
            cur.execute(
                (
                    "SELECT t.ts,k.key,t.bool_v,t.long_v,t.dbl_v,t.str_v,t.json_v FROM ts_kv t"
                    " JOIN key_dictionary k ON k.key_id=t.key WHERE entity_id=%s AND ts=ANY(%s"
                    ")"
                ),
                (device, [r["ts"] for r in rows]),
            )
            for ts, k, *vs in cur:
                if (ts, k) not in expected:
                    continue
                v = next((v for v in vs if v is not None), None)
                if v != expected[(ts, k)]:
                    collisions.append({"device": device, "ts": ts, "key": k})
                else:
                    same += 1
    return {
        "devices": len(records),
        "records": sum(map(len, records.values())),
        "values": sum(len(r["values"]) for rows in records.values() for r in rows),
        "existingEqualValues": same,
        "conflicts": collisions,
        "skippedNestedFields": skipped_nested_fields,
    }
