"""CVAT production settings with the namespace SMTP service enabled."""

import os

from cvat.settings.production import *  # type: ignore[import-not-found]  # noqa: F403

_security = os.environ["SMTP_SECURITY"].lower()
if _security not in {"starttls", "ssl"}:
    raise ValueError(f"Unsupported CVAT SMTP security mode: {_security}")

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["SMTP_HOST"]
EMAIL_PORT = int(os.environ["SMTP_PORT"])
EMAIL_HOST_USER = os.environ["SMTP_USERNAME"]
EMAIL_HOST_PASSWORD = os.environ["SMTP_PASSWORD"]
EMAIL_USE_TLS = _security == "starttls"
EMAIL_USE_SSL = _security == "ssl"
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = os.environ["SMTP_FROM"]
SERVER_EMAIL = DEFAULT_FROM_EMAIL
