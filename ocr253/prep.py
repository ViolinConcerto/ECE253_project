"""EXIF-aware RGB loading and deterministic grayscale preparation."""

import numpy as np
from PIL import Image, ImageOps


def load_rgb(path) -> np.ndarray:
    """Load the complete, oriented input as uint8 RGB."""
    with Image.open(path) as image:
        return np.array(ImageOps.exif_transpose(image).convert("RGB"), dtype=np.uint8)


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
