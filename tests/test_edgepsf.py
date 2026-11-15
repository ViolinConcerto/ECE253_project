"""Edge-width PSF estimation (ocr253.edgepsf) on a font-free test pattern."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ocr253.edgepsf import match_signature, measure_edge_widths
from ocr253.methods import untreated, wiener_edge
from ocr253.psf import convolve, make_psf
from ocr253.run import main as run_main


def circles(n=60, size=320, seed=0):
    """Dark filled circles on a light background: edges in every direction."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    img = np.full((size, size), 230.0)
    for _ in range(n):
        cy, cx, r = rng.integers(30, size - 30), rng.integers(30, size - 30), rng.integers(7, 13)
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = 30.0
    return img


class TestMeasure(unittest.TestCase):
    def setUp(self):
        self.sharp = circles()

    def test_defocus_widens_all_buckets(self):
        w0 = np.array(measure_edge_widths(self.sharp)["widths"])
        w2 = np.array(measure_edge_widths(convolve(self.sharp, make_psf({"type": "disk", "radius": 2})))["widths"])
        w4 = np.array(measure_edge_widths(convolve(self.sharp, make_psf({"type": "disk", "radius": 4})))["widths"])
        self.assertTrue(np.all(w2 > w0 + 0.3) and np.all(w4 > w2 + 0.3), (w0, w2, w4))

    def test_motion_widens_its_own_direction(self):
        for angle, bucket, ortho in ((0, 0, 2), (90, 2, 0), (45, 1, 3), (135, 3, 1)):
            blurred = convolve(self.sharp, make_psf({"type": "motion", "length": 9, "angle_deg": angle}))
            w = measure_edge_widths(blurred)["widths"]
            self.assertGreater(w[bucket], w[ortho] + 2.0, (angle, w))


class TestMatch(unittest.TestCase):
    LUT = {"entries": [
        {"psf": {"type": "none"}, "widths": [2, 2, 2, 2]},
        {"psf": {"type": "disk", "radius": 3}, "widths": [4, 4, 4, 4]},
        {"psf": {"type": "motion", "length": 9, "angle_deg": 0}, "widths": [6, 3, 2, 3]},
    ]}

    def test_nearest_entry(self):
        self.assertEqual(match_signature([2.1, 2, 1.9, 2], self.LUT)["psf"]["type"], "none")
        self.assertEqual(match_signature([4, 4.2, 3.9, 4], self.LUT)["psf"]["type"], "disk")
        self.assertEqual(match_signature([5.5, 3, 2.1, 3.2], self.LUT)["psf"]["type"], "motion")

    def test_missing_buckets(self):
        # an empty bucket is ignored; no usable bucket at all -> "none" fallback
        self.assertEqual(match_signature([4, float("nan"), 4, 4], self.LUT)["psf"]["type"], "disk")
        out = match_signature([float("nan")] * 4, self.LUT)
        self.assertEqual(out["psf"]["type"], "none")


class TestWienerEdgeGating(unittest.TestCase):
    def test_none_estimate_passes_image_through_and_is_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            lut = {"measure_params": {}, "entries": [{"psf": {"type": "none"}, "widths": [2, 2, 2, 2]}]}
            (tmp / "lut.json").write_text(json.dumps(lut))
            rgb = np.repeat(circles(size=200)[..., None], 3, axis=2).astype(np.uint8)
            out, info = wiener_edge(rgb, str(tmp / "lut.json"), 0.01)
            self.assertFalse(info["applied"])
            self.assertTrue(np.array_equal(out, untreated(rgb)))

            Image.fromarray(rgb).save(tmp / "img.png")
            (tmp / "ref.txt").write_text("x\n")
            (tmp / "m.json").write_text(json.dumps({"methods": [
                {"label": "wiener_edge", "method": "wiener_edge",
                 "params": {"lut": str(tmp / "lut.json"), "K": 0.01}}]}))
            self.assertEqual(run_main(["--image", str(tmp / "img.png"), "--ref", str(tmp / "ref.txt"),
                                       "--methods-config", str(tmp / "m.json"),
                                       "--out", str(tmp / "out"), "--no-ocr"]), 0)
            row = next(csv.DictReader((tmp / "out" / "results.csv").open()))
            self.assertEqual(json.loads(row["method_info"])["psf"], {"type": "none"})


if __name__ == "__main__":
    unittest.main()
