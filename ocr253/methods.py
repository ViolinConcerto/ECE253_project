"""Preprocessing methods plugged into the shared OCR evaluation.

Every method has the signature ``fn(rgb_uint8, **params) -> gray float [0, 255]``
and receives the shared crop (see prep.load_rgb). An adaptive method may return
``(gray, info_dict)`` instead; ocr253.run writes info_dict as JSON into the
``method_info`` column (e.g. the estimated PSF or a chosen gamma). Methods that work on gray
call prep.to_gray first so the luma conversion is identical across branches.
Methods that need RGB (e.g. Bako) can use the RGB array before converting.

To add a method: write the function, register it in METHODS, then reference it
by name from a methods config JSON (see configs/b1_fixed_baselines.json).
"""

from __future__ import annotations

from typing import Callable, Dict

import numpy as np

from .prep import to_gray
from .psf import convolve, gaussian_kernel, make_psf, wiener_deconvolve


def untreated(rgb: np.ndarray) -> np.ndarray:
    """Shared crop + luma only. No enhancement."""
    return to_gray(rgb)


def _noise_setting(g: np.ndarray, noise_map: str, which: str, psf=None):
    """Value of K or unsharp amount for this image's background noise (and, for
    a v2 map, the blur family of `psf`). Returns (None, info) when there are too
    few background tiles."""
    from .noise import amount_for_sigma, estimate_noise, k_for_sigma, load_noise_map, psf_family
    est = estimate_noise(g)
    if est["sigma"] is None:
        return None, {"fallback": est.get("reason", "no noise estimate"), "n_tiles": est["n_tiles"]}
    nm = load_noise_map(noise_map)
    val = k_for_sigma(est["sigma"], nm, psf) if which == "K" else amount_for_sigma(est["sigma"], nm)
    info = {"sigma_hat": round(est["sigma"], 4), "n_tiles": est["n_tiles"], which: round(val, 6)}
    if which == "K" and "families" in nm["K"]:
        info["K_family"] = psf_family(psf)
    return val, info


def unsharp(rgb: np.ndarray, sigma: float, amount, noise_map: str = None):
    """out = g + amount * (g - G_sigma * g); no threshold, clipped later.
    amount="auto": set from the background noise level via noise_map; if the
    noise cannot be estimated the image is returned unchanged (logged)."""
    g = to_gray(rgb).astype(np.float64)
    info = None
    if amount == "auto":
        amount, info = _noise_setting(g, noise_map, "amount")
        if amount is None:
            return g, {**info, "applied": False}
    blurred = convolve(g, gaussian_kernel(sigma))
    out = g + float(amount) * (g - blurred)
    return (out, {**info, "applied": True}) if info else out


def wiener(rgb: np.ndarray, psf, K, noise_map: str = None):
    """Wiener deconvolution with a given PSF spec and constant NSR K
    (K="auto": from the background noise level via noise_map)."""
    g = to_gray(rgb).astype(np.float64)
    info = None
    if K == "auto":
        K, info = _noise_setting(g, noise_map, "K", psf)
        if K is None:
            return g, {**info, "applied": False}
    out = wiener_deconvolve(g / 255.0, make_psf(psf), K) * 255.0
    return (out, {**info, "applied": True}) if info else out


def wiener_edge(rgb: np.ndarray, lut: str, K, noise_map: str = None):
    """Wiener with a PSF estimated from text-edge widths (ocr253.edgepsf).

    If the nearest LUT entry is "none" the image is returned unchanged
    (gating). K may be "auto" (noise_map). Returns (gray, info); info is
    logged in results.csv:method_info.
    """
    from .edgepsf import estimate_psf, load_lut
    g = to_gray(rgb).astype(np.float64)
    est = estimate_psf(g, load_lut(lut))
    if est["psf"]["type"] == "none":
        return g, {**est, "applied": False}
    info = dict(est)
    if K == "auto":
        K, ninfo = _noise_setting(g, noise_map, "K", est["psf"])
        info.update(ninfo)
        if K is None:
            return g, {**info, "applied": False}
    out = wiener_deconvolve(g / 255.0, make_psf(est["psf"]), K) * 255.0
    return out, {**info, "applied": True}


def unsharp_edge(rgb: np.ndarray, lut: str, sigma: float, amount, noise_map: str = None):
    """Unsharp only when the edge-width estimate says isotropic defocus (disk);
    'none' or motion -> unchanged (fixed unsharp made motion blur worse in B1).
    amount may be "auto" (noise_map, calibrated on defocus blurs)."""
    from .edgepsf import estimate_psf, load_lut
    g = to_gray(rgb).astype(np.float64)
    est = estimate_psf(g, load_lut(lut))
    if est["psf"]["type"] != "disk":
        return g, {**est, "applied": False}
    info = dict(est)
    if amount == "auto":
        amount, ninfo = _noise_setting(g, noise_map, "amount")
        info.update(ninfo)
        if amount is None:
            return g, {**info, "applied": False}
    out = g + float(amount) * (g - convolve(g, gaussian_kernel(sigma)))
    return out, {**info, "applied": True, "amount": amount}


# S1 imports OpenCV lazily; E1/B1 keep their original dependencies and behavior.
from .shadow import (bako, sauvola, shadow_severity, resolution_bako,
                     adaptive_sauvola, gated_bako)

METHODS: Dict[str, Callable[..., np.ndarray]] = {
    "untreated": untreated,
    "s1_bako": bako,
    "s1_sauvola": sauvola,
    "s1_severity": shadow_severity,
    "s1_resolution_bako": resolution_bako,
    "s1_adaptive_sauvola": adaptive_sauvola,
    "s1_gated_bako": gated_bako,
    "unsharp": unsharp,
    "wiener": wiener,
    "wiener_edge": wiener_edge,
    "unsharp_edge": unsharp_edge,
}
