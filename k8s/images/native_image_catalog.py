"""Read the native runtime image identities shared by builders and review CI.

The checkout-owned tab-separated catalog has no empty fields. A dash marks an
absent source list or an image excluded from the review pipeline. Shell builders
read the same file with built-in commands before staging their existing contexts.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NativeImage:
    """Identity and context-selection fields for one native image component.

    Attributes:
        family: Builder family that owns context staging and publication.
        component: Component selector passed to the native builder.
        dockerfile: Checkout-relative Dockerfile path.
        name: Registry repository name below the tenant's registry prefix.
        export_name: Environment export emitted by the native builder.
        sources_file: Optional checkout-relative context source list.
        review_key: Review pipeline selector, or None when excluded from review CI.
    """

    family: str
    component: str
    dockerfile: str
    name: str
    export_name: str
    sources_file: str | None
    review_key: str | None


def load_native_image_catalog() -> tuple[NativeImage, ...]:
    """Read the ordered checkout catalog without querying a registry or cluster.

    Returns:
        Native image identities in catalog order.

    Raises:
        OSError: If the checkout catalog cannot be read.
        ValueError: If a catalog row does not contain seven tab-separated fields.
    """
    images = []
    for row in Path(__file__).with_name("native-image-catalog.tsv").read_text().splitlines():
        if row.startswith("#") or not row:
            continue
        family, component, dockerfile, name, export_name, sources, review_key = row.split("\t")
        images.append(
            NativeImage(
                family,
                component,
                dockerfile,
                name,
                export_name,
                None if sources == "-" else sources,
                None if review_key == "-" else review_key,
            )
        )
    return tuple(images)


__all__ = ["NativeImage", "load_native_image_catalog"]
