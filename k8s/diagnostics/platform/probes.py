import json
import subprocess
from pathlib import Path

out = Path("tmp/platform-20260910")
pg = "postgres:16.9@sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f"
py = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:7d8c2862126"
    "637ac67686ebd0ac383f6d89d681df548b96298ac0f807b50aac8"
)
dns = (
    "import socket,time,json\nsocket.setdefaulttimeout(3)\nfailed=0\nfor i in range(20):\n"
    " for host in ['kubernetes.default.svc.cluster.local','thingsboard-native-core.nrp-thi"
    "ngsboard.svc.cluster.local','thingsboard.nrp-nautilus.io','gitlab-registry.nrp-nautil"
    "us.io']:\n  t=time.monotonic()\n  try: a=socket.getaddrinfo(host,443);r={'ok':True,'a"
    "ddresses':sorted(set(x[4][0] for x in a))}\n  except Exception as e:r={'ok':False,'er"
    "ror':str(e)};failed+=1\n  print(json.dumps({'attempt':i,'host':host,'elapsed':round(t"
    "ime.monotonic()-t,3),**r}),flush=True)\nfor host in ['10.96.0.1','gitlab-registry.nrp"
    "-nautilus.io']:\n try: s=socket.create_connection((host,443),3);s.close();print(json."
    "dumps({'tcp':host,'ok':True}))\n except Exception as e: failed+=1;print(json.dumps({'"
    "tcp':host,'ok':False,'error':str(e)}))\nraise SystemExit(bool(failed))\n"
)
for label, node, image, command in [
    ("pull-nebraska", "hcc-nrp-shor-c5930.unl.edu", pg, ["postgres", "--version"]),
    ("pull-control", "nrp-c15.nysernet.org", pg, ["postgres", "--version"]),
    (
        "runtime-nebraska",
        "hcc-chase-shor-c4709.unl.edu",
        py,
        ["python3", "-c", 'print("runtime-started")'],
    ),
    ("dns-starlight", "starlightdtn108.scidmz.northwestern.edu", py, ["python3", "-c", dns]),
]:
    name = "ihv-platform-" + label + "-20260910"
    d = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": "nrp-thingsboard",
            "labels": {"ihv-diagnostic": "platform-20260910"},
        },
        "spec": {
            "ttlSecondsAfterFinished": 3600,
            "activeDeadlineSeconds": 180,
            "backoffLimit": 0,
            "template": {
                "metadata": {"labels": {"ihv-diagnostic": "platform-20260910"}},
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "nodeSelector": {"kubernetes.io/hostname": node},
                    "securityContext": {
                        "runAsNonRoot": True,
                        "runAsUser": 1000,
                        "seccompProfile": {"type": "RuntimeDefault"},
                    },
                    "containers": [
                        {
                            "name": "probe",
                            "image": image,
                            "imagePullPolicy": "Always",
                            "command": command,
                            "resources": {
                                "requests": {"cpu": "100m", "memory": "128Mi"},
                                "limits": {"cpu": "100m", "memory": "128Mi"},
                            },
                            "securityContext": {
                                "allowPrivilegeEscalation": False,
                                "capabilities": {"drop": ["ALL"]},
                            },
                        }
                    ],
                },
            },
        },
    }
    p = out / (name + ".json")
    p.write_text(json.dumps(d))
    subprocess.run(["kubectl", "create", "-f", str(p)], check=True)
