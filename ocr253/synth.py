"""Synthetic pilot page with known text and known blur PSFs (E1 smoke test, B1 check).

All outputs are labelled source=synthetic, split=pilot. They validate code paths
and the deblur methods; they do NOT replace real pilot captures.

Model per capture:  scene (paper/ink RGB, anti-aliased text)  ->  convolve with
the PSF (symmetric boundary)  ->  + Gaussian noise (sigma in 8-bit units,
per-image seed)  ->  round/clip to uint8 RGB PNG (lossless, no JPEG).
Note: the blur and the Wiener check use the same convolution model, so the
known-PSF Wiener result is an optimistic upper bound ("inverse crime").

    python3 -m ocr253.synth --out data/synthetic/pilot_v1 --seed 253
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import List, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .psf import convolve, make_psf

PAGE_ID = "syn_p001"

# Original passage written for this project (ASCII, no quotes; has digits,
# parentheses, a colon and hyphenated words).
PASSAGE = (
    "Mobile phones have become the most common way to capture printed documents, "
    "but the photographs they produce are rarely ideal. A page may be lit by a single "
    "desk lamp, partly covered by the shadow of a hand, or blurred because the camera "
    "moved during a long exposure. Optical character recognition engines are trained "
    "mostly on clean scans, so each of these problems can raise the error rate sharply. "
    "In this project we compare simple preprocessing steps, including gamma correction, "
    "contrast-limited histogram equalization, shadow removal, binarization, unsharp "
    "masking, and Wiener deconvolution. Every method is scored with the same pipeline: "
    "the image is cropped, converted to grayscale, passed to the recognizer, and compared "
    "with a verified transcript. We report the character error rate (CER) and the word "
    "error rate (WER) for 24 pages and 240 photographs taken in November 2026."
)

# Separate original passage used ONLY to calibrate the edge-width -> PSF lookup
# table (ocr253.edgepsf), so the table is never fitted on the evaluation page.
PASSAGE_CALIB = (
    "Public libraries have long served as quiet places for study, but their role has "
    "changed over the past decade. Many branches now lend laptops, host coding workshops "
    "for children, and offer free printing for job applications. Librarians report that "
    "visitors often arrive with a phone photo of a form or a receipt and ask for help "
    "reading it. Small details matter in these requests: a faded date, a smudged account "
    "number, or a total that was blurred by a shaking hand. Staff members usually solve "
    "the problem by asking for a better picture, which is not always possible. The same "
    "difficulty appears in archives, museums, and offices that digitize paper records on "
    "a budget. A reliable method for cleaning such images, tested on 12 page types and 3 "
    "lighting setups, would save hours of manual typing every week (and many repeat visits)."
)

# Second calibration passage (B1 noise-K calibration v2): more page content
# variety, so single-page events such as a dropped line weigh less.
PASSAGE_CALIB2 = (
    "Weather stations in remote valleys record temperature, humidity, and wind speed every "
    "ten minutes, but the data often arrive with gaps. Technicians drive out twice a year to "
    "replace batteries, clean the sensors, and copy the logs onto a laptop. Older stations "
    "still print a paper strip, which must be scanned before it can be analyzed. The strips "
    "fade in sunlight, curl in damp air, and are sometimes photographed in a hurry with a "
    "phone held at an angle. Researchers then type the missing values by hand, a slow task "
    "that invites mistakes. A cheap and dependable way to recover these numbers would let a "
    "small team process 300 strips per season instead of 40, and would make long-term "
    "records far more complete (especially for the winter months)."
)

# Fresh evaluation passage (2026-11-14): never used for any design decision before
# the noise-K v2 evaluation. syn_p001 (PASSAGE) had already influenced the design.
PASSAGE_EVAL2 = (
    "Community gardens depend on careful planning and a surprising amount of paperwork. "
    "Each spring, volunteers assign plots, collect small fees, and post a schedule for "
    "watering and compost duty on a board near the gate. Rain, sun, and curious hands "
    "quickly damage those notices, so members often take photographs to keep a copy at "
    "home. The pictures are taken at dusk, through glare, or while walking, and the text in "
    "them can be hard to read later. One garden in our neighborhood keeps records for 58 "
    "plots and about 130 members, and its coordinator spends several evenings each month "
    "retyping lists. Simple software that could read such photos reliably, even when they "
    "are dark or blurred, would give that time back to planting, teaching, and sharing the "
    "harvest with local families."
)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "/Library/Fonts/Times New Roman.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "C:/Windows/Fonts/times.ttf",
]

PAPER_RGB = (238, 234, 226)
INK_RGB = (32, 30, 36)

# (condition, psf spec or None, noise sigma in 8-bit units)
CONDITIONS = [
    ("clear", None, 2.0),
    ("defocus_r3", {"type": "disk", "radius": 3}, 2.0),
    ("defocus_r5", {"type": "disk", "radius": 5}, 2.0),
    ("motion_l15_a0", {"type": "motion", "length": 15, "angle_deg": 0}, 2.0),
    ("motion_l15_a45", {"type": "motion", "length": 15, "angle_deg": 45}, 2.0),
    ("defocus_r5_noise6", {"type": "disk", "radius": 5}, 6.0),
]

# High-noise OCR test set for noise-adaptive K / unsharp (B1, 2026-11-14).
# sigma 14 is beyond the noise calibration range (up to 12).
NOISE_CONDITIONS = [
    (f"{name}_noise{s}", spec, float(s))
    for s in (6, 10, 14)
    for name, spec in (("clear", None),
                       ("defocus_r3", {"type": "disk", "radius": 3}),
                       ("defocus_r5", {"type": "disk", "radius": 5}),
                       ("motion_l15_a0", {"type": "motion", "length": 15, "angle_deg": 0}),
                       ("motion_l15_a45", {"type": "motion", "length": 15, "angle_deg": 45}))
]

# set name -> (conditions, default seed base)
# Fresh evaluation page for noise-adaptive K v2: all four motion directions.
EVAL2_CONDITIONS = [
    (f"{name}_noise{s}", spec, float(s))
    for s in (6, 10, 14)
    for name, spec in (("clear", None),
                       ("defocus_r3", {"type": "disk", "radius": 3}),
                       ("defocus_r5", {"type": "disk", "radius": 5}),
                       ("motion_l15_a0", {"type": "motion", "length": 15, "angle_deg": 0}),
                       ("motion_l15_a45", {"type": "motion", "length": 15, "angle_deg": 45}),
                       ("motion_l15_a90", {"type": "motion", "length": 15, "angle_deg": 90}),
                       ("motion_l15_a135", {"type": "motion", "length": 15, "angle_deg": 135}))
]

# set name -> (conditions, default seed base, passage, page id)
CONDITION_SETS = {
    "pilot_v1": (CONDITIONS, 253, PASSAGE, PAGE_ID),
    "noise_v1": (NOISE_CONDITIONS, 353, PASSAGE, PAGE_ID),
    "eval2_v1": (EVAL2_CONDITIONS, 553, PASSAGE_EVAL2, "syn_p002"),
}


def find_font(explicit: Optional[str]) -> Path:
    if explicit:
        return Path(explicit)
    for cand in FONT_CANDIDATES:
        if Path(cand).exists():
            return Path(cand)
    raise SystemExit("no serif font found; pass --font /path/to/font.ttf")


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    lines, cur = [], []
    for word in text.split():
        trial = " ".join(cur + [word])
        if cur and font.getlength(trial) > max_width:
            lines.append(" ".join(cur))
            cur = [word]
        else:
            cur.append(word)
    if cur:
        lines.append(" ".join(cur))
    return lines


def render_coverage(lines: List[str], font, width: int, margin: int, line_h: int) -> np.ndarray:
    height = 2 * margin + line_h * len(lines)
    canvas = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(canvas)
    for i, line in enumerate(lines):
        draw.text((margin, margin + i * line_h), line, font=font, fill=255)
    return np.asarray(canvas, dtype=np.float64) / 255.0


def render_page(passage: str, font_path=None, font_size: int = 48, width: int = 2140,
                margin: int = 110, line_spacing: float = 1.4):
    """Render a passage; returns (lines, ink coverage in [0, 1], font path)."""
    fp = find_font(font_path)
    font = ImageFont.truetype(str(fp), font_size)
    lines = wrap(passage, font, width - 2 * margin)
    line_h = int(round(font_size * line_spacing))
    return lines, render_coverage(lines, font, width, margin, line_h), fp


def capture_rgb(cov: np.ndarray, psf_spec, sigma: float, rng) -> np.ndarray:
    """Paper/ink scene -> PSF blur -> Gaussian noise per channel -> uint8 RGB."""
    psf = make_psf(psf_spec) if psf_spec else None
    chans = []
    for paper, ink in zip(PAPER_RGB, INK_RGB):
        scene = paper + (ink - paper) * cov
        img = convolve(scene, psf) if psf is not None else scene
        img = img + rng.normal(0.0, sigma, size=img.shape)
        chans.append(np.clip(np.rint(img), 0, 255).astype(np.uint8))
    return np.stack(chans, axis=-1)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Generate the synthetic pilot page and blurred copies.")
    ap.add_argument("--set", choices=sorted(CONDITION_SETS), default="pilot_v1",
                    help="condition set; noise_v1 = high-noise OCR test set")
    ap.add_argument("--out", default=None, help="default: data/synthetic/<set>")
    ap.add_argument("--seed", type=int, default=None, help="seed base (pilot_v1: 253, noise_v1: 353)")
    ap.add_argument("--font", default=None)
    ap.add_argument("--font-size", type=int, default=48, help="px; 48 px ~ 11.5 pt at 300 dpi")
    ap.add_argument("--width", type=int, default=2140)
    ap.add_argument("--margin", type=int, default=110)
    ap.add_argument("--line-spacing", type=float, default=1.4)
    args = ap.parse_args(argv)
    conditions, default_seed, passage, page_id = CONDITION_SETS[args.set]
    seed_base = args.seed if args.seed is not None else default_seed

    out = Path(args.out or f"data/synthetic/{args.set}")
    out.mkdir(parents=True, exist_ok=True)
    lines, cov, font_path = render_page(passage, args.font, args.font_size, args.width,
                                        args.margin, args.line_spacing)

    ref_name = f"{page_id}.txt"
    (out / ref_name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Noise-free, blur-free scene: image-domain reference for B1 checks (not an OCR input).
    gt = np.stack([np.clip(np.rint(p + (i - p) * cov), 0, 255).astype(np.uint8)
                   for p, i in zip(PAPER_RGB, INK_RGB)], axis=-1)
    Image.fromarray(gt).save(out / f"{page_id}_groundtruth.png")
    # A text-free strip inside the top margin, for background noise / ringing stats.
    bg_box = [20, 10, args.width - 20, args.margin - 20]

    rows = []
    for idx, (cond, psf_spec, sigma) in enumerate(conditions):
        seed = seed_base + idx
        rgb = capture_rgb(cov, psf_spec, sigma, np.random.default_rng(seed))
        image_id = f"{page_id}_{cond}"
        Image.fromarray(rgb).save(out / f"{image_id}.png")
        rows.append({
            "image_id": image_id,
            "page_id": page_id,
            "source": "synthetic",
            "condition": cond,
            "split": "pilot",
            "image_path": f"{image_id}.png",
            "transcript_path": ref_name,
            "crop": "",
            "psf": json.dumps(psf_spec, sort_keys=True) if psf_spec else "",
            "noise_sigma": sigma,
            "seed": seed,
        })

    with (out / "manifest.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    meta = {
        "description": "Synthetic pilot page (known text). Smoke test / method check only.",
        "generator": "python3 -m ocr253.synth",
        "args": vars(args),
        "condition_set": args.set,
        "seed_base": seed_base,
        "font_path": str(font_path),
        "font_sha256": hashlib.sha256(font_path.read_bytes()).hexdigest(),
        "paper_rgb": PAPER_RGB,
        "ink_rgb": INK_RGB,
        "image_size_wh": [int(cov.shape[1]), int(cov.shape[0])],
        "groundtruth_image": f"{page_id}_groundtruth.png",
        "background_box_xyxy": bg_box,
        "page_id": page_id,
        "n_lines": len(lines),
        "n_words": len(passage.split()),
        "conditions": [
            {"condition": c, "psf": p, "noise_sigma": s, "seed": seed_base + i}
            for i, (c, p, s) in enumerate(conditions)
        ],
        "model": "scene -> PSF convolution (symmetric boundary) -> Gaussian noise -> uint8 PNG",
    }
    (out / "generation.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {len(rows)} images, {ref_name}, manifest.csv, generation.json to {out}")
    print(f"size {meta['image_size_wh']}, {len(lines)} lines, {meta['n_words']} words, font {font_path}")


if __name__ == "__main__":
    main()
