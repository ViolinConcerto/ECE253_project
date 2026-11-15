"""Checks for shared prep, PSFs and the deblur baselines (no Tesseract needed)."""

import unittest

import numpy as np
from PIL import Image

from ocr253.methods import unsharp, untreated, wiener
from ocr253.prep import parse_crop, to_gray
from ocr253.psf import convolve, disk_psf, make_psf, motion_psf, wiener_deconvolve


class TestPrep(unittest.TestCase):
    def test_luma_matches_pillow_L(self):
        rng = np.random.default_rng(0)
        rgb = rng.integers(0, 256, size=(32, 48, 3), dtype=np.uint8)
        ours = to_gray(rgb)
        pil = np.asarray(Image.fromarray(rgb).convert("L"), dtype=np.float32)
        self.assertLessEqual(np.abs(ours - pil).max(), 1.0)

    def test_parse_crop(self):
        self.assertEqual(parse_crop("10, 20,110,220"), (10, 20, 110, 220))
        self.assertIsNone(parse_crop(""))
        with self.assertRaises(ValueError):
            parse_crop("5,5,1,1")


class TestPsf(unittest.TestCase):
    def test_normalized_odd_centered(self):
        for k in (disk_psf(3), disk_psf(5), motion_psf(15, 0), motion_psf(15, 45)):
            self.assertAlmostEqual(k.sum(), 1.0, places=12)
            self.assertEqual(k.shape[0] % 2, 1)
            self.assertEqual(k.shape[0], k.shape[1])
            # centroid at the center pixel
            yy, xx = np.indices(k.shape)
            c = k.shape[0] // 2
            self.assertAlmostEqual(float((k * yy).sum()), c, places=6)
            self.assertAlmostEqual(float((k * xx).sum()), c, places=6)

    def test_disk_symmetric_and_motion_direction(self):
        d = disk_psf(4)
        self.assertTrue(np.allclose(d, d.T) and np.allclose(d, d[::-1]))
        m = motion_psf(9, 0)
        c = m.shape[0] // 2
        self.assertAlmostEqual(float(m[c].sum()), 1.0, places=6)  # horizontal line

    def test_convolve_delta_is_identity(self):
        img = np.random.default_rng(1).random((40, 50))
        self.assertTrue(np.allclose(convolve(img, make_psf({"type": "delta"})), img))


class TestBaselines(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(2)
        sharp = np.full((96, 128), 0.9)
        for _ in range(40):  # random dark bars as a crude "text" stand-in
            y, x = rng.integers(8, 88), rng.integers(8, 116)
            sharp[y:y + 3, x:x + 10] = 0.1
        self.sharp = sharp

    def test_constant_image_unchanged(self):
        rgb = np.full((40, 40, 3), 180, dtype=np.uint8)
        self.assertTrue(np.allclose(unsharp(rgb, sigma=2.0, amount=1.0), 180.0, atol=1e-6))
        self.assertTrue(np.allclose(wiener(rgb, {"type": "disk", "radius": 3}, 0.01),
                                    180.0 / (1 + 0.01 / 1.0), atol=0.5))
        self.assertTrue(np.allclose(untreated(rgb), 180.0, atol=1e-4))

    def test_known_psf_wiener_reduces_error(self):
        # Noise-free, known PSF: restoration must clearly beat the blurred input,
        # including the non-axis-symmetric 45-degree motion PSF (boundary taper).
        for psf in (disk_psf(3), disk_psf(5), motion_psf(15, 0), motion_psf(15, 45)):
            blurred = convolve(self.sharp, psf)
            restored = wiener_deconvolve(blurred, psf, K=1e-3)
            err_blur = np.abs(blurred - self.sharp).mean()
            err_rest = np.abs(restored - self.sharp).mean()
            self.assertLess(err_rest, 0.6 * err_blur, msg=f"psf shape {psf.shape}")


if __name__ == "__main__":
    unittest.main()
