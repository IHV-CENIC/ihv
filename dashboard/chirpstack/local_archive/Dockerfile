FROM python:3.14.7-slim-trixie@sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 archiveworker

WORKDIR /workspace
COPY dashboard/chirpstack/local_archive/requirements.txt /workspace/requirements.txt
RUN python -m pip install --disable-pip-version-check --no-cache-dir \
      --requirement /workspace/requirements.txt

COPY dashboard/chirpstack/__init__.py /workspace/dashboard/chirpstack/__init__.py
COPY dashboard/chirpstack/sensor_telemetry_safety.py /workspace/dashboard/chirpstack/sensor_telemetry_safety.py
COPY dashboard/chirpstack/local_archive/ /workspace/dashboard/chirpstack/local_archive/
COPY dashboard/http_transport.py /workspace/dashboard/http_transport.py
COPY dashboard/influxdb/line_protocol.py /workspace/dashboard/influxdb/line_protocol.py
COPY scripts/__init__.py scripts/environment.py scripts/json_helpers.py scripts/numeric_values.py scripts/time_helpers.py /workspace/scripts/

USER archiveworker
CMD ["python", "-m", "dashboard.chirpstack.local_archive.mqtt_archive"]
