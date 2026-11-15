"""Shared image preparation (E1).

Every branch starts from the same RGB crop and the same luma conversion.
"Untreated" is exactly ``to_gray(load_rgb(path, crop))`` with no enhancement.
"""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

# ITU-R BT.601 luma, the same weights Pillow uses for convert("L").
LUMA_WEIGHTS = (0.299, 0.587, 0.114)

Crop = Tuple[int, int, int, int]


def parse_crop(text: Optional[str]) -> Optional[Crop]:
    """Parse "x0,y0,x1,y1" (pixels, x1/y1 exclusive). Empty or None means no crop."""
    if text is None or str(text).strip() == "":
        return None
    parts = [int(round(float(p))) for p in str(text).replace(" ", "").split(",")]
    if len(parts) != 4:
        raise ValueError(f"crop must be x0,y0,x1,y1, got {text!r}")
    x0, y0, x1, y1 = parts
    if x1 <= x0 or y1 <= y0:
        raise ValueError(f"crop must satisfy x1>x0 and y1>y0, got {text!r}")
    return x0, y0, x1, y1


def load_rgb(path, crop: Optional[Crop] = None) -> np.ndarray:
    """Load an image as uint8 RGB (H, W, 3).

    EXIF orientation is applied first, so crop coordinates refer to the image
    as it is displayed (upright), not the raw sensor orientation.
    """
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
        if crop is not None:
            x0, y0, x1, y1 = crop
            if x0 < 0 or y0 < 0 or x1 > im.width or y1 > im.height:
                raise ValueError(
                    f"crop {crop} is outside the {im.width}x{im.height} image {path}"
                )
            im = im.crop(crop)
        return np.array(im, dtype=np.uint8)


def to_gray(rgb: np.ndarray) -> np.ndarray:
    """Shared luma conversion: uint8 RGB -> float32 gray in [0, 255].

    Integer numerator / 1000 is exact and correctly rounded on every platform,
    so Untreated inputs are bit-identical across numpy/BLAS builds (a float32
    matmul differed by +-1 gray level on a few hundred pixels between
    numpy 2.0.2 and 2.4.6).
    """
    if rgb.ndim == 2:
        return rgb.astype(np.float32)
    r, g, b = (rgb[..., i].astype(np.int32) for i in range(3))
    return ((299 * r + 587 * g + 114 * b) / 1000.0).astype(np.float32)


def to_uint8(gray: np.ndarray) -> np.ndarray:
    """Round and clip a float gray image to uint8 for OCR / saving."""
    return np.clip(np.rint(gray), 0, 255).astype(np.uint8)
