import subprocess

remote = (
    "export PATH=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resour"
    "ces/bin:/usr/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose exec -T postgr"
    'es sh -c \'psql -X -q -At -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d chirpstack_integr'
    "ation'"
)
q = (
    "select coalesce(configurations->'ThingsBoard'->>'server',configurations->'ThingsBoard"
    "'->'ThingsBoard'->>'server'),count(*),count(*) filter (where coalesce(variables->>'Th"
    "ingsBoardAccessToken','')<>'') from ihv_archive.sink_configurations group by 1; selec"
    "t configuration->'ThingsBoard'->>'server',configuration->>'server',min(captured_at),c"
    "ount(*) from ihv_archive.integration_cutover_backups where kind='ThingsBoard' group b"
    "y 1,2;"
)
r = subprocess.run(
    [
        "ssh",
        "-i",
        "/Users/josephording/.ssh/id_ed25519_ihv_backup",
        "-o",
        "BatchMode=yes",
        "ihv@ihv-mac-studio",
        remote,
    ],
    input="BEGIN READ ONLY;" + q + "ROLLBACK;",
    text=True,
    capture_output=True,
    timeout=40,
)
print(r.stdout)
print("status", r.returncode)
