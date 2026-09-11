"""Read packet-counter progress, check the original profile, and write diagnostic evidence."""

import json
from pathlib import Path

from sensors.thingsboard.thingsboard_device_queries import DeviceSnapshot
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from sensors.thingsboard.thingsboard_transport import session_request


def write_packet_progress(
    snapshot: DeviceSnapshot,
    *,
    start_ts: int,
    end_ts: int,
    profile_path: Path,
    report_path: Path,
) -> None:
    """Read the five diagnostic devices and write progress only if their profile is unchanged.

    Args:
        snapshot: Loaded device inventory and authenticated session.
        start_ts: Caller-selected window start in epoch milliseconds.
        end_ts: Caller-selected window end in epoch milliseconds.
        profile_path: Saved ThingsBoard profile read after all telemetry queries.
        report_path: JSON destination written before printing per-device frame counts.

    Raises:
        KeyError: A diagnostic device or required profile field is absent.
        ValueError: A device lacks an identifier or the saved profile is invalid JSON.
        AssertionError: The current ThingsBoard profile differs from the saved profile.
        OSError: A source read, report write, or transport operation fails.
    """
    out = {}
    for n in ["SE0X-LS-1", "SE0X-LS-2", "SE0X-LS-3", "SE0X-LS-4", "SDI-12-LS-US915-3"]:
        device_id = entity_id_from_item(snapshot.by_name[n])
        if device_id is None:
            raise ValueError("Device inventory entry has no identifier")
        rows = fetch_timeseries_rows(
            snapshot.session,
            device_id=device_id,
            keys=["f_cnt"],
            start_ts=start_ts,
            end_ts=end_ts,
            limit=1000,
        )
        out[n] = rows
    p = json.loads(profile_path.read_text())
    assert (
        session_request(
            snapshot.session, path="/api/deviceProfile/" + p["id"]["id"], method="GET"
        )
        == p
    )
    report_path.write_text(
        json.dumps(
            {
                "start_ts": start_ts,
                "end_ts": end_ts,
                "thingsboard_profile_unchanged": True,
                "devices": out,
            },
            indent=2,
        )
        + "\n"
    )
    print({n: len(v.get("f_cnt", [])) for n, v in out.items()})
