"""Tesseract CLI with recorded English-model hash and saved raw TXT/TSV."""

from pathlib import Path
import csv, hashlib, os, re, subprocess, time
from PIL import Image
from .io import ROOT, load, sha


def stored_path(path):
    path = Path(path).resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def config():
    return load(ROOT / "configs/ocr.json")


def preflight(allow_engine_drift=False):
    cfg = config()
    exe = cfg["tesseract_cmd"]
    env = {**os.environ, **cfg["env"]}
    proc = subprocess.run([exe, "--version"], capture_output=True, env=env, check=True)
    version = (proc.stdout + proc.stderr).decode("utf8", "replace").splitlines()[0]
    langs = subprocess.run(
        [exe, "--list-langs"], capture_output=True, env=env, check=True
    )
    message = (langs.stdout + langs.stderr).decode("utf8", "replace")
    match = re.search(r'"([^"]+)"', message)
    if not match:
        raise RuntimeError("Cannot locate tessdata; check tesseract --list-langs")
    model = Path(match.group(1)) / (cfg["lang"] + ".traineddata")
    digest = sha(model)
    if not allow_engine_drift and (
        version != cfg["expected_version"] or digest != cfg["expected_model_sha256"]
    ):
        raise RuntimeError(
            f"OCR engine/model drift: {version}, eng sha256={digest}. Activate the pinned environment."
        )
    return dict(
        version_line=version,
        model_sha256=digest,
        model_path=str(model),
        expected_match=version == cfg["expected_version"]
        and digest == cfg["expected_model_sha256"],
    )


def recognize(pixels, folder, stem="output", native_sauvola=False):
    cfg = config()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    image = folder / (stem + ".png")
    base = folder / stem
    Image.fromarray(pixels).save(image)
    variables = dict(cfg["config_vars"])
    if native_sauvola:
        variables.update(
            thresholding_method="2",
            thresholding_window_size=".33",
            thresholding_kfactor=".34",
            tessedit_write_images="1",
        )
    cmd = [
        cfg["tesseract_cmd"],
        str(image),
        str(base),
        "-l",
        cfg["lang"],
        "--oem",
        str(cfg["oem"]),
        "--psm",
        str(cfg["psm"]),
        "--dpi",
        str(cfg["dpi"]),
    ]
    for key, value in variables.items():
        cmd += ["-c", key + "=" + str(value)]
    cmd += ["txt", "tsv"]
    start = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, env={**os.environ, **cfg["env"]})
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode("utf8", "replace"))
    with base.with_suffix(".tsv").open(newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    words = [
        (float(r["conf"]), len(r["text"].strip()))
        for r in rows
        if r.get("text", "").strip() and float(r.get("conf", -1)) >= 0
    ]
    confidence = (
        sum(c * max(1, n) for c, n in words) / sum(max(1, n) for c, n in words)
        if words
        else -100.0
    )
    result = dict(
        confidence=confidence,
        ocr_ms=(time.perf_counter() - start) * 1000,
        ocr_text=stored_path(base.with_suffix(".txt")),
        ocr_tsv=stored_path(base.with_suffix(".tsv")),
        ocr_sha256=sha(base.with_suffix(".txt")),
        stderr=proc.stderr.decode("utf8", "replace"),
        prepared_image=stored_path(image),
        prepared_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),
    )
    if native_sauvola:
        files = list(folder.glob(stem + "*.tif"))
        if len(files) != 1:
            raise RuntimeError("Expected one Tesseract internal Sauvola image")
        result["internal_binary_image"] = stored_path(files[0])
    return result
