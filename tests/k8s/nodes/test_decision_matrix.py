"""Check the node decision matrix on the harms of December 30 to January 2."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from typing import Any

from k8s.nodes import decision_matrix as matrix
from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest
from k8s.nodes.review_record import apply_review

NOW = datetime(2027, 1, 2, 3, 0, tzinfo=UTC)
EVIDENCE = "tmp/tasks/dev/node-matrix-0102/README.md"
HUMBOLDT = "cph-dgx-node{}.humboldt.edu"
SITES = {
    **{HUMBOLDT.format(n): "humboldt" for n in range(1, 10)},
    "sdsmt.gp-argo.greatplains.net": "sdsmt",
    "gp-argo.usd.edu": "usd",
    "emporia.gp-argo.greatplains.net": "kanren",
    "gpn-cisco2-nautilus.greatplains.net": "onenet",
    "hcc-gpn-argo-1.unl.edu": "unl",
}


def _harm(host: str, job: int, kind: str = "network", **extra: Any) -> dict[str, Any]:
    """Return a harm at the schedule time of a CronJob Job suffix, in Unix minutes."""

    at = datetime.fromtimestamp(job * 60, UTC).isoformat()
    return {"host": host, "at": at, "kind": kind, "workload": f"job-{job}", **extra} | {
        "evidence": extra.get("evidence", f"tmp/tasks/dev/failures-{job}/README.md")
    }


def _node(n: int) -> str:
    """Return the hostname of a Humboldt DGX node."""

    return HUMBOLDT.format(n)


# The failed runs of the peer records that a triage traced to these nodes.
CASES = [
    _harm(_node(2), 29979548),
    _harm(_node(2), 29979705),
    _harm(_node(2), 29979904),
    _harm(_node(2), 29979964),
    _harm(_node(4), 29979111),
    _harm(_node(4), 29979571),
    _harm(_node(4), 29979655),
    _harm(_node(4), 29979798),
    _harm(_node(7), 29980860),
    _harm(_node(7), 29980886),
    # Three WAL-G checks of one minute in the planned reboot of node7 on January 1.
    *[_harm(_node(7), 29980661, planned=True, workload=w) for w in ("cvat", "audit", "map")],
    _harm(_node(8), 29979161),
    _harm(_node(8), 29979176),
    _harm(_node(8), 29980619),
    _harm(_node(8), 29980878),
    # Two minutes after the Humboldt cordon ended at 18:50 UTC on December 31.
    _harm(_node(9), 29979052, planned=True),
    _harm(_node(9), 29979150),
    _harm(_node(9), 29979690),
    _harm(_node(9), 29979705),
    _harm("sdsmt.gp-argo.greatplains.net", 29979017, "runtime"),
    _harm("sdsmt.gp-argo.greatplains.net", 29979260, "runtime"),
    _harm("sdsmt.gp-argo.greatplains.net", 29976883, "not_ready", planned=True),
    _harm("gp-argo.usd.edu", 29979565, "runtime"),
    _harm("gp-argo.usd.edu", 29979681, "runtime"),
    _harm("emporia.gp-argo.greatplains.net", 29979118, "runtime"),
    _harm("gpn-cisco2-nautilus.greatplains.net", 29980774, "runtime"),
    _harm("hcc-gpn-argo-1.unl.edu", 29976573, "runtime"),
    _harm("hcc-gpn-argo-1.unl.edu", 29979017, "runtime"),
    _harm("hcc-gpn-argo-1.unl.edu", 29979182, "runtime"),
]

CLASSES = {
    "unusable": {"description": "d", "avoided_by": "all"},
    "unstable": {"description": "d", "avoided_by": ["core-services"]},
    "gpu": {"description": "d", "avoided_by": ["gpu-jobs"]},
    "workload": {"description": "d", "avoided_by": "holds"},
}


def _record(classes: list[str], due: str, **extra: Any) -> dict[str, Any]:
    """Return a registry record reviewed on January 1."""

    return {
        "reason": "Old.",
        "evidence": ["old.md"],
        "last_reviewed": "2027-01-01",
        "review_due": due,
        "classes": classes,
        **extra,
    }


REGISTRY = {
    "classes": CLASSES,
    "nodes": {
        "hcc-gpn-argo-1.unl.edu": _record(["unstable"], "2027-01-08"),
        "gpn-cisco2-nautilus.greatplains.net": _record(
            ["workload"], "2027-01-11", holds=["ci-runner-jobs"]
        ),
    },
}


def _harms(entries: list[dict[str, Any]]) -> list[matrix.Harm]:
    """Parse harms as ``read_harms`` does."""

    return [matrix.Harm.parse(entry) for entry in entries]


def test_the_cases_of_january_2_give_the_records_of_the_matrix() -> None:
    """Give repeated harms 7 days, a single harm 3 days, and leave covered hosts alone."""

    decisions, outcomes = matrix.add(REGISTRY, _harms(CASES), NOW, EVIDENCE, SITES)
    added = decisions["add"]
    due = {host: (entry["classes"], entry["review_due"]) for host, entry in added.items()}
    week, short = "2027-01-09", "2027-01-05"
    assert due == {
        **{_node(n): (["unstable"], week) for n in (2, 4, 7, 8, 9)},
        "sdsmt.gp-argo.greatplains.net": (["unstable"], week),
        "gp-argo.usd.edu": (["unstable"], week),
        "emporia.gp-argo.greatplains.net": (["unstable"], short),
        # The earlier review of the hold and the new class comes first.
        "gpn-cisco2-nautilus.greatplains.net": (["unstable"], short),
    }
    counted = {o.host: len(o.counted) for o in outcomes}
    assert counted[_node(7)] == 2 and counted[_node(9)] == 3 and counted[_node(2)] == 4
    left = {(o.host, why) for o in outcomes for _harm, why in o.left_out}
    assert (_node(7), "inside planned work") in left
    assert ("sdsmt.gp-argo.greatplains.net", "inside planned work") in left
    reason = added[_node(7)]["reason"]
    assert "2 or more node harms in 7 days, class unstable" in reason
    assert "network at 01:00 UTC on January 2 (job-29980860)" in reason
    assert added[_node(7)]["evidence"] == [
        "tmp/tasks/dev/failures-29980860/README.md",
        "tmp/tasks/dev/failures-29980886/README.md",
    ]


def test_harms_at_three_sites_in_fifteen_minutes_are_a_cluster_event() -> None:
    """Leave out a DNS blip that hit three sites at once, and keep one that hit two."""

    blip = [_harm(_node(2), 29980000), _harm("gp-argo.usd.edu", 29980005)]
    decisions, _ = matrix.add(REGISTRY, _harms(blip), NOW, EVIDENCE, SITES)
    assert set(decisions["add"]) == {_node(2), "gp-argo.usd.edu"}
    blip.append(_harm("emporia.gp-argo.greatplains.net", 29980010))
    decisions, outcomes = matrix.add(REGISTRY, _harms(blip), NOW, EVIDENCE, SITES)
    assert "add" not in decisions
    assert all(why == "cluster event at 3 sites" for o in outcomes for _h, why in o.left_out)


def test_only_the_middle_failure_sees_both_edges_of_the_window() -> None:
    """Include both 15-minute edges and exclude planned failures from every site count."""
    job = 29980800
    harms = _harms(
        [
            _harm("a.one", job + 15),
            _harm("b.two", job),
            _harm("c.three", job - 15),
            _harm("d.four", job, planned=True),
            _harm("e.one", job + 15),
        ]
    )
    decisions, outcomes = matrix.add(REGISTRY, harms, NOW, EVIDENCE)
    assert set(decisions["add"]) == {"a.one", "c.three", "e.one"}
    assert [why for o in outcomes for _, why in o.left_out] == [
        "cluster event at 3 sites",
        "inside planned work",
    ]


def test_harms_of_one_event_count_once_and_old_harms_drop() -> None:
    """Count harms less than 10 minutes apart once, and none older than 7 days."""

    job = 29980800
    old = int((NOW - timedelta(days=8)).timestamp() // 60)
    harms = [_harm(_node(5), job), _harm(_node(5), job + 5), _harm(_node(5), old)]
    decisions, outcomes = matrix.add(REGISTRY, _harms(harms), NOW, EVIDENCE, SITES)
    assert decisions["add"][_node(5)]["review_due"] == "2027-01-05"
    assert [why for o in outcomes for _h, why in o.left_out] == ["same event as 00:00"]


def test_a_confirmed_path_fault_gives_unusable_over_unstable() -> None:
    """Give a probe-confirmed fault the class unusable for 14 days, without unstable."""

    harms = [
        _harm(_node(6), 29980800, "unreachable"),
        _harm(_node(6), 29980900, "network"),
        _harm(_node(6), 29981000, "network"),
    ]
    decisions, _ = matrix.add(REGISTRY, _harms(harms), NOW, EVIDENCE, SITES)
    assert decisions["add"][_node(6)]["classes"] == ["unusable"]
    assert decisions["add"][_node(6)]["review_due"] == "2027-01-16"


def test_one_workload_failing_twice_gets_a_hold_for_its_profiles() -> None:
    """Hold a node for the profiles of a workload that failed there twice, not once."""

    one = _harm(_node(1), 29980800, "workload", workload="map-stac", profiles=["stac-api"])
    decisions, _ = matrix.add(REGISTRY, _harms([one]), NOW, EVIDENCE, SITES)
    assert "add" not in decisions
    two = {**one, "at": datetime(2027, 1, 1, 12, tzinfo=UTC).isoformat()}
    decisions, _ = matrix.add(REGISTRY, _harms([one, two]), NOW, EVIDENCE, SITES)
    entry = decisions["add"][_node(1)]
    assert (entry["classes"], entry["holds"], entry["review_due"]) == (
        ["workload"],
        ["stac-api"],
        "2027-01-16",
    )


def test_review_releases_a_quiet_record_and_doubles_the_period_of_a_noisy_one() -> None:
    """Release when the time rule passes with no new harm, keep for twice the period if not."""

    registry = {
        "classes": CLASSES,
        "nodes": {
            "quiet.example": _record(["unstable"], "2027-01-04"),
            "noisy.example": _record(["unstable"], "2027-01-04"),
            "gpu.example": _record(["unstable", "gpu"], "2027-01-04"),
            "later.example": _record(["unstable"], "2027-01-09"),
        },
    }
    rows = [
        {"node": host, "passes": True, "minutes": 0}
        for host in ("quiet.example", "noisy.example", "gpu.example", "later.example")
    ]
    harms = _harms(
        [_harm("noisy.example", int(datetime(2027, 1, 3, tzinfo=UTC).timestamp()) // 60)]
    )
    decisions, left = matrix.review(registry, rows, harms, date(2027, 1, 4), EVIDENCE)
    assert decisions["release"] == ["quiet.example"]
    assert decisions["keep"]["noisy.example"]["review_due"] == "2027-01-10"
    assert "network at 00:00 UTC on January 3" in decisions["keep"]["noisy.example"]["reason"]
    assert left == ["gpu.example: classes ['unstable', 'gpu'] keep the probe review"]


def test_the_decisions_apply_to_the_real_registry(tmp_path: Path) -> None:
    """Write matrix decisions into the real registry text, and load the result."""

    text = MANIFEST.read_text()
    registry = json.loads(text)
    # A record of today that lacks the class gains it, and two new hosts get records.
    held = next(
        host
        for host, record in registry["nodes"].items()
        if not {"unstable", "unusable"} & set(record["classes"])
    )
    harms = [
        _harm(held, 29980800),
        _harm(held, 29980900),
        _harm("node-a.matrix.example", 29980800, "runtime"),
        _harm("node-b.matrix.example", 29980700),
        _harm("node-b.matrix.example", 29980850),
    ]
    decisions, _ = matrix.add(registry, _harms(harms), NOW, EVIDENCE, {})
    assert set(decisions["add"]) == {held, "node-a.matrix.example", "node-b.matrix.example"}
    path = tmp_path / "cluster-node-exclusions.json"
    path.write_text(apply_review(text, decisions))
    loaded = load_manifest(path)
    assert list(loaded["nodes"])[-2:] == ["node-a.matrix.example", "node-b.matrix.example"]
    for host in decisions["add"]:
        assert "unstable" in loaded["nodes"][host]["classes"]
        assert host in loaded["profiles"]["archive-heartbeat"]
    assert loaded["nodes"][held].get("holds") == registry["nodes"][held].get("holds")


def test_the_command_reads_harm_files_and_a_saved_node_list(tmp_path: Path, capsys) -> None:
    """Run the command line on harms files and a saved node list, without a cluster read."""

    (tmp_path / "harms.json").write_text(json.dumps({"harms": CASES}))
    items = [
        {"metadata": {"name": h, "labels": {"topology.kubernetes.io/zone": z}}}
        for h, z in SITES.items()
    ]
    (tmp_path / "nodes.json").write_text(json.dumps({"items": items}))
    manifest = tmp_path / "registry.json"
    manifest.write_text(json.dumps(REGISTRY))
    out = tmp_path / "decisions.json"
    argv = [
        "add",
        "--harms",
        str(tmp_path / "harms.json"),
        "--nodes",
        str(tmp_path / "nodes.json"),
    ]
    argv += ["--now", "2027-01-02T03:00:00Z", "--evidence", EVIDENCE]
    assert matrix.main([*argv, "--manifest", str(manifest), "--out", str(out)]) == 0
    assert len(json.loads(out.read_text())["add"]) == 9
    printed = capsys.readouterr().out
    assert "hcc-gpn-argo-1.unl.edu: 3 counted, repeated→unstable" in printed
    assert f"wrote {out}: 9 records from 1 harms files" in printed


def test_dates_are_utc_days_whatever_the_local_zone() -> None:
    """Give UTC days to a decision of a Pacific evening and to a harm with an offset."""

    evening = datetime.fromisoformat("2027-01-01T18:30:00-08:00")
    harm = {**_harm(_node(3), 29980800), "at": "2027-01-01T16:10:00-08:00"}
    decisions, outcomes = matrix.add(REGISTRY, _harms([harm]), evening, EVIDENCE, SITES)
    assert decisions["reviewed"] == "2027-01-02"
    assert decisions["add"][_node(3)]["review_due"] == "2027-01-05"
    assert "network at 00:10 UTC on January 2" in decisions["add"][_node(3)]["reason"]
