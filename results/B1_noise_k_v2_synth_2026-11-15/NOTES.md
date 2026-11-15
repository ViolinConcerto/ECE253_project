# B1 noise-adaptive K v2: one rule per blur family, evaluated on a fresh page — synthetic, 2026-11-15

## 1. Extended calibration (`python -m ocr253.noise calibrate-k`, `configs/noise_map_synth_v2.json`)

- **Pages:** two calibration passages (`synth.PASSAGE_CALIB`, new `PASSAGE_CALIB2`); never the evaluation pages.
- **Blurs (17):** disk r=2–6, plus motion L ∈ {9, 15, 21} × angle ∈ {0, 45, 90, 135}°.
- **Noise:** RGB σ ∈ {2, 6, 8, 10, 12}.
- **K grid:** 0.001–0.316 in quarter-decade steps.
- **Scale:** 1870 OCR runs, 532 s, using the true PSF and the shared Tesseract setting.
- **Rule:** per noise level and blur family, keep the least aggressive (largest) K whose mean CER is within 0.1 point of the best.
- **Families** (`noise.psf_family`): disk; motion_h (within 22.5° of horizontal); motion_v (within 22.5° of vertical); motion_d (the rest).

Best K by family:

| family (cases per level) | σ=2 | σ=6 | σ=8 | σ=10 | σ=12 | note |
| --- | --- | --- | --- | --- | --- | --- |
| motion_h (6) | 0.0032 | 0.0056 | 0.01 | 0.01 | 0.01 | **needs a small K**: at K=0.0316 mean CER is 6.5–13%, at K=0.01 it is 0.6–3.8% |
| motion_v (6) | 0.01 | 0.01 | 0.01 | 0.01 | 0.01 | flat |
| motion_d (12) | 0.01 | 0.01 | 0.0178 | 0.0178 | 0.0178 | rises with noise |
| disk (10) | 0.178 | 0.1 | 0.178 | 0.1 | 0.1 | CER ≈ 0 for K 0.003–0.1, so the least aggressive choice is large |

This confirms on calibration data what the 2026-11-14 noise set suggested: horizontal motion is hurt by a large K. The v1 calibration could not show it because its only horizontal motion was L=9. The curves are flat or non-monotone, so the map uses **form = "table"**: log K is interpolated over the calibrated σ̂ levels per family and clamped to the calibrated range. The fitted knee form gave absurd values for disk (K about 1.5). Switching the form only changed the `form` fields of the JSON; the result is identical to `calibrate-k --k-form table`. The knee version is not kept.

## 2. Evaluation on a fresh page (`eval2_set/`, data `data/synthetic/eval2_v1`)

Page **syn_p002** (`synth.PASSAGE_EVAL2`, 131 words) had never been used before. Conditions: {clear, disk r3, disk r5, motion 15 px at 0/45/90/135°} × RGB σ {6, 10, 14}, 21 images, seeds 553+. Methods (`configs/b1_noise_k_v2.json`): K=0.01; v1 (one rule for all blurs, `noise_map_synth_v1.json`); v2 (per-family table). Each is run with the edge-estimated PSF (`wiener_edge*`) and with the true PSF (`wiener_known*`, synthetic check). Pooled CER:

| subset | untreated | est. PSF K=0.01 | est. PSF v1 | est. PSF **v2** | true PSF K=0.01 | true PSF v1 | true PSF **v2** |
| --- | --- | --- | --- | --- | --- | --- | --- |
| clear (3) | 0 | 0 | 0 | 0 | – | – | – |
| defocus (6) | 0.0727 | 0.0019 | 0 | 0 | 0.0019 | 0 | 0 |
| motion 0° (3) | 0.6176 | 0.3073 | 0.4327 | 0.3384 | 0.0115 | 0.0691 | **0.0115** |
| motion 45°/135° (6) | 0.3061 | 0.1358 | **0.0009** | 0.0064 | 0.1358 | **0.0009** | 0.0064 |
| motion 90° (3) | 0.0801 | 0.3099 | **0.0533** | 0.3099 | 0.0034 | 0.0047 | 0.0034 |
| σ=14 (7) | 0.2293 | 0.2928 | **0.0891** | 0.1809 | 0.1430 | 0.0335 | **0.0124** |
| **all 21** | 0.2079 | 0.1275 | **0.0697** | 0.0944 | 0.0484 | 0.0126 | **0.0046** |

Images worse than Untreated: est. K=0.01 3, v1 1, v2 1; true PSF K=0.01 2, v1 0, v2 0.

## 3. Findings

1. **With the true PSF, the per-family rule (v2) is the best of the three on a page it was not fitted on:** 0.0046 vs 0.0126 (v1) vs 0.0484 (K=0.01). The largest gain is horizontal motion at σ=14 (0.188 → 0.035).
2. **With the estimated PSF, v2 (0.094) is worse than v1 (0.070).** Both beat K=0.01 (0.128). The cause is PSF estimation errors. Every horizontal motion was estimated at L=19 instead of 15 (CER 28–51% for any K, but about 0 with the true PSF). The 90° σ=14 image was estimated as 75°/L=13 (K=0.01 → 88%; v1's larger K 0.0316 → 11%). **A larger K tolerates a wrong PSF**; v1's high-noise K acted as a safety margin. v2 was calibrated with the true PSF, so it has no such margin.
3. The largest remaining error source in the deployed path is **length estimation for horizontal motion**: the motion 0° subset is 0.31–0.43 with the estimated PSF vs 0.01 with the true PSF. This is the known saturation of the 10–90% edge width.
4. No method is selected from these results. syn_p002 has now been used once; future design decisions need another fresh page or real development data.

## 4. Next

- **Calibrate as deployed:** pick K with the *estimated* PSF in the loop (lookup table → K), so K absorbs typical estimation errors. Use calibration pages only, and a third, fresh evaluation page.
- **Fix the length saturation** for long horizontal motion with a non-saturating cue (spectral zeros or loss of edge contrast); this has the biggest payoff.
- Recalibrate both on real development pages (real noise is signal-dependent, denoised by the phone, and JPEG-compressed).

Cost: unchanged from v1 auto (one noise estimate per image, about 0.2 s); method times in `eval2_set/results.csv` are single-run and not to be quoted.

## Re-run

```bash
conda activate ece253-ocr
python -m ocr253.synth --set eval2_v1                                         # data/synthetic/eval2_v1
python -m ocr253.noise calibrate-k --k-form table --out configs/noise_map_synth_v2.json   # about 9 min
python -m ocr253.run --manifest data/synthetic/eval2_v1/manifest.csv --methods-config configs/b1_noise_k_v2.json \
    --out results/B1_noise_k_v2_synth_<date>/eval2_set --no-save-images
```
