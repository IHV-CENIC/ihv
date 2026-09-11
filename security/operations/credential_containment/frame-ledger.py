import os
import json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute(
            (
                "select e.device_name,e.f_cnt,e.time,d.status,d.verified_at,d.next_attempt"
                "_at from ihv_archive.deliveries d join event_up e using(deduplication_id)"
                " where d.sink='thingsboard' and e.time>now()-interval '1 hour' order by e"
                ".time desc limit 150"
            )
        )
        cols = [x.name for x in q.description]
        print(json.dumps([dict(zip(cols, r)) for r in q.fetchall()], default=str))
