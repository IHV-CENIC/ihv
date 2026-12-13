"""Write DJI SRT sidecar text for drone route tests."""

from __future__ import annotations

from datetime import datetime, timedelta
import math

SENSOR = {"sensor_id": "sensor:a", "latitude": 38.46, "longitude": -122.89}
METRES_PER_DEGREE = math.radians(1) * 6371008.8


def srt_text(points, *, start="2026-07-23 13:00:00.000", step=1.0):
    """Write SRT blocks for (north metres from the sensor, gimbal pitch, gimbal yaw) points."""
    first = datetime.fromisoformat(start)
    blocks = []
    for index, (north, pitch, yaw) in enumerate(points, start=1):
        offset = (index - 1) * step
        stamp = first + timedelta(seconds=offset)
        latitude = SENSOR["latitude"] + north / METRES_PER_DEGREE
        start_text = (
            f"{int(offset // 3600):02}:{int(offset % 3600 // 60):02}:{offset % 60:06.3f}"
        )
        blocks.append(
            f"{index}\n{start_text.replace('.', ',')} --> 00:00:00,000\n"
            f'<font size="28">FrameCnt: {index}, DiffTime: {int(step * 1000)}ms\n'
            f"{stamp.isoformat(sep=' ', timespec='milliseconds')}\n"
            f"[iso: 100] [latitude: {latitude:.7f}] [longitude: {SENSOR['longitude']}] "
            f"[rel_alt: 8.0 abs_alt: 40.0] "
            f"[gb_yaw: {yaw} gb_pitch: {pitch} gb_roll: 0.0] </font>\n"
        )
    return "\n".join(blocks) + "\n"
