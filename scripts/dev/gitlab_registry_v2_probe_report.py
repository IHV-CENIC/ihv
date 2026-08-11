"""Render deterministic operator output for GitLab registry v2 probes."""

from __future__ import annotations

from dataclasses import dataclass

from scripts.dev.gitlab_registry_v2_probe_helpers import parse_www_authenticate


@dataclass(frozen=True)
class RegistryBlobTrace:
    """Filtered response trace for one registry blob.

    Attributes:
        digest: Content digest requested from the registry.
        lines: Filtered redirect and content headers in request order.
    """

    digest: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class RegistryProbeReport:
    """Authenticated manifest and blob evidence ready for operator rendering.

    Attributes:
        challenge_header: Raw registry Bearer challenge.
        manifest_headers: Manifest response headers.
        calculated_manifest_digest: Digest calculated from the manifest response bytes.
        blob_traces: Config and bounded layer blob traces in manifest order.
    """

    challenge_header: str
    manifest_headers: dict[str, str]
    calculated_manifest_digest: str
    blob_traces: tuple[RegistryBlobTrace, ...]


def render_registry_probe_report(report: RegistryProbeReport) -> list[str]:
    """Render one registry probe as stable line-oriented operator output.

    Args:
        report: Authenticated manifest and blob evidence.

    Returns:
        Challenge, manifest, and bounded blob trace lines in display order.
    """

    lines = [f"CHALLENGE {report.challenge_header}"]
    challenge = parse_www_authenticate(report.challenge_header)
    for key, label in (
        ("realm", "REALM"),
        ("service", "SERVICE"),
        ("scope", "SCOPE"),
    ):
        if challenge.get(key):
            lines.append(f"{label} {challenge[key]}")

    manifest_digest = next(
        (
            value
            for key, value in report.manifest_headers.items()
            if key.lower() == "docker-content-digest"
        ),
        report.calculated_manifest_digest,
    )
    lines.append(
        "MANIFEST_GET "
        f"{report.manifest_headers.get(':status', '200')} "
        f"{manifest_digest} "
        f"{report.manifest_headers.get('Content-Length')} "
        f"{report.manifest_headers.get('Content-Type')}"
    )
    for trace in report.blob_traces:
        lines.append(f"BLOB_HEAD {trace.digest}")
        lines.extend(trace.lines[:8])
    return lines


__all__ = [
    "RegistryBlobTrace",
    "RegistryProbeReport",
    "render_registry_probe_report",
]
