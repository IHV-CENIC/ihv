"""Measure the shift between the new August 7 B North map and the published June 12 map.

Run in a map-dagster image Pod after the publish: python3 - < shift_check.py

Both public COGs are read over their common extent in EPSG:32610 at 2 m and 0.5 m, from the
first band (Red in both maps, by label and by the band check). Phase correlation of the
normalized, windowed images gives the shift of the August map against the June map in metres
(east, north). The 2 m grid blurs the vine rows, so a 0.5 m result that differs from it by a
row spacing is an alias of the rows. Both images share one valid mask, and its edge favours a
zero shift, so shift_ncc.py repeats the search with a mask for each shift.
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


def bounds_of(uri):
    """Return the bounds of a COG in EPSG:32610."""
    with rasterio.open(uri) as src, WarpedVRT(src, crs=CRS) as vrt:
        return vrt.bounds


def read(uri, bounds, res):
    """Read band 1 and its valid mask over bounds on a grid of res metres."""
    width = int((bounds[2] - bounds[0]) / res)
    height = int((bounds[3] - bounds[1]) / res)
    with rasterio.open(uri) as src, WarpedVRT(src, crs=CRS) as vrt:
        window = from_bounds(*bounds, transform=vrt.transform)
        data = vrt.read(
            1,
            window=window,
            out_shape=(height, width),
            resampling=Resampling.average,
            masked=True,
        )
    return np.ma.filled(data.astype("float64"), np.nan)


def shift(a, b, res):
    """Return the (east, north) shift in metres of b against a, and the peak ratio."""
    valid = np.isfinite(a) & np.isfinite(b) & (a > 0) & (b > 0)
    out = []
    for img in (a, b):
        img = np.where(valid, img, 0.0)
        mean = img[valid].mean()
        std = img[valid].std() or 1.0
        img = np.where(valid, (img - mean) / std, 0.0)
        img *= np.outer(np.hanning(img.shape[0]), np.hanning(img.shape[1]))
        out.append(np.fft.fft2(img))
    cross = out[0] * np.conj(out[1])
    cross /= np.abs(cross) + 1e-12
    corr = np.abs(np.fft.ifft2(cross))
    peak = np.unravel_index(np.argmax(corr), corr.shape)
    dy, dx = [p if p <= n // 2 else p - n for p, n in zip(peak, corr.shape)]
    second = np.sort(corr.ravel())[-2]
    # A positive dx means a feature sits dx pixels further west in b than in a.
    return {
        "east_m": round(-dx * res, 2),
        "north_m": round(dy * res, 2),
        "peak": round(float(corr[peak]), 4),
        "peak_ratio": round(float(corr[peak] / second), 2),
        "valid_fraction": round(float(valid.mean()), 3),
        "shape": list(corr.shape),
    }


june = bounds_of(JUNE)
august = bounds_of(AUGUST)
common = (
    max(june[0], august[0]),
    max(june[1], august[1]),
    min(june[2], august[2]),
    min(june[3], august[3]),
)
result = {"june_bounds": list(june), "august_bounds": list(august), "common": list(common)}
for res in (2.0, 0.5):
    result[f"{res}m"] = shift(read(JUNE, common, res), read(AUGUST, common, res), res)
print(json.dumps(result, indent=1))
