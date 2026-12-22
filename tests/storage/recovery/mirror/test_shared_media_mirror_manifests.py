"""Keep the mirror Jobs and CronJobs on separate mounts, retries, and resource limits."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


def _east_mirror_document(kind: str) -> dict:
    """Return the document of this kind from the East mirror manifest."""
    return manifest_resource(Path("storage/k8s/ihv-data-cephfs-east-mirror.yaml"), kind)


def test_deployed_copy_and_readback_keep_independent_mounts():
    """Mount West read-only in the copy and only a read-only East claim in the readback."""
    claim = _east_mirror_document("PersistentVolumeClaim")
    assert claim["metadata"]["name"] == "ihv-data-cephfs-east-v1"
    assert claim["spec"]["storageClassName"] == "rook-cephfs-east"
    assert claim["spec"]["resources"]["requests"]["storage"] == "10Ti"
    cron = _east_mirror_document("CronJob")
    assert cron["spec"]["concurrencyPolicy"] == "Forbid"
    # The East schedule passed its reader on December 12 and runs.
    assert cron["spec"]["suspend"] is False
    spec = pod_spec_of(cron)
    assert spec["automountServiceAccountToken"] is False
    volumes = {v["name"]: v for v in spec["volumes"]}
    assert volumes["source"]["persistentVolumeClaim"] == {
        "claimName": "ihv-data-cephfs-west-v1",
        "readOnly": True,
    }
    reader = yaml.safe_load(
        Path("storage/k8s/ihv-data-cephfs-east-readback.job.yaml").read_text()
    )
    reader_spec = pod_spec_of(reader)
    assert reader_spec["automountServiceAccountToken"] is False
    claims = [
        v["persistentVolumeClaim"]
        for v in reader_spec["volumes"]
        if "persistentVolumeClaim" in v
    ]
    assert claims == [{"claimName": "ihv-data-cephfs-east-v1", "readOnly": True}]


def test_east_writer_replaces_a_failed_pod_within_the_deadline():
    """A failed copy Pod gets a replacement Pod, not a failed run.

    Node remediation taints a failed node out of service, and the taint manager marks the
    evicted Pod DisruptionTarget=True. That Pod does not count as a failure. A command that
    exits nonzero counts as one failure, and the Job starts a replacement Pod up to 6 times
    within its deadline. A new writer loads the saved proofs and continues with the next
    unproven batch. The waits between retries start at 10 seconds and double, about 10 minutes
    in all, so they also cover a CephFS session of a lost Pod that still holds the lock. The
    reader Job retries each of its shards on its own.
    """
    job = _east_mirror_document("CronJob")["spec"]["jobTemplate"]["spec"]
    assert job["backoffLimit"] == 6
    assert job["activeDeadlineSeconds"] == 72000
    assert job["podFailurePolicy"] == {
        "rules": [
            {
                "action": "Ignore",
                "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
            }
        ]
    }
    assert job["template"]["spec"]["restartPolicy"] == "Never"


def test_east_writer_memory_holds_a_batch_of_many_small_files():
    """The writer keeps 3 GiB, with the request equal to the limit.

    The writer holds the full source inventory and one proof batch in memory. On December 9
    a batch of 518,661 small files reached the 2 GiB limit, and the kernel stopped the writer
    9 seconds into its destination checksums. The comparison of a 170,567-file batch added
    0.5 GiB, so the large batch needs about 2.45 GiB. The lowest hourly mean use was 0.81 GiB.
    A limit of 4 GiB puts that hour near the 20% underuse alert.
    """
    (container,) = pod_spec_of(_east_mirror_document("CronJob"))["containers"]
    assert container["resources"]["requests"]["memory"] == "3Gi"
    assert container["resources"]["limits"]["memory"] == "3Gi"


def test_east_writer_cpu_fits_a_run_that_reuses_proofs():
    """The writer requests 1 core and may use 1.2, the most that a limit adds to a request.

    The run of December 13 reused the proofs of 1,021,069 files and read 7,565 changed files.
    It used 0.20 cores on average, 0.72 at p95, and 1.05 at peak, of a 2-core request. The
    underuse alert watches only Pods that request more than 1 core.
    """
    (container,) = pod_spec_of(_east_mirror_document("CronJob"))["containers"]
    assert container["resources"]["requests"]["cpu"] == "1"
    assert container["resources"]["limits"]["cpu"] == "1200m"


def test_east_writer_saves_the_log_of_a_failed_copy():
    """The writer runs the wrapper from its image, so a copy that fails keeps its log in S3.

    A copy that stops at its deadline also keeps its log. The writer needs no init container.
    The wrapper hides the S3 keys from the copy command and sends no message. The reader has no
    environment variables or credentials.
    """
    writer = pod_spec_of(_east_mirror_document("CronJob"))
    reader = pod_spec_of(
        yaml.safe_load(Path("storage/k8s/ihv-data-cephfs-east-readback.job.yaml").read_text())
    )
    (mirror,) = writer["containers"]
    assert "initContainers" not in writer
    assert mirror["command"] == [
        "python3",
        "-B",
        "/opt/ihv/failure-logging.pyz",
        "--",
        "python3",
        "-B",
        "-m",
        "storage.recovery.mirror.shared_media_mirror",
        "copy",
    ]
    env = {entry["name"]: entry.get("value") for entry in mirror["env"]}
    assert "envFrom" not in mirror
    assert "SLACK_WEBHOOK_URL" not in env
    assert env["LOG_S3_BUCKET"] == "ihv-cenic"
    assert env["LOG_S3_PREFIX"] == "_logs"
    assert env["SEND_FAILURE_ALERTS"] == "0"
    assert env["PERSIST_COMMAND_LOGS_ONLY"] == "1"
    assert env["FAILURE_LOG_HIDE_S3_KEYS"] == "1"
    assert int(env["PERSIST_LOG_MAX_BYTES"]) > 0
    assert {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"} <= set(
        env["PERSIST_LOG_REDACT_ENV"].split(",")
    )
    upload_seconds = int(env["PERSIST_HELPER_TIMEOUT_SECONDS"])
    wrapper_term_wait_seconds = 10
    assert upload_seconds + wrapper_term_wait_seconds < writer["terminationGracePeriodSeconds"]
    (reader_container,) = reader["containers"]
    assert reader_container["image"] == mirror["image"]
    assert "env" not in reader_container
    assert "envFrom" not in reader_container


def test_pacific_uses_existing_claim_and_both_regional_schedules_are_daily():
    """Run both regional mirrors daily at 10:13 UTC, with Pacific on its existing claim."""
    docs = manifest_documents(Path("storage/k8s/ihv-data-cephfs-pacific-mirror.yaml"))
    assert not any(d["kind"] == "PersistentVolumeClaim" for d in docs)
    pacific = manifest_resource(docs, "CronJob")
    for region, claim in [("east", "ihv-data-cephfs-east-v1"), ("pacific", "ihv-data-cephfs")]:
        cron = manifest_resource(
            Path(f"storage/k8s/ihv-data-cephfs-{region}-mirror.yaml"), "CronJob"
        )
        assert cron["spec"]["suspend"] is False
        assert cron["spec"]["schedule"] == "13 10 * * *"
        assert cron["spec"]["timeZone"] == "Etc/UTC"
        assert cron["spec"]["concurrencyPolicy"] == "Forbid"
        spec = pod_spec_of(cron)
        assert next(v for v in spec["volumes"] if v["name"] == "mirror")[
            "persistentVolumeClaim"
        ] == {"claimName": claim}
        reader = yaml.safe_load(
            Path(f"storage/k8s/ihv-data-cephfs-{region}-readback.job.yaml").read_text()
        )
        assert [
            v["persistentVolumeClaim"]
            for v in pod_spec_of(reader)["volumes"]
            if "persistentVolumeClaim" in v
        ] == [{"claimName": claim, "readOnly": True}]
    assert pacific["metadata"]["name"] == "ihv-data-mirror-pacific"
