"""Exercise the node review record command and its Prettier layout."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest
from k8s.nodes.review_record import apply_review, record, render_record

EVIDENCE = "tmp/tasks/dev/node-review-1225/README.md"


def _record(due: str, **extra: Any) -> dict[str, Any]:
    """Return one node record with short evidence, due on ``due``."""

    return {
        "reason": "Old reason.",
        "evidence": ["k8s/monitoring/incidents/old.md"],
        "last_reviewed": "2026-12-18",
        "review_due": due,
        "classes": ["workload" if "holds" in extra else "unstable"],
        **extra,
    }


def _registry_text(records: dict[str, dict[str, Any]]) -> str:
    """Return a small registry text in the layout of the real file."""

    body = ",\n".join(render_record(host, value) for host, value in records.items())
    return '{\n  "schema_version": 1,\n  "nodes": {\n' + body + '\n  },\n  "targets": []\n}\n'


RECORDS = {
    "a.example": _record("2026-12-25"),
    "b.example": _record(
        "2026-12-25", holds=["map-tls-health", "ml-build", "cvat-autoscaler"]
    ),
    "c.example": _record("2026-12-25"),
    "d.example": _record("2026-12-30"),
}


def test_each_record_of_the_registry_renders_to_its_exact_text():
    """Render every record of the real registry as Prettier wrote it, long lists included."""

    text = MANIFEST.read_text()
    nodes = json.loads(text)["nodes"]
    assert nodes
    for host, value in nodes.items():
        assert f"\n{render_record(host, value)}" in text, host


def test_the_decisions_keep_trim_and_release_only_the_named_records():
    """Prefix each reason, add the evidence once, set dates, trim holds, and drop a release."""

    text = _registry_text(RECORDS)
    decisions = {
        "reviewed": "2026-12-25",
        "evidence": EVIDENCE,
        "keep": {"a.example": {"reason": "Still 12 minutes.", "review_due": "2026-12-29"}},
        "trim": {
            "b.example": {
                "reason": "Two probes passed.",
                "review_due": "2026-12-30",
                "holds": ["cvat-autoscaler", "map-tls-health"],
            }
        },
        "release": ["c.example"],
    }
    updated = apply_review(text, decisions)
    nodes = json.loads(updated)["nodes"]
    assert list(nodes) == ["a.example", "b.example", "d.example"]
    assert nodes["a.example"]["reason"] == "Retain after December 25 review. Still 12 minutes."
    assert nodes["a.example"]["evidence"][-1] == EVIDENCE
    assert (nodes["a.example"]["last_reviewed"], nodes["a.example"]["review_due"]) == (
        "2026-12-25",
        "2026-12-29",
    )
    assert nodes["b.example"]["holds"] == ["map-tls-health", "cvat-autoscaler"]
    assert render_record("d.example", RECORDS["d.example"]) in updated
    # A second run adds no second evidence path.
    again = apply_review(updated, {**decisions, "trim": {}, "release": []})
    assert json.loads(again)["nodes"]["a.example"]["evidence"].count(EVIDENCE) == 1


def test_a_release_of_the_last_record_drops_the_comma_before_it():
    """Keep valid JSON when the released record is the last one in the list."""

    updated = apply_review(
        _registry_text(RECORDS),
        {"reviewed": "2026-12-25", "evidence": EVIDENCE, "release": ["d.example"]},
    )
    assert list(json.loads(updated)["nodes"]) == ["a.example", "b.example", "c.example"]
    assert updated.endswith('    }\n  },\n  "targets": []\n}\n')


@pytest.mark.parametrize(
    ("decision", "message"),
    [
        ({"release": ["z.example"]}, "No registry record"),
        (
            {
                "release": ["a.example"],
                "keep": {"a.example": {"reason": "x", "review_due": "2026-12-29"}},
            },
            "one decision",
        ),
        ({"keep": {"a.example": {"reason": "x", "review_due": "2026-12-25"}}}, "after"),
        (
            {"keep": {"a.example": {"reason": "Retain after x", "review_due": "2026-12-29"}}},
            "Retain prefix",
        ),
        (
            {
                "trim": {
                    "a.example": {"reason": "x", "review_due": "2026-12-29", "holds": ["ml"]}
                }
            },
            "no holds",
        ),
        (
            {
                "trim": {
                    "b.example": {
                        "reason": "x",
                        "review_due": "2026-12-29",
                        "holds": ["map-tls-health", "ml-build", "cvat-autoscaler"],
                    }
                }
            },
            "smaller",
        ),
        ({}, "no host"),
    ],
)
def test_an_unsafe_decision_changes_nothing(decision: dict[str, Any], message: str):
    """Reject an unknown host, a double decision, a past date, a prefix, or a bad trim."""

    with pytest.raises(ValueError, match=message):
        apply_review(
            _registry_text(RECORDS),
            {"reviewed": "2026-12-25", "evidence": EVIDENCE, **decision},
        )


def _keep_first(tmp_path: Path) -> tuple[Path, Path, str]:
    """Copy the registry and write a decision that keeps its first record."""

    manifest = tmp_path / "cluster-node-exclusions.json"
    manifest.write_text(MANIFEST.read_text())
    host = next(iter(json.loads(manifest.read_text())["nodes"]))
    decisions = tmp_path / "decisions.json"
    decisions.write_text(
        json.dumps(
            {
                "reviewed": "2027-01-02",
                "evidence": EVIDENCE,
                "keep": {host: {"reason": "Kept for a test.", "review_due": "2027-01-09"}},
            }
        )
    )
    return manifest, decisions, host


def test_the_record_command_writes_only_with_write(tmp_path: Path):
    """Leave the registry alone in a dry run, then write a registry that still loads."""

    manifest, decisions, host = _keep_first(tmp_path)
    before = manifest.read_text()
    lines = record(manifest, decisions, root=ROOT, write=False)
    assert manifest.read_text() == before and "dry run" in lines[-1]
    lines = record(manifest, decisions, root=ROOT, write=True)
    assert lines[0] == "kept 1, trimmed 0, released 0" and lines[1] == f"wrote {manifest}"
    assert load_manifest(manifest)["nodes"][host]["review_due"] == "2027-01-09"


def test_the_registry_command_runs_record_as_a_dry_run_by_default(tmp_path: Path):
    """Reach record through ``cluster_node_exclusions`` and keep the file without --write."""

    manifest, decisions, _ = _keep_first(tmp_path)
    before = manifest.read_text()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "k8s.nodes.cluster_node_exclusions",
            "record",
            "--manifest",
            str(manifest),
            "--decisions",
            str(decisions),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert "dry run" in result.stdout
    assert manifest.read_text() == before
