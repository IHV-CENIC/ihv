import os
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

for key in ("ARCHIVE_POSTGRES_DSN", "CHIRPSTACK_CORE_POSTGRES_DSN"):
    print("connect", key, flush=True)
    with open_postgres_connection(os.environ[key]) as c:
        with c.cursor() as q:
            q.execute("SET LOCAL statement_timeout='5s'")
            q.execute(
                "select dev_eui,variables from ihv_archive.sink_configurations"
                if key == "ARCHIVE_POSTGRES_DSN"
                else "select encode(dev_eui,'hex'),variables from device"
            )
            print("rows", len(q.fetchall()), flush=True)
