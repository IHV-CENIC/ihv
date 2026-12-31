"""Replay sustained resource use, exemptions, and incomplete telemetry in Prometheus."""

from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_resource

ROOT = Path(__file__).parents[3]
MANIFEST = ROOT / "k8s/monitoring/pod-resource-alerts.yaml"


def _case(name: str, **changes: object) -> dict:
    """Build one pod with complete CPU, RAM, and optional GPU samples."""
    settings = dict(cpu=1, cpu_request=2, memory=2, working=2, memory_request=4, gpu=None)
    settings.update(changes)
    ns = str(settings.get("namespace", "ihv-cenic"))
    labels = f'namespace="{ns}",pod="workload",container="main"'
    pod_labels = f'namespace="{ns}",pod="workload"'
    series = []

    def add(metric: str, value: float, extra: str = "", *, counter: bool = False) -> None:
        series.append(
            {
                "series": f"{metric}{{{labels}{extra}}}",
                "values": f"0+{value * 60}x430" if counter else f"{value}+0x430",
            }
        )

    series.append(
        {
            "series": f'kube_pod_status_phase{{{pod_labels},phase="Running"}}',
            "values": "1+0x5 0+0x424" if settings.get("completed") else "1+0x430",
        }
    )
    add("kube_pod_container_info", 1)
    for resource in ("cpu", "memory"):
        quantity = float(settings[resource + "_request"]) * (
            2**30 if resource == "memory" else 1
        )
        for kind in ("requests", "limits"):
            add(
                f"kube_pod_container_resource_{kind}",
                quantity,
                f',resource="{resource}",unit="'
                + ("byte" if resource == "memory" else "core")
                + '"',
            )
            sample_key = f"cpu_{kind.removesuffix('s')}_samples"
            if resource == "cpu" and sample_key in settings:
                series[-1]["values"] = str(settings[sample_key])
    add(
        "container_cpu_usage_seconds_total",
        float(settings["cpu"]),
        ',image="test"',
        counter=True,
    )
    add("container_memory_usage_bytes", float(settings["memory"]) * 2**30, ',image="test"')
    add(
        "container_memory_working_set_bytes",
        float(settings["working"]) * 2**30,
        ',image="test"',
    )
    if settings.get("partial"):
        series.append(
            {
                "series": f'kube_pod_container_info{{{pod_labels},container="sidecar"}}',
                "values": "1+0x430",
            }
        )
    if settings["gpu"] is not None:
        add(
            "kube_pod_container_resource_requests",
            float(settings.get("gpu_count", 1)),
            ',resource="nvidia_com_gpu"',
        )
        for instance in ("a", "b"):
            add(
                "DCGM_FI_DEV_GPU_UTIL",
                float(settings["gpu"]),
                f',UUID="device-1",instance="{instance}"',
            )
    if settings.get("second_container"):
        series.extend(
            {
                "series": item["series"].replace('container="main"', 'container="sidecar"'),
                "values": item["values"],
            }
            for item in list(series)
            if 'container="main"' in item["series"]
        )
    if settings.get("running_init") or settings.get("stopped_init"):
        copies = [item for item in list(series) if 'container="main"' in item["series"]]
        for item in copies:
            metric, labels_text = item["series"].split("{", 1)
            if (
                settings.get("missing_init_metrics") or settings.get("stopped_init")
            ) and metric.startswith("container_"):
                continue
            if metric.startswith("kube_pod_container_"):
                metric = metric.replace("kube_pod_container_", "kube_pod_init_container_")
            series.append(
                {
                    "series": metric
                    + "{"
                    + labels_text.replace(
                        'container="main"', 'container="init-sidecar"'
                    ).replace(
                        "}",
                        ',restart_policy="Always"}'
                        if metric == "kube_pod_init_container_info"
                        else "}",
                    ),
                    "values": item["values"],
                }
            )
        series.append(
            {
                "series": (
                    "kube_pod_init_container_status_running"
                    f'{{{pod_labels},container="init-sidecar"}}'
                ),
                "values": "0+0x430" if settings.get("stopped_init") else "1+0x430",
            }
        )
    for extra, values in settings.get("extra_series", ()):
        series.append({"series": extra, "values": values})
    checks = settings["checks"]
    return {
        "name": name,
        "interval": "1m",
        "input_series": series,
        "promql_expr_test": [
            {
                "expr": (
                    f'count(ALERTS{{alertname="{alert}",alertstate="firing",'
                    f'namespace="{ns}"}}) or vector(0)'
                ),
                "eval_time": when,
                "exp_samples": [{"labels": "{}", "value": count}],
            }
            for alert, when, count in checks
        ],
    }


