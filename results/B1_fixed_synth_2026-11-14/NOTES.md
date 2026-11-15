# B1 fixed baselines, synthetic blur set, 2026-11-14 — OCR run

Data: `data/synthetic/pilot_v1` (source=synthetic, split=pilot, 1 page, 139 words). Conditions: clear, disk r=3, disk r=5, motion 15 px at 0° and at 45° (noise σ=2 for all), and disk r=5 with noise σ=6. Seeds 253–258.
Methods (`configs/b1_fixed_baselines.json`, fixed a priori, not tuned): untreated; unsharp σ=2, amount=1; wiener_fixed (disk r=3, K=0.01); wiener_known_psf (true PSF, K=0.01; synthetic implementation check, not a baseline).
OCR: Tesseract 5.5.4, `eng` sha256 `7d4322bd…70b2`, `--oem 1 --psm 6 --dpi 300 -c thresholding_method=0`, `OMP_THREAD_LIMIT=1 KMP_WARNINGS=0` (conda env `ece253-ocr`).

## CER / WER per image

| condition | untreated | unsharp | wiener_fixed | wiener_known_psf |
| --- | --- | --- | --- | --- |
| clear | 0.0011 / 0.0072 | 0.0011 / 0.0072 | **0.0079 / 0.0576** | – |
| defocus r3 | 0.0000 / 0.0000 | 0.0000 / 0.0000 | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| defocus r5 | 0.1130 / 0.0647 | 0.0000 / 0.0000 | 0.0011 / 0.0072 | 0.0000 / 0.0000 |
| defocus r5, σ=6 | 0.1130 / 0.0647 | 0.0000 / 0.0000 | 0.0011 / 0.0072 | 0.0000 / 0.0000 |
| motion 15 @0° | 0.5322 / 0.8705 | **0.5842 / 0.8849** | **0.9401 / 0.9928** | 0.0056 / 0.0216 |
| motion 15 @45° | 0.2373 / 0.5396 | **0.3017 / 0.6475** | **0.8045 / 1.0000** | 0.0000 / 0.0000 |

Pooled CER by subgroup (sum of edits / sum of reference characters):

| subset | untreated | unsharp | wiener_fixed | wiener_known_psf |
| --- | --- | --- | --- | --- |
| defocus (3 images) | 0.0753 | 0.0000 | 0.0008 | 0.0000 |
| motion (2 images) | 0.3847 | 0.4429 | 0.8723 | 0.0028 |
| all 6 (`summary.csv`) | 0.1661 | 0.1478 | 0.2925 | 0.0011 (5 images) |

The pooled figure over all six images is dominated by the two motion images, so report the subgroups instead.

## Findings

- **Clear-page regression.** Fixed Wiener raises the clear-page CER from 0.11% to 0.79% (+0.68 percentage points), which exceeds the team's 0.5-point limit. The mechanism is visible in the text: ringing closes the gap in "c", so it reads as "e" (because→beeause, scored→seored, grayscale→grayseale, transcript→transeript). It also turns E into B, "a" into "@", and merges "of a" into "ofa". Unsharp leaves the clear page unchanged.
- **Defocus.** Both fixed baselines fix r=5 defocus. Untreated loses 11.3% CER because Tesseract **drops one whole line** (line 6, 100 characters and 9 words); every other line is perfect. That is a line-segmentation failure under PSM 6, not character errors. At this text size (x-height about 20 px), r=3 is harmless, and σ=6 noise gives the same OCR text as σ=2.
- **Motion.** Both fixed baselines make motion blur worse. Unsharp adds about 5–6 points of CER. Fixed Wiener with the disk PSF is catastrophic (0.53→0.94 at 0°, 0.24→0.80 at 45°) and loses whole lines. With the true PSF, Wiener recovers almost everything (0.56% and 0%); the residual errors are i→m/n confusions (single→smgle, trained→tramed, simple→sunple), consistent with ghosting along the motion direction. **The PSF's direction and length are what matter**, which supports the next step: estimating the PSF from text edges.
- **Image-domain artifacts** (`image_quality.csv`, `compare_*.png`) match the 11-13 no-OCR run: ringing from fixed Wiener, halos from unsharp, background noise ×1.9 (unsharp) and ×3.1 (fixed Wiener).
- **Numerical sensitivity.** Changing the shared luma from a float32 matrix product to exact integer arithmetic moved 10–40 pixels per image by ±1 gray level. That changed the OCR text of 4 of 23 outputs (all motion images) and the CER of 2 rows (motion 0° known-PSF 0.0068→0.0056; motion 45° unsharp 0.3062→0.3017). Teammates must use the same environment and bit-identical inputs; on single hard images, differences of about 0.5 points or less can be numerical noise.

