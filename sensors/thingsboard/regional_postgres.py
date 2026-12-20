"""Generate regional replica manifests from the maintained ThingsBoard primary settings."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from k8s.nodes.cluster_node_exclusions import load_manifest

REGIONS = ("east", "south-east", "pacific")
# These copies keep their claims as data mirrors with no running Pod. Failover recovers from
# the WAL archive and base backups of the West primary.
HIBERNATED_REGIONS = ("south-east", "pacific")
# The East copy may run on any us-east node outside this registry profile.
EAST_EXCLUSION_PROFILE = "monitoring"


def replica_manifest(
    primary: dict[str, Any], region: str, excluded: list[str] | None = None
) -> dict[str, Any]:
    """Build one read-only regional copy with independent data and WAL storage.

    Args:
        primary: Maintained native primary Cluster manifest, including its namespace.
        region: NRP storage region from ``REGIONS``.
        excluded: Hostnames the East copy must avoid. ``None`` reads the
            ``EAST_EXCLUSION_PROFILE`` profile of the node exclusion registry.

    Returns:
        A Cluster using source-compatible settings and existing replication credentials. A
        region in ``HIBERNATED_REGIONS`` gets the CloudNativePG hibernation annotation, the
        West WAL archive as a second WAL source, a streaming readiness probe, and no PDB.

    Raises:
        ValueError: The requested region is not supported.
    """
    if region not in REGIONS:
        raise ValueError("Unsupported ThingsBoard replica region")
    source = primary["metadata"]["name"]
    namespace = primary["metadata"]["namespace"]
    name = "thingsboard-postgres-" + region
    common = primary["spec"]
    spec = deepcopy(
        {
            key: common[key]
            for key in (
                "imageName",
                "primaryUpdateStrategy",
                "primaryUpdateMethod",
                "enablePDB",
                "failoverDelay",
                "smartShutdownTimeout",
                "stopDelay",
                "resources",
            )
        }
    )
    # Regional copies retain their qualified allocation when West needs more memory.
    spec["resources"]["requests"]["memory"] = "12Gi"
    spec["resources"]["limits"]["memory"] = "12Gi"
    spec.update(
        instances=1,
        bootstrap={
            "pg_basebackup": {
                "source": source,
                "database": "thingsboard",
                "owner": "thingsboard",
                "secret": {"name": source + "-app"},
            }
        },
    )
    affinity: dict[str, Any] = {
        "nodeSelector": {
            "topology.kubernetes.io/region": "us-east",
            "topology.kubernetes.io/zone": "mghpcc" if region == "east" else "gatech",
        },
        "enablePodAntiAffinity": True,
        "podAntiAffinityType": "required",
        "topologyKey": "kubernetes.io/hostname",
        "tolerations": deepcopy(common["affinity"]["tolerations"]),
    }
    if region == "east":
        # Any us-east node outside the registry profile. MGHPCC is preferred, because it is
        # the only site whose path to East Ceph we measured.
        affinity["nodeSelector"] = {
            "topology.kubernetes.io/region": "us-east",
            "kubernetes.io/arch": "amd64",
        }
        if excluded is None:
            excluded = load_manifest()["profiles"][EAST_EXCLUSION_PROFILE]
        affinity["nodeAffinity"] = {
            "requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [
                    {
                        "matchExpressions": [
                            {
                                "key": "kubernetes.io/hostname",
                                "operator": "NotIn",
                                "values": list(excluded),
                            }
                        ]
                    }
                ]
            },
            "preferredDuringSchedulingIgnoredDuringExecution": [
                {
                    "weight": 100,
                    "preference": {
                        "matchExpressions": [
                            {
                                "key": "topology.kubernetes.io/zone",
                                "operator": "In",
                                "values": ["mghpcc"],
                            }
                        ]
                    },
                }
            ],
        }
        hosts = []
    elif region == "pacific":
        hosts = ["fiona.its.hawaii.edu"]
        affinity["nodeSelector"] = {
            "topology.kubernetes.io/region": "pacific",
            "kubernetes.io/arch": "amd64",
        }
        affinity.pop("tolerations")
    else:
        hosts = []
    if hosts:
        affinity["nodeAffinity"] = {
            "requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [
                    {
                        "matchExpressions": [
                            {
                                "key": "kubernetes.io/hostname",
                                "operator": "In",
                                "values": hosts,
                            }
                        ]
                    }
                ]
            }
        }
    source_cluster: dict[str, Any] = {
        "name": source,
        "connectionParameters": {
            "host": f"{source}-rw.{namespace}.svc",
            "user": "streaming_replica",
            "sslmode": "verify-full",
            "connect_timeout": "5",
            "options": "-c wal_sender_timeout=60s",
            "application_name": name,
        },
        "sslKey": {"name": source + "-replication", "key": "tls.key"},
        "sslCert": {"name": source + "-replication", "key": "tls.crt"},
        "sslRootCert": {"name": source + "-ca", "key": "ca.crt"},
    }
    if region in HIBERNATED_REGIONS:
        # The primary keeps about 4 hours of WAL, so a woken mirror reads older WAL from the
        # West archive before it streams again.
        archive = common["backup"]["barmanObjectStore"]
        source_cluster["barmanObjectStore"] = {
            "destinationPath": archive["destinationPath"],
            "endpointURL": archive["endpointURL"],
            "s3Credentials": deepcopy(archive["s3Credentials"]),
            "serverName": source,
            "wal": {"maxParallel": archive["wal"]["maxParallel"]},
        }
        # The Pod is Ready only when the mirror streams within one WAL segment of the primary.
        # The daily refresh (sensors/thingsboard/mirror_refresh.py) waits for that.
        spec["probes"] = {"readiness": {"type": "streaming", "maximumLag": "16Mi"}}
        # A hibernated mirror has no Pod, so a PDB that wants one available Pod always alerts.
        # The mirror serves no reads, so the short refresh window needs no eviction guard.
        spec["enablePDB"] = False
    spec.update(
        affinity=affinity,
        postgresql={"parameters": deepcopy(common["postgresql"]["parameters"])},
        storage={"storageClass": "rook-ceph-block-" + region, "size": "40Gi"},
        walStorage={"storageClass": "rook-ceph-block-" + region, "size": "10Gi"},
        replica={"primary": source, "source": source},
        externalClusters=[source_cluster],
    )
    metadata: dict[str, Any] = {
        "name": name,
        "namespace": namespace,
        "labels": {
            "app.kubernetes.io/name": "thingsboard-postgres",
            "app.kubernetes.io/part-of": "thingsboard-native",
            "ihv-storage-region": region,
        },
    }
    if region in HIBERNATED_REGIONS:
        metadata["annotations"] = {"cnpg.io/hibernation": "on"}
    return {
        "apiVersion": primary["apiVersion"],
        "kind": "Cluster",
        "metadata": metadata,
        "spec": spec,
    }


def main() -> None:
    """Print all regional manifests for checked-in generation and review.

    The East hostname list carries the registry marker, so ``make cluster-nodes-sync`` keeps
    it current. Format the output with Prettier before check-in.
    """
    primary = yaml.safe_load(
        (Path(__file__).parent / "k8s/native/00-postgres.yaml").read_text()
    )
    text = yaml.safe_dump_all(
        [replica_manifest(primary, region) for region in REGIONS], sort_keys=False
    )
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines[1:], start=1):
        if lines[index - 1].strip() == "operator: NotIn" and line.strip() == "values:":
            lines[index] = (
                line.rstrip("\n") + f" # node-exclusions: {EAST_EXCLUSION_PROFILE}\n"
            )
    print("".join(lines), end="")


if __name__ == "__main__":
    main()
