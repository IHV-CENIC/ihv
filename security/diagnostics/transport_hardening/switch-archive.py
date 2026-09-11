import os
import json
import copy
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection
from psycopg2.extras import Json

NEW = "https://tb.nrp-nautilus.io"
OLD = {"http://67.58.49.53:8080", "http://thingsboard.nrp-nautilus.io:8080"}
with open_postgres_connection(os.environ["CHIRPSTACK_CORE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute(
            "select count(*) from application_integration where lower(kind)='thingsboard'"
        )
        direct = q.fetchone()[0]
        assert direct == 0, "Direct integrations require a separate reviewed update"
with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute(
            (
                "select dev_eui,configurations from ihv_archive.sink_configurations order "
                "by dev_eui for update"
            )
        )
        rows = q.fetchall()
        changes = []
        for eui, config in rows:
            x = copy.deepcopy(config)
            keys = [k for k in x if k.lower() == "thingsboard"]
            if not keys:
                continue
            conf = x[keys[0]]
            if "server" not in conf:
                assert len(conf) == 1
                conf = next(iter(conf.values()))
            old = conf.get("server")
            assert old in OLD | {NEW}, "Unexpected server; refusing cutover"
            if old == NEW:
                continue
            conf["server"] = NEW
            changes.append((eui, old, x))
        assert len(changes) in (0, 27), "Inventory changed; refusing cutover"
        for eui, old, x in changes:
            q.execute(
                (
                    "update ihv_archive.sink_configurations set configurations=%s,refreshe"
                    "d_at=now() where dev_eui=%s"
                ),
                (Json(x), eui),
            )
    print(
        json.dumps(
            {
                "updated_snapshots": len(changes),
                "direct_integrations": direct,
                "new_origin": NEW,
                "old_origins": sorted({x[1] for x in changes}),
            }
        )
    )
