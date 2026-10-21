"""Capture rehearsal metadata and compare token responses over bounded JSON requests."""

import json
import secrets
import urllib.error
import urllib.request


def api(host, path, token, data=None):
    """Send one authenticated JSON request with a 60-second transport timeout.

    Args:
        host: Base URL of the disposable rehearsal server.
        path: API path, including any encoded query parameters.
        token: Token placed in the Authorization header, including an empty setup
            token.
        data: JSON payload for a POST, or None for a GET.

    Returns:
        Decoded JSON, or None for an empty response body.

    Raises:
        urllib.error.URLError: If the HTTP request fails, including HTTP error
            responses.
        json.JSONDecodeError: If a nonempty response is not valid JSON.
    """
    request = urllib.request.Request(
        host + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": "Token " + token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
        return json.loads(raw) if raw else None


def setup(host, token):
    """Initialize a disposable qualification organization, bucket, and operator token.

    Args:
        host: Base URL of the new local server.
        token: Explicit operator token installed by setup.

    The randomly generated password is used only in the setup request. HTTP errors
    propagate.
    """
    api(
        host,
        "/api/v2/setup",
        "",
        {
            "username": "qualification",
            "password": secrets.token_urlsafe(32),
            "org": "qualification",
            "bucket": "qualification",
            "token": token,
        },
    )


def metadata(host, token):
    """Capture identities, permissions, and organization-scoped runtime metadata.

    Args:
        host: Base URL of the local server to inspect.
        token: Operator token used for all metadata reads.

    Returns:
        Organizations, users, buckets, authorizations, remotes, replications, and
            tasks.

    Raises:
        AssertionError: If any response reaches the fixed 100-item pagination limit.
    """
    result = {"orgs": api(host, "/api/v2/orgs?limit=100", token)["orgs"]}
    assert len(result["orgs"]) < 100, "Organization pagination required"
    for name, key in (
        ("users", "users"),
        ("buckets", "buckets"),
        ("authorizations", "authorizations"),
    ):
        rows = api(host, "/api/v2/" + name + "?limit=100", token)[key]
        assert len(rows) < 100, "Metadata pagination required"
        result[name] = rows
    for name in ("remotes", "replications", "tasks"):
        result[name] = []
        for organization in result["orgs"]:
            path = f"/api/v2/{name}?limit=100&orgID={organization['id']}"
            rows = api(host, path, token)[name]
            assert len(rows) < 100, "Organization metadata pagination required"
            result[name].extend(rows)
    return result


def metadata_identity(value):
    """Keep persisted identities and permissions while excluding secrets and links.

    Args:
        value: Nested captured metadata to normalize without changing the input.

    Returns:
        Metadata with secret and volatile fields removed and lists sorted by canonical
            JSON.
    """
    ignored = {
        "token",
        "remoteToken",
        "links",
        "updatedAt",
        "latestResponseCode",
        "currentQueueSizeBytes",
        "remainingBytesToBeSynced",
        "currentQueueAge",
        "lastRunSuccess",
        "lastRunError",
        "lastRunStatus",
        "lastRunDuration",
    }

    def clean(item):
        """Remove ignored fields recursively and sort lists by canonical JSON."""
        if isinstance(item, dict):
            return {key: clean(child) for key, child in item.items() if key not in ignored}
        if isinstance(item, list):
            return sorted(
                (clean(child) for child in item),
                key=lambda child: json.dumps(child, sort_keys=True),
            )
        return item

    return clean(value)


def check_tokens(host, originals, baseline=None):
    """Compare active-token responses with the captured baseline, including denials.

    Args:
        host: Base URL of the local server to inspect.
        originals: Original authorization rows, including captured tokens and user
            identities.
        baseline: Earlier response summary to require exactly, or None for the first
            check.

    Returns:
        Counts and response codes keyed by authorization ID, without token values.

    Raises:
        AssertionError: If tokens or users differ, a response is unexpected, no token
            works,
            or the summary differs from the supplied baseline.
    """
    active = [row for row in originals if row["status"] == "active"]
    assert active and all(row.get("token") for row in active)
    responses = {}
    for row in active:
        try:
            assert api(host, "/api/v2/me", row["token"])["id"] == row["userID"]
            responses[row["id"]] = 200
        except urllib.error.HTTPError as error:
            try:
                assert error.code in (401, 403), "Unexpected token response"
                responses[row["id"]] = error.code
            finally:
                error.close()
    assert 200 in responses.values(), "No captured token authenticates"
    result = {
        "activeTokens": len(active),
        "responses": responses,
        "authorizedActiveTokens": sum(code == 200 for code in responses.values()),
        "deniedActiveTokens": sum(code != 200 for code in responses.values()),
    }
    if baseline is not None:
        assert result == baseline, "Token authentication behavior changed"
    return result
