"""Rotate archive device tokens while replay is paused and receipts stay enabled."""

import json
import os
import sys
import urllib.request
import urllib.error
import psycopg2
from psycopg2.extras import Json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

plan = json.load(sys.stdin)
headers = {"X-Authorization": "ApiKey " + plan["api_key"]}


def api(path, body=None):
    h = dict(headers)
    if body is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(
        plan["origin"] + path,
        headers=h,
        data=json.dumps(body).encode() if body is not None else None,
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def token_status(token):
    from urllib.parse import quote

    req = urllib.request.Request(
        plan["origin"] + "/api/v1/" + quote(token, safe="") + "/attributes"
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


out = []
for d in plan["devices"]:
    refs = [r for r in d["references"] if "dev_eui" in r]
    if not refs:
        continue
    assert len(refs) == 2 and refs[0]["dev_eui"] == refs[1]["dev_eui"]
    eui = refs[0]["dev_eui"]
    old = d["before"]["credentialsId"]
    new = d["new_token"]
    identifier = d["device_id"]
    with (
        open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as archive,
        psycopg2.connect(**plan["core_admin"], connect_timeout=10) as core,
    ):
        with archive.cursor() as archive_cursor, core.cursor() as chirpstack_cursor:
            for q in (archive_cursor, chirpstack_cursor):
                q.execute("SET LOCAL statement_timeout='10s'")
            archive_cursor.execute(
                (
                    "select variables from ihv_archive.sink_configurations where dev_eui=%"
                    "s for update"
                ),
                (eui,),
            )
            archive_variables = archive_cursor.fetchone()[0]
            chirpstack_cursor.execute(
                "select variables from device where dev_eui=decode(%s,'hex') for update",
                (eui,),
            )
            chirpstack_variables = chirpstack_cursor.fetchone()[0]
            assert archive_variables["ThingsBoardAccessToken"] in (
                old,
                new,
            ) and chirpstack_variables["ThingsBoardAccessToken"] in (old, new), (
                "Consumer token drift"
            )
            credential = api("/api/device/" + identifier + "/credentials")
            assert credential["credentialsId"] in (old, new), "ThingsBoard credential drift"
            if credential["credentialsId"] == old:
                credential["credentialsId"] = new
                api("/api/device/credentials", credential)
            archive_variables["ThingsBoardAccessToken"] = new
            chirpstack_variables["ThingsBoardAccessToken"] = new
            archive_cursor.execute(
                (
                    "update ihv_archive.sink_configurations set variables=%s,refreshed_at="
                    "now() where dev_eui=%s"
                ),
                (Json(archive_variables), eui),
            )
            assert archive_cursor.rowcount == 1
            chirpstack_cursor.execute(
                (
                    "update device set variables=%s,updated_at=now() where dev_eui=decode("
                    "%s,'hex')"
                ),
                (Json(chirpstack_variables), eui),
            )
            assert chirpstack_cursor.rowcount == 1
    assert api("/api/device/" + identifier + "/credentials")["credentialsId"] == new
    old_status = token_status(old)
    new_status = token_status(new)
    assert old_status == 401 and new_status == 200, "Device authentication check failed"
    out.append(
        {
            "name": d["name"],
            "device_id": identifier,
            "dev_eui": eui,
            "old_token_status": old_status,
            "new_token_status": new_status,
            "consumers_updated": 2,
        }
    )
    print(json.dumps(out[-1]), flush=True)
assert len(out) == 26
