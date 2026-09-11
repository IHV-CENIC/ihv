import os
import json
import sys
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection

plan = json.load(sys.stdin)
result = {
    "verifier_environment_matches": os.environ["ARCHIVE_THINGSBOARD_API_KEY"]
    == plan["api_key"]
}
for key, table in [
    ("ARCHIVE_POSTGRES_DSN", "ihv_archive.sink_configurations"),
    ("CHIRPSTACK_CORE_POSTGRES_DSN", "device"),
]:
    with open_postgres_connection(os.environ[key]) as c:
        with c.cursor() as q:
            q.execute("SET TRANSACTION READ ONLY")
            q.execute("SET LOCAL statement_timeout='15s'")
            eui = "dev_eui" if key == "ARCHIVE_POSTGRES_DSN" else "encode(dev_eui,'hex')"
            q.execute(f"select {eui},variables from {table}")
            variables = dict(q.fetchall())
            checks = []
            for d in plan["devices"]:
                refs = [x for x in d["references"] if x.get("database") == key]
                if refs:
                    checks.append(
                        variables[refs[0]["dev_eui"]]["ThingsBoardAccessToken"]
                        == d["new_token"]
                    )
            result[key] = {"matched": sum(checks), "expected": len(checks)}
with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute("SET LOCAL statement_timeout='15s'")

        def read(sql, args=()):
            q.execute(sql, args)
            names = [x.name for x in q.description]
            return [dict(zip(names, x)) for x in q.fetchall()]

        result["observed_at"] = read("select now() as time")[0]["time"]
        result["since_cutover"] = read(
            (
                "select sink,status,count(*) as count from ihv_archive.deliveries where cr"
                "eated_at>=%s group by sink,status order by sink,status"
            ),
            (plan["cutoff"],),
        )
        result["attempts_since_cutover"] = read(
            (
                "select sink,succeeded,http_status,count(*) as count from ihv_archive.deli"
                "very_attempts where started_at>=%s group by sink,succeeded,http_status or"
                "der by sink,succeeded,http_status"
            ),
            (plan["cutoff"],),
        )
        result["outstanding"] = read(
            (
                "select sink,status,count(*) as count,min(created_at) as oldest_created,mi"
                "n(next_attempt_at) as oldest_due,max(attempt_count) as max_attempts from "
                "ihv_archive.deliveries where status<>'delivered' group by sink,status ord"
                "er by sink,status"
            )
        )
        result["recent_devices"] = read(
            (
                "select e.device_name,e.dev_eui,max(e.time) as last_observation,count(*) a"
                "s observations,count(*) filter(where d.status='delivered') as thingsboard"
                "_delivered from event_up e left join ihv_archive.deliveries d on d.dedupl"
                "ication_id=e.deduplication_id and d.sink='thingsboard' where e.time>=%s g"
                "roup by e.device_name,e.dev_eui order by e.device_name"
            ),
            (plan["cutoff"],),
        )
print(json.dumps(result, default=str, indent=2))
