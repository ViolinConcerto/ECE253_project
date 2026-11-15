# B1 adaptive step 1: PSF estimated from text-edge widths — synthetic, 2026-11-14

**Method** (`ocr253/edgepsf.py`, method `wiener_edge`): smooth with a σ=1 Gaussian, find text edges (gradient non-maximum suppression, threshold = max(25% of the 99.5th percentile, 3× the median gradient)), and measure the 10–90% rise distance along each edge's gradient direction. Edges are grouped into four orientation buckets (0/45/90/135° display angle; up to 3000 edges per bucket; median width per bucket). The resulting 4-number signature is matched to the nearest entry of a lookup table (Euclidean distance on log widths). The image is deconvolved with that entry's PSF using Wiener with K=0.01, the same as the fixed baselines. If the match is `none`, the image is returned unchanged. The estimate, distance, widths and counts are logged in `results.csv:method_info`.

**Lookup table** (`configs/psf_lut_synth_v2.json`): none; disk r=1–8; motion L ∈ {5,7,…,21,25} × angle every 15° (129 entries). It is built on a **separate calibration passage** (`synth.PASSAGE_CALIB`, never the evaluation text), with the same font and size, noise σ=2, and seeds 1000+. The table is never fitted on the evaluation page.

## 1. Estimation accuracy on the evaluation page (58 known-PSF cases, no OCR)

Grid: none; disk r=2, 3, 4.5, 6; motion L=9/15/21 × angle 0/10/30/45/70/90/135/160°; noise σ=2 and σ=6 (seeds 5000+). Disk 4.5 and angles 10/70/160° are **off** the v2 table grid. Files: `validation/psf_estimation_lut_v1.csv`, `validation/psf_estimation_lut_v2.csv`. Image error is the MAE against the noise-free ground truth, so it is not an OCR result.

| table | noise | blur type correct | motion angle error median / max | length error median / max | estimated-PSF Wiener worse than Untreated | same with true PSF | median MAE Untreated / estimated / true |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v1 (angles every 45°) | σ=2 | 29/29 | 5° / 25° | 0 / 16 px | 12 | 1 | 14.8 / 13.5 / 11.3 |
| v1 | σ=6 | 29/29 | 5° / 25° | 2 / 16 px | 21 | 10 | 16.3 / 20.1 / 15.7 |
| **v2 (angles every 15°)** | σ=2 | 29/29 | 0° / 10° | 0 / 8 px | **5** | 1 | 14.8 / **13.1** / 11.3 |
| **v2** | σ=6 | 29/29 | 0° / 10° | 0 / 8 px | 16 | 10 | 16.3 / 17.0 / 15.7 |

- v1 snapped every 30° motion to 45° with a too-short length, and Wiener with that PSF was worse than Untreated (for example, MAE 17.8 → 23.3). Sampling angles every 15° fixed most of this.
- The remaining v2 errors come from long motion (lengths 15–21 misjudged as 13–25) and angles near the 0°/180° wrap-around (160°). The 10–90% rise distance **saturates at about the stroke width** (~5 px here): once motion is longer than a stroke, the extra blur shows up as lower contrast and a flat plateau, not as wider edges. In the lookup table, the bucket along 0°/90° motion stops growing, and for 90° motion with L≥15 it loses all its edges.
- At σ=6, Wiener with K=0.01 is worse than Untreated in 10 of 29 cases **even with the true PSF** (small blurs), by MAE. **Correction (later on 2026-11-14):** by OCR this does not hold. K=0.01 is the OCR optimum at σ=6 on the calibration page, and every blurred image at σ=6 in the noise test set reaches CER ≤ 0.56%. See `results/B1_noise_adaptive_synth_2026-11-14/NOTES.md`.

## 2. OCR on the 6 pilot images

The 6 pilot PSFs all lie **on** the v2 grid, and the estimator recovered every one exactly (`method_info`). This table is therefore the best case; section 1 is the realistic error profile.

| condition | untreated | unsharp | wiener_fixed | **wiener_edge** | wiener_known_psf |
| --- | --- | --- | --- | --- | --- |
| clear | 0.0011 | 0.0011 | 0.0079 | **0.0011** (estimate none → unchanged) | – |
| defocus r3 | 0 | 0 | 0 | **0** | 0 |
| defocus r5 | 0.1130 | 0 | 0.0011 | **0** | 0 |
| defocus r5, σ=6 | 0.1130 | 0 | 0.0011 | **0** | 0 |
| motion 15 @0° | 0.5322 | 0.5842 | 0.9401 | **0.0056** | 0.0056 |
| motion 15 @45° | 0.2373 | 0.3017 | 0.8045 | **0** | 0 |
| pooled CER (6 images) | 0.1661 | 0.1478 | 0.2925 | **0.0011** | 0.0011 (5 images) |

wiener_edge is never worse than Untreated and better on 4 of 6 images. It removes the fixed-Wiener clear-page regression (+0.68 points), because the estimate on the clear page is `none` and the output is byte-identical to Untreated.

## 3. Runtime

Same protocol as B1 fixed: AC power, Low Power Mode off, `caffeinate -is`, a warm-up run, then 3 runs. Per-image minimum, median over images (`timing_summary.csv`):

| method | method time | Tesseract |
| --- | --- | --- |
| untreated | 13 ms | 440 ms |
| unsharp | 147 ms | 413 ms |
| wiener_fixed | 229 ms | 421 ms |
| **wiener_edge** | **539 ms** (about 310 ms estimation + 230 ms Wiener) | 420 ms |

## Caveats

- One synthetic page. The calibration and evaluation pages use the same font and size, so the table's scale matches perfectly; real captures vary in x-height and need a table built from real development pages (worklog: synthetic blurs of the clear development captures).
- Blur, the table, and Wiener share one convolution model, so these results are optimistic.
- Only spatially uniform PSFs; real hand-shake and defocus vary across the page.

## Next

1. Noise-adaptive K (and unsharp strength), estimated from background-tile noise.
2. A length cue that does not saturate for long motion (for example, the spacing of zeros in the motion-blur spectrum, or loss of edge contrast), plus better handling near 0°/180°.
3. Build the table from synthetic blurs of real development pages and validate on real defocus and hand-shake captures.

## Re-run

```bash
conda activate ece253-ocr
python -m ocr253.edgepsf build-lut --angle-step 15 --out configs/psf_lut_synth_v2.json   # 81 s; v1: --angle-step 45
python -m ocr253.edgepsf validate --lut configs/psf_lut_synth_v2.json --out results/B1_edge_psf_synth_<date>/validation
caffeinate -is python -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv \
    --methods-config configs/b1_edge_psf.json --out results/B1_edge_psf_synth_<date>
# timing: 2 more runs with --no-save-images, then python -m ocr253.timing (see README section 3)
python -m ocr253.compare --run results/B1_edge_psf_synth_<date> \
    --groundtruth data/synthetic/pilot_v1/syn_p001_groundtruth.png --bg-box 20,10,2120,90 \
    --methods untreated,unsharp,wiener_fixed,wiener_edge,wiener_known_psf \
    --example syn_p001_clear --example syn_p001_motion_l15_a45 --example-box 100,90,1100,330
```

(`validate` writes `psf_estimation.csv`; the two files in `validation/` were renamed by table version.)
