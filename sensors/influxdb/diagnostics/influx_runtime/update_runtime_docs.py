from pathlib import Path

p = Path("sensors/influxdb/runtime/README.md")
s = p.read_text().replace(
    (
        "The recovered Python code preserves the deployed behavior. Changes only format th"
        "e code and\nadd two list annotations. The restore script retains its original byt"
        "es."
    ),
    (
        "The recovered code preserves the data handling rules. Python changes format the c"
        "ode, add two\nlist annotations, and retain cluster CA compatibility on Python 3.1"
        "4. The restore script retains its original bytes."
    ),
)
s = s.replace(
    "It pins the observed Python image and installed dependencies.",
    (
        "It uses the repository-approved Python base and pins the observed application dep"
        "endencies."
    ),
).replace(
    "pins its existing InfluxDB version",
    "pins InfluxDB 2.7.12 to match the database workloads",
)
anchor = (
    "kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-timescaledb-b"
    "ridge.yaml\n"
)
s = s.replace(
    anchor,
    anchor
    + """kubectl -n nrp-thingsboard patch deployment influxdb-timescaledb-bridge \\
  --type=strategic --patch-file dashboard/influxdb/runtime/remove-bridge-code-mount.patch.yaml
""",
)
s = s.replace(
    "Verify the bridge logs and stored watermark after rollout.",
    (
        "The explicit patch removes the old bridge mount even when another field manager o"
        "wns it.\nVerify the bridge logs and stored watermark after rollout."
    ),
)
p.write_text(s)
