"""Side-by-side method comparison and image-domain artifact indicators (B1).

Reads the prepared PNGs written by ocr253.run and, for each (image, method):
  bg_std         std of gray levels inside a text-free box (noise amplification)
  out_of_range   fraction of pixels darker than ink-20 or brighter than paper+20,
                 where ink/paper are the 1st/99th percentiles of the reference
                 (overshoot from ringing plus amplified noise)
  mae, psnr      vs a noise-free ground truth (synthetic data only)
CER/WER from results.csv are attached when OCR has run.

    python3 -m ocr253.compare --run results/<run> \
        --groundtruth data/synthetic/pilot_v1/syn_p001_groundtruth.png \
        --bg-box 20,10,2120,90 --example syn_p001_defocus_r5 --example-box 110,100,1010,330
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .prep import load_rgb, parse_crop, to_gray

FIELDS = ["image_id", "condition", "method_label", "bg_std", "out_of_range",
          "mae", "psnr", "cer", "wer", "status"]


def _gray(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("L"), dtype=np.float64)


def indicators(img: np.ndarray, ref: Optional[np.ndarray], bg_box, lo: float, hi: float) -> Dict:
    out = {"out_of_range": float(np.mean((img < lo - 20) | (img > hi + 20)))}
    if bg_box:
        x0, y0, x1, y1 = bg_box
        out["bg_std"] = float(img[y0:y1, x0:x1].std())
    if ref is not None:
        err = img - ref
        out["mae"] = float(np.abs(err).mean())
        mse = float((err ** 2).mean())
        out["psnr"] = float(10 * np.log10(255.0 ** 2 / mse)) if mse > 0 else float("inf")
    return out


def montage(panels: List, labels: List[str], path: Path) -> None:
    font = ImageFont.load_default()
    bar = 22
    w = max(p.shape[1] for p in panels)
    h = sum(p.shape[0] + bar for p in panels)
    canvas = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(canvas)
    y = 0
    for p, label in zip(panels, labels):
        draw.rectangle([0, y, w, y + bar - 1], fill=225)
        draw.text((6, y + 5), label, fill=0, font=font)
        canvas.paste(Image.fromarray(np.clip(np.rint(p), 0, 255).astype(np.uint8)), (0, y + bar))
        y += p.shape[0] + bar
    canvas.save(path)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Compare prepared images across methods.")
    ap.add_argument("--run", required=True, type=Path, help="output dir of ocr253.run")
    ap.add_argument("--groundtruth", type=Path, default=None, help="noise-free image (synthetic)")
    ap.add_argument("--bg-box", default="", help="text-free box x0,y0,x1,y1")
    ap.add_argument("--example", action="append", default=[], help="image_id for a montage (repeatable)")
    ap.add_argument("--example-box", default="", help="crop x0,y0,x1,y1 for montages")
    ap.add_argument("--methods", default="", help="comma-separated method labels for montages")
    args = ap.parse_args(argv)

    with (args.run / "results.csv").open(newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("prepared_image")]
    ref = to_gray(load_rgb(args.groundtruth)).astype(np.float64) if args.groundtruth else None
    bg_box = parse_crop(args.bg_box)
    if ref is not None:
        lo, hi = np.percentile(ref, [1, 99])
    else:  # fall back to the Untreated image of each row's own capture
        lo, hi = 0.0, 255.0

    records, images = [], {}
    for r in rows:
        img = _gray(args.run / r["prepared_image"])
        images[(r["image_id"], r["method_label"])] = img
        rec = {k: r.get(k, "") for k in ("image_id", "condition", "method_label", "cer", "wer", "status")}
        rec.update({k: (f"{v:.4f}" if isinstance(v, float) else v)
                    for k, v in indicators(img, ref, bg_box, lo, hi).items()})
        records.append(rec)

    out_csv = args.run / "image_quality.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(records)
    print(f"{'image_id':<28} {'method':<18} {'bg_std':>7} {'oor':>7} {'mae':>7} {'psnr':>7} {'cer':>7}")
    for rec in records:
        print(f"{rec['image_id']:<28} {rec['method_label']:<18} {rec.get('bg_std',''):>7} "
              f"{rec.get('out_of_range',''):>7} {rec.get('mae',''):>7} {rec.get('psnr',''):>7} "
              f"{rec.get('cer','') or '-':>7}")

    labels = [m for m in args.methods.split(",") if m] or sorted({r["method_label"] for r in rows})
    box = parse_crop(args.example_box)
    for image_id in args.example:
        panels, names = [], []
        if ref is not None:
            panels.append(ref)
            names.append("ground truth (noise-free, sharp)")
        for label in labels:
            if (image_id, label) not in images:
                continue
            rec = next(x for x in records if x["image_id"] == image_id and x["method_label"] == label)
            panels.append(images[(image_id, label)])
            cer = f"CER {float(rec['cer']):.3f}" if rec.get("cer") else "CER n/a (OCR not run)"
            names.append(f"{image_id} | {label} | {cer} | bg_std {rec.get('bg_std','')} "
                         f"| out-of-range {rec.get('out_of_range','')}")
        if box:
            x0, y0, x1, y1 = box
            panels = [p[y0:y1, x0:x1] for p in panels]
        path = args.run / f"compare_{image_id}.png"
        montage(panels, names, path)
        print(f"wrote {path}")
    print(f"wrote {out_csv}")


if __name__ == "__main__":
    main()
