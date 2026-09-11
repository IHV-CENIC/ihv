import os
import json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute(
            (
                "select case when started_at < '2026-09-10T15:25:00Z' then 'before changes"
                "' else 'after cutover' end as period,case when error like '%source values"
                " are not stored%' then 'accepted_write_awaiting_storage' when error like "
                "'%401%' or error like '%403%' then 'authentication_or_permission' else 'o"
                "ther' end as category,count(*) from ihv_archive.delivery_attempts where s"
                "ucceeded=false and ((started_at>='2026-09-10T14:55:00Z' and started_at<'2"
                "026-09-10T15:25:00Z') or started_at>='2026-09-10T15:40:00Z') group by 1,2"
                " order by 1,2"
            )
        )
        print(
            json.dumps([{"period": a, "category": b, "count": n} for a, b, n in q.fetchall()])
        )
