"""Turn an alert identity into the readable title of its email subject and Slack post.

An identity is a type and a name, such as ``prometheus-alert-validation`` and
``intentional-delivery-test``. The title writes each as words, such as ``Prometheus Alert
Validation - Intentional Delivery Test``. Acronyms and brand names keep their usual case. A
Prometheus series name, such as ``IHVCronJobRunFailed[owner_name=ihv-mcp-restart]``, keeps its
label values exact in parentheses, because we search for them. It drops values whose label
ends in ``uid``, because the subject time already makes a critical subject unique.

The message body keeps the exact identity, so the title only has to be readable.
"""

from __future__ import annotations

import re


# Words in the lowercase form of our names, with the case that people write them in.
_WORD_CASE = {
    word.lower(): word
    for word in (
        "3DGS API CA CENIC ChirpStack CI CNPG CoAP COG CPU CronJob CephFS CVAT DaemonSet DB "
        "DNS GIS GitLab GPU HTTP i360 IHV InfluxDB JHub LoRaWAN MCP MQTT NodeODM NRP ODM OOM "
        "OPA pgSTAC PostGIS PurpleAir PVC S3 SAM3 ScaleODM SfM SMTP STAC StatefulSet STT "
        "ThingsBoard TimescaleDB TiTiler TLS UI UPS WAL WebDAV YOLO YOLO26"
    ).split()
}
_WORD_CASE["walg"] = "WAL-G"
# In a CamelCase name, a known word that has capitals inside, or an acronym, is one word.
_KNOWN = sorted(
    (word for word in _WORD_CASE.values() if word[1:] != word[1:].lower()),
    key=len,
    reverse=True,
)
_CAMEL_WORD = re.compile(
    "|".join(f"{re.escape(word)}(?=[A-Z0-9]|$)" for word in _KNOWN)
    + r"|[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+"
)
_SERIES = re.compile(r"(?P<name>[^\[\]]+)\[(?P<labels>[^\[\]]*)\]")


def _word(token: str) -> str:
    """Return one word in its usual case, or with a capital first letter."""

    return _WORD_CASE.get(token.lower(), token[:1].upper() + token[1:])


def readable_words(text: str) -> str:
    """Return a kebab-case or CamelCase name as words separated by spaces.

    Args:
        text: A name such as ``ihv-mcp-restart`` or ``IHVCronJobRunFailed``.

    Returns:
        The words with acronyms and brand names in their usual case, such as
        ``IHV MCP Restart`` or ``IHV CronJob Run Failed``.
    """

    words: list[str] = []
    for part in re.split(r"[-_\s/]+", text):
        if not part:
            continue
        if part.lower() in _WORD_CASE or part == part.lower():
            words.append(_word(part))
        else:
            words.extend(_word(token) for token in _CAMEL_WORD.findall(part))
    return " ".join(words)


def _readable_name(resource_name: str) -> str:
    """Return a readable name, with the label values of a Prometheus series in parentheses."""

    series = _SERIES.fullmatch(resource_name)
    if series is None:
        return readable_words(resource_name)
    values = [
        value
        for key, _, value in (pair.partition("=") for pair in series["labels"].split(","))
        if value and not key.lower().endswith("uid")
    ]
    name = readable_words(series["name"])
    return f"{name} ({', '.join(values)})" if values else name


def alert_title(resource_type: str, resource_name: str) -> str:
    """Return the readable title of one alert identity.

    Args:
        resource_type: The alert type, such as ``cronjob`` or ``prometheus-alert``.
        resource_name: The alert name, such as ``ihv-mcp-restart`` or a Prometheus series.

    Returns:
        The readable type and name joined by `` - ``.
    """

    return f"{readable_words(resource_type)} - {_readable_name(resource_name)}"


__all__ = ["alert_title", "readable_words"]
