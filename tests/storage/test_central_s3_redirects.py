"""Pin the Central S3 redirect rules that the recovery commands share."""

from types import SimpleNamespace

import pytest

from storage.recovery.central_s3_redirects import (
    SELF_REDIRECT_ATTEMPTS,
    is_central_request,
    is_delete_self_redirect,
    repeatable_redirect,
    prepare_repeat,
)

URL = "https://s3-central.nrp-nautilus.io/ihv-cenic/key"
READS = {"HeadObject", "GetObject"}


def _response(status=302, location=URL):
    """Return a botocore-shaped ``(http_response, parsed)`` pair."""

    headers = {} if location is None else {"location": location}
    parsed = {"Error": {"Code": str(status)}}
    return SimpleNamespace(status_code=status, headers=headers), parsed


def _request(method="GET", url=URL, **headers):
    """Return a botocore-shaped request dictionary."""

    return {"url": url, "method": method, "headers": headers}


@pytest.mark.parametrize(
    "url,expected",
    [
        (URL, True),
        ("https://s3-central.nrp-nautilus.io:443/ihv-cenic/key", True),
        ("http://s3-central.nrp-nautilus.io/ihv-cenic/key", False),
        ("https://s3-central.nrp-nautilus.io:8443/ihv-cenic/key", False),
        ("https://user@s3-central.nrp-nautilus.io/ihv-cenic/key", False),
        ("https://s3-central.nrp-nautilus.io.example/ihv-cenic/key", False),
        ("https://s3-west.nrp-nautilus.io/ihv-cenic/key", False),
    ],
)
def test_central_request_needs_https_the_central_host_and_the_default_port(url, expected):
    """Only HTTPS to the Central host on port 443, with no user name, is Central."""

    assert is_central_request(_request(url=url)) is expected


@pytest.mark.parametrize(
    "operation,method,location,headers,creates,expected",
    [
        ("HeadObject", "HEAD", URL, {}, False, True),
        ("GetObject", "GET", URL, {}, False, True),
        ("GetObject", "GET", None, {}, False, False),
        ("GetObject", "GET", URL + "?x", {}, False, False),
        ("GetObjectAcl", "GET", URL, {}, False, False),
        ("GetObject", "PUT", URL, {}, False, False),
        ("PutObject", "PUT", URL, {"If-None-Match": "*"}, False, False),
        ("PutObject", "PUT", URL, {"If-None-Match": "*"}, True, True),
        ("PutObject", "PUT", None, {"If-None-Match": "*"}, True, True),
        ("PutObject", "PUT", URL + "?x", {"If-None-Match": "*"}, True, False),
        ("PutObject", "PUT", URL, {}, True, False),
        ("DeleteObject", "DELETE", URL, {}, True, False),
    ],
)
def test_only_listed_reads_and_create_only_puts_may_repeat_a_302(
    operation, method, location, headers, creates, expected
):
    """Listed reads repeat on a same-URL 302, create-only PUTs also when it has no Location."""

    assert (
        repeatable_redirect(
            _response(location=location),
            SimpleNamespace(name=operation),
            _request(method, **headers),
            reads=READS,
            create_only_puts=creates,
        )
        is expected
    )


@pytest.mark.parametrize(
    "status,url",
    [(503, URL), (200, URL), (302, "https://s3-west.nrp-nautilus.io/ihv-cenic/key")],
)
def test_a_redirect_that_is_not_a_central_302_never_repeats(status, url):
    """Another status, or a 302 from another endpoint, is never a repeatable redirect."""

    response = _response(status=status, location=url)
    assert not repeatable_redirect(
        response, SimpleNamespace(name="GetObject"), _request(url=url), reads=READS
    )
    assert not is_delete_self_redirect(
        response, SimpleNamespace(name="DeleteObject"), _request("DELETE", url=url)
    )


@pytest.mark.parametrize(
    "operation,method,location,expected",
    [
        ("DeleteObject", "DELETE", URL, True),
        ("DeleteObject", "DELETE", None, False),
        ("DeleteObject", "DELETE", URL + "?x", False),
        ("GetObject", "GET", URL, False),
    ],
)
def test_a_delete_self_redirect_is_a_same_url_302_on_a_delete(
    operation, method, location, expected
):
    """Only a same-URL Central 302 on a DeleteObject DELETE is a delete self-redirect."""

    assert (
        is_delete_self_redirect(
            _response(location=location), SimpleNamespace(name=operation), _request(method)
        )
        is expected
    )


def test_each_repeat_waits_longer_and_the_last_attempt_ends_the_retries():
    """The wait grows by 0.25 seconds per attempt, and the last attempt gets none."""

    delays = [
        prepare_repeat(_request(), attempt) for attempt in range(1, SELF_REDIRECT_ATTEMPTS + 1)
    ]
    assert delays == [0.25, 0.5, None]


def test_every_repeatable_request_carries_the_redirector_mark():
    """Each repeatable request gets the redirector mark, also on the last attempt."""

    for attempt in (1, SELF_REDIRECT_ATTEMPTS):
        request = _request()
        request["context"] = {"other": 1}
        prepare_repeat(request, attempt)
        assert request["context"] == {"other": 1, "s3_redirect": {"redirected": True}}
