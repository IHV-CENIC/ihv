"""Shared fresh block polygons for classification, reports, and split-candidate tests."""


def h4_block_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    """Return a fixture block polygon containing the shared test GPS point."""

    return {
        "H4": [
            [
                (-122.41, 38.49),
                (-122.39, 38.49),
                (-122.39, 38.51),
                (-122.41, 38.51),
            ]
        ]
    }


def split_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    """Return fresh H4 and H5 polygons in order, with a gap between the blocks."""

    polygons = h4_block_polygons()
    polygons["H5"] = [
        [
            (-122.45, 38.49),
            (-122.43, 38.49),
            (-122.43, 38.51),
            (-122.45, 38.51),
        ]
    ]
    return polygons
