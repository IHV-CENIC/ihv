"""Uvicorn import target for the sensor-ingestion service."""

from map.sensor_ingestion.api import create_app

app = create_app()
