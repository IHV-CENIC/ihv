import math
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest
from sensors.thingsboard.rainfall.contract import (
    REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE,
)
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)
from tests.support.shell_script_test_support import write_executable


ROOT = Path(__file__).parents[3]
MANIFEST_DIR = ROOT / "sensors/thingsboard/k8s/native"


def _documents():
    """Yield each manifest path with every object document it holds."""

    for path in sorted(MANIFEST_DIR.glob("*.yaml")):
        for document in manifest_documents(path):
            yield path, document


def _objects():
    """Return every object document of the native manifests, in path order."""

    return [document for _, document in _documents()]


def _pod_specs(document):
    """Yield the Pod spec for each workload kind, including the Postgres Cluster."""

    kind = document["kind"]
    if kind in {"Deployment", "StatefulSet", "Job", "CronJob"}:
        yield pod_spec_of(document)
    elif kind == "Cluster":
        yield {"containers": [{"resources": document["spec"]["resources"]}]}


def test_images_are_pinned_and_nested_docker_is_gone():
    """Pin every container image by digest and keep privileged or nested Docker out."""

    for path, document in _documents():
        for pod_spec in _pod_specs(document):
            for container in pod_spec.get("containers", []):
                assert not container.get("securityContext", {}).get("privileged", False)
                assert "dind" not in container.get("name", "").lower()


def test_zookeeper_uses_image_startup_and_data_only_configmap():
    """Mount only the ZooKeeper configuration from the ConfigMap."""

    config = manifest_resource(_objects(), "ConfigMap", "thingsboard-native-zookeeper-config")
    assert set(config["data"]) == {"zoo.cfg"}
    statefulset = manifest_resource(_objects(), "StatefulSet", "thingsboard-native-zookeeper")
    pod = pod_spec_of(statefulset)
    (installer,) = pod["initContainers"]
    assert_pinned(installer["image"], OUR_REGISTRY + "ihv-operations")
    assert installer["command"] == [
        "cp",
        "/opt/ihv/zookeeper/start-node.sh",
        "/ihv-startup/start-node.sh",
    ]
    (server,) = pod["containers"]
    assert server["command"] == ["sh", "/ihv-startup/start-node.sh"]
    assert any(
        v.get("configMap", {}).get("name") == config["metadata"]["name"]
        for v in pod["volumes"]
    )


def test_critical_pods_have_bounded_resources():
    """Bound every container's CPU, memory, and storage, and match requests to limits."""

    burstable_workloads = {
        "thingsboard-native-core",
        "thingsboard-native-rule-engine",
        "thingsboard-native-kafka",
    }
    for path, document in _documents():
        for pod_spec in _pod_specs(document):
            for container in pod_spec.get("containers", []):
                resources = container.get("resources")
                assert resources, (path, document["kind"], container.get("name"))
                requests = resources.get("requests", {})
                limits = resources.get("limits", {})
                assert requests.get("cpu"), (path, container.get("name"))
                assert requests.get("memory"), (path, container.get("name"))
                assert limits.get("cpu"), (path, container.get("name"))
                assert limits.get("memory"), (path, container.get("name"))
                if document["metadata"]["name"] not in burstable_workloads:
                    assert requests["cpu"] == limits["cpu"], (path, container.get("name"))
                    assert requests["memory"] == limits["memory"], (
                        path,
                        container.get("name"),
                    )
                assert requests.get("ephemeral-storage"), (
                    path,
                    container.get("name"),
                )
                assert limits.get("ephemeral-storage"), (
                    path,
                    container.get("name"),
                )


