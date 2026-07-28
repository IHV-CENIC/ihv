"""Parse canonical S3 URIs for project operational modules.

The helpers here own only scheme, bucket, and prefix normalization. Each caller
retains its own endpoint, listing-delimiter, and object-operation policy.
"""

from __future__ import annotations


def parse_s3_uri(
    uri: str,
    *,
    preserve_trailing_slash: bool = False,
) -> tuple[str, str]:
    """Split an S3 URI into a nonempty bucket and normalized prefix.

    Args:
        uri: S3 URI to parse. Surrounding whitespace is ignored and the scheme
            comparison is case-insensitive.
        preserve_trailing_slash: Keep a supplied trailing slash on the prefix
            for directory-style object listings.

    Returns:
        The URI bucket and prefix without leading slashes. Unless
        ``preserve_trailing_slash`` is set, the prefix also has no trailing
        slashes.

    Raises:
        ValueError: If ``uri`` does not use ``s3://`` or omits its bucket.
    """

    value = uri.strip()
    if not value.lower().startswith("s3://"):
        raise ValueError(f"Not an s3:// URI: {uri}")
    bucket, _, prefix = value[5:].partition("/")
    bucket = bucket.strip()
    if not bucket:
        raise ValueError(f"Missing bucket in S3 URI: {uri}")
    normalized_prefix = prefix.lstrip("/")
    if not preserve_trailing_slash:
        normalized_prefix = normalized_prefix.rstrip("/")
    return bucket, normalized_prefix


__all__ = ["parse_s3_uri"]
