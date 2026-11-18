"""Tests for selected extractor Kubernetes resource profile tags."""

from __future__ import annotations

import json

import pytest

from ingestion.dagster.dagster_sorted_extractor_resources import (
    SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV,
    sorted_extractor_k8s_tags,
    sorted_extractor_resource_profile,
)


def test_default_profile_is_a_throughput_batch_allocation(monkeypatch) -> None:
    """Full selected-set extraction should not inherit the small generic run pod."""

    monkeypatch.delenv(SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV, raising=False)

    profile = sorted_extractor_resource_profile()
    tags = sorted_extractor_k8s_tags()

    assert profile["extractor_workers"] == 16
    assert profile["resources"] == {
        "requests": {"cpu": "16", "memory": "32Gi"},
        "limits": {"cpu": "16", "memory": "64Gi"},
    }
    assert json.loads(tags["dagster-k8s/config"]) == {
        "container_config": {"resources": profile["resources"]}
    }


def test_large_profile_scales_workers_and_run_pod_resources(monkeypatch) -> None:
    """Operators can choose a larger short-lived allocation for a large set."""

    monkeypatch.setenv(SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV, "large")

    assert sorted_extractor_resource_profile() == {
        "extractor_workers": 32,
        "resources": {
            "requests": {"cpu": "32", "memory": "64Gi"},
            "limits": {"cpu": "32", "memory": "128Gi"},
        },
    }


def test_unknown_profile_fails_before_a_run_is_launched(monkeypatch) -> None:
    """A misspelt profile must not silently launch with unsuitable resources."""

    monkeypatch.setenv(SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV, "fastest")

    with pytest.raises(ValueError, match="MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE"):
        sorted_extractor_resource_profile()
