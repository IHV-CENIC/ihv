import subprocess
from pathlib import Path

remote = (
    "export PATH=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resour"
    "ces/bin:/usr/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose exec -T postgr"
    'es sh -c \'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d chirpstack_integratio'
    "n'"
)
window = "'2026-09-06 18:46:58.971720+00' AND '2026-09-09 18:46:58.971720+00'"
queries = {
    "native": (
        "SELECT deduplication_id,time,dev_eui,dev_addr,f_cnt,f_port,dr"
        ",confirmed FROM public.event_up WHERE time BETWEEN "
        f"{window}"
    ),
    ("application"): (
        "SELECT deduplication_id,event_time,event_time_ns,payload->'de"
        "viceInfo'->>'devEui' AS dev_eui,payload->>'devAddr' AS dev_ad"
        "dr,payload->>'fCnt' AS f_cnt,mqtt_qos,captured_at FROM ihv_ar"
        "chive.application_events WHERE event_time BETWEEN "
        f"{window}"
    ),
    "gateway": (
        "SELECT gateway_frame_id,gateway_id,captured_at,encode(raw_payload,'hex') AS paylo"
        "ad_hex,mqtt_qos FROM ihv_archive.gateway_frames WHERE captured_at BETWEEN '2026-0"
        "9-06 18:00:00+00' AND '2026-09-09 19:00:00+00'"
    ),
    ("delivery"): (
        "SELECT d.deduplication_id,d.sink,d.status,d.attempt_count,d.l"
        "ast_http_status,d.delivered_at FROM ihv_archive.deliveries d "
        "JOIN public.event_up e USING(deduplication_id) WHERE e.time B"
        "ETWEEN "
        f"{window}"
    ),
}
for name, query in queries.items():
    sql = (
        "BEGIN READ ONLY; SET LOCAL statement_timeout='45s'; COPY ("
        f"{query}"
        ") TO STDOUT WITH CSV HEADER; ROLLBACK;"
    )
    r = subprocess.run(
        [
            "ssh",
            "-i",
            "/Users/josephording/.ssh/id_ed25519_ihv_backup",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "ihv@ihv-mac-studio",
            remote,
        ],
        input=sql,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if r.returncode:
        raise RuntimeError(r.stderr)
    Path(f"tmp/task-rf-attribution/{name}.csv").write_text(r.stdout)
    print(name, len(r.stdout.splitlines()) - 1, flush=True)
