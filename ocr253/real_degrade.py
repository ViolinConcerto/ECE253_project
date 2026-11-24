"""Real photographed base pages + synthetic degradations ("real20" data set).

Input : <input>/<N>/<N>.png + <N>.txt   (N = 1..20, real phone photos + transcripts)
Output: <out>/real_pNN/real_pNN_<condition>.png, real_pNN.txt, manifest.csv,
        generation.json, previews/, check_report.json

The original photo and transcript are never modified: C00 "normal" is a
byte-identical copy of the photo and the TXT is copied byte-identically.
Degradations re-use the operators of the existing L1 / S1 / B1 synthetic
generators (see configs/real20_conditions_v1.json for the exact list).

    python -m ocr253.real_degrade generate --out data/real20_v1
    python -m ocr253.real_degrade preview  --out data/real20_v1
    python -m ocr253.real_degrade check    --out data/real20_v1
"""

from __future__ import annotations

import argparse
import copy
import csv
import datetime as dt
import hashlib
import json
import platform
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List

import numpy as np
from PIL import Image, ImageDraw

from .prep import load_rgb, to_gray
from .psf import convolve, make_psf
from .textscale import estimate_xheight

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "real20_conditions_v1.json"
DEFAULT_INPUT = REPO_ROOT / "ECE253_20_image_transcripts_png"
S1_CHANNEL_WEIGHTS = np.array([1.0, 0.95, 0.87])

MANIFEST_FIELDS = [
    "image_id", "page_id", "source_id", "original_id", "condition_id", "condition", "origin",
    "is_original", "source", "split", "image_path", "transcript_path",
    "input_image_path", "input_transcript_path", "crop", "psf", "shadow", "ops",
    "seed", "geometry_seed", "text_scale", "xheight_px", "width", "height",
    "mean_gray", "p05_gray", "p95_gray", "clip_low_frac", "clip_high_frac", "image_sha256",
]


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def derive_seed(master: int, source_id: str, condition_id: str, purpose: str) -> int:
    """Stable seed from IDs only (independent of file order / parallelism)."""
    h = hashlib.sha256(f"{master}|{source_id}|{condition_id}|{purpose}".encode()).hexdigest()
    return int(h[:16], 16) % (2 ** 63)


