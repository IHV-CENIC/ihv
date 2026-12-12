FROM python:3.14.7-slim-trixie@sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY sensors/data/device_block_map.json sensors/data/probe_depths.json /app/sensors/data/
COPY sensors/inventory/probe_depths.py /app/sensors/inventory/
COPY sensors/influxdb/matric_response.py sensors/influxdb/public_quality.py sensors/influxdb/public_readings.py sensors/influxdb/sensor_notebook_sources.py /app/sensors/influxdb/
COPY sensors/influxdb/public_api/decoded_measurements.py sensors/influxdb/public_api/query.py sensors/influxdb/public_api/server.py sensors/influxdb/public_api/summaries.py /app/sensors/influxdb/public_api/
RUN python -c "from sensors.influxdb.public_api import server"
