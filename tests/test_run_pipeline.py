"""End-to-end checks of the shared entry point.

* --no-ocr path: always runs (no Tesseract needed).
* OCR smoke test: runs only when `tesseract` is on PATH; the synthetic clear
  page must come back almost perfectly (CER < 2%).
"""

import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ocr253.run import main as run_main

REPO = Path(__file__).resolve().parents[1]
SYN = REPO / "data" / "synthetic" / "pilot_v1"


class TestRunNoOcr(unittest.TestCase):
    def test_untreated_prepared_image_is_shared_luma_crop(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            rgb = np.random.default_rng(0).integers(0, 256, (60, 80, 3), dtype=np.uint8)
            Image.fromarray(rgb).save(tmp / "img.png")
            (tmp / "ref.txt").write_text("hello world\n", encoding="utf-8")
            code = run_main(["--image", str(tmp / "img.png"), "--ref", str(tmp / "ref.txt"),
                             "--crop", "10,5,70,45", "--out", str(tmp / "out"), "--no-ocr"])
            self.assertEqual(code, 0)
            with (tmp / "out" / "results.csv").open() as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "ocr_not_run")
            prepared = np.asarray(Image.open(tmp / "out" / rows[0]["prepared_image"]))
            expected = np.asarray(Image.fromarray(rgb[5:45, 10:70]).convert("L"))
            self.assertEqual(prepared.shape, (40, 60))
            self.assertLessEqual(np.abs(prepared.astype(int) - expected).max(), 1)
            info = json.loads((tmp / "out" / "run_info.json").read_text())
            self.assertEqual(info["inputs"][0]["crop"], "10,5,70,45")


@unittest.skipUnless(shutil.which("tesseract"), "tesseract not on PATH")
class TestRunOcrSmoke(unittest.TestCase):
    def test_synthetic_clear_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Generate a private fixture: clone excludes PNGs, and regenerating
            # pilot_v1 in place would overwrite teammates' recorded data metadata.
            from ocr253.synth import PASSAGE, render_page, capture_rgb
            lines, coverage, _ = render_page(PASSAGE)
            image = Path(tmp) / "clear.png"
            ref = Path(tmp) / "reference.txt"
            Image.fromarray(capture_rgb(coverage, None, 2, np.random.default_rng(253))).save(image)
            ref.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out = Path(tmp) / "out"
            code = run_main(["--image", str(image),
                             "--ref", str(ref),
                             "--source", "synthetic", "--out", str(out)])
            self.assertEqual(code, 0)
            with (out / "results.csv").open() as fh:
                row = next(csv.DictReader(fh))
            self.assertEqual(row["status"], "ok")
            self.assertLess(float(row["cer"]), 0.02)


if __name__ == "__main__":
    unittest.main()