def _rel(path) -> str:
    p = Path(path).resolve()
    try:
        return str(p.relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def discover_sources(input_dir: Path) -> List[Dict]:
    out = []
    for d in input_dir.iterdir():
        if d.is_dir() and d.name.isdigit():
            png, txt = d / f"{d.name}.png", d / f"{d.name}.txt"
            if not png.exists() or not txt.exists():
                raise FileNotFoundError(f"missing {png.name} or {txt.name} in {d}")
            out.append({"original_id": d.name, "source_id": f"real_p{int(d.name):02d}",
                        "png": png, "txt": txt})
    return sorted(out, key=lambda s: int(s["original_id"]))


# ------------------------------------------------------------------ geometry
def l1_geometry(seed: int, h: int, w: int):
    rng = np.random.default_rng(seed)
    cx = float(rng.uniform(0.35, 0.65))
    xx = np.arange(w)[None, :].repeat(h, axis=0)
    shape = 1.0 / (1.0 + np.exp((xx / (w - 1) - cx) / 0.08))
    return shape, {"family": "l1", "cx": cx, "width": 0.08, "formula": "1/(1+exp((x-cx)/0.08))"}


def s1_geometry(seed: int, h: int, w: int):
    rng = np.random.default_rng(seed)
    cx, cy = (float(v) for v in rng.uniform(0.35, 0.65, 2))
    angle = float(rng.uniform(-0.7, 0.7))
    yy, xx = np.mgrid[:h, :w]
    x, y = xx / (w - 1), yy / (h - 1)
    coord = (x - cx) * np.cos(angle) + (y - cy) * np.sin(angle)
    shape = np.clip(0.75 / (1 + np.exp(coord / 0.045))
                    + 0.25 * np.exp(-0.5 * (((x - 0.65) / 0.2) ** 2 + ((y - 0.45) / 0.35) ** 2)), 0, 1)
    return shape, {"family": "s1", "cx": cx, "cy": cy, "angle_rad": angle,
                   "edge_width": 0.045, "ellipse": {"center": [0.65, 0.45], "sigma": [0.2, 0.35]},
                   "channel_weights": S1_CHANNEL_WEIGHTS.tolist()}


def scaled_psf(spec: Dict, factor: float) -> Dict:
    s = dict(spec)
    if s["type"] == "disk":
        s["radius"] = round(float(s["radius"]) * factor, 4)
    elif s["type"] == "motion":
        s["length"] = round(float(s["length"]) * factor, 4)
    return s


# ------------------------------------------------------------- one condition
def apply_condition(rgb: np.ndarray, cond: Dict, src: Dict, cfg: Dict) -> (np.ndarray, Dict):
    master = cfg["master_seed"]
    factor = cfg["text_scale"]["factor"]
    h, w = rgb.shape[:2]
    seed = derive_seed(master, src["source_id"], cond["id"], "noise")
    rng = np.random.default_rng(seed)
    img = rgb.astype(np.float64)
    resolved, psf_used, shadow, geo_seed = [], None, None, None
    for op in cond["ops"]:
        kind = op["op"]
        if kind == "l1_capture":
            geo_seed = derive_seed(master, src["source_id"], "", "geometry_l1")
            shape, shadow = l1_geometry(geo_seed, h, w)
            shadow = {**shadow, "strength": op["shadow_strength"]}
            s = (img / 255.0) * op["gain"] * (1.0 - op["shadow_strength"] * shape[..., None])
            out = rng.poisson(s * op["photon_scale"]) / op["photon_scale"]
            out = out + rng.normal(0.0, op["read_sigma"] / 255.0, s.shape)
            img = out * 255.0
            resolved.append(dict(op))
        elif kind == "s1_shadow":
            geo_seed = derive_seed(master, src["source_id"], "", "geometry_s1")
            shape, shadow = s1_geometry(geo_seed, h, w)
            shadow = {**shadow, "strength": op["strength"]}
            img = img * (1.0 - op["strength"] * shape[..., None] * S1_CHANNEL_WEIGHTS)
            resolved.append(dict(op))
        elif kind == "blur":
            spec = scaled_psf(op["psf"], factor) if op.get("scale_with_text") else dict(op["psf"])
            kernel = make_psf(spec)
            img = np.stack([convolve(img[..., c], kernel) for c in range(3)], axis=-1)
            psf_used = spec
            resolved.append({"op": "blur", "psf_reference": op["psf"], "psf": spec,
                             "text_scale": factor if op.get("scale_with_text") else 1.0,
                             "kernel_size": list(kernel.shape)})
        elif kind == "gaussian_noise":
            img = img + rng.normal(0.0, op["sigma"], img.shape)
            resolved.append(dict(op))
        else:
            raise ValueError(f"unknown op {kind!r} in {cond['id']}")
    out = np.clip(np.rint(img), 0, 255).astype(np.uint8)
    return out, {"seed": seed, "geometry_seed": geo_seed, "ops": resolved,
                 "psf": psf_used, "shadow": shadow}


def _stats(u8: np.ndarray) -> Dict:
    g = to_gray(u8)
    return {"mean_gray": round(float(g.mean()), 2),
            "p05_gray": round(float(np.percentile(g, 5)), 2),
            "p95_gray": round(float(np.percentile(g, 95)), 2),
            "clip_low_frac": round(float(np.mean(u8 == 0)), 5),
            "clip_high_frac": round(float(np.mean(u8 == 255)), 5)}


def process_source(src: Dict, cfg: Dict, out_dir: str) -> List[Dict]:
    out = Path(out_dir)
    sid = src["source_id"]
    folder = out / sid
    folder.mkdir(parents=True, exist_ok=True)
    rgb = load_rgb(src["png"])
    h, w = rgb.shape[:2]
    xh = estimate_xheight(to_gray(rgb))["xheight_px"]
    txt_out = folder / f"{sid}.txt"
    shutil.copyfile(src["txt"], txt_out)
    rows = []
    for cond in cfg["conditions"]:
        image_id = f"{sid}_{cond['name']}"
        path = folder / f"{image_id}.png"
        if cond.get("is_original"):
            shutil.copyfile(src["png"], path)  # byte-identical
            u8, info = rgb, {"seed": "", "geometry_seed": "", "ops": [], "psf": None, "shadow": None}
        else:
            u8, info = apply_condition(rgb, cond, src, cfg)
            Image.fromarray(u8).save(path)
        rows.append({
            "image_id": image_id, "page_id": sid, "source_id": sid,
            "original_id": src["original_id"], "condition_id": cond["id"], "condition": cond["name"],
            "origin": cond.get("origin", ""), "is_original": int(bool(cond.get("is_original"))),
            "source": "real_base+synthetic_degradation", "split": "unassigned",
            "image_path": f"{sid}/{image_id}.png", "transcript_path": f"{sid}/{sid}.txt",
            "input_image_path": _rel(src["png"]), "input_transcript_path": _rel(src["txt"]),
            "crop": "",
            "psf": json.dumps(info["psf"], sort_keys=True) if info["psf"] else "",
            "shadow": json.dumps(info["shadow"], sort_keys=True) if info["shadow"] else "",
            "ops": json.dumps(info["ops"], sort_keys=True),
            "seed": info["seed"], "geometry_seed": info["geometry_seed"],
            "text_scale": cfg["text_scale"]["factor"], "xheight_px": xh, "width": w, "height": h,
            **_stats(u8), "image_sha256": sha256(path),
        })
    return rows


# ------------------------------------------------------------------ commands
def generate(args) -> None:
    cfg_path = Path(args.config)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out = Path(args.out)
    if (out / "manifest.csv").exists() and not args.overwrite:
        raise SystemExit(f"{out}/manifest.csv exists; choose a new --out or pass --overwrite")
    ids = [c["id"] for c in cfg["conditions"]]
    names = [c["name"] for c in cfg["conditions"]]
    if len(set(ids)) != len(ids) or len(set(names)) != len(names):
        raise SystemExit("condition ids/names must be unique")
    sources = discover_sources(Path(args.input))
    if args.only:
        keep = set(args.only.split(","))
        sources = [s for s in sources if s["source_id"] in keep]
    input_hashes = {_rel(s[k]): sha256(s[k]) for s in sources for k in ("png", "txt")}
    out.mkdir(parents=True, exist_ok=True)
    t0 = dt.datetime.now()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(process_source, sources, [cfg] * len(sources), [str(out)] * len(sources)))
    rows = [r for rs in results for r in rs]
    rows.sort(key=lambda r: (int(r["original_id"]), r["condition_id"]))
    with (out / "manifest.csv").open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS)
        wr.writeheader()
        wr.writerows(rows)
    after = {_rel(s[k]): sha256(s[k]) for s in sources for k in ("png", "txt")}
    xhs = sorted(r["xheight_px"] for r in rows if r["is_original"] and r["xheight_px"] is not None)
    import PIL
    meta = {
        "created": t0.astimezone().isoformat(timespec="seconds"),
        "argv": ["python", "-m", "ocr253.real_degrade"] + sys.argv[1:],
        "data_description": "real photographed base pages + synthetic degradations",
        "config_path": _rel(cfg_path), "config_sha256": sha256(cfg_path), "config": cfg,
        "code_sha256": {f: sha256(REPO_ROOT / "ocr253" / f)
                        for f in ("real_degrade.py", "psf.py", "textscale.py", "prep.py")},
        "python": sys.version.split()[0], "numpy": np.__version__, "pillow": PIL.__version__,
        "platform": platform.platform(),
        "n_sources": len(sources), "n_conditions": len(cfg["conditions"]), "n_rows": len(rows),
        "n_generated_images": sum(1 for r in rows if not r["is_original"]),
        "photo_xheight_px": {"values_sorted": xhs, "median": float(np.median(xhs)) if xhs else None},
        "input_sha256": input_hashes,
        "inputs_unchanged_after_generation": input_hashes == after,
        "resize_or_crop": "none (native 2048x1536 kept for every condition)",
        "split": "unassigned for all images (no split exists for these photos yet)",
    }
    (out / "generation.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {len(rows)} manifest rows ({meta['n_generated_images']} generated images) "
          f"for {len(sources)} sources to {out}; inputs unchanged: {meta['inputs_unchanged_after_generation']}")


