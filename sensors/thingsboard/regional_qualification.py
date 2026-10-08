"""Own disposable native PostgreSQL recovery fixtures and resource identity guards.

The fixture plan reuses the production replica generator without changing its inputs.
Only timestamped qualification names can cross the mutation and cleanup interfaces.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re
from typing import Any, Mapping, Sequence

from sensors.thingsboard.regional_postgres import replica_manifest

NAMESPACE = "nrp-thingsboard"
_PREFIX = re.compile(r"ihv-pg-qual-[0-9]{8}t[0-9]{6}z\Z")
_ROLES = {"west": "", "east": "east", "pacific": "pacific", "east-reseed": "east"}
RUN_LABEL = "ihv-qualification-run"


class QualificationError(RuntimeError):
    """Reject a fixture request that lacks the required scope or identity."""


@dataclass(frozen=True)
class FixtureIdentity:
    """Identify one disposable run independently of production resource names."""

    prefix: str

    def __post_init__(self) -> None:
        if not _PREFIX.fullmatch(self.prefix):
            raise QualificationError("Use a timestamped ihv-pg-qual fixture prefix.")

    def name(self, role: str) -> str:
        """Return a fixed fixture role name and reject arbitrary resource targets."""
        if role not in _ROLES:
            raise QualificationError("The fixture role is not supported.")
        return f"{self.prefix}-{role}"

    @property
    def application_secret(self) -> str:
        """Keep every fixture on the original writer's application credential."""
        return self.name("west") + "-app"

    def owns_cluster(self, name: str) -> bool:
        """Accept only the four declared cluster names, including a fresh reseed."""
        return name in {self.name(role) for role in _ROLES}


def _affinity(region: str, excluded_nodes: Sequence[str]) -> dict[str, Any]:
    """Use maintained storage sites and exclusions without adding taint tolerations."""
    affinity: dict[str, Any] = {
        "nodeSelector": {
            "topology.kubernetes.io/region": region,
            "kubernetes.io/arch": "amd64",
        },
        "enablePodAntiAffinity": True,
        "podAntiAffinityType": "required",
        "topologyKey": "kubernetes.io/hostname",
    }
    expressions = []
    if region == "pacific":
        affinity["nodeSelector"]["kubernetes.io/hostname"] = "fiona.its.hawaii.edu"
    elif region == "us-east":
        affinity["nodeSelector"]["topology.kubernetes.io/zone"] = "mghpcc"
        expressions.append(
            {
                "key": "kubernetes.io/hostname",
                "operator": "In",
                "values": ["service-01.nrp.mghpcc.org", "service-02.nrp.mghpcc.org"],
            }
        )
    if excluded_nodes:
        expressions.append(
            {
                "key": "kubernetes.io/hostname",
                "operator": "NotIn",
                "values": sorted(set(excluded_nodes)),
            }
        )
    if expressions:
        affinity["nodeAffinity"] = {
            "requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [{"matchExpressions": expressions}]
            }
        }
    return affinity


def fixture_clusters(
    primary: Mapping[str, Any],
    identity: FixtureIdentity,
    *,
    excluded_nodes: Sequence[str] = (),
) -> dict[str, dict[str, Any]]:
    """Generate independent fixtures without production claims, credentials, or fences.

    The source image stays pinned and compatible. Small disposable databases use
    1 CPU, 2 GiB memory, and 2 GiB each for data and WAL. Production limits are untouched.
    """
    if primary["metadata"]["namespace"] != NAMESPACE:
        raise QualificationError("The source namespace does not match the fixture namespace.")
    image = primary["spec"]["imageName"]
    if not re.search(r"@sha256:[0-9a-f]{64}\Z", image):
        raise QualificationError("The fixture requires a pinned PostgreSQL image.")
    spec = {
        key: deepcopy(primary["spec"][key])
        for key in (
            "imageName",
            "primaryUpdateStrategy",
            "primaryUpdateMethod",
            "enablePDB",
            "failoverDelay",
            "smartShutdownTimeout",
            "stopDelay",
        )
    }
    spec.update(
        instances=1,
        bootstrap={
            "initdb": {
                "database": "thingsboard",
                "owner": "thingsboard",
                "encoding": "UTF8",
                "dataChecksums": True,
            }
        },
        affinity=_affinity("us-west", excluded_nodes),
        resources={
            "requests": {"cpu": "1", "memory": "2Gi", "ephemeral-storage": "1Gi"},
            "limits": {"cpu": "1", "memory": "2Gi", "ephemeral-storage": "1Gi"},
        },
        storage={"storageClass": "rook-ceph-block", "size": "2Gi"},
        walStorage={"storageClass": "rook-ceph-block", "size": "2Gi"},
    )
    spec["postgresql"] = {
        "parameters": {
            "max_connections": "50",
            "shared_buffers": "128MB",
            "effective_cache_size": "512MB",
            "maintenance_work_mem": "64MB",
            "work_mem": "4MB",
            "wal_compression": "on",
            "wal_keep_size": "16MB",
            "max_slot_wal_keep_size": "64MB",
            "checkpoint_timeout": "1min",
            "max_wal_size": "128MB",
            "min_wal_size": "64MB",
            "fsync": "on",
            "full_page_writes": "on",
            "synchronous_commit": "on",
            "wal_init_zero": "on",
            "wal_recycle": "off",
        }
    }
    labels = {
        "app.kubernetes.io/name": "ihv-regional-qualification",
        RUN_LABEL: identity.prefix,
    }
    writer = {
        "apiVersion": primary["apiVersion"],
        "kind": "Cluster",
        "metadata": {"name": identity.name("west"), "namespace": NAMESPACE, "labels": labels},
        "spec": spec,
    }
    result = {"west": writer}
    for role, region in _ROLES.items():
        if role == "west":
            continue
        generator_source = deepcopy(writer)
        generator_source["spec"]["affinity"]["tolerations"] = []
        replica = replica_manifest(generator_source, region)
        replica["metadata"].update(name=identity.name(role), labels=deepcopy(labels))
        replica["spec"]["affinity"] = _affinity(
            "pacific" if region == "pacific" else "us-east", excluded_nodes
        )
        for field in ("storage", "walStorage"):
            replica["spec"][field]["size"] = "2Gi"
        replica["spec"]["externalClusters"][0]["connectionParameters"]["application_name"] = (
            identity.name(role)
        )
        result[role] = replica
    return result


