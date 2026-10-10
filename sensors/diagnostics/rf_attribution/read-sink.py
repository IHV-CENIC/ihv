import json
import subprocess
from pathlib import Path
from datetime import datetime

report = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-summary.json").read_text()
)
a = int(datetime.fromisoformat(report["start"]).timestamp() * 1000000000)
b = int(datetime.fromisoformat(report["end"]).timestamp() * 1000000000)
for d in report["devices"]:
    eui = d["dev_eui"]
    assert len(eui) == 16 and all(c in "0123456789abcdef" for c in eui)
    sql = (
        "BEGIN READ ONLY; SET LOCAL statement_timeout='30s'; COPY (SEL"
        "ECT dev_eui,observed_at_ns,f_cnt,sources FROM chirpstack.upli"
        "nks WHERE dev_eui='"
        f"{eui}"
        "' AND observed_at_ns >= "
        f"{a}"
        " AND observed_at_ns < "
        f"{b}"
        ") TO STDOUT WITH CSV HEADER; ROLLBACK;"
    )
    result = subprocess.run(
        [
            "kubectl",
            "exec",
            "-i",
            "-n",
            "ihv-cenic",
            "map-postgis-0",
            "--",
            "sh",
            "-c",
            'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        ],
        input=sql,
        text=True,
        capture_output=True,
        timeout=45,
    )
    if result.returncode:
        raise RuntimeError(f"{eui}: {result.stderr}")
    Path(f"tmp/task-rf-attribution/sink-{eui}.csv").write_text(result.stdout)
    print(d["name"], len(result.stdout.splitlines()) - 1, flush=True)
