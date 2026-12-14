#!/usr/bin/env python3
"""Read GitLab container registry manifests with the registry push Secret.

This module owns the Docker Registry HTTP API v2 requests that image publishing depends on:
the credential lookup in a Kubernetes Docker config Secret, the unauthenticated challenge, the
Bearer-token exchange, and the authenticated manifest fetch. The image push pipeline and the
in-cluster image builders get immutable digests from :func:`repeated_manifest_digest`, which
repeats a lost request. The ``k8s.dev`` registry probe and diagnosis commands build their
operator reports on the same requests.

Examples:
    python3 -m k8s.images.gitlab_registry \
      gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster:20261210-review
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, cast

from common.io import kubectl


DEFAULT_SECRET_NAMESPACE = "ihv-cenic"
DEFAULT_SECRET_NAME = "gitlab-registry-push"
# Waits before a repeat of a lost manifest lookup, such as one that hit a DNS fault. Builds
# look up the digest after they publish the image, so a lost lookup would fail a done build.
LOOKUP_RETRY_SECONDS = (5, 10, 20)
_AUTH_PARAM_RE = re.compile(r'(\w+)="([^"]*)"')
# Kaniko pushes OCI manifests, and older builds pushed Docker v2 manifests. The registry
# answers 404 for a stored type that the request does not accept.
_MANIFEST_TYPES = ", ".join(
    (
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
    )
)


def split_reference(reference: str) -> tuple[str, str, str]:
    """Split a tagged image reference into its registry host, repository path, and tag.

    Args:
        reference: Image reference such as ``registry.example:5000/group/image:tag``.

    Returns:
        ``(registry_host, repository_path, tag)``.

    Raises:
        ValueError: If the reference has no ``:tag`` or no repository path after the host.
    """

    repository, tag = reference.rsplit(":", 1)
    host, path = repository.split("/", 1)
    return host, path, tag


def build_manifest_url(registry_host: str, repository_path: str, tag: str) -> str:
    """Build the registry manifest URL for a repository/tag pair.

    Args:
        registry_host: Registry hostname, with or without a trailing slash.
        repository_path: Registry repository path under ``/v2``.
        tag: Manifest tag to inspect.

    Returns:
        Fully qualified Docker Registry HTTP API v2 manifest endpoint.
    """

    return f"https://{registry_host.rstrip('/')}/v2/{repository_path}/manifests/{tag}"


def parse_www_authenticate(header: str | None) -> dict[str, str]:
    """Parse a registry ``WWW-Authenticate`` challenge header.

    Args:
        header: Raw response header from a registry challenge. ``None`` or an empty string
            returns an empty mapping.

    Returns:
        A mapping with the auth scheme under ``scheme`` and quoted auth parameters keyed by
        lowercase parameter name, such as ``realm``, ``service``, and ``scope``.
    """

    if not header:
        return {}

    scheme, _, params_text = header.partition(" ")
    parsed = {"scheme": scheme.strip()}
    for match in _AUTH_PARAM_RE.finditer(params_text):
        parsed[match.group(1).lower()] = match.group(2)
    return parsed


def registry_credentials(
    registry_host: str,
    *,
    namespace: str = DEFAULT_SECRET_NAMESPACE,
    secret_name: str = DEFAULT_SECRET_NAME,
) -> tuple[str, str]:
    """Read the username and password for one registry host from a Docker config Secret.

    The lookup accepts bare and ``https://``-prefixed host keys, because Kubernetes Docker
    config Secrets can use either form.

    Args:
        registry_host: Registry host to resolve, without a scheme.
        namespace: Namespace containing the Secret.
        secret_name: Docker config Secret name.

    Returns:
        ``(username, password)`` for the matching registry auth entry.

    Raises:
        KeyError: If the Secret has no auth entry for the host, or the entry has no username
            or password.
        ValueError: If the Secret has no ``.dockerconfigjson`` key, its value is not
            base64-encoded UTF-8 text, or the decoded payload is not valid JSON.
        common.io.kubectl.KubectlError: If kubectl cannot read the Secret.
    """

    key = ".dockerconfigjson"
    payload = kubectl.secret_values(secret_name, (key,), namespace=namespace)[key]
    dockerconfig = cast(dict[str, Any], json.loads(payload))
    auths = cast(dict[str, Any], dockerconfig.get("auths") or {})
    entry = auths.get(registry_host) or auths.get(f"https://{registry_host}")
    if not isinstance(entry, dict):
        raise KeyError(f"Registry host {registry_host} not found in secret auths")
    return str(entry["username"]), str(entry["password"])


def probe_registry_challenge(manifest_url: str) -> tuple[int, str | None]:
    """Send an unauthenticated ``HEAD`` to a manifest URL and capture its challenge.

    Args:
        manifest_url: Registry manifest endpoint to probe.

    Returns:
        A tuple of ``(status_code, www_authenticate_header)``.

    Raises:
        urllib.error.URLError: If the request fails before receiving an HTTP response.
    """

    request = urllib.request.Request(manifest_url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.headers.get("WWW-Authenticate")
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.headers.get("WWW-Authenticate")


def fetch_registry_token(manifest_url: str, username: str, password: str) -> tuple[str, str]:
    """Follow the registry Bearer challenge and exchange Secret credentials for a token.

    Args:
        manifest_url: Manifest URL whose unauthenticated response carries the challenge.
        username: Registry username from the Docker config Secret.
        password: Registry password from the Docker config Secret.

    Returns:
        A tuple of ``(token, raw_challenge_header)``.

    Raises:
        RuntimeError: If the registry answers without a 401 Bearer challenge, or the challenge
            has no realm or scope.
        urllib.error.HTTPError: If the token service rejects the credentials.
        urllib.error.URLError: If a request fails before receiving an HTTP response.
    """

    status, challenge_header = probe_registry_challenge(manifest_url)
    if 200 <= status < 300:
        raise RuntimeError("Unexpectedly accessed manifest without a Bearer challenge")
    if status != 401:
        raise RuntimeError(f"Expected 401 challenge, got {status}")
    params = parse_www_authenticate(challenge_header)
    realm = params.get("realm")
    scope = params.get("scope")
    if not challenge_header or not realm or not scope:
        raise RuntimeError(f"Unparseable registry auth challenge: {challenge_header}")

    service = urllib.parse.quote(params.get("service", ""))
    basic = base64.b64encode(f"{username}:{password}".encode()).decode()
    token_request = urllib.request.Request(
        f"{realm}?service={service}&scope={urllib.parse.quote(scope)}",
        headers={"Authorization": f"Basic {basic}"},
    )
    with urllib.request.urlopen(token_request, timeout=30) as response:
        payload = cast(dict[str, Any], json.loads(response.read().decode()))
    return str(payload["token"]), challenge_header


def fetch_manifest(
    manifest_url: str,
    token: str,
) -> tuple[dict[str, Any], dict[str, str], str]:
    """Fetch one registry manifest with the supplied Bearer token.

    Args:
        manifest_url: Manifest URL to fetch.
        token: Bearer token from :func:`fetch_registry_token`.

    Returns:
        A tuple of ``(manifest_payload, response_headers, manifest_digest)``. The digest is
        calculated from the response bytes so it remains available when a registry omits the
        optional ``Docker-Content-Digest`` response header.

    Raises:
        urllib.error.HTTPError: If the registry answers with an error status, such as 404 for
            an absent tag.
        urllib.error.URLError: If the request fails before receiving an HTTP response.
        json.JSONDecodeError: If the response body is not a JSON manifest.
    """

    request = urllib.request.Request(
        manifest_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": _MANIFEST_TYPES,
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        manifest_bytes = response.read()
        manifest = cast(dict[str, Any], json.loads(manifest_bytes.decode()))
        return (
            manifest,
            dict(response.headers.items()),
            f"sha256:{hashlib.sha256(manifest_bytes).hexdigest()}",
        )


def manifest_digest(reference: str, credentials: tuple[str, str]) -> str | None:
    """Return the digest of one tagged image manifest, or ``None`` when the image is absent.

    One call makes one attempt. :func:`repeated_manifest_digest` repeats a lost request.

    Args:
        reference: Tagged image reference, ``host/repository/path:tag``.
        credentials: ``(username, password)`` from :func:`registry_credentials` for the
            reference's host.

    Returns:
        ``sha256:<hex>`` calculated from the manifest bytes, or ``None`` when the authenticated
        manifest request returns 404. Only that 404 means the image is absent.

    Raises:
        urllib.error.HTTPError: For any other HTTP status from the token or manifest request.
        urllib.error.URLError: If a request gets no HTTP response. ``ConnectionError`` and
            ``TimeoutError`` can also escape while a response is read.
        RuntimeError: If the registry sends no usable Bearer challenge.
    """

    manifest_url = build_manifest_url(*split_reference(reference))
    token, _ = fetch_registry_token(manifest_url, *credentials)
    try:
        return fetch_manifest(manifest_url, token)[2]
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code != 404:
                raise
            return None


def repeated_manifest_digest(reference: str, credentials: tuple[str, str]) -> str | None:
    """Return :func:`manifest_digest`, and repeat a lost request after each retry wait.

    An HTTP status is an answer from the registry, so only a lost request repeats. Each
    repeat writes one line to standard error. The waits are :data:`LOOKUP_RETRY_SECONDS`.

    Args:
        reference: Tagged image reference, ``host/repository/path:tag``.
        credentials: ``(username, password)`` for the reference's host.

    Returns:
        The value of :func:`manifest_digest` from the first attempt that gets an answer.

    Raises:
        urllib.error.HTTPError: For any HTTP status other than the manifest 404, at once.
        urllib.error.URLError: If the last attempt gets no answer. ``ConnectionError`` and
            ``TimeoutError`` escape the same way.
        RuntimeError: If the registry sends no usable Bearer challenge.
    """

    waits = iter(LOOKUP_RETRY_SECONDS)
    while True:
        try:
            return manifest_digest(reference, credentials)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            wait = next(waits, None)
            if isinstance(exc, urllib.error.HTTPError) or wait is None:
                raise
            sys.stderr.write(
                f"Registry digest lookup for {reference} failed: {exc}. "
                f"Next try in {wait} seconds.\n"
            )
            time.sleep(wait)


def main(argv: list[str] | None = None) -> int:
    """Print the manifest digest of one tagged image.

    Args:
        argv: Optional argument vector for tests or programmatic use.

    Returns:
        ``0`` after printing the digest. ``1`` when the manifest is absent or the lookup
        fails after its repeats. The reason goes to standard error.
    """

    parser = argparse.ArgumentParser(description="Print the manifest digest of one image.")
    parser.add_argument("reference", help="Tagged image reference, host/repository/path:tag")
    parser.add_argument(
        "--secret-namespace",
        default=DEFAULT_SECRET_NAMESPACE,
        help=f"Registry credential Secret namespace (default: {DEFAULT_SECRET_NAMESPACE})",
    )
    parser.add_argument(
        "--secret-name",
        default=DEFAULT_SECRET_NAME,
        help=f"Registry credential Secret name (default: {DEFAULT_SECRET_NAME})",
    )
    args = parser.parse_args(argv)

    try:
        credentials = registry_credentials(
            split_reference(args.reference)[0],
            namespace=args.secret_namespace,
            secret_name=args.secret_name,
        )
        digest = repeated_manifest_digest(args.reference, credentials)
    except (KeyError, OSError, RuntimeError, ValueError, kubectl.KubectlError) as exc:
        sys.stderr.write(f"Registry digest lookup failed for {args.reference}: {exc}\n")
        return 1
    if digest is None:
        sys.stderr.write(f"Registry has no manifest for {args.reference}.\n")
        return 1
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
