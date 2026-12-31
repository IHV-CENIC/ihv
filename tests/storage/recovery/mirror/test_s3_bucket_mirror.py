"""The whole-bucket mirror copies West objects without deletes and checks every one."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)
from tests.support.shell_script_test_support import write_executable

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
SCRIPT = REPOSITORY_ROOT / "storage/recovery/mirror/s3_bucket_mirror.sh"
WEST = "http://rook-ceph-rgw-nautiluss3.rook"
EAST = "https://s3-east.nrp-nautilus.io"

FAKE_RCLONE = """#!/bin/sh
echo "rclone $*" >> "$CALLS"
if [ "$1" = check ]; then
  files=""
  for arg in "$@"; do
    [ "$previous" = --files-from-raw ] && files="$arg"
    previous="$arg"
  done
  while [ "$#" -gt 0 ]; do
    if [ "$1" = --combined ] && [ -n "$files" ]; then
      sed 's/^/= /' "$files" > "$2"
      exit "$RECHECK_STATUS"
    fi
    if [ "$1" = --combined ]; then
      i=0
      while [ "$i" -lt "$MATCHING" ]; do echo "= key-$i"; i=$((i + 1)); done > "$2"
      printf '%b' "$LATE" >> "$2"
    fi
    shift
  done
  exit "$CHECK_STATUS"
