"""Uvicorn import target for the field-capture service."""

from map.field_capture.api.app import create_app

app = create_app()
