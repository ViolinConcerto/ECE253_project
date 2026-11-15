"""Background noise estimation and noise -> setting maps (ocr253.noise)."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from ocr253.methods import untreated, wiener
from ocr253.noise import amount_for_sigma, estimate_noise, k_for_sigma


def circles_page(size=640, seed=0):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    img = np.full((size, size), 230.0)
    for _ in range(120):
        cy, cx, r = rng.integers(20, size - 20), rng.integers(20, size - 20), rng.integers(5, 10)
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = 30.0
    return img


class TestEstimate(unittest.TestCase):
    def test_flat_noise(self):
        rng = np.random.default_rng(1)
        for sigma in (1.0, 3.0, 8.0):
            g = 200.0 + rng.normal(0, sigma, (512, 512))
            est = estimate_noise(g)
            self.assertAlmostEqual(est["sigma"] / sigma, 1.0, delta=0.05)

    def test_text_like_page(self):
        rng = np.random.default_rng(2)
        for sigma in (1.0, 4.0):
            est = estimate_noise(circles_page() + rng.normal(0, sigma, (640, 640)))
            self.assertAlmostEqual(est["sigma"] / sigma, 1.0, delta=0.10)

    def test_too_small_or_no_background(self):
        self.assertIsNone(estimate_noise(np.full((40, 40), 200.0))["sigma"])
        checker = np.where((np.indices((512, 512)) // 6).sum(0) % 2 == 0, 30.0, 230.0)
        est = estimate_noise(checker)
        self.assertIsNone(est["sigma"])
        self.assertIn("background tiles", est["reason"])


class TestMaps(unittest.TestCase):
    NM = {"K": {"K_floor": 0.01, "sigma_knee": 4.0, "sigma_hat_range": [0.5, 8.0]},
          "unsharp_amount": {"sigma_hat": [0.5, 2.0, 8.0], "amount": [2.0, 1.0, 0.0],
                             "sigma_hat_range": [0.5, 8.0]}}

    def test_k_knee_rule(self):
        self.assertAlmostEqual(k_for_sigma(1.0, self.NM), 0.01)
        self.assertAlmostEqual(k_for_sigma(4.0, self.NM), 0.01)
        self.assertAlmostEqual(k_for_sigma(8.0, self.NM), 0.04)
        self.assertAlmostEqual(k_for_sigma(20.0, self.NM), 0.04)  # clamped, no extrapolation

    def test_psf_family_and_v2_rule(self):
        from ocr253.noise import psf_family
        fams = [psf_family(p) for p in (None, {"type": "disk", "radius": 3},
                                        {"type": "motion", "length": 9, "angle_deg": 170},
                                        {"type": "motion", "length": 9, "angle_deg": 80},
                                        {"type": "motion", "length": 9, "angle_deg": 30})]
        self.assertEqual(fams, ["none", "disk", "motion_h", "motion_v", "motion_d"])
        nm2 = {"K": {"sigma_hat_range": [0.5, 8.0], "families": {
            "all": {"K_floor": 0.01, "sigma_knee": 4.0},
            "motion_h": {"K_floor": 0.01, "sigma_knee": 8.0},
            "disk": {"form": "table", "sigma_hat": [1.0, 8.0], "K_best": [0.01, 0.1]}}}}
        h = {"type": "motion", "length": 15, "angle_deg": 0}
        d = {"type": "motion", "length": 15, "angle_deg": 45}
        self.assertAlmostEqual(k_for_sigma(8.0, nm2, h), 0.01)       # own family: knee at 8
        self.assertAlmostEqual(k_for_sigma(8.0, nm2, d), 0.04)       # no motion_d entry -> "all"
        self.assertAlmostEqual(k_for_sigma(8.0, nm2, {"type": "disk", "radius": 3}), 0.1)  # table form

    def test_amount_interpolation(self):
        self.assertAlmostEqual(amount_for_sigma(0.1, self.NM), 2.0)
        self.assertAlmostEqual(amount_for_sigma(5.0, self.NM), 0.5)
        self.assertAlmostEqual(amount_for_sigma(99.0, self.NM), 0.0)

    def test_auto_falls_back_to_untreated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nm.json"
            path.write_text(json.dumps(self.NM))
            checker = np.where((np.indices((256, 256)) // 6).sum(0) % 2 == 0, 30, 230).astype(np.uint8)
            rgb = np.repeat(checker[..., None], 3, axis=2)
            out, info = wiener(rgb, {"type": "disk", "radius": 3}, "auto", noise_map=str(path))
            self.assertFalse(info["applied"])
            self.assertIn("fallback", info)
            self.assertTrue(np.array_equal(out, untreated(rgb)))


if __name__ == "__main__":
    unittest.main()