def preview(args) -> None:
    out = Path(args.out)
    rows = list(csv.DictReader((out / "manifest.csv").open(encoding="utf-8")))
    pdir = out / "previews"
    pdir.mkdir(exist_ok=True)
    by_src: Dict[str, List[Dict]] = {}
    for r in rows:
        by_src.setdefault(r["source_id"], []).append(r)
    keep = set(args.only.split(",")) if args.only else None
    tw, th, lab = 448, 336, 22
    for sid, rs in by_src.items():
        if keep and sid not in keep:
            continue
        rs.sort(key=lambda r: r["condition_id"])
        ref = load_rgb(out / rs[0]["image_path"])
        g = to_gray(ref)
        # 1:1 crop on the window with the most edge energy, i.e. text (a dark table
        # is dark but smooth); the same window is used for every condition
        h, w = g.shape
        small = g[::4, ::4]
        edge = np.zeros_like(small)
        edge[:, 1:] += np.abs(np.diff(small, axis=1))
        edge[1:, :] += np.abs(np.diff(small, axis=0))
        best, by, bx = -1.0, 0, 0
        for y in range(0, h - th, 64):
            for x in range(0, w - tw, 64):
                v = float(edge[y // 4:(y + th) // 4, x // 4:(x + tw) // 4].mean())
                if v > best:
                    best, by, bx = v, y, x
        cols = 2
        cell_w, cell_h = tw * 2 + 8, th + lab
        nrow = (len(rs) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * cell_w + (cols - 1) * 12, nrow * (cell_h + 10)), "white")
        d = ImageDraw.Draw(canvas)
        for k, r in enumerate(rs):
            im = Image.open(out / r["image_path"]).convert("RGB")
            x0 = (k % cols) * (cell_w + 12)
            y0 = (k // cols) * (cell_h + 10)
            d.text((x0 + 2, y0 + 4), f"{r['condition_id']} {r['condition']}  (left: whole image, right: 1:1 crop)",
                   fill=(200, 0, 0))
            canvas.paste(im.resize((tw, th)), (x0, y0 + lab))
            canvas.paste(im.crop((bx, by, bx + tw, by + th)), (x0 + tw + 8, y0 + lab))
        canvas.save(pdir / f"{sid}_preview.jpg", quality=88)
    print(f"previews in {pdir}")


def check(args) -> None:
    out = Path(args.out)
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    meta = json.loads((out / "generation.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((out / "manifest.csv").open(encoding="utf-8")))
    expected_conditions = [c["id"] for c in cfg["conditions"]]
    problems = []
    by_src: Dict[str, List[str]] = {}
    for r in rows:
        by_src.setdefault(r["source_id"], []).append(r["condition_id"])
        p = out / r["image_path"]
        try:
            with Image.open(p) as im:
                im.load()
                size = im.size
        except Exception as exc:
            problems.append(f"unreadable {r['image_path']}: {exc}")
            continue
        if list(size) != [int(r["width"]), int(r["height"])]:
            problems.append(f"size mismatch {r['image_path']}")
        if sha256(p) != r["image_sha256"]:
            problems.append(f"hash mismatch {r['image_path']}")
        if r["is_original"] == "1" and sha256(p) != sha256(REPO_ROOT / r["input_image_path"]):
            problems.append(f"original copy differs from input {r['image_path']}")
        if sha256(out / r["transcript_path"]) != sha256(REPO_ROOT / r["input_transcript_path"]):
            problems.append(f"transcript copy differs {r['transcript_path']}")
    for sid, conds in by_src.items():
        if sorted(conds) != sorted(expected_conditions):
            problems.append(f"{sid}: conditions {sorted(conds)} != expected")
    ids = [r["image_id"] for r in rows]
    if len(ids) != len(set(ids)):
        problems.append("duplicate image_id")
    gen_hashes = [r["image_sha256"] for r in rows if r["is_original"] == "0"]
    if len(gen_hashes) != len(set(gen_hashes)):
        problems.append("two generated images are byte-identical")
    now_inputs = {k: sha256(REPO_ROOT / k) for k in meta["input_sha256"]}
    inputs_ok = now_inputs == meta["input_sha256"]
    if not inputs_ok:
        problems.append("input files changed since generation")
    report = {"checked": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
              "n_sources": len(by_src), "n_rows": len(rows),
              "expected_rows": len(by_src) * len(expected_conditions),
              "conditions_per_source": len(expected_conditions),
              "includes_original": any(c.get("is_original") for c in cfg["conditions"]),
              "inputs_unchanged": inputs_ok, "problems": problems, "ok": not problems}
    (out / "check_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "problems"}, indent=2))
    for p in problems[:50]:
        print("PROBLEM:", p)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Real base photos + synthetic degradations.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--config", default=str(DEFAULT_CONFIG))
    g.add_argument("--input", default=str(DEFAULT_INPUT))
    g.add_argument("--out", default="data/real20_v1")
    g.add_argument("--only", default="", help="comma-separated source ids, e.g. real_p01,real_p02")
    g.add_argument("--workers", type=int, default=4)
    g.add_argument("--overwrite", action="store_true")
    p = sub.add_parser("preview")
    p.add_argument("--out", default="data/real20_v1")
    p.add_argument("--only", default="")
    c = sub.add_parser("check")
    c.add_argument("--out", default="data/real20_v1")
    c.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = ap.parse_args(argv)
    {"generate": generate, "preview": preview, "check": check}[args.cmd](args)


if __name__ == "__main__":
    main()
