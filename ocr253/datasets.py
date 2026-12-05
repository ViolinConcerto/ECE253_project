from __future__ import annotations
from pathlib import Path
from typing import List, Optional
import csv, json, hashlib, math
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageOps
from skimage.metrics import structural_similarity
from .prep import load_rgb, to_gray, to_uint8
from .shadow import sauvola_gray

ROOT = Path(__file__).resolve().parents[1]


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


def render_coverage(
    lines: List[str], font, width: int, margin: int, line_h: int
) -> np.ndarray:
    height = 2 * margin + line_h * len(lines)
    canvas = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(canvas)
    for i, line in enumerate(lines):
        draw.text((margin, margin + i * line_h), line, font=font, fill=255)
    return np.asarray(canvas, dtype=np.float64) / 255.0


def render_page(
    passage: str,
    font_path=None,
    font_size: int = 48,
    width: int = 2140,
    margin: int = 110,
    line_spacing: float = 1.4,
):
    """Render a passage; returns (lines, ink coverage in [0, 1], font path)."""
    fp = Path(font_path)
    font = ImageFont.truetype(str(fp), font_size)
    lines = wrap(passage, font, width - 2 * margin)
    line_h = int(round(font_size * line_spacing))
    return lines, render_coverage(lines, font, width, margin, line_h), fp


def text_roi(gray):
    from .shadow import sauvola_gray

    binary = (sauvola_gray(gray, 51, 0.2) == 0).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    good = [
        s
        for s in stats[1:]
        if 3 <= s[2] <= 150
        and 8 <= s[3] <= 150
        and s[4] >= 12
        and 0.08 <= s[2] / s[3] <= 5
    ]
    h, w = gray.shape
    if len(good) < 10:
        return [3, h - 3, 3, w - 3], len(good), True
    x0 = max(3, min(int(s[0]) for s in good) - 8)
    x1 = min(w - 3, max(int(s[0] + s[2]) for s in good) + 8)
    y0 = max(3, min(int(s[1]) for s in good) - 8)
    y1 = min(h - 3, max(int(s[1] + s[3]) for s in good) + 8)
    return [y0, y1, x0, x1], len(good), False


def estimate_registration(reference, image):
    h, w = reference.shape
    if np.array_equal(reference, image):
        return np.eye(3), dict(
            ok=True,
            method="identity",
            inliers=0,
            matches=0,
            inlier_fraction=1.0,
            median_error_px=0.0,
            corner_shift_px=0.0,
        )
    enhance = cv2.createCLAHE(2, (8, 8))
    sift = cv2.SIFT_create(nfeatures=5000, contrastThreshold=0.02)
    kr, dr = sift.detectAndCompute(enhance.apply(reference), None)
    ki, di = sift.detectAndCompute(enhance.apply(image), None)
    if dr is None or di is None:
        return np.eye(3), dict(ok=False, reason="insufficient_features")
    matches = cv2.BFMatcher().knnMatch(di, dr, k=2)
    good = [m for m, n in matches if m.distance < 0.70 * n.distance]
    if len(good) < 40:
        return np.eye(3), dict(
            ok=False, reason="insufficient_matches", matches=len(good)
        )
    a = np.float32([ki[m.queryIdx].pt for m in good])
    b = np.float32([kr[m.trainIdx].pt for m in good])
    cv2.setRNGSeed(253)
    H, mask = cv2.findHomography(a, b, cv2.RANSAC, 3, maxIters=10000, confidence=0.999)
    if H is None:
        return np.eye(3), dict(ok=False, reason="homography_failed", matches=len(good))
    inside = mask.ravel().astype(bool)
    projected = cv2.perspectiveTransform(a[:, None], H)[:, 0]
    error = np.linalg.norm(projected - b, axis=1)
    corners = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    shift = float(
        np.max(
            np.linalg.norm(
                cv2.perspectiveTransform(corners[:, None], H)[:, 0] - corners, axis=1
            )
        )
    )
    spread = np.ptp(a[inside], axis=0) if inside.any() else np.zeros(2)
    ok = (
        int(inside.sum()) >= 40
        and inside.mean() >= 0.25
        and float(np.median(error[inside])) <= 1.5
        and shift <= 0.10 * math.hypot(w, h)
        and spread[0] >= 0.5 * w
        and spread[1] >= 0.5 * h
    )
    return H, dict(
        ok=bool(ok),
        method="SIFT_ratio0.70_RANSAC3px",
        inliers=int(inside.sum()),
        matches=len(good),
        inlier_fraction=float(inside.mean()),
        median_error_px=float(np.median(error[inside])),
        corner_shift_px=shift,
    )


