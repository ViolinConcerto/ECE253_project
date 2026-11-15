# B1 fixed baselines, synthetic blur set, 2026-11-13 — OCR NOT RUN

Images: `data/synthetic/pilot_v1` (source=synthetic, split=pilot): clear, disk r=3, disk r=5, motion 15 px at 0°, motion 15 px at 45° (all with noise σ=2), and disk r=5 with noise σ=6. Seeds 253–258.
Methods (`configs/b1_fixed_baselines.json`): untreated; unsharp σ=2, amount=1; wiener_fixed (disk r=3, K=0.01); wiener_known_psf (true PSF, K=0.01, synthetic implementation check only).

CER/WER columns are empty because Tesseract was not available (`status=ocr_not_run`). The values below are **image-domain** indicators from `image_quality.csv`, not OCR results.

| condition | metric | untreated | unsharp | wiener_fixed | wiener_known_psf |
| --- | --- | --- | --- | --- | --- |
| clear | MAE vs GT | 1.1 | 7.4 | **26.4** | – |
| clear | out-of-range px | 0.000 | 0.164 | **0.201** | – |
| defocus r3 | MAE | 10.7 | 10.0 | 8.7 | 8.7 (same PSF) |
| defocus r5 | MAE | 15.9 | 16.1 | 18.8 | 12.1 |
| motion 15 @0° | MAE | 16.7 | 18.5 | 26.2 | 10.8 |
| motion 15 @45° | MAE | 17.4 | 18.5 | 23.1 | 13.8 |
| defocus r5, σ=6 | background std | 4.0 | 7.9 | **12.1** | 9.4 |

Observed (visual and numeric; montages are `compare_*.png`):
- Ringing: wiener_fixed on the clear page produces strong multi-contour ringing around every glyph. This is the main risk for clear-image regression. Unsharp adds bright halos (overshoot) but keeps glyph shapes.
- PSF mismatch: wiener_fixed (disk r=3) does not help r=5 defocus or 15 px motion, and adds ripples. The known-PSF Wiener restores all of them, but leaves faint ghost copies of the text displaced along the motion direction for the 45° case.
- Noise amplification: every deblur method raises background std, by about ×1.9 for unsharp and about ×3.1 for wiener_fixed at both noise levels.
- Whether these artifacts raise CER is **not yet known**; re-run with OCR to measure it.

Re-run with OCR (new folder):
```bash
python3 -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv \
    --methods-config configs/b1_fixed_baselines.json --out results/B1_fixed_synth_<date>
python3 -m ocr253.compare --run results/B1_fixed_synth_<date> \
    --groundtruth data/synthetic/pilot_v1/syn_p001_groundtruth.png --bg-box 20,10,2120,90 \
    --methods untreated,unsharp,wiener_fixed,wiener_known_psf \
    --example syn_p001_defocus_r5 --example syn_p001_clear --example syn_p001_motion_l15_a45 \
    --example syn_p001_defocus_r5_noise6 --example-box 100,90,1100,330
```