def _memory_exporter_gap_case(
    name: str,
    *,
    gap_ticks: int = 3,
    main_scrape_fails: bool = True,
    changed_input: str = "",
    expected_firing: int,
    check_times: tuple[str, ...] = ("6h30s",),
) -> dict:
    """Replay a warm exporter outage just before the six-hour warning."""
    pod = 'namespace="ihv-cenic",pod="workload"'
    uid = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
    replacement = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
    gap_start = 718
    recovery_start = gap_start + gap_ticks
    input_series = []

    def add(
        series: str,
        normal: int,
        gap: str,
        recovery: int | str | None = None,
        *,
        pre_gap: str | None = None,
    ) -> None:
        recovery = normal if recovery is None else recovery
        pre_gap = f"{normal}+0x{gap_start - 1}" if pre_gap is None else pre_gap
        after_gap = f"{recovery}+0x5" if isinstance(recovery, int) else recovery
        input_series.append(
            {
                "series": series,
                "values": f"{pre_gap} {gap} {after_gap}",
            }
        )

    missing = " ".join(["stale"] * gap_ticks)
    partial_recovery = changed_input == "partial-resize"
    replace_on_recovery = changed_input == "recovery-replacement"
    replace_raw_on_recovery = (
        replace_on_recovery or changed_input == "recovery-raw-replacement"
    )
    stale_raw_on_recovery = changed_input == "recovery-stale-raw"
    restoring_metadata = "stale stale 1" if partial_recovery else missing
    add(
        f'kube_pod_info{{{pod},uid="{uid}"}}',
        1,
        restoring_metadata,
        "stale" if replace_on_recovery else 1,
    )
    add(f'kube_pod_status_phase{{{pod},phase="Running"}}', 1, restoring_metadata)
    if replace_on_recovery:
        input_series.append(
            {
                "series": f'kube_pod_info{{{pod},uid="{replacement}"}}',
                "values": f"_x{recovery_start} 1+0x5",
            }
        )
    for container in ("main", "sidecar"):
        labels = f'{pod},container="{container}"'
        stopped_init = container == "sidecar" and changed_input.startswith("stopped-init-")
        stop_before_gap = stopped_init and changed_input == "stopped-init-before-gap"
        kind = "init_container" if stopped_init else "container"
        policy = ',restart_policy="Always"' if stopped_init else ""
        add(f"kube_pod_{kind}_info{{{labels}{policy}}}", 1, missing)
        if stopped_init:
            add(
                f"kube_pod_init_container_status_running{{{labels}}}",
                1,
                missing,
                0,
                pre_gap=f"1+0x{gap_start - 2} 0" if stop_before_gap else None,
            )
        request = 2**32
        resized = 2**33
        add(
            f'kube_pod_{kind}_resource_requests{{{labels},resource="memory"}}',
            request,
            f"stale stale {resized}" if partial_recovery else missing,
            resized if partial_recovery or changed_input == "recovery-resize" else request,
        )
        low = 2**29
        memory_gap = " ".join(
            [str(2**31 if changed_input == "high-memory" else low)] * gap_ticks
        )
        if (
            stopped_init
            or changed_input == "replacement"
            or (changed_input == "missing-container" and container == "sidecar")
        ):
            memory_gap = missing
        elif changed_input == "old-memory":
            memory_gap = " ".join(["_"] * gap_ticks)
        elif stale_raw_on_recovery:
            memory_gap = f"{low} _ _"
        raw_metric = f'container_memory_usage_bytes{{{labels},image="test"'
        recovered_memory: int | str = low
        if stopped_init or replace_raw_on_recovery:
            recovered_memory = "stale"
        elif stale_raw_on_recovery:
            recovered_memory = f"_ {low}+0x4"
        pre_gap_memory = None
        if stop_before_gap:
            pre_gap_memory = f"{low}+0x{gap_start - 2} stale"
        elif changed_input == "old-memory":
            pre_gap_memory = f"{low}+0x715 _ _"
        add(
            raw_metric + f',id="/kubepods/burstable/pod{uid}/{container}"}}',
            low,
            memory_gap,
            recovered_memory,
            pre_gap=pre_gap_memory,
        )
        if changed_input == "replacement" or replace_raw_on_recovery:
            input_series.append(
                {
                    "series": raw_metric
                    + f',id="/kubepods/burstable/pod{replacement}/{container}"}}',
                    "values": f"_x{recovery_start} {low}+0x5"
                    if replace_raw_on_recovery
                    else f"_x{gap_start} {low}+0x{gap_ticks - 1} stale",
                }
            )
    if changed_input == "unexpected-container":
        input_series.append(
            {
                "series": (
                    f'container_memory_usage_bytes{{{pod},container="debugger",image="test",'
                    f'id="/kubepods/burstable/pod{uid}/debugger"}}'
                ),
                "values": f"_x{gap_start} {2**25}+0x{gap_ticks - 1} stale",
            }
        )

    main_gap = " ".join(["0" if main_scrape_fails else "1"] * gap_ticks)
    if gap_ticks == 3 and main_scrape_fails:
        main_gap = "0 1 1"
    add(
        'up{job="kube-state-metrics",instance="exporter:8443"}',
        1,
        main_gap,
    )
    add(
        'up{job="kube-state-metrics",instance="exporter:9443"}', 1, " ".join(["0"] * gap_ticks)
    )

    checks = [(when, expected_firing) for when in check_times]
    if replace_raw_on_recovery or stale_raw_on_recovery or changed_input == "recovery-resize":
        checks.insert(0, ("6h", 1))
    return {
        "name": name,
        "interval": "30s",
        "input_series": input_series,
        "promql_expr_test": [
            {
                "expr": (
                    'count(ALERTS{alertname="IHVPodMemoryUnderutilized",alertstate="firing"})'
                    " or vector(0)"
                ),
                "eval_time": when,
                "exp_samples": [{"labels": "{}", "value": count}],
            }
            for when, count in checks
        ],
    }


