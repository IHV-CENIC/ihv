"""Search the shift of the new August 7 B North map against the June 12 map by masked NCC.

Run in a map-dagster image Pod: python3 - < shift_ncc.py

shift_check.py gave (0, 0) at 2 m with a weak peak. Its phase correlation applies one shared
valid mask to both images, and a shared mask edge favours a zero shift. Here each trial shift
scores only the pixels that are valid in both images at that shift. A 6 m box high-pass removes
the slow brightness change between June and August, so the vine rows and roads dominate. The
script prints the NCC at zero shift, the best shifts, and the NCC along each axis.
"""

import json

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import from_bounds

BASE = "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/B-North"
JUNE = f"{BASE}/2026-06-12/m3m/DJI_202606121104_002/odm_orthophoto.cog.tif"
AUGUST = f"{BASE}/2026-08-07/m3m/DJI_202608071204_002/odm_orthophoto.cog.tif"
CRS = "EPSG:32610"
RES = 0.5
SEARCH = 16  # pixels each way, 8 m at 0.5 m
BOX = 12  # high-pass box in pixels, 6 m


def bounds_of(uri):
    """Return the bounds of a COG in EPSG:32610."""
    with rasterio.open(uri) as src, WarpedVRT(src, crs=CRS) as vrt:
        return vrt.bounds


def read(uri, bounds):
    """Read band 1 over bounds on a RES grid, with NaN where the map has no data."""
    width = int((bounds[2] - bounds[0]) / RES)
    height = int((bounds[3] - bounds[1]) / RES)
    with rasterio.open(uri) as src, WarpedVRT(src, crs=CRS) as vrt:
        window = from_bounds(*bounds, transform=vrt.transform)
        data = vrt.read(
            1,
            window=window,
            out_shape=(height, width),
            resampling=Resampling.average,
            masked=True,
        )
    out = np.ma.filled(data.astype("float64"), np.nan)
    out[~np.isfinite(out) | (out <= 0)] = np.nan
    return out


def box_mean(img, size):
    """Return the mean of the valid pixels in a size x size box around each pixel."""
    valid = np.isfinite(img)
    values = np.where(valid, img, 0.0)
    pad = size // 2

    def box(a):
        a = np.pad(a, pad, mode="constant")
        c = a.cumsum(0).cumsum(1)
        c = np.pad(c, ((1, 0), (1, 0)))
        return c[size:, size:] - c[:-size, size:] - c[size:, :-size] + c[:-size, :-size]

    total, count = box(values), box(valid.astype("float64"))
    h, w = img.shape
    return total[:h, :w] / np.maximum(count[:h, :w], 1)


def high_pass(img):
    """Return img minus its box mean, NaN where img has no data."""
    return np.where(np.isfinite(img), img - box_mean(img, BOX), np.nan)


def ncc(a, b, dy, dx):
    """Return the NCC of a and b moved by (dy, dx), on the pixels valid in both."""
    h, w = a.shape
    ys, ye = max(0, dy), min(h, h + dy)
    xs, xe = max(0, dx), min(w, w + dx)
    pa = a[ys:ye, xs:xe]
    pb = b[ys - dy : ye - dy, xs - dx : xe - dx]
    valid = np.isfinite(pa) & np.isfinite(pb)
    if valid.sum() < 1000:
        return float("nan"), int(valid.sum())
    x, y = pa[valid], pb[valid]
    x, y = x - x.mean(), y - y.mean()
    return float((x * y).sum() / np.sqrt((x * x).sum() * (y * y).sum())), int(valid.sum())


june = bounds_of(JUNE)
august = bounds_of(AUGUST)
common = (
    max(june[0], august[0]),
    max(june[1], august[1]),
    min(june[2], august[2]),
    min(june[3], august[3]),
)
a = high_pass(read(JUNE, common))
b = high_pass(read(AUGUST, common))
scores = {}
for dy in range(-SEARCH, SEARCH + 1):
    for dx in range(-SEARCH, SEARCH + 1):
        scores[dy, dx] = ncc(a, b, dy, dx)[0]
best = sorted((v, k) for k, v in scores.items() if np.isfinite(v))[::-1][:6]


def metres(key):
    """Convert a (dy, dx) shift of b into the (east, north) offset of August against June."""
    dy, dx = key
    # a[y, x] matches b[y - dy, x - dx]: an August feature sits dy rows north and dx columns
    # west of the same June feature.
    return {"east_m": round(-dx * RES, 2), "north_m": round(dy * RES, 2)}


print(
    json.dumps(
        {
            "shape": list(a.shape),
            "zero": round(scores[0, 0], 4),
            "best": [{**metres(k), "ncc": round(v, 4)} for v, k in best],
            "east_profile": {
                str(-dx * RES): round(scores[0, dx], 3) for dx in range(-SEARCH, SEARCH + 1, 2)
            },
            "north_profile": {
                str(dy * RES): round(scores[dy, 0], 3) for dy in range(-SEARCH, SEARCH + 1, 2)
            },
        },
        indent=1,
    )
)
