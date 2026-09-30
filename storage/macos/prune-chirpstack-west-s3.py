#!/usr/bin/env python3
"""Retain 90 UTC days of ChirpStack ciphertext and every S3 object version."""

from __future__ import annotations

import argparse
import configparser
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


BUCKET = "ihv-cenic"
ENDPOINT = "https://s3-west.nrp-nautilus.io"
PREFIXES = {
    "chirpstack_integration": re.compile(r"chirpstack_integration-(\d{8}T\d{6}Z)\.dump\.age"),
    "chirpstack": re.compile(r"chirpstack-(\d{8}T\d{6}Z)\.dump\.age"),
    "chirpstack_state": re.compile(
        r"(?:redis|mosquitto|mosquitto_archive)-(\d{8}T\d{6}Z)\.(?:rdb|db)\.age"
    ),
}
STATE_COMPONENTS = ("redis-", "mosquitto-", "mosquitto_archive-")


def aws_environment(home: Path) -> dict[str, str]:
    config = configparser.ConfigParser()
    path = home / ".config/rclone/rclone.conf"
    if not config.read(path):
        raise ValueError("West rclone configuration is missing")
    remote = config["nrp"]
    if remote.get("type") != "s3" or remote.get("endpoint") != ENDPOINT:
        raise ValueError("Unexpected West S3 remote")
    env = os.environ.copy()
    env.update(
        AWS_ACCESS_KEY_ID=remote["access_key_id"],
        AWS_SECRET_ACCESS_KEY=remote["secret_access_key"],
        AWS_DEFAULT_REGION="us-east-1",
        AWS_PAGER="",
    )
    return env


def s3api(env: dict[str, str], *args: str) -> dict:
    result = subprocess.run(
        ["/opt/homebrew/bin/aws", "--endpoint-url", ENDPOINT, "s3api", *args],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout or "{}")


def inventory(env: dict[str, str]) -> list[tuple[str, str, str, bool]]:
    versions: list[tuple[str, str, str, bool]] = []
    for group, pattern in PREFIXES.items():
        prefix = f"_backups/{group}/"
        listing = s3api(env, "list-object-versions", "--bucket", BUCKET, "--prefix", prefix)
        for kind in ("Versions", "DeleteMarkers"):
            for item in listing.get(kind, []):
                key = item["Key"]
                if not key.startswith(prefix):
                    raise ValueError("S3 returned an object outside the guarded prefix")
                name = key[len(prefix) :]
                if key == "_backups/chirpstack_integration/.private-canary-20260928.age":
                    continue
                match = pattern.fullmatch(name)
                if match is None:
                    raise ValueError(f"Unexpected West backup key: {key}")
                versions.append(
                    (
                        key,
                        item["VersionId"],
                        match.group(1),
                        kind == "Versions" and item.get("IsLatest") is True,
                    )
                )
    return versions


def plan(versions: list[tuple[str, str, str, bool]], now: datetime) -> list[tuple[str, str]]:
    today = now.astimezone(timezone.utc).strftime("%Y%m%d")
    cutoff = (now.astimezone(timezone.utc) - timedelta(days=90)).strftime("%Y%m%dT%H%M%SZ")
    current = {
        key for key, _version, stamp, latest in versions if stamp[:8] == today and latest
    }
    for group in ("chirpstack_integration", "chirpstack"):
        if not any(key.startswith(f"_backups/{group}/{group}-{today}T") for key in current):
            raise ValueError(f"West S3 lacks today's {group} backup")
    for component in STATE_COMPONENTS:
        if not any(
            key.startswith(f"_backups/chirpstack_state/{component}{today}T") for key in current
        ):
            raise ValueError(f"West S3 lacks today's {component} backup")
    eligible = [(key, version) for key, version, stamp, _latest in versions if stamp < cutoff]
    if len(eligible) > 50:
        raise ValueError("More than 50 West backup versions would be removed")
    return eligible


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("prune-chirpstack-local-backups.py")),
            "--home",
            str(args.home),
        ],
        check=True,
        capture_output=True,
    )
    env = aws_environment(args.home)
    status = s3api(env, "get-bucket-versioning", "--bucket", BUCKET)
    if status.get("Status") != "Enabled":
        raise ValueError("West S3 bucket versioning is not enabled")
    versions = inventory(env)
    eligible = plan(versions, now)
    for key, version in eligible:
        print(f"{'Removing' if args.apply else 'Would remove'} {key} version {version}")
        if args.apply:
            s3api(
                env,
                "delete-object",
                "--bucket",
                BUCKET,
                "--key",
                key,
                "--version-id",
                version,
            )
    if args.apply and any(
        (key, version) in eligible for key, version, _day, _latest in inventory(env)
    ):
        raise ValueError("An expired West backup version remains after deletion")
    print(f"West 90-day encrypted backup retention: {len(eligible)} versions.")


if __name__ == "__main__":
    main()
