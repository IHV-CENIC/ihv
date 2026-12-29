FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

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
COPY sensors/transport/http_transport.py /workspace/sensors/transport/http_transport.py
COPY sensors/influxdb/line_protocol.py /workspace/sensors/influxdb/line_protocol.py
COPY common/config/__init__.py /workspace/common/config/__init__.py
COPY common/config/environment.py /workspace/common/config/environment.py
COPY common/io/json_helpers.py /workspace/common/io/json_helpers.py
COPY common/io/private_files.py /workspace/common/io/private_files.py
COPY common/values/numeric_values.py /workspace/common/values/numeric_values.py
COPY common/values/time_helpers.py /workspace/common/values/time_helpers.py

USER archiveworker
CMD ["python", "-m", "sensors.chirpstack.local_archive.mqtt_archive"]