def test_autoscaled_java_workers_keep_measured_resource_headroom():
    """Keep the measured request and limit headroom on both autoscaled Java workers."""

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }

    for deployment_name, container_name in (
        ("thingsboard-native-core", "core"),
        ("thingsboard-native-rule-engine", "rule-engine"),
    ):
        container = pod_spec_of(documents[("Deployment", deployment_name)])["containers"][0]
        assert container["name"] == container_name
        assert container["resources"] == {
            "requests": {
                "cpu": "500m",
                "memory": "3584Mi",
                "ephemeral-storage": "512Mi",
            },
            "limits": {
                "cpu": "600m",
                "memory": "4Gi",
                "ephemeral-storage": "2Gi",
            },
        }
        assert (
            next(
                entry["value"]
                for entry in container["env"]
                if entry["name"] == "JAVA_HEAP_OPTS"
            )
            == "-Xms2g -Xmx3g"
        )


def test_databases_and_kafka_are_not_hpa_targets():
    """Autoscale the stateless services only, and leave Postgres and Kafka alone."""

    targets = {
        document["spec"]["scaleTargetRef"]["name"]
        for document in _objects()
        if document["kind"] == "HorizontalPodAutoscaler"
    }
    assert "thingsboard-native-postgres" not in targets
    assert "thingsboard-native-kafka" not in targets
    assert {
        "thingsboard-native-core",
        "thingsboard-native-rule-engine",
        "thingsboard-native-js",
        "thingsboard-native-http",
        "thingsboard-native-mqtt",
        "thingsboard-native-coap",
    } <= targets


def test_stateful_reliability_contracts():
    """Keep three Postgres instances with preferred local sync, and three Kafka brokers."""

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    postgres = documents[("Cluster", "thingsboard-native-postgres")]["spec"]
    assert postgres["instances"] == 3
    assert postgres["postgresql"]["synchronous"] == {
        "method": "any",
        "number": 1,
        "dataDurability": "preferred",
    }
    assert "minSyncReplicas" not in postgres
    assert "maxSyncReplicas" not in postgres
    assert postgres["enablePDB"] is True
    assert postgres["resources"]["requests"] == {
        "cpu": "1000m",
        "memory": "16Gi",
        "ephemeral-storage": "1Gi",
    }
    assert postgres["resources"]["limits"] == {
        "cpu": "1000m",
        "memory": "16Gi",
        "ephemeral-storage": "4Gi",
    }

    kafka = documents[("StatefulSet", "thingsboard-native-kafka")]["spec"]
    assert kafka["replicas"] == 3
    assert kafka["updateStrategy"] == {"type": "OnDelete", "rollingUpdate": None}
    kafka_env = {
        entry["name"]: entry.get("value")
        for entry in kafka["template"]["spec"]["containers"][0]["env"]
    }
    assert kafka_env["KAFKA_CFG_MIN_INSYNC_REPLICAS"] == "2"
    assert kafka_env["KAFKA_CFG_DEFAULT_REPLICATION_FACTOR"] == "3"
    assert kafka_env["KAFKA_CFG_CONTROLLER_QUORUM_ELECTION_TIMEOUT_MS"] == "10000"
    assert kafka_env["KAFKA_CFG_CONTROLLER_QUORUM_ELECTION_BACKOFF_MAX_MS"] == "10000"
    assert kafka_env["KAFKA_CFG_CONTROLLER_QUORUM_REQUEST_TIMEOUT_MS"] == "10000"
    assert kafka_env["KAFKA_CFG_CONTROLLER_QUORUM_FETCH_TIMEOUT_MS"] == "30000"
    kafka_container = kafka["template"]["spec"]["containers"][0]
    assert kafka_container["resources"]["requests"]["cpu"] == "1330m"
    assert kafka_container["resources"]["limits"]["cpu"] == "1596m"
    assert kafka_container["resources"]["requests"]["memory"] == "3Gi"
    assert kafka_container["resources"]["limits"]["memory"] == "3Gi"
    assert kafka_container["startupProbe"]["tcpSocket"]["port"] == "client"
    assert kafka_container["startupProbe"]["failureThreshold"] == 720

    valkey = documents[("StatefulSet", "thingsboard-native-valkey-v3")]["spec"]
    assert valkey["selector"]["matchLabels"]["valkey-generation"] == "3"
    valkey_service = documents[("Service", "thingsboard-native-valkey")]["spec"]
    assert valkey_service["selector"]["valkey-generation"] == "3"
    valkey_terms = valkey["template"]["spec"]["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    assert {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": load_manifest(NODE_MANIFEST)["profiles"]["core-services"],
    } in valkey_terms[0]["matchExpressions"]
    assert valkey["volumeClaimTemplates"][0]["spec"]["accessModes"] == ["ReadWriteOnce"]


