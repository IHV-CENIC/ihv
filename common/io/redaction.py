"""Remove credentials from text that a tool saves or prints.

``redact`` replaces these values with ``[REDACTED]``:

- the credentials of a URL in any scheme, such as ``https``, ``postgresql``, ``s3``, or
  ``redis``, also when the password holds a slash.
- GitLab tokens. It finds a token by the prefixes that the GitLab documentation lists.
- the value of a setting whose name looks like a secret, also in quotes. Examples are
  ``PGPASSWORD=x``, ``--api-token=x``, ``?access_token=x``, ``password: "x"``, and
  ``{'AWS_SECRET_ACCESS_KEY': 'x'}``.
- the word after an option whose name looks like a secret, such as ``--secret-key x``.
- Bearer tokens, Basic and Token authorization values, JSON web tokens, and the path of a
  Slack webhook.

The rules read text. For structured data, such as a JSON object, redact each string value and
not the dumped text. ``SECRET_NAME`` finds the names that look like secrets, such as the names
of environment variables.
"""

from __future__ import annotations

import re

REDACTED = "[REDACTED]"
# A key name can join its words with "_", "-", or nothing: ACCESS_KEY, access-key, accessKey.
SECRET_NAME = re.compile(
    r"PASSWORD|PASSWD|PASSPHRASE|PGPASS|SECRET|TOKEN|ACCESS[_-]?KEY|API[_-]?KEY"
    r"|PRIVATE[_-]?KEY|WEBHOOK|CREDENTIAL",
    re.IGNORECASE,
)
_NAME = rf"[\w.-]*(?:{SECRET_NAME.pattern})[\w.-]*"
URL_CREDENTIALS = re.compile(r"\b([A-Za-z][A-Za-z0-9+.-]*://)[^/@\s]*:[^@\s]+@")
# Personal, OAuth application, deploy, runner, runner registration, CI job, pipeline trigger,
# feed, incoming email, agent, SCIM, and feature flag client tokens.
GITLAB_TOKEN = re.compile(
    r"(?:glpat|gloas|gldt|glrt|glrtr|glcbt|glptt|glft|glimt|glagent|glsoat|glffct)-[\w.-]+"
)
# A colon needs a space after it or a quote before it, so an image tag such as
# ``token-tools:v2`` stays. The spaces stay on one line, so the next line keeps its start. An
# unquoted value is never an object, a list, ``true``, ``false``, or ``null``.
SECRET_SETTING = re.compile(
    rf"({_NAME}(?:[ \t]*=[ \t]*|[ \t]*:[ \t]+|[\"'][ \t]*:[ \t]*))"
    r"(\"[^\"\n]*\"|'[^'\n]*'|(?!(?:true|false|null)\b)[^\s\"'\\,;&{\[][^\s\"'\\,;&]*)",
    re.IGNORECASE,
)
SECRET_OPTION = re.compile(rf"(?<![\w-])(--?{_NAME}[ \t]+)(?!-)[^\s\"'\\,;&]+", re.IGNORECASE)
AUTHORIZATION = re.compile(
    r"(\bBearer|\bAuthorization[\"']?[ \t]*[:=][ \t]*[\"']?(?:Basic|Token))"
    r"[ \t]+[\w.~+/=-]{8,}",
    re.IGNORECASE,
)
JSON_WEB_TOKEN = re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+")
SLACK_WEBHOOK = re.compile(r"(hooks\.slack\.com/services/)[\w/]+")


def redact(text: str) -> str:
    """Return the text without credentials, tokens, and secret settings."""

    text = URL_CREDENTIALS.sub(rf"\1{REDACTED}@", text)
    text = GITLAB_TOKEN.sub(REDACTED, text)
    text = AUTHORIZATION.sub(rf"\1 {REDACTED}", text)
    text = SECRET_SETTING.sub(_secret_setting, text)
    text = SECRET_OPTION.sub(rf"\1{REDACTED}", text)
    text = JSON_WEB_TOKEN.sub(REDACTED, text)
    return SLACK_WEBHOOK.sub(rf"\1{REDACTED}", text)


def _secret_setting(match: re.Match[str]) -> str:
    """Return a secret setting with its value replaced, and its quotes kept."""

    value = match.group(2)
    quote = value[0] if value[0] in "\"'" else ""
    return f"{match.group(1)}{quote}{REDACTED}{quote}"
