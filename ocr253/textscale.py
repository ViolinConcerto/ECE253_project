"""Text scale (x-height in pixels) of a document image, numpy only.

Used to express blur sizes relative to the text, so a condition defined on the
synthetic reference page has comparable severity on photos with larger or
smaller lettering. The same estimator is applied to the reference page and to
every photo, so its absolute bias cancels in the ratio.

Method: divide by a heavily smoothed background (removes shading), mark ink as
normalized intensity < ink_thresh, then in narrow vertical strips (robust to
mild skew) take the row profile of ink; for every text line the x-height band
spans from the first to the last row whose ink density is >= half the line
peak. (A contiguous run around the peak was tried first: on real serif photos
the profile dips between the x-line and baseline peaks, and the run covered
only one peak, giving a bimodal 9 px / 32 px distribution.)
The estimate is the median band height over all lines and strips.
Checked on rendered Times New Roman: true x-height 14/18/21 px -> 14/18/23 px.
"""

from __future__ import annotations

from typing import Dict

import numpy as np

from .psf import convolve, gaussian_kernel


def estimate_xheight(gray: np.ndarray, strip: int = 192, ink_thresh: float = 0.72,
                     bg_sigma: float = 24.0, min_band: int = 4, max_band: int = 200) -> Dict:
    g = gray.astype(np.float64)
    # background: blur of an image where dark (ink) pixels are replaced by a high value
    hi = np.percentile(g, 90)
    bg = convolve(np.maximum(g, 0.85 * hi), gaussian_kernel(bg_sigma))
    ink = (g / np.maximum(bg, 1.0)) < ink_thresh
    h, w = ink.shape
    bands = []
    for x0 in range(w // 8, w - w // 8 - strip + 1, strip):
        prof = ink[:, x0:x0 + strip].mean(axis=1)
        prof = np.convolve(prof, np.ones(3) / 3, mode="same")
        if prof.max() < 0.05:
            continue
        on = prof > 0.15 * prof.max()
        y = 0
        while y < h:
            if not on[y]:
                y += 1
                continue
            y1 = y
            while y1 < h and on[y1]:
                y1 += 1
            seg = prof[y:y1]
            if y1 - y >= min_band:
                idx = np.nonzero(seg >= 0.5 * seg.max())[0]
                band = int(idx[-1] - idx[0] + 1)
                if min_band <= band <= max_band:
                    bands.append(band)
            y = y1
    if len(bands) < 5:
        return {"xheight_px": None, "n_bands": len(bands), "reason": "too few text lines found"}
    return {"xheight_px": float(np.median(bands)), "n_bands": len(bands),
            "iqr_px": [float(np.percentile(bands, 25)), float(np.percentile(bands, 75))]}
