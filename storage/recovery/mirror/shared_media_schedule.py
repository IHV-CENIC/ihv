"""Render suspended mirror CronJobs for the writer and its indexed readers."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import yaml

from k8s.images.image_push_pipeline import IMAGES, prepare
from storage.recovery.mirror.shared_media_verification import CONTROL, SHA256


ROOT = Path(__file__).resolve().parents[3]
_JOB_NAME_LABEL = "batch.kubernetes.io/job-name"
_JOB_UID_FIELD = "metadata.labels['batch.kubernetes.io/controller-uid']"
_READER_INDEX_FIELD = "metadata.labels['batch.kubernetes.io/job-completion-index']"


def _pod(cronjob: dict[str, Any]) -> dict[str, Any]:
    return cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]


def _claim_uid(claims: list[dict[str, Any]], namespace: str, name: str) -> str:
    matches = [
        claim
        for claim in claims
        if claim["metadata"]["namespace"] == namespace and claim["metadata"]["name"] == name
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one claim record for {namespace}/{name}.")
    claim = matches[0]
    uid = claim["metadata"].get("uid")
    if (
        claim.get("status", {}).get("phase") != "Bound"
        or claim["metadata"].get("deletionTimestamp")
        or not isinstance(uid, str)
        or not uid
    ):
        raise ValueError(f"Expected a live Bound claim for {namespace}/{name}.")
    return uid


def _published_image(worker: dict[str, Any], receipt: dict[str, Any], context: str) -> str:
    repository = worker["image"].split("@", 1)[0]
    image = receipt.get("immutable_image", "")
    prefix = f"{repository}@sha256:"
    if (
        not SHA256.fullmatch(context)
        or receipt.get("status") not in {"published", "reused"}
        or receipt.get("inputs_sha256") != context
        or receipt.get("image") != f"{repository}:inputs-{context}"
        or not isinstance(image, str)
        or not image.startswith(prefix)
        or not SHA256.fullmatch(image.removeprefix(prefix))
    ):
        raise ValueError(
            "The published CI receipt must match the current mirror image inputs."
        )
    return image


def _expose_field(worker: dict[str, Any], name: str, field: str) -> None:
    worker["env"].append({"name": name, "valueFrom": {"fieldRef": {"fieldPath": field}}})


def render_schedule(
    baseline: dict[str, Any],
    receipt: dict[str, Any],
    context: str,
    claims: list[dict[str, Any]],
    west_nodes: list[str],
    mirror_nodes: list[str],
    *,
    destination_region: str,
) -> dict[str, Any]:
    """Render three suspended CronJobs from the writer, CI image, and claims.

    The repository writer records the live schedule state, which can be running. The rendered
    writer and readers start suspended whatever that state is.
    """
    if baseline["kind"] != "CronJob":
        raise ValueError("Expected the mirror CronJob template.")
    for nodes in (west_nodes, mirror_nodes):
        if not nodes or any(not node for node in nodes) or len(set(nodes)) != len(nodes):
            raise ValueError("Each reader role requires distinct node names.")
    writer = deepcopy(baseline)
    writer["spec"]["suspend"] = True
    writer_name = writer["metadata"]["name"]
    namespace = writer["metadata"]["namespace"]
    pod = _pod(writer)
    volumes = {volume["name"]: volume for volume in pod["volumes"]}
    west = _claim_uid(
        claims, namespace, volumes["source"]["persistentVolumeClaim"]["claimName"]
    )
    destination_claim = volumes["mirror"]["persistentVolumeClaim"]["claimName"]
    destination = _claim_uid(claims, namespace, destination_claim)
    if west == destination:
        raise ValueError("The West source and destination claim UIDs must differ.")
    (worker,) = pod["containers"]
    worker["image"] = _published_image(worker, receipt, context)
    for resources in worker["resources"].values():
        resources["ephemeral-storage"] = "2Gi"
    volumes["temporary"]["emptyDir"]["sizeLimit"] = "2Gi"
    _expose_field(worker, "IHV_MIRROR_JOB_NAME", f"metadata.labels['{_JOB_NAME_LABEL}']")
    _expose_field(worker, "IHV_MIRROR_JOB_UID", _JOB_UID_FIELD)
    _expose_field(worker, "IHV_MIRROR_NAMESPACE", "metadata.namespace")

    readers = []
    west_region = pod["nodeSelector"]["topology.kubernetes.io/region"]
    for role, nodes, data_volume, claim_uid, region in (
        ("west", west_nodes, "source", west, west_region),
        ("east", mirror_nodes, "mirror", destination, destination_region),
    ):
        reader = deepcopy(writer)
        reader_name = "west-reader" if role == "west" else "destination-reader"
        name = f"{writer_name}-{reader_name}"
        reader["metadata"]["name"] = name
        reader["metadata"]["labels"]["app.kubernetes.io/name"] = name
        job = reader["spec"]["jobTemplate"]["spec"]
        job.update(completions=len(nodes), parallelism=len(nodes), completionMode="Indexed")
        labels = {"app.kubernetes.io/name": name}
        job["template"]["metadata"]["labels"].update(labels)
        reader_pod = job["template"]["spec"]
        reader_pod["nodeSelector"]["topology.kubernetes.io/region"] = region
        affinity = reader_pod["affinity"]
        required = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
        required["nodeSelectorTerms"] = [
            {
                **term,
                "matchFields": [
                    *term.get("matchFields", []),
                    {"key": "metadata.name", "operator": "In", "values": [node]},
                ],
            }
            for term in required["nodeSelectorTerms"]
            for node in nodes
        ]
        affinity["podAntiAffinity"] = {
            "requiredDuringSchedulingIgnoredDuringExecution": [
                {
                    "labelSelector": {"matchLabels": labels},
                    "matchLabelKeys": [_JOB_NAME_LABEL],
                    "topologyKey": "kubernetes.io/hostname",
                }
            ]
        }
        reader_pod["volumes"] = [
            volume
            for volume in reader_pod["volumes"]
            if volume["name"] in {data_volume, "mirror", "temporary"}
        ]
        (reader_worker,) = reader_pod["containers"]
        # A reader holds one shard, not the full inventory, so it keeps its own budget.
        for resources in reader_worker["resources"].values():
            resources.update(cpu="1", memory="2Gi")
        reader_worker["command"][-1] = "read-shards"
        reader_worker["args"] = [
            "--verification-cronjob",
            name,
            "--east-claim",
            destination,
            "--proof-role",
            role,
            "--claim-uid",
            claim_uid,
        ]
        _expose_field(reader_worker, "IHV_MIRROR_READER_INDEX", _READER_INDEX_FIELD)
        reader_worker["volumeMounts"] = [
            {"name": data_volume, "mountPath": "/source", "readOnly": True},
            {
                "name": "mirror",
                "mountPath": "/verification",
                "subPath": f"{CONTROL}/verification",
            },
            {"name": "temporary", "mountPath": "/tmp"},
        ]
        readers.append(reader)

    for resources in worker["resources"].values():
        resources["memory"] = "4Gi"
    worker["args"] = [
        *worker.get("args", []),
        "--verification-cronjob",
        writer_name,
        "--west-claim",
        west,
        "--east-claim",
        destination,
        "--west-readers",
        str(len(west_nodes)),
        "--east-readers",
        str(len(mirror_nodes)),
    ]
    return {"apiVersion": "v1", "kind": "List", "items": [writer, *readers]}


def main() -> None:
    """Write a reviewed schedule manifest without a Kubernetes mutation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", choices=("east", "pacific"), required=True)
    parser.add_argument("--ci-receipt", type=Path, required=True)
    parser.add_argument(
        "--claims", type=Path, required=True, help="Kubernetes PVC list in JSON"
    )
    parser.add_argument("--west-node", action="append", required=True)
    parser.add_argument("--mirror-node", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    template = ROOT / f"storage/k8s/ihv-data-cephfs-{args.region}-mirror.yaml"
    (baseline,) = [
        row for row in yaml.safe_load_all(template.read_text()) if row["kind"] == "CronJob"
    ]
    receipt = json.loads(args.ci_receipt.read_text())
    claims = json.loads(args.claims.read_text())["items"]
    with TemporaryDirectory() as scratch:
        context = prepare(
            ROOT, IMAGES["s3-mirror"], Path(scratch) / "context.tgz"
        ).inputs_sha256
    try:
        plan = render_schedule(
            baseline,
            receipt,
            context,
            claims,
            args.west_node,
            args.mirror_node,
            destination_region="us-east" if args.region == "east" else "us-west",
        )
    except ValueError as error:
        parser.error(str(error))
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(plan, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
