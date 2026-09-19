"""Provide the GDAL executable preflight shared by direct-ODM processor paths."""

from __future__ import annotations


def gdal_tool_preflight() -> str:
    """Build the capability check required before expensive orthophoto rendering.

    Returns:
        Bash fragment that requires every GDAL executable used by ordinary and recovery paths.
    """

    return (
        'export PATH="/code/SuperBuild/install/bin:$PATH"\n'
        'export LD_LIBRARY_PATH="/code/SuperBuild/install/lib:${LD_LIBRARY_PATH:-}"\n'
        'for tool in gdalbuildvrt gdal_translate gdalinfo; do command -v "$tool"; done\n'
    )


__all__ = ["gdal_tool_preflight"]