@dataclass(frozen=True)
class OwnedCluster:
    """Bind a created fixture to its API identity before any later mutation."""

    identity: FixtureIdentity
    name: str
    uid: str

    @classmethod
    def created(cls, identity: FixtureIdentity, resource: Mapping[str, Any]) -> OwnedCluster:
        """Record only a newly created, labelled fixture Cluster."""
        metadata = resource["metadata"]
        owned = cls(identity, metadata["name"], metadata["uid"])
        owned.verify(resource)
        return owned

    def verify(self, resource: Mapping[str, Any]) -> None:
        """Reject changed UIDs, namespaces, labels, kinds, and production names."""
        metadata = resource["metadata"]
        if (
            resource["kind"] != "Cluster"
            or resource["apiVersion"] != "postgresql.cnpg.io/v1"
            or metadata.get("namespace") != NAMESPACE
            or not self.identity.owns_cluster(self.name)
            or metadata.get("name") != self.name
            or not self.uid
            or metadata.get("uid") != self.uid
            or metadata.get("labels", {}).get(RUN_LABEL) != self.identity.prefix
        ):
            raise QualificationError("The resource does not match the owned fixture.")

    def hibernate(self, resource: Mapping[str, Any], enabled: bool) -> list[dict[str, Any]]:
        """Guard a fixture-only hibernation request and preserve other annotations."""
        self.verify(resource)
        annotations = deepcopy(resource["metadata"].get("annotations", {}))
        annotations["cnpg.io/hibernation"] = "on" if enabled else "off"
        return self._tests(resource) + [
            {"op": "add", "path": "/metadata/annotations", "value": annotations},
        ]

    def regional_placement(self, resource: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Restore the maintained storage site on an owned regional fixture."""
        self.verify(resource)
        roles = {
            self.identity.name(role): region
            for role, region in _ROLES.items()
            if role != "west"
        }
        if self.name not in roles:
            raise QualificationError("The placement request requires a regional fixture.")
        affinity = deepcopy(resource["spec"]["affinity"])
        selector = affinity["nodeSelector"]
        expected_region = "pacific" if roles[self.name] == "pacific" else "us-east"
        if selector.get("topology.kubernetes.io/region") != expected_region:
            raise QualificationError("The fixture must retain its storage region.")
        if selector.get("kubernetes.io/arch") != "amd64":
            raise QualificationError("The fixture must retain AMD64 placement.")
        desired = _affinity(expected_region, ())
        selector.update(desired["nodeSelector"])
        if "nodeAffinity" in desired:
            node_affinity = affinity.setdefault(
                "nodeAffinity",
                {
                    "requiredDuringSchedulingIgnoredDuringExecution": {
                        "nodeSelectorTerms": [{"matchExpressions": []}]
                    }
                },
            )
            required = desired["nodeAffinity"][
                "requiredDuringSchedulingIgnoredDuringExecution"
            ]["nodeSelectorTerms"][0]["matchExpressions"]
            for term in node_affinity["requiredDuringSchedulingIgnoredDuringExecution"][
                "nodeSelectorTerms"
            ]:
                for expression in required:
                    if expression not in term["matchExpressions"]:
                        term["matchExpressions"].append(deepcopy(expression))
        return self._tests(resource) + [
            {"op": "add", "path": "/spec/affinity", "value": affinity}
        ]

    def _tests(self, resource: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Keep each fixture mutation conditional on the current complete specification."""
        self.verify(resource)
        return [
            {"op": "test", "path": "/metadata/uid", "value": self.uid},
            {
                "op": "test",
                "path": "/metadata/resourceVersion",
                "value": resource["metadata"]["resourceVersion"],
            },
            {
                "op": "test",
                "path": f"/metadata/labels/{RUN_LABEL}",
                "value": self.identity.prefix,
            },
            {"op": "test", "path": "/spec", "value": deepcopy(resource["spec"])},
        ]

    def delete_options(self, resource: Mapping[str, Any]) -> dict[str, Any]:
        """Keep normal deletion conditional on the current owned identity and version."""
        self.verify(resource)
        return {
            "apiVersion": "v1",
            "kind": "DeleteOptions",
            "propagationPolicy": "Foreground",
            "preconditions": {
                "uid": self.uid,
                "resourceVersion": resource["metadata"]["resourceVersion"],
            },
        }


CLIENT_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-field-capture"
    "@sha256:363ae879ecea8b4593194c8c06aad503fd1a98b03d9fbf4b6df2283fa7d1a537"
)


