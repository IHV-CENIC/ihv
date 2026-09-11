import os
import json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute("select min(refreshed_at) from ihv_archive.sink_configurations")
        cut = q.fetchone()[0]
        q.execute(
            (
                "select status,count(*) from ihv_archive.deliveries where sink='thingsboar"
                "d' and created_at>=%s group by status"
            ),
            (cut,),
        )
        counts = dict(q.fetchall())
        q.execute(
            (
                "select count(*) from ihv_archive.deliveries where sink='thingsboard' and "
                "verified_at>=%s and status='delivered'"
            ),
            (cut,),
        )
        verified = q.fetchone()[0]
        print(
            json.dumps(
                {
                    "cutover_at": cut.isoformat(),
                    "new_deliveries": counts,
                    "verified_after_cutover": verified,
                }
            )
        )
