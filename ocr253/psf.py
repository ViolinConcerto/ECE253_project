"""Point-spread functions and FFT convolution / Wiener deconvolution (B1).

Conventions
  * PSFs are odd-sized, centered, non-negative and sum to 1.
  * disk(radius): uniform defocus disk, radius in px, anti-aliased edge.
  * motion(length, angle_deg): uniform line segment of `length` px; angle is
    counter-clockwise from +x as the image is displayed (y axis points down).
  * Convolution and deconvolution pad the image symmetrically before the FFT
    so the circular-boundary assumption does not ring at the image border.
"""

from __future__ import annotations

import math
from typing import Dict, Union

import numpy as np

PsfSpec = Union[Dict, np.ndarray]


def delta_psf() -> np.ndarray:
    return np.ones((1, 1), dtype=np.float64)


def disk_psf(radius: float, supersample: int = 8) -> np.ndarray:
    r = float(radius)
    if r < 0.5:
        return delta_psf()
    half = int(math.ceil(r))
    n = 2 * half + 1
    u = (np.arange(n * supersample) + 0.5) / supersample - 0.5 - half
    uu, vv = np.meshgrid(u, u, indexing="xy")
    inside = (uu ** 2 + vv ** 2 <= r * r).astype(np.float64)
    k = inside.reshape(n, supersample, n, supersample).mean(axis=(1, 3))
    return k / k.sum()


def motion_psf(length: float, angle_deg: float, supersample: int = 8) -> np.ndarray:
    L = float(length)
    if L <= 1.0:
        return delta_psf()
    half = int(math.ceil(L / 2.0)) + 1
    n = 2 * half + 1
    k = np.zeros((n, n), dtype=np.float64)
    theta = math.radians(angle_deg)
    t = np.linspace(-L / 2.0, L / 2.0, int(math.ceil(L * supersample)) + 1)
    xs = half + t * math.cos(theta)
    ys = half - t * math.sin(theta)
    x0 = np.floor(xs).astype(int)
    y0 = np.floor(ys).astype(int)
    fx = xs - x0
    fy = ys - y0
    for dx, dy, w in (
        (0, 0, (1 - fx) * (1 - fy)),
        (1, 0, fx * (1 - fy)),
        (0, 1, (1 - fx) * fy),
        (1, 1, fx * fy),
    ):
        np.add.at(k, (y0 + dy, x0 + dx), w)
    return k / k.sum()


def gaussian_kernel(sigma: float) -> np.ndarray:
    s = float(sigma)
    if s <= 0:
        return delta_psf()
    half = int(math.ceil(3.0 * s))
    x = np.arange(-half, half + 1, dtype=np.float64)
    g = np.exp(-(x ** 2) / (2.0 * s * s))
    k = np.outer(g, g)
    return k / k.sum()


def make_psf(spec: PsfSpec) -> np.ndarray:
    """Build a PSF from a dict spec, e.g. {"type": "disk", "radius": 3}."""
    if isinstance(spec, np.ndarray):
        return spec / spec.sum()
    kind = spec.get("type")
    if kind == "disk":
        return disk_psf(spec["radius"])
    if kind == "motion":
        return motion_psf(spec["length"], spec.get("angle_deg", 0.0))
    if kind == "gaussian":
        return gaussian_kernel(spec["sigma"])
    if kind in ("delta", "none"):
        return delta_psf()
    raise ValueError(f"unknown PSF spec {spec!r}")


def _pad_width(psf: np.ndarray) -> int:
    return 2 * max(psf.shape)


def psf2otf(psf: np.ndarray, shape) -> np.ndarray:
    """Real-FFT OTF of a centered PSF zero-padded to `shape`."""
    big = np.zeros(shape, dtype=np.float64)
    ph, pw = psf.shape
    big[:ph, :pw] = psf
    big = np.roll(big, (-(ph // 2), -(pw // 2)), axis=(0, 1))
    return np.fft.rfft2(big)


def convolve(img: np.ndarray, psf: np.ndarray) -> np.ndarray:
    """'same'-size convolution with symmetric boundary, via FFT."""
    if psf.shape == (1, 1):
        return img.astype(np.float64) * float(psf[0, 0])
    pad = _pad_width(psf)
    padded = np.pad(img.astype(np.float64), pad, mode="symmetric")
    out = np.fft.irfft2(np.fft.rfft2(padded) * psf2otf(psf, padded.shape), s=padded.shape)
    return out[pad:-pad, pad:-pad]


def _taper_1d(n: int, pad: int, width: int) -> np.ndarray:
    """1 inside the image, raised-cosine ramp over `width` px just outside it, 0 beyond."""
    d = np.minimum(np.arange(n), n - 1 - np.arange(n)).astype(np.float64)
    t = np.clip((d - (pad - width)) / width, 0.0, 1.0)
    return 0.5 - 0.5 * np.cos(np.pi * t)


def wiener_deconvolve(img: np.ndarray, psf: np.ndarray, K: float) -> np.ndarray:
    """Wiener filter with constant noise-to-signal ratio K:
    F = conj(H) / (|H|^2 + K) * G.  `img` should be scaled to [0, 1].

    Boundary: symmetric padding (2x PSF size), then an edge taper -- outside a
    ramp of half the PSF size the padding is replaced by its circularly blurred
    copy, so the FFT wrap-around agrees with the blur model. Without the taper,
    small K amplified the border mismatch into image-wide ringing (a known-PSF
    check got worse than the blurred input; see tests/test_prep_deblur.py).
    """
    return wiener_apply(wiener_prepare(img, psf), K)


def wiener_prepare(img: np.ndarray, psf: np.ndarray):
    """Padding, edge taper and FFTs; reuse the result for several K values."""
    pad = _pad_width(psf)
    padded = np.pad(img.astype(np.float64), pad, mode="symmetric")
    H = psf2otf(psf, padded.shape)
    if psf.shape != (1, 1):
        width = max(1, max(psf.shape) // 2)
        w = np.outer(_taper_1d(padded.shape[0], pad, width), _taper_1d(padded.shape[1], pad, width))
        blurred = np.fft.irfft2(np.fft.rfft2(padded) * H, s=padded.shape)
        padded = w * padded + (1.0 - w) * blurred
    return np.fft.rfft2(padded), H, pad, padded.shape


def wiener_apply(prepared, K: float) -> np.ndarray:
    G, H, pad, shape = prepared
    F = np.conj(H) / (np.abs(H) ** 2 + float(K)) * G
    out = np.fft.irfft2(F, s=shape)
    return out[pad:-pad, pad:-pad]