fi
"""
FAKE_PYTHON = '#!/bin/sh\necho versioning >> "$CALLS"\nexit "$VERSIONING_STATUS"\n'


def run_mirror(tmp_path, **overrides):
    """Run the script with fake rclone and python3, and return its result and calls."""
    calls = tmp_path / "calls"
    calls.touch()
    write_executable(tmp_path / "rclone", FAKE_RCLONE)
    write_executable(tmp_path / "python3", FAKE_PYTHON)
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "CALLS": str(calls),
        "AWS_ACCESS_KEY_ID": "unused",
        "AWS_SECRET_ACCESS_KEY": "unused",
        "S3_ENDPOINT_URL": WEST,
        "MIRROR_ENDPOINT_URL": EAST,
        "MIRROR_BUCKET": "ihv-cenic-mirror",
        "MIN_SOURCE_OBJECTS": "3",
        "MATCHING": "3",
        "LATE": "",
        "CHECK_STATUS": "0",
        "RECHECK_STATUS": "0",
        "VERSIONING_STATUS": "0",
        **overrides,
    }
    result = subprocess.run(
        ["/bin/bash", "-c", SCRIPT.read_text().replace("/tmp/", f"{tmp_path}/")],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return result, calls.read_text().splitlines()


def test_a_passing_run_copies_without_deletes_and_checks_one_way(tmp_path):
    """The versioning check, then copy, then a one-way check of every West object."""
    result, calls = run_mirror(tmp_path)

    assert result.returncode == 0, result.stderr
    assert [call.split()[:2] for call in calls] == [
        ["versioning"],
        ["rclone", "copy"],
        ["rclone", "check"],
    ]
    copy, check = calls[1].split(), calls[2].split()
    assert copy[2:4] == ["west:ihv-cenic", "mirror:ihv-cenic-mirror"]
    assert not {"sync", "move", "delete", "purge"} & set(copy)
    assert not [arg for arg in copy if arg.startswith("--delete") or arg == "--max-delete"]
    assert "--checksum" in copy
    assert "--one-way" in check
    assert "ihv-cenic-mirror: 3 West objects copied and compared" in result.stdout


def test_a_bucket_without_versioning_stops_before_the_copy(tmp_path):
    """A copy into an unversioned bucket could overwrite the only mirror copy."""
    result, calls = run_mirror(tmp_path, VERSIONING_STATUS="1")

    assert result.returncode != 0
    assert calls == ["versioning"]


@pytest.mark.parametrize(
    ("matching", "check_status"),
    [("2", "0"), ("3", "1")],
    ids=["below-the-floor", "check-differences"],
)
def test_the_run_fails_unless_every_west_object_matches(tmp_path, matching, check_status):
    """Too few matching objects, or any difference, fails the run."""
    result, _ = run_mirror(tmp_path, MATCHING=matching, CHECK_STATUS=check_status)

    assert result.returncode != 0


LATE_LINES = "+ _backups/late.dump.age\\n* replaced.json\\n! unread.err\\n"


def test_objects_that_change_during_the_run_are_copied_and_checked_again(tmp_path):
    """West writes during the check, so the run copies and checks those objects alone."""
    result, calls = run_mirror(tmp_path, LATE=LATE_LINES, CHECK_STATUS="1")

    assert result.returncode == 0, result.stderr
    assert [call.split()[:2] for call in calls] == [
        ["versioning"],
        ["rclone", "copy"],
        ["rclone", "check"],
        ["rclone", "copy"],
        ["rclone", "check"],
    ]
    late = tmp_path / "mirror-late.txt"
    assert late.read_text().splitlines() == [
        "_backups/late.dump.age",
        "replaced.json",
        "unread.err",
    ]
    copy, check = calls[3].split(), calls[4].split()
    assert copy[2:4] == ["west:ihv-cenic", "mirror:ihv-cenic-mirror"]
    assert copy[copy.index("--files-from-raw") + 1] == str(late)
    assert not [arg for arg in copy if arg.startswith("--delete") or arg == "--max-delete"]
    assert "--checksum" in copy
    assert "--one-way" in check
    assert check[check.index("--files-from-raw") + 1] == str(late)
    assert "ihv-cenic-mirror: 6 West objects copied and compared" in result.stdout


def test_an_object_that_still_differs_after_its_second_copy_fails_the_run(tmp_path):
    """Only the second check of the late objects can pass them."""
    result, calls = run_mirror(tmp_path, LATE=LATE_LINES, CHECK_STATUS="1", RECHECK_STATUS="1")

    assert result.returncode != 0
    assert len(calls) == 5


def test_a_failed_check_that_names_no_object_fails_without_a_second_copy(tmp_path):
    """A check that fails for another reason gives no list to copy again."""
    result, calls = run_mirror(tmp_path, CHECK_STATUS="7")

    assert result.returncode == 7
    assert [call.split()[:2] for call in calls][-1] == ["rclone", "check"]
    assert len(calls) == 3


@pytest.mark.parametrize(
    "overrides",
    [
        {"MIRROR_BUCKET": "ihv-cenic"},
        {"MIRROR_ENDPOINT_URL": "http://rook-ceph-rgw-easts3.rook-east"},
        {"S3_ENDPOINT_URL": EAST},
    ],
    ids=["source-bucket", "plain-http-mirror", "east-source"],
)
def test_the_script_refuses_a_wrong_source_or_mirror(tmp_path, overrides):
    """The mirror is never the source bucket, crosses regions over HTTPS, and reads West."""
    result, calls = run_mirror(tmp_path, **overrides)

    assert result.returncode != 0
    assert calls == []


def test_the_copy_prefers_west_and_stays_in_north_america():
    """A preference alone placed the seed Pod in Korea, so a region rule bounds failover."""
    cronjob = manifest_resource(
        manifest_documents(REPOSITORY_ROOT / "storage/k8s/s3-bucket-mirror-east.yaml"),
        "CronJob",
        "s3-bucket-mirror-east",
    )
    affinity = pod_spec_of(cronjob)["affinity"]["nodeAffinity"]
    terms = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert terms
    for term in terms:
        assert {
            "key": "topology.kubernetes.io/region",
            "operator": "In",
            "values": ["us-west", "us-mountain", "us-central", "us-east"],
        } in term["matchExpressions"]
    [preference] = affinity["preferredDuringSchedulingIgnoredDuringExecution"]
    assert preference["preference"]["matchExpressions"] == [
        {"key": "topology.kubernetes.io/region", "operator": "In", "values": ["us-west"]}
    ]


def test_rclone_keeps_its_heap_under_the_memory_limit():
    """Two full listings stay live, so a soft heap limit keeps the heap below the hard one."""
    cronjob = manifest_resource(
        manifest_documents(REPOSITORY_ROOT / "storage/k8s/s3-bucket-mirror-east.yaml"),
        "CronJob",
        "s3-bucket-mirror-east",
    )
    [copy] = [c for c in pod_spec_of(cronjob)["containers"] if c["name"] == "copy"]
    env = {item["name"]: item.get("value") for item in copy["env"]}
    limit = copy["resources"]["limits"]["memory"]
    assert copy["resources"]["requests"]["memory"] == limit
    assert limit.endswith("Gi") and env["GOMEMLIMIT"].endswith("GiB")
    assert int(env["GOMEMLIMIT"][:-3]) <= 0.75 * int(limit[:-2])
