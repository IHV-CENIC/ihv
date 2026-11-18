"""Plan deterministic KML output paths for UgCS route boundaries.

Both the boundary exporter and route-summary CSV writer use this module. It owns route-name
sanitization, the shared default output root, and duplicate suffixing so every summary link
names the exact KML file emitted by the boundary exporter.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re

from GIS.scripts.ugcs_route_boundaries import UgcsRouteBoundaries, extract_route_boundaries
from GIS.scripts.ugcs_route_sources import SourcePayload
from common.values.text_values import collapsed_text as _collapsed_text


DEFAULT_ROUTE_OUTPUT_DIR = (
    Path(__file__).resolve().parents[1] / "ugcs-export-2026-06-24-boundaries"
)
UNSAFE_PATH_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
WHITESPACE_RE = re.compile(r"\s+")


def safe_path_component(value: str, *, fallback: str = "unnamed") -> str:
    """Return a readable filesystem-safe path component.

    Args:
        value: Operator- or source-provided display value.
        fallback: Result used when normalization removes every character.

    Returns:
        Whitespace-normalized text without platform-unsafe path characters.
    """

    text = _collapsed_text(value)
    text = text.replace("/", " - ")
    text = UNSAFE_PATH_CHARS_RE.sub("-", text)
    text = WHITESPACE_RE.sub(" ", text).strip(" .-_")
    return text or fallback


@dataclass(frozen=True)
class RouteBoundaryOutput:
    """One polygon-bearing route and its generated KML-relative path.

    Attributes:
        route: Normalized polygon-bearing route to render.
        relative_path: POSIX path written below the selected export directory.
    """

    route: UgcsRouteBoundaries
    relative_path: str


@dataclass(frozen=True)
class SourceRouteBoundaryOutputs:
    """Planned KML outputs and skipped routes for one UgCS mission source.

    Attributes:
        output_folder: Source-specific directory below the export root.
        route_outputs: Polygon-bearing routes and their KML-relative paths in route order.
        skipped_route_names: Route names that have no valid polygon boundary.
    """

    output_folder: str
    route_outputs: tuple[RouteBoundaryOutput, ...]
    skipped_route_names: tuple[str, ...]

    @property
    def route_count(self) -> int:
        """Return the total route count, including routes without boundary polygons."""

        return len(self.route_outputs) + len(self.skipped_route_names)

    def kml_paths_by_route_index(self) -> dict[int, str]:
        """Return generated KML-relative paths keyed by source route index."""

        return {
            output.route.route_index: output.relative_path for output in self.route_outputs
        }


def plan_route_boundary_outputs(
    source: SourcePayload,
    *,
    coordinate_unit: str = "auto",
) -> SourceRouteBoundaryOutputs:
    """Plan the KML paths that the boundary exporter will write for one source.

    Args:
        source: UgCS mission payload and source metadata.
        coordinate_unit: Coordinate unit forwarded to polygon extraction.

    Returns:
        Deterministic output paths for polygon-bearing routes plus skipped route names.

    Raises:
        ValueError: If ``coordinate_unit`` is not a supported UgCS coordinate mode.
    """

    routes, skipped_route_names = extract_route_boundaries(
        source,
        coordinate_unit=coordinate_unit,
    )
    output_folder = safe_path_component(Path(source.name).stem, fallback="source")
    used_names: Counter[str] = Counter()
    route_outputs: list[RouteBoundaryOutput] = []
    for route in routes:
        base_name = safe_path_component(
            route.route_name,
            fallback=f"route-{route.route_index}",
        )
        used_names[base_name] += 1
        suffix = "" if used_names[base_name] == 1 else f"-{used_names[base_name]}"
        route_outputs.append(
            RouteBoundaryOutput(
                route=route,
                relative_path=f"{output_folder}/{base_name}{suffix}.kml",
            )
        )
    return SourceRouteBoundaryOutputs(
        output_folder=output_folder,
        route_outputs=tuple(route_outputs),
        skipped_route_names=tuple(skipped_route_names),
    )


__all__ = [
    "DEFAULT_ROUTE_OUTPUT_DIR",
    "RouteBoundaryOutput",
    "SourceRouteBoundaryOutputs",
    "plan_route_boundary_outputs",
    "safe_path_component",
]