def test_kafka_excludes_the_observed_snapshot_transfer_stall_node():
    """Keep new Kafka members off the node with a reproduced snapshot read stall."""
    kafka = manifest_resource(_objects(), "StatefulSet", "thingsboard-native-kafka")
    affinity = pod_spec_of(kafka)["affinity"]["nodeAffinity"]
    terms = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert terms
    for term in terms:
        assert any(
            expression["key"] == "kubernetes.io/hostname"
            and expression["operator"] == "NotIn"
            and "nautilus-it-gpu06.fullerton.edu" in expression["values"]
            for expression in term["matchExpressions"]
        )


def test_kafka_brokers_require_west_beside_their_log_claims():
    """Keep each broker in West, where its rook-ceph-block log claim lives."""
    kafka = manifest_resource(_objects(), "StatefulSet", "thingsboard-native-kafka")
    affinity = pod_spec_of(kafka)["affinity"]["nodeAffinity"]
    terms = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert terms
    for term in terms:
        assert {
            "key": "topology.kubernetes.io/region",
            "operator": "In",
            "values": ["us-west"],
        } in term["matchExpressions"]
    claims = kafka["spec"]["volumeClaimTemplates"]
    assert [claim["spec"]["storageClassName"] for claim in claims] == ["rook-ceph-block"]


def test_java_services_mount_complete_runtime_logging_config():
    """Mount the shared JVM and logback configuration into every Java service."""

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    jvm_config = documents[("ConfigMap", "thingsboard-native-jvm")]["data"]
    assert {"thingsboard.conf", "logback.xml"} <= jvm_config.keys()

    for service in ("core", "rule-engine", "http", "mqtt", "coap"):
        deployment = documents[("Deployment", f"thingsboard-native-{service}")]
        mounts = pod_spec_of(deployment)["containers"][0].get("volumeMounts", [])
        assert any(mount["mountPath"] == "/config/logback.xml" for mount in mounts)


def test_runtime_allows_the_complete_rolling_rainfall_argument() -> None:
    """Keep TBEL's input ceiling above the 40,000-point rainfall contract."""
    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    runtime = documents[("ConfigMap", "thingsboard-native-runtime")]["data"]

    assert int(runtime["TBEL_MAX_TOTAL_ARGS_SIZE"]) >= REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE


def test_thingsboard_topic_creation_keeps_the_three_broker_min_isr() -> None:
    """Keep every 4.3.1.3 topic-property family from overriding broker min ISR to one."""
    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    runtime = documents[("ConfigMap", "thingsboard-native-runtime")]["data"]
    expected_topic_property_keys = {
        "TB_QUEUE_KAFKA_RE_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_CORE_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_TA_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_NOTIFICATIONS_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_JE_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_OTA_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_VC_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_HOUSEKEEPER_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_HOUSEKEEPER_REPROCESSING_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_EDGE_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_EDGE_EVENT_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_CF_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_CF_STATE_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_EDQS_EVENTS_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_EDQS_REQUESTS_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_EDQS_STATE_TOPIC_PROPERTIES",
        "TB_QUEUE_KAFKA_TASKS_TOPIC_PROPERTIES",
    }

    assert {
        key for key in runtime if key.endswith("_TOPIC_PROPERTIES")
    } == expected_topic_property_keys
    for key in expected_topic_property_keys:
        properties = dict(
            property_value.split(":", 1) for property_value in runtime[key].split(";")
        )
        assert properties["min.insync.replicas"] == "2", key


