"""Shared fake kubectl helpers for Kubernetes failure-log tests."""

from __future__ import annotations

from dataclasses import dataclass
import textwrap
from pathlib import Path

from tests.support.shell_script_test_support import write_executable


def write_current_pod_job_lookup_kubectl_fake(
    path: Path,
    *,
    namespace: str = "demo-ns",
    pod_name: str = "demo-pod",
    job_name: str = "demo-job",
) -> None:
    """Write a ``kubectl`` fake that resolves the owning Job for one pod.

    Args:
        path: Destination executable path.
        namespace: Namespace accepted after ``kubectl -n``.
        pod_name: Pod name inspected by the wrapper.
        job_name: Job name returned for the pod owner lookup.
    """
    write_executable(
        path,
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import sys

            NAMESPACE = {namespace!r}
            POD_NAME = {pod_name!r}
            JOB_NAME = {job_name!r}

            args = sys.argv[1:]
            if args and args[0].startswith("--request-timeout="):
                args = args[1:]
            if args[:2] == ["-n", NAMESPACE]:
                args = args[2:]

            if args[:3] == ["get", "pod/" + POD_NAME, "-o"]:
                print(JOB_NAME)
                raise SystemExit(0)

            print("unhandled kubectl args: " + repr(args), file=sys.stderr)
            raise SystemExit(1)
            """
        ),
    )


def write_failing_target_lookup_kubectl_fake(path: Path) -> None:
    """Write a ``kubectl`` fake that records and rejects a pod-owner lookup.

    Args:
        path: Destination executable path. ``KUBECTL_LOG`` selects its argument log.
    """

    write_executable(
        path,
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"${KUBECTL_LOG}"\n'
        "exit 1\n",
    )


def write_job_failure_log_kubectl_fake(
    path: Path,
    *,
    namespace: str = "demo-ns",
    job_name: str = "demo-job",
    pod_name: str = "demo-pod",
    pod_status: str = "Running",
    job_failed: bool = False,
    wait_fails: bool = False,
) -> None:
    """Write a ``kubectl`` fake for job failure-log persistence tests.

    The fake handles the command shapes used by ``check_job.sh``, ``wait_job.sh``, and
    ``persist_k8s_failure_logs.sh``: job status lookup, waits, pod listing, job/pod
    describe output, and current/previous logs.

    Args:
        path: Destination executable path.
        namespace: Namespace accepted after ``kubectl -n``.
        job_name: Job name returned and inspected by the fake.
        pod_name: Pod name returned by selector queries.
        pod_status: Status shown in ``kubectl get pods`` output.
        job_failed: Whether job status JSONPath queries report a failed job.
        wait_fails: Whether ``kubectl wait`` exits nonzero.
    """
    write_executable(
        path,
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import sys

            NAMESPACE = {namespace!r}
            JOB_NAME = {job_name!r}
            POD_NAME = {pod_name!r}
            POD_STATUS = {pod_status!r}
            JOB_FAILED = {job_failed!r}
            WAIT_FAILS = {wait_fails!r}

            args = sys.argv[1:]
            if args[:2] == ["-n", NAMESPACE]:
                args = args[2:]

            job_resource = "job/" + JOB_NAME
            pod_resource = "pod/" + POD_NAME
            job_selector = "job-name=" + JOB_NAME

            if args and args[0] == "wait":
                if WAIT_FAILS:
                    print("timed out waiting for job", file=sys.stderr)
                    raise SystemExit(1)
                raise SystemExit(0)

            if args[:1] == ["get"] and args[1:2] == [job_resource] and "-o" not in args:
                raise SystemExit(0)

            if args[:3] == ["get", job_resource, "-o"]:
                expr = args[3]
                if expr == "jsonpath={{.status.succeeded}}":
                    print("0" if JOB_FAILED else "1")
                elif expr == "jsonpath={{.status.failed}}":
                    print("1" if JOB_FAILED else "0")
                elif expr == "jsonpath={{.status.active}}":
                    print("0")
                else:
                    print("unhandled jsonpath: " + expr, file=sys.stderr)
                    raise SystemExit(1)
                raise SystemExit(0)

            if args[:2] == ["describe", job_resource]:
                print("job describe output")
                raise SystemExit(0)

            if args[:4] == ["get", "pods", "-l", job_selector]:
                if any(part.startswith("jsonpath=") for part in args):
                    print(POD_NAME)
                else:
                    print("NAME STATUS")
                    print(POD_NAME + " " + POD_STATUS)
                raise SystemExit(0)

            if args[:3] == ["logs", "-l", job_selector]:
                print("job logs output")
                raise SystemExit(0)

            if args[:2] == ["describe", pod_resource]:
                print("pod describe output")
                raise SystemExit(0)

            if args[:2] == ["logs", pod_resource]:
                if "--previous" in args:
                    print("previous pod logs output")
                else:
                    print("pod logs output")
                raise SystemExit(0)

            print("unhandled kubectl args: " + repr(args), file=sys.stderr)
            raise SystemExit(1)
            """
        ),
    )


