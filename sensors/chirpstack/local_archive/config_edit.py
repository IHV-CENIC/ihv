"""Apply narrow idempotent edits to the live ChirpStack and Mosquitto configs."""

from __future__ import annotations

import re
import tomllib


ARCHIVE_DSN = (
    "postgresql://chirpstack_integration:$LOCAL_ARCHIVE_POSTGRES_PASSWORD@"
    "postgres/chirpstack_integration?sslmode=disable"
)


def patch_chirpstack_config(source: str) -> str:
    """Enable native PostgreSQL plus durable QoS-1 local MQTT publication."""

    result = _add_enabled_integration(source, "postgresql")
    result = _set_section_key(result, "integration.mqtt", "qos", "1")
    result = _set_section_key(result, "integration.mqtt", "clean_session", "false")
    result = _set_section_key(
        result,
        "integration.mqtt",
        "client_id",
        '"ihv-chirpstack"',
    )
    result = _set_section_key(
        result,
        "integration.postgresql",
        "dsn",
        f'"{ARCHIVE_DSN}"',
        create=True,
    )
    return result.rstrip() + "\n"


def patch_gateway_bridge_config(source: str, *, client_id: str) -> str:
    """Make one Gateway Bridge publisher durable with an explicit fixed identity."""

    if not client_id or len(client_id) > 23:
        raise ValueError("Gateway Bridge client ID must contain 1-23 characters")
    result = _set_section_key(
        source,
        "integration.mqtt.auth.generic",
        "qos",
        "1",
    )
    result = _set_section_key(
        result,
        "integration.mqtt.auth.generic",
        "clean_session",
        "false",
    )
    result = _set_section_key(
        result,
        "integration.mqtt.auth.generic",
        "client_id",
        f'"{client_id}"',
    )
    return result.rstrip() + "\n"


def patch_gateway_backend_config(source: str, *, client_id: str, share_name: str) -> str:
    """Give one region's gateway subscriber a stable QoS-1 session.

    Args:
        source: Complete TOML file containing exactly one region.
        client_id: Stable MQTT identity for this network-server region.
        share_name: Shared subscription group for this server deployment.

    Returns:
        Configuration with only the gateway MQTT delivery policy changed.

    Raises:
        ValueError: If identities are unsafe or the file contains several regions.

    The server must also request a nonzero MQTT 5 session expiry. A separate
    shared group can preserve queued uplinks during a guarded server handoff.
    """

    for identity in (client_id, share_name):
        if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identity) is None:
            raise ValueError("MQTT identity must contain 1-64 letters, digits, _ or -")
    regions = tomllib.loads(source).get("regions", [])
    if not isinstance(regions, list) or len(regions) != 1:
        raise ValueError("gateway backend configuration must contain one region")
    result = source
    for key, value in (
        ("qos", "1"),
        ("clean_session", "false"),
        ("client_id", f'"{client_id}"'),
        ("share_name", f'"{share_name}"'),
    ):
        result = _set_section_key(result, "regions.gateway.backend.mqtt", key, value)
    return result.rstrip() + "\n"


def patch_mosquitto_config(source: str) -> str:
    """Enable persistence and bridge broker-received events into the archive."""

    marker = re.search(r"(?m)^\s*# IHV durable local archive\s*$", source)
    if marker is not None:
        source = source[: marker.start()]
    keys = {
        "persistence": "true",
        "persistence_location": "/mosquitto/data/",
        "autosave_interval": "60",
        "autosave_on_changes": "true",
        "max_queued_messages": "1000000",
        "max_queued_bytes": "1073741824",
        "queue_qos0_messages": "true",
        "upgrade_outgoing_qos": "true",
    }
    key_pattern = "|".join(re.escape(key) for key in keys)
    cleaned = re.sub(
        rf"(?m)^\s*(?:{key_pattern})\s+[^#\r\n]*(?:\r?\n|$)",
        "",
        source,
    ).rstrip()
    block = [
        "",
        "# IHV durable local archive",
        *(f"{key} {value}" for key, value in keys.items()),
        "",
        "connection ihv-local-archive",
        "address mosquitto-archive:1883",
        "topic application/+/device/+/event/up out 1",
        "topic +/gateway/+/event/up out 1",
        "bridge_protocol_version mqttv311",
        "cleansession false",
        "clientid ihv-archive-bridge",
        "local_clientid ihv-archive-local",
        "notifications true",
        "notifications_local_only true",
        "start_type automatic",
        "restart_timeout 1 10",
    ]
    return cleaned + "\n" + "\n".join(block) + "\n"


