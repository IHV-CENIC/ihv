import os
import json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute(
            (
                "SELECT a.attempt_id,a.deduplication_id,a.sink,a.started_at,a.finished_at,"
                "a.succeeded,a.http_status,a.error,e.device_name,e.f_cnt,e.time,d.status,d"
                ".verified_at FROM ihv_archive.delivery_attempts a JOIN event_up e USING(d"
                "eduplication_id) JOIN ihv_archive.deliveries d ON d.deduplication_id=a.de"
                "duplication_id AND d.sink=a.sink WHERE a.started_at>='2026-09-09 21:23:03"
                "+00' ORDER BY a.attempt_id"
            )
        )
        cols = [x.name for x in q.description]
        rows = [dict(zip(cols, x)) for x in q.fetchall()]
        q.execute(
            (
                "SELECT status,count(*) FROM ihv_archive.deliveries WHERE status!='deliver"
                "ed' GROUP BY status"
            )
        )
        backlog = dict(q.fetchall())
print(json.dumps({"attempts": rows, "backlog": backlog}, default=str))
