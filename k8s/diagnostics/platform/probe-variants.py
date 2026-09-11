import json
import subprocess
from pathlib import Path

p = Path("tmp/platform-20260910")
for label, source, node, dns, image in [
    (
        "pull-mirror",
        "pull-nebraska",
        "hcc-nrp-shor-c5930.unl.edu",
        None,
        "mirror.gcr.io/library/postgres:16.9@sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f",
    ),
    ("dns-control", "dns-starlight", "nrp-c15.nysernet.org", None, None),
    (
        "dns-tcp",
        "dns-starlight",
        "starlightdtn108.scidmz.northwestern.edu",
        {"options": [{"name": "use-vc"}]},
        None,
    ),
]:
    d = json.loads((p / f"ihv-platform-{source}-20260910.json").read_text())
    d["metadata"]["name"] = "ihv-platform-" + label + "-20260910"
    s = d["spec"]["template"]["spec"]
    s["nodeSelector"]["kubernetes.io/hostname"] = node
    if dns:
        s["dnsConfig"] = dns
    if image:
        s["containers"][0]["image"] = image
    if label.startswith("dns"):
        s["containers"][0]["command"][-1] = s["containers"][0]["command"][-1].replace(
            "range(20)", "range(6)"
        )
    f = p / (d["metadata"]["name"] + ".json")
    f.write_text(json.dumps(d))
    subprocess.run(["kubectl", "create", "-f", str(f)], check=True)