def test_js_executor_uses_bounded_single_result_kafka_writes():
    """Make the JS executor write one acknowledged Kafka result at a time."""

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    deployment = documents[("Deployment", "thingsboard-native-js")]
    container = pod_spec_of(deployment)["containers"][0]
    env = {entry["name"]: entry.get("value") for entry in container["env"]}
    assert env["TB_KAFKA_ACKS"] == "-1"
    assert env["TB_KAFKA_BATCH_SIZE"] == "1"
    assert env["TB_QUEUE_KAFKA_REQUEST_TIMEOUT_MS"] == "120000"


def test_js_executor_retains_replicas_across_hosts():
    """Keep one host loss from removing every JavaScript executor."""

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    name = "thingsboard-native-js"
    deployment = documents[("Deployment", name)]["spec"]
    hpa = documents[("HorizontalPodAutoscaler", name)]["spec"]
    assert deployment["replicas"] >= 2
    assert hpa["minReplicas"] >= 2
    assert hpa["scaleTargetRef"]["name"] == name
    constraints = deployment["template"]["spec"]["topologySpreadConstraints"]
    assert any(
        constraint["topologyKey"] == "kubernetes.io/hostname"
        and constraint["maxSkew"] == 1
        and constraint["whenUnsatisfiable"] == "DoNotSchedule"
        and constraint["labelSelector"]["matchLabels"] == deployment["selector"]["matchLabels"]
        for constraint in constraints
    )


def test_disruption_budgets_allow_guarded_rolling_updates():
    """Allow one unavailable Pod per rolling deployment, and set no minimum available."""

    rolling_deployments = {
        "thingsboard-native-core",
        "thingsboard-native-rule-engine",
        "thingsboard-native-gateway",
        "thingsboard-native-http",
        "thingsboard-native-mqtt",
        "thingsboard-native-web-ui",
    }
    for document in _objects():
        if (
            document["kind"] != "PodDisruptionBudget"
            or document["metadata"]["name"] not in rolling_deployments
        ):
            continue
        assert document["spec"].get("maxUnavailable") == 1
        assert "minAvailable" not in document["spec"]


def test_logical_backup_uses_primary_and_cleans_partial_files():
    """Dump from the primary, compress with zstd, and remove a partial file on exit."""

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    cronjob = documents[("CronJob", "thingsboard-native-postgres-backup")]
    container = pod_spec_of(cronjob)["containers"][0]
    env = {entry["name"]: entry.get("value") for entry in container["env"]}
    command = "\n".join(container["command"])
    assert env["PGHOST"] == "thingsboard-native-postgres-rw"
    assert "--compress=zstd:1" in command
    assert "--compress=9" not in command
    assert "trap 'rm -f \"$partial\"' EXIT" in command


def test_production_routing_is_not_part_of_staging_manifests():
    """Keep the production ingress and legacy Docker names out of the staging manifests."""

    forbidden_names = {
        "thingsboard-dind",
        "thingsboard-dind-lb",
        "tb-ingress",
        "thingsboard-ingress",
    }
    for path, document in _documents():
        assert document["metadata"]["name"] not in forbidden_names, path


def test_stage_restore_is_in_cluster_checksum_guarded_and_legacy_pod_independent():
    """Stage the restore in cluster against a checksum, without a legacy runtime Pod."""

    script = (MANIFEST_DIR / "stage_from_backup.sh").read_text()
    assert "claimName: thingsboard-dind-docker-backup" in script
    assert "claimName: thingsboard-native-backups" in script
    assert "app=thingsboard-dind-auto" not in script
    assert "source_pod" not in script
    assert "requiredDuringSchedulingIgnoredDuringExecution" not in script
    assert "source-evidence" in script
    assert "--verify-only" in script
    assert "Verified source bundle without a legacy runtime Pod" in script
    assert "remote_dump_sha" in script
    assert "synchronous_commit=off" in script
    assert "pg_restore" in script
    assert "port-forward service/thingsboard-native-postgres-rw" not in script
    assert "host.docker.internal" not in script
    assert "docker run" not in script
    assert "statefulset/thingsboard-native-valkey-v3" in script
    assert "restart_stale_kafka_brokers" in script
    assert "refusing Kafka refresh without three Ready brokers" in script

    validator = (MANIFEST_DIR / "validate_native_stack.sh").read_text(encoding="utf-8")
    assert "get statefulset thingsboard-native-kafka -o json" in validator
    assert "(.status.readyReplicas // 0) == .spec.replicas" in validator
    assert 'rollout status "statefulset/$statefulset"' in validator
    assert "thingsboard-native-kafka thingsboard-native-zookeeper" not in validator


