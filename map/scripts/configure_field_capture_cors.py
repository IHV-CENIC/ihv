"""Reconcile the browser upload CORS rule without changing bucket access policy."""

from __future__ import annotations

import argparse
from typing import Any

import boto3
from botocore.exceptions import ClientError

RULE_ID = "ihv-scout-browser-upload"


def reconcile_upload_cors(client: Any, bucket: str, origin: str) -> None:
    """Preserve unrelated rules and replace only the owned Scout upload rule."""
    try:
        rules = client.get_bucket_cors(Bucket=bucket)["CORSRules"]
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchCORSConfiguration":
            raise
        rules = []
    rule = {
        "ID": RULE_ID,
        "AllowedOrigins": [origin],
        "AllowedMethods": ["PUT"],
        "AllowedHeaders": [
            "content-type",
            "x-amz-meta-field-capture-owner",
            "x-amz-meta-field-capture-media",
        ],
        "MaxAgeSeconds": 300,
    }
    updated = [item for item in rules if item.get("ID") != RULE_ID] + [rule]
    if updated != rules:
        client.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": updated})


def main() -> None:
    """Apply the scoped rule using the caller's normal AWS credential chain."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint-url", required=True)
    parser.add_argument("--bucket", default="ihv-cenic")
    parser.add_argument("--origin", default="https://map-ihv-cenic.nrp-nautilus.io")
    args = parser.parse_args()
    client = boto3.client("s3", endpoint_url=args.endpoint_url)
    reconcile_upload_cors(client, args.bucket, args.origin)


if __name__ == "__main__":
    main()
