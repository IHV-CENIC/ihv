import os
import json
import psycopg2

with psycopg2.connect(
    host=os.environ["POSTGRES_HOST"],
    dbname=os.environ["POSTGRES_DB"],
    user=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    sslmode="require",
    connect_timeout=10,
) as con:
    with con.cursor() as cur:
        cur.execute("set statement_timeout='10s'")
        cur.execute(
            "select bucket,watermark,advanced_at from telemetry.bridge_targets order by bucket"
        )
        print(json.dumps(cur.fetchall(), default=str), flush=True)
