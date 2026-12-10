"""PSNR and fixed 7x7 SSIM on ideal or reference-only registered images."""

import json, math
import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity
from .io import ROOT
from .prep import load_rgb, to_gray, to_uint8


class Reference:
    def __init__(self, item):
        self.photo = item["dataset"] in ["photographs", "smartdoc"]
        if self.photo:
            self.reference = np.asarray(Image.open(ROOT / item["reference_image"]))
            self.valid = np.asarray(Image.open(ROOT / item["valid_mask"])) > 0
            self.text = (
                np.asarray(Image.open(ROOT / item["text_mask"])) > 0
            ) & self.valid
            self.registration_ok = json.loads(item["registration"])["ok"]
            if not self.registration_ok and item["dataset"] != "smartdoc":
                raise RuntimeError("Reference registration rejected")
        else:
            self.reference = to_uint8(
                to_gray(
                    load_rgb(ROOT / "data/rendered" / (item["page_id"] + "_clean.png"))
                )
            )
            midpoint = (
                float(to_gray(np.array([[[238, 234, 226]]], np.uint8))[0, 0])
                + float(to_gray(np.array([[[32, 30, 36]]], np.uint8))[0, 0])
            ) / 2
            ys, xs = np.nonzero(self.reference < midpoint)
            self.roi = (
                max(0, int(ys.min()) - 8),
                min(self.reference.shape[0], int(ys.max()) + 9),
                max(0, int(xs.min()) - 8),
                min(self.reference.shape[1], int(xs.max()) + 9),
            )

    def measure(self, pixels):
        if self.photo and not self.registration_ok:
            return dict(
                mse=None, psnr_db=None, psnr_infinite=False, ssim=None, text_ssim=None
            )
        diff = self.reference.astype(np.float64) - pixels
        ssim, field = structural_similarity(
            self.reference, pixels, data_range=255, win_size=7, full=True
        )
        if self.photo:
            mse = float(np.mean(diff[self.valid] ** 2))
            ssim = float(field[self.valid].mean())
            text_ssim = float(field[self.text].mean())
        else:
            mse = float(np.mean(diff**2))
            y0, y1, x0, x1 = self.roi
            text_ssim = float(
                field[
                    max(3, y0) : min(self.reference.shape[0] - 3, y1),
                    max(3, x0) : min(self.reference.shape[1] - 3, x1),
                ].mean()
            )
        return dict(
            mse=mse,
            psnr_db=None if mse == 0 else 10 * math.log10(255**2 / mse),
            psnr_infinite=mse == 0,
            ssim=float(ssim),
            text_ssim=text_ssim,
        )
