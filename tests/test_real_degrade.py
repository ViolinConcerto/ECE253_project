"""real20 generator: stable seeds, untouched originals, order-independent output."""

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ocr253.real_degrade import derive_seed, main as rd_main


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _make_inputs(root: Path):
    rng = np.random.default_rng(0)
    for n in (1, 2, 3):
        d = root / str(n)
        d.mkdir(parents=True)
        img = np.full((120, 160, 3), 220, np.uint8)
        for _ in range(30):
            y, x = rng.integers(5, 110), rng.integers(5, 140)
            img[y:y + 6, x:x + 12] = 30
        Image.fromarray(img).save(d / f"{n}.png")
        (d / f"{n}.txt").write_text(f"page {n} text\n", encoding="utf-8")


CFG = {
    "master_seed": 7, "text_scale": {"factor": 1.5},
    "conditions": [
        {"id": "C00", "name": "normal", "is_original": True, "ops": []},
        {"id": "C01", "name": "dim_shadow", "ops": [{"op": "l1_capture", "gain": 0.2, "read_sigma": 2.0,
                                                    "photon_scale": 4000, "shadow_strength": 0.55}]},
        {"id": "C02", "name": "shadow_blur", "ops": [{"op": "s1_shadow", "strength": 0.6},
                                                     {"op": "blur", "psf": {"type": "disk", "radius": 2},
                                                      "scale_with_text": True},
                                                     {"op": "gaussian_noise", "sigma": 2.0}]},
    ],
}


class TestRealDegrade(unittest.TestCase):
    def test_seed_depends_only_on_ids(self):
        a = derive_seed(1, "real_p01", "C01", "noise")
        self.assertEqual(a, derive_seed(1, "real_p01", "C01", "noise"))
        self.assertNotEqual(a, derive_seed(1, "real_p02", "C01", "noise"))
        self.assertNotEqual(a, derive_seed(1, "real_p01", "C02", "noise"))
        self.assertNotEqual(a, derive_seed(2, "real_p01", "C01", "noise"))

    def test_generate_copy_and_order_independence(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            _make_inputs(tmp / "in")
            before = {p.name: _sha(p) for p in (tmp / "in").rglob("*.*")}
            (tmp / "cfg.json").write_text(json.dumps(CFG))
            common = ["--config", str(tmp / "cfg.json"), "--input", str(tmp / "in"), "--workers", "2"]
            rd_main(["generate", *common, "--out", str(tmp / "full")])
            rd_main(["generate", *common, "--out", str(tmp / "one"), "--only", "real_p02"])
            self.assertEqual(before, {p.name: _sha(p) for p in (tmp / "in").rglob("*.*")})
            full = {r["image_id"]: r for r in csv.DictReader((tmp / "full" / "manifest.csv").open())}
            one = {r["image_id"]: r for r in csv.DictReader((tmp / "one" / "manifest.csv").open())}
            self.assertEqual(len(full), 9)
            for k, r in one.items():
                self.assertEqual(r["image_sha256"], full[k]["image_sha256"], k)
            orig = full["real_p01_normal"]
            self.assertEqual(orig["image_sha256"], _sha(tmp / "in" / "1" / "1.png"))
            self.assertEqual(_sha(tmp / "full" / "real_p01" / "real_p01.txt"), _sha(tmp / "in" / "1" / "1.txt"))
            psf = json.loads(full["real_p03_shadow_blur"]["psf"])
            self.assertAlmostEqual(psf["radius"], 3.0)
            rd_main(["check", "--out", str(tmp / "full"), "--config", str(tmp / "cfg.json")])
            report = json.loads((tmp / "full" / "check_report.json").read_text())
            self.assertTrue(report["ok"], report["problems"])


if __name__ == "__main__":
    unittest.main()
