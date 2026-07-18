"""Uvicorn import target for the field-capture service."""

from map.field_capture.api import create_app

app = create_app()
