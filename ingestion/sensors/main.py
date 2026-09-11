"""Uvicorn import target for the sensor-ingestion service."""

from ingestion.sensors.api import create_app

app = create_app()
