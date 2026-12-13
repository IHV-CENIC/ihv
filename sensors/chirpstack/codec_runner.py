"""Run a ChirpStack JavaScript decoder on sample payloads in a Node sandbox.

The Milesight profile sync, the Dragino codec safety sync, and the TEROS 22 capture checks
all decode reviewed payloads through this one runner. ``node`` must be on ``PATH``.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any, Mapping


def execute_decoder(
    script: str,
    payload: bytes,
    *,
    device_label: str,
    f_port: int = 85,
) -> dict[str, Any]:
    """Execute a ChirpStack JavaScript decoder against one payload.

    Args:
        script: Complete JavaScript source defining ``decodeUplink``.
        payload: Raw LoRaWAN payload bytes.
        device_label: Operator-facing label included in invalid-output errors.
        f_port: LoRaWAN application port supplied to the decoder.

    Returns:
        The decoder output containing a mapping-valued ``data`` field.

    Raises:
        ValueError: If Node rejects the script or the output lacks decoded data.
    """

    runner = """
const vm = require('node:vm');
const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const sandbox = {};
vm.runInNewContext(input.script, sandbox);
if (typeof sandbox.decodeUplink !== 'function') throw new Error('decodeUplink missing');
const bytes = Array.from(Buffer.from(input.payload, 'hex'));
const output = sandbox.decodeUplink({bytes, fPort: input.fPort, variables: {}});
process.stdout.write(JSON.stringify(output));
"""
    completed = subprocess.run(
        ["node", "-e", runner],
        input=json.dumps({"script": script, "payload": payload.hex(), "fPort": f_port}),
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode:
        raise ValueError(f"JavaScript decode failed: {completed.stderr.strip()}")
    output = json.loads(completed.stdout)
    if not isinstance(output, dict) or not isinstance(output.get("data"), dict):
        raise ValueError(f"{device_label} decoder did not return a data object")
    return output


def execute_decoder_samples(
    script: str,
    payloads: Mapping[str, bytes],
    *,
    device_label: str,
    f_port: int = 85,
) -> dict[str, dict[str, Any]]:
    """Execute labeled decoder samples and return their decoded data objects.

    Args:
        script: Complete JavaScript source defining ``decodeUplink``.
        payloads: Stable sample labels mapped to raw LoRaWAN payload bytes.
        device_label: Operator-facing label included in invalid-output errors.
        f_port: LoRaWAN application port supplied to every sample.

    Returns:
        Decoded data objects keyed by their input sample labels.

    Raises:
        ValueError: If Node rejects a sample or its output lacks decoded data.
    """

    return {
        label: execute_decoder(
            script,
            payload,
            device_label=device_label,
            f_port=f_port,
        )["data"]
        for label, payload in payloads.items()
    }


__all__ = ["execute_decoder", "execute_decoder_samples"]
