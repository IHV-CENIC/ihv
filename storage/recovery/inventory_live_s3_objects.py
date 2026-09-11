#!/usr/bin/env python3
"""Write a current size/ETag/key inventory through one persistent S3 client."""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Any

from botocore.config import Config
from boto3.session import Session


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--endpoint-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prefix", default="")
    return parser.parse_args()


def main() -> int:
    """Stream every current object into an atomic CSV inventory."""

    args = parse_args()
    client = Session().client(
        "s3",
        endpoint_url=args.endpoint_url,
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        config=Config(retries={"max_attempts": 8, "mode": "standard"}),
    )
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    token = ""
    pages = 0
    objects = 0
    total_bytes = 0
    with temporary.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.writer(destination)
        while True:
            request: dict[str, Any] = {
                "Bucket": args.bucket,
                "Prefix": args.prefix,
                "MaxKeys": 1000,
            }
            if token:
                request["ContinuationToken"] = token
            response = client.list_objects_v2(**request)
            pages += 1
            for item in response.get("Contents") or []:
                size = int(item.get("Size") or 0)
                writer.writerow(
                    [size, str(item.get("ETag") or "").strip('"'), str(item["Key"])]
                )
                objects += 1
                total_bytes += size
            if pages == 1 or pages % 100 == 0:
                print(
                    f"inventory pages={pages} objects={objects} bytes={total_bytes}",
                    file=sys.stderr,
                    flush=True,
                )
            if not response.get("IsTruncated"):
                break
            token = str(response.get("NextContinuationToken") or "")
            if not token:
                raise RuntimeError("truncated listing returned no continuation token")
    temporary.replace(args.output)
    print(f"objects={objects} bytes={total_bytes} pages={pages}")
    print(f"inventory={args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
