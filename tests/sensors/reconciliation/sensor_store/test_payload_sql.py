"""Execute sensor payload canonicalization and digest contracts on real PostgreSQL."""

import json

import psycopg2

from sensors.reconciliation.sensor_store import payload_reads as reads
from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket


def test_payload_queries_preserve_encodings_filters_and_multisets(postgres_socket):
    """Both store representations agree on scalar encodings and duplicate frame values."""
    with psycopg2.connect(
        host=postgres_socket, user="testuser", dbname="postgres"
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "CREATE TABLE key_dictionary(key_id integer, key text);"
                "CREATE TABLE ts_kv(entity_id text, key integer, ts bigint, long_v bigint, "
                "dbl_v double precision, str_v text, bool_v boolean, json_v jsonb);"
                "CREATE SCHEMA chirpstack;"
                "CREATE TABLE chirpstack.uplinks(dev_eui text, observed_at_ns bigint, "
                "f_cnt integer, object jsonb, sources text[]);"
            )
            fields = [
                ("temp", "dbl_v", 21.5, "n:21.5"),
                ("messages_0_firmwareVersion", "dbl_v", 1.0, "s:1:1"),
                ("sum", "str_v", " a b \n", "s:2:ab"),
                ("payload", "str_v", " aa ", "s:2:AA"),
                ("text", "str_v", "water", "s:5:water"),
                ("flag", "bool_v", True, "b:true"),
            ]
            cursor.execute("INSERT INTO key_dictionary VALUES (0, 'f_cnt')")
            for key_id, (name, _, _, _) in enumerate(fields, 1):
                cursor.execute(
                    "INSERT INTO key_dictionary VALUES (%s, %s)", (key_id, "data_" + name)
                )
            for stamp, device in [
                (999, "device"),
                (1000, "device"),
                (1001, "device"),
                (1002, "device"),
                (1000, "other"),
            ]:
                cursor.execute(
                    "INSERT INTO ts_kv(entity_id,key,ts,long_v) VALUES (%s,0,%s,42)",
                    (device, stamp),
                )
                for key_id, (_, column, value, _) in enumerate(fields, 1):
                    cursor.execute(
                        f"INSERT INTO ts_kv(entity_id,key,ts,{column}) VALUES (%s,%s,%s,%s)",
                        (device, key_id, stamp, value),
                    )
                cursor.execute(
                    "INSERT INTO chirpstack.uplinks VALUES (%s,%s,42,%s,ARRAY['influxdb'])",
                    (
                        device,
                        stamp * 1_000_000,
                        json.dumps({name: value for name, _, value, _ in fields}),
                    ),
                )
            cursor.execute(
                "INSERT INTO chirpstack.uplinks VALUES ('device',1000000000,42,"
                "'{\"temp\":99}',ARRAY['mqtt'])"
            )
        common = {"start_ms": 1000, "end_ms": 1002}
        canonical = {reads.canonical_postgres_payload_key(name) for name, _, _, _ in fields}
        expected = {
            reads.canonical_postgres_payload_key(name): {
                (1000, 42): [encoded],
                (1001, 42): [encoded],
            }
            for name, _, _, encoded in fields
        }
        assert (
            reads.read_thingsboard_payload_values(
                connection,
                device_id="device",
                frame_counter_key=0,
                canonical_keys=canonical,
                **common,
            )
            == expected
        )
        assert (
            reads.read_postgres_payload_values(
                connection, dev_eui="device", canonical_keys=canonical, **common
            )
            == expected
        )
        thingsboard = reads.read_thingsboard_payload_digests(
            connection, device_id="device", frame_counter_key=0, **common
        )
        postgres = reads.read_postgres_payload_digests(connection, dev_eui="device", **common)
        assert thingsboard == postgres
        assert set(thingsboard) == canonical
        assert all(item["value_count"] == 2 for item in thingsboard.values())
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM chirpstack.uplinks WHERE observed_at_ns=1001000000")
        fewer = reads.read_postgres_payload_digests(connection, dev_eui="device", **common)
        assert all(item["value_count"] == 1 for item in fewer.values())
        assert all(
            fewer[key]["frame_value_multiset_md5"]
            != thingsboard[key]["frame_value_multiset_md5"]
            for key in canonical
        )
