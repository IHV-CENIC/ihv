"""Capture Kubernetes failure triage through the API and upload the bundle to S3.

This helper is the Python-native companion to the shell failure-log collector used by wrapped
cluster jobs. It runs inside a Kubernetes pod, reads the mounted service-account token and CA,
captures JSON resources plus container logs, writes a local bundle, and uploads that bundle to
an S3-compatible endpoint with path-style SigV4 requests. Explicit command-log-only capture
uploads a wrapper bundle without reading Kubernetes credentials or resources.
"""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

from k8s.failure_logging.failure_log_upload import S3Uploader
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.failure_logging.k8s_failure_bundle_artifacts import write_text as _write_text
from k8s.failure_logging.k8s_failure_capture import (
    capture_pod_bundle,
    capture_workload_bundle,
)
from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient
from common.values.time_helpers import utc_now_compact


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the target resource and bundle options.

    Returns:
        Parsed target, capture mode, reason, log tail, and optional wrapper bundle.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("resource_type", choices=["job", "pod", "deployment", "statefulset"])
    parser.add_argument("resource_name")
    parser.add_argument(
        "namespace",
        nargs="?",
        default=os.environ.get("K8S_NAMESPACE", "ihv-cenic"),
    )
    parser.add_argument("--reason", default="unknown")
    parser.add_argument("--tail", type=int, default=2000)
    parser.add_argument("--include-dir")
    parser.add_argument(
        "--command-logs-only",
        action="store_true",
        help="Upload included command logs without Kubernetes API capture.",
    )
    args = parser.parse_args()
    if args.command_logs_only:
        if not args.include_dir:
            parser.error("--command-logs-only requires --include-dir.")
        if not all(
            (Path(args.include_dir) / name).is_file() for name in ("stdout.log", "stderr.log")
        ):
            parser.error(
                "--command-logs-only requires stdout.log and stderr.log in --include-dir."
            )
    return args


def main() -> int:
    """Capture Kubernetes diagnostics and upload the resulting bundle to S3.

    The command writes ``metadata.env`` before resource capture starts, then uploads the bundle
    beneath ``<prefix>/<resource-type>/<namespace>/<resource-name>/<timestamp>/``.
    Command-log-only capture requires existing stdout and stderr files in ``--include-dir``
    and skips Kubernetes authentication and capture. Missing S3 credentials raise
    ``SystemExit``. Capture and upload failures propagate to the wrapper helper process.

    Returns:
        Process exit code. ``0`` means capture and upload completed.

    Raises:
        SystemExit: If required S3 credentials are missing.
    """

    args = parse_args()
    bundle_dir = (
        Path(args.include_dir)
        if args.include_dir
        else Path(tempfile.mkdtemp(prefix="ihv-k8s-failure-logs."))
    )
    timestamp = utc_now_compact()
    upload_settings = FailureLogUploadSettings.from_environment()
    _write_text(
        bundle_dir / "metadata.env",
        "\n".join(
            [
                f"resource_type={args.resource_type}",
                f"resource_name={args.resource_name}",
                f"namespace={args.namespace}",
                f"reason={args.reason}",
                f"timestamp={timestamp}",
                f"bucket={upload_settings.bucket}",
                f"prefix={upload_settings.prefix}",
            ]
        )
        + "\n",
    )

    if not args.command_logs_only:
        client = KubernetesServiceAccountClient.from_environment()
        if args.resource_type == "pod":
            capture_pod_bundle(
                client, bundle_dir, args.namespace, args.resource_name, args.tail
            )
        else:
            capture_workload_bundle(
                client,
                bundle_dir,
                args.namespace,
                resource_type=args.resource_type,
                resource_name=args.resource_name,
                tail_lines=args.tail,
            )

    upload_settings.require_credentials()
    uploader = S3Uploader(
        endpoint_url=upload_settings.endpoint_url,
        bucket=upload_settings.bucket,
        access_key_id=upload_settings.access_key_id,
        secret_access_key=upload_settings.secret_access_key,
        region=upload_settings.region,
    )
    object_prefix = upload_settings.object_prefix(
        args.resource_type,
        args.namespace,
        args.resource_name,
        timestamp,
    )
    uploader.upload_directory(bundle_dir, object_prefix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
