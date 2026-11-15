"""Shared OCR evaluation entry point (E1), used by every method branch.

Single image (Untreated only, default configs):
    python3 -m ocr253.run --image IMG --ref REF.txt --out results/<run_name>
        [--crop x0,y0,x1,y1] [--image-id ID] [--source real|synthetic] [--condition C]

Batch from a manifest CSV with several methods:
    python3 -m ocr253.run --manifest data/.../manifest.csv \
        --methods-config configs/b1_fixed_baselines.json --out results/<run_name>

Manifest columns: image_id, image_path, transcript_path (required; paths are
relative to the manifest file) and optional page_id, source, condition, split,
crop ("x0,y0,x1,y1"), psf (JSON, the known PSF of synthetic images).

Outputs in --out:
    results.csv   one row per (image, method): ids, method, params, CER/WER,
                  raw edit counts, deltas vs Untreated, runtimes, file paths
    summary.csv   per (source, method): pooled and mean CER/WER, #worse/#better
    run_info.json versions, Tesseract model hash, configs, input hashes, argv
    ocr/          raw Tesseract output per (image, method), unmodified
    prepared/     the exact uint8 PNG passed to Tesseract
"""

from __future__ import annotations

import argparse
import copy
import csv
import datetime as dt
import hashlib
import json
import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List

import numpy as np
from PIL import Image

from . import __version__
from .methods import METHODS
from .metrics import NORMALIZATION, score
from .ocr import (
    REPO_ROOT,
    TesseractError,
    build_command,
    load_ocr_config,
    run_tesseract,
    tesseract_info,
)
from .prep import LUMA_WEIGHTS, load_rgb, parse_crop, to_uint8

DEFAULT_METHODS_CONFIG = REPO_ROOT / "configs" / "e1_untreated.json"

