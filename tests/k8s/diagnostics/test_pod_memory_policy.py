"""Exercise the on-demand RSS check against synthetic Prometheus samples."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from k8s.diagnostics.prometheus_query import load_query_set

GIB = 2**30
UID = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
OLD_UID = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"


@pytest.mark.parametrize("namespace", ["", "a|b", 'a"} or up{job="b', "a" * 64, "-a"])
def test_memory_policy_needs_one_namespace(namespace: str) -> None:
    """Reject empty or nonliteral namespaces before sending a request."""
    with pytest.raises(ValueError, match="namespace"):
        load_query_set("pod_memory_policy", [f"namespace={namespace}"])


def test_memory_policy_ratios(tmp_path: Path) -> None:
    """Compare complete running Pods by UID, including active native sidecars once."""
    promtool = shutil.which("promtool")
    assert promtool, "promtool is required to evaluate the RSS query"
    query = load_query_set("pod_memory_policy", ["namespace=team-a"])
    assert list(query.queries) == ["rss_request_ratio"]
    samples = []

    def sample(metric: str, labels: str, value: int = 1) -> None:
        """Write a single sample per input time series."""
        samples.append({"series": f"{metric}{{{labels}}}", "values": str(value)})

    def pod(name: str, *, namespace: str = "team-a", uid: str = UID, running: int = 1) -> str:
        """Return the labels of a Pod with one phase sample."""
        labels = f'namespace="{namespace}",pod="{name}",uid="{uid}"'
        sample("kube_pod_status_phase", labels + ',phase="Running"', running)
        return labels

    def container(
        labels: str,
        *,
        name: str = "app",
        rss: int | None = GIB,
        request: int | None = 4 * GIB,
        sidecar: int | None = None,
    ) -> None:
        """Give each container inventory, optional requests and optional cAdvisor data."""
        cadvisor = labels.partition(",uid=")[0] + f',container="{name}"'
        labels += f',container="{name}"'
        prefix = "kube_pod_container"
        if sidecar is not None:
            prefix = "kube_pod_init_container"
            sample(prefix + "_status_running", labels, sidecar)
        sample(
            prefix + "_info",
            labels + ',restart_policy="Always"' if sidecar is not None else labels,
        )
        if request is not None:
            sample(prefix + "_resource_requests", labels + ',resource="memory"', request)
        if rss is not None:
            sample(
                "container_memory_rss", cadvisor + f',image="app",id="/pod{UID}/{name}"', rss
            )

    full = pod("full")
    container(full)
    container(full, name="proxy", rss=2 * GIB, request=2 * GIB, sidecar=1)
    container(full, name="done", rss=None, sidecar=0)
    sample(
        "container_memory_rss",
        'namespace="team-a",pod="full",container="app",image="app",job="copy",'
        f'id="/pod{UID.replace("-", "_")}.slice/app"',
        GIB,
    )
    sample(
        "container_memory_rss",
        'namespace="team-a",pod="full",container="POD",image="sandbox"',
        GIB,
    )
    sample(
        "kube_pod_container_resource_requests",
        full + ',container="app",resource="memory",job="copy"',
        4 * GIB,
    )
    container(pod("full", namespace="other"), rss=8 * GIB)
    container(pod("exempt"), request=2 * GIB)
    container(pod("stopped", running=0))
    deleting = pod("deleting")
    container(deleting)
    sample("kube_pod_deletion_timestamp", deleting, 123)
    replaced = pod("replaced")
    container(replaced)
    pod("replaced", uid=OLD_UID)
    stale = pod("stale")
    container(stale, rss=None)
    sample(
        "container_memory_rss",
        f'namespace="team-a",pod="stale",container="app",image="app",id="/pod{OLD_UID}/app"',
        GIB,
    )
    partial = pod("partial")
    container(partial)
    container(partial, name="other", rss=None)
    sample(
        "container_memory_rss",
        'namespace="team-a",pod="partial",container="stale",image="app"',
        GIB,
    )
    for name, request in [("no-request", None), ("zero-request", 0)]:
        incomplete = pod(name)
        container(incomplete)
        container(incomplete, name="unmeasured", request=request)
    container(pod("zero-rss"), rss=0)
    container(pod("over"), rss=8 * GIB)
    test = {
        "input_series": samples,
        "promql_expr_test": [
            {
                "expr": query.queries["rss_request_ratio"],
                "eval_time": "0m",
                "exp_samples": [
                    {
                        "labels": f'{{namespace="team-a",pod="{name}",uid="{UID}"}}',
                        "value": ratio,
                    }
                    for name, ratio in [("full", 0.5), ("zero-rss", 0), ("over", 2)]
                ],
            }
        ],
    }
    fixture = tmp_path / "policy.yaml"
    fixture.write_text(json.dumps({"tests": [test]}))
    result = subprocess.run(
        [promtool, "test", "rules", str(fixture)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
