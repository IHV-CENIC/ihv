import hashlib
import json
import urllib.request
import urllib.parse

base = "https://registry-1.docker.io/v2/library/postgres/"
token = json.load(
    urllib.request.urlopen(
        "https://auth.docker.io/token?"
        + urllib.parse.urlencode(
            {"service": "registry.docker.io", "scope": "repository:library/postgres:pull"}
        ),
        timeout=15,
    )
)["token"]


def get(path):
    req = urllib.request.Request(
        base + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": (
                "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribut"
                "ion.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, ap"
                "plication/vnd.docker.distribution.manifest.v2+json"
            ),
        },
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


index = json.loads(
    get("manifests/sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f")
)
manifest_digest = next(
    x["digest"]
    for x in index["manifests"]
    if x.get("platform", {}).get("architecture") == "amd64" and x["platform"]["os"] == "linux"
)
manifest = json.loads(get("manifests/" + manifest_digest))
cfg = manifest["config"]
print(json.dumps({"manifest": manifest_digest, "config": cfg}), flush=True)
for i in range(3):
    raw = get("blobs/" + cfg["digest"])
    actual = "sha256:" + hashlib.sha256(raw).hexdigest()
    print(
        json.dumps(
            {
                "attempt": i,
                "bytes": len(raw),
                "hash": actual,
                "valid": actual == cfg["digest"] and len(raw) == cfg["size"],
            }
        ),
        flush=True,
    )
    assert actual == cfg["digest"] and len(raw) == cfg["size"]
