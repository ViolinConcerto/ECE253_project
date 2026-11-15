"""Tesseract CLI wrapper with the shared configuration (E1).

The CLI is called directly (no pytesseract) so the exact command line can be
logged and copied. Settings come from configs/ocr_pilot.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OCR_CONFIG = REPO_ROOT / "configs" / "ocr_pilot.json"

INSTALL_HINT = (
    "Tesseract 5.x not found. Install it, then re-run:\n"
    "  any OS (recommended, same version for everyone):\n"
    "          conda env create -f environment.yml && conda activate ece253-ocr\n"
    "          (or: micromamba create -f environment.yml)  -> conda-forge tesseract 5.5.4\n"
    "  macOS : brew install tesseract   (Apple Silicon: use the native /opt/homebrew brew;\n"
    "          an Intel /usr/local brew under Rosetta builds ~60 deps from source)\n"
    "  Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-eng   (24.04 ships 5.3.4)\n"
    "  Windows: UB-Mannheim installer, then add it to PATH or set\n"
    "           \"tesseract_cmd\" in the OCR config to the full path of tesseract.exe\n"
    "Check with: tesseract --version && tesseract --list-langs   (needs 'eng')"
)


class TesseractError(RuntimeError):
    pass


def load_ocr_config(path=None) -> Dict:
    path = Path(path) if path else DEFAULT_OCR_CONFIG
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["_path"] = str(path)
    return cfg


def _env(cfg: Dict) -> Dict[str, str]:
    env = dict(os.environ)
    env.update({k: str(v) for k, v in cfg.get("env", {}).items()})
    return env


def build_command(cfg: Dict, image_path) -> List[str]:
    cmd = [
        cfg.get("tesseract_cmd", "tesseract"),
        str(image_path),
        "stdout",
        "-l", cfg["lang"],
        "--oem", str(cfg["oem"]),
        "--psm", str(cfg["psm"]),
    ]
    if cfg.get("dpi"):
        cmd += ["--dpi", str(cfg["dpi"])]
    for key, value in cfg.get("config_vars", {}).items():
        cmd += ["-c", f"{key}={value}"]
    return cmd


def _run(cmd: List[str], cfg: Dict) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, env=_env(cfg))
    except FileNotFoundError as exc:
        raise TesseractError(f"{exc}\n{INSTALL_HINT}") from exc


def tesseract_info(cfg: Dict) -> Dict:
    """Version, tessdata location and model hash; raises if unusable."""
    exe = cfg.get("tesseract_cmd", "tesseract")
    ver = _run([exe, "--version"], cfg)
    version_text = (ver.stdout + ver.stderr).decode("utf-8", "replace").strip()
    first = version_text.splitlines()[0] if version_text else ""
    m = re.search(r"tesseract\s+v?(\d+)\.(\d+)\.?(\d*)", first, re.I)
    if not m:
        raise TesseractError(f"cannot parse tesseract version from: {first!r}")
    major = int(m.group(1))
    want = cfg.get("require_major_version")
    if want is not None and major != int(want):
        raise TesseractError(f"need Tesseract {want}.x, found {first!r}")

    langs = _run([exe, "--list-langs"], cfg)
    lang_text = (langs.stdout + langs.stderr).decode("utf-8", "replace")
    m_dir = re.search(r'"([^"]+)"', lang_text)
    tessdata = Path(m_dir.group(1)) if m_dir else None
    available = [ln.strip() for ln in lang_text.splitlines()[1:] if ln.strip()]
    if cfg["lang"] not in available:
        raise TesseractError(
            f"language '{cfg['lang']}' missing; available={available} in {tessdata}.\n"
            "Install eng.traineddata (brew install tesseract / apt install tesseract-ocr-eng)."
        )
    model = {}
    if tessdata is not None:
        f = tessdata / f"{cfg['lang']}.traineddata"
        if f.exists():
            model = {
                "path": str(f),
                "bytes": f.stat().st_size,
                "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
            }
    return {
        "version_line": first,
        "version_full": version_text,
        "tessdata_dir": str(tessdata) if tessdata else None,
        "languages": available,
        "model": model,
    }


def run_tesseract(image_path, cfg: Dict) -> Tuple[str, str, float]:
    """OCR one image file. Returns (raw_text, stderr, wall_ms)."""
    cmd = build_command(cfg, image_path)
    t0 = time.perf_counter()
    proc = _run(cmd, cfg)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    stderr = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise TesseractError(f"tesseract failed ({proc.returncode}): {' '.join(cmd)}\n{stderr}")
    return proc.stdout.decode("utf-8", "replace"), stderr, wall_ms