## Caveats

One synthetic page with one font and size. Blur and the known-PSF check use the same convolution model, so known-PSF results are optimistic. A 15 px motion blur is severe for an x-height of about 20 px. The baselines are untuned single settings. None of this has been checked on real captures yet.

## Runtime

**Use `timing_summary.csv` / `timing_per_image.csv`**, not the single-run columns in `results.csv`. Protocol (2026-11-14 12:33–12:35): AC power, **Low Power Mode off**, lid open, `caffeinate -is`, one discarded warm-up run, then 3 identical runs; per (image, method) take the minimum over runs, and per method the median over images (`python -m ocr253.timing`). Conditions: M1 (8 cores), macOS 26.3, load average 2–3, single-threaded Tesseract (`OMP_THREAD_LIMIT=1`). The first of the 3 runs is `results.csv` in this folder.

Per 2140×890 image, median of the per-image minimum:

| method | method wall | method CPU | Tesseract wall |
| --- | --- | --- | --- |
| untreated | 13 ms | 13 ms | 461 ms |
| unsharp | 144 ms | 143 ms | 420 ms |
| wiener_fixed | 231 ms | 231 ms | 415 ms |
| wiener_known_psf | 231 ms | 231 ms | 424 ms |

- Method wall ≈ CPU time: the methods are single-threaded and do not wait on I/O. Deblurring adds about 0.13 s (unsharp) and 0.22 s (Wiener) on top of about 0.42–0.46 s of OCR.
- Run-to-run spread is large even under these conditions: max/min over the 3 runs had a median of 1.26× and a worst case of 2.15× for method time (1.22× and 1.65× for OCR). An earlier single run under heavy load (load average 31) gave Wiener up to 1.6 s and OCR up to 4.9 s. **Do not quote single-run times.**
- OCR time depends on content, not only on the method. For example, motion 0° with fixed Wiener is much faster because Tesseract finds few text lines.
- Low Power Mode makes everything slower: the same protocol with it on (11:41–11:43, `timing_*_lowpower_on.csv`) gave untreated 18 ms, unsharp 204 ms, Wiener 347–351 ms, and OCR 662–707 ms, which is 1.4–1.5× slower for methods and about 1.55× slower for OCR.
- Absolute times are machine-specific; compare methods only within the same machine and protocol.

Determinism: 5 runs of the final code in the same environment (warm-up, the 05:25 run, and the 3 timing runs) all gave identical OCR text and CER/WER.

## Re-run

```bash
conda activate ece253-ocr
caffeinate -is python -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv \
    --methods-config configs/b1_fixed_baselines.json --out results/B1_fixed_synth_<date>
# timing: 2 more identical runs (no images needed), then aggregate
for i in 2 3; do caffeinate -is python -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv \
    --methods-config configs/b1_fixed_baselines.json --out /tmp/b1_rep$i --no-save-images; done
python -m ocr253.timing --runs results/B1_fixed_synth_<date> /tmp/b1_rep2 /tmp/b1_rep3 \
    --out results/B1_fixed_synth_<date>
python -m ocr253.compare --run results/B1_fixed_synth_<date> \
    --groundtruth data/synthetic/pilot_v1/syn_p001_groundtruth.png --bg-box 20,10,2120,90 \
    --methods untreated,unsharp,wiener_fixed,wiener_known_psf \
    --example syn_p001_defocus_r5 --example syn_p001_clear --example syn_p001_motion_l15_a45 \
    --example syn_p001_defocus_r5_noise6 --example-box 100,90,1100,330
```