def _memory_replacement_case() -> dict:
    """Replace a Pod with uninterrupted telemetry and the same Pod name."""
    alert = "IHVPodMemoryUnderutilized"
    case = _case(
        "Pod replacement restarts a firing memory timer",
        memory=0.5,
        checks=[(alert, "6h5m", 1), (alert, "6h10m", 0), (alert, "6h11m", 0)],
    )
    pod = 'namespace="ihv-cenic",pod="workload"'
    previous = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
    current = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
    case["input_series"].extend(
        [
            {"series": f'kube_pod_info{{{pod},uid="{previous}"}}', "values": "1+0x369 stale"},
            {"series": f'kube_pod_info{{{pod},uid="{current}"}}', "values": "_x370 1+0x60"},
        ]
    )
    return case


def _replay_cases() -> list[dict]:
    """Return each Prometheus test group: timing, boundaries, cache, completion, coverage."""
    return [
        _case(
            "Running init sidecar contributes metrics and allocations",
            cpu=0.1,
            cpu_request=0.6,
            memory=0.1,
            working=0.1,
            memory_request=1.1,
            running_init=True,
            checks=[
                ("IHVPodCPUMetricsMissing", "35m", 0),
                ("IHVPodMemoryMetricsMissing", "35m", 0),
                ("IHVPodCPUUnderutilized", "65m", 1),
                ("IHVPodMemoryUnderutilized", "6h5m", 1),
            ],
        ),
        _case(
            "Running init sidecar missing telemetry still alerts",
            running_init=True,
            missing_init_metrics=True,
            checks=[
                ("IHVPodCPUMetricsMissing", "35m", 1),
                ("IHVPodMemoryMetricsMissing", "35m", 1),
                ("IHVPodCPUUnderutilized", "65m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 0),
            ],
        ),
        _case(
            "Stopped init sidecar does not enter active totals",
            cpu=0.1,
            cpu_request=1,
            memory=0.1,
            working=0.1,
            memory_request=2,
            stopped_init=True,
            checks=[
                ("IHVPodCPUMetricsMissing", "35m", 0),
                ("IHVPodMemoryMetricsMissing", "35m", 0),
                ("IHVPodCPUUnderutilized", "65m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 0),
            ],
        ),
        _case(
            "Failover replica keeps its primary's memory budget",
            memory=0.1,
            working=0.1,
            memory_request=4,
            extra_series=[
                (
                    'cnpg_pg_replication_in_recovery{namespace="ihv-cenic",pod="workload",'
                    'container="postgres"}',
                    "1+0x430",
                )
            ],
            checks=[("IHVPodMemoryUnderutilized", "6h5m", 0)],
        ),
        _case(
            "Primary outside recovery is still reviewed",
            memory=0.1,
            working=0.1,
            memory_request=4,
            extra_series=[
                (
                    'cnpg_pg_replication_in_recovery{namespace="ihv-cenic",pod="workload",'
                    'container="postgres"}',
                    "0+0x430",
                )
            ],
            checks=[("IHVPodMemoryUnderutilized", "6h5m", 1)],
        ),
        _case(
            "Regional TimescaleDB standby keeps the writer's memory budget",
            namespace="nrp-thingsboard",
            memory=0.1,
            working=0.1,
            memory_request=4,
            extra_series=[
                (
                    'kube_pod_owner{namespace="nrp-thingsboard",pod="workload",'
                    'owner_kind="StatefulSet",owner_name="thingsboard-timescaledb-east"}',
                    "1+0x430",
                )
            ],
            checks=[("IHVPodMemoryUnderutilized", "6h5m", 0)],
        ),
        _case(
            "West TimescaleDB writer is still reviewed",
            namespace="nrp-thingsboard",
            memory=0.1,
            working=0.1,
            memory_request=4,
            extra_series=[
                (
                    'kube_pod_owner{namespace="nrp-thingsboard",pod="workload",'
                    'owner_kind="StatefulSet",owner_name="thingsboard-timescaledb"}',
                    "1+0x430",
                )
            ],
            checks=[("IHVPodMemoryUnderutilized", "6h5m", 1)],
        ),
        _case(
            "Exempt idle pod",
            cpu=0.1,
            cpu_request=1,
            memory=0.1,
            working=0.1,
            memory_request=2,
            checks=[
                ("IHVPodCPUUnderutilized", "65m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 0),
            ],
        ),
        _case(
            "Pod totals across containers",
            cpu=0.1,
            cpu_request=0.6,
            memory=0.1,
            working=0.1,
            memory_request=1.1,
            second_container=True,
            checks=[
                ("IHVPodCPUUnderutilized", "65m", 1),
                ("IHVPodMemoryUnderutilized", "6h5m", 1),
            ],
        ),
        _case(
            "CPU low boundary and duration",
            cpu=0.4,
            checks=[
                ("IHVPodCPUUnderutilized", "59m", 0),
                ("IHVPodCPUUnderutilized", "65m", 1),
            ],
        ),
        _case(
            "CPU underuse survives two request telemetry gaps and clears after sustained use",
            cpu=0.35,
            cpu_request_samples="2+0x64 stale _ 2 stale _ 2+0x8 1.5+0x10",
            checks=[
                ("IHVPodCPUUnderutilized", "64m", 1),
                ("IHVPodCPUUnderutilized", "66m", 1),
                ("IHVPodCPUUnderutilized", "69m", 1),
                ("IHVPodCPUUnderutilized", "71m", 1),
                ("IHVPodCPUUnderutilized", "81m30s", 1),
                ("IHVPodCPUUnderutilized", "82m", 0),
            ],
        ),
        _case(
            "CPU exempt",
            cpu=0.95,
            cpu_request=1,
            checks=[("IHVPodCPUUnderutilized", "65m", 0), ("IHVPodCPUOverutilized", "20m", 0)],
        ),
        _case(
            "CPU high",
            cpu=1.8,
            namespace="nrp-thingsboard",
            checks=[("IHVPodCPUOverutilized", "10m", 0), ("IHVPodCPUOverutilized", "20m", 1)],
        ),
        _case(
            "CPU warning survives a limit telemetry gap and clears after a sustained drop",
            cpu=1.8,
            cpu_limit_samples="2+0x24 stale _ 2+0x6 4+0x10",
            checks=[
                ("IHVPodCPUOverutilized", "14m", 0),
                ("IHVPodCPUOverutilized", "24m", 1),
                ("IHVPodCPUOverutilized", "26m", 1),
                ("IHVPodCPUOverutilized", "28m", 1),
                ("IHVPodCPUOverutilized", "35m", 1),
                ("IHVPodCPUOverutilized", "38m", 0),
            ],
        ),
        _case(
            "Memory low",
            memory=0.8,
            working=0.5,
            checks=[
                ("IHVPodMemoryUnderutilized", "5h55m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 1),
            ],
        ),
        _memory_replacement_case(),
        _case(
            "Useful cache",
            memory=3,
            working=0.5,
            checks=[("IHVPodMemoryUnderutilized", "6h5m", 0)],
        ),
        _case(
            "Memory exempt",
            memory=1.9,
            working=1.9,
            memory_request=2,
            checks=[
                ("IHVWorkloadMemoryWarning", "6m", 0),
                ("IHVWorkloadMemoryCritical", "6m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 0),
            ],
        ),
        _case(
            "Memory pressure any pod",
            memory=3.2,
            working=3,
            checks=[("IHVWorkloadMemoryWarning", "6m", 1)],
        ),
        _case(
            "Memory critical any pod",
            memory=3.8,
            working=3.8,
            checks=[("IHVWorkloadMemoryCritical", "3m", 1)],
        ),
        _case(
            "Completed job",
            cpu=0.1,
            memory=0.1,
            gpu=0,
            completed=True,
            checks=[
                ("IHVPodCPUUnderutilized", "65m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 0),
                ("IHVPodGPUUnderutilized", "65m", 0),
            ],
        ),
        _case(
            "Partial pod metrics",
            cpu=0.1,
            memory=0.1,
            partial=True,
            checks=[
                ("IHVPodCPUMetricsMissing", "35m", 1),
                ("IHVPodMemoryMetricsMissing", "35m", 1),
                ("IHVPodCPUUnderutilized", "65m", 0),
                ("IHVPodMemoryUnderutilized", "6h5m", 0),
            ],
        ),
        _case(
            "GPU boundary and duplicate scrapes",
            gpu=40,
            checks=[
                ("IHVPodGPUUnderutilized", "59m", 0),
                ("IHVPodGPUUnderutilized", "65m", 1),
            ],
        ),
        _case(
            "GPU capacity",
            gpu=99,
            checks=[("IHVPodGPUOverutilized", "20m", 0), ("IHVPodGPUOverutilized", "35m", 1)],
        ),
        _case(
            "GPU missing one device",
            gpu=0,
            gpu_count=2,
            checks=[
                ("IHVPodGPUMetricsMissing", "35m", 1),
                ("IHVPodGPUUnderutilized", "65m", 0),
            ],
        ),
        _memory_exporter_gap_case(
            "Pending warning survives metadata recovery", expected_firing=1
        ),
        _memory_exporter_gap_case(
            "Request snapshot still qualifies at exactly two minutes",
            gap_ticks=4,
            expected_firing=1,
            check_times=("6h30s", "6h1m"),
        ),
        _memory_exporter_gap_case(
            "Request snapshot expires after two minutes",
            gap_ticks=5,
            expected_firing=0,
            check_times=("6h1m",),
        ),
        _memory_exporter_gap_case(
            "Missing container ends the warning",
            changed_input="missing-container",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "The last full snapshot drops an init sidecar stopped before the gap",
            changed_input="stopped-init-before-gap",
            expected_firing=1,
        ),
        _memory_exporter_gap_case(
            "A gap cannot confirm the missing init sidecar stopped",
            changed_input="stopped-init-during-gap",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Same-name replacement ends the warning",
            changed_input="replacement",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Same-name replacement on recovery ends the warning",
            changed_input="recovery-replacement",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Request resize on recovery ends the warning",
            changed_input="recovery-resize",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Replacement raw UID on recovery ends the warning",
            changed_input="recovery-raw-replacement",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Old raw samples on recovery end the warning",
            changed_input="recovery-stale-raw",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Partial metadata recovery cannot overwrite the last qualified request",
            changed_input="partial-resize",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Unexpected fresh container ends the warning",
            changed_input="unexpected-container",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "High fresh memory ends the warning",
            changed_input="high-memory",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Stale memory cannot sustain the warning",
            changed_input="old-memory",
            expected_firing=0,
        ),
        _memory_exporter_gap_case(
            "Other exporter port cannot enable the fallback",
            main_scrape_fails=False,
            expected_firing=0,
        ),
    ]


REPLAY_CASES = _replay_cases()
RESOURCE_GROUPS = yaml.safe_load(MANIFEST.read_text())["spec"]["groups"]
THINGSBOARD_GROUPS = manifest_resource(
    ROOT / "k8s/monitoring/thingsboard-influxdb-alerts.yaml", "PrometheusRule"
)["spec"]["groups"]


def _rule_names(groups: list[dict], key: str) -> set[str]:
    """Return the names of the recording rules (``record``) or alerts (``alert``) of groups."""
    return {rule[key] for group in groups for rule in group["rules"] if key in rule}


def _reads(groups: list[dict], name: str) -> bool:
    """Tell whether an expression of the groups reads the series ``name``."""
    pattern = re.compile(rf"(?<![\w:]){re.escape(name)}(?![\w:])")
    return any(pattern.search(rule["expr"]) for group in groups for rule in group["rules"])


def _checked_alerts(case: dict) -> set[str]:
    """Return the alert names that the checks of one case count."""
    return {
        name
        for check in case["promql_expr_test"]
        for name in re.findall(r'alertname="([^"]+)"', check["expr"])
    }


# The ThingsBoard groups that read a resource recording rule share its evaluation.
SHARED_GROUPS = [
    group
    for group in THINGSBOARD_GROUPS
    if any(_reads([group], name) for name in _rule_names(RESOURCE_GROUPS, "record"))
]
SHARED_ALERTS = _rule_names(SHARED_GROUPS, "alert")


@pytest.fixture(scope="module")
def rules_files(tmp_path_factory: pytest.TempPathFactory) -> dict[bool, Path]:
    """Write the resource rules alone, and with the shared ThingsBoard groups."""
    folder = tmp_path_factory.mktemp("rules")
    files = {}
    for shared, groups in ((False, RESOURCE_GROUPS), (True, RESOURCE_GROUPS + SHARED_GROUPS)):
        files[shared] = folder / f"rules-shared-{shared}.yaml"
        files[shared].write_text(yaml.safe_dump({"groups": groups}))
    return files


def test_replay_case_names_are_unique() -> None:
    """Keep one pytest item for each Prometheus test group."""
    names = [case["name"] for case in REPLAY_CASES]
    assert len(names) == len(set(names))


def test_cases_without_the_shared_groups_evaluate_the_same_rules() -> None:
    """A case may leave out the ThingsBoard groups, because no resource rule reads them.

    Each checked alert comes from the resource groups or the shared groups, so no check counts
    an alert of a group that the replay leaves out.
    """
    assert SHARED_ALERTS
    assert not _reads(RESOURCE_GROUPS, "ALERTS")
    assert not [
        name
        for name in _rule_names(THINGSBOARD_GROUPS, "record")
        if _reads(RESOURCE_GROUPS, name)
    ]
    defined = _rule_names(RESOURCE_GROUPS, "alert") | SHARED_ALERTS
    assert not [case["name"] for case in REPLAY_CASES if not _checked_alerts(case) <= defined]


@pytest.mark.parametrize("case", REPLAY_CASES, ids=[case["name"] for case in REPLAY_CASES])
def test_resource_rules_with_prometheus(
    case: dict, rules_files: dict[bool, Path], tmp_path: Path
) -> None:
    """Replay one test group, so that pytest-xdist runs the groups in parallel.

    A case loads the shared ThingsBoard groups only when it checks one of their alerts. A case
    without them takes about two thirds of the CPU time.
    """
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for resource alert replay"
    rules = rules_files[bool(_checked_alerts(case) & SHARED_ALERTS)]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rules)], "evaluation_interval": "30s", "tests": [case]}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
