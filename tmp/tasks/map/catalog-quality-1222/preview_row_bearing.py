"""Estimate the dominant crop row bearing of north-up ODM preview images from the 2-D spectrum.

Usage: python3 preview_row_bearing.py IMAGE [IMAGE ...]

Transparent pixels are no data. The script centers the valid grey levels, windows the image,
and takes the strongest spectral peak between 1% and 25% of the sampling rate. That peak
points across the rows, so the rows run perpendicular to it. It prints the row bearing in
degrees east of north (0 means north-south rows) and the row spacing in pixels.

The tiled structure tensor of row_angle.py needs full-resolution renders. On 1,400 px previews
its tiles scatter by 13 to 39 degrees RMS, while the one spectral peak holds the row spacing.
The frequency grid of a small image is coarse, so a result of exactly 0.0 is not a check.
"""

import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def row_bearing(path: str) -> tuple[float, float]:
    """Return the row bearing in degrees east of north and the row spacing in pixels."""
    rgba = np.asarray(Image.open(path).convert("RGBA")).astype(float)
    valid = rgba[..., 3] > 0
    grey = rgba[..., :3].mean(axis=2)
    grey = np.where(valid, grey - grey[valid].mean(), 0.0)
    h, w = grey.shape
    window = np.outer(np.hanning(h), np.hanning(w))
    spectrum = np.abs(np.fft.fftshift(np.fft.fft2(grey * window)))
    yy, xx = np.mgrid[0:h, 0:w]
    radius = np.hypot((yy - h // 2) / h, (xx - w // 2) / w)
    spectrum[(radius < 0.01) | (radius > 0.25)] = 0
    iy, ix = np.unravel_index(np.argmax(spectrum), spectrum.shape)
    fy, fx = (iy - h // 2) / h, (ix - w // 2) / w
    # Image y grows to the south, so north is -y. Rows run across the peak direction.
    across = np.degrees(np.arctan2(fx, -fy))
    bearing = (across + 90.0 + 90.0) % 180.0 - 90.0
    return float(bearing), float(1.0 / np.hypot(fx, fy))


if __name__ == "__main__":
    for image in sys.argv[1:]:
        bearing, spacing = row_bearing(image)
        print(f"{image}: rows at {bearing:+.1f} deg east of north, spacing {spacing:.1f} px")
