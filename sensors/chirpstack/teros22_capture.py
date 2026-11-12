"""Prepare an exact-base TEROS22 capture candidate without device or profile writes.

The candidate is for one addressed XR3 sensor in slot 1, PAYVER 1, one F1 block,
and no EXT fields or segmentation. Its codec preserves source framing for the
existing strict matric parser. Hardware commissioning remains a separate gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from sensors.influxdb.matric_response import decode_response

BASELINE_CODEC_SHA256 = "f7b2785001930f07f871a6f83199238986d7dc4ccf4ad55b40d2b7c30e2caaa0"
RANGE_ENDPOINT_TEST_BYTES = 28
_CANDIDATE_LOOP = r"""
      // IHV_TEROS22_FULL_CAPTURE_CANDIDATE_V1
      if (bytes.length < 5 || bytes[2] !== 1 || bytes[3] !== 0xF1 ||
          bytes[4] !== bytes.length - 5) {
          throw new Error("Unsupported TEROS22 F1 capture");
      }
      var response = "";
      for (var index = 5; index < bytes.length; index++) {
          var character = bytes[index];
          if (character !== 9 && character !== 10 && character !== 13 &&
              (character < 32 || character > 126)) {
              throw new Error("Invalid TEROS22 response character");
          }
          response += String.fromCharCode(character);
      }
      if (response.slice(-2) === "\r\n") response = response.slice(0, -2);
      decode.data_sum = response;
