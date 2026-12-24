"""Behavior of ``common/io/redaction.py``."""

from __future__ import annotations

import pytest

from common.io.redaction import redact


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://user:pw@host/x", "https://[REDACTED]@host/x"),
        ("postgresql://app:pw@db:5432/map", "postgresql://[REDACTED]@db:5432/map"),
        ("jdbc:postgresql://app:pw@db/map", "jdbc:postgresql://[REDACTED]@db/map"),
        ("s3://key:pw@bucket/x", "s3://[REDACTED]@bucket/x"),
        ("redis://:pw@cache:6379", "redis://[REDACTED]@cache:6379"),
        ("token glpat-AbC_12.x3 end", "token [REDACTED] end"),
        ("glrt-a glcbt-b glptt-c gldt-d glsoat-e", "[REDACTED] " * 4 + "[REDACTED]"),
        ("s3://key:a/b+c@bucket/x", "s3://[REDACTED]@bucket/x"),
        ("+ PGPASSWORD=pw psql -h db", "+ PGPASSWORD=[REDACTED] psql -h db"),
        ("run --api-token=pw --mode fast", "run --api-token=[REDACTED] --mode fast"),
        ("GET /x?access_token=pw&page=2", "GET /x?access_token=[REDACTED]&page=2"),
        ("password: pw", "password: [REDACTED]"),
        ('{"cmd": "SECRET=pw run"}', '{"cmd": "SECRET=[REDACTED] run"}'),
        ("Authorization: Bearer abcdefgh123", "Authorization: Bearer [REDACTED]"),
        ("Authorization: Basic dXNlcjpwYXNz", "Authorization: Basic [REDACTED]"),
        ("jwt eyJhbGc.eyJzdWI.c2ln end", "jwt [REDACTED] end"),
        (
            "https://hooks.slack.com/services/T0/B0/abc",
            "https://hooks.slack.com/services/[REDACTED]",
        ),
        ("password='pw'", "password='[REDACTED]'"),
        ('PGPASSWORD="pw" psql', 'PGPASSWORD="[REDACTED]" psql'),
        ('password: "pw"', 'password: "[REDACTED]"'),
        ('{"password": "pw", "user": "me"}', '{"password": "[REDACTED]", "user": "me"}'),
        (
            "environ({'AWS_SECRET_ACCESS_KEY': 'pw'})",
            "environ({'AWS_SECRET_ACCESS_KEY': '[REDACTED]'})",
        ),
        ("secret_access_key = pw", "secret_access_key = [REDACTED]"),
        (
            "rclone copy --s3-secret-access-key pw x:",
            "rclone copy --s3-secret-access-key [REDACTED] x:",
        ),
        ("Authorization: Token abcdefgh123", "Authorization: Token [REDACTED]"),
        ("rclone --s3-access-key-id=AKIA123 x:", "rclone --s3-access-key-id=[REDACTED] x:"),
        ("run --access-key abc --x", "run --access-key [REDACTED] --x"),
        ("api-key: abc", "api-key: [REDACTED]"),
        ('{"accessKey": "abc", "region": "w"}', '{"accessKey": "[REDACTED]", "region": "w"}'),
        ("apiKey=abc", "apiKey=[REDACTED]"),
        ("--private-key x", "--private-key [REDACTED]"),
        ("{'Authorization': 'Basic dXNlcjpwYXNz'}", "{'Authorization': 'Basic [REDACTED]'}"),
    ],
)
def test_redact_removes_credentials_tokens_and_secret_settings(
    text: str, expected: str
) -> None:
    """URL credentials, tokens, and the values of secret settings become a marker."""

    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "https://host/x?user=me",
        "mail me@host.invalid",
        "global-node-exclusions",
        "ssh://git@host/repo.git",
        '"automountServiceAccountToken": false',
        '"secretKeyRef": {',
        "Basic setup done",
        "5 tests passed: all",
        "image: registry/token-tools:v2",
        'echo "${GIT_PASSWORD:?set it}"',
        "secrets:\n2026-12-23T10:00:02Z   db: x",
        "--no-token --verbose",
        '{"api_token": null, "token_ttl": false}',
        "access logs keyed by date",
        "the api: keys are listed",
    ],
)
def test_redact_keeps_text_without_credentials(text: str) -> None:
    """Text without credentials stays as it is, also a JSON key with a secret-like name."""

    assert redact(text) == text
