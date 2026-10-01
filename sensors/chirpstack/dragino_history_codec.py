"""Add timestamp-bearing FPort 3 history to reviewed Dragino profile codecs."""

from __future__ import annotations

import re


_DECODE_UPLINK = re.compile(r"function decodeUplink\(input\)\s*\{")
_MARKER = "// IHV_DRAGINO_HISTORY_V1"
_SDI_PROFILES = frozenset({"SDI-12-LS", "SDI-12-LS-Apogee"})
DRAGINO_HISTORY_PROFILES = _SDI_PROFILES | {"SE01-LS"}
DRAGINO_HISTORY_DEVICES = frozenset(f"SE01-LS-{number}" for number in range(1, 5)) | frozenset(
    f"SDI-12-LS-US915-{number}" for number in range(4, 7)
)

_SDI_DECODER = """
function decodeIhvDraginoHistory(bytes, variables) {
    var history = [];
    for (var offset = 0; offset < bytes.length;) {
        if (bytes.length - offset < 5) throw new Error("incomplete SDI history header");
        var time = ((bytes[offset] * 0x1000000) + (bytes[offset + 1] << 16) +
            (bytes[offset + 2] << 8) + bytes[offset + 3]) * 1000;
        var length = bytes[offset + 4];
        var end = offset + 5 + length;
        if (!time || length < 3 || length > 58 || end > bytes.length)
            throw new Error("invalid SDI history entry");
        var body = bytes.slice(offset + 5, end);
        if (body[2] !== 1 || body.length < 6 || body[3] !== 0xF1 ||
            body[4] !== body.length - 5)
            throw new Error("invalid SDI history F1 response");
        for (var index = 5; index < body.length; index++) {
            var character = body[index];
            if (character !== 9 && character !== 10 && character !== 13 &&
                (character < 32 || character > 126))
                throw new Error("invalid SDI history response character");
        }
        history.push({timestamp_ms: time, values: Decode(2, body, variables)});
        offset = end;
    }
    if (!history.length) throw new Error("empty SDI history");
    return {history: history};
}
"""

_SE01_DECODER = """
function decodeIhvDraginoHistory(bytes) {
    if (!bytes.length || bytes.length % 11) throw new Error("invalid SE01 history length");
    var history = [];
    for (var offset = 0; offset < bytes.length; offset += 11) {
        var entry = bytes.slice(offset, offset + 11);
        if (entry.every(function(value) { return value === 0; })) continue;
        if (((entry[6] & 0x7c) >> 2) !== 0)
            throw new Error("unsupported SE01 history mode");
        var time = ((entry[7] * 0x1000000) + (entry[8] << 16) +
            (entry[9] << 8) + entry[10]) * 1000;
        if (!time) throw new Error("zero SE01 history timestamp");
        var water = (entry[0] << 8) | entry[1];
        var temperature = (entry[2] << 8) | entry[3];
        if (water & 0x8000) water -= 0x10000;
        if (temperature & 0x8000) temperature -= 0x10000;
        history.push({timestamp_ms: time, values: {
            water_SOIL: water / 100,
            temp_SOIL: temperature / 100,
            conduct_SOIL: ((entry[4] << 8) | entry[5]) & 0x0fff
        }});
    }
    return {history: history};
}
"""


def add_dragino_history_codec(profile_name: str, script: str) -> tuple[str, bool]:
    """Preserve FPort 3 observations without exposing them as live sink values.

    Normal FPort 2 decoding stays in the vendor codec. The archive stores the raw
    frame and structured history; its sink adapters withhold history until a
    separate reconciliation admits a proven observation time.
    """

    if profile_name not in DRAGINO_HISTORY_PROFILES:
        return script, False
    if _MARKER in script:
        return script, False
    matches = list(_DECODE_UPLINK.finditer(script))
    if len(matches) != 1:
        raise ValueError(f"{profile_name} decodeUplink boundary changed")
    match = matches[0]
    branch = (
        "\n    "
        + _MARKER
        + "\n    if (input.fPort === 3) {\n"
        + "        return {data: decodeIhvDraginoHistory(input.bytes, input.variables)};\n"
        + "    }"
    )
    decoder = _SE01_DECODER if profile_name == "SE01-LS" else _SDI_DECODER
    return script[: match.end()] + branch + script[match.end() :] + "\n" + decoder, True


__all__ = ["DRAGINO_HISTORY_DEVICES", "DRAGINO_HISTORY_PROFILES", "add_dragino_history_codec"]
