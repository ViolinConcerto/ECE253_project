"""PSF estimation from text-edge widths (B1, adaptive step).

Idea (worklog section 3, blur branch): measure the 10-90% rise distance of
text edges in four orientation buckets. Defocus widens all buckets about
equally; linear motion mainly widens edges whose gradient lies along the
motion direction. A lookup table (LUT) of 4-bucket width signatures is built
by blurring a separate calibration page with known disk / line PSFs; an image
is assigned the PSF of the nearest LUT entry (Euclidean distance on log
widths). The "none" entry means "no deblurring needed".

Angles use the display convention of psf.motion_psf: degrees counter-clockwise
from +x with y pointing up, modulo 180.

    python -m ocr253.edgepsf build-lut --out configs/psf_lut_synth_v1.json
    python -m ocr253.edgepsf validate --lut configs/psf_lut_synth_v1.json --out results/<dir>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import numpy as np

from .psf import convolve, gaussian_kernel, make_psf, wiener_deconvolve

REPO_ROOT = Path(__file__).resolve().parents[1]
BUCKETS_DEG = (0, 45, 90, 135)
# (dy, dx) image-coordinate step along each display-angle bucket
_STEP = {0: (0, 1), 1: (-1, 1), 2: (-1, 0), 3: (-1, -1)}

MEASURE_DEFAULTS = {
    "smooth_sigma": 1.0,
    "half_window": 20.0,
    "step": 0.5,
    "min_contrast": 15.0,
    "tol": 1.0,
    "max_per_bucket": 3000,
    "seed": 0,
}


def _shift(a: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """out[y, x] = a[y + dy, x + dx] with edge replication."""
    p = np.pad(a, 1, mode="edge")
    h, w = a.shape
    return p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]


def _bilinear(img: np.ndarray, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
    h, w = img.shape
    xs = np.clip(xs, 0, w - 1.001)
    ys = np.clip(ys, 0, h - 1.001)
    x0 = np.floor(xs).astype(int)
    y0 = np.floor(ys).astype(int)
    fx, fy = xs - x0, ys - y0
    return ((1 - fy) * ((1 - fx) * img[y0, x0] + fx * img[y0, x0 + 1])
            + fy * ((1 - fx) * img[y0 + 1, x0] + fx * img[y0 + 1, x0 + 1]))


def measure_edge_widths(gray: np.ndarray, **kw) -> Dict:
    """Median 10-90% edge rise distance (px) per orientation bucket."""
    p = {**MEASURE_DEFAULTS, **kw}
    g = convolve(gray.astype(np.float64), gaussian_kernel(p["smooth_sigma"]))
    gy, gx = np.gradient(g)
    mag = np.hypot(gx, gy)
    ang = np.mod(np.degrees(np.arctan2(-gy, gx)), 180.0)  # display convention
    bucket = np.rint(ang / 45.0).astype(int) % 4
    thr = max(0.25 * float(np.percentile(mag, 99.5)), 3.0 * float(np.median(mag)))

    margin = int(p["half_window"]) + 2
    inner = np.zeros(mag.shape, bool)
    inner[margin:-margin, margin:-margin] = True
    rng = np.random.default_rng(p["seed"])
    s = np.arange(-p["half_window"], p["half_window"] + p["step"] / 2, p["step"])
    c = int(np.argmin(np.abs(s)))
    idx = np.arange(len(s))

    widths, counts = [], []
    for b in range(4):
        dy, dx = _STEP[b]
        keep = (inner & (bucket == b) & (mag >= thr)
                & (mag >= _shift(mag, dy, dx)) & (mag >= _shift(mag, -dy, -dx)))
        ys, xs = np.nonzero(keep)
        if len(ys) > p["max_per_bucket"]:
            pick = np.sort(rng.choice(len(ys), p["max_per_bucket"], replace=False))
            ys, xs = ys[pick], xs[pick]
        if len(ys) == 0:
            widths.append(float("nan"))
            counts.append(0)
            continue
        ux = gx[ys, xs] / mag[ys, xs]
        uy = gy[ys, xs] / mag[ys, xs]
        P = _bilinear(g, ys[:, None] + s[None, :] * uy[:, None], xs[:, None] + s[None, :] * ux[:, None])

        # walk outwards from the edge while the profile stays monotone (within tol)
        n = len(ys)
        left = np.full(n, c)
        alive = np.ones(n, bool)
        for i in range(c, 0, -1):
            alive &= P[:, i - 1] <= P[:, i] + p["tol"]
            left = np.where(alive, i - 1, left)
        right = np.full(n, c)
        alive = np.ones(n, bool)
        for i in range(c, len(s) - 1):
            alive &= P[:, i + 1] >= P[:, i] - p["tol"]
            right = np.where(alive, i + 1, right)

        mL = (idx[None, :] >= left[:, None]) & (idx[None, :] <= c)
        mR = (idx[None, :] >= c) & (idx[None, :] <= right[:, None])
        pos_lo = np.argmin(np.where(mL, P, np.inf), axis=1)
        pos_hi = np.argmax(np.where(mR, P, -np.inf), axis=1)
        lo = P[np.arange(n), pos_lo]
        hi = P[np.arange(n), pos_hi]
        contrast = hi - lo
        seg = (idx[None, :] >= pos_lo[:, None]) & (idx[None, :] <= pos_hi[:, None])

        def crossing(frac):
            t = lo + frac * contrast
            hit = seg & (P >= t[:, None])
            j = np.argmax(hit, axis=1)
            jm = np.maximum(j - 1, 0)
            p0, p1 = P[np.arange(n), jm], P[np.arange(n), j]
            with np.errstate(divide="ignore", invalid="ignore"):
                frac_step = np.where((j > pos_lo) & (p1 > p0), (t - p0) / (p1 - p0), 1.0)
            return s[jm] + frac_step * p["step"], hit.any(axis=1)

        x10, ok10 = crossing(0.1)
        x90, ok90 = crossing(0.9)
        w = x90 - x10
        valid = ok10 & ok90 & (contrast >= p["min_contrast"]) & np.isfinite(w) & (w > 0)
        widths.append(float(np.median(w[valid])) if valid.any() else float("nan"))
        counts.append(int(valid.sum()))
    return {"widths": widths, "counts": counts, "buckets_deg": list(BUCKETS_DEG),
            "threshold": thr}


# ---------------------------------------------------------------- lookup table
def lut_candidates(angle_step: int = 15) -> List[Dict]:
    """v1 used angle_step=45 (the 4 buckets only); off-grid angles such as 30 deg
    then snapped to 45 deg with a too-short length and Wiener made things worse."""
    cands = [{"type": "none"}]
    cands += [{"type": "disk", "radius": r} for r in (1, 2, 3, 4, 5, 6, 7, 8)]
    cands += [{"type": "motion", "length": L, "angle_deg": a}
              for L in (5, 7, 9, 11, 13, 15, 17, 19, 21, 25) for a in range(0, 180, angle_step)]
    return cands


def _resolve(path) -> Path:
    p = Path(path)
    return p if p.is_absolute() or p.exists() else REPO_ROOT / p


@lru_cache(maxsize=8)
def _load_lut_cached(path_str: str) -> Dict:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def load_lut(path) -> Dict:
    return _load_lut_cached(str(_resolve(path)))


def match_signature(widths: List[float], lut: Dict, min_count: int = 30, counts=None) -> Dict:
    """Nearest LUT entry by Euclidean distance on log widths (buckets with data)."""
    w = np.asarray(widths, dtype=np.float64)
    use = np.isfinite(w)
    if counts is not None:
        use &= np.asarray(counts) >= min_count
    if not use.any():
        return {"psf": {"type": "none"}, "distance": float("nan"), "fallback": "no edges"}
    best, best_d = None, math.inf
    for e in lut["entries"]:
        lw = np.asarray(e["widths"], dtype=np.float64)
        m = use & np.isfinite(lw)
        d = float(np.sqrt(np.mean((np.log(w[m]) - np.log(lw[m])) ** 2)))
        if d < best_d:
            best, best_d = e, d
    return {"psf": best["psf"], "distance": best_d}


def estimate_psf(gray: np.ndarray, lut: Dict) -> Dict:
    meas = measure_edge_widths(gray, **lut.get("measure_params", {}))
    out = match_signature(meas["widths"], lut, counts=meas["counts"])
    out["widths"] = [round(x, 3) if np.isfinite(x) else None for x in meas["widths"]]
    out["counts"] = meas["counts"]
    return out


def _gray_capture(cov, spec, sigma, seed):
    from .prep import to_gray
    from .synth import capture_rgb
    return to_gray(capture_rgb(cov, spec, sigma, np.random.default_rng(seed)))


def build_lut(args) -> None:
    from .synth import PASSAGE_CALIB, render_page
    _, cov, font_path = render_page(PASSAGE_CALIB, args.font, args.font_size)
    entries = []
    t0 = time.perf_counter()
    for i, spec in enumerate(lut_candidates(args.angle_step)):
        gray = _gray_capture(cov, None if spec["type"] == "none" else spec, args.noise, args.seed + i)
        m = measure_edge_widths(gray)
        entries.append({"psf": spec, "widths": [round(x, 4) for x in m["widths"]],
                        "counts": m["counts"]})
        print(f"{json.dumps(spec):58s} widths {np.round(m['widths'], 2)} counts {m['counts']}")
    lut = {
        "description": "Edge-width (10-90%) signature -> PSF lookup table. Calibration page uses "
                       "synth.PASSAGE_CALIB (not the evaluation passage).",
        "calibration": {"passage": "synth.PASSAGE_CALIB", "font_path": str(font_path),
                        "font_size": args.font_size, "noise_sigma": args.noise,
                        "seed_base": args.seed, "model": "synth.capture_rgb -> prep.to_gray",
                        "motion_angle_step_deg": args.angle_step},
        "measure_params": MEASURE_DEFAULTS,
        "buckets_deg": list(BUCKETS_DEG),
        "entries": entries,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(lut, indent=1), encoding="utf-8")
    print(f"wrote {out} ({len(entries)} entries, {time.perf_counter() - t0:.0f} s)")


# ------------------------------------------------------------------ validation
# Evaluation-page grid. Sizes 4.5 and angles 10/70/160 deg are off the 15-deg LUT grid.
VALIDATION_GRID = (
    [None]
    + [{"type": "disk", "radius": r} for r in (2, 3, 4.5, 6)]
    + [{"type": "motion", "length": L, "angle_deg": a}
       for L in (9, 15, 21) for a in (0, 10, 30, 45, 70, 90, 135, 160)]
)


def _size(spec):
    if not spec or spec["type"] == "none":
        return 0.0
    return float(spec["radius"] if spec["type"] == "disk" else spec["length"])


def _angle_err(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def validate(args) -> None:
    from .prep import load_rgb, to_gray
    from .synth import PASSAGE, render_page
    lut = load_lut(args.lut)
    _, cov, _ = render_page(PASSAGE, args.font, args.font_size)
    gt = to_gray(load_rgb(_resolve(args.groundtruth))).astype(np.float64) if args.groundtruth else None
    rows = []
    for ni, sigma in enumerate(args.noise):
        for gi, spec in enumerate(VALIDATION_GRID):
            seed = args.seed + 100 * ni + gi
            gray = _gray_capture(cov, spec, sigma, seed)
            t0 = time.perf_counter()
            est = estimate_psf(gray, lut)
            est_ms = (time.perf_counter() - t0) * 1000.0
            e = est["psf"]
            true_type = spec["type"] if spec else "none"
            rec = {
                "true_psf": json.dumps(spec, sort_keys=True) if spec else "none",
                "noise_sigma": sigma, "seed": seed,
                "est_psf": json.dumps(e, sort_keys=True),
                "type_ok": int(e["type"] == true_type),
                "size_true": _size(spec), "size_est": _size(e),
                "angle_err_deg": (round(_angle_err(spec["angle_deg"], e["angle_deg"]), 1)
                                  if true_type == "motion" and e["type"] == "motion" else ""),
                "lut_distance": round(est["distance"], 4),
                "widths": json.dumps(est["widths"]), "estimate_ms": round(est_ms, 1),
            }
            if gt is not None:
                def mae(img):
                    return round(float(np.abs(np.clip(img, 0, 255) - gt).mean()), 3)
                rec["mae_untreated"] = mae(gray)
                rec["mae_wiener_est"] = mae(gray if e["type"] == "none" else
                                            wiener_deconvolve(gray / 255, make_psf(e), args.K) * 255)
                rec["mae_wiener_true"] = (mae(wiener_deconvolve(gray / 255, make_psf(spec), args.K) * 255)
                                          if spec else rec["mae_untreated"])
                if args.noise_map:
                    from .noise import estimate_noise, k_for_sigma, load_noise_map
                    s_hat = estimate_noise(gray)["sigma"]
                    k_auto = k_for_sigma(s_hat, load_noise_map(args.noise_map))
                    rec["sigma_hat"] = round(s_hat, 4)
                    rec["K_auto"] = round(k_auto, 5)
                    rec["mae_wiener_est_auto"] = mae(gray if e["type"] == "none" else
                                                     wiener_deconvolve(gray / 255, make_psf(e), k_auto) * 255)
                    rec["mae_wiener_true_auto"] = (mae(wiener_deconvolve(gray / 255, make_psf(spec), k_auto) * 255)
                                                   if spec else rec["mae_untreated"])
            rows.append(rec)
            print(f"sigma={sigma} true={rec['true_psf']:52s} est={rec['est_psf']:52s} ok={rec['type_ok']}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "psf_estimation.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {out}/psf_estimation.csv ({len(rows)} cases)")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Edge-width PSF estimation: LUT build / validation.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-lut")
    b.add_argument("--out", default="configs/psf_lut_synth_v2.json")
    b.add_argument("--angle-step", type=int, default=15, help="motion angle grid (v1 used 45)")
    b.add_argument("--noise", type=float, default=2.0)
    b.add_argument("--seed", type=int, default=1000)
    b.add_argument("--font", default=None)
    b.add_argument("--font-size", type=int, default=48)
    v = sub.add_parser("validate")
    v.add_argument("--lut", default="configs/psf_lut_synth_v2.json")
    v.add_argument("--out", required=True)
    v.add_argument("--noise", type=float, nargs="+", default=[2.0, 6.0])
    v.add_argument("--seed", type=int, default=5000)
    v.add_argument("--K", type=float, default=0.01)
    v.add_argument("--noise-map", default=None,
                   help="also report Wiener with K from this noise map (e.g. configs/noise_map_synth_v1.json)")
    v.add_argument("--groundtruth", default="data/synthetic/pilot_v1/syn_p001_groundtruth.png")
    v.add_argument("--font", default=None)
    v.add_argument("--font-size", type=int, default=48)
    args = ap.parse_args(argv)
    build_lut(args) if args.cmd == "build-lut" else validate(args)


if __name__ == "__main__":
    main()
