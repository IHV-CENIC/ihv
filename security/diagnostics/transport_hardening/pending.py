import os
import json
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute(
            (
                "select status,case when last_error like '%accepted telemetry%' then 'acce"
                "pted telemetry' when last_error like '%HTTP Error%' then 'HTTP Error' whe"
                "n last_error like '%timed out%' then 'timeout' when last_error like '%CER"
                "TIFICATE%' then 'certificate' else split_part(last_error,':',1) end,count"
                "(*) from ihv_archive.deliveries where sink='thingsboard' and status<>'del"
                "ivered' group by 1,2"
            )
        )
        # Only allow known safe classifications, never print arbitrary exception text.
        rows = q.fetchall()
        out = []
        for st, err, n in rows:
            cls = (
                "storage awaiting persistence"
                if err and "accepted telemetry" in err
                else "HTTPError"
                if err and "HTTP Error" in err
                else "timeout"
                if err == "timeout"
                else "certificate"
                if err == "certificate"
                else "other error"
                if err
                else "not attempted"
            )
            out.append({"status": st, "classification": cls, "count": n})
        print(json.dumps(out))