@dataclass(frozen=True)
class ControllerFailureLogKubectlFake:
    """Settings for a controller ``kubectl`` fake used by persisted-bundle tests."""

    resource_kind: str
    resource_name: str
    selector: str
    pod_name: str
    pods_output: str
    describe_output: str
    pod_describe_output: str
    pod_logs_output: str
    previous_pod_logs_output: str
    namespace: str = "demo-ns"
    rollout_status_output: str = "rollout complete"
    rollout_fails: bool = False
    related_resource: str = ""
    related_output: str = ""
    cronjob_name: str = ""
    cronjob_schedule: str = "0 3 * * *"
    cronjob_resources: str = "100m 128Mi 500m 256Mi"


def write_controller_failure_log_kubectl_fake(
    path: Path,
    config: ControllerFailureLogKubectlFake,
) -> None:
    """Write a ``kubectl`` fake for controller failure-log persistence tests.

    Args:
        path: Destination executable path.
        config: Scenario settings and command outputs for the fake.
    """
    write_executable(
        path,
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import sys

            NAMESPACE = {config.namespace!r}
            RESOURCE_KIND = {config.resource_kind!r}
            RESOURCE_NAME = {config.resource_name!r}
            SELECTOR = {config.selector!r}
            POD_NAME = {config.pod_name!r}
            PODS_OUTPUT = {config.pods_output!r}
            DESCRIBE_OUTPUT = {config.describe_output!r}
            POD_DESCRIBE_OUTPUT = {config.pod_describe_output!r}
            POD_LOGS_OUTPUT = {config.pod_logs_output!r}
            PREVIOUS_POD_LOGS_OUTPUT = {config.previous_pod_logs_output!r}
            ROLLOUT_STATUS_OUTPUT = {config.rollout_status_output!r}
            ROLLOUT_FAILS = {config.rollout_fails!r}
            RELATED_RESOURCE = {config.related_resource!r}
            RELATED_OUTPUT = {config.related_output!r}
            CRONJOB_NAME = {config.cronjob_name!r}
            CRONJOB_SCHEDULE = {config.cronjob_schedule!r}
            CRONJOB_RESOURCES = {config.cronjob_resources!r}

            args = sys.argv[1:]
            if args[:2] == ["-n", NAMESPACE]:
                args = args[2:]

            resource = RESOURCE_KIND + "/" + RESOURCE_NAME
            pod_resource = "pod/" + POD_NAME

            if (
                CRONJOB_NAME
                and args[:3] == ["get", "cronjob", CRONJOB_NAME]
                and "-o" not in args
            ):
                raise SystemExit(0)

            if CRONJOB_NAME and args[:4] == ["get", "cronjob", CRONJOB_NAME, "-o"]:
                expr = args[4]
                if "spec.schedule" in expr:
                    print(CRONJOB_SCHEDULE)
                elif "resources.requests.cpu" in expr:
                    print(CRONJOB_RESOURCES)
                else:
                    print("unhandled cronjob jsonpath: " + expr, file=sys.stderr)
                    raise SystemExit(1)
                raise SystemExit(0)

            if CRONJOB_NAME and args[:2] == ["create", "job"]:
                if args[2].startswith("--from=cronjob/" + CRONJOB_NAME):
                    raise SystemExit(0)

            if CRONJOB_NAME and args and args[0] == "wait":
                raise SystemExit(0)

            if args[:3] == ["rollout", "status", resource]:
                print(ROLLOUT_STATUS_OUTPUT, file=sys.stderr if ROLLOUT_FAILS else sys.stdout)
                raise SystemExit(1 if ROLLOUT_FAILS else 0)

            if args[:2] == ["describe", resource]:
                print(DESCRIBE_OUTPUT)
                raise SystemExit(0)

            if args[:3] == ["get", resource, "-o"]:
                print(SELECTOR + ",")
                raise SystemExit(0)

            if RELATED_RESOURCE and args[:4] == ["get", RELATED_RESOURCE, "-l", SELECTOR]:
                print(RELATED_OUTPUT)
                raise SystemExit(0)

            if args[:4] == ["get", "pods", "-l", SELECTOR]:
                if any(part.startswith("jsonpath=") for part in args):
                    print(POD_NAME)
                else:
                    print(PODS_OUTPUT)
                raise SystemExit(0)

            if args[:2] == ["describe", pod_resource]:
                print(POD_DESCRIBE_OUTPUT)
                raise SystemExit(0)

            if args[:2] == ["logs", pod_resource]:
                if "--previous" in args:
                    print(PREVIOUS_POD_LOGS_OUTPUT)
                else:
                    print(POD_LOGS_OUTPUT)
                raise SystemExit(0)

            print("unhandled kubectl args: " + repr(args), file=sys.stderr)
            raise SystemExit(1)
            """
        ),
    )