def _add_enabled_integration(source: str, integration: str) -> str:
    """Add one integration to the enabled list, editing the text in place.

    The file is edited as text rather than reparsed and rewritten, so comments and
    formatting the operator relies on survive. An integration already listed is left
    alone.

    Args:
        source: Complete ChirpStack TOML configuration.
        integration: Integration name to enable.

    Returns:
        The configuration with the integration enabled.
    """

    start, end = _section_span(source, "integration")
    section = source[start:end]
    match = re.search(
        r"(?ms)^(?P<indent>[ \t]*)enabled\s*=\s*\[(?P<body>.*?)\]",
        section,
    )
    if match is None:
        insertion = f'\nenabled=[\n  "{integration}",\n]\n'
        return source[:start] + section + insertion + source[end:]
    values = re.findall(r'"([^"]+)"', match.group("body"))
    if integration in values:
        return source
    values.append(integration)
    indent = match.group("indent")
    rendered = (
        f"{indent}enabled=[\n"
        + "".join(f'{indent}  "{value}",\n' for value in values)
        + f"{indent}]"
    )
    updated = section[: match.start()] + rendered + section[match.end() :]
    return source[:start] + updated + source[end:]


def _set_section_key(
    source: str,
    section_name: str,
    key: str,
    value: str,
    *,
    create: bool = False,
) -> str:
    """Set one key inside a TOML section, editing the text in place.

    Args:
        source: Complete TOML configuration.
        section_name: Section holding the key.
        key: Key to set.
        value: Rendered value, including any quoting.
        create: Append the section when it is absent instead of failing.

    Returns:
        The configuration with the key set.

    Raises:
        ValueError: If the section is absent and ``create`` is not set.
    """

    try:
        start, end = _section_span(source, section_name)
    except ValueError:
        if not create:
            raise
        return source.rstrip() + f"\n\n[{section_name}]\n{key}={value}\n"
    section = source[start:end]
    pattern = re.compile(rf"(?m)^(?P<indent>[ \t]*){re.escape(key)}\s*=.*$")
    match = pattern.search(section)
    if match is None:
        header_end = section.find("\n")
        insertion = f"\n{key}={value}"
        updated = section[:header_end] + insertion + section[header_end:]
    else:
        updated = (
            section[: match.start()]
            + f"{match.group('indent')}{key}={value}"
            + section[match.end() :]
        )
    return source[:start] + updated + source[end:]


def _section_span(source: str, section_name: str) -> tuple[int, int]:
    """Find where one TOML section starts and ends.

    The section runs to the next section header, or to the end of the file when it is
    the last one.

    Args:
        source: Complete TOML configuration.
        section_name: Section header to find, without its brackets.

    Returns:
        The start and end offsets of the section.

    Raises:
        ValueError: If the section is absent.
    """

    match = re.search(
        rf"(?m)^[ \t]*\[{re.escape(section_name)}\][ \t]*$",
        source,
    )
    if match is None:
        raise ValueError(f"TOML section [{section_name}] is absent")
    following = re.search(r"(?m)^[ \t]*\[[^\n]+\][ \t]*$", source[match.end() :])
    end = len(source) if following is None else match.end() + following.start()
    return match.start(), end


__all__ = [
    "ARCHIVE_DSN",
    "patch_chirpstack_config",
    "patch_gateway_bridge_config",
    "patch_mosquitto_config",
]
