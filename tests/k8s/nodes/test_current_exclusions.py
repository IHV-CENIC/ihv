"""Contracts of the JSON Patch that sets a live workload's hostname lists to the registry."""

from __future__ import annotations

import gzip
import io
import json
from pathlib import Path
from typing import Any

import pytest

from k8s.nodes import current_exclusions as module

REGISTRY = {
    "profiles": {
        "svc": ["a.example", "b.example", "c.example"],
        "steps": ["d.example", "e.example"],
    }
}
CONSUMERS = [
    {"kind": "Deployment", "namespace": "ns", "name": "web", "profiles": ["svc", "steps"]},
]


def _web(not_in: list[str], avoid: str, name: str = "web") -> dict[str, Any]:
    return {
        "kind": "Deployment",
        "metadata": {
            "namespace": "ns",
            "name": name,
            # kubectl apply keeps the applied object here. Its lists do not count.
            "annotations": {"last-applied": "operator: NotIn"},
        },
        "spec": {
            "template": {
                "spec": {
                    "affinity": {
                        "nodeAffinity": {
                            "requiredDuringSchedulingIgnoredDuringExecution": {
                                "nodeSelectorTerms": [
                                    {
                                        "matchExpressions": [
                                            {
                                                "key": "kubernetes.io/hostname",
                                                "operator": "NotIn",
                                                "values": not_in,
                                            }
                                        ]
                                    }
                                ]
                            }
                        }
                    },
                    "containers": [
                        {
                            "name": "app",
                            "env": [
                                {"name": "OTHER", "value": "x"},
                                {"name": "STEP_AVOID_NODES", "value": avoid},
                            ],
                        }
                    ],
                }
            }
        },
    }


NOT_IN = (
    "/spec/template/spec/affinity/nodeAffinity/requiredDuringSchedulingIgnoredDuringExecution"
    "/nodeSelectorTerms/0/matchExpressions/0/values"
)
AVOID = "/spec/template/spec/containers/0/env/1/value"


def test_current_lists_need_no_operation() -> None:
    """Send nothing when each list already equals its profile, in any host order."""
    live = _web(["c.example", "a.example", "b.example"], "e.example,d.example")

    assert module.current_list_ops(live, REGISTRY, CONSUMERS) == []


def test_an_old_list_is_tested_then_replaced_with_its_profile() -> None:
    """Test each old value before its replace, so a list changed since the read is refused."""
    live = _web(["a.example", "b.example"], "d.example")

    assert module.current_list_ops(live, REGISTRY, CONSUMERS) == [
        {"op": "test", "path": NOT_IN, "value": ["a.example", "b.example"]},
        {"op": "replace", "path": NOT_IN, "value": ["a.example", "b.example", "c.example"]},
        {"op": "test", "path": AVOID, "value": "d.example"},
        {"op": "replace", "path": AVOID, "value": "d.example,e.example"},
    ]


def test_a_stricter_list_also_takes_its_profile() -> None:
    """Remove a host that the registry released, so the workload may use that node again."""
    live = _web(["a.example", "b.example", "c.example", "old.example"], "d.example,e.example")

    assert module.current_list_ops(live, REGISTRY, CONSUMERS) == [
        {
            "op": "test",
            "path": NOT_IN,
            "value": ["a.example", "b.example", "c.example", "old.example"],
        },
        {"op": "replace", "path": NOT_IN, "value": ["a.example", "b.example", "c.example"]},
    ]


def test_an_object_outside_the_index_needs_no_operation() -> None:
    """Leave a workload alone when the published index does not name it."""
    live = _web(["a.example"], "d.example", name="other")

    assert module.current_list_ops(live, REGISTRY, CONSUMERS) == []


def test_a_pointer_escapes_slash_and_tilde() -> None:
    """Write RFC 6901 pointers, so a map key with a slash or a tilde stays one segment."""
    assert module._pointer(["metadata", "a/b~c", 0]) == "/metadata/a~1b~0c/0"


def test_main_reads_the_published_files_and_prints_the_operations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Read the gzip files of the ConfigMap and one object on standard input."""
    registry = tmp_path / "registry.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    consumers = tmp_path / "consumers.json.gz"
    consumers.write_bytes(
        gzip.compress(json.dumps({"consumers": CONSUMERS, "unchecked": []}).encode())
    )
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_web(["a.example"], "d.example"))))

    assert module.main(["--registry", str(registry), "--consumers", str(consumers)]) == 0
    captured = capsys.readouterr()
    assert [op["op"] for op in json.loads(captured.out)] == ["test", "replace"] * 2
    assert captured.err == "Deployment ns/web: 2 hostname lists set to the registry\n"
