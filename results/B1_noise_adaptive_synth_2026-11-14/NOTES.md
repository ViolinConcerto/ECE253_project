# B1 adaptive step 2: settings driven by the background noise level — synthetic, 2026-11-14

## 1. Noise estimator (`ocr253/noise.py`, shared module)

The estimator first builds a coarse text mask: the σ=2-smoothed image darker than the tile background (90th percentile) by max(8, 10% of contrast), dilated by 3 px. It then uses 64×64 tiles with at least 25% unmasked pixels, and in each tile measures robust noise as 1.4826·median|L|/6 with the 3×3 filter [[1,-2,1],[-2,4,-2],[1,-2,1]]. The image estimate σ̂ is the median over tiles. With fewer than 4 background tiles the method falls back to Untreated and logs the reason, following the worklog's integration rule. L1 (noise-aware CLAHE) can reuse this module.

Accuracy on the evaluation page (`validation/noise_estimation.csv`; 6 noise levels × 5 blurs = 30 cases; never used for fitting): |relative error| median **0.9%**, max **4.4%**; at least 424 of 429 tiles usable; about 0.25 s per image. σ̂ is in luma gray levels: per-channel RGB noise s gives about 0.669 s.

## 2. Calibration: noise → K and unsharp amount (`configs/noise_map_synth_v1.json`)

Calibration uses the **calibration passage only** (`synth.PASSAGE_CALIB`), 6 noise levels (RGB σ 1–12) × 10 known blurs (5 disks, 5 motions), the true PSF, and the shared Tesseract setting (960 OCR runs, 406 s). For each noise level, the chosen value is the **least aggressive** one (largest K, smallest amount) whose mean CER is within 0.1 point of the best.

**Why OCR CER rather than an image metric:** the two image proxies disagreed with OCR by an order of magnitude.

| RGB σ (σ̂) | K by OCR CER | K by full-image MAE | K by Otsu binarization error |
| --- | --- | --- | --- |
| 1 (0.70) | 0.01 | 0.0032 | 0.0001 |
| 4 (2.68) | 0.01 | 0.01 | 0.0032 |
| 6 (4.02) | 0.01 | 0.01 | 0.0032 |
| 8 (5.33) | 0.01 | 0.0316 | 0.01 |
| 12 (7.76) | **0.0316** | 0.0316 | 0.01 |

Binarization error favored very small K, which OCR rejects (for example, CER 80% at K=0.0003, σ̂=4.0). It also favored the maximum unsharp amount, because halos never flip Otsu labels. MAE is dominated by background noise.

**K rule (used):** K = 0.01 × max(1, (σ̂ / 4.365)²). Wiener's noise-to-signal ratio grows with noise variance above a knee; the floor 0.01 is the OCR optimum for σ̂ ≤ 5.3, and the knee comes from the σ̂=7.76 level. Mean calibration CER at σ̂=7.76: K=0.01 → 3.0%, 0.0316 → 0.25%, 0.1 → 12.5%. σ̂ is clamped to the calibrated range [0.70, 7.76], with no extrapolation. **Below the knee (RGB σ ≲ 6.5) the rule gives exactly the fixed-baseline K=0.01.**

**Unsharp amount (not used):** on the calibration page, defocus r ≤ 5 scores CER ≈ 0 at every amount. Only r=6 is sensitive, and its CER versus amount is erratic (for example, at RGB σ=4: 0.2%, 0.2%, 11%, 22%, 5.5%, 0.1%, 5.6%), which looks like discrete line-drop events. The selected table [0.5, 0, 0, 2.5, 2.0, 2.5] is therefore not a noise trend, and using it would overfit. It is kept in the JSON for the record only. Across all 10 blurs the best amount is about 0, because unsharp harms motion blur more than it helps defocus.

## 3. Methods evaluated (`configs/b1_noise_adaptive.json`)

untreated · unsharp (fixed, amount 1) · **unsharp_edge** (amount 1, only when the edge-width estimate is a disk; motion or none → unchanged) · wiener_fixed · wiener_edge (K 0.01) · **wiener_edge_auto** (K from σ̂) · wiener_known_psf / **wiener_known_auto** (true PSF, synthetic check).

## 4. OCR on the high-noise set (`noise_set/`, 15 images; `data/synthetic/noise_v1`)

The set is the evaluation page × {clear, disk r3, disk r5, motion 15 px at 0°, motion 15 px at 45°} × RGB σ {6, 10, 14}, seeds 353+. σ=14 (σ̂ ≈ 8.8) is beyond the calibrated range, so K is clamped at 0.0316. Pooled CER:

| subset | untreated | unsharp | unsharp_edge | wiener_fixed | wiener_edge | **wiener_edge_auto** | known K=0.01 | **known auto** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clear (3) | 0.0011 | 0.0011 | 0.0011 | 0.0083 | 0.0011 | 0.0011 | – | – |
| defocus (6) | 0.0927 | 0.0224 | 0.0224 | 0.1687 | 0.0024 | **0.0000** | 0.0024 | **0.0000** |
| motion 0° (3) | 0.5853 | 0.7593 | 0.5853 | 1.0000 | 0.2211 | **0.3292** | 0.0177 | **0.0486** |
| motion 45° (3) | 0.2701 | 0.3104 | 0.2701 | 0.6565 | 0.0866 | **0.0105** | 0.0866 | **0.0105** |
| σ=6 (5) | 0.2075 | 0.1986 | 0.1634 | 0.3541 | 0.0014 | 0.0014 | 0.0014 | 0.0014 |
| σ=10 (5) | 0.1975 | 0.2050 | 0.1537 | 0.3611 | 0.0678 | 0.0845 | 0.0020 | 0.0037 |
| σ=14 (5) | 0.2201 | 0.2658 | 0.2237 | 0.4861 | 0.1191 | 0.1186 | 0.0785 | 0.0393 |
| **all 15** | 0.2084 | 0.2231 | **0.1803** | 0.4005 | 0.0627 | 0.0682 | 0.0273 (12) | **0.0148** (12) |

