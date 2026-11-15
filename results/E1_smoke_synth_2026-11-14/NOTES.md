# E1 smoke test, synthetic page, 2026-11-14 — OCR run

- Input: `data/synthetic/pilot_v1/syn_p001_clear.png` (synthetic, not a real capture) + `syn_p001.txt` (139 words, 885 normalized characters; known by construction).
- Environment: conda env `ece253-ocr` (`environment.yml`): Tesseract 5.5.4, Leptonica 1.87.0, `eng.traineddata` 4,113,088 bytes, sha256 `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`; Python 3.11.18, numpy 2.4.6, Pillow 13.0.0; macOS 26.3 arm64 (M1).
- OCR: `tesseract <prepared.png> stdout -l eng --oem 1 --psm 6 --dpi 300 -c thresholding_method=0`, env `OMP_THREAD_LIMIT=1 KMP_WARNINGS=0`. No Tesseract stderr.
- Result (Untreated): **CER 0.0011** (1 / 885), **WER 0.0072** (1 / 139). The only error is `is` → `1s` in line 7. Method time 42 ms, OCR wall time 0.8–1.4 s.
- Command:

```bash
conda activate ece253-ocr
python -m ocr253.run --image data/synthetic/pilot_v1/syn_p001_clear.png \
    --ref data/synthetic/pilot_v1/syn_p001.txt --image-id syn_p001_clear --page-id syn_p001 \
    --source synthetic --condition clear --split pilot --out results/E1_smoke_synth_2026-11-14
```

- Still needed: the same run on a real clear capture (JPEG, EXIF orientation, crop coordinates, human-checked transcript).
