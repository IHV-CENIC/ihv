#!/usr/bin/env python3
"""Make the active SE0X codec compatible with ChirpStack strict JavaScript."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import grpc
from chirpstack_api.api import device_profile_pb2

from dashboard.chirpstack.client import load_settings
from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from scripts.json_helpers import write_json


PROFILE_NAME = "SE0X-LS"
DECLARATION_ANCHOR = "\tvar value;\n"
STRICT_DECLARATION = "\tvar value;\n\tvar type, i, j, k;\n"


def patch_codec_script(script: str) -> str:
    """Declare the four existing locals that sloppy JavaScript made implicit.

    Args:
        script: Complete deployed payload-codec source.

    Returns:
        Strict-compatible source, unchanged when the declaration already exists.

    Raises:
        ValueError: If the expected declaration anchor is missing or ambiguous.
    """

    if STRICT_DECLARATION in script:
        return script
    if script.count(DECLARATION_ANCHOR) != 1:
        raise ValueError("SE0X codec declaration anchor is missing or ambiguous")
    return script.replace(DECLARATION_ANCHOR, STRICT_DECLARATION, 1)


def _decode(
    script: str,
    *,
    payload: bytes,
    f_port: int,
    strict: bool,
) -> Any:
    """Decode one real payload in an isolated Node context.

    Args:
        script: Complete payload-codec source.
        payload: Raw uplink bytes used for equivalence testing.
        f_port: LoRaWAN application port associated with the payload.
        strict: Whether to evaluate the codec under JavaScript strict mode.

    Returns:
        JSON-compatible result returned by ``decodeUplink``.

    Raises:
        ValueError: If Node cannot load or execute the codec.
    """

    runner = """
const vm = require('node:vm');
const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const sandbox = {};
vm.runInNewContext((input.strict ? '\"use strict\";\\n' : '') + input.script, sandbox);
if (typeof sandbox.decodeUplink !== 'function') throw new Error('decodeUplink missing');
const bytes = Array.from(Buffer.from(input.payload, 'hex'));
const result = sandbox.decodeUplink({bytes, fPort: input.fPort, variables: {}});
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "-e", runner],
        input=json.dumps(
            {
                "script": script,
                "payload": payload.hex(),
                "fPort": f_port,
                "strict": strict,
            }
        ),
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode:
        raise ValueError(f"JavaScript decode failed: {completed.stderr.strip()}")
    return json.loads(completed.stdout)


def prepare_codec(
    manager: ChirpStackDeviceManager,
    *,
    payload: bytes,
    f_port: int,
    apply: bool,
) -> dict[str, Any]:
    """Prove equivalent decoding, then optionally update one exact live profile.

    Args:
        manager: Direct ChirpStack device/profile resource owner.
        payload: Raw uplink bytes used for behavioral equivalence testing.
        f_port: LoRaWAN application port associated with the sample.
        apply: Whether to persist the verified strict-compatible codec.

    Returns:
        Codec hashes, equivalence evidence, and mutation status.

    Raises:
        ValueError: If the profile is ambiguous, decoding differs, or persistence fails.
        grpc.RpcError: If ChirpStack access or mutation fails after rollback.
    """

    profiles = manager.named_profiles(PROFILE_NAME)
    if len(profiles) != 1:
        raise ValueError(f"Expected one {PROFILE_NAME} profile, found {len(profiles)}")
    original = profiles[0]
    patched_script = patch_codec_script(original.payload_codec_script)
    current_output = _decode(
        original.payload_codec_script,
        payload=payload,
        f_port=f_port,
        strict=False,
    )
    strict_output = _decode(
        patched_script,
        payload=payload,
        f_port=f_port,
        strict=True,
    )
    if strict_output != current_output:
        raise ValueError("Strict codec output differs from the deployed codec output")
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "prepare-se0x-codec-for-strict-javascript",
        "apply": apply,
        "profile_id": original.id,
        "profile_name": original.name,
        "sample": {"f_port": f_port, "payload": payload.hex()},
        "decode_output_equal": True,
        "original_sha256": hashlib.sha256(
            original.payload_codec_script.encode("utf-8")
        ).hexdigest(),
        "patched_sha256": hashlib.sha256(patched_script.encode("utf-8")).hexdigest(),
        "already_compatible": patched_script == original.payload_codec_script,
        "updated": False,
    }
    if not apply or report["already_compatible"]:
        return report
    updated = device_profile_pb2.DeviceProfile()
    updated.CopyFrom(original)
    updated.payload_codec_script = patched_script
    try:
        manager.update_profile(updated)
        persisted = manager.get_profile(original.id)
        if persisted.payload_codec_script != patched_script:
            raise ValueError("Patched codec did not persist exactly")
    except (grpc.RpcError, ValueError):
        manager.update_profile(original)
        raise
    report["updated"] = True
    return report


def main() -> int:
    """Dry-run by default and require a durable report for a live mutation.

    Returns:
        Process exit status: zero for a successful plan or apply, one for an operation error.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--payload-hex", required=True)
    parser.add_argument("--f-port", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")
    try:
        payload = bytes.fromhex(args.payload_hex)
        if not payload or not 1 <= args.f_port <= 255:
            raise ValueError("A non-empty payload and FPort 1-255 are required")
        manager = ChirpStackDeviceManager(load_settings(args.env_file))
        report = prepare_codec(
            manager,
            payload=payload,
            f_port=args.f_port,
            apply=args.apply,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"SE0X codec preparation failed: {error}", file=sys.stderr)
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["PROFILE_NAME", "patch_codec_script", "prepare_codec"]