Images worse than Untreated: unsharp 7, unsharp_edge 1, wiener_fixed 11, wiener_edge 1, wiener_edge_auto **0**.

**Findings**
- **The adaptive K result is mixed and depends on the blur type.** It helps defocus (0.24% → 0) and 45° motion (8.7% → 1.1%; for example, at σ=14 it goes 26% → 3.1%). It hurts horizontal motion (22% → 33% with the estimated PSF; 1.8% → 4.9% even with the true PSF). With the estimated PSF, overall pooled CER is 0.063 → 0.068 (WER 0.126 → 0.102). With the true PSF it is 0.027 → 0.015.
- Montages (`noise_examples/compare_*.png`): at 45°, the larger K mainly removes amplified noise (background std 24 → 14) and the text stays clean. At 0°, the larger K leaves more horizontal residual blur, which squeezes the gaps between letters in a word. **Hypothesis, not verified:** text runs horizontally, so horizontal residual blur hurts OCR more than diagonal blur does.
- The calibration data cannot show this: its only 0° motion is L=9 (at σ̂=7.8, K=0.01 → 0.2% vs 0.0316 → 0.6%, a difference of about 4 characters). **I did not change the K rule based on the evaluation page.** Next: extend calibration to every motion direction and several lengths, and fit K per PSF family or direction. Because this evaluation page has now influenced the design, the next test should use **new seeds or a new page**.
- For horizontal motion at σ ≥ 10, the edge estimate overestimates the length (19 instead of 15); this is the known saturation. With a 19 px PSF, deconvolving a 15 px blur leaves horizontal ghosting.
- **Gated unsharp (unsharp_edge)** keeps unsharp's defocus benefit (defocus 0.093 → 0.022) and skips motion and clear images. Over all 15 images it is the best unsharp variant (0.180 vs 0.223 fixed vs 0.208 untreated), and only 1 image is worse than Untreated. On the 6 pilot images it gives 0.128 vs 0.148, with no image worse.
- Clear pages are detected as "no blur" at every noise level and pass through unchanged; fixed Wiener still raises clear-page CER at every noise level.

**Correction to `B1_edge_psf_synth_2026-11-14/NOTES.md`:** that note said that at σ=6 Wiener with K=0.01 "is worse than Untreated in 10 of 29 cases even with the true PSF", based on MAE. By OCR, K=0.01 is the optimum at σ=6 (calibration page). On this noise set, every blurred image at σ=6 reaches CER ≤ 0.56% with wiener_edge. The MAE-based conclusion does not carry over to OCR.

## 5. 58-case known-PSF grid (`validation/psf_estimation.csv`)

That grid uses RGB σ 2 and 6, so σ̂ ≈ 1.35 and 4.02 are both below the knee. K_auto = 0.01 everywhere and the results are identical to the fixed K. The grid does not exercise the adaptive part.

## 6. Pilot set and runtime (`pilot_set/`, 6 pilot images, AC power, Low Power Mode off, warm-up + 3 runs)

On every pilot image σ̂ is below the knee, so wiener_edge_auto gives the same output and CER as wiener_edge (pooled 0.0011); no regressions. CER/WER are identical across the 3 runs. Median of the per-image minimum:

| method | method time | Tesseract |
| --- | --- | --- |
| untreated | 12 ms | 435 ms |
| unsharp | 131 ms | 410 ms |
| unsharp_edge | 386 ms | 418 ms |
| wiener_fixed | 225 ms | 412 ms |
| wiener_edge | 524 ms | 417 ms |
| wiener_edge_auto | 720 ms | 418 ms |
| wiener_known_auto | 402 ms | 415 ms |

Estimating the noise adds about 0.15–0.2 s per image.

## Caveats

One synthetic page with one font; one capture per condition, and single-image OCR outcomes can be erratic (line drops); synthetic Gaussian noise only (real phone noise is signal-dependent and partly denoised and JPEG-compressed); the same convolution model is used for blur and Wiener.

## Re-run

```bash
conda activate ece253-ocr
python -m ocr253.synth --set noise_v1                                   # data/synthetic/noise_v1
python -m ocr253.noise validate --out results/B1_noise_adaptive_synth_<date>/validation
python -m ocr253.noise calibrate --out configs/noise_map_synth_v1.json  # about 7 min, 6 OCR threads
python -m ocr253.edgepsf validate --lut configs/psf_lut_synth_v2.json --noise-map configs/noise_map_synth_v1.json \
    --out results/B1_noise_adaptive_synth_<date>/validation
python -m ocr253.run --manifest data/synthetic/noise_v1/manifest.csv --methods-config configs/b1_noise_adaptive.json \
    --out results/B1_noise_adaptive_synth_<date>/noise_set --no-save-images
caffeinate -is python -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv \
    --methods-config configs/b1_noise_adaptive.json --out results/B1_noise_adaptive_synth_<date>/pilot_set --no-save-images
# + 2 repeats and python -m ocr253.timing (README section 3); montages: run --only <ids> without --no-save-images, then ocr253.compare
```