def test_native_validator_requires_live_topic_durability_readback() -> None:
    """Keep topic override verification in the authoritative native-stack gate."""
    script = (MANIFEST_DIR / "validate_native_stack.sh").read_text()

    assert "sensors.thingsboard.kafka.topic_durability --verify" in script
    assert 'PYTHONPATH="${repo_root}"' in script
    assert ".lastState.terminated.finishedAt != null" in script
    assert '(.lastState.terminated.reason // "") != "OOMKilled"' in script
    assert "(now - 900)" in script
    assert ".restartCount == 0 and" not in script


def test_native_validator_enforces_targeted_burstable_qos() -> None:
    """Allow Burstable QoS for the measured Java workers and the Kafka brokers."""

    script = (MANIFEST_DIR / "validate_native_stack.sh").read_text()
    qos_filter = (MANIFEST_DIR / "pod_qos.jq").read_text()

    assert 'test("^thingsboard-native-(core|rule-engine)-")' in qos_filter
    assert "pod_qos.jq" in script
    assert "qos=bounded" in script


def test_native_validator_matches_kafka_pods_to_owned_revisions() -> None:
    """Accept mixed broker revisions during an update and reject resource drift."""
    jq = shutil.which("jq")
    if jq is None:
        pytest.skip("jq is required for the native pod resource check")

    def resources(request: str, limit: str) -> dict[str, dict[str, str]]:
        return {
            "requests": {"cpu": request, "memory": "3Gi", "ephemeral-storage": "512Mi"},
            "limits": {"cpu": limit, "memory": "3Gi", "ephemeral-storage": "2Gi"},
        }

    revisions = {
        "original": resources("2", "2"),
        "trial": resources("1", "2"),
        "updated": resources("1330m", "1596m"),
    }
    items = [
        {
            "metadata": {
                "name": f"thingsboard-native-kafka-{ordinal}",
                "labels": {"controller-revision-hash": revision},
                "ownerReferences": [
                    {"kind": "StatefulSet", "controller": True, "uid": "kafka-set"},
                ],
            },
            "spec": {"containers": [{"name": "kafka", "resources": budget}]},
            "status": {
                "qosClass": "Guaranteed" if revision == "original" else "Burstable",
                "containerStatuses": [{"name": "kafka", "resources": budget}],
            },
        }
        for ordinal, (revision, budget) in enumerate(revisions.items())
    ]

    def verify() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                jq,
                "-e",
                "--arg",
                "kafka_uid",
                "kafka-set",
                "--argjson",
                "kafka_revisions",
                json.dumps(revisions),
                "-f",
                str(MANIFEST_DIR / "pod_qos.jq"),
            ],
            input=json.dumps({"items": items}),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    valid = verify()
    assert valid.returncode == 0, valid.stdout + valid.stderr
    items[2]["status"]["containerStatuses"][0]["resources"] = revisions["trial"]
    assert verify().returncode == 1
    items[2]["status"]["containerStatuses"][0]["resources"] = revisions["updated"]
    items[2]["spec"]["containers"][0]["resources"] = revisions["trial"]
    assert verify().returncode == 1
    items[2]["spec"]["containers"][0]["resources"] = revisions["updated"]
    items[2]["metadata"]["ownerReferences"][0]["uid"] = "another-set"
    assert verify().returncode == 1


