"""L1 gamma / CLAHE, with background-only statistics and logged decisions.

OpenCV is imported lazily; existing B1/E1 need no new dependency.
All intensity statistics use the shared BT.601 gray image (0..255).
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from .prep import to_gray, to_uint8


def gamma(rgb, gamma):
    if not np.isfinite(gamma) or not .25 <= gamma <= 1:
        raise ValueError('gamma must be in [0.25,1]')
    return 255.0 * (to_gray(rgb).astype(np.float64) / 255.0) ** gamma


def clahe(rgb, clip_limit, tile_grid=(8, 8)):
    import cv2
    if not np.isfinite(clip_limit) or clip_limit <= 0:
        raise ValueError('clip_limit must be positive')
    if len(tile_grid) != 2 or any(int(v) != v or v < 1 for v in tile_grid):
        raise ValueError('tile_grid must contain two positive integers')
    # Restrict internal threads so CPU timing is comparable across L1 methods.
    old = cv2.getNumThreads()
    cv2.setNumThreads(1)
    try:
        return cv2.createCLAHE(float(clip_limit), tuple(map(int, tile_grid))).apply(to_uint8(to_gray(rgb)))
    finally:
        cv2.setNumThreads(old)


def background_stats(gray, tile=64):
    """Exclude text and dilated edges before computing background medians.

    Same coarse masking policy as shared noise.py. A background median and
    text/background gap are measured from the CURRENT input, not source labels.
    """
    from .noise import _dilate
    import cv2
    g = np.asarray(gray, dtype=np.float64)
    if g.ndim != 2 or g.size == 0 or not np.isfinite(g).all() or g.min() < 0 or g.max() > 255:
        raise ValueError('gray must be finite 2-D in [0,255]')
    if tile < 4 or int(tile) != tile:
        raise ValueError('tile must be integer >=4')
    ny, nx = g.shape[0] // tile, g.shape[1] // tile
    if ny * nx == 0:
        return {'background': None, 'gap': None, 'n_tiles': 0, 'reason': 'image smaller than tile'}
    s = cv2.GaussianBlur(g, (13, 13), 2, borderType=cv2.BORDER_REFLECT)
    core = s[:ny*tile, :nx*tile]
    blocks = core.reshape(ny, tile, nx, tile).transpose(0, 2, 1, 3).reshape(ny, nx, -1)
    high = np.percentile(blocks, 90, axis=2)
    delta = max(2., .1 * float(np.percentile(s, 95) - np.percentile(s, 5)))
    # 2 gray-level floor (B1 uses 8): necessary to locate faint low-light text.
    text = np.zeros(g.shape, bool)
    text[:ny*tile, :nx*tile] = core < np.repeat(np.repeat(high, tile, 0), tile, 1) - delta
    unmasked = ~_dilate(text, 3)
    medians = []
    for y in range(ny):
        for x in range(nx):
            sl = np.s_[y*tile:(y+1)*tile, x*tile:(x+1)*tile]
            valid = unmasked[sl]
            if valid.mean() >= .25:
                medians.append(float(np.median(g[sl][valid])))
    if len(medians) < 4:
        return {'background': None, 'gap': None, 'n_tiles': len(medians), 'reason': 'fewer than four background tiles'}
    bg = float(np.median(medians))
    # Coarse text median; log absence and force fallback rather than invent text.
    if text.sum() < 8:
        return {'background': None, 'gap': None, 'n_tiles': len(medians), 'reason': 'insufficient text support'}
    dark = text & (g < bg - delta)
    if dark.sum() < 8:
        return {"background": None, "gap": None, "n_tiles": len(medians), "reason": "insufficient dark stroke support"}
    ink = float(np.median(g[dark]))
    return {'background': bg, 'gap': max(0., bg - ink), 'text_median': ink,
            'n_tiles': len(medians), 'mask_delta': delta}


def gamma_from_background(background, target):
    if not 0 < target < 1:
        raise ValueError('target must be normalized to (0,1)')
    raw = float(np.log(target) / np.log(np.clip(background / 255., 1e-6, 1-1e-6)))
    return float(np.clip(raw, .25, 1.)), raw


def clip_from_noise(sigma, clip_max, knee):
    if knee <= 0 or not 1 <= clip_max <= 4 or sigma < 0:
        raise ValueError('invalid noise-to-clip parameters')
    return float(np.clip(clip_max / (1 + (sigma / knee)**2), 1., clip_max))


def adaptive_gamma(rgb, target):
    g = to_gray(rgb)
    info = background_stats(g)
    if info['background'] is None:
        return g, {**info, 'applied': False, 'fallback': info['reason']}
    value, raw = gamma_from_background(info['background'], target)
    return gamma(rgb, value), {**info, 'gamma': value, 'gamma_raw': raw,
                               'bound_hit': raw < .25 or raw > 1, 'applied': True}


def adaptive_clahe(rgb, clip_max, knee, tile_grid=(8, 8)):
    from .noise import estimate_noise
    g = to_gray(rgb)
    stats = background_stats(g)
    if stats['background'] is None:
        return g, {**stats, 'applied': False, 'fallback': stats['reason']}
    noise = estimate_noise(g)
    if noise['sigma'] is None:
        return g, {**stats, 'applied': False, 'fallback': noise['reason']}
    value = clip_from_noise(noise['sigma'], clip_max, knee)
    return clahe(rgb, value, tile_grid), {**stats, 'sigma_hat': noise['sigma'],
        'clip_limit': value, 'clip_max': clip_max, 'knee': knee, 'applied': True}


def l1_system(rgb, policy, operator, fixed_params, adaptive_params, gate_background, gate_gap):
    """Matched operator; Gated and Adaptive share the exact same input gate."""
    if policy not in ('fixed', 'gated', 'adaptive') or operator not in ('gamma', 'clahe'):
        raise ValueError('unknown L1 policy or operator')
    g = to_gray(rgb)
    stats = background_stats(g)
    info = {**stats, 'policy': policy, 'operator': operator}
    if stats['background'] is None:
        return g, {**info, 'applied': False, 'fallback': stats['reason']}
    needs = stats['background'] < gate_background or stats['gap'] < gate_gap
    if policy != 'fixed' and not needs:
        return g, {**info, 'applied': False, 'gate': 'normal brightness and gap'}
    if policy == 'adaptive' and adaptive_params.get("identity", False):
        return g, {**info, "applied": False, "fallback": "adaptive candidate violates clean constraint"}
    if policy == 'adaptive':
        fn = adaptive_gamma if operator == 'gamma' else adaptive_clahe
        out, details = fn(rgb, **adaptive_params)
        return out, {**info, **details, 'gate': 'enhance'}
    fn = gamma if operator == 'gamma' else clahe
    return fn(rgb, **fixed_params), {**info, **fixed_params, 'applied': True, 'gate': 'enhance' if policy != 'fixed' else 'always'}