RESULT_FIELDS = [
    "image_id", "page_id", "source", "condition", "split",
    "method", "method_label", "params", "method_info", "status",
    "cer", "wer", "char_edits", "ref_chars", "hyp_chars",
    "word_edits", "ref_words", "hyp_words",
    "delta_cer_vs_untreated", "delta_wer_vs_untreated",
    "method_wall_ms", "method_cpu_ms", "ocr_wall_ms",
    "prepared_image", "ocr_text",
]
SUMMARY_FIELDS = [
    "source", "method_label", "n_ok", "n_skipped", "n_error", "n_ocr_not_run",
    "pooled_cer", "pooled_wer", "mean_cer", "mean_wer",
    "n_cer_worse_than_untreated", "n_cer_better_than_untreated",
    "mean_method_wall_ms", "mean_ocr_wall_ms",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _rel(path) -> str:
    p = Path(path).resolve()
    try:
        return str(p.relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def _load_items(args) -> List[Dict]:
    if args.image:
        if not args.ref:
            raise SystemExit("--ref is required with --image")
        image = Path(args.image)
        return [{
            "image_id": args.image_id or image.stem,
            "page_id": args.page_id or "",
            "source": args.source,
            "condition": args.condition,
            "split": args.split,
            "image_path": image,
            "transcript_path": Path(args.ref),
            "crop": args.crop or "",
            "psf": "",
        }]
    manifest = Path(args.manifest)
    base = manifest.parent
    only = set(args.only.split(",")) if args.only else None
    items = []
    with manifest.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if only and row["image_id"] not in only:
                continue
            items.append({
                "image_id": row["image_id"],
                "page_id": row.get("page_id", ""),
                "source": row.get("source", "") or "unknown",
                "condition": row.get("condition", ""),
                "split": row.get("split", ""),
                "image_path": base / row["image_path"],
                "transcript_path": base / row["transcript_path"],
                "crop": row.get("crop", "") or "",
                "psf": row.get("psf", "") or "",
            })
    if not items:
        raise SystemExit(f"no images selected from {manifest}")
    return items


def _fmt(value, nd):
    return "" if value is None else f"{value:.{nd}f}"


def _summarize(rows: List[Dict]) -> List[Dict]:
    groups: Dict = {}
    for r in rows:
        groups.setdefault((r["source"], r["method_label"]), []).append(r)
    out = []
    for (source, label), rs in groups.items():
        ok = [r for r in rs if r["status"] == "ok"]
        ran = [r for r in rs if "method_wall_ms" in r]
        rec = {
            "source": source, "method_label": label, "n_ok": len(ok),
            "n_skipped": sum(r["status"].startswith("skipped") for r in rs),
            "n_error": sum(r["status"].startswith("error") for r in rs),
            "n_ocr_not_run": sum(r["status"] == "ocr_not_run" for r in rs),
        }
        if ran:
            rec["mean_method_wall_ms"] = _fmt(float(np.mean([r["method_wall_ms"] for r in ran])), 1)
        if ok:
            rec.update({
                "pooled_cer": _fmt(sum(r["char_edits"] for r in ok) / sum(r["ref_chars"] for r in ok), 4),
                "pooled_wer": _fmt(sum(r["word_edits"] for r in ok) / sum(r["ref_words"] for r in ok), 4),
                "mean_cer": _fmt(float(np.mean([r["cer"] for r in ok])), 4),
                "mean_wer": _fmt(float(np.mean([r["wer"] for r in ok])), 4),
                "n_cer_worse_than_untreated": sum(
                    1 for r in ok if r["delta_cer_vs_untreated"] not in ("", None)
                    and r["delta_cer_vs_untreated"] > 0),
                "n_cer_better_than_untreated": sum(
                    1 for r in ok if r["delta_cer_vs_untreated"] not in ("", None)
                    and r["delta_cer_vs_untreated"] < 0),
                "mean_ocr_wall_ms": _fmt(float(np.mean([r["ocr_wall_ms"] for r in ok])), 1),
            })
        out.append(rec)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Shared prep -> method -> Tesseract -> CER/WER evaluation (ECE 253 E1).")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--image", help="single image (JPEG/PNG)")
    src.add_argument("--manifest", help="manifest CSV for batch runs")
    ap.add_argument("--ref", help="reference transcript, UTF-8 (single-image mode)")
    ap.add_argument("--crop", default="", help="x0,y0,x1,y1 after EXIF rotation (single-image mode)")
    ap.add_argument("--image-id", default="")
    ap.add_argument("--page-id", default="")
    ap.add_argument("--source", default="real", help="real | synthetic | smartdoc ...")
    ap.add_argument("--condition", default="")
    ap.add_argument("--split", default="")
    ap.add_argument("--only", default="", help="comma-separated image_ids (manifest mode)")
    ap.add_argument("--methods-config", default=str(DEFAULT_METHODS_CONFIG))
    ap.add_argument("--ocr-config", default=None, help="default: configs/ocr_pilot.json")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--overwrite", action="store_true", help="replace an existing results.csv")
    ap.add_argument("--no-save-images", action="store_true", help="do not keep prepared PNGs")
    ap.add_argument("--no-ocr", action="store_true",
                    help="run prep + methods and save prepared PNGs and runtimes, but skip "
                         "Tesseract (status=ocr_not_run); re-run without it for CER/WER")
    args = ap.parse_args(argv)

    out = Path(args.out)
    if (out / "results.csv").exists() and not args.overwrite:
        raise SystemExit(f"{out}/results.csv exists; choose a new --out or pass --overwrite")
    if args.no_ocr and args.no_save_images:
        raise SystemExit("--no-ocr with --no-save-images would produce nothing useful")

    ocr_cfg = load_ocr_config(args.ocr_config)
    try:
        tess = tesseract_info(ocr_cfg)
    except TesseractError as exc:
        if not args.no_ocr:
            print(f"[ocr253] Tesseract check failed:\n{exc}\n"
                  "(--no-ocr runs the preprocessing part without Tesseract)", file=sys.stderr)
            return 2
        tess = {"check_error": str(exc)}

    methods_path = Path(args.methods_config)
    method_specs = json.loads(methods_path.read_text(encoding="utf-8"))["methods"]
    for spec in method_specs:
        if spec["method"] not in METHODS:
            raise SystemExit(f"unknown method {spec['method']!r}; known: {sorted(METHODS)}")

    items = _load_items(args)
    (out / "ocr").mkdir(parents=True, exist_ok=True)
    tmpdir = None
    if args.no_save_images:
        tmpdir = tempfile.TemporaryDirectory()
        img_dir = Path(tmpdir.name)
    else:
        img_dir = out / "prepared"
        img_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict] = []
    inputs = []
    stderr_log = {}
    for item in items:
        crop = parse_crop(item["crop"])
        rgb = load_rgb(item["image_path"], crop)
        reference = Path(item["transcript_path"]).read_text(encoding="utf-8")
        inputs.append({
            "image_id": item["image_id"],
            "image_path": _rel(item["image_path"]),
            "image_sha256": _sha256(item["image_path"]),
            "transcript_path": _rel(item["transcript_path"]),
            "transcript_sha256": _sha256(item["transcript_path"]),
            "crop": item["crop"],
            "prepared_size_wh": [int(rgb.shape[1]), int(rgb.shape[0])],
        })
        item_rows = []
        for spec in method_specs:
            label = spec.get("label", spec["method"])
            params = copy.deepcopy(spec.get("params", {}))
            row = {k: item.get(k, "") for k in ("image_id", "page_id", "source", "condition", "split")}
            row.update({"method": spec["method"], "method_label": label})
            if params.get("psf") == "known":
                if not item["psf"]:
                    row.update(status="skipped: no known PSF for this image",
                               params=json.dumps(params, sort_keys=True))
                    item_rows.append(row)
                    continue
                params["psf"] = json.loads(item["psf"])
            row["params"] = json.dumps(params, sort_keys=True)
            stem = f"{item['image_id']}__{label}"
            try:
                t0, c0 = time.perf_counter(), time.process_time()
                gray = METHODS[spec["method"]](rgb, **params)
                row["method_wall_ms"] = (time.perf_counter() - t0) * 1000.0
                row["method_cpu_ms"] = (time.process_time() - c0) * 1000.0
                if isinstance(gray, tuple):
                    gray, info = gray
                    row["method_info"] = json.dumps(info, sort_keys=True)
                prepared = img_dir / f"{stem}.png"
                Image.fromarray(to_uint8(gray)).save(prepared)
                if args.no_ocr:
                    row["status"] = "ocr_not_run"
                    row["prepared_image"] = f"prepared/{stem}.png"
                    item_rows.append(row)
                    continue
                text, err, row["ocr_wall_ms"] = run_tesseract(prepared, ocr_cfg)
                if err.strip():
                    stderr_log[stem] = err.strip()
                (out / "ocr" / f"{stem}.txt").write_text(text, encoding="utf-8")
                row.update(score(reference, text))
                row["status"] = "ok"
                row["ocr_text"] = f"ocr/{stem}.txt"
                row["prepared_image"] = "" if args.no_save_images else f"prepared/{stem}.png"
            except Exception as exc:  # keep going; the failure is recorded in the row
                row["status"] = f"error: {type(exc).__name__}: {exc}".replace("\n", " ")[:300]
            item_rows.append(row)

        base = next((r for r in item_rows if r["method"] == "untreated" and r["status"] == "ok"), None)
        for r in item_rows:
            if base is not None and r["status"] == "ok":
                r["delta_cer_vs_untreated"] = r["cer"] - base["cer"]
                r["delta_wer_vs_untreated"] = r["wer"] - base["wer"]
            shown = f"CER={r['cer']:.4f} WER={r['wer']:.4f}" if r["status"] == "ok" else r["status"]
            if "method_wall_ms" in r:
                shown += f"  method {r['method_wall_ms']:.0f} ms"
            print(f"{r['image_id']:<28} {r['method_label']:<18} {shown}")
        rows.extend(item_rows)

    if tmpdir is not None:
        tmpdir.cleanup()

    with (out / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=RESULT_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            rec = dict(r)
            for k in ("cer", "wer", "delta_cer_vs_untreated", "delta_wer_vs_untreated"):
                if isinstance(rec.get(k), float):
                    rec[k] = f"{rec[k]:.6f}"
            for k in ("method_wall_ms", "method_cpu_ms", "ocr_wall_ms"):
                if isinstance(rec.get(k), float):
                    rec[k] = f"{rec[k]:.1f}"
            w.writerow(rec)

    summary = _summarize(rows)
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SUMMARY_FIELDS)
        w.writeheader()
        w.writerows(summary)

    import PIL
    info = {
        "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "argv": ["python3", "-m", "ocr253.run"] + (argv if argv is not None else sys.argv[1:]),
        "ocr253_version": __version__,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "pillow": PIL.__version__,
        "platform": platform.platform(),
        "tesseract": tess,
        "ocr_config": {k: v for k, v in ocr_cfg.items() if k != "_path"},
        "ocr_config_path": _rel(ocr_cfg["_path"]),
        "tesseract_command_template": " ".join(build_command(ocr_cfg, "<prepared.png>")),
        "methods_config_path": _rel(methods_path),
        "methods": method_specs,
        "shared_prep": f"EXIF transpose -> crop -> RGB -> luma {LUMA_WEIGHTS} -> float; "
                       "method -> round/clip uint8 PNG",
        "normalization": NORMALIZATION,
        "metrics": "CER = char Levenshtein / ref chars (spaces count); "
                   "WER = word Levenshtein / ref words; pooled = sum edits / sum ref length",
        "manifest": ({"path": _rel(args.manifest), "sha256": _sha256(Path(args.manifest))}
                     if args.manifest else None),
        "inputs": inputs,
        "tesseract_stderr": stderr_log,
    }
    (out / "run_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")

    print(f"\n{'source':<10} {'method':<18} {'n':>3} {'pooledCER':>10} {'pooledWER':>10} "
          f"{'worse':>6} {'better':>7} {'method_ms':>10} {'ocr_ms':>8}")
    for s in summary:
        if s["n_ok"]:
            print(f"{s['source']:<10} {s['method_label']:<18} {s['n_ok']:>3} {s['pooled_cer']:>10} "
                  f"{s['pooled_wer']:>10} {s['n_cer_worse_than_untreated']:>6} "
                  f"{s['n_cer_better_than_untreated']:>7} {s['mean_method_wall_ms']:>10} "
                  f"{s['mean_ocr_wall_ms']:>8}")
        else:
            print(f"{s['source']:<10} {s['method_label']:<18}   0  (skipped={s['n_skipped']}, "
                  f"error={s['n_error']}, ocr_not_run={s['n_ocr_not_run']}, "
                  f"method_ms={s.get('mean_method_wall_ms', '')})")
    print(f"\nwrote {_rel(out)}/results.csv, summary.csv, run_info.json")
    return 0 if all(not r["status"].startswith("error") for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
