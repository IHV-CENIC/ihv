"""Provide complete Job observations for prepared metadata retry contracts."""

from copy import deepcopy
from hashlib import sha256
import json

from tests.support.direct_odm_batch_runner_test_support import BatchApiError
from ingestion.odm.direct_odm_local_job import build_local_odm_job
from ingestion.odm.direct_odm_batch_job_support import direct_odm_retry_job_name
from ingestion.odm.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
    odm_retry_metadata_job_name,
)


def failed_entry(name="native-survey-metadata-retry"):
    """Return an approved synthetic local entry with one failed metadata identity."""
    return {
        "asset_class": "drone_rgb_image",
        "dataset_id": name,
        "file_count": 4,
        "processing_file_count": 4,
        "total_size": 1024,
        "set_prefix": "IHV/SORTED/UGCS/Big-2/2026-06-08/m3m/DJI_SYNTHETIC",
        "source_image_selection": "m3m_rgb",
        "source_image_scope": "root_native_only",
        "workspace_mode": "node_local",
        "execution": {
            "state": "failed",
            "reason": "odm_metadata_job_failed",
            "odm_metadata_job_name": odm_metadata_job_name(name),
            "odm_metadata_job_namespace": "ihv-cenic",
            "odm_metadata_job_uid": "original-uid",
            "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
        },
    }


def reviewed_processor(entry, token):
    """Render the pre-existing local retry contract independently of the queue owner."""
    name = direct_odm_retry_job_name(entry["dataset_id"], token)
    job = build_local_odm_job(
        entry,
        batch_id="direct-retry-" + token,
        job_name=name,
        require_metadata=True,
        metadata_job_name=odm_retry_metadata_job_name(entry["dataset_id"], token),
    )
    labels = {
        **job["metadata"]["labels"],
        "ihv.cenic/retry-of": entry["execution"]["odm_metadata_job_name"][:63],
        "ihv.cenic/retry-token": token,
    }
    job["metadata"]["labels"] = labels
    job["spec"]["template"]["metadata"]["labels"] = labels
    return job


def digest(value):
    """Use the reviewed operation's canonical JSON digest."""
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class RetryBatchApi:
    """Record actual creations separately from native dry-run defaulting."""

    def __init__(self, entry, token):
        """Retain the two exact metadata identities and their terminal observations."""
        self.created = []
        self.dry_runs = []
        self.lose_response = False
        self.jobs = {}
        for name, uid, condition in [
            (entry["execution"]["odm_metadata_job_name"], "original-uid", "Failed"),
            (
                odm_retry_metadata_job_name(entry["dataset_id"], token),
                "metadata-uid",
                "Complete",
            ),
        ]:
            self.jobs[name] = {
                "metadata": {"name": name, "namespace": "ihv-cenic", "uid": uid},
                "status": {
                    "conditions": [{"type": condition, "status": "True"}],
                    "succeeded" if condition == "Complete" else "failed": 1,
                },
            }

    def read_namespaced_job(self, *, name, namespace, **kwargs):
        """Return an authoritative full observation or an actual missing response."""
        assert namespace == "ihv-cenic"
        if name not in self.jobs:
            raise BatchApiError(404)
        return deepcopy(self.jobs[name])

    def create_namespaced_job(self, *, namespace, body, dry_run=None, **kwargs):
        """Default generated UID labels while keeping dry-runs separate from creation."""
        assert namespace == "ihv-cenic"
        if dry_run is None and body["metadata"]["name"] in self.jobs:
            raise BatchApiError(409)
        result = json.loads(json.dumps(body))
        uid = "dry-run-uid" if dry_run else "processor-uid"
        result["metadata"]["uid"] = uid
        result["spec"]["selector"] = {
            "matchLabels": {"batch.kubernetes.io/controller-uid": uid}
        }
        result["spec"]["template"]["metadata"]["labels"].update(
            {
                "batch.kubernetes.io/controller-uid": uid,
                "controller-uid": uid,
                "batch.kubernetes.io/job-name": body["metadata"]["name"],
                "job-name": body["metadata"]["name"],
            }
        )
        result["status"] = {"active": 1}
        if dry_run:
            assert dry_run == "All"
            self.dry_runs.append(deepcopy(body))
        else:
            self.created.append(deepcopy(body))
            self.jobs[body["metadata"]["name"]] = deepcopy(result)
            if self.lose_response:
                raise TimeoutError("creation response lost")
        return result

    def list_namespaced_job(self, *, namespace, label_selector, **kwargs):
        """Include every unfinished processor reservation, including pending Jobs."""
        assert namespace == "ihv-cenic"
        return {
            "items": [
                deepcopy(j)
                for j in self.jobs.values()
                if j.get("metadata", {}).get("labels", {}).get("ihv.cenic/stage")
                == "direct-odm"
            ]
        }

    def reserve(self, count):
        """Reserve existing processor slots without creating queue work."""
        for i in range(count):
            self.jobs[f"busy-{i}"] = {
                "metadata": {"name": f"busy-{i}", "labels": {"ihv.cenic/stage": "direct-odm"}},
                "status": {"active": 1},
            }


def prepared_retry(tmp_path, api_type=RetryBatchApi):
    """Approve one synthetic retry through the public queue interface."""
    from types import SimpleNamespace
    from ingestion.odm.prepared_metadata_retry import (
        MetadataRetryApproval,
        queue_prepared_metadata_retry,
    )

    entry = failed_entry()
    expected = reviewed_processor(entry, "node-one")
    api = api_type(entry, "node-one")
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(expected),
        reason="metadata node failed",
        approved_by="operator",
    )
    queue_prepared_metadata_retry(entry, approval, batch_api=api)
    return SimpleNamespace(
        entry=entry,
        api=api,
        approval=approval,
        expected=expected,
        context=SimpleNamespace(batch_api=api, submit=True, report_directory=tmp_path),
    )


def advance_retry(q):
    """Advance the same state handler used by a production scheduler tick."""
    from ingestion.odm.direct_odm_batch_transitions import advance_execution_state

    return advance_execution_state(q.entry, q.entry["execution"], {}, {}, context=q.context)