from .io import read, write, load, save, sha
from .psf import convolve, make_psf


def manifest(dataset="all", split="all"):
    rows = []
    if dataset in ["all", "rendered"]:
        rows += read(ROOT / "configs/rendered_manifest.csv")
    if dataset in ["all", "photographs"]:
        rows += read(ROOT / "configs/photos_manifest.csv")
    return [r for r in rows if split == "all" or r["split"] == split]


def prepare_rendered(force=False):
    recipe = load(ROOT / "configs/rendered.json")
    expected = {r["image_id"]: r for r in manifest("rendered")}
    dest = ROOT / "data/rendered"
    dest.mkdir(parents=True, exist_ok=True)
    if not force and all(
        (ROOT / r["input_image"]).exists()
        and sha(ROOT / r["input_image"]) == r["input_sha256"]
        for r in expected.values()
    ):
        return
    for page_index, page in enumerate(recipe["pages"]):
        font = ROOT / page["font"]
        if sha(font) != page["font_sha256"]:
            raise RuntimeError("Bundled font hash mismatch")
        lines, coverage, _ = render_page(
            page["source_text"],
            str(font),
            page["font_size"],
            page["width"],
            page["margin"],
        )
        transcript = dest / (page["page_id"] + ".txt")
        transcript.write_text("\n".join(lines) + "\n")
        if sha(transcript) != page["transcript_sha256"]:
            raise RuntimeError("Transcript rendering drift")
        scene = (
            np.stack(
                [
                    paper + (ink - paper) * coverage
                    for paper, ink in zip(recipe["paper_rgb"], recipe["ink_rgb"])
                ],
                -1,
            )
            / 255
        )
        clean = dest / (page["page_id"] + "_clean.png")
        Image.fromarray(to_uint8(scene * 255)).save(clean)
        if sha(clean) != page["clean_sha256"]:
            raise RuntimeError("Clean rendering drift")
        h, w = coverage.shape
        yy, xx = np.mgrid[:h, :w]
        geometry = np.random.default_rng(recipe["geometry_seed"] + page_index)
        cx, cy = geometry.uniform(0.35, 0.65, 2)
        angle = geometry.uniform(-0.7, 0.7)
        z = (xx / (w - 1) - cx) * np.cos(angle) + (yy / (h - 1) - cy) * np.sin(angle)
        shadow_field = np.clip(
            0.75 / (1 + np.exp(z / 0.045))
            + 0.25
            * np.exp(
                -0.5
                * (
                    ((xx / (w - 1) - 0.65) / 0.2) ** 2
                    + ((yy / (h - 1) - 0.45) / 0.35) ** 2
                )
            ),
            0,
            1,
        )
        for index, spec in enumerate(recipe["conditions"]):
            rng = np.random.default_rng(
                recipe["condition_seed"] + page_index * 100 + index
            )
            signal = (
                scene
                * spec["gain"]
                * (
                    1
                    - spec["shadow"]
                    * shadow_field[..., None]
                    * np.array([1, 0.95, 0.87])
                )
            )
            if spec["psf"]:
                kernel = make_psf(spec["psf"])
                signal = np.stack(
                    [convolve(signal[..., channel], kernel) for channel in range(3)], -1
                )
            signal = np.clip(signal, 0, 1)
            pixels = np.clip(
                np.rint(
                    (
                        rng.poisson(signal * 4000) / 4000
                        + rng.normal(0, spec["noise"] / 255, signal.shape)
                    )
                    * 255
                ),
                0,
                255,
            ).astype(np.uint8)
            image_id = page["page_id"] + "_" + spec["name"]
            path = ROOT / expected[image_id]["input_image"]
            Image.fromarray(pixels).save(path)
            if sha(path) != expected[image_id]["input_sha256"]:
                raise RuntimeError("Input-generation drift: " + image_id)
        print(
            "Prepared",
            page["page_id"],
            "30 conditions, exact reference hashes",
            flush=True,
        )
    save(
        dest / "generation.json",
        dict(
            recipe_sha256=sha(ROOT / "configs/rendered.json"),
            images=300,
            dev_images=120,
            evaluation_images=180,
        ),
    )