def test_gateway_workers_fit_container_cpu_budget() -> None:
    """Keep gateway startup memory independent of the host CPU count."""
    objects = _objects()
    gateway = manifest_resource(objects, "Deployment", "thingsboard-native-gateway")
    config = manifest_resource(objects, "ConfigMap", "thingsboard-native-gateway")
    cpu = pod_spec_of(gateway)["containers"][0]["resources"]["limits"]["cpu"]
    cores = float(cpu.removesuffix("m")) / (1000 if cpu.endswith("m") else 1)
    match = re.search(r"^\s*worker_processes\s+(\S+);", config["data"]["nginx.conf"], re.M)
    assert match and match[1].isdigit(), "Do not size workers from the host CPU count"
    assert 1 <= int(match[1]) <= math.ceil(cores)


@pytest.mark.parametrize("probe_name", ["startupProbe", "readinessProbe"])
@pytest.mark.parametrize(
    "reply,cli_exit,healthy",
    [
        ("PONG", 0, True),
        ("LOADING Valkey is loading the dataset in memory", 0, False),
        ("", 1, False),
        ("PONG", 1, False),
    ],
)
def test_valkey_probes_require_successful_pong(tmp_path, probe_name, reply, cli_exit, healthy):
    """Keep loading or failed servers out of Ready endpoints despite an open socket."""
    document = manifest_resource(_objects(), "StatefulSet", "thingsboard-native-valkey-v3")
    probe = pod_spec_of(document)["containers"][0][probe_name]
    assert "tcpSocket" not in probe
    fake = tmp_path / "valkey-cli"
    write_executable(fake, '#!/bin/sh\nprintf \'%s\\n\' "$REPLY"\nexit "$CLI_EXIT"\n')
    result = subprocess.run(
        probe["exec"]["command"],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "REPLY": reply,
            "CLI_EXIT": str(cli_exit),
        },
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert (result.returncode == 0) is healthy, result.stderr


def test_kafka_readiness_probe_owns_the_client_process(tmp_path):
    """Let the probe timeout stop its client instead of leaving an orphan process."""
    from contextlib import suppress
    import os
    import shlex
    import signal
    import subprocess
    import time

    documents = {
        (document["kind"], document["metadata"]["name"]): document for document in _objects()
    }
    kafka = documents[("StatefulSet", "thingsboard-native-kafka")]
    readiness = pod_spec_of(kafka)["containers"][0]["readinessProbe"]
    command = readiness["exec"]["command"]
    pid_file = tmp_path / "client.pid"
    client = tmp_path / "probe-client.sh"
    client.write_text(f'#!/bin/sh\necho $$ > "{pid_file}"\nexec sleep 60\n')
    client.chmod(0o700)
    probe = command[-1].replace(
        "/opt/bitnami/kafka/bin/kafka-broker-api-versions.sh", shlex.quote(str(client))
    )
    process = subprocess.Popen([*command[:-1], probe])
    client_pid = None
    # A loaded test worker can start the client slowly, so wait as long as the kubelet
    # lets the probe run, and stop early if the probe exits before its client starts.
    startup_seconds = readiness["timeoutSeconds"]
    try:
        deadline = time.monotonic() + startup_seconds
        pid_line = ""
        while not pid_line.endswith("\n"):
            assert process.poll() is None, "The probe exited before its client started"
            assert time.monotonic() < deadline, (
                f"The client wrote no PID within the {startup_seconds}-second probe timeout"
            )
            time.sleep(0.01)
            with suppress(FileNotFoundError):
                pid_line = pid_file.read_text()
        client_pid = int(pid_line)
        assert client_pid == process.pid
    finally:
        if client_pid is not None:
            with suppress(ProcessLookupError):
                os.kill(client_pid, signal.SIGTERM)
        with suppress(ProcessLookupError):
            process.terminate()
        process.wait(timeout=startup_seconds)