"""


def prepare_codec(script: str) -> str:
    """Preserve TAB and remove one outer CR/LF pair in the reviewed live decoder.

    Args:
        script: Exact complete source from the reviewed SDI-12-LS profile.

    Returns:
        Candidate source, preserving status, debug, history timestamps and battery guards.

    Raises:
        ValueError: The source differs from the reviewed baseline.
    """
    if hashlib.sha256(script.encode()).hexdigest() != BASELINE_CODEC_SHA256:
        raise ValueError("The SDI-12 codec differs from the reviewed baseline")
    start = script.index("      for(var i=3;i<bytes.length;i++)")
    end = script.index("\t  decode.Node_type", start)
    return (script[:start] + _CANDIDATE_LOOP + script[end:]).replace(
        "      var first=0;\n", "", 1
    )


def _validate_inputs(address: str, payload_capacity: int) -> None:
    """Require an explicit sensor address and enough asserted radio space for the test set."""
    if re.fullmatch(r"[0-9A-Za-z]", address) is None:
        raise ValueError("Use the identified single-character SDI-12 address")
    if not RANGE_ENDPOINT_TEST_BYTES <= payload_capacity <= 242:
        raise ValueError("The asserted US915 application capacity must be 28 to 242 bytes")


def candidate_plan(*, address: str, payload_capacity: int) -> dict[str, Any]:
    """Render a candidate profile with explicit readback, radio and hardware gates.

    Args:
        address: Identified SDI-12 address, without a wildcard.
        payload_capacity: Asserted minimum application capacity across all permitted
            radio states.

    Returns:
        Candidate commands and required checks. The result never qualifies hardware.

    Raises:
        ValueError: The address or payload budget cannot support this candidate.
    """
    _validate_inputs(address, payload_capacity)
    return {
        "candidate": "teros22-xr3-full-capture-v1",
        "hardware_qualified": False,
        "device_commands_sent": False,
        "address": address,
        "asserted_minimum_application_capacity": payload_capacity,
        "range_endpoint_test_application_bytes": RANGE_ENDPOINT_TEST_BYTES,
        "range_endpoint_budget_is_vendor_maximum": False,
        "commands": [
            "AT+CMDEAR=1,1",
            f"AT+COMMAND1={address}XR3!,1,0,0",
            "AT+ALLDATAMOD=1",
            "AT+PAYVER=1",
            "AT+DATAUP=0",
        ],
        "preserve": [
            "cadence",
            "radio configuration",
            "power settings",
            "unrelated slots",
            "stored records",
            "credentials",
        ],
        "activation_gates": [
            "Read and retain credential-free installed settings and exact rollback first",
            "Use a separate candidate device profile; retain the original profile assignment",
            "Verify one TEROS22, owned slot 1, no EXT fields and no other active slots",
            "Confirm DATACONV is inactive using supported firmware readback",
            "Confirm firmware supports the four COMMAND parameters and chosen address",
            "Verify power startup and hold timing plus the candidate one-second receive wait",
            "Prove effective application capacity in every allowed ADR and MAC-option state",
            "Reject actual frames beyond capacity instead of truncating or segmenting them",
            "Verify identity, checksum trailer and complete scheduled capture on one unit",
            "Compare console bytes, FPort 2 bytes, candidate codec and API quality flags",
            "Commission each new unit before field deployment",
        ],
    }


def inspect_capture(payload: bytes, *, address: str, payload_capacity: int) -> dict[str, Any]:
    """Check one complete scheduled F1 response without treating it as hardware qualification.

    Args:
        payload: One full FPort 2 application payload, excluding LoRaWAN transport headers.
        address: Independently identified sensor address expected at the start of the response.
        payload_capacity: Effective application capacity, verified separately by the caller.

    Returns:
        Parsed values, verified checksums and bounded source identities for this packet only.

    Raises:
        ValueError: The capture exceeds capacity or violates the complete XR3 framing contract.
    """
    _validate_inputs(address, payload_capacity)
    if (
        len(payload) < 6
        or len(payload) > payload_capacity
        or payload[2] != 1
        or payload[3] != 0xF1
        or payload[4] != len(payload) - 5
    ):
        raise ValueError("Expected one complete PAYVER 1 F1 capture within radio capacity")
    try:
        body = payload[5:].decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("Expected an ASCII TEROS22 capture") from error
    framed = body.removesuffix("\r\n")
    if not framed.startswith(address + "\t"):
        raise ValueError("The capture does not match the identified address and XR3 framing")
    reading = decode_response(framed)
    if reading is None or reading.checksum_status != "verified":
        raise ValueError("The complete TEROS22 checksum contract did not verify")
    fields = framed.split("\r", 1)[0][2:].split(" ")
    if len(fields) != 2 or any(re.fullmatch(r"[+-]?\d+\.\d+", v) is None for v in fields):
        raise ValueError(
            "Commissioning requires complete decimal fields under the API contract"
        )
    return {
        "complete_packet_verified": True,
        "hardware_qualified": False,
        "payload_bytes": len(payload),
        "source_sha256": hashlib.sha256(payload).hexdigest(),
        "potential_kpa": reading.potential_kpa,
        "temperature_c": reading.temperature_raw,
        "checksum_status": reading.checksum_status,
        "sensor_type": reading.sensor_type,
        "calibration_validated": False,
    }


def main(argv: list[str] | None = None) -> int:
    """Prepare a new candidate directory or check one explicitly supplied packet.

    Args:
        argv: Optional command arguments.

    Returns:
        Zero after successful local preparation or packet verification.

    Raises:
        ValueError: Candidate inputs or a supplied packet fail validation.
        FileExistsError: The requested candidate directory already exists.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prepare = actions.add_parser("prepare")
    prepare.add_argument("--source", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    check = actions.add_parser("check")
    check.add_argument("--uplink-hex", required=True)
    for action in [prepare, check]:
        action.add_argument("--address", required=True)
        action.add_argument("--payload-capacity", type=int, required=True)
    args = parser.parse_args(argv)
    if args.action == "check":
        print(
            json.dumps(
                inspect_capture(
                    bytes.fromhex(args.uplink_hex),
                    address=args.address,
                    payload_capacity=args.payload_capacity,
                ),
                indent=2,
            )
        )
        return 0
    plan = candidate_plan(address=args.address, payload_capacity=args.payload_capacity)
    candidate = prepare_codec(args.source.read_bytes().decode("utf-8"))
    plan.update(
        baseline_codec_sha256=BASELINE_CODEC_SHA256,
        candidate_codec_sha256=hashlib.sha256(candidate.encode()).hexdigest(),
    )
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "codec.js").write_text(candidate, encoding="utf-8")
    (args.output / "manifest.json").write_text(
        json.dumps(plan, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "candidate-commands.txt").write_text(
        "\n".join(plan["commands"]) + "\n", encoding="utf-8"
    )
    print(json.dumps({"candidate_directory": str(args.output), "hardware_qualified": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