def prepare_photos(force=False, recompute_registration=False):
    rows = manifest("photographs")
    by_page = {}
    for row in rows:
        by_page.setdefault(row["page_id"], []).append(row)
    for page, group in sorted(by_page.items()):
        for row in group:
            source = ROOT / row["source_image"]
            target = ROOT / row["input_image"]
            target.parent.mkdir(parents=True, exist_ok=True)
            if sha(source) != row["source_sha256"]:
                raise RuntimeError("Source photograph changed: " + str(source))
            if force or not target.exists():
                im = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
                im.info.clear()
                im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
                im.save(target)
            if sha(target) != row["input_sha256"]:
                raise RuntimeError("Photo normalization drift: " + row["image_id"])
        normal = next(r for r in group if r["condition"] == "normal")
        reference = to_uint8(to_gray(load_rgb(ROOT / normal["input_image"])))
        h, w = reference.shape
        roi, _, _ = text_roi(reference)
        roi_mask = np.zeros_like(reference)
        y0, y1, x0, x1 = roi
        roi_mask[y0:y1, x0:x1] = 255
        for row in group:
            H = np.asarray(json.loads(row["input_to_normal_homography"]), dtype=float)
            if recompute_registration:
                estimated, info = estimate_registration(
                    reference, to_uint8(to_gray(load_rgb(ROOT / row["input_image"])))
                )
                if not info["ok"] or not np.allclose(H, estimated, rtol=0, atol=1e-8):
                    raise RuntimeError(
                        "Reference registration drift: " + row["image_id"]
                    )
            inv = np.linalg.inv(H)
            aligned = cv2.warpPerspective(
                reference,
                inv,
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=255,
            )
            valid = cv2.warpPerspective(
                np.ones_like(reference) * 255,
                inv,
                (w, h),
                flags=cv2.INTER_NEAREST,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
            valid = cv2.erode(valid, np.ones((7, 7), np.uint8))
            valid[:3] = 0
            valid[-3:] = 0
            valid[:, :3] = 0
            valid[:, -3:] = 0
            text = cv2.warpPerspective(
                roi_mask,
                inv,
                (w, h),
                flags=cv2.INTER_NEAREST,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
            text = np.minimum(text, valid)
            for pixels, field in [
                (aligned, "reference_image"),
                (valid, "valid_mask"),
                (text, "text_mask"),
            ]:
                Image.fromarray(pixels).save(ROOT / row[field])
            if sha(ROOT / row["reference_image"]) != row["reference_sha256"]:
                raise RuntimeError("Reference-image drift: " + row["image_id"])
            if sha(ROOT / row["transcript_path"]) != row["transcript_sha256"]:
                raise RuntimeError("Photographic transcript changed")
        print("Prepared", page, "five phone-source conditions", flush=True)


def prepare(dataset="all", force=False, recompute_registration=False):
    cv2.setNumThreads(1)
    if dataset in ["all", "rendered"]:
        prepare_rendered(force)
    if dataset in ["all", "photographs"]:
        prepare_photos(force, recompute_registration)
