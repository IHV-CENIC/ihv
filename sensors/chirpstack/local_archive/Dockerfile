FROM python:3.14.7-slim-trixie@sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 archiveworker

WORKDIR /workspace
COPY sensors/chirpstack/local_archive/requirements.txt /workspace/requirements.txt
RUN python -m venv /opt/archive-venv \
    && /opt/archive-venv/bin/python -m pip install --disable-pip-version-check --no-cache-dir \
      --requirement /workspace/requirements.txt

ENV PATH="/opt/archive-venv/bin:${PATH}"

COPY sensors/chirpstack/__init__.py /workspace/sensors/chirpstack/__init__.py
COPY sensors/chirpstack/dragino_history_codec.py /workspace/sensors/chirpstack/dragino_history_codec.py
COPY sensors/chirpstack/sensor_telemetry_safety.py /workspace/sensors/chirpstack/sensor_telemetry_safety.py
COPY sensors/chirpstack/local_archive/ /workspace/sensors/chirpstack/local_archive/
COPY sensors/http_transport.py /workspace/sensors/http_transport.py
COPY sensors/influxdb/line_protocol.py /workspace/sensors/influxdb/line_protocol.py
COPY common/__init__.py common/environment.py common/json_helpers.py common/numeric_values.py common/time_helpers.py /workspace/common/

USER archiveworker
CMD ["python", "-m", "sensors.chirpstack.local_archive.mqtt_archive"]