def auxiliary_delete_options(
    identity: FixtureIdentity,
    resource: Mapping[str, Any],
    recorded_uid: str,
    *,
    cluster_uids: Mapping[str, str],
) -> dict[str, Any]:
    """Delete only a recorded client resource or a child of a recorded fixture Cluster."""
    metadata = resource["metadata"]
    name = metadata["name"]
    kind = resource["kind"]
    direct = (
        (kind == "ConfigMap" and name == identity.prefix + "-client-code")
        or (kind == "Job" and name in {identity.prefix + f"-client-{n}" for n in range(1, 10)})
    ) and metadata.get("labels", {}).get(RUN_LABEL) == identity.prefix
    child = kind in {"PersistentVolumeClaim", "Secret"} and any(
        identity.owns_cluster(owner.get("name", ""))
        and owner.get("kind") == "Cluster"
        and owner.get("apiVersion") == "postgresql.cnpg.io/v1"
        and owner.get("uid") == cluster_uids.get(owner.get("name"))
        and bool(owner.get("uid"))
        for owner in metadata.get("ownerReferences", [])
    )
    if (
        not (direct or child)
        or metadata.get("namespace") != NAMESPACE
        or not recorded_uid
        or metadata.get("uid") != recorded_uid
    ):
        raise QualificationError("The resource does not match the recorded fixture resource.")
    return {
        "apiVersion": "v1",
        "kind": "DeleteOptions",
        "propagationPolicy": "Foreground",
        "preconditions": {"uid": recorded_uid, "resourceVersion": metadata["resourceVersion"]},
    }


def client_resources(
    identity: FixtureIdentity,
    source: str,
    generation: int = 1,
    *,
    include_reseed: bool = False,
) -> list[dict]:
    """Project only fixture credentials and CAs into a bounded non-API client Job.

    A new Job generation reloads application credentials after rotation. The mounted
    client accepts fixed fixture roles and SQL operations, without arbitrary SQL input.
    """
    if generation not in range(1, 10):
        raise QualificationError("Use a client generation from one through nine.")
    labels = {RUN_LABEL: identity.prefix}
    config_name = identity.prefix + "-client-code"
    config = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": config_name, "namespace": NAMESPACE, "labels": labels},
        "immutable": True,
        "data": {"client.py": source},
    }
    volumes = [{"name": "code", "configMap": {"name": config_name}}]
    mounts = [{"name": "code", "mountPath": "/qualification", "readOnly": True}]
    roles = [role for role in _ROLES if role != "east-reseed" or include_reseed]
    for role in roles:
        volumes.append(
            {
                "name": role,
                "secret": {
                    "secretName": identity.name(role) + "-ca",
                    "items": [{"key": "ca.crt", "path": "ca.crt"}],
                },
            }
        )
        mounts.append({"name": role, "mountPath": "/ca/" + role, "readOnly": True})
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": identity.prefix + f"-client-{generation}",
            "namespace": NAMESPACE,
            "labels": labels,
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 3600,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "automountServiceAccountToken": False,
                    "restartPolicy": "Never",
                    "nodeSelector": {
                        "topology.kubernetes.io/region": "us-west",
                        "kubernetes.io/arch": "amd64",
                    },
                    "securityContext": {"runAsNonRoot": True, "runAsUser": 10001},
                    "containers": [
                        {
                            "name": "client",
                            "image": CLIENT_IMAGE,
                            "command": ["python", "-c", "import time; time.sleep(3500)"],
                            "env": [
                                {"name": "QUALIFICATION_PREFIX", "value": identity.prefix},
                                {
                                    "name": "PGPASSWORD",
                                    "valueFrom": {
                                        "secretKeyRef": {
                                            "name": identity.application_secret,
                                            "key": "password",
                                        }
                                    },
                                },
                            ],
                            "resources": {
                                "requests": {"cpu": "1", "memory": "2Gi"},
                                "limits": {"cpu": "1", "memory": "2Gi"},
                            },
                            "volumeMounts": mounts,
                        }
                    ],
                    "volumes": volumes,
                },
            },
        },
    }
    return [config, job]
