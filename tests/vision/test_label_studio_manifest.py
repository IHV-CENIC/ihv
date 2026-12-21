"""Guard the Label Studio pilot: it reads S3 only through the read-only gateway."""

import ipaddress

from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)

MANIFEST = "vision/label-studio/k8s/label-studio.yaml"
SAM3_MANIFEST = "vision/k8s/cvat-sam3-shim.yaml"
# validate_ip() in label_studio/core/utils/io.py of Label Studio 1.23.2. Check it again at
# each upgrade, because USE_DEFAULT_BANNED_SUBNETS=false drops the app's own list.
LABEL_STUDIO_DEFAULT_BANNED = (
    "0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24 "
    "192.0.2.0/24 192.88.99.0/24 192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 "
    "224.0.0.0/4 233.252.0.0/24 240.0.0.0/4 255.255.255.255/32 ::/128 ::1/128 ::ffff:0:0/96 "
    "::ffff:0:0:0/96 64:ff9b::/96 64:ff9b:1::/48 100::/64 2001:0000::/32 2001:20::/28 "
    "2001:db8::/32 2002::/16 fc00::/7 fe80::/10 ff00::/8"
).split()


def _container(deployment: str, name: str) -> dict:
    """Return one container of a Deployment in the Label Studio manifest."""
    spec = pod_spec_of(manifest_resource(MANIFEST, "Deployment", deployment))
    return next(c for c in spec["containers"] if c["name"] == name)


def _env(container: dict) -> dict:
    """Map each env name of a container to its entry."""
    return {e["name"]: e for e in container["env"]}


def _allowed_addresses() -> list[ipaddress.IPv4Address]:
    """Return the pinned ClusterIPs of the S3 gateway and the SAM3 ML backend."""
    gateway = manifest_resource(MANIFEST, "Service", "label-studio-s3-gateway")
    sam3 = manifest_resource(SAM3_MANIFEST, "Service", "cvat-sam3-shim")
    return [ipaddress.IPv4Address(s["spec"]["clusterIP"]) for s in (gateway, sam3)]


def test_ssrf_list_bans_every_default_network_except_the_two_pinned_services():
    """Allow only the gateway and SAM3 ClusterIPs out of the app's default banned networks."""
    allowed = _allowed_addresses()
    env = _env(_container("label-studio", "app"))
    assert env["USE_DEFAULT_BANNED_SUBNETS"]["value"] == "false"
    assert "SSRF_PROTECTION_ENABLED" not in env
    # The ML client checks each backend request against the same list.
    assert "ML_BLOCK_LOCAL_IP" not in env
    banned = [
        ipaddress.ip_network(subnet)
        for subnet in env["USER_ADDITIONAL_BANNED_SUBNETS"]["value"].split(",")
    ]
    for address in allowed:
        assert not any(address in network for network in banned)
        for neighbour in (int(address) - 1, int(address) + 1):
            assert any(ipaddress.ip_address(neighbour) in network for network in banned)
    expected: set[ipaddress.IPv4Network | ipaddress.IPv6Network] = set()
    for subnet in LABEL_STUDIO_DEFAULT_BANNED:
        parts = [ipaddress.ip_network(subnet)]
        for address in allowed:
            hole = ipaddress.IPv4Network(address)
            parts = [
                piece
                for part in parts
                for piece in (
                    part.address_exclude(hole)
                    if isinstance(part, ipaddress.IPv4Network) and hole.subnet_of(part)
                    else [part]
                )
            ]
        expected.update(parts)
    assert set(banned) == expected


def test_label_studio_never_receives_the_writable_s3_key():
    """Keep s3-credentials out of the app and give it to the read-only gateway only."""
    for name in ("app", "nginx"):
        container = _container("label-studio", name)
        refs = [
            e["valueFrom"]["secretKeyRef"]["name"]
            for e in container.get("env", [])
            if "secretKeyRef" in e.get("valueFrom", {})
        ]
        assert "s3-credentials" not in refs
        assert "envFrom" not in container
    gateway = _container("label-studio-s3-gateway", "rclone")
    args = gateway["args"]
    assert args[:3] == ["serve", "s3", "gw:"]
    assert "--read-only" in args
    assert "--auth-key=$(GATEWAY_ACCESS_KEY_ID),$(GATEWAY_SECRET_ACCESS_KEY)" in args
    env = _env(gateway)
    assert env["RCLONE_CONFIG_GW_TYPE"]["value"] == "combine"
    assert env["RCLONE_CONFIG_GW_UPSTREAMS"]["value"].split() == [
        "sorted=s:ihv-cenic/IHV/SORTED",
        "seed=s:ihv-cenic/_cvat/seed",
        "tiles=s:ihv-cenic/IHV_UPLOAD/_dagster_artifacts/label-studio/tiles",
    ]
    assert env["GATEWAY_SECRET_ACCESS_KEY"]["valueFrom"]["secretKeyRef"] == {
        "name": "label-studio-s3-gateway",
        "key": "secret_access_key",
    }


def test_each_shim_bucket_reads_the_cephfs_copy_of_its_gateway_root():
    """SAM3 reads a task image from the CephFS copy of the S3 key that Label Studio shows.

    The nightly S3-to-CephFS sync copies IHV/SORTED and IHV_UPLOAD to the claim that the shim
    mounts at /data/ihv, so each bucket must map to the same key path on both sides.
    """
    gateway = _env(_container("label-studio-s3-gateway", "rclone"))
    roots = dict(
        entry.split("=s:ihv-cenic/", 1)
        for entry in gateway["RCLONE_CONFIG_GW_UPSTREAMS"]["value"].split()
    )
    spec = pod_spec_of(manifest_resource(SAM3_MANIFEST, "Deployment", "cvat-sam3-shim"))
    shim = _env(next(c for c in spec["containers"] if c["name"] == "shim"))
    mapped = dict(
        entry.split("=", 1) for entry in shim["LABEL_STUDIO_BUCKET_ROOTS"]["value"].split(",")
    )
    assert sorted(mapped) == ["sorted", "tiles"]
    for bucket, path in mapped.items():
        assert path == f"/data/ihv/{roots[bucket]}"


def test_only_the_label_studio_web_pod_reaches_the_gateway():
    """Admit gateway traffic from the web Pod alone and publish no gateway route."""
    policy = manifest_resource(MANIFEST, "NetworkPolicy", "label-studio-s3-gateway")
    gateway = manifest_resource(MANIFEST, "Deployment", "label-studio-s3-gateway")
    assert (
        policy["spec"]["podSelector"]["matchLabels"]
        == gateway["spec"]["selector"]["matchLabels"]
    )
    assert policy["spec"]["policyTypes"] == ["Ingress"]
    (rule,) = policy["spec"]["ingress"]
    assert rule["from"] == [
        {
            "podSelector": {
                "matchLabels": {
                    "app.kubernetes.io/name": "label-studio",
                    "app.kubernetes.io/component": "web",
                }
            }
        }
    ]
    assert rule["ports"] == [{"protocol": "TCP", "port": 8080}]
    ingresses = [d for d in manifest_documents(MANIFEST) if d["kind"] == "Ingress"]
    assert [i["metadata"]["name"] for i in ingresses] == ["label-studio"]
