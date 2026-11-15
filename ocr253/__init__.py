"""ECE 253 shared OCR evaluation (E1) and preprocessing baselines.

Pipeline for every branch:
    load_rgb (EXIF orientation + shared crop) -> method(rgb) -> gray float
    -> uint8 PNG -> Tesseract (configs/ocr_pilot.json) -> normalized CER/WER

Entry point: ``python3 -m ocr253.run --help``.
"""

__version__ = "0.1.0"
