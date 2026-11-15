"""Noise level of a document image, estimated on background only (shared module).

Used by B1 to set the Wiener regularization K and the unsharp amount; the same
estimate can drive noise-aware CLAHE (L1).

Estimator (worklog section 3, integration rules):
  1. Coarse text mask: Gaussian-smoothed image (sigma 2) darker than the tile
     background (90th percentile of the tile) by more than delta, dilated by
     3 px so stroke edges are excluded too.
  2. 64x64 tiles with >= 25% unmasked pixels are background tiles.
  3. Per tile: sigma = 1.4826 * median|L| / 6 on unmasked pixels, where L is
     the 3x3 filter [[1,-2,1],[-2,4,-2],[1,-2,1]] (Immerkaer 1996; white noise
     of std s gives std(L) = 6 s).
  4. sigma_hat = median over tiles; fewer than 4 tiles -> None (callers fall
     back to Untreated and log the reason).
sigma_hat is in gray levels of the shared luma image. Per-channel RGB noise s
gives luma noise of about 0.669 s.

Noise -> setting map (calibrate): on the calibration passage only, for 6 noise
levels x 10 known blurs, every K / unsharp amount on a grid is OCR'd with the
shared Tesseract setting. Per noise level the chosen value is the LEAST
aggressive one (largest K, smallest amount) whose mean CER over the blurs is
within 0.1 point of the best; log10 K and the amount are then fitted linearly
against sigma_hat. Full-image MAE and Otsu binarization error optima are kept
in the table for comparison (they disagreed by an order of magnitude, which is
why the selection uses OCR directly).

    python -m ocr253.noise calibrate --out configs/noise_map_synth_v1.json
    python -m ocr253.noise validate --out results/<dir>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Dict

import numpy as np

from .psf import convolve, gaussian_kernel, make_psf, wiener_apply, wiener_prepare

REPO_ROOT = Path(__file__).resolve().parents[1]
LUMA_NOISE_GAIN = math.sqrt(0.299 ** 2 + 0.587 ** 2 + 0.114 ** 2)  # 0.6686

ESTIMATOR_DEFAULTS = {"tile": 64, "min_bg_frac": 0.25, "min_tiles": 4, "smooth_sigma": 2.0,
                      "delta_frac": 0.10, "delta_min": 8.0, "dilate": 3}


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    """Binary dilation with a (2r+1)x(2r+1) square, separable."""
    if r <= 0:
        return mask.copy()
    p = np.pad(mask, r, mode="constant")
    acc = np.zeros_like(p)
    for d in range(-r, r + 1):
        acc |= np.roll(p, d, axis=1)
    out = np.zeros_like(acc)
    for d in range(-r, r + 1):
        out |= np.roll(acc, d, axis=0)
    return out[r:-r, r:-r]


def _laplace(g: np.ndarray) -> np.ndarray:
    L = np.full(g.shape, np.nan)
    L[1:-1, 1:-1] = (g[:-2, :-2] - 2 * g[:-2, 1:-1] + g[:-2, 2:]
                     - 2 * g[1:-1, :-2] + 4 * g[1:-1, 1:-1] - 2 * g[1:-1, 2:]
                     + g[2:, :-2] - 2 * g[2:, 1:-1] + g[2:, 2:])
    return L


def estimate_noise(gray: np.ndarray, **kw) -> Dict:
    p = {**ESTIMATOR_DEFAULTS, **kw}
    t = p["tile"]
    g = gray.astype(np.float64)
    h, w = g.shape
    ny, nx = h // t, w // t
    if ny == 0 or nx == 0:
        return {"sigma": None, "n_tiles": 0, "reason": "image smaller than one tile"}
    s = convolve(g, gaussian_kernel(p["smooth_sigma"]))
    core = s[:ny * t, :nx * t]
    tiles = core.reshape(ny, t, nx, t).transpose(0, 2, 1, 3).reshape(ny, nx, -1)
    bg = np.percentile(tiles, 90, axis=2)
    delta = max(p["delta_min"], p["delta_frac"] * float(np.percentile(s, 95) - np.percentile(s, 5)))
    text = np.zeros((h, w), bool)
    text[:ny * t, :nx * t] = core < np.repeat(np.repeat(bg, t, 0), t, 1) - delta
    text = _dilate(text, p["dilate"])
    L = np.abs(_laplace(g))
    usable = ~text & np.isfinite(L)
    sig = []
    for i in range(ny):
        for j in range(nx):
            m = usable[i * t:(i + 1) * t, j * t:(j + 1) * t]
            if m.sum() >= p["min_bg_frac"] * t * t:
                sig.append(1.4826 * float(np.median(L[i * t:(i + 1) * t, j * t:(j + 1) * t][m])) / 6.0)
    out = {"n_tiles": len(sig), "n_tiles_total": ny * nx, "delta": round(delta, 2),
           "bg_level": round(float(np.median(bg)), 2)}
    if len(sig) < p["min_tiles"]:
        out.update(sigma=None, reason=f"only {len(sig)} background tiles (< {p['min_tiles']})")
    else:
        out["sigma"] = float(np.median(sig))
    return out


# ------------------------------------------------------------ noise -> setting
def _resolve(path) -> Path:
    q = Path(path)
    return q if q.is_absolute() or q.exists() else REPO_ROOT / q


@lru_cache(maxsize=8)
def _load_cached(path_str: str) -> Dict:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def load_noise_map(path) -> Dict:
    return _load_cached(str(_resolve(path)))


def _clamp(s: float, rng) -> float:
    return min(max(s, rng[0]), rng[1])  # no extrapolation beyond the calibrated range


def psf_family(psf) -> str:
    """Blur family for the v2 noise map: none / disk / motion_h / motion_v / motion_d
    (motion angle within 22.5 deg of horizontal / vertical, otherwise diagonal)."""
    if not psf or psf.get("type") in ("none", "delta"):
        return "none"
    if psf["type"] in ("disk", "gaussian"):
        return "disk"
    a = float(psf.get("angle_deg", 0.0)) % 180.0
    if a < 22.5 or a >= 157.5:
        return "motion_h"
    if 67.5 <= a < 112.5:
        return "motion_v"
    return "motion_d"


def k_for_sigma(sigma_hat: float, nm: Dict, psf=None) -> float:
    """K = K_floor * max(1, (sigma_hat / sigma_knee)^2): Wiener NSR grows with the
    noise variance above a knee; below it a floor (other error sources) dominates.
    A v2 map has one (K_floor, sigma_knee) per blur family (see psf_family);
    form "table" interpolates log10 K over the calibrated sigma_hat levels instead."""
    f = nm["K"]
    p = f
    if "families" in f:
        p = f["families"].get(psf_family(psf), f["families"]["all"])
    s = _clamp(sigma_hat, f["sigma_hat_range"])
    if p.get("form") == "table":
        return float(10 ** np.interp(s, p["sigma_hat"], np.log10(p["K_best"])))
    return float(p["K_floor"] * max(1.0, (s / p["sigma_knee"]) ** 2))


def amount_for_sigma(sigma_hat: float, nm: Dict) -> float:
    """Piecewise-linear interpolation of the calibrated (sigma_hat, amount) table."""
    if "unsharp_amount" not in nm:
        raise ValueError("this noise map has no unsharp mapping (v2 maps calibrate K only)")
    f = nm["unsharp_amount"]
    s = _clamp(sigma_hat, f["sigma_hat_range"])
    return float(np.interp(s, f["sigma_hat"], f["amount"]))


# ---------------------------------------------------------- image-domain proxies
def otsu_threshold(img: np.ndarray) -> float:
    """Global Otsu threshold of an image in [0, 255] (256 bins)."""
    hist = np.bincount(np.clip(np.rint(img), 0, 255).astype(np.int64).ravel(), minlength=256)
    p = hist / hist.sum()
    w0 = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mu[-1] * w0 - mu) ** 2 / (w0 * (1 - w0))
    return float(np.nanargmax(between))


def binarization_error(img: np.ndarray, clean_ink: np.ndarray) -> float:
    """Fraction of pixels whose Otsu ink/paper label differs from the clean page."""
    return float(np.mean((img <= otsu_threshold(img)) != clean_ink))


# ---------------------------------------------------------------- calibration
CALIB_NOISE = (1, 2, 4, 6, 8, 12)
CALIB_BLURS = ([{"type": "disk", "radius": r} for r in (2, 3, 4, 5, 6)]
               + [{"type": "motion", "length": L, "angle_deg": a}
                  for L, a in ((9, 0), (15, 45), (15, 90), (21, 135), (21, 30))])
K_GRID = [round(10 ** e, 7) for e in np.arange(-4.5, -0.49, 0.5)]
AMOUNT_GRID = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
CER_TOLERANCE = 0.001  # "as good as the best" = mean CER within 0.1 point of the minimum


def _clean_gray(cov):
    from .prep import to_gray
    from .synth import INK_RGB, PAPER_RGB
    rgb = np.stack([np.clip(np.rint(p + (i - p) * cov), 0, 255).astype(np.uint8)
                    for p, i in zip(PAPER_RGB, INK_RGB)], axis=-1)
    return to_gray(rgb).astype(np.float64)


def _capture_gray(cov, spec, sigma, seed):
    from .prep import to_gray
    from .synth import capture_rgb
    return to_gray(capture_rgb(cov, spec, sigma, np.random.default_rng(seed))).astype(np.float64)


def calibrate(args) -> None:
    from PIL import Image
    from .metrics import score
    from .ocr import load_ocr_config, run_tesseract, tesseract_info
    from .prep import to_uint8
    from .synth import PASSAGE_CALIB, render_page

    ocr_cfg = load_ocr_config(args.ocr_config)
    tess = tesseract_info(ocr_cfg)
    lines, cov, font_path = render_page(PASSAGE_CALIB, args.font, args.font_size)
    reference = "\n".join(lines)
    clean = _clean_gray(cov)
    clean_ink = clean <= 0.5 * (clean.max() + clean.min())
    t0 = time.perf_counter()
    rows = []
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(args.workers) as pool:
        for a, sigma in enumerate(CALIB_NOISE):
            for b, spec in enumerate(CALIB_BLURS):
                gray = _capture_gray(cov, spec, sigma, args.seed + 100 * a + b)
                rec = {"noise_sigma_rgb": sigma, "psf": spec,
                       "sigma_hat": estimate_noise(gray)["sigma"], "K": {}, "amount": {}}
                prep = wiener_prepare(gray / 255.0, make_psf(spec))
                blurred = convolve(gray, gaussian_kernel(2.0))
                jobs = []
                for kind, grid in (("K", K_GRID), ("amount", AMOUNT_GRID)):
                    for i, v in enumerate(grid):
                        img = (np.clip(wiener_apply(prep, v) * 255.0, 0, 255) if kind == "K"
                               else np.clip(gray + v * (gray - blurred), 0, 255))
                        path = Path(tmp) / f"{kind}{i}.png"
                        Image.fromarray(to_uint8(img)).save(path, compress_level=1)
                        rec[kind][v] = {"ber": binarization_error(img, clean_ink),
                                        "mae": float(np.abs(img - clean).mean())}
                        jobs.append((kind, v, path))
                for (kind, v, _), (text, _, _) in zip(
                        jobs, pool.map(lambda j: run_tesseract(j[2], ocr_cfg), jobs)):
                    rec[kind][v]["cer"] = score(reference, text)["cer"]
                rows.append(rec)
            done = [r for r in rows if r["noise_sigma_rgb"] == sigma]
            print(f"sigma_rgb={sigma}: sigma_hat median {np.median([r['sigma_hat'] for r in done]):.3f}"
                  f"  ({time.perf_counter() - t0:.0f} s)", flush=True)

    def pick(rs, kind, grid, metric, least_aggressive):
        mean = [float(np.mean([r[kind][v][metric] for r in rs])) for v in grid]
        ok = [v for v, m in zip(grid, mean) if m <= min(mean) + (CER_TOLERANCE if metric == "cer" else 0)]
        return (max(ok) if least_aggressive == "max" else min(ok)), mean

    table = []
    for sigma in CALIB_NOISE:
        rs = [r for r in rows if r["noise_sigma_rgb"] == sigma]
        disk = [r for r in rs if r["psf"]["type"] == "disk"]  # unsharp is a defocus remedy
        k_best, k_cer = pick(rs, "K", K_GRID, "cer", "max")
        a_best, a_cer = pick(disk, "amount", AMOUNT_GRID, "cer", "min")
        table.append({
            "noise_sigma_rgb": sigma,
            "sigma_hat_median": round(float(np.median([r["sigma_hat"] for r in rs])), 4),
            "K_best": k_best, "mean_cer_by_K": [round(x, 5) for x in k_cer],
            "K_best_by_ber": pick(rs, "K", K_GRID, "ber", "max")[0],
            "K_best_by_mae": pick(rs, "K", K_GRID, "mae", "max")[0],
            "amount_best": a_best, "mean_cer_by_amount_defocus": [round(x, 5) for x in a_cer],
            "amount_best_all_blurs": pick(rs, "amount", AMOUNT_GRID, "cer", "min")[0],
            "amount_best_by_ber": pick(disk, "amount", AMOUNT_GRID, "ber", "min")[0],
            "amount_best_by_mae": pick(disk, "amount", AMOUNT_GRID, "mae", "min")[0],
            "per_blur": [{"psf": r["psf"], "sigma_hat": round(r["sigma_hat"], 4),
                          "cer_by_K": [round(r["K"][v]["cer"], 5) for v in K_GRID],
                          "cer_by_amount": [round(r["amount"][v]["cer"], 5) for v in AMOUNT_GRID]}
                         for r in rs],
        })
    sh = [t["sigma_hat_median"] for t in table]
    rng = [round(min(sh), 4), round(max(sh), 4)]
    k_floor = min(t["K_best"] for t in table)
    knees = [t["sigma_hat_median"] * math.sqrt(k_floor / t["K_best"]) for t in table
             if t["K_best"] > k_floor]
    sigma_knee = float(np.exp(np.mean(np.log(knees)))) if knees else rng[1]
    nm = {
        "description": "Noise level -> Wiener K and unsharp amount, selected by OCR CER on the "
                       "calibration passage only (synth.PASSAGE_CALIB) with the true PSF; least "
                       "aggressive value within 0.1 CER point of the best mean CER over 10 blurs.",
        "calibration": {"passage": "synth.PASSAGE_CALIB", "font_path": str(font_path),
                        "font_size": args.font_size, "noise_sigma_rgb": list(CALIB_NOISE),
                        "blurs": CALIB_BLURS, "seed_base": args.seed, "K_grid": K_GRID,
                        "amount_grid": AMOUNT_GRID, "unsharp_sigma": 2.0,
                        "cer_tolerance": CER_TOLERANCE, "tesseract": tess["version_line"],
                        "eng_sha256": tess["model"].get("sha256"),
                        "ocr_config": {k: v for k, v in ocr_cfg.items() if k != "_path"}},
        "noise_estimator": ESTIMATOR_DEFAULTS,
        "K": {"form": "K = K_floor * max(1, (sigma_hat / sigma_knee)^2)", "K_floor": k_floor,
              "sigma_knee": round(sigma_knee, 4), "sigma_hat_range": rng},
        "unsharp_amount": {"form": "piecewise-linear in sigma_hat (defocus blurs only)",
                           "sigma_hat": sh, "amount": [t["amount_best"] for t in table],
                           "sigma_hat_range": rng},
        "table": table,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(nm, indent=1), encoding="utf-8")
    print(f"\n{'sigma':>5} {'s_hat':>6} | {'K_cer':>7} {'K_rule':>7} {'K_ber':>7} {'K_mae':>7} | "
          f"{'A_cer':>5} {'A_all':>5} {'A_ber':>5} {'A_mae':>5} | mean CER by K ; by amount (defocus)")
    for tr in table:
        print(f"{tr['noise_sigma_rgb']:>5} {tr['sigma_hat_median']:>6.3f} | {tr['K_best']:>7.4f} "
              f"{k_for_sigma(tr['sigma_hat_median'], nm):>7.4f} {tr['K_best_by_ber']:>7.4f} "
              f"{tr['K_best_by_mae']:>7.4f} | {tr['amount_best']:>5} {tr['amount_best_all_blurs']:>5} "
              f"{tr['amount_best_by_ber']:>5} {tr['amount_best_by_mae']:>5} | "
              f"{tr['mean_cer_by_K']} ; {tr['mean_cer_by_amount_defocus']}")
    print(f"K grid {[float(k) for k in K_GRID]}\namount grid {AMOUNT_GRID}")
    print(f"K rule: K_floor={k_floor}, sigma_knee={sigma_knee:.3f}; amount table "
          f"{list(zip(sh, [t['amount_best'] for t in table]))}")
    print(f"wrote {out} ({time.perf_counter() - t0:.0f} s)")


# ------------------------------------------------- K calibration v2 (families)
K2_NOISE = (2, 6, 8, 10, 12)
K2_BLURS = ([{"type": "disk", "radius": r} for r in (2, 3, 4, 5, 6)]
            + [{"type": "motion", "length": L, "angle_deg": a}
               for L in (9, 15, 21) for a in (0, 45, 90, 135)])
K2_GRID = [round(10 ** e, 6) for e in np.arange(-3.0, -0.49, 0.25)]  # 0.001 .. 0.316
K2_FAMILIES = ("all", "disk", "motion_h", "motion_v", "motion_d")


def calibrate_k(args) -> None:
    """Noise -> K per blur family, by OCR CER on two calibration passages."""
    from PIL import Image
    from .metrics import score
    from .ocr import load_ocr_config, run_tesseract, tesseract_info
    from .prep import to_uint8
    from .synth import PASSAGE_CALIB, PASSAGE_CALIB2, render_page

    passages = {"calib": PASSAGE_CALIB, "calib2": PASSAGE_CALIB2}
    ocr_cfg = load_ocr_config(args.ocr_config)
    tess = tesseract_info(ocr_cfg)
    t0 = time.perf_counter()
    rows = []
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(args.workers) as pool:
        for pi, pname in enumerate(args.pages):
            lines, cov, font_path = render_page(passages[pname], args.font, args.font_size)
            reference = "\n".join(lines)
            for a, sigma in enumerate(K2_NOISE):
                for b, spec in enumerate(K2_BLURS):
                    gray = _capture_gray(cov, spec, sigma, args.seed + 1000 * pi + 100 * a + b)
                    prep = wiener_prepare(gray / 255.0, make_psf(spec))
                    paths = []
                    for i, K in enumerate(K2_GRID):
                        path = Path(tmp) / f"K{i}.png"
                        Image.fromarray(to_uint8(np.clip(wiener_apply(prep, K) * 255.0, 0, 255))).save(
                            path, compress_level=1)
                        paths.append(path)
                    texts = list(pool.map(lambda pth: run_tesseract(pth, ocr_cfg)[0], paths))
                    rows.append({"page": pname, "noise_sigma_rgb": sigma, "psf": spec,
                                 "family": psf_family(spec),
                                 "sigma_hat": round(estimate_noise(gray)["sigma"], 4),
                                 "cer_by_K": [round(score(reference, t)["cer"], 5) for t in texts]})
                print(f"{pname} sigma_rgb={sigma} done ({time.perf_counter() - t0:.0f} s)", flush=True)

    families, sh_all = {}, []
    for fam in K2_FAMILIES:
        levels = []
        for sigma in K2_NOISE:
            rs = [r for r in rows if r["noise_sigma_rgb"] == sigma and (fam == "all" or r["family"] == fam)]
            mean = np.mean([r["cer_by_K"] for r in rs], axis=0)
            ok = [K for K, m in zip(K2_GRID, mean) if m <= mean.min() + CER_TOLERANCE]
            s_hat = float(np.median([r["sigma_hat"] for r in rs]))
            levels.append({"noise_sigma_rgb": sigma, "sigma_hat": round(s_hat, 4), "n_cases": len(rs),
                           "K_best": max(ok), "mean_cer_by_K": [round(float(x), 5) for x in mean]})
            if fam == "all":
                sh_all.append(s_hat)
        floor = min(lv["K_best"] for lv in levels)
        knees = [lv["sigma_hat"] * math.sqrt(floor / lv["K_best"]) for lv in levels if lv["K_best"] > floor]
        families[fam] = {
            "form": args.k_form, "K_floor": floor,
            "sigma_knee": round(float(np.exp(np.mean(np.log(knees)))) if knees else max(sh_all or [99.0]), 4),
            "sigma_hat": [lv["sigma_hat"] for lv in levels], "K_best": [lv["K_best"] for lv in levels],
            "levels": levels,
        }
    rng = [round(min(sh_all), 4), round(max(sh_all), 4)]
    nm = {
        "version": 2,
        "description": "Noise level -> Wiener K per blur family (psf_family), selected by OCR CER "
                       "on two calibration passages (synth.PASSAGE_CALIB, PASSAGE_CALIB2) with the "
                       "true PSF; least aggressive K within 0.1 CER point of the best mean CER. "
                       "No unsharp mapping (v1 showed no reliable trend).",
        "calibration": {"pages": list(args.pages), "noise_sigma_rgb": list(K2_NOISE), "blurs": K2_BLURS,
                        "K_grid": K2_GRID, "seed_base": args.seed, "cer_tolerance": CER_TOLERANCE,
                        "font_size": args.font_size, "tesseract": tess["version_line"],
                        "eng_sha256": tess["model"].get("sha256"),
                        "ocr_config": {k: v for k, v in ocr_cfg.items() if k != "_path"}},
        "noise_estimator": ESTIMATOR_DEFAULTS,
        "K": {"form": f"per-family {args.k_form}: K_floor * max(1, (sigma_hat/sigma_knee)^2)"
                      if args.k_form == "knee" else "per-family table: log10 K interpolated over sigma_hat",
              "families": families, "sigma_hat_range": rng},
        "cases": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(nm, indent=1), encoding="utf-8")
    print(f"\nK grid {K2_GRID}")
    for fam in K2_FAMILIES:
        f = families[fam]
        print(f"{fam:9s} K_best by sigma_rgb {dict(zip(K2_NOISE, f['K_best']))} "
              f"floor {f['K_floor']} knee {f['sigma_knee']}")
        for lv in f["levels"]:
            print(f"    sigma_rgb={lv['noise_sigma_rgb']:>2} n={lv['n_cases']:>2} mean CER by K {lv['mean_cer_by_K']}")
    print(f"wrote {out} ({time.perf_counter() - t0:.0f} s)")


# ----------------------------------------------------------------- validation
def validate(args) -> None:
    """Estimator accuracy on the evaluation page (not used for fitting)."""
    from .synth import PASSAGE, render_page
    _, cov, _ = render_page(PASSAGE, args.font, args.font_size)
    blurs = [None, {"type": "disk", "radius": 3}, {"type": "disk", "radius": 5},
             {"type": "motion", "length": 15, "angle_deg": 0},
             {"type": "motion", "length": 15, "angle_deg": 45}]
    rows = []
    for a, sigma in enumerate(CALIB_NOISE):
        for b, spec in enumerate(blurs):
            gray = _capture_gray(cov, spec, sigma, args.seed + 100 * a + b)
            t0 = time.perf_counter()
            est = estimate_noise(gray)
            ms = (time.perf_counter() - t0) * 1000.0
            true_luma = sigma * LUMA_NOISE_GAIN
            rows.append({"noise_sigma_rgb": sigma, "true_luma_sigma": round(true_luma, 4),
                         "psf": json.dumps(spec, sort_keys=True) if spec else "none",
                         "sigma_hat": round(est["sigma"], 4) if est["sigma"] else "",
                         "rel_error": round(est["sigma"] / true_luma - 1, 4) if est["sigma"] else "",
                         "n_tiles": est["n_tiles"], "estimate_ms": round(ms, 1)})
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "noise_estimation.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    errs = [abs(r["rel_error"]) for r in rows if r["rel_error"] != ""]
    print(f"{len(rows)} cases; |relative error| median {np.median(errs):.3f}, max {max(errs):.3f}; "
          f"tiles min {min(r['n_tiles'] for r in rows)}; "
          f"time median {np.median([r['estimate_ms'] for r in rows]):.0f} ms")
    for r in rows:
        print(f"  sigma_rgb={r['noise_sigma_rgb']:>2} true={r['true_luma_sigma']:.3f} "
              f"hat={r['sigma_hat']} rel={r['rel_error']} tiles={r['n_tiles']} {r['psf']}")
    print(f"wrote {out}/noise_estimation.csv")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Background noise estimation: calibrate / validate.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--out", default="configs/noise_map_synth_v1.json")
    c.add_argument("--seed", type=int, default=2000)
    c.add_argument("--font", default=None)
    c.add_argument("--font-size", type=int, default=48)
    c.add_argument("--ocr-config", default=None)
    c.add_argument("--workers", type=int, default=6)
    k = sub.add_parser("calibrate-k", help="v2: K per blur family, two calibration passages")
    k.add_argument("--out", default="configs/noise_map_synth_v2.json")
    k.add_argument("--pages", nargs="+", default=["calib", "calib2"])
    k.add_argument("--k-form", choices=["knee", "table"], default="knee")
    k.add_argument("--seed", type=int, default=3000)
    k.add_argument("--font", default=None)
    k.add_argument("--font-size", type=int, default=48)
    k.add_argument("--ocr-config", default=None)
    k.add_argument("--workers", type=int, default=6)
    v = sub.add_parser("validate")
    v.add_argument("--out", required=True)
    v.add_argument("--seed", type=int, default=6000)
    v.add_argument("--font", default=None)
    v.add_argument("--font-size", type=int, default=48)
    args = ap.parse_args(argv)
    {"calibrate": calibrate, "calibrate-k": calibrate_k, "validate": validate}[args.cmd](args)


if __name__ == "__main__":
    main()
