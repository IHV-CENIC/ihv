"""Keep the GitLab check jobs equal to the local gate and outside the cluster API."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import yaml

from tests.map.tiler.run_titiler_cases import CASES_COMMAND, titiler_image
from tests.support.gitlab_runner_support import load_runner
from tests.support.k8s_manifest_support import manifest_documents

ROOT = Path(__file__).resolve().parents[3]
CONFIG = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())
CHECK_JOBS = ("lint-build", "test", "titiler-cases")
ALL_NPM_PACKAGES = (".", "map/frontend", "map/better_auth", "splat/tools")
AUDIT_JOB = "dependency-audit"
NOT_ON_SCHEDULE = {"if": '$CI_PIPELINE_SOURCE == "schedule"', "when": "never"}
CHECK_IMAGE = re.compile(
    r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/ihv-ci-check@sha256:[0-9a-f]{64}"
)


def check_job(name: str) -> dict[str, Any]:
    """Return one check job with the keys of its ``extends`` template merged in."""
    job = CONFIG[name]
    base = CONFIG.get(job.get("extends", ""), {})
    variables = {**base.get("variables", {}), **job.get("variables", {})}
    return {**base, **job, "variables": variables}


def make_recipe(target: str) -> list[str]:
    """Return the recipe lines of one Makefile target."""
    text = (ROOT / "Makefile").read_text()
    match = re.search(rf"^{re.escape(target)}:\n((?:\t[^\n]*\n)+)", text, re.MULTILINE)
    assert match, target
    return [line.strip() for line in match[1].splitlines()]


def test_the_check_jobs_run_every_part_of_the_local_gate() -> None:
    """Run lint, build, and each part of make test, with TiTiler in its own image."""
    test_parts = {
        line.removeprefix("$(MAKE) --no-print-directory ") for line in make_recipe("test")
    }

    assert test_parts == {"test-main", "test-dagster", "test-titiler"}
    assert check_job("lint-build")["script"] == ["make -k lint build"]
    assert check_job("test")["script"] == ["make test-main test-dagster"]
    assert make_recipe("test-titiler") == ["$(PYTHON) -m tests.map.tiler.run_titiler_cases"]
    assert check_job("titiler-cases")["script"] == [" ".join(CASES_COMMAND)]


def test_the_check_jobs_use_pinned_images_that_the_runner_allows() -> None:
    """Pin the ci-check and TiTiler images, and allow exactly those on the runner."""
    allowed = load_runner()[1]["kubernetes"]["allowed_images"]
    images = {name: check_job(name)["image"] for name in CHECK_JOBS}

    assert images["titiler-cases"] == titiler_image()
    for name in ("lint-build", "test"):
        assert CHECK_IMAGE.fullmatch(images[name]), images[name]
    assert set(images.values()) <= set(allowed)
    assert len(set(images.values())) == 2


def test_the_check_jobs_cannot_use_the_cluster_api() -> None:
    """Run each check as the unbound check account, without the in-cluster API address."""
    kubernetes = load_runner()[1]["kubernetes"]
    rbac = manifest_documents(ROOT / "k8s/ci/runner-rbac.yaml")
    bound = {
        subject["name"]
        for row in rbac
        if row["kind"] == "RoleBinding"
        for subject in row["subjects"]
    }
    readable = {
        name
        for row in rbac
        if row["kind"] == "Role" and row["metadata"]["name"] == "ihv-image-runner"
        for rule in row["rules"]
        if rule["resources"] == ["serviceaccounts"]
        for name in rule["resourceNames"]
    }

    for name in (*CHECK_JOBS, AUDIT_JOB):
        job = check_job(name)
        account = job["variables"]["KUBERNETES_SERVICE_ACCOUNT_OVERWRITE"]
        assert account == "ihv-check-jobs"
        assert re.fullmatch(kubernetes["service_account_overwrite_allowed"], account)
        assert (
            job["before_script"][0] == "unset KUBERNETES_SERVICE_HOST KUBERNETES_SERVICE_PORT"
        )
        assert job["stage"] == "check" and job["tags"] == ["ihv-review-images"]
    assert not re.fullmatch(
        kubernetes["service_account_overwrite_allowed"], "ihv-image-builder"
    )
    assert "ihv-check-jobs" not in bound
    assert "ihv-check-jobs" in readable


def test_check_job_sizes_stay_within_the_runner_overwrite_limits() -> None:
    """Request each job size within the runner limits, with limits equal to requests."""
    kubernetes = load_runner()[1]["kubernetes"]

    def quantity(value: str) -> float:
        return float(value.removesuffix("Gi"))

    for name in ("lint-build", "test"):
        variables = check_job(name)["variables"]
        for resource in ("CPU", "MEMORY"):
            request = variables[f"KUBERNETES_{resource}_REQUEST"]
            assert variables[f"KUBERNETES_{resource}_LIMIT"] == request
            maximum = kubernetes[f"{resource.lower()}_request_overwrite_max_allowed"]
            assert quantity(request) <= quantity(maximum)
            assert kubernetes[f"{resource.lower()}_limit_overwrite_max_allowed"] == maximum
    assert (
        check_job("test")["variables"]["TEST_WORKERS"]
        == check_job("test")["variables"]["KUBERNETES_CPU_REQUEST"]
    )


def test_each_check_job_installs_the_npm_packages_that_it_uses() -> None:
    """Install root and frontend for lint and build, and every package for the tests."""
    script = (ROOT / "k8s/ci/prepare_check_checkout.sh").read_text()
    default = re.search(r'CHECK_NPM_PACKAGES:-([^}"]+)\}', script)
    assert default, "prepare_check_checkout.sh needs a default package list"

    def packages(name: str) -> tuple[str, ...]:
        return tuple(
            check_job(name)["variables"].get("CHECK_NPM_PACKAGES", default[1]).split()
        )

    assert tuple(default[1].split()) == ALL_NPM_PACKAGES
    assert packages("lint-build") == (".", "map/frontend")
    assert packages("test") == packages(AUDIT_JOB) == ALL_NPM_PACKAGES
    for package in ALL_NPM_PACKAGES:
        assert (ROOT / package / "package-lock.json").is_file(), package


def test_the_weekly_schedule_runs_only_the_dependency_audit() -> None:
    """A schedule pipeline runs the audit with its report, and no check or publish job."""
    schedule = (
        '$CI_PIPELINE_SOURCE == "schedule" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
        ' && $IHV_SCHEDULE == "dependency-audit"'
    )
    job = check_job(AUDIT_JOB)

    assert {"if": schedule} in CONFIG["workflow"]["rules"]
    assert CONFIG["workflow"]["rules"][-1] == {"when": "never"}
    for name in (*CHECK_JOBS, "publish-review-image"):
        assert check_job(name)["rules"][0] == NOT_ON_SCHEDULE, name
    assert job["rules"] == [
        {"if": '$CI_PIPELINE_SOURCE == "schedule" && $IHV_SCHEDULE == "dependency-audit"'}
    ]
    assert CHECK_IMAGE.fullmatch(job["image"])
    command = job["script"][-1].split()
    assert command[:3] == [".venv/bin/python", "-m", "dev.tools.dependency_audit"]
    assert command[command.index("--report") + 1].startswith(job["artifacts"]["paths"][0])
    assert job["artifacts"]["when"] == "always"
