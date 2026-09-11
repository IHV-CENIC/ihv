import os
import json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute(
            (
                "SELECT device_name,max(time),max(f_cnt) FROM event_up WHERE device_name L"
                "IKE 'SE0X-LS-%%' AND time>now()-interval '1 hour' GROUP BY device_name"
            )
        )
        print(json.dumps(q.fetchall(), default=str))
