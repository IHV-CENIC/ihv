"""Restrict anonymous TiTiler reads to explicitly public S3 locations."""

from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


PUBLIC_BUCKET = "ihv-cenic"
PUBLIC_PREFIXES = ("IHV/", "IHV_UPLOAD/_unsorted/")
PUBLIC_ENDPOINTS = ("s3-west.nrp-nautilus.io", "s3.nrp-nautilus.io")


def public_raster_url(source: str) -> str:
    """Return an anonymous path-style URL, rejecting every nonpublic source.

    Args:
        source: A public project S3 URI or HTTPS object URL.

    Returns:
        The canonical HTTPS URL under an approved bucket prefix.

    Raises:
        ValueError: The source could select a private or untrusted resource.
    """
    parsed = urlsplit(source)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Source credentials and URL suffixes are not allowed.")
    if parsed.scheme == "s3" and parsed.netloc == PUBLIC_BUCKET:
        key = parsed.path.removeprefix("/")
    elif (
        parsed.scheme == "https"
        and parsed.hostname in PUBLIC_ENDPOINTS
        and parsed.port in (None, 443)
        and parsed.path.startswith(f"/{PUBLIC_BUCKET}/")
    ):
        key = parsed.path.removeprefix(f"/{PUBLIC_BUCKET}/")
    else:
        raise ValueError("Source is outside the public project bucket.")
    key = unquote(key, errors="strict")
    if (
        "%" in key
        or "\\" in key
        or any(ord(char) < 32 for char in key)
        or any(part in (".", "..", "") for part in key.split("/"))
        or not key.startswith(PUBLIC_PREFIXES)
    ):
        raise ValueError("Source is outside an approved public prefix.")
    return f"https://{PUBLIC_ENDPOINTS[0]}/{PUBLIC_BUCKET}/{quote(key, safe='/')}"


class PublicRasterMiddleware:
    """Guard every resource-reading route before TiTiler opens its source."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the upstream application without changing its COG response formats."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Allow health/docs and approved COG reads, rejecting alternate readers."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        if path in (
            "/",
            "/healthz",
            "/docs",
            "/docs/oauth2-redirect",
            "/redoc",
            "/openapi.json",
        ):
            await self.app(scope, receive, send)
            return
        try:
            if not path.startswith("/cog/"):
                raise ValueError("Only public COG resources are available.")
            params = parse_qsl(scope["query_string"].decode("utf-8"), keep_blank_values=True)
            sources = [value for key, value in params if key == "url"]
            if len(sources) != 1:
                raise ValueError("Exactly one public COG source is required.")
            source = public_raster_url(sources[0])
        except (ValueError, UnicodeError):
            response = JSONResponse(
                {"detail": "Only approved public raster sources are available."},
                status_code=403,
            )
            await response(scope, receive, send)
            return
        scope = dict(scope)
        scope["query_string"] = urlencode(
            [(key, source if key == "url" else value) for key, value in params]
        ).encode("utf-8")
        await self.app(scope, receive, send)
