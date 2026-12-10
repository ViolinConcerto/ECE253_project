"""Pinned SmartDoc-QA subset download and reference-only preparation.

Raw third-party files stay local. HTTPS byte ranges fetch ZIP members directly;
the published recipe fixes archive offsets, CRC32 and extracted SHA-256 hashes.
"""

from __future__ import annotations
import argparse, concurrent.futures, hashlib, json, struct, time, urllib.request
import zlib
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageOps
from .io import ROOT, load, save, sha, write
from .prep import load_rgb, to_gray, to_uint8


def paper_bounds(rgb):
    """Full-document bounding box from the unshadowed normal capture only."""
    r, g, b = (rgb[..., i].astype(np.int16) for i in range(3))
    mask = ((r - g < 35) & (r - b < 35) & (g > 70)).astype(np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contour = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(contour)
    pad = round(0.015 * max(w, h))
    return [
        max(0, x - pad),
        max(0, y - pad),
        min(rgb.shape[1], x + w + pad),
        min(rgb.shape[0], y + h + pad),
    ]


def paper_quad(rgb):
    """Locate the four paper corners against SmartDoc's fixed red backdrop."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    # Hue separates warm lamp-lit paper from the saturated red backdrop.
    red = ((hsv[..., 0] < 10) | (hsv[..., 0] > 140)) & (hsv[..., 1] > 90)
    mask = ((~red) & (hsv[..., 2] > 15)).astype(np.uint8) * 255
    # Remove the backdrop's thin guide lines before finding the paper contour.
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contour = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(contour)
    for epsilon in [0.005, 0.01, 0.015, 0.02, 0.03]:
        polygon = cv2.approxPolyDP(
            contour, epsilon * cv2.arcLength(contour, True), True
        )
        if len(polygon) == 4 and cv2.isContourConvex(polygon):
            break
    fraction = area / (rgb.shape[0] * rgb.shape[1])
    if len(polygon) != 4 or not 0.2 <= fraction <= 0.85:
        raise RuntimeError("Paper-boundary registration failed")
    points = polygon[:, 0].astype(np.float32)
    sums = points.sum(1)
    diff = points[:, 1] - points[:, 0]
    order = [sums.argmin(), diff.argmin(), sums.argmax(), diff.argmax()]
    if len(set(order)) != 4 or abs(cv2.contourArea(polygon) / area - 1) > 0.04:
        raise RuntimeError("Ambiguous paper-boundary geometry")
    return points[order]


def prepare(recompute_registration=False):
    from .datasets import estimate_registration, text_roi

    cv2.setNumThreads(1)
    recipe = load(ROOT / "configs/smartdoc.json")
    path = ROOT / "configs/smartdoc_manifest.csv"
    from .io import read

    expected = {r["image_id"]: r for r in read(path)} if path.exists() else {}
    entries = {e["archive_path"]: e for e in recipe["entries"]}
    groups = {}
    for item in recipe["images"]:
        groups.setdefault((item["page"], item["device"]), []).append(item)
    records = []
    for (page, device), items in sorted(groups.items()):
        prefix = "s" if device == "Samsung_phone" else "n"
        page_id = f"sd_p{page:02d}"
        split = "dev" if page in recipe["split_by_source_page"]["dev"] else "eval"
        normal = next(i for i in items if i["condition"] == "normal")

        # Both devices' robot captures place text sideways despite EXIF=1.
        def oriented(item):
            e = entries[item["archive_path"]]
            source = ROOT / e["local_path"]
            if sha(source) != e["sha256"]:
                raise RuntimeError("SmartDoc source drift")
            return (
                ImageOps.exif_transpose(Image.open(source))
                .convert("RGB")
                .transpose(Image.Transpose.ROTATE_270)
            )

        box = paper_bounds(np.asarray(oriented(normal)))
        mapping = {
            "normal": "normal",
            "night_table_lamp": "night_lamp",
            "shadow": "shadow",
            "defocus": "defocus",
            "motion": "motion",
            "shadow_plus_defocus": "shadow_defocus",
        }
        prepared = []
        for item in items:
            im = oriented(item).crop(box)
            im.thumbnail(
                (recipe["max_side"], recipe["max_side"]), Image.Resampling.LANCZOS
            )
            pixels = np.asarray(im)
            try:
                quad = paper_quad(np.asarray(oriented(item)))
            except RuntimeError as exc:
                raise RuntimeError(item["archive_path"] + ": " + str(exc)) from exc
            quad = (quad - np.array(box[:2], np.float32) + 0.5) * np.array(
                [im.width / (box[2] - box[0]), im.height / (box[3] - box[1])],
                np.float32,
            ) - 0.5
            condition = mapping[item["condition"]]
            prepared.append((item, condition, pixels, False, quad))
            if condition == "night_lamp":
                rng = np.random.default_rng(
                    253000 + 100 * page + (0 if prefix == "s" else 1)
                )
                noisy = np.clip(
                    np.rint(pixels.astype(float) + rng.normal(0, 12, pixels.shape)),
                    0,
                    255,
                ).astype(np.uint8)
                prepared.append((item, "night_lamp_stress", noisy, True, quad))
        ref = to_uint8(to_gray(next(a for _, c, a, _, _ in prepared if c == "normal")))
        refquad = next(q for _, c, _, _, q in prepared if c == "normal")
        h, w = ref.shape
        y0, y1, x0, x1 = text_roi(ref)
        textmask = np.zeros_like(ref)
        textmask[y0:y1, x0:x1] = 255
        base = ROOT / f"data/smartdoc/processed/{prefix}_{page_id}"
        base.mkdir(parents=True, exist_ok=True)
        source_gt = ROOT / f"data/smartdoc/source/Ground_truth/page_{page}.txt"
        gt_entry = next(
            e
            for e in recipe["entries"]
            if e["local_path"] == str(source_gt.relative_to(ROOT))
        )
        if sha(source_gt) != gt_entry["sha256"]:
            raise RuntimeError("Official transcription drift")
        gt = ROOT / f"data/smartdoc/processed/transcripts/page_{page}.txt"
        gt.parent.mkdir(parents=True, exist_ok=True)
        # A UTF-8 BOM is file metadata, not a printed character. Preserve all text.
        gt.write_text(source_gt.read_text(encoding="utf-8-sig"), encoding="utf-8")
        transforms = {}
        for item, condition, pixels, derived, quad in prepared:
            image_id = f"sd_{prefix}_p{page:02d}_{condition}"
            old = expected.get(image_id)
            target = base / f"{condition}.png"
            Image.fromarray(pixels).save(target)
            method = "SIFT-RANSAC"
            if old and not recompute_registration:
                H = np.asarray(json.loads(old["input_to_normal_homography"]), float)
                method = json.loads(old["registration"])["method"]
            elif derived:
                H, method = transforms["night_lamp"]
            else:
                H = estimate_registration(ref, to_uint8(to_gray(pixels)))
                if H is None:
                    H = cv2.getPerspectiveTransform(
                        quad.astype(np.float32), refquad.astype(np.float32)
                    )
                    method = "paper-boundary"
                elif condition == "normal":
                    method = "identity"
            transforms[condition] = (H, method)
            ok = (
                json.loads(old["registration"])["ok"]
                if old and not recompute_registration
                else H is not None
            )
            if H is None:
                H = np.eye(3)
            if old and recompute_registration:
                assert ok == json.loads(old["registration"])["ok"]
                assert np.allclose(
                    H, json.loads(old["input_to_normal_homography"]), rtol=0, atol=1e-8
                )
            inv = np.linalg.inv(H)
            aligned = cv2.warpPerspective(
                ref, inv, (w, h), flags=cv2.INTER_LINEAR, borderValue=255
            )
            refpaper = np.zeros_like(ref)
            cv2.fillConvexPoly(refpaper, np.rint(refquad).astype(np.int32), 255)
            inputpaper = np.zeros_like(ref)
            cv2.fillConvexPoly(inputpaper, np.rint(quad).astype(np.int32), 255)
            valid = cv2.warpPerspective(
                refpaper, inv, (w, h), flags=cv2.INTER_NEAREST, borderValue=0
            )
            valid = np.minimum(valid, inputpaper)
            valid = cv2.erode(valid, np.ones((7, 7), np.uint8))
            valid[:3] = 0
            valid[-3:] = 0
            valid[:, :3] = 0
            valid[:, -3:] = 0
            if not ok:
                valid[:] = 0
            text = cv2.warpPerspective(
                textmask, inv, (w, h), flags=cv2.INTER_NEAREST, borderValue=0
            )
            text = np.minimum(text, valid)
            paths = {
                "reference_image": base / f"{condition}_reference.png",
                "valid_mask": base / f"{condition}_valid.png",
                "text_mask": base / f"{condition}_text.png",
            }
            for name, a in [
                ("reference_image", aligned),
                ("valid_mask", valid),
                ("text_mask", text),
            ]:
                Image.fromarray(a).save(paths[name])
            entry = entries[item["archive_path"]]
            row = dict(
                dataset="smartdoc",
                image_id=image_id,
                page_id=page_id,
                split=split,
                condition=condition,
                device=device,
                derived_stress=str(derived),
                source_image=entry["local_path"],
                source_sha256=entry["sha256"],
                input_image=str(target.relative_to(ROOT)),
                input_sha256=sha(target),
                transcript_path=str(gt.relative_to(ROOT)),
                transcript_sha256=sha(gt),
                crop_box=json.dumps(box),
                rotation_clockwise=90,
                registration=json.dumps(
                    dict(ok=ok, method=method, reference_only=True)
                ),
                input_to_normal_homography=json.dumps(H.tolist()),
                paper_quad=json.dumps(quad.tolist()),
                reference_paper_quad=json.dumps(refquad.tolist()),
                **{k: str(v.relative_to(ROOT)) for k, v in paths.items()},
                reference_sha256=sha(paths["reference_image"]),
            )
            row.update(
                valid_mask_sha256=sha(paths["valid_mask"]),
                text_mask_sha256=sha(paths["text_mask"]),
            )
            if old:
                for field in [
                    "input_sha256",
                    "reference_sha256",
                    "transcript_sha256",
                    "source_sha256",
                    "valid_mask_sha256",
                    "text_mask_sha256",
                ]:
                    assert row[field] == old[field], (image_id, field)
            records.append(row)
        print("Prepared", page_id, device, "7 conditions", flush=True)
    if expected:
        assert set(expected) == {r["image_id"] for r in records}
    else:
        write(path, records)
    save(
        ROOT / "data/smartdoc/preparation.json",
        dict(
            inputs=len(records),
            captured=120,
            derived_stress=20,
            dev=56,
            eval=84,
            accepted_registration=sum(
                json.loads(r["registration"])["ok"] for r in records
            ),
            recipe_sha256=sha(ROOT / "configs/smartdoc.json"),
            manifest_sha256=sha(path),
        ),
    )


def byte_range(url, start, length):
    end = start + length - 1
    for attempt in range(5):
        try:
            req = urllib.request.Request(
                url + f"?subset_range={start}-{end}",
                headers={"Range": f"bytes={start}-{end}"},
            )
            with urllib.request.urlopen(req, timeout=90) as response:
                if response.status != 206 or not response.headers.get(
                    "Content-Range", ""
                ).startswith(f"bytes {start}-{end}/"):
                    raise RuntimeError("Source server did not honor the byte range")
                data = response.read(length + 1)
                if len(data) != length:
                    raise RuntimeError("Truncated source range")
                return data
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def fetch(workers=4):
    recipe = load(ROOT / "configs/smartdoc.json")
    if any(not e.get("sha256") for e in recipe["entries"]):
        raise RuntimeError("The published source recipe must pin every SHA-256")

    def member(entry):
        dest = ROOT / entry["local_path"]
        if dest.exists() and entry.get("sha256") and sha(dest) == entry["sha256"]:
            return entry
        head = byte_range(recipe["source_url"], entry["header_offset"], 30)
        fields = struct.unpack("<4s5H3I2H", head)
        if fields[0] != b"PK\x03\x04" or fields[3] != entry["compression"]:
            raise RuntimeError("ZIP member header drift")
        start = entry["header_offset"] + 30 + fields[-2] + fields[-1]
        compressed = byte_range(recipe["source_url"], start, entry["compressed_size"])
        data = (
            zlib.decompress(compressed, -15)
            if entry["compression"] == 8
            else compressed
        )
        if len(data) != entry["size"] or f"{zlib.crc32(data):08x}" != entry["crc32"]:
            raise RuntimeError("ZIP member integrity mismatch")
        digest = hashlib.sha256(data).hexdigest()
        if entry.get("sha256") and digest != entry["sha256"]:
            raise RuntimeError("Source file hash drift")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(dest)
        return {**entry, "sha256": digest}

    completed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for i, entry in enumerate(pool.map(member, recipe["entries"]), 1):
            completed.append(entry)
            print(
                "Fetched",
                i,
                "/",
                len(recipe["entries"]),
                entry["local_path"],
                flush=True,
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["fetch", "prepare"])
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    if args.command == "fetch":
        fetch(args.workers)
    else:
        prepare()


if __name__ == "__main__":
    main()
